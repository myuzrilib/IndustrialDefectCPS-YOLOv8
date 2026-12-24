# Monte Carlo timing simulation

Simulates the open-loop actuation timing of the cell (Section 4.3 of the paper) and
produces the data for Figs. 4 and 5 and Table 3.

```
gcc -O3 -o timing_mc timing_mc.c -lm
./timing_mc .                      # writes sim_A_*.csv, sim_A2_*.csv, sim_B_*.csv, sim_C_*.csv, sim_D_*.csv (about 30 s)
python plot_figures.py . .         # writes fig_sim_tolerance.png and fig_sim_hold.png (needs matplotlib, pandas)
```

The random seed is fixed, so the CSV files committed here are reproduced exactly.

## Model

A command is released at `t_rel = t0 + (d_i - d_off) / v_hat` and the workpiece reaches
the blade's contact point at `t_c = t0 + (d_i - c) / v`. With the arrival lead
`L = t_c - t_rel - delta`, deflection requires `tau_s <= L <= T_hold`.

| Quantity | Value |
|---|---|
| Belt-speed constant `v_hat` | 0.0467 m/s |
| Trigger offset `d_off` | 0.30 m |
| Station distances `d_i` | 0.50, 1.00, 1.50, 2.00 m |
| Contact offset `c` | 0.20 m unless varied |
| Dispatch delay `delta` | uniform 0–0.65 s |
| Servo travel time `tau_s` | uniform 0.20–0.30 s |
| Workpiece speed | `v_hat (1 + eps)` with 1% relative scatter per workpiece; `eps` is the systematic error |
| Workpiece diameter | 70 mm |
| Trigger cooldown | 2.0 s |

## Experiments

| File | What it holds |
|---|---|
| `sim_A_speed_error.csv` | Isolated events, `T_hold` = 5 s: probability of deflection vs systematic speed error, per station |
| `sim_A2_hold_S4.csv` | Isolated events at S4: probability vs speed error for `T_hold` = 3, 5, 8 s |
| `sim_B_offset_speed_S4.csv` | Isolated events at S4, `T_hold` = 5 s: probability over contact offset and speed error |
| `sim_D_sensitivity.csv` | Headline results (S4 band at P ≥ 0.99; highest feed rate with ≥ 99% sorted correctly for each hold) with each assumption changed in turn (Table 3) |
| `sim_C_streams.csv` | Streams of 300 workpieces, 400 runs per point: fraction sorted correctly vs mean feed interval, with trigger cooldown, hold restarts and interception by upstream blades |

The simulation inherits the assumptions of the timing model and has not been validated
against measured sorting outcomes.
