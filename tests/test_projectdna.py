"""Offline integration checks for ProjectDNA and its synthetic ground truth."""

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

SKILL = Path(__file__).resolve().parents[1] / "skills" / "projectdna"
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
