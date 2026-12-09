# Fluent TUI 速查（solver 模式）

约定：`<...>` 是必填参数，`[a|b]` 是选项，`...prompts...` 表示交互提示需要按顺序补全。
带 ⚠ 的是提示顺序随版本/模型变化的命令——优先用 `settings` 工具。

## 文件

| 命令 | 作用 |
|---|---|
| `/file/read-case <f>` (`rc`) | 读 case |
| `/file/read-case-data <f>` (`rcd`) | 同时读 case + data |
| `/file/read-data <f>` (`rd`) | 只读 data |
| `/file/read-mesh <f>` (`rm`) | 读 .msh 网格 |
| `/file/write-case <f>` (`wc`) | 写 case |
| `/file/write-data <f>` (`wd`) | 写 data |
| `/file/write-case-data <f>` (`wcd`) | 写 case+data（最常用） |
| `/file/read-journal <f>` | 在会话里回放 journal |
| `/file/start-transcript <f>` | 开始记录 transcript（批处理必需） |
| `/file/stop-transcript` | 停止记录 |
| `/file/set-batch-options no yes yes` | 不确认覆盖 / 隐藏提问 / 出错退出 |
| `/file/import/<fmt>` | 导入第三方网格（cgns/icem-cfd/gambit/nastran/abaqus/ansys） |
| `/file/export/<fmt>` | 导出结果（ascii/cgns/ensight/tecplot/fieldview） |

文件名后缀决定格式：`.cas/.dat`（旧）与 `.cas.h5/.dat.h5`（CFF），不要混用。

## 网格

| 命令 | 作用 |
|---|---|
| `/mesh/check` | 网格统计、最小正交质量、最大偏斜（**求解前必做**） |
| `/mesh/scale 0.001 0.001 0.001` | 单位换算（mm→m） |
| `/mesh/modify-zones/list-zones` | 列出 zone ID 和类型 |
| `/mesh/modify-zones/zone-name <id> <name>` | 改 zone 名 |
| `/mesh/repair-improve/...` | 修补网格 |
| `/mesh/polyhedra/...` | 转为多面体网格 |

## 物理模型

| 命令 | 作用 |
|---|---|
| `/define/models/solver/pressure-based` | 压力基（不可压首选） |
| `/define/models/solver/density-based` | 密度基（可压/高马赫） |
| `/define/models/energy` | 能量方程开关 |
| `/define/models/viscous/laminar yes` | 层流 |
| `/define/models/viscous/ke-standard yes` | k-ε 标准 |
| `/define/models/viscous/ke-realizable yes` | k-ε realizable（内流常用） |
| `/define/models/viscous/kw-sst yes` | k-ω SST（分离流、外流常用） |
| `/define/models/viscous/spalart-allmaras yes` | SA |
| `/define/models/viscous/near-wall-treatment/...` | 近壁处理 |
| `/define/models/multiphase/...` | 多相流（VOF/mixture/eulerian） |
| `/define/models/dpm/...` | 离散相 |
| `/define/models/species/...` | 组分输运 |
| `/define/models/radiation/...` | 辐射 |

## 边界条件与材料

| 命令 | 作用 |
|---|---|
| ⚠ `/define/boundary-conditions/<type> <zone> ...` | 设边界值（提示顺序敏感） |
| `/define/boundary-conditions/list-zones` | 列 zone |
| `/define/boundary-conditions/copy-bc` | 复制边界条件 |
| `/define/boundary-conditions/operating-pressure <Pa>` | 操作压力 |
| `/define/materials/list-materials` | 列材料 |
| `/define/materials/database` | 从材料库复制 |
| ⚠ `/define/materials/change-create` | 改/建材料（提示多） |
| `/define/profiles/read <f>` | 读 profile |
| `/define/units pressure "Pa"` | 单位（token 要引号） |
| `/define/user-defined/compiled-functions/compile <f>` | 编译 UDF |
| `/define/user-defined/interpreted-functions <f>` | 解释 UDF |
| `/define/dynamic-mesh/controls/dynamic-mesh yes` | 开动网格 |

## 求解

| 命令 | 作用 |
|---|---|
| `/solve/initialize/initialize-flow` | 入口值初始化 |
| `/solve/initialize/hyb-initialization` | 混合初始化（**最常用**） |
| `/solve/initialize/fmg-initialization` | FMG 初始化（大网格） |
| `/solve/iterate <n>` (`it`) | 稳态迭代 n 步 |
| `/solve/dual-time-iterate <steps> <inner>` | 瞬态推进 |
| `/solve/set/time-step <s>` | 时间步长 |
| `/solve/set/under-relaxation/<eq> <v>` | 松弛因子（pressure/momentum/k/epsilon/omega/energy…） |
| ⚠ `/solve/set/discretization-scheme/<eq> <id>` | 离散格式（按提示的数字 id） |
| `/solve/monitors/residual/print yes` | 打印残差 |
| `/solve/monitors/residual/convergence-criteria/continuity 1e-4` | 收敛标准 |
| `/solve/monitors/surface/add` | 加监测量（出口流量、平均温度） |
| `/solve/set/equations` | 查看方程开关 |
| ⚠ `/solve/patch` | 打补丁初始化 |
| `/solve/execute-commands/add-edit` | 每 N 步执行 journal 片段 |

## 报告与后处理

| 命令 | 作用 |
|---|---|
| ⚠ `/report/surface-integrals/mass-flow-rate <zones> ()` | 面质量流量 |
| ⚠ `/report/surface-integrals/area-weighted-avg <zones> () <field> ()` | 面平均 |
| `/report/volume-integrals/volume <zones> ()` | 体积 |
| `/report/fluxes/mass-flow-rate` | 净质量流量（守恒校验） |
| `/report/forces/wall-forces` | 壁面力/力矩 |
| `/report/reference-values/compute` | 参考值（力系数用） |
| `/report/system/proc-stats` | 并行进程统计 |
| `/surface/plane <name> <axis> <coord>` | 建平面 |
| `/surface/iso-surface <name> <field> <val>` | 建等值面 |
| `/surface/zone-surface <name> <id>` | 边界转 surface |
| `/display/contour <field> <surfaces>` | 云图（需要图形驱动） |
| `/display/save-picture <f.png>` | 存图 |

## 并行与退出

| 命令 | 作用 |
|---|---|
| `/parallel/timer/usage` | 并行计时 |
| `/exit` 或 `/exit yes` | 退出（journal 末尾 `exit` + `yes`） |

## Scheme 常用

```scheme
(ti-menu-load-string "/report/system/proc-stats")  ; 跑 TUI 并取回文本
(rpgetvar 'mom/relax)                              ; 读求解器变量
(rpsetvar 'mom/relax 0.5)                          ; 写求解器变量
(rp-var-object 'mom/relax)                         ; 变量对象与默认值
(display "checkpoint")                             ; 往 transcript 打印
```
