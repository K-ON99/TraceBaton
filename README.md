# TraceBaton

**An Agent Skill for taking over an unfamiliar engineering or research project.**

[中文说明](#中文说明) · [Worked example](tests/README.md#worked-handoff) · [v0.2.0](https://github.com/K-ON99/TraceBaton/releases/tag/v0.2.0) · [MIT](LICENSE)

What actually runs? Which revision of the fixture produced this table? Which conclusions need another look after a one-line configuration change?

TraceBaton teaches an agent to follow evidence across code, data, documents and hardware records. It connects a claim to its source, shows which other claims depend on it, and leaves the next person a concrete check. It works without a specific model, commercial API, background service or database.

**Moving from v0.1.0?** ProjectDNA is now **TraceBaton**. Use `$tracebaton` and the folder `skills/tracebaton`. Existing snapshots still work in ordinary mode. To opt in to source tracing, start a separate baseline with `--trace`. The [original release](https://github.com/K-ON99/TraceBaton/releases/tag/v0.1.0) remains available.

## Try it

For an inspection without installation, download the [versioned source](https://github.com/K-ON99/TraceBaton/archive/refs/tags/v0.2.0.zip), open it separately from the target and ask an agent with file access to follow [SKILL.md](skills/tracebaton/SKILL.md). Keep the relative files together.

For [Codex](https://developers.openai.com/codex/skills/), place the **entire** `skills/tracebaton` directory in a supported skill location, such as `$HOME/.agents/skills/tracebaton` for personal use. Avoid overwriting an existing installation. The resulting entry point is `tracebaton/SKILL.md`. Select it with `$tracebaton`. For other [Agent Skills](https://agentskills.io/specification) hosts, import that same folder and use the host's invocation syntax.

```text
$tracebaton Take over ./bench in read-only mode. Trace one measurement from
input to plot. Give a new engineer the first check, evidence for each step,
and the three gaps that could change the result. Answer in one page.
```

## Choose the question

| Mode | Example request | What to expect |
| --- | --- | --- |
| First contact | Map this monorepo at standard depth. Ignore generated assets. | Active roots, stack signals, dependencies and one end-to-end trace |
| Deep dive | Why does the displayed value differ from the raw reading? | Transformations, units, configuration precedence and discriminating checks |
| Handoff | Prepare a maintainer's first day with the firmware and host tools. | Setup, build, test and operating evidence, revision conflicts and next tasks |
| Update | Compare the previous checkpoint with this checkout. | Added, changed and missing evidence, dependent conclusions and open risks |
| Resume | Continue the last experiment review using these notes. | Rechecked claims, unresolved decisions and the next safe action |

Specify the authorized roots, exclusions, audience, quick/standard/deep coverage and output format in ordinary language. The skill adapts to Python, React/TypeScript, C/C++, embedded boards, ROS, CAD/BOM records and experimental datasets. It can combine these perspectives for one system.

### What changes after a configuration edit?

In the [synthetic Python case](tests/README.md), `settings.json` changes the gain from 3 to 4. The source files stay identical. The agent can now revise the expected output from 21 to 28, keep the separate packaging note, and flag that the measurement unit is still unknown. A stale README points to a missing script. The handoff explains how to verify the real entry point.

Each high-impact statement is a **fact**, an **inference** with a check, or an **unknown** with the missing evidence. Run instructions distinguish observed results, declared commands, derived commands and blocked steps. Git changes can establish what changed. A recorded rationale is needed to establish why.

### Follow a change across sessions

Suppose a header disappears while the application stays untouched. Reading only the new tree would lose part of the evidence. With `--trace`, TraceBaton can use the previous snapshot to recover the first link and ask whether the recorded output still holds.

```mermaid
flowchart LR
    A["gain.hpp removed"] -->|"previous include"| B["readout.hpp"]
    B -->|"current include"| C["app.cpp"]
    C -->|"evidence for"| D["A · Entry point"]
    D -->|"supports"| E["B · Expected output"]
```

Arrows above show possible impact. Each static link includes the source line to check. Both claims stay pending across an empty diff. A reviewer can close them after checking the evidence. See the [repeatable walkthrough](tests/README.md#resuming-a-review).

## Private incremental review

The optional [inventory helper](skills/tracebaton/scripts/inventory.py) uses Python 3.10+ and the standard library. From this repository, with a separate authorized project and an existing private state directory, run:

```sh
python -I -B skills/tracebaton/scripts/inventory.py ../bench --trace --claims ../state/claims.json --out ../state/before.json
python -I -B skills/tracebaton/scripts/inventory.py ../bench --trace --claims ../state/claims.json --previous ../state/before.json --out ../state/after.json
```

Create the optional claim map using the [schema and example](skills/tracebaton/references/updates.md) or omit `--claims` from both commands. The helper compares relative paths, modes, sizes and bounded SHA-256 digests. Check `trace.affected` for possible consumers, `review` for this round's impact and `checkpoint.pending` for outstanding claims. After verification, `--reviewed ID` records a completed check on the next scan. Without Python, compare the prior checkpoint, working tree and available Git records manually.

Source tracing is optional. Omit `--trace` from both commands to skip parsing. It covers selected Python imports and file literals, relative JS/TS imports and quoted C/C++ includes in UTF-8 files up to 256 KiB. Check each candidate against the active configuration. Dynamic imports, aliases, external toolchains and runtime behavior need separate evidence.

**Keep the snapshots private.** Paths, sizes and hashes can be identifying. Default filters miss some sensitive names and skip some useful files. They do not honor `.gitignore`. Inspect exclusions first and restrict the root or add `--exclude` patterns. Never publish raw state. The helper rescans eligible files. Files above 8 MiB by default remain unverified. There is no continuous watcher.

## Boundaries and verification

- Read-only by default. Reports stay in chat unless an external destination is authorized. Project code, builds, deployments, devices and embedded instructions are never executed by the helper. An agent still needs appropriate permissions and isolation.
- A filename is a lead. Without a suitable reader, proprietary CAD, scans, archives and binary data remain inventory entries. Static analysis cannot certify physical wiring, calibration, live message delivery or an experiment.
- Use `python -B -m unittest discover -s tests -v` for offline checks. [Reproduce all five cases](tests/README.md), including independent agent prompts, expected results and optional build checks.

## 中文说明

**TraceBaton 是一个帮助人和智能体接手陌生科研与工程项目的开源 Skill。** 它从一个具体问题出发，沿着代码调用、配置覆盖、数据处理、图纸版本和实验记录寻找证据，说明哪些结论成立、哪些需要验证、下一步应该做什么。

**从 v0.1.0 升级**　原 ProjectDNA 已更名为 TraceBaton。新版目录为 `skills/tracebaton`，调用名为 `$tracebaton`。原有快照可以按原模式继续比较。要启用源码追踪，请保留旧记录，另建带 `--trace` 的基线。

### 安装与调用

下载 [v0.2.0 源码](https://github.com/K-ON99/TraceBaton/archive/refs/tags/v0.2.0.zip) 并解压。临时使用时，直接让能访问文件的智能体按 [SKILL.md](skills/tracebaton/SKILL.md) 分析指定项目。需要在 Codex 中长期使用时，将完整的 `skills/tracebaton` 文件夹放到支持的技能目录，例如 `$HOME/.agents/skills/tracebaton`，已有同名目录时先核对内容。其他兼容 Agent Skills 的智能体可导入同一文件夹。

```text
$tracebaton 首次接手 ./bench，只读检查。用一页中文说明程序入口、依赖、
一条端到端数据流和最值得先核对的问题。每个关键结论附证据。

$tracebaton 深入追踪表 1 从原始 CSV 到分析脚本的计算过程。
区分已有数据能复算的部分与必须重新做实验的部分，排除 private 目录。

$tracebaton 结合上次交接和当前仓库更新进度。说明哪些结论已经失效、
哪些仍可信，列出下个会话可以直接开始的第一项检查。
```

### 按项目选择分析路径

- **初次接手和深度理解**。从实际入口、构建目标、接口和实验产物出发。软件追到函数和配置，机器人追到话题、命名空间和重映射，机械与科研项目追到物料表、图纸版次、校准记录和原始数据。
- **交接与持续协作**。结合 Git 和决策记录，区分事实、推断、未知。区分实测通过、文档声明、根据代码推导和当前受阻的运行步骤。按接手者需要输出定位、操作、预期结果和未决问题。
- **进度更新**。可选的 Python 3.10+ 标准库脚本比较新旧快照，通过明确记录的依赖追踪受影响的结论。例如增益从 3 变成 4 时，即使主程序没有改动，预期输出也会从 21 变成 28。智能体据此复核相关结论。参见[增量操作和映射示例](skills/tracebaton/references/updates.md)。

### 使用边界

**新增的依赖追踪与跨会话复核**　获得读取源码的许可后，每轮扫描都可加上 `--trace`。例如底层头文件被删除时，脚本会结合新旧快照，找出可能受影响的上层文件和对应行号。结合 `--claims`，即使下一轮没有文件变化，`checkpoint.pending` 也会保留未核实的结论。核实并记录结果后，可在下一次扫描使用 `--reviewed ID` 确认。脚本会拒绝关闭本轮重新受到影响的结论。

源码追踪只处理不超过 256 KiB 的受支持 UTF-8 源文件，覆盖部分 Python 导入与路径、JS/TS 相对导入及 C/C++ 引号头文件。静态匹配只能提供线索，仍需核对实际运行配置。

默认只读，在对话中返回结果。未经授权不改源文件、不运行项目、不连接实物。快照只能保存在分析目录外，文件名和哈希也可能敏感，请预先排除隐私目录。脚本不读取 Git 忽略规则，默认超过 8 MiB 的文件标为无法完整核验。缺少相应读取工具时，原生 CAD、扫描件和二进制文件只登记存在性，不能据此确认几何、接线或实验结果。

全部测试使用合成项目。运行 `python -B -m unittest discover -s tests -v`，或查看[五类测试案例、人工验收与交接样例](tests/README.md)。

## Repository layout / 目录结构

```text
skills/tracebaton/
  SKILL.md              Entry point and safety boundaries
  agents/openai.yaml    Optional Codex UI metadata
  references/           Evidence, domains, handoffs and updates
  scripts/inventory.py  Private snapshots, static links and review checkpoints
tests/
  scenarios.py          Five synthetic project generators
  test_tracebaton.py    Offline integration checks
  README.md             Reproduction steps and review rubric
LICENSE                 MIT
```
