# Fluent 自动化交付说明

> 交付时间：2026-12-08 ｜ 适用机器：本机（Windows 11，用户名 sby）
> 目的：让 AI 助手（以及人）能在一台装了 ANSYS 的机器上，用统一接口查询、编写并执行 Fluent 命令。

---

## 1. 这套东西解决什么问题

以前操作 Fluent 有三个麻烦：

1. **命令记不住** —— TUI 路径、提示顺序、版本差异，写错一个参数整条 journal 就崩。
2. **AI 不懂 Fluent** —— 直接让模型写命令，它会编造不存在的语法。
3. **跑批没有记录** —— 手工敲参数、结果散落各地，复现困难。

现在提供两层能力：

- **一个 MCP 服务器**（本地 + 官方各一套），把 Fluent 操作封装成 AI 可调用的"工具"；
- **一个 Skill**（`fluent-cfd`），告诉 AI 什么时候用哪个工具、命令怎么写、收敛怎么判断。

AI 调用时的工具名形如 `mcp__fluent__batch`、`mcp__fluent-official__find_api`。

---

## 2. 交付清单

| 交付物 | 位置 | 说明 |
|---|---|---|
| 本地 MCP 服务器 | `E:\deepseek工作区\fluent-mcp\` | 12 个工具，零第三方依赖 |
| 官方 MCP 服务器 | 已装进 `.venv312`（`ansys-fluent-mcp 0.11.0`） | 24 个工具，settings 树检索/代码执行 |
| Skill | `%APPDATA%\dsh-desktop\harness\skills\fluent-cfd\` | 含 4 份参考手册 |
| 注册配置 | `...\harness\profiles\desktop\cordis.patch.yml` | 两条 MCP 条目 |
| 安装/卸载脚本 | `fluent-mcp\install.ps1` | 幂等，自动备份配置 |
| 路径配置 | `fluent-mcp\config.json` | Fluent / Workbench 安装路径 |
| 示例 journal | `fluent-mcp\examples\hello.jou` | 可直接套用的无头脚本模板 |
| 自测脚本 | `fluent-mcp\tests\smoke.py`、`tests\probe.py` | 协议层自检 |

---

## 3. 本机环境现状

| 组件 | 版本 / 路径 | 备注 |
|---|---|---|
| ANSYS | 2020 R2 | `E:\xinANSYS\ANSYS2020R2\ANSYS Inc\v202`，2026-12-08 安装完成 |
| Fluent | `v202\fluent\ntbin\win64\fluent.exe` | 已实测可跑 |
| Workbench | `v202\Framework\bin\Win64\runwb2.exe` | 已实测可开窗口 |
| Python（本地服务器用） | 3.9.13，`fluent-mcp\.venv39` | 底座 `D:\Program Files\Python39` |
| Python（官方服务器用） | 3.12.13，`fluent-mcp\.venv312` | 底座 `E:\deepseek工作区\tools\python\` |
| DSH Desktop | profile `desktop` | 两个 MCP 服务器均已注册 |

---

## 4. 怎么用

### 4.1 给人用（命令行）

```powershell
$fluent = 'E:\xinANSYS\ANSYS2020R2\ANSYS Inc\v202\fluent\ntbin\win64\fluent.exe'

# 1) 先打开 Workbench（它会把许可服务带起来）
& 'E:\xinANSYS\ANSYS2020R2\ANSYS Inc\v202\Framework\bin\Win64\runwb2.exe'

# 2) 再跑 journal
& $fluent 3ddp -g -t4 -i D:\cfd\run.jou
```

### 4.2 给 AI 用（MCP 工具）

对 AI 说"用 Fluent 跑一下这个算例"，它会自动走这个顺序：

```
status  →  knowledge / find_api  →  batch（或 launch）  →  汇报
```

手动调用示例：

```python
mcp__fluent__status()                     # 确认 Fluent 路径、已有会话
mcp__fluent__knowledge("mass flow outlet")# 查命令写法（离线可用）
mcp__fluent__batch(journal="D:/cfd/run.jou", processors=4, timeout_s=3600)
mcp__fluent-official__find_api("under-relaxation pressure")  # 查 settings 路径
```

### 4.3 工具选择原则

| 场景 | 用哪个 |
|---|---|
| 写/跑 journal、批处理、长任务 | `mcp__fluent__batch` |
| 查 TUI 命令、Scheme 写法、完整流程 | `mcp__fluent__knowledge` |
| 查 PyFluent settings 路径、枚举值 | `mcp__fluent-official__find_api` / `get_allowed_values` |
| 交互式建模、迭代、取残差 | `mcp__fluent__launch` + `tui`/`iterate`（**需 Fluent 2022 R2+**） |

---

## 5. 关键约束（务必先看）

### 5.1 许可证必须先起来

直接起 `fluent.exe` 时，如果 Ansys 许可服务没在跑，会报：

```
ANSYS LICENSE MANAGER ERROR: ANSYSLI exited or could not read server port ANSYSLI_DEMO_PORT.
Unexpected license problem; exiting.
```

**解决**：先启动 Workbench（或在已有的 Workbench 里提交作业），许可框架起来后再跑 `batch`。
这台机器上验证过：Workbench 一开，Fluent 立刻能跑；Workbench 关掉，许可服务随之 shutdown。

### 5.2 2020 R2 用不了 PyFluent

PyFluent（以及官方 MCP 的实时工具）要求 **Fluent 2022 R2 及以上**，因为需要 gRPC 服务端；2020 R2 没有。

所以在**当前机器**上：

- ✅ 可用：`batch`、`knowledge`、`find_api`、`get_help`、Workbench GUI
- ❌ 不可用：`launch` / `tui` / `iterate` / 官方 `connect` / `run_code`

想用交互式能力，只能装 2022 R2 以上的 Fluent。

### 5.3 TUI 提示顺序会随版本变

`/file/set-batch-options` 在 2020 R2 上有**四个**回答（少写一个会把下一行吃掉）：

```
/file/set-batch-options no yes yes no
```

遇到"提示式"命令，不要凭记忆拼参数：

1. 先用 `mcp__fluent__help(path=...)` 看当前版本的真实菜单；
2. 或在真实会话里跑一次，把 `session.jou` 里记录的应答顺序抄下来。

---

## 6. 已验证 / 未验证

**已验证（2026-12-08 实机）**

- Workbench 启动 20 秒出窗口，许可 `ANS_WB` 领取成功
- `fluent 3ddp -g -i journal` 启动、加载许可（4 路并行）、执行 journal、干净退出
- `mcp__fluent__batch` 端到端 **exit 0 / 40 s / 无错误行**
- MCP 协议握手、工具列表、离线知识检索、错误路径（两个服务器）
- 安装脚本：安装 / 重复执行 / 冲突拦截 / 卸载

**未验证**

- 真实算例的完整求解（当前没有 `.cas` 文件）
- PyFluent 实时会话（受 5.2 限制）
- 图形类命令 `/display/*`（需要图形驱动，无头模式下无效）

---

## 7. 常见故障

| 现象 | 原因 | 处理 |
|---|---|---|
| `ANSYSLI exited or could not read server port` | 许可服务没跑 | 先开 Workbench |
| `No Fluent launcher found` | 路径没被探测到 | 检查 `fluent-mcp\config.json` 的 `fluent_exe`，或设 `FLUENT_EXE` |
| `PyFluent is not importable` | 没装 `ansys-fluent-core` | 装到 `.venv312`，或改用 `batch` |
| TUI `invalid command` | 版本差异 | `mcp__fluent__help` 查真实菜单 |
| 命令卡住 / 吃掉了下一行 | 提示数量不对 | 数清楚提示个数，列表用 `()` 结束 |
| MCP 工具不出现 | 配置重复导致 serverName 冲突 | 见 8.2 |
| 中文路径日志乱码 | 控制台代码页问题 | 只影响显示，`log` 文件本身可用 |

---

## 8. 维护

### 8.1 改 Fluent 路径

编辑 [config.json](config.json) 的 `fluent_exe`，无需重启（下次调用生效）；`status` 会返回 `fluent_executable_source` 告诉你路径从哪一级解析来的。

### 8.2 重新安装 / 卸载

```powershell
# 安装（含官方服务器；探测不到官方包会自动跳过，不会写坏配置）
powershell -ExecutionPolicy Bypass -File .\install.ps1 -WithOfficial

# 卸载（移除两条 MCP 条目 + skill，配置自动备份）
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Uninstall
```

**注意**：`cordis.patch.yml` 里同一 `id` / `serverName` 只能出现一次，重复会让 MCP 加载失败、工具全部消失。安装脚本会拦截，但手工编辑时要小心。改完如果工具没恢复，重启 DSH Desktop 即可。

### 8.3 扩充命令知识库

编辑 `fluent_mcp\data\knowledge.json`，往 `commands` 数组加条目即可：

```json
{
  "id": "solve.dual-time-iterate",
  "name": "/solve/dual-time-iterate",
  "category": "solve",
  "syntax": "/solve/dual-time-iterate <steps> <max-iter>",
  "summary": "瞬态推进",
  "notes": "实测于 2020 R2"
}
```

改完跑一次自检：

```powershell
.\.venv39\Scripts\python.exe tests\smoke.py
```

### 8.4 自检清单

```powershell
.\.venv39\Scripts\python.exe tests\smoke.py                 # 本地服务器协议
.\.venv312\Scripts\python.exe tests\probe.py ansys.fluent.mcp  # 官方服务器工具清单
```

---

## 9. 目录结构

```
fluent-mcp/
├─ fluent_mcp/            本地 MCP 服务器源码
│  ├─ protocol.py         MCP 协议（标准库实现，无依赖）
│  ├─ tools.py            12 个工具定义
│  ├─ session.py          会话层（懒加载 PyFluent）
│  ├─ batch.py            无头批处理 + 路径探测
│  ├─ knowledge.py        知识库检索
│  └─ data/knowledge.json 52 条命令 + 4 套工作流
├─ skill/fluent-cfd/      可复制的 skill 源（SKILL.md + 4 份参考）
├─ examples/hello.jou     无头 journal 模板
├─ tests/                 自检脚本
├─ config.json            Fluent / Workbench 路径
├─ install.ps1            安装 / 卸载
└─ README.md              开发向说明（比本文档更技术）
```

---

## 10. 一句话总结

**Fluent 2020 R2 已装好并验证可用；AI 侧通过 `mcp__fluent__*`（12 工具）+ `mcp__fluent-official__*`（24 工具）操作，走 `batch` 跑 journal 这条路；用之前先开 Workbench 把许可服务带起来。**
