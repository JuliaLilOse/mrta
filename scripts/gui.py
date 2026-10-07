"""Interactive viewer: run one instance and watch the robots serve it.

    python -m scripts.gui                       # pick the algorithm in the window
    python -m scripts.gui --algorithm greedy    # fix the algorithm before starting

1 time unit = the time a robot needs to move one grid cell.
Changing any setting reruns the simulation.
"""
import argparse

import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from matplotlib.widgets import Button, RadioButtons, Slider

from mrta import ALGORITHMS, make_instance, run

LAMBDAS = [0, 1, 3, 10, 30, 100]   # cost of one cell of travel, in time steps of waiting

HORIZON = 1000
INSTANCE = dict(n_high=12, reveal_prob=0.6, cluster_size=4)
STEPS_PER_SECOND = 10   # playback speed
TRAIL = 12              # time units of path drawn behind each robot

ROBOT_COLORS = plt.get_cmap("tab10").colors
HIGH_COLOR, LOW_COLOR, DONE_COLOR, MUTED = "#2a78d6", "#eb6834", "#b8b7b2", "#52514e"


class Viewer:
    def __init__(self, algorithm: str | None = None):
        self.fig = plt.figure(figsize=(12, 7.5))
        self.fig.canvas.manager.set_window_title("MRTA simulator")
        self.ax = self.fig.add_axes([0.03, 0.22, 0.52, 0.70])

        # Numbers (as of the current time; at the end they are the final result)
        self.fig.text(0.62, 0.92, "Mission so far", fontsize=14, weight="bold", va="top")
        self.stats = {}
        for i, (key, label) in enumerate([("tasks", "Tasks visited"), ("wait", "Total wait"),
                                          ("dist", "Distance travelled"), ("J", "Score J")]):
            y = 0.85 - i * 0.06
            self.fig.text(0.62, y, label, fontsize=12, color=MUTED, va="top")
            self.stats[key] = self.fig.text(0.82, y, "", fontsize=12, weight="bold", va="top")
        self.fig.text(0.62, 0.60, "J = total wait + λ × distance   (lower is better)",
                      fontsize=10, color=MUTED, va="top")

        # Settings
        self.fig.text(0.62, 0.50, "Settings", fontsize=14, weight="bold", va="top")
        self.fig.text(0.62, 0.45, "Algorithm:", fontsize=11, color=MUTED, va="top")
        self.algorithm = algorithm
        self.picker = None
        if algorithm is None:
            self.picker = RadioButtons(self.fig.add_axes([0.62, 0.34, 0.30, 0.10], frameon=False),
                                       list(ALGORITHMS))
            for label in self.picker.labels:
                label.set_fontsize(11)
        else:
            self.fig.text(0.71, 0.45, algorithm, fontsize=11, weight="bold", va="top")
        # The slider picks an index into LAMBDAS so the log-spaced values are evenly spread.
        self.lam = Slider(self.fig.add_axes([0.71, 0.27, 0.20, 0.03]), "λ", 0, len(LAMBDAS) - 1,
                          valinit=LAMBDAS.index(1), valstep=1)
        self.lam.valtext.set_text(f"{self.lam_value:g}")
        self.lam.on_changed(lambda _: self.lam.valtext.set_text(f"{self.lam_value:g}"))
        self.robots = Slider(self.fig.add_axes([0.71, 0.21, 0.20, 0.03]), "robots", 1, 8,
                             valinit=4, valstep=1)
        self.seed = Slider(self.fig.add_axes([0.71, 0.15, 0.20, 0.03]), "scenario", 0, 50,
                           valinit=0, valstep=1)

        # Playback
        self.time = Slider(self.fig.add_axes([0.08, 0.08, 0.47, 0.03]), "time", 0, 1,
                           valinit=0, valstep=1)
        self.play_btn = Button(self.fig.add_axes([0.08, 0.015, 0.10, 0.045]), "Play")
        self.reset_btn = Button(self.fig.add_axes([0.19, 0.015, 0.10, 0.045]), "Reset")

        # Rerun once the user stops dragging, not on every slider movement.
        self.rerun_timer = self.fig.canvas.new_timer(interval=250)
        self.rerun_timer.single_shot = True
        self.rerun_timer.add_callback(self.rerun)
        for w in (self.lam, self.robots, self.seed):
            w.on_changed(lambda _: self.schedule_rerun())
        if self.picker is not None:
            self.picker.on_clicked(lambda _: self.rerun())
        self.time.on_changed(lambda _: self.draw())
        self.play_btn.on_clicked(lambda _: self.toggle())
        self.reset_btn.on_clicked(lambda _: self.time.set_val(0))

        self.playing = False
        # Only advance once the previous frame is on screen, so frames never pile up.
        self.frame_pending = False
        self.fig.canvas.mpl_connect("draw_event", lambda _: setattr(self, "frame_pending", False))
        self.timer = self.fig.canvas.new_timer(interval=1000 // STEPS_PER_SECOND)
        self.timer.add_callback(self.tick)
        self.timer.start()
        self.rerun()

    # --- simulation -------------------------------------------------------
    @property
    def lam_value(self):
        return LAMBDAS[int(self.lam.val)]

    def schedule_rerun(self):
        self.rerun_timer.stop()
        self.rerun_timer.start()

    def rerun(self):
        self.inst = make_instance(seed=int(self.seed.val), **INSTANCE)
        self.res = run(self.inst, m=int(self.robots.val), lam=self.lam_value, T=HORIZON,
                       algorithm=self.algorithm or self.picker.value_selected, record=True)
        self.t_end = len(self.res.trajectories[0]) - 1
        self.time.valmax = max(self.t_end, 1)
        self.time.ax.set_xlim(0, self.time.valmax)
        self.setup_map()
        if self.time.val > self.t_end:
            self.time.set_val(self.t_end)   # triggers draw
        else:
            self.draw()

    def setup_map(self):
        ax, g = self.ax, self.inst.grid
        ax.clear()
        ax.set_xlim(-0.5, g.width - 0.5)
        ax.set_ylim(-0.5, g.height - 0.5)
        ax.set_aspect("equal")
        ax.set_xticks([])
        ax.set_yticks([])
        # Grid lines as one collection: much faster to redraw than tick gridlines.
        x0, x1, y0, y1 = -0.5, g.width - 0.5, -0.5, g.height - 0.5
        lines = ([[(x - 0.5, y0), (x - 0.5, y1)] for x in range(g.width + 1)]
                 + [[(x0, y - 0.5), (x1, y - 0.5)] for y in range(g.height + 1)])
        ax.add_collection(LineCollection(lines, colors="#e4e3df", linewidths=0.6, zorder=0))
        for (x, y) in g.obstacles:
            ax.add_patch(plt.Rectangle((x - 0.5, y - 0.5), 1, 1, color=MUTED))
        dx, dy = self.inst.depot
        ax.scatter([dx], [dy], marker="s", s=260, facecolor="none", edgecolor="black",
                   linewidth=2, zorder=2)

        self.high_art = ax.scatter([], [], marker="s", s=90, zorder=3)
        self.low_art = ax.scatter([], [], marker="o", s=60, zorder=3)
        m = len(self.res.trajectories)
        self.trails = [ax.plot([], [], color=ROBOT_COLORS[i % 10], linewidth=2, alpha=0.6,
                               zorder=4)[0] for i in range(m)]
        start = [path[0] for path in self.res.trajectories]
        self.robot_art = ax.scatter([p[0] for p in start], [p[1] for p in start], s=200,
                                    c=[ROBOT_COLORS[i % 10] for i in range(m)],
                                    edgecolors="white", linewidths=1.5, zorder=5)
        self.title = ax.set_title("", fontsize=14, weight="bold", loc="left")
        ax.text(1, 1.01, "1 time unit = 1 robot move", transform=ax.transAxes,
                ha="right", va="bottom", fontsize=10, color=MUTED)

        def key(marker, size, face, edge, width=1.5):
            return Line2D([], [], linestyle="", marker=marker, markersize=size,
                          markerfacecolor=face, markeredgecolor=edge, markeredgewidth=width)
        ax.legend([key("s", 9, HIGH_COLOR, HIGH_COLOR), key("o", 8, LOW_COLOR, LOW_COLOR),
                   key("s", 9, "none", DONE_COLOR), key("o", 12, ROBOT_COLORS[0], "white"),
                   key("s", 13, "none", "black", 2)],
                  ["sensor (T_H)", "adaptive sample (T_L)", "visited", "robot", "hub"],
                  loc="upper center", bbox_to_anchor=(0.5, -0.01), ncol=5, frameon=False,
                  fontsize=10, handletextpad=0.3, columnspacing=1.2)

    # --- drawing ----------------------------------------------------------
    def draw(self):
        t = int(self.time.val)
        res = self.res
        for level, art, color in (("H", self.high_art, HIGH_COLOR), ("L", self.low_art, LOW_COLOR)):
            shown = [k for k in res.tasks
                     if k.level == level and k.release is not None and k.release <= t]
            done = [k.done_at is not None and k.done_at <= t for k in shown]
            art.set_offsets([k.pos for k in shown] or [[float("nan")] * 2])
            art.set_facecolor(["none" if d else color for d in done] or [color])
            art.set_edgecolor([DONE_COLOR if d else "white" for d in done] or [color])

        for i, path in enumerate(res.trajectories):
            seg = path[max(0, t - TRAIL): t + 1]
            self.trails[i].set_data([p[0] for p in seg], [p[1] for p in seg])
        self.robot_art.set_offsets([path[t] for path in res.trajectories])

        # Same definitions as the objective in mrta/sim.py, evaluated up to time t.
        known = [k for k in res.tasks if k.release is not None and k.release <= t]
        visited = sum(k.done_at is not None and k.done_at <= t for k in known)
        wait = sum(min(k.done_at if k.done_at is not None else t, t) - k.release for k in known)
        dist = sum(sum(a != b for a, b in zip(p[:t], p[1:t + 1])) for p in res.trajectories)
        self.stats["tasks"].set_text(f"{visited} of {len(known)}")
        self.stats["wait"].set_text(f"{wait}")
        self.stats["dist"].set_text(f"{dist} cells")
        self.stats["J"].set_text(f"{wait + res.lam * dist:.1f}")

        done = "   (mission complete)" if t == self.t_end else ""
        self.title.set_text(f"Time: {t}{done}")
        self.fig.canvas.draw_idle()

    # --- playback ---------------------------------------------------------
    def toggle(self):
        if not self.playing and self.time.val >= self.t_end:
            self.time.set_val(0)
        self.playing = not self.playing
        self.play_btn.label.set_text("Pause" if self.playing else "Play")
        self.fig.canvas.draw_idle()

    def tick(self):
        if not self.playing or self.frame_pending:
            return
        if self.time.val < self.t_end:
            self.frame_pending = True
            self.time.set_val(self.time.val + 1)
        else:
            self.toggle()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--algorithm", choices=list(ALGORITHMS),
                    help="algorithm for steps 1a and 3a (default: choose in the window)")
    args = ap.parse_args()
    Viewer(args.algorithm)
    plt.show()


if __name__ == "__main__":
    main()
