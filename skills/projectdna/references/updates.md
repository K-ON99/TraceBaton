# Incremental review and session continuity

A baseline has two layers. Keep a **private** inventory and evidence map for comparison, and a **sanitized** narrative checkpoint for readers. Never upload raw state. Do not write either layer without an authorized destination. If there is no persistent storage, give the checkpoint in chat.

## No-script route

Check project identity, revision, worktree changes, scope and collection rules against the last checkpoint. Use a bounded local Git name-status comparison where safe, plus staged, unstaged and untracked inputs, external experiment records and submodule versions. Without Git compare trusted file inventories or revisit the cited sources. State exactly which changes are observable. When no reliable baseline exists, establish one and mark intervening history unknown.

Trace each change to the claims it supports and the claims that rely on those. Reopen affected workflows, recheck missing evidence and review new artifacts that might contradict a claim of absence. Carry forward only still-supported conclusions. If coverage changed materially, state the gap and rebuild that scope.

## Optional private helper

Use Python 3.10+ on a trusted, stable local filesystem. Run the trusted helper from the skill directory using isolated Python. Choose an approved project directory and an existing private sibling directory. In this example both are under a common parent and the shell starts in that parent. Replace `SKILL_DIR` with the actual skill path.

```sh
python -I -B SKILL_DIR/scripts/inventory.py project --exclude "restricted" --out state/before.json
python -I -B SKILL_DIR/scripts/inventory.py project --exclude "restricted" --previous state/before.json --claims state/claims.json --out state/after.json
```

The first command establishes a baseline. Run the second after a change. Omit `--claims` for a file-only diff. Use a fresh output path every time. Success prints counts, and errors exit nonzero. Do not reuse incomplete output from a failed run. The helper does not read Git, follow ordinary symlinks or reparse points, import source files or issue network requests. It never interprets file contents as commands.

- Use the smallest permissible root. Check exclusions **before** scanning. Built-in heuristics skip common credential names, hidden entries except `.github`, generated and vendor directory names, hard-linked files and special files. Some legitimate files can be missed. Inspect relevant safe omissions separately. Git ignore rules are not applied. Repeat `--exclude` for relative, case-sensitive shell patterns. Use `/` even on Windows. Patterns match entire paths and `*` can span separators. Matching a directory prunes it.
- Eligible files are read as bytes for SHA-256 up to `--max-bytes` per file (default 8 MiB). Use `0` to avoid hashing nonempty files. **Names, hashes and sizes can identify people or sensitive material.** Even ordinary filenames can contain secrets. The filters are heuristics. Avoid the helper entirely where scanning metadata is inappropriate. Use access-controlled storage and omit the inventory from reports.
- Use only trusted previous snapshots and claim maps. A version and scope fingerprint checks the resolved root, exclusions and size limit. It cannot detect an unrelated checkout replacing the same path. Review the revision yourself. Avoid concurrent changes, unusual mounts, untrusted filesystem aliases and network or cloud-backed trees. No transactional filesystem snapshot or security sandbox is provided.

## Link knowledge to evidence

Keep assertion text, confidence, locators and the last verification in the separate checkpoint. The optional claims file contains only opaque IDs, exact relative source paths, watch patterns for potential evidence and other IDs that a claim depends on. Example for a gain setting and its downstream output:

```json
{
  "C1": {"sources": ["settings.json"]},
  "C2": {"sources": ["main.py", "scale.py"], "depends_on": ["C1"]},
  "C3": {"watch": ["decisions/*.md"]},
  "C4": {"sources": ["old.md"]}
}
```

`C2` relies on `C1`. Watch patterns follow the same matching rules as exclusions. IDs must start with an ASCII letter and use at most 48 letters, digits, underscores or hyphens. Each claim must have at least one path, watch or anchored dependency. Use explicit evidence links. The helper cannot infer a semantic dependency from filenames.

## Reconcile the next snapshot

1. Review `changes.added`, `modified` and `deleted`. A rename appears as a deletion and an addition. Confirm continuity before transferring evidence. Mode changes count. `unavailable` means a previously visible path is now behind a skipped link or special entry. Resolve it before concluding removal. `unverified` includes every currently unhashed file, even if its size is unchanged.
2. Read `review.direct` and `missing_sources` first. Follow `downstream` transitively. Inspect `unmapped` changes for new components, conflicting evidence or unrecorded dependencies. Revisit the affected edges in the actual source. A changed hash does not establish a behavioral change.
3. Reconcile the narrative by claim ID. Retain, revise, retire or mark each affected assertion uncertain. Record old → new, reason, evidence, impact and next check. Keep observations from earlier runs attached to their original revision. Update the private claim map when dependencies change.
4. Recheck external inputs, history, skipped counts, missing files and previous unresolved items even on an empty diff. Carry pending checks forward until resolved. Promote the new state only after review. Preserve the prior baseline until the new state is usable.

The helper rescans eligible bytes to catch same-size edits with preserved timestamps. The incremental saving is in semantic rereading and revision of affected knowledge. For very large trees choose a smaller scope, lower the byte cap or use an existing trusted manifest.
