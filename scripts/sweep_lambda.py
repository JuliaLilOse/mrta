"""Sweep lambda for both policies over several random instances.

Writes results/sweep.csv and results/tradeoff.png (mean energy vs mean wait,
one point per lambda, one line per algorithm).

    python -m scripts.sweep_lambda --seeds 10 --robots 4
    python -m scripts.sweep_lambda --algorithm greedy
"""
import argparse
import csv
import os
import statistics

from mrta import ALGORITHMS, make_instance, run

# lambda = cost of one cell of travel, in time steps of waiting (log-spaced)
LAMBDAS = [0, 1, 3, 10, 30, 100]

# Categorical slots 1-2 of the reference palette; text stays in neutral ink.
SERIES_COLORS = ["#2a78d6", "#eb6834", "#1f9e6e", "#8a5cd1", "#c8a400", "#d6457a"]
SURFACE, TEXT, TEXT_2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--robots", type=int, default=4)
    ap.add_argument("--high", type=int, default=12)
    ap.add_argument("--reveal-prob", type=float, default=0.6)
    ap.add_argument("--cluster-size", type=int, default=4)
    ap.add_argument("--horizon", type=int, default=1000)
    ap.add_argument("--out", default="results")
    ap.add_argument("--algorithm", nargs="+", choices=list(ALGORITHMS), default=list(ALGORITHMS),
                    help="algorithm(s) to run (default: all)")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    rows = []
    for seed in range(args.seeds):
        inst = make_instance(n_high=args.high, reveal_prob=args.reveal_prob,
                             cluster_size=args.cluster_size, seed=seed)
        for algo in args.algorithm:
            for lam in LAMBDAS:
                r = run(inst, m=args.robots, lam=lam, T=args.horizon, algorithm=algo)
                rows.append(dict(seed=seed, algorithm=algo, lam=lam, objective=r.objective,
                                 total_wait=r.total_wait, mean_wait=r.mean_wait,
                                 energy=r.energy, served=r.served, known=r.known,
                                 makespan=r.makespan, mission_end=r.mission_end, replans=r.replans,
                                 plan_seconds=round(r.plan_seconds, 4)))

    csv_path = os.path.join(args.out, "sweep.csv")
    with open(csv_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)

    print(f"{'algorithm':10} {'lambda':>6} {'J':>10} {'mean wait':>10} {'energy':>8} {'served':>9}")
    summary = {}
    for algo in args.algorithm:
        for lam in LAMBDAS:
            sel = [r for r in rows if r["algorithm"] == algo and r["lam"] == lam]
            s = {k: statistics.mean(r[k] for r in sel)
                 for k in ("objective", "mean_wait", "energy", "served", "known")}
            summary[algo, lam] = s
            print(f"{algo:10} {lam:6g} {s['objective']:10.1f} {s['mean_wait']:10.2f} "
                  f"{s['energy']:8.1f} {s['served']:4.1f}/{s['known']:<4.1f}")

    plot(summary, os.path.join(args.out, "tradeoff.png"), args)
    print(f"\nwrote {csv_path} and {os.path.join(args.out, 'tradeoff.png')}")


def plot(summary, path, args):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7, 4.5), facecolor=SURFACE)
    ax.set_facecolor(SURFACE)
    for algo in args.algorithm:
        xs = [summary[algo, lam]["energy"] for lam in LAMBDAS]
        ys = [summary[algo, lam]["mean_wait"] for lam in LAMBDAS]
        color = SERIES_COLORS[list(ALGORITHMS).index(algo) % len(SERIES_COLORS)]
        ax.plot(xs, ys, color=color, linewidth=2, label=algo, zorder=2)
        ax.scatter(xs, ys, s=64, color=color, edgecolors=SURFACE, linewidths=2, zorder=3)
        # direct label at the low-lambda end of each line
        ax.annotate(algo, (xs[0], ys[0]), xytext=(6, 4), textcoords="offset points",
                    color=TEXT, fontsize=9)
    # label each lambda value once, on the first line (avoids collisions)
    for lam in LAMBDAS:
        s = summary[args.algorithm[0], lam]
        ax.annotate(f"λ={lam:g}", (s["energy"], s["mean_wait"]), xytext=(6, -12),
                    textcoords="offset points", color=TEXT_2, fontsize=8)

    ax.set_xlabel("Fleet energy per instance (moves, mean)", color=TEXT_2)
    ax.set_ylabel("Mean task wait (steps, mean)", color=TEXT_2)
    ax.set_title(f"Wait vs energy across λ  ·  {args.robots} robots, {args.seeds} instances",
                 color=TEXT, loc="left", fontsize=11)
    ax.grid(color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=TEXT_2, labelsize=8)
    leg = ax.legend(frameon=False, loc="upper right")
    for text in leg.get_texts():
        text.set_color(TEXT)
    fig.tight_layout()
    fig.savefig(path, dpi=150)


if __name__ == "__main__":
    main()
