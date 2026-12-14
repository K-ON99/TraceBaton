# Make a handoff actionable

Start with the decision the reader can safely make now. Prefer a short answer to a narrow question. For a new maintainer, lead with a first successful check. For a researcher, lead with the strongest reproducible result and where its provenance ends. For another agent, include stable claim IDs, scope, outstanding work and boundaries on actions.

Select the pieces the reader needs.

- **Orientation** — scope, tested or inspected revision, exclusions, relevant roots, their responsibilities and what is currently working.
- **One trace** — a concrete input, components and contracts, resulting artifact, evidence at each transition and any unresolved boundary. Use a diagram only if it clarifies branching, timing or interfaces.
- **First check** — directory, prerequisites, command status, safe inputs, expected observation and a diagnostic if it fails. Distinguish setup, tests and actual operation. Give deployment evidence only where it exists.
- **Change context** — what changed, which decisions have supporting records, current blockers and claims that have gone stale.
- **Next move** — order gaps by impact and uncertainty. For each important unknown give the smallest check, the outcome that would settle it and who or what can supply it. Ask the original developer only questions the artifacts cannot resolve.
- **Checkpoint** — keep a short, sanitized continuation note with revision, accepted claims, unresolved alternatives, last verified result, next action and constraints. Store private snapshot locations separately. Never promote a prior agent's assertions solely because they were recorded.

## Example of a narrow handoff

Synthetic scenario with a logger and an analysis notebook.

> **Decision.** Do not combine the two runs yet. The second run lacks a documented time unit.
>
> **Fact C1.** The exporter labels the first column `time_ms` (`logger/export.cpp:write_header`). **Fact C2.** The notebook divides that column by 1,000 before plotting (`analysis.ipynb`, cell tagged `time-axis`). Only the first run has the expected header.
>
> **Inference C3.** A different exporter may have produced the second run. Check its recorded firmware revision against the header change. Manual relabeling could produce the same discrepancy.
>
> **Unknown.** The second run's unit remains unresolved. Obtain the acquisition settings or compare a known-duration interval with the recorded ticks. If the ticks are seconds, applying the notebook conversion would shrink the time axis by a factor of 1,000.
>
> **Resume.** Recheck C1 and C2 after the next export. No notebook was executed and no data was edited.

Before delivery, trace the most consequential claim back to its evidence. Check that the first action is feasible, observations cannot be mistaken for planned work, and the reader knows where a conclusion ends. Remove private filenames, local paths, sensitive examples and raw logs.
