# 完整工作流范例

所有 `mcp__fluent__tui(...)` 里的字符串就是 Fluent 控制台里能直接敲的命令。

## A. 稳态内流（管/阀/散热风道）

目标：给定入口速度、出口压力，算到残差收敛并校验流量守恒。

```
launch(dimension="3d", processors=8, case="D:/cfd/duct.cas.h5")
tui("/mesh/check")                                  # 1. 先看网格质量
tui("/define/models/solver/pressure-based")
tui("/define/models/viscous/ke-realizable yes")
settings('setup.boundary_conditions.velocity_inlet["inlet"]', "get")   # 2. 探路
settings('setup.boundary_conditions.velocity_inlet["inlet"]', "set",
         {"momentum": {"velocity": {"value": 12}}})
settings('setup.boundary_conditions.pressure_outlet["outlet"]', "set",
         {"momentum": {"gauge_pressure": {"value": 0}}})
tui("/solve/initialize/hyb-initialization")         # 3. 初始化
iterate(iterations=200)                             # 4. 分几批跑，看残差
iterate(iterations=300)
tui("/report/fluxes/mass-flow-rate")                # 5. 守恒校验
tui("/file/write-case-data D:/cfd/duct-500.cas.h5") # 6. 存结果
shutdown()
```

判据：残差 1e-4 以下并走平；进出口流量差 < 0.5%；出口无回流警告。

## B. 瞬态（固定时间步）

```
launch(dimension="3d", processors=16, case="D:/cfd/vortex.cas.h5")
tui("/solve/set/time-step 0.0005")
tui("/solve/initialize/hyb-initialization")
iterate(time_steps=200, inner_iterations=20)        # 每个时间步最多 20 次内迭代
tui("/file/write-data D:/cfd/vortex-t200.dat.h5")
iterate(time_steps=800, inner_iterations=20)
shutdown()
```

判据：每个时间步内迭代能收敛（残差降 2~3 个量级）；库朗数合适；检查点按固定间隔写。

长瞬态建议用 `batch` + `solve/execute-commands` 定期写 data，避免一次 MCP 调用挂太久。

## C. 批处理 journal（不占会话）

`run.jou`：

```
; steady duct run
/file/set-batch-options no yes yes
/file/start-transcript D:/cfd/run.trn
/file/read-case D:/cfd/duct.cas.h5
/solve/initialize/hyb-initialization
/solve/iterate 500
/file/write-case-data D:/cfd/duct-500.cas.h5
/exit yes
```

```
batch(journal="D:/cfd/run.jou", processors=16, timeout_s=7200)
→ exit_code=0, errors=[], log="...\.fluent-mcp\logs\batch-....trn"
```

命令行等价形态（Windows）：

```
fluent 3ddp -g -t16 -i D:/cfd/run.jou
fluent 3ddp -hidden -i D:/cfd/run.jou    # 完全隐藏且非交互，脚本里仍需等待时用 -wait
```

退出码：`0` 正常、`1` 脚本/命令错误、`2` license 错误。

## D. 换网格后重算（网格无关性）

```
for n in [1,2,3]:
    launch(case=f"D:/cfd/mesh{n}.cas.h5", processors=8)
    # 同样的模型/边界设置
    tui("/mesh/check")
    iterate(iterations=500)
    tui("/report/surface-integrals/area-weighted-avg outlet () pressure ()")
    shutdown()
```

比较不同网格的监测量，差值 < 2% 视为网格无关。

## E. 失败重跑的正确顺序

1. 先看 `session.jou`（`.fluent-mcp/sessions/<name>/session.jou`）确认到底执行到哪一步。
2. 残差发散 → 降松弛（`/solve/set/under-relaxation/...`）→ 降时间步 → 换初始化。
3. 报 `invalid command` → 版本差异，用 `help` 查当前菜单。
4. 报告量异常 → 确认 surface 存在、field 名拼写、单位制。
