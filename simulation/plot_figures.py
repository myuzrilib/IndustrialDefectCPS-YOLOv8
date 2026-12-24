"""Figures 4 and 5: Monte Carlo timing simulation (reads the CSVs from timing_mc)."""
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

SIM, OUT = sys.argv[1], sys.argv[2]
COMP = sys.argv[3] if len(sys.argv) > 3 else None   # simulation run with the YOLOv8s-seg latencies
INK, MUTE, GRID, SPINE = "#2b2b2b", "#8a8a8a", "#e7e7e7", "#c2c2c2"
ST = {"S1": "#257de0", "S2": "#f47230", "S3": "#00b894", "S4": "#f2a600"}
HOLD = {"T3": "#84b9f3", "T5": "#257de0", "T8": "#0f4a96"}
plt.rcParams.update({"font.size": 7, "text.color": INK, "axes.labelcolor": INK,
                     "xtick.color": INK, "ytick.color": INK, "axes.edgecolor": SPINE})


def style(ax):
    ax.grid(color=GRID, lw=0.5)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(labelsize=6.5, length=2.5)


def panel(ax, letter):
    ax.text(-0.13, 1.04, letter, transform=ax.transAxes, fontsize=8, fontweight="bold")


# ---------------- Fig. 4 ----------------
A = pd.read_csv(f"{SIM}/sim_A_speed_error.csv")
B = pd.read_csv(f"{SIM}/sim_B_offset_speed_S4.csv")
fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 2.75), dpi=300, gridspec_kw={"width_ratios": [1.05, 1]})

for k, col in ST.items():
    a.plot(A.eps_pct, A[k], color=col, lw=1.6, label={"S1": "S1 (0.50 m)", "S2": "S2 (1.00 m)", "S3": "S3 (1.50 m)", "S4": "S4 (2.00 m)"}[k])
a.axvline(0, color=MUTE, lw=0.7, ls=(0, (2, 2)))
a.set_xlim(-15, 15); a.set_ylim(-0.02, 1.04)
a.set_xlabel("Systematic belt-speed error relative to $\\hat v$ (%)")
a.set_ylabel("Probability of deflection")
leg = a.legend(frameon=True, fontsize=6.3, loc="center", bbox_to_anchor=(0.5, 0.42), facecolor="white", edgecolor="none", framealpha=0.92)
style(a); panel(a, "a")

c_vals = np.sort(B.c_m.unique()); e_vals = np.sort(B.eps_pct.unique())
P = B.pivot(index="c_m", columns="eps_pct", values="p").loc[c_vals, e_vals].values
im = b.pcolormesh(e_vals, c_vals, P, cmap=matplotlib.colors.LinearSegmentedColormap.from_list(
    "blue", ["#ffffff", "#cce3fd", "#84b9f3", "#257de0", "#0f4a96"]), vmin=0, vmax=1, shading="nearest", rasterized=True)
cs = b.contour(e_vals, c_vals, P, levels=[0.99], colors=[INK], linewidths=0.8)
b.clabel(cs, fmt={0.99: "P = 0.99"}, fontsize=5.8, inline=True)
b.plot(0, 0.20, "o", ms=5, color="#f47230", mec="white", mew=1.2)
b.annotate("estimate\n$c$ ≈ 0.20 m", xy=(0, 0.20), xytext=(4.0, 0.265), fontsize=6, color=INK,
           arrowprops=dict(arrowstyle="-", color=INK, lw=0.6))
b.set_xlabel("Systematic belt-speed error (%)")
b.set_ylabel("Contact offset $c$ (m)")
b.set_xlim(-15, 15); b.set_ylim(0, 0.30)
cb = fig.colorbar(im, ax=b, fraction=0.05, pad=0.03)
cb.set_label("Probability of deflection at S4", fontsize=6.3); cb.ax.tick_params(labelsize=6); cb.outline.set_visible(False)
for s in ("top", "right"):
    b.spines[s].set_visible(False)
b.tick_params(labelsize=6.5, length=2.5); panel(b, "b")
fig.tight_layout(w_pad=2.0)
fig.savefig(f"{OUT}/fig_sim_tolerance.png", facecolor="white")

# ---------------- Fig. 5 ----------------
A2 = pd.read_csv(f"{SIM}/sim_A2_hold_S4.csv")
C = pd.read_csv(f"{SIM}/sim_C_streams.csv")
fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 2.8), dpi=300)
for k, col in HOLD.items():
    a.plot(A2.eps_pct, A2[k], color=col, lw=1.6, label=f"$T_{{hold}}$ = {k[1:]} s")
if COMP:
    A2c = pd.read_csv(f"{COMP}/sim_A2_hold_S4.csv")
    a.plot(A2c.eps_pct, A2c["T5"], color="#f47230", lw=1.3, ls=(0, (3, 1.5)), label="5 s, YOLOv8s-seg latency")
    a.plot(A2c.eps_pct, A2c["T5_threaded"], color="#f47230", lw=1.3, ls=(0, (1, 1.2)), label="5 s, YOLOv8s-seg, threaded dispatch")
a.axvline(0, color=MUTE, lw=0.7, ls=(0, (2, 2)))
a.set_xlim(-20, 15); a.set_ylim(-0.02, 1.04)
a.set_xlabel("Systematic belt-speed error at S4 (%)")
a.set_ylabel("Probability of deflection")

style(a); panel(a, "a")

for k, col in HOLD.items():
    d = C[C.t_hold == float(k[1:])].sort_values("units_per_h")
    b.plot(d.units_per_h, d.p_correct, color=col, lw=1.6, label=f"$T_{{hold}}$ = {k[1:]} s")
b.axvline(1800, color=MUTE, lw=0.7, ls=(0, (2, 2)))
b.text(1780, 0.97, "trigger cooldown\nlimit (1,800 /h)", ha="right", va="top", fontsize=6, color=MUTE)
b.set_xlim(250, 2000); b.set_ylim(0.25, 1.02)
b.set_xlabel("Mean feed rate (workpieces per hour)")
b.set_ylabel("Fraction sorted correctly")
style(b); panel(b, "b")
h, l = a.get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=5, frameon=False, fontsize=6.0, handlelength=2.2, columnspacing=1.2, bbox_to_anchor=(0.5, 0.0))
fig.tight_layout(w_pad=2.0, rect=(0, 0.08, 1, 1))
fig.savefig(f"{OUT}/fig_sim_hold.png", facecolor="white")
