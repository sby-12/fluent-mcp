# 故障排查

## 启动类

**`PyFluent is not importable`**
当前解释器没装 `ansys-fluent-core`。安装：
```
uv pip install --python <venv>\Scripts\python.exe ansys-fluent-core
```
或者改走 `batch`（只要 `fluent.exe`）。

**`No Fluent launcher found`**
`batch` 找不到可执行文件。按顺序检查：
1. 环境变量 `FLUENT_EXE` 指向 `...\ANSYS Inc\v251\fluent\ntbin\win64\fluent.exe`；
2. `AWP_ROOT251` 是否存在；
3. `fluent` 是否在 PATH。

**`launch_fluent failed: ... license`**
- 残留进程占用 license：任务管理器结束 `fluent.exe` / `fl_mpi*.exe` / `cortex.exe`；
- 检查 `ANSYSLMD_LICENSE_FILE` 与 `LM_LICENSE_FILE`；
- 网络 license 服务器不可达时，先确认端口。

**启动卡在 connecting**
- 首次启动很慢（加载模型库），把 `start_timeout` 调到 300；
- 防火墙拦了本地 gRPC 端口时，用 `attach` 前先确认 port。

## 命令类

**`invalid command` / `The command ... is not available`**
版本差异。用 `help(path=...)` 列出当前版本真实子命令；不要照抄别版本的命令。

**提示顺序错（命令吃了后面的答案就往下跑）**
TUI 提示是位置参数。用 `settings` 代替，或者在真实会话里跑一次、看 `session.jou` 记录下来的应答顺序，再复制。

**`cx-gui-do` 报错 / GUI journal 跑不动**
GUI 录制的 journal 含 `(cx-gui-do cx-activate-item ...)`，无 GUI 必然失败。改成 TUI 全路径命令。

**中文或空格路径出错**
Fluent 对路径最稳的是纯英文无空格。把工作目录换到 `D:/cfd` 这类路径；必须带空格时用引号包住整段命令里的路径。

## 求解类

**残差反弹、发散**
1. 降松弛：`/solve/set/under-relaxation/pressure 0.3`，动量 0.5；
2. 瞬态降时间步（库朗数控制在 1~5）；
3. 改初始化：`hyb-initialization` → `fmg-initialization`；
4. 检查边界条件是否过约束（全压力入口/全壁面无出口）。

**残差走平但不收敛**
判断是真收敛还是停滞：看监测量（出口流量、平均温度）是否稳定。稳定即工程收敛，残差不必强求 1e-6。

**质量不守恒**
`/report/fluxes/mass-flow-rate` 看净流量；检查是否有未设的出口、多孔跳跃、源项。

**并行启动失败**
- 网格未分区：先 `/parallel/partition/...` 或在启动时让 Fluent 自动分区；
- `processors` 超过物理核数；
- 混合精度/版本不一致的 MPI。

## 后处理类

**surface 不存在**
`/surface/list-surfaces` 看名字；zone 边界要先 `/surface/zone-surface <name> <id>` 转成 surface。

**平均值为 0 或异常大**
- field 名与报告类型不匹配（area-weighted vs mass-weighted）；
- 单位为 mm 却按 m 输入；
- 该 surface 上没有数据（未读 data 文件）。

**导出的 CSV 空**
导出前确认字段已选、surface 非空；`/file/export/ascii` 的路径要可写。
