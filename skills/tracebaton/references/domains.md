# Follow the project’s actual interfaces

Choose only the applicable sections. Cross a boundary when the answer depends on it. In a monorepo, check the working directory at each boundary. Root and nested lockfiles can describe different environments.

## Python and scientific software

- Resolve `pyproject.toml` entry points, `__main__`, import roots and selected environments. Check for a `src/` layout, optional extras and test-only dependencies. Match declared Python versions to syntax and CI.
- Follow a real invocation through argument parsing, defaults, config overrides, transformation and output. Trace one invalid input through its error path. Check imports statically. Importing a package can run code.
- For notebooks, inspect code as text. Separate execution counts, cached outputs, environment metadata and currently reproducible cells. Check state carried across cells, relative paths and dataset version.

## React and TypeScript

- Identify the workspace, package manager evidence, lifecycle hooks, exact scripts and build mode. Trace HTML or framework entry → root render → route → component → hook or state → transport → response consumer. Resolve path aliases and generated clients before declaring a broken import.
- Compare data shapes against a fixture or server handler. Check development proxies, production base paths and build-time versus runtime settings. A mock response or type annotation cannot establish a live backend contract. Avoid copying environment values into the report.
- Distinguish type checks, static builds, browser behavior and deployment. Each has a different success signal.

## C, C++ and embedded projects

- Start at the selected CMake target, board environment, SDK manifest or build flags. Expand the relevant conditionals and included headers. Separate host simulation from target firmware, and generated pin definitions from the active board revision.
- Trace startup → loop, task or interrupt → buffer → conversion → consumer. Check sampling clock, blocking points, units, endianness and overflow. Map each signal by symbol, peripheral, direction and matching schematic net. Check bus addresses, voltage domains and revision conflicts where documented.
- Separate configured pins, drawing intent and verified physical wiring. Host tests establish only the logic exercised there. Never infer safe operating limits or a successful flash from a compiled binary.

## Robotics and ROS

- Determine ROS generation from the build system and imports. Trace package manifest → installed executable → launch arguments → namespace and remappings → node endpoints. Reconcile message type, direction, QoS, units, rates and clocks at both ends. Check lifecycle activation and conditional launch groups.
- Compare URDF or Xacro links, joint axes, TF frames and controller config. Check simulation time and calibration sources before correlating logs. A matching topic string alone cannot establish delivery.
- Distinguish a static match, recorded bag evidence, simulator run and live system. Keep machines idle. If launch or transforms are unresolved, specify the missing observation.

## Mechanical design and CAD

- Connect assembly and part revisions through BOM identifiers, drawing callouts, export records, fastener references and interface dimensions. Check units, coordinate systems, tolerances, material and revision at each mating surface.
- A filename, preview or export time cannot establish geometry or fit. If a trusted reader is available, record exactly which metadata, drawing sheets or geometry it exposed. For unsupported native CAD, STEP, meshes, scans or archives, report inventory only and request the smallest useful derivative such as a dimensioned PDF, neutral export or revision table.
- Keep revision conflicts and missing external part references explicit. Avoid claiming manufacturability or as-built dimensions without supporting evidence.

## Experiments and mixed archives

- Build one provenance chain from protocol and sample definition through instrument configuration, calibration, raw data, cleaning, analysis and figure or table. Check run IDs, units, inclusion rules, missing values, random seeds, aggregation denominator, uncertainty and train/test boundaries where relevant.
- Sample across revisions and outliers. Count documents by family. Compare the chosen data header, calculation and reported result. Check whether a raw-to-result join is unique. Keep a supplied summary distinct from independent recomputation and a physical replication.
- Check whether reused data support independent claims. If inputs, figure scripts, proprietary formats or calibration records are missing, name the earliest break. Ask for a de-identified subset, schema or export. Avoid individual rows, personal labels and unrestricted notebook output.
