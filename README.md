# fluent-mcp

零第三方依赖的 MCP 服务器 + AI skill，用 journal / TUI 批处理驱动 Ansys Fluent，让 AI 助手可以直接完成 CFD 建模、求解与后处理。

**English summary**: A zero-dependency MCP server plus an agent skill that drive Ansys Fluent through journal/TUI batch automation. Ships an offline command knowledge base (64 entries), a field-tested ANSYS 2020 R2 batch cookbook, and a full PCM battery-thermal-management reproduction case (4×4 18650 module, 3C discharge). Complements the official [ansys/pyfluent-mcp](https://github.com/ansys/pyfluent-mcp) for legacy releases (pre-2022 R2) where PyFluent/gRPC is unavailable.

## 特性

- **12 个 MCP 工具**：启动/关闭会话、执行 TUI 命令、跑 journal 批处理、查询知识库等
- **离线命令知识库**（`fluent_mcp/data/knowledge.json`）：64 条 TUI 命令条目 + 5 个 workflow，其中 12 条为 **ANSYS 2020 R2 真机实测**沉淀（含每个交互提示的行数与默认值）
- **fluent-cfd skill**（`skill/fluent-cfd/`）：AI 助手操作 Fluent 的完整方法论，含 5 份参考手册
- **完整复现案例**（`examples/pcm-btms-4x4/`）：4×4 18650 电池模组 + RT44HC 相变材料 3C 放电热管理仿真（对照文献 DOI: 10.1016/j.est.2025.116141）
- 纯标准库实现，PyFluent 可选（有则用，无则走 batch journal）

## 与官方 ansys/pyfluent-mcp 的关系

官方方案依赖 PyFluent（gRPC），**需要 Fluent 2022 R2 或更新版本**。本项目为旧版本（已在 2020 R2 实测）提供可用的自动化路径：

| 能力 | 2020 R2 | 2022 R2+ |
|---|---|---|
| batch journal / 知识库 | ✅ 实测可用 | ✅ |
| launch / 交互式 TUI 会话 | ❌（无 gRPC） | ✅（配合 PyFluent） |

## 安装

```powershell
# Windows：一键安装脚本
.\install.ps1

# 或手动：
pip install -e .
cp config.example.json config.json   # 编辑填入你的 fluent.exe 绝对路径
```

`config.json` 示例：

```json
{
  "fluent_exe": "E:/ANSYS/ANSYS Inc/v202/fluent/ntbin/win64/fluent.exe",
  "default_dimension": "3d",
  "default_precision": "double",
  "default_processes": 4
}
```

> ⚠️ 2020 R2 注意：许可服务可能依赖 Workbench 进程存活，跑批处理时保持 Workbench 打开。

## 快速上手

### 跑一个 journal 批处理

```bash
python examples/run_batch.py examples/hello.jou 4 10800
#                    journal 路径      核数  超时秒数
```

### 查询知识库

```python
from fluent_mcp import knowledge
knowledge.search("solidification")   # 找熔化凝固模型相关命令
```

### 给 AI 助手装 skill

把 `skill/fluent-cfd/` 整个目录复制到你的 agent 的 skills 目录。SKILL.md 内含 5 份参考手册：

- `tui-cheatsheet.md` — TUI 命令速查
- `workflows.md` — 标准仿真流程
- `troubleshooting.md` — 常见报错处置
- `pyfluent-settings.md` — PyFluent 设置对照
- **`ansys-2020r2-batch-cookbook.md` — 2020 R2 真机实测手册**（每个交互提示序列、发散处置 playbook、中文路径陷阱）

## 案例：PCM 电池热管理复现

`examples/pcm-btms-4x4/` 复现了 4×4 18650 模组 + PCM RT44HC 在 3C 放电下的热管理（文献：J. Energy Storage, DOI 10.1016/j.est.2025.116141）：

| 指标 | 本案例 | 文献值 | 评价 |
|---|---|---|---|
| 最高温度 Tmax | 321.0 K | 316–318 K | 偏热 ~3 K |
| 最大温差 ΔT | 2.01 K | 2–3 K | ✅ 吻合 |
| 熔化分数 φ | 0.267 | 0.5–0.8 | 熔化偏慢（网格 3.7 万 vs 文献 28 万） |

运行方法见 `examples/pcm-btms-4x4/README.md`。中途发散后从断点续算的完整处置过程记录在 cookbook §9。

## 目录结构

```
fluent_mcp/            MCP 服务器（零依赖，纯标准库）
  data/knowledge.json  离线 TUI 命令知识库（64 条 + 5 workflows）
skill/fluent-cfd/      AI skill（SKILL.md + 5 份参考手册）
examples/              hello.jou / run_batch.py / pcm-btms-4x4 案例
docs/usage-zhCN.md     中文使用说明
tests/                 smoke / probe 测试
```

## 许可证

MIT © 2026 sby-12
