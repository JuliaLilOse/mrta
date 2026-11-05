"""Spatial view: cluster outlines show discoverers; dots show completing robots."""
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Circle
from matplotlib.lines import Line2D
import pandas as pd
from scripts.collaboration_metrics import instance_of

ROOT = Path('results/six_series_service_0_20/collaboration_analysis')
COLORS = ['#0072B2', '#D55E00', '#009E73', '#CC79A7']


def main():
    runs = pd.read_csv(ROOT/'runs.csv')
    tasks = pd.read_csv(ROOT/'tasks.csv')
    chosen = runs[(runs.seed == 0) & (runs.robots == 4) & (runs.lam == .5)
                  & (runs.algorithm == 'greedy') & (runs.idle == 'home')].sort_values('service_time')
    fig, axes = plt.subplots(2, 1, figsize=(16, 15), constrained_layout=True)
    for ax, (_, run) in zip(axes, chosen.iterrows()):
        inst = instance_of(run)
        robot_of = tasks[tasks.run == run.run].set_index('task').robot
        for h in inst.high_tasks:
            if not h.cluster:
                continue
            color = COLORS[int(robot_of[h.id]) - 1]          # the sensor's robot discovered it
            xs = [t.pos[0] for t in h.cluster]
            ys = [t.pos[1] for t in h.cluster]
            cx, cy = (min(xs)+max(xs))/2, (min(ys)+max(ys))/2
            radius = max(((x-cx)**2 + (y-cy)**2)**.5 for x, y in zip(xs, ys)) + .8
            ax.add_patch(Circle((cx, cy), radius, edgecolor=color, facecolor=color, alpha=.09, linewidth=0))
            ax.add_patch(Circle((cx, cy), radius, edgecolor=color, facecolor='none', linewidth=1.7,
                                linestyle='--'))
            ax.text(cx, cy+radius+.25, f'R{int(robot_of[h.id])}', ha='center', va='bottom', color=color,
                    fontsize=8, fontweight='bold')
            for task in h.cluster:
                robot = int(robot_of[task.id])
                ax.scatter(*task.pos, s=110, c=COLORS[robot-1], edgecolors='white', linewidths=1, zorder=4)
                ax.text(*task.pos, str(robot), color='white', ha='center', va='center', fontsize=6.5,
                        fontweight='bold', zorder=5)
        ax.scatter(*inst.depot, marker='s', s=80, color='#333333', zorder=6)
        ax.text(inst.depot[0], inst.depot[1]-1.3, 'Depot', ha='center', fontsize=9)
        ax.set(xlim=(-5, 85), ylim=(-4, 47), aspect='equal', title=f'Service time {int(run.service_time)}',
               xlabel='Coast position', ylabel='Distance inland')
        ax.spines[['top', 'right']].set_visible(False)
        ax.grid(alpha=.12)
    handles = [Line2D([0], [0], marker='o', color=c, linestyle='--', label=f'Robot {i}', markersize=8)
               for i, c in enumerate(COLORS, 1)]
    fig.legend(handles=handles, loc='outside lower center', ncol=4, frameon=False)
    fig.suptitle('Who discovered the work, and who completed it?\n'
                 'Outline color / R label = discoverer · Dot color / number = completing robot\n'
                 'Same scenario (seed 0) · 4 robots · Greedy + home · λ = 0.5', fontsize=16)
    fig.savefig(ROOT/'discovery_map_seed_0.png', dpi=180)
    plt.close(fig)


if __name__ == '__main__':
    main()
