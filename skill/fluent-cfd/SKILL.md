---
name: fluent-cfd
description: 用 MCP 工具控制 Ansys Fluent 做 CFD 工作：启动/连接会话、跑 TUI 命令与 Scheme、读写 case/data、设模型与边界条件、迭代求解、批处理 journal、检索 Fluent 命令手册。涉及 Fluent、CFD 仿真、网格/求解/后处理、.cas/.dat/.jou 时使用。
whenToUse: 用户要求运行、设置、调试或自动化 Ansys Fluent 仿真，或需要查询 Fluent TUI 命令、Scheme 表达式、journal 写法、批处理命令行参数时。
---

# 控制 Ansys Fluent

所有工具都在 `mcp__fluent__*` 命名空间下。核心思路：**先查命令，再开会话，一条命令一次调用，最后关会话**。

## 0. 先探环境（每次都做）

1. `mcp__fluent__status` —— 返回已有会话、`fluent_executable` 和它的来源（`config.json` / `FLUENT_EXE` / `AWP_ROOT*`）。
2. 若 `fluent_executable` 为 `null`：本机没装或没配，只能写脚本交付，不能真跑。
3. PyFluent 不可用（`launch` 报错）时：改用 `mcp__fluent__batch`，它只需要 `fluent.exe`。
4. **PyFluent 只支持 Fluent 2022 R2 及以上**。2020 R2 这类老版本没有 gRPC 服务端，`launch`/`tui`/`iterate`/官方 `connect` 全都用不了，只能用 `batch` 跑 journal。
5. **许可证**：直接起 `fluent.exe` 前，Ansys 许可服务必须在跑（通常先打开 Workbench）。否则报
   `ANSYSLI exited or could not read server port ANSYSLI_DEMO_PORT`，这不是安装或工具链问题。

## 0.5 两套栈：官方 PyFluent-MCP vs 本地 fluent-mcp

| | 官方 `mcp__fluent-official__*` | 本地 `mcp__fluent__*` |
|---|---|---|
| 项目 | [ansys/pyfluent-mcp](https://github.com/ansys/pyfluent-mcp) | 本仓库 |
| 强项 | settings schema 检索（`find_api`/`get_state`/`probe_path`）、命名对象、沙箱 `run_code`、`mesh_quality`、`compare_files` | TUI/Scheme、journal 回放、无头 `batch`、离线命令检索 |
| 工具数 | 24（0.11.0，协议 2025-06-18） | 12 |
| 要求 | Python 3.12+、`ansys-fluent-mcp`、实时工具另需 `ansys-fluent-core` + 有 license 的 Fluent | Python 3.9+；`batch` 只要 `fluent.exe` |

选择顺序：

1. **两套都在**：建模设置走官方（`connect` → `find_api` → `validate_code` → `run_code`），TUI/批处理/查手册走本地（`tui`/`batch`/`knowledge`）。两套各自持有自己的 Fluent 连接，**不要用两套去操作同一个 Fluent 进程**。
2. **只有本地**：全部用 `mcp__fluent__*`，见下文。
3. **都没有**：只交付 journal 脚本，不要假装跑过。

能力对照：

| 要做的事 | 官方工具 | 本地工具 |
|---|---|---|
| 连接/挂接 | `connect` / `disconnect` | `launch` / `attach` / `shutdown` |
| 查设置路径 | `find_api` / `get_help` / `probe_path` | `help` / `knowledge` |
| 读设置 | `get_state` / `get_targeted_context` | `settings(action="get")` |
| 改设置 | `validate_code` + `run_code` | `settings(action="set")` / `tui` |
| 网格质量 | `mesh_quality` | `tui("/mesh/check")` |
| 迭代 | `run_code`（`run_calculation`） | `iterate` |
| 出图 | `screenshot` | `/display/save-picture`（需图形驱动） |
| 对比 case | `compare_files` | 无（用 batch 分别跑） |

## 1. 会话生命周期

```
launch(dimension="3d", precision="double", processors=8, mode="solver",
       case="D:/cfd/a.cas.h5", ui_mode="no_gui")
→ {"session": "fluent-xxxx", ...}
```

- `mode`: `solver`（默认）/ `meshing`（Fluent Meshing）/ `pure-meshing`。
- `ui_mode="no_gui"`：无显示器、批处理、服务器上必须用。
- `processors`：即 `-t`，并行进程数；>1 时需要 mesh 已在 case 里分好区。
- 只在需要复用同一进程时多开会话；每个会话独占一个 license。
- 结束必须 `mcp__fluent__shutdown`（`force=true` 仅用于卡死）。
- 已存在的 Fluent gRPC 服务：用 `attach(server_info="...")` 或 `attach(ip, port)`，不要重复 launch。

每个会话自动把执行过的命令写进 `.fluent-mcp/sessions/<name>/session.jou`，成功路径可直接复用作 journal。

## 2. 命令怎么写（最容易出错的地方）

**用菜单全路径，不要用 GUI journal。** `-g` / `no_gui` 下 `(cx-gui-do ...)` 一定失败。

- 固定参数命令：一条写全，如 `/solve/iterate 200`、`/file/read-case D:/cfd/a.cas.h5`、`/mesh/check`。
- 别名可用：`rc` `rcd` `wc` `wd` `wcd` `it`。
- 有交互提示的命令：把答案按**提示顺序**写在同一个字符串里，列表用 `()` 结束，例如
  `/define/boundary-conditions/set/velocity-inlet inlet () temperature no 293.15`
  —— 提示顺序随版本和模型变化，**不要凭记忆猜**。
- 边界条件、材料、求解器设置这类强类型对象：**优先 `mcp__fluent__settings`**，不要拼 TUI 提示序列。
- 不确定某版本有没有这个命令：先 `mcp__fluent__help(path="define/models/viscous")`，它会返回该版本真实的子命令与一行说明。
- 命令语法不确定：先 `mcp__fluent__knowledge("mass flow outlet")`，离线、无需会话。

Scheme 用 `mcp__fluent__scheme`：
`(rpgetvar 'mom/relax)` 读、`(rpsetvar 'mom/relax 0.5)` 写、`(ti-menu-load-string "/report/system/proc-stats")` 跑 TUI 并拿回文本。

## 3. settings 路径

`mcp__fluent__settings(path, action)`：
- `action="get"` 先看对象状态，返回里就是合法子项，用来**探路**。
- `action="set"`：标量直接赋；带名称的 zone 先取出来再赋 dict。

```
settings("setup.boundary_conditions", "get")          # 看有哪些类型
settings('setup.boundary_conditions.velocity_inlet["inlet"]', "get")
settings('setup.boundary_conditions.velocity_inlet["inlet"]', "set",
         {"momentum": {"velocity": {"value": 5}}})
settings("setup.models.viscous", "set", {"model": "k-omega", "k_omega_model": "sst"})
settings("solution.controls", "get")
```

树结构会变，所以每次先 `get`，别硬编码路径。

## 4. 求解与判据

- 稳态：`mcp__fluent__iterate(iterations=200)`；瞬态：`iterate(time_steps=100, inner_iterations=20)`。
- 返回值里有 `residuals`（残差摘要）。**收敛看残差趋势 + 监测量稳定 + 守恒**，不能只看工具返回 ok。
- 守恒校验：`tui("/report/fluxes/mass-flow-rate")`。
- 发散先降松弛：`tui("/solve/set/under-relaxation/pressure 0.3")`，再降时间步/换初始化。
- 长任务用 `batch`，别让一次调用挂几十分钟。

## 5. 批处理

```
batch(journal="D:/cfd/run.jou", processors=16, timeout_s=7200)
→ exit_code / duration_s / log / errors / tail
```

`errors` 是从日志里筛出的可疑行，`log` 是完整 transcript 路径——需要更多信息就再读文件，不要重复要输出。`commands=[...]` 可直接给若干行，会自动写成 journal。

## 6. 常见故障速查

| 现象 | 处理 |
|---|---|
| `PyFluent is not importable` | 装 `ansys-fluent-core`，或改走 `batch` |
| `license` 报错 / 起不来 | 杀掉残留 `fluent.exe` 进程，确认 `ANSYSLMD_LICENSE_FILE` |
| `cx-gui-do` 无效 | 用了 GUI journal，改 TUI 全路径 |
| TUI 命令 `invalid command` | 版本差异，用 `help` 查真实菜单 |
| 边界条件设置后没生效 | 检查 zone 名/ID 与 `define/boundary-conditions/list-zones` |
| 并行启动失败 | mesh 未分区或 `processors` 超过机器核数 |
| 中文路径读写失败 | 工作目录换纯英文路径，case 名避免空格 |

## 参考文件

- `references/tui-cheatsheet.md` —— 按功能分类的 TUI 命令速查
- `references/pyfluent-settings.md` —— settings 树常用路径、rp 变量、启动参数
- `references/workflows.md` —— 稳态/瞬态/批处理完整 journal 范例
- `references/troubleshooting.md` —— 报错逐条排查
- `references/ansys-2020r2-batch-cookbook.md` —— **2020 R2 真机实测手册**：逐条验证过的提示序列（模型开关/材料/热源/监测/离散格式编号）、空行与中文路径陷阱、熔化对流发散处置、断点续算

需要更深的手册原文时，用 `mcp__fluent__knowledge` 检索，或查 Ansys Fluent Text Command List（对应版本）。
