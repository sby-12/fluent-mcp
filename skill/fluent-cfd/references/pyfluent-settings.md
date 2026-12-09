# PyFluent：启动参数与 settings 树

## launch_fluent 关键参数

| 参数 | 说明 |
|---|---|
| `dimension` | `"3d"` / `"2d"` |
| `precision` | `"double"` / `"single"` |
| `processor_count` | 并行进程数（`-t`） |
| `mode` | `"solver"` / `"meshing"` / `"pure-meshing"` |
| `ui_mode` | `"no_gui"` / `"hidden_gui"` / `"gui"` |
| `case_file_name` | 启动时读 case |
| `case_data_file_name` | 启动时读 case+data |
| `journal_file_names` | 启动时先跑 journal（str 或 list） |
| `product_version` | `"25.1"` / `"241"` / `"2023R2"`；空=最新 |
| `additional_arguments` | 原样传给 Fluent 的 CLI 参数 |
| `gpu` | `True` 或 GPU id 列表 |
| `cwd` | Fluent 进程工作目录 |
| `cleanup_on_exit` | 退出时是否关掉 Fluent（默认 True） |
| `start_timeout` | 启动超时秒数 |

定位安装：PyFluent 通过环境变量 `AWP_ROOT<ver>`（如 `AWP_ROOT251`）找 Fluent；Linux 上必须自己配。Windows 安装时自动配好。

dry run 可以只看启动字符串：
`launch_fluent(..., dry_run=True)` 返回 `(可执行文件, 启动参数)`，`batch` 工具用的就是这个形式。

## 会话对象

| 属性/方法 | 用途 |
|---|---|
| `session.tui` | TUI 菜单对象，`session.tui.file.read_case("a.cas")` |
| `session.execute_tui("/solve/iterate 100")` | 跑 TUI 并返回文本（首选） |
| `session.scheme.eval("(+ 2 3)")` | Scheme 求值（Python 值） |
| `session.scheme.string_eval("(rpgetvar 'mom/relax)")` | Scheme 求值（字符串） |
| `session.scheme.exec(('(ti-menu-load-string "...")',))` | 执行 Scheme，返回 TUI 文本 |
| `session.settings` | 强类型设置树 |
| `session.field_data` | 场数据（做数值后处理时用） |
| `session.transcript` | transcript 流 |
| `session.exit()` / `session.force_exit()` | 干净退出 / 强杀 |
| `session.get_fluent_version()` | 版本 |
| `session.get_active_case_info()` | 当前 case 信息 |

## settings 树（2023R2+ 大致结构，**以 get 结果为准**）

```
setup
  models            # 物理模型
    viscous         # {"model": "k-omega", "k_omega_model": "sst"}
    energy          # {"enabled": true}
    multiphase
    radiation
  materials
    fluid["air"] / solid[...]
  boundary_conditions
    velocity_inlet["inlet"]
    pressure_outlet["outlet"]
    mass_flow_inlet["inlet"]
    wall["wall"]
  cell_zone_conditions
  mesh_interfaces
  reference_frames
solution
  methods           # 离散格式、梯度格式
  controls          # 松弛因子、限制器
  monitors
  initialization
  run_calculation
  time              # 稳态/瞬态
results
  graphics
  report_definitions
  surface
```

常见读法：

```python
settings("setup.models.viscous", "get")
settings("setup.models.viscous", "set", {"model": "k-omega", "k_omega_model": "sst"})
settings('setup.boundary_conditions.velocity_inlet["inlet"]', "get")
settings('setup.boundary_conditions.velocity_inlet["inlet"]', "set",
         {"momentum": {"velocity": {"value": 5}}})
settings("solution.controls", "get")
settings("solution.methods", "set", {"p_v_coupling": {"scheme": "coupled"}})
settings("solution.initialization", "get")
```

注意：
- 键名带下划线，zone 名用 `["..."]`。
- 路径写错会直接报错并提示断在哪一段——把父级 `get` 出来的键名照抄。
- 设值失败常见原因：单位没写、dict 嵌套层级不对、只读字段。

## 常用 rp 变量（Scheme）

| 变量 | 含义 |
|---|---|
| `mom/relax` | 动量松弛因子 |
| `pressure/relax` | 压力松弛因子 |
| `k/relax`、`epsilon/relax`、`omega/relax` | 湍流松弛 |
| `sv-temp`、`sv-press` | 温度/压力场变量名 |
| `iter` | 当前迭代数 |
| `time-step` | 时间步长 |

读取方式：`(rpgetvar 'mom/relax)`；写入：`(rpsetvar 'mom/relax 0.5)`。

## 版本差异要注意的点

- 2024R2+ 支持 Python journal，`fluent -topy` 可把 .jou 转成 .py。
- `session.execute_tui` 在较早版本可能不存在，回退用 `scheme.exec((ti-menu-load-string ...))`。
- 离散格式的 id、边界条件提示顺序、材料属性的键名在版本间都会变，**先 `get` 或 `help`**。
- `file/read-journal` 在部分版本叫 `file/read-journal`，别名 `rj`。
