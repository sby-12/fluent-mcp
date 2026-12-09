# 案例：4×4 18650 模组 + PCM 3C 放电热管理复现

对照文献：*Journal of Energy Storage*, DOI: [10.1016/j.est.2025.116141](https://doi.org/10.1016/j.est.2025.116141)。

模型：4×4 排布 18650 电芯模组，间隙填充相变材料 RT44HC（固相线 315 K / 液相线 317 K，潜热 250 kJ/kg），3C 恒流放电（单芯发热约 4.5×10⁴ W/m³ 量级，具体见 `build_case.jou`）。

## 前提

1. ANSYS Fluent（本案例实测于 2020 R2，2022 R2+ 亦可）
2. 一份 4×4 模组的 `.msh` 网格（文献用 28 万单元；本案例复现用 3.7 万单元）
3. `config.json` 已配置 `fluent_exe`（见仓库根目录 README）

## 运行

```bash
# 把网格文件放到本目录（journal 用相对路径引用），修改 build_case.jou 第一行的网格文件名，然后：
python ../run_batch.py build_case.jou 4 10800
#                          journal      核数  超时秒数（3 小时）
```

求解结束后：

```bash
python plot_3c.py   # 读 mon_merged.out，画 Tmax / ΔT / 液相率 时间历程
```

## 结果（本案例 vs 文献）

| 指标 | 本案例 | 文献值 | 评价 |
|---|---|---|---|
| 最高温度 Tmax | 321.0 K | 316–318 K | 偏热约 3 K |
| 最大温差 ΔT | 2.01 K | 2–3 K | ✅ 吻合 |
| 熔化分数 φ（结束时） | 0.267 | 0.5–0.8 | 熔化偏慢 |

熔化偏慢的主要原因是网格量（3.7 万 vs 28 万单元）导致的相变界面分辨率差异；加密网格后 φ 会上升。

## 发散处置经验

本案例曾在 t≈900 s 发散。处置方法（详见 `../../skill/fluent-cfd/references/ansys-2020r2-batch-cookbook.md` §9）：

1. 读取最近的 auto-save 断点（本例第 700 步）
2. 压力格式改 PRESTO!（discretization-scheme pressure = 14）
3. 时间步减半（1 s → 0.5 s）
4. 内迭代数加大到 40
5. 动量松弛因子降到 0.5

`resume_3C.jou` 即续算 journal，可直接参考。
