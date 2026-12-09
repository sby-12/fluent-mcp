"""Plot 3C RT44HC transient results from Fluent monitor file mon.out.

Compares against paper expectations (Zhang et al. 2025, J. Energy Storage 117:116141):
  Tmax at 3C end ~316-318 K, dTmax ~2-3 K, phi_avg ~0.5-0.8 (Fig. 7/8).
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

mon = Path(sys.argv[1] if len(sys.argv) > 1 else "mon.out")
rows = []
for line in mon.read_text().splitlines():
    line = line.strip()
    if not line or line.startswith("("):
        continue
    parts = line.split()
    if len(parts) == 5:
        try:
            rows.append([float(x) for x in parts])
        except ValueError:
            pass
data = np.array(rows)
step, tmax, tmin, phi, t = data.T
dt = tmax - tmin

fig, axes = plt.subplots(1, 3, figsize=(15, 4.2))

axes[0].plot(t, tmax, "r-", lw=1.5, label="Tmax (sim)")
axes[0].axhspan(316, 318, color="gray", alpha=0.25, label="paper ~316-318 K")
axes[0].axhline(314.14, color="b", ls="--", lw=0.8, label="solidus 314.14 K")
axes[0].axhline(317.15, color="b", ls=":", lw=0.8, label="liquidus 317.15 K")
axes[0].set_xlabel("t (s)"); axes[0].set_ylabel("Tmax (K)"); axes[0].legend(fontsize=8)
axes[0].set_title("Battery max temperature @3C")

axes[1].plot(t, dt, "g-", lw=1.5, label="dTmax (sim)")
axes[1].axhspan(2, 3, color="gray", alpha=0.25, label="paper ~2-3 K")
axes[1].set_xlabel("t (s)"); axes[1].set_ylabel("dTmax (K)"); axes[1].legend(fontsize=8)
axes[1].set_title("Battery max temperature difference @3C")

axes[2].plot(t, phi, "b-", lw=1.5, label="phi_avg (sim)")
axes[2].axhspan(0.5, 0.8, color="gray", alpha=0.25, label="paper ~0.5-0.8")
axes[2].set_xlabel("t (s)"); axes[2].set_ylabel("PCM liquid fraction (-)")
axes[2].set_ylim(-0.02, 1.02); axes[2].legend(fontsize=8)
axes[2].set_title("PCM average liquid fraction @3C")

fig.suptitle("4x4 18650 module + Paraffin-RT44HC, 3C discharge (1175 s) — Fluent 2020 R2")
fig.tight_layout()
out = mon.with_suffix(".png")
fig.savefig(out, dpi=150)
print(f"saved: {out}")
print(f"end values: t={t[-1]:.0f}s  Tmax={tmax[-1]:.2f} K  dTmax={dt[-1]:.2f} K  phi={phi[-1]:.3f}")
print(f"paper expect: Tmax~316-318 K  dTmax~2-3 K  phi~0.5-0.8")
