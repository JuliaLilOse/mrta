"""Interactive viewer: run one instance and watch the robots serve it.

    python -m scripts.gui                       # algorithm chosen in the window
    python -m scripts.gui --algorithm greedy    # start with this algorithm
    python -m scripts.gui --idle pseudo_depot        # and/or this idle policy

A Tkinter window with the time controls and then the settings on top, the map
(matplotlib) below them, and each robot's current tour and the mission stats on
the right.
1 time unit = the time a robot needs to move one grid cell. Changing a setting
reruns the mission. Keys: space = play/pause, ← / → = step, Home = reset.
"""
import argparse
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

import matplotlib
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.collections import LineCollection
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle

from mrta import ALGORITHMS, IDLE_POLICIES, LAMBDAS, PseudoDepot, make_instance, run
from mrta.idle import pseudo_depots

HORIZON = 1000
STEPS_PER_SECOND = 10   # playback speed
PANEL_WIDTH = 350       # pixels; width of the side panel
TOUR_WRAP = 270         # pixels; longer tours in the side panel wrap onto more lines

# One colour per robot, colour-blind-safe: Okabe-Ito without its yellow (hard to see
# on white) and black (used for sensors), plus wine and olive from Paul Tol's palette.
ROBOT_COLORS = ["#0072B2", "#E69F00", "#009E73", "#D55E00",
                "#CC79A7", "#56B4E9", "#882255", "#999933"]
INK, MUTED, FAINT, GRID_LINE = "#111111", "#666666", "#bbbbbb", "#ececec"
SERIF = ["Times New Roman", "Times", "DejaVu Serif"]

matplotlib.rcParams.update({"font.family": "serif", "font.serif": SERIF,
                            "mathtext.fontset": "stix"})


class Viewer:
    def __init__(self, root: tk.Tk, algorithm: str | None = None, idle: str | None = None):
        self.root = root
        root.title("MRTA simulator")
        family = next((f for f in SERIF if f in tkfont.families()), "TkDefaultFont")
        self.font = (family, 13)
        self.bold = (family, 13, "bold")
        self.small = (family, 11)
        ttk.Style().configure(".", font=self.font)

        self.step = 0
        self.playing = False
        self.algorithm = tk.StringVar(value=algorithm or next(iter(ALGORITHMS)))
        self.idle = tk.StringVar(value=idle or next(iter(IDLE_POLICIES)))
        self.lam = tk.StringVar(value="0.5")
        self.robots = tk.IntVar(value=4)
        self.seed = tk.IntVar(value=0)

        root.columnconfigure(0, weight=1)
        root.columnconfigure(1, minsize=PANEL_WIDTH)        # fixed, so the map never shifts
        root.rowconfigure(3, weight=1)
        # Controls on top (time, then settings), the run below.
        self.build_toolbar().grid(row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=(10, 4))
        self.build_settings().grid(row=1, column=0, columnspan=2, sticky="ew", padx=12, pady=(4, 0))
        ttk.Separator(self.root).grid(row=2, column=0, columnspan=2, sticky="ew", padx=12, pady=(8, 8))
        self.build_map().grid(row=3, column=0, sticky="nsew", padx=(12, 6), pady=(0, 12))
        self.build_side_panel().grid(row=3, column=1, sticky="nsew", padx=(6, 12), pady=(0, 12))

        root.bind("<space>", lambda _: self.toggle())
        root.bind("<Left>", lambda _: self.step_by(-1))
        root.bind("<Right>", lambda _: self.step_by(1))
        root.bind("<Home>", lambda _: self.reset())
        self.rerun()

    # --- layout -------------------------------------------------------------
    def build_toolbar(self):
        bar = ttk.Frame(self.root)
        self.play_btn = ttk.Button(bar, text="▶", width=3, command=self.toggle)
        self.play_btn.pack(side="left")
        ttk.Button(bar, text="⏮", width=3, command=self.reset).pack(side="left", padx=(4, 0))
        self.time_label = ttk.Label(bar, width=17, font=self.bold)
        self.time_label.pack(side="left", padx=(12, 0))
        self.time_scale = ttk.Scale(bar, from_=0, to=1, command=self.on_scale)
        self.time_scale.pack(side="left", fill="x", expand=True, padx=(12, 0))
        return bar

    def build_map(self):
        self.fig = Figure(figsize=(9, 5), facecolor="white")
        self.ax = self.fig.add_axes([0.01, 0.09, 0.98, 0.9])
        self.canvas = FigureCanvasTkAgg(self.fig, master=self.root)
        return self.canvas.get_tk_widget()

    def build_side_panel(self):
        """White panel beside the map: each robot's tour, then the mission stats."""
        style = ttk.Style()
        style.configure("Panel.TFrame", background="white")
        style.configure("Panel.TLabel", background="white", foreground=INK)
        style.configure("Muted.Panel.TLabel", foreground=MUTED, font=self.small)
        style.configure("Title.Panel.TLabel", font=self.bold)

        panel = ttk.Frame(self.root, style="Panel.TFrame", padding=(16, 12))
        self.tour_title = self.section(panel, first=True)
        # One row per robot, filled in by draw_tours; labels wrap and size themselves.
        self.tour_rows = ttk.Frame(panel, style="Panel.TFrame")
        self.tour_rows.pack(fill="x")
        self.tour_labels = []
        self.replan_label = ttk.Label(panel, style="Muted.Panel.TLabel", justify="left")
        self.replan_label.pack(anchor="w", pady=(6, 0))

        self.section(panel).configure(text="Final tours (whole mission)")
        # One row per robot, filled in by draw_final_tours after each run.
        self.final_rows = ttk.Frame(panel, style="Panel.TFrame")
        self.final_rows.pack(fill="x")
        ttk.Label(panel, text="Moves travelled, then the tasks each robot served",
                  style="Muted.Panel.TLabel").pack(anchor="w", pady=(6, 0))

        self.stats_title = self.section(panel)
        table = ttk.Frame(panel, style="Panel.TFrame")
        table.pack(fill="x")
        self.stats = {}
        # Wait and distance are the two sums in the objective, so they carry its symbols.
        for row, (key, name) in enumerate([("served", "Tasks served"), ("wait", "Wait (Σw)"),
                                           ("dist", "Distance (Σe)"),
                                           ("J", "Objective (J)"), ("replans", "Replans")]):
            ttk.Label(table, text=name, style="Panel.TLabel", foreground=MUTED).grid(
                row=row, column=0, sticky="w", pady=1)
            self.stats[key] = ttk.Label(table, style="Panel.TLabel")
            self.stats[key].grid(row=row, column=1, sticky="w", padx=(16, 0), pady=1)
        ttk.Label(panel, text="J = (1 − λ)Σw + λΣe, the objective being minimised",
                  style="Muted.Panel.TLabel").pack(anchor="w", pady=(6, 0))
        return panel

    def section(self, panel, first=False):
        """A section heading with a thin rule under it; returns the heading label."""
        title = ttk.Label(panel, style="Title.Panel.TLabel")
        title.pack(anchor="w", pady=(0 if first else 20, 0))
        ttk.Separator(panel).pack(fill="x", pady=(4, 8))
        return title

    def build_settings(self):
        bar = ttk.Frame(self.root)
        for label, widget in [
            ("Algorithm", ttk.Combobox(bar, textvariable=self.algorithm, values=list(ALGORITHMS),
                                       state="readonly", width=10)),
            ("Idle", ttk.Combobox(bar, textvariable=self.idle, values=list(IDLE_POLICIES),
                                  state="readonly", width=7)),
            ("λ (weight on energy)", ttk.Combobox(bar, textvariable=self.lam, state="readonly",
                                                  values=[f"{v:g}" for v in LAMBDAS], width=5)),
            ("Robots", ttk.Spinbox(bar, textvariable=self.robots, from_=1, to=8, width=4,
                                   command=self.rerun)),
            ("Scenario", ttk.Spinbox(bar, textvariable=self.seed, from_=0, to=999, width=5,
                                     command=self.rerun)),
        ]:
            ttk.Label(bar, text=label, foreground=MUTED).pack(side="left", padx=(0, 6))
            widget.pack(side="left", padx=(0, 24))
            widget.bind("<<ComboboxSelected>>", lambda _: self.rerun())
            widget.bind("<Return>", lambda _: self.rerun())
        return bar

    # --- simulation ---------------------------------------------------------
    def rerun(self):
        self.pause()
        try:
            m, seed = int(self.robots.get()), int(self.seed.get())
        except (tk.TclError, ValueError):
            return                                   # half-typed number; wait for a valid one
        self.inst = make_instance(seed=seed)
        self.res = run(self.inst, m=m, lam=float(self.lam.get()), horizon=HORIZON,
                       algorithm=self.algorithm.get(), idle=self.idle.get(), record=True)
        self.t_end = len(self.res.trajectories[0]) - 1
        self.names = task_names(self.inst)
        self.setup_map()
        self.draw_final_tours()
        self.time_scale.configure(to=max(self.t_end, 1))
        self.show(min(self.step, self.t_end))

    def plan_at(self, step):
        """The latest plan made at or before `step`: (time made, index, its tours)."""
        index = max(i for i, (made, _) in enumerate(self.res.plans) if made <= step)
        made, tours = self.res.plans[index]
        return made, index, tours

    # --- map ------------------------------------------------------------------
    def setup_map(self):
        ax, g = self.ax, self.inst.grid
        ax.clear()
        ax.set_xlim(-0.5, g.width - 0.5)
        ax.set_ylim(-0.5, g.height - 0.5)
        ax.set_aspect("equal")
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_linewidth(0.8)
        # Grid lines as one collection: much faster to redraw than tick gridlines.
        x0, x1, y0, y1 = -0.5, g.width - 0.5, -0.5, g.height - 0.5
        lines = ([[(x - 0.5, y0), (x - 0.5, y1)] for x in range(g.width + 1)]
                 + [[(x0, y - 0.5), (x1, y - 0.5)] for y in range(g.height + 1)])
        ax.add_collection(LineCollection(lines, colors=GRID_LINE, linewidths=0.5, zorder=0))
        for (x, y) in g.obstacles:
            ax.add_patch(Rectangle((x - 0.5, y - 0.5), 1, 1, color=MUTED))
        dx, dy = self.inst.depot
        ax.scatter([dx], [dy], marker="s", s=150, facecolor="none", edgecolor=INK,
                   linewidth=1.5, zorder=2)
        pseudo_depot = issubclass(IDLE_POLICIES[self.idle.get()], PseudoDepot)
        if pseudo_depot:                             # where idle robots wait (default alpha)
            points, _ = pseudo_depots(self.inst, PseudoDepot().alpha)
            ax.scatter([p[0] for p in points], [p[1] for p in points], marker="D", s=90,
                       facecolor="none", edgecolor=INK, linewidth=1.2, linestyle=(0, (2, 1)), zorder=2)

        self.high_art = ax.scatter([], [], marker="s", s=40, zorder=3)
        self.low_art = ax.scatter([], [], marker="o", s=28, zorder=3)
        self.task_labels = {task: self.task_label(task, g) for task in self.inst.all_tasks}
        m = len(self.res.trajectories)
        color = [ROBOT_COLORS[i % len(ROBOT_COLORS)] for i in range(m)]
        self.plan_lines = [ax.plot([], [], color=color[i], linewidth=1, linestyle=(0, (3, 2)),
                                   alpha=0.8, zorder=2)[0] for i in range(m)]
        self.trails = [ax.plot([], [], color=color[i], linewidth=2, alpha=0.6, zorder=4)[0]
                       for i in range(m)]
        start = [path[0] for path in self.res.trajectories]
        self.robot_art = ax.scatter([p[0] for p in start], [p[1] for p in start], s=70, c=color,
                                    edgecolors="white", linewidths=1, zorder=5)

        def key(marker, size, face, edge, style="", width=1.2):
            return Line2D([], [], linestyle=style, marker=marker, markersize=size, color=edge,
                          markerfacecolor=face, markeredgecolor=edge, markeredgewidth=width)
        handles = [key("s", 6, INK, INK), key("o", 5, MUTED, MUTED), key("s", 6, "none", FAINT),
                   key("o", 7, ROBOT_COLORS[0], "white"),
                   key("", 0, "none", ROBOT_COLORS[0], style="-", width=2),
                   key("", 0, "none", ROBOT_COLORS[0], style=(0, (3, 2))),
                   key("s", 9, "none", INK, width=1.5)]
        labels = ["sensor ($T_H$)", "low-level task ($T_L$)", "served", "robot",
                  "path travelled", "planned tour", "depot $D$"]
        if pseudo_depot:
            handles.append(key("D", 7, "none", INK))
            labels.append("pseudo-depot")
        ax.legend(handles, labels,
                  loc="upper center", bbox_to_anchor=(0.5, -0.01), ncol=len(labels), frameon=False,
                  fontsize=10 if pseudo_depot else 11, handletextpad=0.4,
                  columnspacing=0.9 if pseudo_depot else 1.4)            # the pseudo-depot entry makes it wider

    def task_label(self, task, g):
        """Small name label beside a task, on whichever side keeps it inside the map."""
        x, y = task.pos
        right = x < g.width - 4
        top = y < g.height - 2
        return self.ax.text(x + (0.6 if right else -0.6), y + (0.4 if top else -0.4), self.names[task],
                            ha="left" if right else "right", va="bottom" if top else "top",
                            fontsize=7, color=MUTED, visible=False, zorder=3, clip_on=True)

    # --- showing one time step --------------------------------------------------
    def show(self, step):
        self.step = step = max(0, min(step, self.t_end))
        res = self.res
        served = {task for task, at in res.done_at.items() if at <= step}
        # T_H is known from the start; a T_L task once its sensor has been served.
        known = list(self.inst.high_tasks)
        known += [low for high in known if high in served for low in high.cluster]
        made, index, tours = self.plan_at(step)
        remaining = [[task for task in tour if task not in served] for tour in tours]
        previous = {t for tour in res.plans[index - 1][1] for t in tour} if index else set()
        inserted = {t for tour in tours for t in tour} - previous if index else set()

        self.draw_map(step, known, served, remaining)
        self.draw_tours(step, remaining, inserted, made, index)

        # Same definitions as the objective in mrta/sim.py, evaluated up to this step.
        wait = sum(res.done_at[t] if t in served else step for t in known)
        dist = sum(sum(a != b for a, b in zip(p[:step], p[1:step + 1])) for p in res.trajectories)
        self.stats_title.configure(text=f"Mission up to time {step}")
        self.stats["served"].configure(text=f"{len(served)} / {len(known)}")
        self.stats["wait"].configure(text=f"{wait} time units")
        self.stats["dist"].configure(text=f"{dist} cells")
        self.stats["J"].configure(text=f"{1 - res.lam:g} × {wait} + {res.lam:g} × {dist} = "
                                       f"{(1 - res.lam) * wait + res.lam * dist:g}")
        self.stats["replans"].configure(text=f"{index}")
        done = "  (end)" if step == self.t_end else ""
        self.time_label.configure(text=f"Time: {step} / {self.t_end}{done}")
        if round(float(self.time_scale.get())) != step:
            self.time_scale.set(step)

    def draw_map(self, step, known, served, remaining):
        for level, art, color in (("H", self.high_art, INK), ("L", self.low_art, MUTED)):
            shown = [task for task in known if task.level == level]
            art.set_offsets([t.pos for t in shown] or [[float("nan")] * 2])
            art.set_facecolor(["none" if t in served else color for t in shown] or [color])
            art.set_edgecolor([FAINT if t in served else color for t in shown] or [color])
        known_set = set(known)
        for task, text in self.task_labels.items():
            text.set_visible(task in known_set and task not in served)

        for i, path in enumerate(self.res.trajectories):
            # the whole path so far, so each robot's share of the mission stays visible
            seg = path[:step + 1]
            self.trails[i].set_data([p[0] for p in seg], [p[1] for p in seg])
            plan = [path[step]] + [task.pos for task in remaining[i]]
            self.plan_lines[i].set_data([p[0] for p in plan], [p[1] for p in plan])
        self.robot_art.set_offsets([path[step] for path in self.res.trajectories])
        self.canvas.draw_idle()

    def draw_tours(self, step, remaining, inserted, made, index):
        self.tour_title.configure(text=f"Tours at time {step}")
        if len(self.tour_labels) != len(remaining):          # robot count changed
            for widget in self.tour_rows.winfo_children():
                widget.destroy()
            self.tour_labels = []
            for i in range(len(remaining)):
                ttk.Label(self.tour_rows, text=f"R{i + 1}", style="Panel.TLabel", font=self.bold,
                          foreground=ROBOT_COLORS[i % len(ROBOT_COLORS)]).grid(
                    row=i, column=0, sticky="nw", pady=1)
                tour_label = ttk.Label(self.tour_rows, style="Panel.TLabel", wraplength=TOUR_WRAP)
                tour_label.grid(row=i, column=1, sticky="w", padx=(10, 0), pady=1)
                self.tour_labels.append(tour_label)
        for tour_label, tour in zip(self.tour_labels, remaining):
            stops = [self.names[t] + ("*" if t in inserted else "") for t in tour] + ["D"]
            tour_label.configure(text=" → ".join(stops))
        if index == 0:
            self.replan_label.configure(text="Initial plan (step 1a), no replans yet")
        else:
            self.replan_label.configure(text=f"Last replan (step 3a) at time {made}\n"
                                             f"* = task inserted at that replan")

    def draw_final_tours(self):
        """Each robot's whole mission: the set of tasks it served (each cluster after its
        sensor) and its tour length (moves, including the way back to the depot)."""
        for widget in self.final_rows.winfo_children():
            widget.destroy()
        res = self.res
        order = {task: n for n, task in enumerate(self.names)}   # names are in cluster order
        for i, length in enumerate(res.tour_lengths):
            served = sorted((t for t, robot in res.served_by.items() if robot == i), key=order.get)
            stops = "{" + ", ".join(self.names[t] for t in served) + "}" if served else "∅"
            # robot, moves (right-aligned, so the numbers line up), then the set, which
            # alone wraps
            ttk.Label(self.final_rows, text=f"R{i + 1}", style="Panel.TLabel", font=self.bold,
                      foreground=ROBOT_COLORS[i % len(ROBOT_COLORS)]).grid(row=i, column=0, sticky="nw", pady=1)
            ttk.Label(self.final_rows, text=str(length), style="Panel.TLabel", foreground=MUTED).grid(
                row=i, column=1, sticky="ne", padx=(10, 0), pady=1)
            ttk.Label(self.final_rows, text=stops, style="Panel.TLabel", wraplength=TOUR_WRAP - 40).grid(
                row=i, column=2, sticky="nw", padx=(10, 0), pady=1)

    # --- playback -------------------------------------------------------------
    def on_scale(self, value):
        step = round(float(value))
        if hasattr(self, "res") and step != self.step:
            self.pause()
            self.show(step)

    def toggle(self):
        if self.playing:
            self.pause()
            return
        if self.step >= self.t_end:
            self.show(0)
        self.playing = True
        self.play_btn.configure(text="⏸")
        self.root.after(1000 // STEPS_PER_SECOND, self.tick)

    def pause(self):
        self.playing = False
        if hasattr(self, "play_btn"):
            self.play_btn.configure(text="▶")

    def tick(self):
        if not self.playing:
            return
        if self.step < self.t_end:
            self.show(self.step + 1)
            self.root.after(1000 // STEPS_PER_SECOND, self.tick)
        else:
            self.pause()

    def step_by(self, delta):
        self.pause()
        self.show(self.step + delta)

    def reset(self):
        self.pause()
        self.show(0)


def task_names(instance):
    """Short names for every task, in cluster order: high-level tasks are numbered from
    the left of the coast (1, 2, …), and each low-level task gets its sensor's number
    plus a letter (1a, 1b, …, then aa, ab, … past z), so a cluster reads as belonging to
    its sensor. The depot stays D."""
    names = {}
    for k, high in enumerate(instance.high_tasks, start=1):
        names[high] = str(k)
        for j, low in enumerate(high.cluster, start=1):
            letters = ""
            while j:
                j, r = divmod(j - 1, 26)
                letters = chr(ord("a") + r) + letters
            names[low] = f"{k}{letters}"
    return names


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--algorithm", choices=list(ALGORITHMS),
                    help="algorithm for steps 1a and 3a to start with")
    ap.add_argument("--idle", choices=list(IDLE_POLICIES),
                    help="idle policy (where robots with no tasks go) to start with")
    args = ap.parse_args()
    root = tk.Tk()
    Viewer(root, args.algorithm, args.idle)
    root.mainloop()


if __name__ == "__main__":
    main()
