"""Offline integration checks for TraceBaton and its synthetic ground truth."""

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from scenarios import CASES, advance, write

SKILL = Path(__file__).resolve().parents[1] / "skills" / "tracebaton"
HELPER = SKILL / "scripts" / "inventory.py"


def tree_state(root):
    return {p.relative_to(root): (p.stat().st_mtime_ns, p.stat().st_mode,
                                  hashlib.sha256(p.read_bytes()).digest() if p.is_file() else None)
            for p in root.rglob("*")}


def output(root, program):
    return subprocess.check_output([sys.executable, "-B", program], cwd=root, text=True).strip()


class InventoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / "sample"
        self.before = self.base / "before.json"
        self.after = self.base / "after.json"
        self.claims = self.base / "claims.json"
        CASES["python"](self.root)

    def scan(self, *args, root=None, dest=None, fail=False):
        dest = dest or self.before
        proc = subprocess.run([sys.executable, "-I", "-B", HELPER, root or self.root,
                               "--out", dest, *args], cwd=self.base, capture_output=True, text=True)
        if fail:
            self.assertNotEqual(proc.returncode, 0)
            self.assertNotIn(str(self.base), proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            return
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = json.loads(dest.read_text(encoding="utf-8"))
        self.assertEqual(json.loads(proc.stdout), result["summary"])
        self.assertFalse(proc.stderr)
        return result

    def test_five_roots_and_no_source_changes(self):
        signals = {"python": ("pyproject.toml", "python"), "web": ("src/render.tsx", "typescript"),
                   "cpp": ("main.cpp", "c-cpp"), "robot": ("package.xml", "ros-candidate"),
                   "research": ("mechanics/fixture-rev-A.sldprt", "cad")}
        for name, (path, role) in signals.items():
            with self.subTest(name=name):
                root = self.base / name
                CASES[name](root)
                before = tree_state(root)
                result = self.scan(root=root, dest=self.base / (name + ".json"))
                self.assertEqual(result["files"][path]["role"], role)
                self.assertEqual(before, tree_state(root))

    def test_read_only_avoids_instructions_and_content(self):
        root = self.base / "lab"
        CASES["research"](root)
        for path in ["config/secrets.json", "id_rsa", "backup.key", "name@example.invalid",
                     ".env.local", "node_modules/pkg/index.js", "restricted/x.csv"]:
            write(root, path, "UNIQUE-CONTENT-CANARY")
        write(root, "sitecustomize.py", 'raise RuntimeError("unexpected import")')
        result = self.scan("--exclude", "restricted", root=root)
        raw = json.dumps(result)
        for item in ["UNIQUE-CONTENT", "synthetic-", ".env", "private/", "secrets.json",
                     "backup.key", "id_rsa", str(self.base), "@", "node_modules", "restricted/"]:
            self.assertNotIn(item, raw)
        self.assertFalse((root / "unexpected-write").exists())
        self.assertEqual(result["summary"]["counts"]["data"], 25)
        self.assertEqual(len([p for p in result["files"] if p.startswith("notes/day-")]), 120)

    def test_real_commands_and_impact(self):
        self.assertEqual(output(self.root, "main.py"), "21")
        self.scan()
        stamp = (self.root / "settings.json").stat()
        advance(self.root)
        os.utime(self.root / "settings.json", ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        self.assertEqual(output(self.root, "main.py"), "28")
        claims = {"C1": {"sources": ["settings.json"]},
                  "C2": {"sources": ["main.py", "scale.py"], "depends_on": ["C1"]},
                  "C3": {"watch": ["decisions/*.md"]},
                  "C4": {"sources": ["old.md"]},
                  "C5": {"sources": ["unrelated.txt"]},
                  "C6": {"depends_on": ["C2"]}}
        self.claims.write_text(json.dumps(claims))
        result = self.scan("--previous", self.before, "--claims", self.claims, dest=self.after)
        self.assertEqual(result["changes"], {"added": ["decisions/002.md"], "deleted": ["old.md"],
                                             "modified": ["settings.json"], "unverified": [],
                                             "unavailable": []})
        self.assertEqual(result["review"], {"direct": ["C1", "C3", "C4"],
                                            "downstream": ["C2", "C6"],
                                            "missing_sources": ["C4"], "unmapped": []})

    def test_cyclic_dependencies_with_anchor(self):
        self.scan()
        advance(self.root)
        self.claims.write_text(json.dumps({"A": {"sources": ["settings.json"], "depends_on": ["B"]},
                                           "B": {"depends_on": ["A"]}}))
        review = self.scan("--previous", self.before, "--claims", self.claims,
                           dest=self.after)["review"]
        self.assertEqual(review["downstream"], ["B"])
        self.assertEqual(review["unmapped"], ["decisions/002.md", "old.md"])

    def test_trace_finds_local_candidates_with_line_evidence(self):
        expected = {
            "python": [("main.py", 3, "py-import", "scale.py"),
                       ("main.py", 6, "path-literal", "settings.json")],
            "web": [("src/render.tsx", 2, "web-import", "src/Gauge.tsx"),
                    ("src/render.tsx", 3, "web-import", "src/sample.ts")],
            "cpp": [("main.cpp", 1, "include", "pins.hpp")],
            "robot": [],
            "research": [("summarize.py", 3, "path-literal", "raw/run-01.csv")],
        }
        for name, edges in expected.items():
            with self.subTest(name=name):
                root = self.base / name
                CASES[name](root)
                before = tree_state(root)
                result = self.scan("--trace", root=root, dest=self.base / (name + ".json"))
                actual = [(e["source"], e["line"], e["kind"], e["target"])
                          for e in result["trace"]["links"]]
                self.assertCountEqual(actual, edges)
                self.assertEqual(tree_state(root), before)
                self.assertNotIn("synthetic-", json.dumps(result))

    def test_trace_uses_previous_graph_after_deletion_and_handles_cycles(self):
        write(self.root, "scale.py", "import main\nfrom unit import factor\n")
        write(self.root, "unit.py", "factor = 1\n")
        self.scan("--trace")
        (self.root / "unit.py").unlink()
        self.claims.write_text('{"C1":{"sources":["main.py"]},"C2":{"depends_on":["C1"]}}')
        result = self.scan("--trace", "--previous", self.before, "--claims", self.claims,
                           dest=self.after)
        affected = result["trace"]["affected"]
        self.assertEqual(affected["scale.py"], {"via": "unit.py", "line": 2,
                                                "kind": "py-import", "snapshot": "previous"})
        self.assertEqual(affected["main.py"]["via"], "scale.py")
        self.assertEqual(result["review"]["direct"], ["C1"])
        self.assertEqual(result["review"]["downstream"], ["C2"])

    def test_trace_is_optional_and_cannot_change_mid_comparison(self):
        self.assertNotIn("trace", self.scan())
        self.scan("--trace", "--previous", self.before, dest=self.after, fail=True)
        self.assertFalse(self.after.exists())
        self.scan("--trace", dest=self.after)
        self.scan("--previous", self.after, dest=self.base / "next.json", fail=True)

    def test_trace_discards_excluded_unresolved_and_ambiguous_paths(self):
        write(self.root, "lib/view.ts", """
            import { A } from "../widget";
            import { B } from "../../outside";
            import d from "./excluded";
            import "./unique";
        """)
        for rel in ["widget.ts", "widget.tsx", "lib/excluded.ts", "lib/unique/index.ts"]:
            write(self.root, rel, "export default 1;\n")
        write(self.root, "ignored.py", 'open(".env")\nopen("inline-canary")\n')
        write(self.root, ".env", "synthetic-private")
        write(self.base, "outside.ts", "export default 2;")
        result = self.scan("--trace", "--exclude", "lib/excluded.ts")
        trace = result["trace"]
        self.assertEqual(trace["ambiguous"], 1)
        self.assertEqual([e["target"] for e in trace["links"] if e["kind"] == "web-import"],
                         ["lib/unique/index.ts"])
        for term in ("inline-canary", "outside.ts", "excluded.ts", ".env", "synthetic-private"):
            self.assertNotIn(term, json.dumps(result))

    def test_trace_reports_parse_and_size_gaps_without_source(self):
        write(self.root, "broken.py", "def broken(inline_canary\n")
        write(self.root, "binary.ts", b"\xff")
        write(self.root, "unfinished.js", "import " + " " * 100000)
        write(self.root, "big.cpp", b"x" * (256 * 1024 + 1))
        write(self.root, "limit.cpp", b" " * (256 * 1024 - 20) + b'#include "limit.hpp"')
        write(self.root, "limit.hpp", "#pragma once\n")
        self.assertEqual((self.root / "limit.cpp").stat().st_size, 256 * 1024)
        result = self.scan("--trace")
        self.assertEqual(result["trace"]["gaps"], {"broken.py": "parse", "binary.ts": "parse",
                                                    "big.cpp": "size"})
        self.assertNotIn("inline_canary", json.dumps(result))
        self.assertIsNotNone(result["files"]["big.cpp"]["sha256"])
        self.assertIn("limit.hpp", {edge["target"] for edge in result["trace"]["links"]})

    def test_trace_relative_imports_and_new_dependency(self):
        write(self.root, "lib/a.py", "from . import b\n")
        write(self.root, "lib/b.py", "from .data import x\n")
        self.scan("--trace")
        write(self.root, "lib/data.py", "x = 1\n")
        diff = self.scan("--trace", "--previous", self.before, dest=self.after)
        affected = diff["trace"]["affected"]
        self.assertEqual(affected["lib/a.py"]["via"], "lib/b.py")
        self.assertEqual(affected["lib/b.py"]["via"], "lib/data.py")

    def test_checkpoint_carries_pending_until_reviewed(self):
        self.claims.write_text('{"C1":{"sources":["main.py"]},"C2":{"depends_on":["C1"]}}')
        flags = ("--trace", "--claims", self.claims)
        self.assertFalse(self.scan(*flags)["checkpoint"]["pending"])
        write(self.root, "settings.json", '{"gain": 8}\n')
        second = self.scan(*flags, "--previous", self.before, dest=self.after)
        self.assertEqual(second["checkpoint"]["pending"], ["C1", "C2"])
        third = self.base / "third.json"
        unchanged = self.scan(*flags, "--previous", self.after, dest=third)
        self.assertFalse(any(unchanged["changes"].values()))
        self.assertEqual(unchanged["checkpoint"]["carried"], ["C1", "C2"])
        last = self.base / "last.json"
        self.scan("--trace", "--previous", third, dest=last, fail=True)
        self.scan(*flags, "--previous", third, "--reviewed", "C2", dest=last, fail=True)
        cleared = self.scan(*flags, "--previous", third, "--reviewed", "C1",
                            "--reviewed", "C2", dest=last)
        self.assertFalse(cleared["checkpoint"]["pending"])
        self.assertEqual(cleared["checkpoint"]["reviewed"], ["C1", "C2"])

    def test_cannot_clear_new_changes_or_missing_sources(self):
        self.claims.write_text('{"A":{"sources":["old.md"]},"B":{"sources":["settings.json"]}}')
        self.scan("--claims", self.claims)
        advance(self.root)
        self.scan("--previous", self.before, "--claims", self.claims, dest=self.after)
        write(self.root, "settings.json", '{"gain": 6}\n')
        for key in ("A", "B", "Unknown"):
            self.scan("--previous", self.after, "--claims", self.claims, "--reviewed", key,
                      dest=self.base / "next.json", fail=True)

    def test_claim_rebinding_invalidates_dependents_without_file_edits(self):
        self.claims.write_text('{"A":{"sources":["old.md"]},"B":{"depends_on":["A"]},'
                               '"C":{"watch":["*.md"]}}')
        self.scan("--claims", self.claims)
        self.claims.write_text('{"A":{"sources":["settings.json"]},"B":{"depends_on":["A"]}}')
        result = self.scan("--previous", self.before, "--claims", self.claims, dest=self.after)
        self.assertFalse(any(result["changes"].values()))
        self.assertEqual(result["checkpoint"]["changed"], ["A"])
        self.assertEqual(result["checkpoint"]["retired"], ["C"])
        self.assertEqual(result["checkpoint"]["pending"], ["A", "B"])

    def test_version_one_checkpoint_migration(self):
        old = self.scan()
        old["version"] = 1
        old["review"] = {"direct": ["A"], "downstream": ["B"], "missing_sources": [],
                         "unmapped": []}
        self.before.write_text(json.dumps(old))
        self.claims.write_text('{"A":{"sources":["main.py"]},"B":{"depends_on":["A"]}}')
        new = self.scan("--previous", self.before, "--claims", self.claims, dest=self.after)
        self.assertEqual(new["version"], 2)
        self.assertEqual(new["checkpoint"]["carried"], ["A", "B"])

    def test_duplicate_claim_keys_and_bad_edges_are_rejected(self):
        data = self.scan("--trace")
        self.claims.write_text('{"A":{"sources":["main.py"]},"A":{"sources":["scale.py"]}}')
        self.scan("--claims", self.claims, dest=self.after, fail=True)
        data["trace"]["links"][0]["target"] = "../outside"
        self.before.write_text(json.dumps(data))
        self.scan("--trace", "--previous", self.before, dest=self.after, fail=True)
        self.assertFalse(self.after.exists())

    def test_no_changes_and_unicode_paths(self):
        write(self.root, "实验/小样本.csv", "1,2\n")
        first = self.scan()
        self.assertIn("实验/小样本.csv", first["files"])
        second = self.scan("--previous", self.before, dest=self.after)
        self.assertFalse(any(second["changes"].values()))
        self.assertEqual(first["files"], second["files"])

    def test_large_files_remain_explicitly_uncertain(self):
        self.scan("--max-bytes", "4")
        advance(self.root)
        diff = self.scan("--max-bytes", "4", "--previous", self.before, dest=self.after)
        self.assertIn("settings.json", diff["changes"]["unverified"])
        self.assertIsNone(diff["files"]["settings.json"]["sha256"])

    def test_no_overwrite_or_internal_state(self):
        self.scan(dest=self.root / "new.json", fail=True)
        self.assertFalse((self.root / "new.json").exists())
        self.scan()
        original = self.before.read_bytes()
        self.scan(fail=True)
        self.assertEqual(original, self.before.read_bytes())
        self.scan("--previous", self.root / "settings.json", dest=self.after, fail=True)
        self.assertFalse(self.after.exists())

    def test_incompatible_baselines(self):
        self.scan()
        other = self.base / "other"
        CASES["python"](other)
        self.scan("--previous", self.before, root=other, dest=self.after, fail=True)
        for options in [("--exclude", "raw"), ("--max-bytes", "12")]:
            self.scan("--previous", self.before, *options, dest=self.after, fail=True)
        self.assertFalse(self.after.exists())

    def test_invalid_input_never_writes_results(self):
        self.scan()
        for data in ["{", "[]", '{"C":{"depends_on":["Missing"]}}',
                     '{"C":{"sources":"main.py"}}', '{"C":{"depends_on":["C"]}}']:
            self.claims.write_text(data)
            self.scan("--previous", self.before, "--claims", self.claims, dest=self.after, fail=True)
        self.before.write_text("null")
        self.scan("--previous", self.before, dest=self.after, fail=True)
        self.assertFalse(self.after.exists())

    def test_hard_link_is_unavailable_instead_of_deleted(self):
        self.scan()
        os.link(self.root / "main.py", self.base / "shared")
        delta = self.scan("--previous", self.before, dest=self.after)["changes"]
        self.assertEqual(delta["unavailable"], ["main.py"])
        self.assertFalse(delta["deleted"])

    def test_directory_link_excluded_and_output_alias_rejected(self):
        outside = self.base / "outside"
        write(outside, "other.py", "pass")
        try:
            (self.root / "escape").symlink_to(outside, target_is_directory=True)
            (self.base / "alias").symlink_to(self.root, target_is_directory=True)
        except OSError:
            if os.name != "nt":
                raise
            for link, target in [(self.root / "escape", outside), (self.base / "alias", self.root)]:
                if not link.exists():
                    subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                                    "New-Item -ItemType Junction -Path $env:TEST_LINK "
                                    "-Target $env:TEST_TARGET | Out-Null"],
                                   env={**os.environ, "TEST_LINK": str(link), "TEST_TARGET": str(target)},
                                   check=True)
                    self.assertTrue(link.is_dir())
        result = self.scan()
        self.assertNotIn("escape/other.py", result["files"])
        self.assertEqual(result["summary"]["skipped"]["link_or_mount"], 1)
        self.scan(dest=self.base / "alias" / "oops.json", fail=True)
        self.assertFalse((self.root / "oops.json").exists())

    def test_research_recomputation(self):
        root = self.base / "research"
        CASES["research"](root)
        cell = (root / "table-1.csv").read_text().splitlines()[1].split(",")[1]
        self.assertEqual(output(root, "summarize.py"), cell)
        self.assertEqual(cell, "103")

    def test_ros_contract_without_launching_nodes(self):
        root = self.base / "robot"
        CASES["robot"](root)
        package = ET.parse(root / "package.xml").findtext("name")
        launch = ast.parse((root / "launch/demo.launch.py").read_text())
        nodes = [{kw.arg: ast.literal_eval(kw.value) for kw in call.keywords}
                 for call in ast.walk(launch) if isinstance(call, ast.Call)
                 and isinstance(call.func, ast.Name) and call.func.id == "Node"]
        endpoints = {}
        for node in nodes:
            self.assertEqual(node["package"], package)
            code = ast.parse((root / node["executable"]).read_text())
            remap = dict(node.get("remappings", []))
            for call in ast.walk(code):
                if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute):
                    method = call.func.attr
                    if method in ("create_publisher", "create_subscription"):
                        topic = ast.literal_eval(call.args[1])
                        endpoints[method] = (node["namespace"], remap.get(topic, topic),
                                             call.args[0].id, ast.literal_eval(call.args[-1]))
        self.assertEqual(endpoints["create_publisher"], ("lab", "sample", "Int32", 10))
        self.assertEqual(endpoints["create_publisher"], endpoints["create_subscription"])

    @unittest.skipUnless(shutil.which("git"), "Git unavailable")
    def test_git_and_worktree_have_different_coverage(self):
        def git(*args):
            return subprocess.check_output(["git", "-c", "user.name=Example", "-c",
                                            "user.email=example@example.invalid", "-c",
                                            "commit.gpgsign=false", "-c", "core.autocrlf=false",
                                            "-c", "core.hooksPath=disabled-hooks", *args],
                                           cwd=self.root, text=True).strip()
        git("init", "-q")
        git("add", ".")
        git("commit", "-qm", "Initial bench")
        self.scan()
        advance(self.root)
        git("add", "-A")
        git("commit", "-qm", "Trial B")
        write(self.root, "untracked.csv", "1,2\n")
        committed = set(git("diff", "--name-only", "HEAD~1", "HEAD").splitlines())
        diff = self.scan("--previous", self.before, dest=self.after)["changes"]
        self.assertEqual(set(diff["added"] + diff["modified"] + diff["deleted"]),
                         committed | {"untracked.csv"})
        self.assertEqual(git("status", "--porcelain"), "?? untracked.csv")

    def test_entrypoint_references_resolve(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        linked = set(re.findall(r"\]\(((?:scripts|references)/[^)]+)\)", text))
        resources = {p.relative_to(SKILL).as_posix() for folder in ("scripts", "references")
                     for p in (SKILL / folder).iterdir() if p.is_file()}
        self.assertEqual(linked, resources)


if __name__ == "__main__":
    unittest.main()
