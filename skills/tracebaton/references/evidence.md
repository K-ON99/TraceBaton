# From a file tree to defensible claims

## Establish what is in scope

Record an alias for each root, revision if available, local changes relevant to the question, requested exclusions and inspection depth. Never print machine-specific prefixes. Look for manifests inside subdirectories, mutually exclusive profiles, submodules, Git LFS pointers, generated trees, vendored code and fixtures. A copied example or old export may describe a different system.

Use names to pick the next file. A manifest signals a possible stack. Check the selected target, import or include chain, lockfile and an actual consumer before calling it active. Sample repetitive archives by family, revision and anomalies. Say how many items were inspected out of the eligible set and why. Keep negative findings bounded to that search.

## Record a small graph

Give durable conclusions short IDs such as `C1`. For each, retain the assertion, status, revision, safe evidence locators, related claim IDs and the check that could overturn it. Use relative path plus line range or symbol, config key, sheet and cells, drawing revision and callout, or commit and changed path. Include units and active conditions. Never copy an entire log to prove one point.

| Status | Minimum support | Example |
| --- | --- | --- |
| Fact | Direct observation with a locator and its limits | `app.py:main` passes the configured value to `filter.py:smooth`. |
| Inference | A chain of facts and a check that distinguishes alternatives | The filter likely reduces display jitter. Compare raw and displayed traces at the same timestamps. |
| Unknown | State the gap, consequence and smallest resolving check | The sample rate on the device is unknown. Obtain a timestamped capture before interpreting the window in seconds. |

For each important edge, inspect the caller and callee, writer and reader, publisher and subscriber, or part number and assembly reference. Match exact names after resolution, types, units, shapes, timing and profile. Note adapters and missing links. If a topic is advertised but no receiver is in scope, draw an open end. Label speculative edges even in diagrams.

## Recover a usable command

Work backward from an observable result. Cross-check task definitions, packaging entry points, workspace selector, CI steps, tests, service files, Docker build context and prose. Determine working directory, toolchain, pinned versus allowed versions, dependencies, parameter sources, required inputs and expected success signal. Check that scripts and targets exist. Identify configuration precedence through the code path.

Use these labels independently of claim confidence.

- **Observed** means an authorized run produced a stated result. Give the environment, exact safe command, exit status and observation. A historical CI run only proves its own revision.
- **Declared** means a project artifact specifies it. Cite it and mark execution unverified. Review lifecycle scripts and wrappers before suggesting use.
- **Derived** means the command follows from inspected entry points or tests. Explain the derivation and missing validation.
- **Blocked** means a prerequisite, target or permission is missing. Say what to resolve. Never substitute a conventional command without evidence.

Cover setup, build, run, tests and deployment only as applicable. Include safe placeholder names for required settings. Mark risky actions and omit executable deployment or device instructions when the intended target or authorization is unclear. Keep contradictory instructions visible. An old README and a current manifest may describe different versions.

## Recover history without inventing intent

When local Git is available, start with a bounded, path-specific view. For example, in a trusted checkout:

```sh
git --no-pager rev-parse --verify HEAD
git --no-pager rev-parse --is-shallow-repository
git --no-pager log -n 12 --format="%h %cs" -- path/to/module
git --no-pager diff --no-ext-diff --no-textconv --name-status OLD NEW -- path/to/module
```

Use trusted Git tooling with optional locks, hooks, external helpers and lazy network fetches disabled where applicable. Skip Git commands for untrusted configuration if isolation is unavailable. Review safe local working-tree changes and untracked inputs separately. A commit range omits both. Never expose raw author data, remote URLs or unscreened patch text.

Find the earliest relevant behavior change in the inspected history. Compare the parent and child, then look for a decision record or sanitized explanation in the same context. Separate what changed, stated motivation, inferred consequence and current validity. File times, branch names and commit order alone cannot prove intent, dates of experiments or completion. Without history, describe the current state and label the timeline unknown.
