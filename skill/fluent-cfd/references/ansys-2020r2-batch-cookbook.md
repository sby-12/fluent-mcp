# ANSYS Fluent 2020 R2 批处理实测手册

> 本文件所有命令序列都在 **Fluent 2020 R2（Windows，3ddp，`-g` 无头批处理）真机实测通过**，
> 测试日期 2026-12-08。TUI 提示顺序随版本变化，其他版本请用 `?` + 空行重新探测（见 §0）。
> 配合案例：`examples/pcm-btms-4x4/`（4×4 18650 电池模组 + PCM 熔化凝固瞬态仿真）。

## 0. 探测未知菜单的通用方法

在 journal 里（`exit-on-error=no`）：

```
/define/models          ; 进入某菜单
?                       ; 进入 help-mode
                        ; 【空行】列出该菜单全部子项
q                       ; 退出 help-mode
q                       ; 退出菜单
```

对"命令带提示"的场景，在提示处回答 `?` 会重印提示与合法取值（不会推进），据此推断答案序列。

## 1. 批处理基础（踩过的坑）

| 事项 | 实测结论 |
|---|---|
| `/file/set-batch-options` | 文档 4 个回答；journal 驱动时实测第 4 个 `no` 会报 `invalid command [no]`，无害可忽略 |
| 读纯网格文件 | 2020 R2 **没有** `/file/read-mesh`，用 `/file/read-case "xxx.msh"` |
| 中文/空格路径 | journal **内部**的绝对路径含中文会 "File not found"（编码问题）。解法：journal 内一律用**相对路径**，进程 cwd 设为 journal 所在目录（`batch` 工具自动这样做） |
| journal 空行 | 在**数值/方法**提示处 = 回车接受默认值（好用）；在**字符串/符号**提示处（如 `Setting to change>`）会**直接崩溃**（`wta(1st) to string_eq`）——结构性空行千万不要乱放 |
| journal 到 EOF | 提示会自动按默认值推进，直到遇 y/n 提示才 `Halting due to end of file` |
| 体积积分报告 | 未初始化数据时报 `invalid data`——先 `/solve/initialize/initialize-flow`；且会索要输出文件名，给一个相对路径文件名（如 `vol.vrp`） |
| 许可证 | 直接起 `fluent.exe` 前 ANSYSLI 许可服务必须在跑（通常=先开着 Workbench）。**关掉 Workbench 会立刻杀死正在求解的进程**，现场只剩 6 MB 的启动器残壳 |

## 2. 物理模型开关（实测提示序列）

```
/define/models/energy yes
no            ; Compute viscous energy dissipation? [no]
no            ; include pressure work in energy equation? [no]
no            ; include kinetic energy in energy equation? [no]
yes           ; Include diffusion at inlets? [yes]

/define/models/solidification-melting yes
constant      ; Mushy Zone Parameter: new method [constant]
100000        ; value [100000]
no            ; Include pull velocities? [no]

/define/models/viscous/laminar yes
/define/models/unsteady-1st-order yes     ; 瞬态一阶隐式
```

开启 solidification-melting 后，流体材料自动新增三个**必填**属性：
`Pure Solvent Melting Heat`、`Solidus Temperature`、`Liquidus Temperature`。

## 3. 操作条件

```
/define/operating-conditions/gravity
yes           ; enable gravitational forces? [no]
0             ; x-component
-9.81         ; y-component（注意：本案例网格 Y 轴竖直，不是 Z！先 /mesh/check 看 Domain Extents 确认）
0             ; z-component

(rpsetvar 'operating-density 750)   ; 操作密度没有 TUI 入口，用 rp 变量
```

## 4. 材料创建 `change-create`（实测）

通用形式：`/define/materials/change-create <源材料> <新名字>`，然后逐项问 `change <属性>? [no]`。

**绝大多数属性**：`yes` → `new method [constant]`（**空行**接受默认）→ `value`（给数值）。

**四个例外**（没有方法提示，方法固定 constant，**直接给值**，给空行会得到 0）：
`Thermal Expansion Coefficient`、`Pure Solvent Melting Heat`、`Solidus Temperature`、`Liquidus Temperature`。

结尾 `Change/Create mixture and Overwrite <源>? [no]`：答 `no` = 保留源材料、新建材料。

### 4.1 固体电池（正交各向异性导热，轴向沿 Y）

```
/define/materials/change-create aluminum battery
yes 2782            ; Density（中间有一行空行接受 constant，见完整 journal）
yes 1087            ; Cp
yes orthotropic     ; Thermal Conductivity 方法（还有 cyl-orthotropic / anisotropic / biaxial 可选）
1 0 0               ; Direction 0 = X
0 1 0               ; Direction 1 = Y（Direction 2 自动 = Z）
1.2743              ; Direction 0 导热（每个方向都是 方法→值 两问）
27.584              ; Direction 1（轴向）
1.2743              ; Direction 2
no                  ; Overwrite aluminum? → 新建 battery
```

### 4.2 流体 PCM（Boussinesq + 熔化参数）

```
/define/materials/change-create air pcm
yes boussinesq 750  ; Density：方法 boussinesq，值=液相密度
yes 2250            ; Cp
yes 0.2             ; Thermal Conductivity
yes 0.004           ; Viscosity
no                  ; Molecular Weight（不管）
yes 0.001           ; Thermal Expansion Coefficient（无方法提示，直接给值！）
yes 270700          ; Pure Solvent Melting Heat（J/kg，注意论文表里常是 kJ/kg）
yes 314.14          ; Solidus Temperature
yes 317.15          ; Liquidus Temperature
no                  ; Speed of Sound
no                  ; Overwrite air?
```

（实际 journal 里方法提示处是空行，完整可运行版本见 `examples/pcm-btms-4x4/build_case.jou`。）

## 5. 单元区域：类型与热源

```
/define/boundary-conditions/zone-type part_1 solid
```

- 对 cell zone 有效；流体→固体时**相邻流固界面自动裂成 coupled wall + shadow**（耦合传热零接触热阻，正是 CHT 要的）。
- 改完用 `/mesh/modify-zones/list-zones` 核对。

固体区材料 + 体积热源（`set/solid` 是"设置项名称"循环）：

```
/define/boundary-conditions/set/solid part_1 part_2 ... part_16 ()
material
yes               ; material-name [xxx]: Change current value? [no]
battery           ; material-name> 给名字
sources
yes               ; Specify source terms? [no]
source-terms      ; ← 这个设置项在 sources?=yes 之后才出现
1                 ; Number of Energy sources (0 10)
yes               ; Use Constant or Expression Energy 1? [yes]
134135.79         ; Energy 1 (w/m3)
q                 ; 退出设置循环
```

流体区换材料同理：`/define/boundary-conditions/set/fluid part_17 ()` → `material` → `yes` → `pcm` → `q`。

## 6. 监测（report-definitions + report-files）

```
/solve/report-definitions/add tmax volume-max
field
temperature
zone-names
part_1 part_2 ... part_16 ()
q
```

- 子菜单项：`field` / `zone-names` / `average-over` / `per-zone?` / `report-type`
- 类型关键字：`volume-max`、`volume-min`、`volume-average`、`surface-*` 等（`?`+空行可列全表）
- 场名：`temperature`、（熔化模型下）`liquid-fraction`
- 退出时校验：缺 field 或 zone 列表会报 "Report definition is not valid"

```
/solve/report-files/add mon
file-name
"mon.out"
frequency
1
frequency-of
time-step
report-defs
tmax tmin phi ()
print?
yes
active?
yes
q
```

每个时间步写一行到 `mon.out`，断点续算时会**重新创建**该文件——续算前记得备份/改名旧文件，事后按 flow-time 列合并。

## 7. 求解器数值设置（2020 R2 编号实测）

```
/solve/set/discretization-scheme/pressure 14
; pressure: 12=Second Order 10=Standard 14=PRESTO! 11=Linear 13=Body Force Weighted
/solve/set/discretization-scheme/mom 1
/solve/set/discretization-scheme/temperature 1
; mom/temperature: 0=First Order 1=Second Order 4=QUICK 6=Third-Order MUSCL
/solve/set/under-relaxation/mom 0.5
/solve/set/time-step 0.5
/solve/initialize/set-defaults/temperature 298.15
/solve/initialize/initialize-flow
/solve/dual-time-iterate 950 40      ; 950 步 × 每步最多 40 次内迭代
```

注意 2020 R2 默认压力/动量/能量**已是二阶**——发散时别盲目降阶，先降时间步和内迭代收敛性。

## 8. 自动保存与断点续算

```
/file/auto-save/root-name "asv_3C"
/file/auto-save/data-frequency 100
```

生成 `asv_3C-1.cas.h5` + `asv_3C-1-00100.dat.h5` 等。续算：

```
/file/read-case "asv_3C-1.cas.h5"
/file/read-data "asv_3C-1-00700.dat.h5"
; report-definitions 存在 case 里，直接可用；时间步计数自动接续
```

（`/file/auto-save/append-file-name-with` 有额外提示，实测序列未确定，建议别用。）

## 9. 熔化 + 自然对流发散处置 playbook（实测案例）

**症状**：熔化率 φ 快速增长段，连续性残差先劣化到 O(10)–O(10³)、每步 20 次内迭代不再收敛；
温度监测还看似正常，几十秒后 φ 瞬间跳到 1.0、Tmax 爆炸到 1000+ K（数值发散，非物理）。

**处置**（本案例验证有效）：
1. 从**最后一个每步都收敛**的自动保存点续算（不要从温度还正常但残差已坏的点续）；
2. 压力格式换 PRESTO!（14）；
3. 时间步减半（1 s → 0.5 s）；
4. 每步内迭代 20 → 40；
5. 动量松弛因子 0.7 → 0.5。

**辅助判断**：沿日志追踪每步末行的 continuity 残差，找"最后收敛的一步"，而不是看温度曲线。

## 10. 其他实测

- `/solve/report-definitions` 与 `/solve/report-files` 只有 `add` 子命令，全部参数在子菜单里按名设置。
- 壁面默认热边界就是 Heat Flux = 0（绝热）——纯 PCM 模组外壁不用设任何东西。
- 网格读入时 Workbench Meshing 的 contact region 对会自动建成 mesh interface；cell zone 转 solid 时自动裂成 coupled wall。
