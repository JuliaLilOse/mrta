"""Interactive viewer: run one instance and watch the robots serve it.

    python -m scripts.gui                       # algorithm chosen in the window
    python -m scripts.gui --algorithm greedy    # start with this algorithm
    python -m scripts.gui --idle pseudo_depot        # and/or this idle policy

A Tkinter window with the time controls and then the settings on top, the map
(matplotlib) below them, and a fixed-width scrolling final-results panel on
the right.
1 time unit = the time a robot needs to move one grid cell. Play calculates changed settings in the background, then animates the mission.
End calculates if needed and shows the finished mission. Keys: space = play/pause, ← / → = step, Home = reset.
"""
import argparse
from queue import Queue, Empty
from threading import Thread
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, messagebox

import matplotlib
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.collections import LineCollection
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.colors import to_rgba
from matplotlib.patches import Circle, Rectangle
from matplotlib.offsetbox import DrawingArea, TextArea, HPacker, VPacker, AnchoredOffsetbox

from mrta import ALGORITHMS, IDLE_POLICIES, LAMBDAS, PseudoDepot
from mrta.idle import pseudo_depots
from scripts.data.collaboration_metrics import result_metrics
from scripts.data.viewer_jobs import Settings, run_job

MAX_SCENARIO = 999
MAX_SENSORS = 40
MAX_SERVICE_TIME = 60
HORIZON = 10000
STEPS_PER_SECOND = 10   # playback speed
PANEL_WIDTH = 370       # pixels; width of the side panel

# Robot colours use Okabe-Ito plus wine and olive from Paul Tol's palette.
# Omit yellow for contrast on white and reserve black for high-level tasks.
ROBOT_COLORS = ["#0072B2", "#E69F00", "#009E73", "#D55E00",
                "#CC79A7", "#56B4E9", "#882255", "#999933"]
from scripts.data.study_config import ALGORITHM_NAMES, POLICY_NAMES
ALGORITHM_LABELS = ALGORITHM_NAMES
IDLE_LABELS = POLICY_NAMES

INK, MUTED, FAINT, GRID_LINE = "#111111", "#666666", "#bbbbbb", "#ececec"
SERIF = ["Times New Roman", "Times", "DejaVu Serif"]

matplotlib.rcParams.update({"font.family": "serif", "font.serif": SERIF,
                            "mathtext.fontset": "stix"})

# Focused widgets that keep their own keys: editors keep the arrows, and every
# control also keeps space and Home.
EDITORS = {'Entry', 'TEntry', 'Spinbox', 'TSpinbox', 'TCombobox', 'Text'}
CONTROLS = EDITORS | {'Scale', 'TScale', 'Button', 'TButton', 'Checkbutton', 'TCheckbutton',
                      'Treeview', 'Scrollbar', 'TScrollbar'}


class Viewer:
    def __init__(self, root: tk.Tk, algorithm: str | None = None, idle: str | None = None,
                 service_time: int = 0, n_high: int = 30, predictive: bool = False):
        self.root = root
        root.title("MRTA simulator")
        family = next((f for f in SERIF if f in tkfont.families()), "TkDefaultFont")
        self.font = (family, 13)
        self.bold = (family, 13, "bold")
        self.small = (family, 11)
        style = ttk.Style(root)
        style.configure('.', font=self.font)
        body_font = tkfont.Font(root=root, font=self.small)
        heading_font = tkfont.Font(root=root, font=(family, 10, 'bold'))
        self.compare_widths = self.comparison_column_widths(body_font.measure, heading_font.measure)
        # Include panel padding and a visible vertical scrollbar.
        self.panel_width = max(PANEL_WIDTH, sum(self.compare_widths) + 70)

        self.step = 0
        self.playing = False
        self.timer_id = None
        self.poll_id = None
        self.settings_id = None
        self.settings_origin = None
        self.busy = False
        self.closed = False
        self.dirty = True
        self.setting_widgets = []
        self.predictive = tk.BooleanVar(value=predictive)
        self.algorithm = tk.StringVar(value=algorithm or next(iter(ALGORITHMS)))
        self.idle = tk.StringVar(value=idle or next(iter(IDLE_POLICIES)))
        self.algorithm_choices = {ALGORITHM_LABELS.get(code, code): code for code in ALGORITHMS}
        self.idle_choices = {IDLE_LABELS.get(code, code): code for code in IDLE_POLICIES}
        self.algorithm_label = tk.StringVar(value=ALGORITHM_LABELS.get(self.algorithm.get(), self.algorithm.get()))
        self.idle_label = tk.StringVar(value=IDLE_LABELS.get(self.idle.get(), self.idle.get()))
        self.lam = tk.StringVar(value="0.5")
        self.robots = tk.IntVar(value=4)
        self.seed = tk.StringVar(value="0")
        self.service_time = tk.StringVar(value=str(max(0, min(service_time, MAX_SERVICE_TIME))))
        self.n_high = tk.StringVar(value=str(max(1, min(n_high, MAX_SENSORS))))
        self.seed_input = tk.StringVar(value=self.seed.get())
        self.service_input = tk.StringVar(value=self.service_time.get())
        self.sensors_input = tk.StringVar(value=self.n_high.get())
        self.discovery_view = tk.BooleanVar(value=True)
        self.show_routes = tk.BooleanVar(value=True)
        self.show_names = tk.BooleanVar(value=False)
        self.comparison_reference = None
        self.comparison_open = False
        self.job_queue = Queue(maxsize=1)
        self.results_scrolls = []

        root.columnconfigure(0, weight=1)
        root.columnconfigure(1, minsize=self.panel_width)  # keep the map stable as comparison expands
        root.rowconfigure(3, weight=1)
        # Controls on top (time, then settings), the run below.
        self.build_toolbar().grid(row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=(24, 16))
        self.build_settings().grid(row=1, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 10))
        ttk.Separator(self.root).grid(row=2, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 8))
        self.build_map().grid(row=3, column=0, sticky="nsew", padx=(12, 6), pady=(0, 12))
        self.build_side_panel().grid(row=3, column=1, sticky="nsew", padx=(6, 12), pady=(0, 12))

        root.bind("<space>", lambda event: self.playback_shortcut(event, self.toggle))
        root.bind("<Left>", lambda event: self.timeline_shortcut(event, -1))
        root.bind("<Right>", lambda event: self.timeline_shortcut(event, 1))
        root.bind("<Home>", lambda event: self.playback_shortcut(event, self.reset))
        root.bind('<ButtonRelease-1>', self.clear_button_focus, add='+')
        root.protocol('WM_DELETE_WINDOW', self.close)
        for var in (self.predictive, self.algorithm, self.idle, self.lam, self.robots, self.seed, self.service_time, self.n_high):
            var.trace_add('write', self.settings_changed)
        self.time_label.configure(text='Time: 0')
        self.update_playback_controls()
        self.rerun('pause')

    def playback_shortcut(self, event, action):
        if event.widget.winfo_class() not in CONTROLS:
            action()
            return 'break'

    def timeline_shortcut(self, event, delta):
        if event.widget.winfo_class() not in EDITORS:
            self.step_by(delta)
            return 'break'

    # --- layout -------------------------------------------------------------
    def build_toolbar(self):
        bar = ttk.Frame(self.root)
        self.toolbar = bar
        self.play_btn = ttk.Button(bar, text="▶", width=3, command=self.toggle)
        self.play_btn.pack(side="left")
        self.reset_btn = ttk.Button(bar, text="⏮", width=3, command=self.reset)
        self.reset_btn.pack(side="left", padx=(4, 0))
        self.end_btn = ttk.Button(bar, text="⏭", width=3, command=self.jump_end)
        self.end_btn.pack(side="left", padx=(4, 0))
        self.time_scale = ttk.Scale(bar, from_=0, to=1, length=320, command=self.on_scale)
        # Override the scale's native fractional increments before its class binding.
        self.time_scale.bind('<Left>', lambda event: self.timeline_shortcut(event, -1))
        self.time_scale.bind('<Right>', lambda event: self.timeline_shortcut(event, 1))
        self.time_scale.pack(side="left", padx=(16, 16))
        self.time_label = ttk.Label(bar, font=self.bold, anchor='w')
        self.time_label.pack(side='left')
        self.status_label = ttk.Label(bar, text='', width=48, anchor='e', font=self.small, foreground=MUTED)
        self.status_label.pack(side='right', padx=(12, 0))
        return bar

    def build_map(self):
        self.fig = Figure(figsize=(9, 5), facecolor="white")
        self.ax = self.fig.add_axes([0.01, 0.16, 0.98, 0.83])
        self.canvas = FigureCanvasTkAgg(self.fig, master=self.root)
        self.canvas.mpl_connect('motion_notify_event', self.hover_task)
        return self.canvas.get_tk_widget()

    def scrollable_panel(self, parent):
        panel = ttk.Frame(parent, padding=(14, 14))
        panel.rowconfigure(0, weight=1)
        panel.columnconfigure(0, weight=1)
        canvas = tk.Canvas(panel, highlightthickness=0, width=1, height=1)
        scroll = ttk.Scrollbar(panel, command=canvas.yview)
        def update_scrollbar(first, last):
            scroll.set(first, last)
            if float(first) <= 0 and float(last) >= 1:
                scroll.grid_remove()
            elif not scroll.winfo_manager():
                scroll.grid(row=0, column=1, sticky='ns')

        canvas.configure(yscrollcommand=update_scrollbar)
        canvas.grid(row=0, column=0, sticky='nsew')
        # A native frame covers unused canvas space. On macOS a flat Canvas
        # background cannot match the system's textured/dynamic frame surface.
        backdrop = ttk.Frame(canvas)
        backdrop_window = canvas.create_window((0, 0), window=backdrop, anchor='nw')
        body = ttk.Frame(canvas, padding=(3, 0, 6, 6))
        window = canvas.create_window((0, 0), window=body, anchor='nw')
        backdrop.lower(body)

        def resize(event):
            canvas.itemconfigure(backdrop_window, width=event.width, height=event.height)
            canvas.itemconfigure(window, width=event.width)
            canvas.configure(scrollregion=canvas.bbox('all'))

        canvas.bind('<Configure>', resize)
        body.bind('<Configure>', lambda event: canvas.configure(scrollregion=canvas.bbox('all')))
        self.results_scrolls.append(canvas)
        return panel, body

    @staticmethod
    def scroll_results(event, canvas):
        """Scroll the whole results panel, including when the pointer is over a table."""
        first, last = canvas.yview()
        if first <= 0 and last >= 1:
            return
        if getattr(event, 'num', None) in (4, 5):
            units = -1 if event.num == 4 else 1
        else:
            delta = event.delta
            if not delta:
                return
            # Aqua sends small deltas; Windows typically sends multiples of 120.
            scale = 1 if canvas.tk.call('tk', 'windowingsystem') == 'aqua' else 120
            units = -int(delta / scale) or (-1 if delta > 0 else 1)
        canvas.yview_scroll(units, 'units')
        return 'break'

    def bind_results_scrolling(self):
        for canvas in self.results_scrolls:
            def bind(widget, target=canvas):
                for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
                    widget.bind(sequence, lambda event, c=target: self.scroll_results(event, c))
                for child in widget.winfo_children():
                    bind(child, target)
            bind(canvas)

    @staticmethod
    def comparison_column_widths(measure_body, measure_heading):
        """Allow for headings and representative formatted values at the actual font size."""
        return tuple(max(measure_body(value), measure_heading(title)) + 18
                     for title, value in zip(
                         ('Measure', 'Reference', 'Current', 'Difference'),
                         ('Total completion time', '999,999.9', '999,999.9', '+999,999.9')))

    def build_side_panel(self):
        panel = ttk.Frame(self.root, width=self.panel_width, height=500)
        panel.pack_propagate(False)
        contents, body = self.scrollable_panel(panel)
        contents.pack(fill='both', expand=True)
        self.results_panel = panel
        self.results_title = ttk.Label(body, text='Performance', font=self.bold)
        self.results_title.pack(anchor='w', pady=(0, 8))
        self.result_config = ttk.Label(body, text='Preparing mission…', wraplength=self.panel_width-70,
                                       font=self.small)
        self.result_config.pack(anchor='w', pady=(2, 5))
        columns = ('metric', 'sum', 'mean', 'max')
        self.performance_table = ttk.Treeview(body, columns=columns, show='headings', height=2,
                                              selectmode='none', style='Results.Treeview')
        for key, title, width in zip(columns, ['Measure', 'Total', 'Average', 'Max'], [115, 80, 70, 70]):
            self.performance_table.heading(key, text=title)
            self.performance_table.column(key, width=width, minwidth=55, anchor='w' if key=='metric' else 'center')
        self.performance_table.pack(fill='x')
        self.performance_table.insert('', 'end', iid='fleet_travel', values=('Tour length', '—', '—', '—'))
        self.performance_table.insert('', 'end', iid='completion_time', values=('Completion time', '—', '—', '—'))
        summary = ttk.Frame(body)
        summary.pack(fill='x', pady=(12, 8))
        summary.columnconfigure((0, 1), weight=1, uniform='summary')
        self.objective_box = ttk.LabelFrame(summary, text='Objective J', padding=8)
        self.objective_box.grid(row=0, column=0, sticky='nsew', padx=(0, 5))
        self.objective_value = ttk.Label(self.objective_box, text='—', font=self.bold)
        self.objective_value.pack(anchor='w', pady=(0, 5))
        ttk.Label(self.objective_box, text='J = (1 − λ) × Σ completion time\n     + λ × fleet travel',
                  font=(self.small[0], 9)).pack(anchor='w')
        self.clusters_box = ttk.LabelFrame(summary, text='Clusters shared', padding=8)
        self.clusters_box.grid(row=0, column=1, sticky='nsew', padx=(5, 0))
        self.cluster_value = ttk.Label(self.clusters_box, text='—', font=self.bold)
        self.cluster_value.pack(anchor='w', pady=(0, 5))
        ttk.Label(self.clusters_box, text='Clusters with at least\ntwo low-level tasks.',
                  font=(self.small[0], 9)).pack(anchor='w')
        ttk.Separator(body).pack(fill='x', pady=9)
        ttk.Label(body, text='Individual robots', font=self.bold).pack(anchor='w', pady=(0, 4))
        columns = ('robot', 'tour', 'tasks', 'high', 'own', 'picked', 'finish')
        self.robot_table = ttk.Treeview(body, columns=columns, show='headings', height=4, selectmode='none', style='Results.Treeview')
        for key, title, width in zip(columns, ['Robot', 'Tour length', 'Tasks', 'High-level', 'Own', 'Pickup', 'Finish'],
                                     [42, 48, 42, 56, 42, 52, 48]):
            self.robot_table.heading(key, text=title)
            self.robot_table.column(key, width=width, minwidth=32, anchor='center')
        self.robot_table.pack(fill='x')
        ttk.Label(body, text='Own: tasks from this robot’s discoveries.\nPickup: tasks discovered by another robot.\nFinish is the last task completion.',
                  wraplength=self.panel_width-70, font=self.small, justify='left').pack(anchor='w', pady=(5, 4))
        ttk.Separator(body).pack(fill='x', pady=(12, 8))
        self.compare_toggle = ttk.Button(body, text='▸ Compare', command=self.toggle_compare_section)
        self.compare_toggle.pack(fill='x', pady=(0, 6))
        self.comparison_section = ttk.Frame(body)
        compare_body = self.comparison_section
        self.compare_button = ttk.Button(compare_body, text='Use current run as reference',
                                         command=self.use_current_reference, state='disabled')
        self.compare_button.pack(anchor='w', pady=(0, 12))
        self.compare_status = ttk.Label(compare_body, text='Complete a mission to start comparing.',
                                        font=self.small, wraplength=self.panel_width-70)
        self.compare_status.pack(anchor='w', pady=(0, 6))
        self.comparison_frame = ttk.Frame(compare_body)
        self.comparison_heading = ttk.Label(self.comparison_frame, text='Changes from reference',
                                            font=(self.small[0], self.small[1], 'bold'))
        self.comparison_heading.pack(anchor='w', pady=(0, 6))
        self.comparison_label = ttk.Label(self.comparison_frame, font=self.small,
                                         wraplength=self.panel_width-70)
        self.comparison_label.pack(anchor='w', pady=(4, 12))
        self.comparison_table = ttk.Treeview(self.comparison_frame,
            columns=('measure', 'previous', 'current', 'change'), show='headings',
            height=8, selectmode='none', style='Compare.Treeview')
        for key, title, width in zip(('measure', 'previous', 'current', 'change'),
                                     ('Measure', 'Reference', 'Current', 'Difference'), self.compare_widths):
            self.comparison_table.heading(key, text=title)
            self.comparison_table.column(key, width=width, minwidth=width,
                                         anchor='w' if key=='measure' else 'center')
        self.comparison_table.pack(fill='x')
        self.comparison_note = ttk.Label(self.comparison_frame, font=(self.small[0], 10),
                                        wraplength=self.panel_width-70)
        self.comparison_note.pack(anchor='w', pady=(8, 10))

        self.apply_results_theme()
        self.bind_results_scrolling()
        self.root.bind('<<ThemeChanged>>', lambda event: self.apply_results_theme(), add='+')
        return panel

    def build_settings(self):
        bar = ttk.Frame(self.root)
        main = ttk.Frame(bar)
        main.pack(anchor='w')
        def field(label, widget, state='readonly'):
            column = len(self.setting_widgets) * 2
            ttk.Label(main, text=label).grid(row=0, column=column, sticky='w', padx=(0, 5))
            widget.grid(row=0, column=column+1, sticky='w', padx=(0, 12))
            self.setting_widgets.append((widget, state))
            return widget
        def numeric(label, variable, draft, lo, hi):
            commit = lambda: self.commit_number(variable, draft, label, lo, hi)
            widget = field(label, ttk.Spinbox(main, textvariable=draft, from_=lo, to=hi,
                                               increment=5, width=4, command=commit), 'normal')
            widget.bind('<Return>', lambda event: commit())
            return widget
        self.scenario_widget = numeric('Scenario', self.seed, self.seed_input, 0, MAX_SCENARIO)
        for label, variable, values, width, callback in [
            ('Algorithm', self.algorithm_label, list(self.algorithm_choices), 12,
             lambda event: self.algorithm.set(self.algorithm_choices[self.algorithm_label.get()])),
            ('Idle policy', self.idle_label, list(self.idle_choices), 18,
             lambda event: self.idle.set(self.idle_choices[self.idle_label.get()])),
            ('λ', self.lam, [f'{v:g}' for v in LAMBDAS], 4, None),
            ('Robots', self.robots, list(range(1, 9)), 3, None),
        ]:
            widget = field(label, ttk.Combobox(main, textvariable=variable, values=values,
                                               state='readonly', width=width))
            if callback:
                widget.bind('<<ComboboxSelected>>', callback)
            widget.bind('<<ComboboxSelected>>', self.clear_dropdown_focus, add='+')
        numeric('High-level tasks', self.n_high, self.sensors_input, 1, MAX_SENSORS)
        numeric('Service time', self.service_time, self.service_input, 0, MAX_SERVICE_TIME)
        toggles = ttk.Frame(bar)
        toggles.pack(anchor="w")
        toggle = ttk.Checkbutton(toggles, text="Predictive planning",
                                 variable=self.predictive)
        toggle.pack(side="left")
        self.setting_widgets.append((toggle, "normal"))
        # A display option, not a setting: it redraws without recalculating.
        ttk.Checkbutton(toggles, text="Show tours", variable=self.show_routes,
                        command=self.redraw_routes).pack(side="left", padx=(16, 0))
        return bar

    def redraw_routes(self):
        """Show or hide tour lines and their legend group at the current step."""
        if not hasattr(self, 'map_legend'):
            return
        self.map_legend.remove()
        self.draw_legend(*self.legend_args)
        if hasattr(self, 'res') and hasattr(self, 'trails'):
            self.show(self.step)
        else:
            self.canvas.draw_idle()

    # --- simulation ---------------------------------------------------------
    def commit_number(self, variable, draft, label, lower, upper):
        try:
            value = int(draft.get())
        except (tk.TclError, ValueError):
            self.show_input_error(f'{label}: enter a whole number from {lower}–{upper}.')
            return 'break'
        value = max(lower, min(value, upper))
        draft.set(str(value))
        self.set_status()
        if int(variable.get()) != value:
            variable.set(str(value))
        if hasattr(self.root, 'focus_get'):
            focused = self.root.focus_get()
            if focused is not None and focused.winfo_class() in ('TSpinbox', 'Spinbox'):
                focused.selection_clear()
                self.root.focus_set()
        return 'break'

    def clamp_settings(self):
        self.clamping = True
        try:
            for variable, lower, upper in ((self.service_time, 0, MAX_SERVICE_TIME),
                                           (self.n_high, 1, MAX_SENSORS), (self.seed, 0, MAX_SCENARIO)):
                try:
                    value = int(variable.get())
                    bounded = max(lower, min(value, upper))
                    if value != bounded:
                        variable.set(bounded)
                except (tk.TclError, ValueError):
                    pass  # Keep incomplete typing; normal validation handles it.
        finally:
            self.clamping = False

    def read_settings(self):
        self.clamp_settings()
        def number(variable, label, lower, upper, integer=True):
            message = f'{label}: enter {"a whole number" if integer else "a number"} from {lower}–{upper}.'
            try:
                value = int(str(variable.get())) if integer else float(variable.get())
            except (tk.TclError, ValueError, OverflowError):
                raise ValueError(message) from None
            if not lower <= value <= upper:
                raise ValueError(message)
            return value
        return Settings(number(self.robots, 'Fleet size', 1, 8),
                        number(self.seed, 'Scenario', 0, MAX_SCENARIO),
                        number(self.n_high, 'High-level tasks', 1, MAX_SENSORS),
                        number(self.lam, 'λ', 0, 1, False), self.algorithm.get(), self.idle.get(),
                        number(self.service_time, 'Service time', 0, MAX_SERVICE_TIME),
                        self.predictive.get())

    def set_status(self, text='', error=False):
        self.status_label.configure(text=text, foreground='#B42318' if error else MUTED)

    def show_input_error(self, error):
        self.set_status(str(error), error=True)

    def settings_changed(self, *_):
        if self.busy or self.closed or getattr(self, "clamping", False):
            return
        if self.settings_origin is None:
            self.settings_origin = (self.step, self.playing)
        self.pause()
        self.cancel_settings_update()
        try:
            self.dirty = self.read_settings() != getattr(self, 'displayed_settings', None)
        except (tk.TclError, ValueError):
            self.dirty = True
        self.update_playback_controls()
        self.set_status()
        if self.dirty:
            self.settings_id = self.root.after(300, self.apply_settings)
        else:
            self.settings_origin = None

    def cancel_settings_update(self):
        if self.settings_id is not None:
            self.root.after_cancel(self.settings_id)
            self.settings_id = None

    def apply_settings(self):
        self.settings_id = None
        if self.closed or self.busy or not self.dirty:
            return
        try:
            self.read_settings()
        except ValueError as error:
            self.show_input_error(error)
            return
        self.rerun('resume')

    def update_playback_controls(self):
        self.play_btn.configure(state='disabled' if self.busy else 'normal',
                                text='⏸' if self.playing else '▶')
        self.end_btn.configure(state='disabled' if self.busy else 'normal')
        state = 'disabled' if self.busy or self.dirty or not hasattr(self, 'res') else 'normal'
        self.reset_btn.configure(state=state)
        self.time_scale.configure(state=state)

    def set_result_status(self, text):
        if not hasattr(self, 'result_config'):
            return
        self.result_config.configure(text=text)
        if text:
            self.result_config.pack(after=self.results_title, anchor='w', pady=(2, 5))
        else:
            self.result_config.pack_forget()

    def set_busy(self, value):
        self.busy = value
        self.set_result_status('Updating results…' if value else '')
        if hasattr(self, 'compare_status') and value:
            self.compare_status.configure(text='Updating results… Reference stays fixed.')
        if hasattr(self, 'compare_button'):
            eligible = hasattr(self, 'res') and self.mission_metrics()['mission_complete']
            self.compare_button.configure(state='normal' if not value and eligible else 'disabled')
        self.update_playback_controls()
        for widget, normal in self.setting_widgets:
            widget.configure(state='disabled' if value else normal)

    def rerun(self, action="play"):
        if self.busy or self.closed:
            return
        self.cancel_settings_update()
        origin_step, origin_playing = self.settings_origin or (self.step, self.playing)
        self.pause()
        try:
            settings = self.read_settings()
        except ValueError as error:
            self.show_input_error(error)
            return
        self.pending_settings = settings
        self.pending_action = action
        self.pending_step = 0 if action == 'pause' else origin_step
        self.pending_playing = action == 'play' or (action == 'resume' and origin_playing)
        self.set_busy(True)
        self.set_status('Calculating…')
        # No Tk access in the worker. Closing the app need not wait for a long
        # simulation; the daemon cannot schedule UI callbacks after shutdown.
        self.worker = Thread(target=run_job, args=(settings, self.job_queue, HORIZON),
                             kwargs={'preview': not hasattr(self, 'res')}, daemon=True)
        try:
            self.worker.start()
        except Exception as exc:
            self.set_busy(False)
            self.set_result_status('Unable to start calculation.')
            self.set_status('Unable to start calculation. Previous result kept.', error=True)
            messagebox.showerror('Calculation failed', str(exc))
            return
        self.poll_id = self.root.after(50, self.poll_job)

    def poll_job(self):
        self.poll_id = None
        if self.closed:
            return
        try:
            status, payload = self.job_queue.get_nowait()
        except Empty:
            self.poll_id = self.root.after(50, self.poll_job)
            return
        if status == 'preview':
            self.draw_initial_map(payload, self.pending_settings)
            self.poll_id = self.root.after(50, self.poll_job)
            return
        self.set_busy(False)
        if status == 'error':
            self.set_result_status('Calculation failed — previous results shown.' if hasattr(self, 'res') else 'Calculation failed.')
            self.set_status('Calculation failed. Previous result kept; adjust settings and press Play or Finish.', error=True)
            messagebox.showerror('Calculation failed', payload)
            return
        self.inst, self.res = payload
        self.displayed_settings = self.pending_settings
        self.dirty = False
        self.settings_origin = None
        self.draw_results()
        self.t_end = len(self.res.trajectories[0]) - 1
        self.names = task_names(self.inst)
        self.setup_map()
        # Suppress scale callbacks until its range and frame agree.
        self.busy = True
        try:
            self.time_scale.configure(to=max(self.t_end, 1))
            self.show(self.t_end if self.pending_action == "end" else min(self.pending_step, self.t_end))
        finally:
            self.busy = False
        self.update_playback_controls()
        self.set_status()
        if self.pending_playing and self.step < self.t_end:
            self.toggle()

    def draw_initial_map(self, instance, settings):
        """Show only initially known objects, before planning has finished.

        Do not inspect the grid distance cache: the worker may still update it.
        No Result or future discovery information is needed for this preview.
        """
        ax = self.clear_map(instance)
        sensors = instance.high_tasks
        self.initial_sensor_art = ax.scatter([t.pos[0] for t in sensors], [t.pos[1] for t in sensors],
                                             marker='s', s=40, color=INK)
        x, y = instance.depot
        for i in range(settings.robots):
            ax.scatter([x], [y], s=70, color=ROBOT_COLORS[i], edgecolors='white')
        ax.annotate(f'{settings.robots} robots at depot', (x,y), xytext=(0,12),
                    textcoords='offset points', ha='center', fontsize=9)
        self.draw_legend(settings.robots, self.discovery_view.get(),
                         issubclass(IDLE_POLICIES[settings.idle], PseudoDepot))
        self.time_label.configure(text='Time: 0 (preparing)')
        self.canvas.draw_idle()

    def close(self):
        self.closed = True
        self.cancel_settings_update()
        self.pause()
        if self.poll_id is not None:
            self.root.after_cancel(self.poll_id)
            self.poll_id = None
        self.root.destroy()

    def plan_at(self, step):
        """The latest plan made at or before `step`: (time made, index, its tours)."""
        index = max(i for i, (made, _) in enumerate(self.res.plans) if made <= step)
        made, tours = self.res.plans[index]
        return made, index, tours

    def mission_metrics(self):
        """A finished mission is immutable in the viewer; summarize it only once."""
        cached = getattr(self, '_mission_metrics', None)
        if cached is None or cached[0] is not self.res or cached[1] is not self.inst:
            cached = (self.res, self.inst, result_metrics(self.res, self.inst))
            self._mission_metrics = cached
        return cached[2]

    def draw_results(self):
        metrics = self.mission_metrics()
        complete = metrics['mission_complete']
        self.set_result_status('' if complete else
                               'Incomplete mission — final totals unavailable; robot rows show completed work.')
        fmt = lambda value: '—' if value is None else f'{value:,.1f}'
        tour_lengths = [metrics[k] if complete else None
                        for k in ('fleet_travel', 'mean_tour_length', 'max_tour_length')]
        completion_times = [metrics[k] if complete else None
                            for k in ('total_completion_time', 'mean_completion_time', 'max_completion')]
        self.performance_table.item('fleet_travel', values=('Tour length', *map(fmt, tour_lengths)))
        self.performance_table.item('completion_time', values=('Completion time', *map(fmt, completion_times)))
        self.objective_value.configure(text=fmt(metrics['objective'] if complete else None))
        rate = metrics['shared_cluster_rate']
        if complete and rate is not None:
            shared = f"{metrics['shared_clusters']} / {metrics['eligible_clusters']} ({100*rate:.1f}%)"
        else:
            shared = '— (no eligible clusters)' if complete else '—'
        self.cluster_value.configure(text=shared)
        self.robot_table.configure(height=len(metrics['robot_work']))
        for item in self.robot_table.get_children():
            self.robot_table.delete(item)
        for robot in metrics['robot_work']:
            i = robot['robot']
            # Row tints (tags R1, R2, …) are set by apply_results_theme.
            self.robot_table.insert('', 'end', tags=(f'R{i}',), values=(
                f'R{i}', robot['tour_length'], robot['high_tasks'] + robot['low_tasks'],
                robot['high_tasks'], robot['own_discovered_tasks'], robot['other_discovered_tasks'],
                '—' if robot['completion_time'] is None else robot['completion_time']))
        self.ensure_comparison_reference()
        self.draw_comparison()

    def clear_dropdown_focus(self, event):
        event.widget.selection_clear()
        self.root.focus_set()

    def clear_button_focus(self, event):
        if event.widget.winfo_class() in ('TButton', 'TCheckbutton'):
            self.root.after_idle(self.root.focus_set)

    def toggle_compare_section(self):
        self.comparison_open = not self.comparison_open
        if self.comparison_open:
            self.comparison_section.pack(fill='x', pady=(8, 0))
            self.compare_toggle.configure(text='▾ Compare')
            self.ensure_comparison_reference()
        else:
            self.comparison_section.pack_forget()
            self.compare_toggle.configure(text='▸ Compare')

    def ensure_comparison_reference(self):
        if (getattr(self, 'comparison_open', False) and self.comparison_reference is None
                and not self.busy and hasattr(self, 'res')):
            self.use_current_reference()

    def use_current_reference(self):
        if not self.busy and hasattr(self, 'res') and self.mission_metrics()['mission_complete']:
            self.comparison_reference = (self.displayed_settings, self.mission_metrics())
        self.draw_comparison()

    def apply_results_theme(self):
        style = ttk.Style(self.root)
        background = style.lookup('Treeview', 'background') or self.root.cget('background')
        rgb = self.root.winfo_rgb(background)
        dark = sum(rgb) / (3 * 65535) < .5
        theme = (style.theme_use(), dark)
        if getattr(self, 'results_theme', None) == theme:
            return
        self.results_theme = theme

        # Labels and headings inherit native text colors. On Aqua their
        # surfaces can differ from the color returned by a style lookup.
        for name, height in (('Results.Treeview', 21), ('Compare.Treeview', 23)):
            style.configure(name, font=self.small, rowheight=height)
            style.configure(name + '.Heading', font=self.small)

        # Tinted rows supply both colors so their text stays readable.
        ink, base, band, summary = (
            ('#f0f0f0', '#26292e', '#30353c', '#353f4c') if dark
            else (INK, '#ffffff', '#f6f8fb', '#eaf1fc')
        )
        base_rgb = matplotlib.colors.to_rgb(base)
        for tag, color in (('tour', band), ('completion_time', base), ('summary', summary)):
            self.comparison_table.tag_configure(tag, background=color, foreground=ink)
        for i, color in enumerate(ROBOT_COLORS, 1):
            robot_rgb = matplotlib.colors.to_rgb(color)
            tint = matplotlib.colors.to_hex(tuple(.88*b + .12*c for b,c in zip(base_rgb, robot_rgb)))
            self.robot_table.tag_configure(f'R{i}', background=tint, foreground=ink)

    def draw_comparison(self):
        if not hasattr(self, 'compare_button') or not hasattr(self, 'res'):
            return
        previous = self.comparison_reference
        current = self.mission_metrics()
        self.compare_button.configure(state='normal' if not self.busy and current['mission_complete'] else 'disabled')
        if previous is None and current['mission_complete']:
            # Prepare the initial comparison while the Overview is visible.
            # Expanding Compare still captures the reference, but needs no rebuild.
            previous = (self.displayed_settings, current)
        elif previous is None:
            self.comparison_frame.pack_forget()
            return
        self.compare_status.configure(text='Reference stays fixed until you replace it.')
        config, old = previous
        render_key = (id(self.res), config, id(old))
        if getattr(self, '_comparison_render_key', None) == render_key:
            return
        description, rows, note = self.comparison_data(config, old, self.displayed_settings, current)
        self.comparison_label.configure(text=description)
        self.comparison_note.configure(text=note)
        for item in self.comparison_table.get_children():
            self.comparison_table.delete(item)
        for index, row in enumerate(rows):
            self.comparison_table.insert('', 'end', values=row,
                                         tags=('tour' if index < 3 else 'completion_time' if index < 6 else 'summary',))
        self.comparison_table.configure(height=max(1, len(rows)))
        self.comparison_frame.pack(after=self.compare_button, anchor='w', fill='x', pady=(0, 6))
        self._comparison_render_key = render_key

    @staticmethod
    def comparison_data(config, old, current_config, current):
        changed = []
        for field, label, names in (
            ('algorithm', 'Algorithm', ALGORITHM_LABELS), ('idle', 'Idle policy', IDLE_LABELS),
            ('predictive', 'Predictive planning', {True: 'On', False: 'Off'}),
            ('robots', 'Robots', None), ('sensors', 'High-level tasks', None),
            ('seed', 'Scenario', None), ('service_time', 'Service time', None), ('lam', 'λ', None),
        ):
            before, after = getattr(config, field), getattr(current_config, field)
            before_text = names[before] if names else str(before)
            after_text = names[after] if names else str(after)
            if before != after:
                changed.append(f'{label}: {before_text} → {after_text}')
        description = '\n'.join(changed) or 'Reference held. Change settings to compare.'
        if not current['mission_complete']:
            return description, [], 'Comparison available when the current mission completes.'
        rows = []
        for label, key in [('Fleet travel', 'fleet_travel'),
                           ('Mean tour length', 'mean_tour_length'),
                           ('Max tour length', 'max_tour_length'),
                           ('Total completion time', 'total_completion_time'),
                           ('Mean completion time', 'mean_completion_time'),
                           ('Max completion time', 'max_completion'),
                           ('Objective J', 'objective')]:
            before, after = old[key], current[key]
            difference = '0.0' if round(after-before, 1) == 0 else f'{after-before:+,.1f}'
            rows.append((label, f'{before:,.1f}', f'{after:,.1f}', difference))
        before, after = old['shared_cluster_rate'], current['shared_cluster_rate']
        rows.append(('Shared clusters', '—' if before is None else f'{before:.1%}',
                     '—' if after is None else f'{after:.1%}',
                     '—' if before is None or after is None else (
                         '0.0 pp' if round(100*(after-before), 1) == 0 else
                         f'{100*(after-before):+.1f} pp')))
        notes = ['Difference = current − reference.\npp = percentage points.']
        if before is None or after is None:
            notes.append('— = no eligible clusters.')
        if config.lam != current_config.lam:
            notes.append('λ changed: objectives use different weights.')
        if (config.seed, config.sensors) != (current_config.seed, current_config.sensors):
            notes.append('Scenario or high-level task count changed: these are different task sets.')
        return description, rows, '\n'.join(notes)

    def hover_task(self, event):
        if not hasattr(self, 'tooltip'):
            return
        task = None
        if event.inaxes is self.ax:
            for candidate in self.visible_tasks:
                x, y = self.ax.transData.transform(candidate.pos)
                if (x-event.x)**2 + (y-event.y)**2 < 80:
                    task = candidate
                    break
        if task is None:
            if self.tooltip.get_visible():
                self.tooltip.set_visible(False)
                self.canvas.draw_idle()
            return
        res = self.res
        label = f'Task {self.names[task]} ($T_{task.level}$)'
        if task in res.discovered_by:
            label += f'\nDiscovered by R{res.discovered_by[task]+1} at {res.revealed_at[task]}'
        if res.done_at.get(task, float('inf')) <= self.step:
            label += f'\nCompleted by R{res.served_by[task]+1} at {res.done_at[task]}'
        elif res.started_at.get(task, float('inf')) <= self.step:
            label += f'\nIn service (started at {res.started_at[task]})'
        else:
            label += '\nNot yet serviced'
        self.tooltip.xy = task.pos
        self.tooltip.set_text(label)
        self.position_tooltip(task.pos)
        self.tooltip.set_visible(True)
        self.canvas.draw_idle()

    def position_tooltip(self, position):
        """Put the box up-right of the task, flip it where it would leave the map, then
        nudge it fully inside."""
        tip, renderer = self.tooltip, self.canvas.get_renderer()
        bounds = self.ax.get_window_extent(renderer)
        x, y = self.ax.transData.transform(position)

        def place(dx, dy):
            tip.set_position((dx, dy))
            tip.set_ha('right' if dx < 0 else 'left')
            tip.set_va('top' if dy < 0 else 'bottom')
            tip.update_positions(renderer)
            tip.update_bbox_position_size(renderer)
            return tip.get_bbox_patch().get_window_extent(renderer)

        tip.set_visible(True)
        box = place(10, 10)
        px = -10 if x + 14 + box.width > bounds.x1 else 10
        py = -10 if y + 14 + box.height > bounds.y1 else 10
        box = place(px, py)
        dx = max(0, bounds.x0 + 5 - box.x0) - max(0, box.x1 - bounds.x1 + 5)
        dy = max(0, bounds.y0 + 5 - box.y0) - max(0, box.y1 - bounds.y1 + 5)
        tip.set_position((px + dx * 72 / self.fig.dpi, py + dy * 72 / self.fig.dpi))

    # --- map ------------------------------------------------------------------
    def clear_map(self, instance):
        """Empty map axes sized to the grid, with only the depot drawn."""
        ax, g = self.ax, instance.grid
        ax.clear()
        ax.set_xlim(-3, g.width + 2)
        ax.set_ylim(-3, g.height + 3)
        ax.set_aspect("equal")
        ax.set_xticks([])
        ax.set_yticks([])
        x, y = instance.depot
        ax.scatter([x], [y], marker="s", s=150, facecolor="none", edgecolor=INK,
                   linewidth=1.5, zorder=2)
        return ax

    def setup_map(self):
        ax, g = self.clear_map(self.inst), self.inst.grid
        for spine in ax.spines.values():
            spine.set_linewidth(0.6)
            spine.set_edgecolor('#dce3ec')
        # Grid lines as one collection: much faster to redraw than tick gridlines.
        x0, x1, y0, y1 = -0.5, g.width - 0.5, -0.5, g.height - 0.5
        lines = ([[(x - 0.5, y0), (x - 0.5, y1)] for x in range(g.width + 1)]
                 + [[(x0, y - 0.5), (x1, y - 0.5)] for y in range(g.height + 1)])
        ax.add_collection(LineCollection(lines, colors=GRID_LINE, linewidths=0.5, zorder=0))
        for (x, y) in g.obstacles:
            ax.add_patch(Rectangle((x - 0.5, y - 0.5), 1, 1, color=MUTED))
        pseudo_depot = issubclass(IDLE_POLICIES[self.res.idle], PseudoDepot)
        if pseudo_depot:                             # where idle robots wait (default alpha)
            points, _ = pseudo_depots(self.inst, PseudoDepot().alpha)
            ax.scatter([p[0] for p in points], [p[1] for p in points], marker="D", s=90,
                       facecolor="none", edgecolor=INK, linewidth=1.2, linestyle=(0, (2, 1)), zorder=2)

        self.high_art = ax.scatter([], [], marker="s", s=40, zorder=3)
        self.low_art = ax.scatter([], [], marker="o", s=48, zorder=6)
        self.cluster_art = {}
        for high in self.inst.high_tasks:
            if not high.cluster:
                continue
            points = [high.pos] + [t.pos for t in high.cluster]
            xs = [p[0] for p in points]
            ys = [p[1] for p in points]
            cx, cy = (min(xs)+max(xs))/2, (min(ys)+max(ys))/2
            radius = max(((x-cx)**2+(y-cy)**2)**.5 for x,y in zip(xs,ys)) + .7
            circle = Circle((cx, cy), radius, fill=True, edgecolor='none', linewidth=0,
                            visible=False, zorder=1)
            ax.add_patch(circle)
            label = ax.text(cx, cy+radius+.25, '', ha='center', fontsize=8, visible=False)
            self.cluster_art[high] = circle, label
        self.visible_tasks = []
        self.tooltip = ax.annotate('', xy=(0,0), xytext=(10,10), textcoords='offset points',
                                   bbox=dict(boxstyle='round', fc='white', alpha=.95),
                                   fontsize=10, visible=False, zorder=20)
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

        self.draw_legend(m, self.discovery_view.get(), pseudo_depot)

    def draw_legend(self, robots, discovery=True, pseudo_depot=False):
        """Group the map key by places, tasks, meaning, tours and robots."""
        def entry(label, kind, color=INK):
            icon = DrawingArea(22, 12, 0, 0)
            if kind == 'fill':
                icon.add_artist(Rectangle((1,2),20,8,facecolor=to_rgba(color,.12),edgecolor='none'))
            elif kind in ('planned', 'route'):
                icon.add_artist(Line2D([1,21],[6,6],color=color,linewidth=1 if kind=='planned' else 2,
                                       linestyle=(0,(3,2)) if kind=='planned' else '-',
                                       alpha=.7 if kind=='planned' else 1))
            else:
                marker, fill = {'depot':('s','none'), 'pseudo':('D','none'),
                                'sensor':('s',color), 'task':('o',color),
                                'served':('o','none')}[kind]
                icon.add_artist(Line2D([11],[6],linestyle='',marker=marker,markersize=6,
                                       markerfacecolor=fill,markeredgecolor=color,markeredgewidth=1))
            return HPacker(children=[icon,TextArea(label,textprops={'size':9,'color':INK})],
                           align='center',pad=0,sep=3)
        def column(*rows):
            return VPacker(children=list(rows),align='left',pad=0,sep=4)
        places = [entry('depot','depot')]
        if pseudo_depot:
            places.append(entry('pseudo-depot','pseudo'))
        groups = [column(*places),
                  column(entry('high-level task','sensor'),entry('low-level task','task',MUTED)),
                  column(entry('discovered by','fill',ROBOT_COLORS[0]),
                         entry('completed by','task',ROBOT_COLORS[0])) if discovery else
                  column(entry('served task','served',FAINT),entry('robot','task',ROBOT_COLORS[0]))]
        if self.show_routes.get():
            groups.append(column(entry('planned tour','planned',ROBOT_COLORS[0]),
                                 entry('tour','route',ROBOT_COLORS[0])))
        robot_rows = [HPacker(children=[entry(f'R{i+1}','task',ROBOT_COLORS[i])
                                        for i in range(start,min(start+4,robots))],
                              align='center',pad=0,sep=7) for start in range(0,robots,4)]
        groups.append(column(*robot_rows))
        key = AnchoredOffsetbox(loc='upper center', child=HPacker(children=groups,align='top',pad=0,sep=18),
                                frameon=False,pad=0,borderpad=0,
                                bbox_to_anchor=(.5,-.025),bbox_transform=self.ax.transAxes)
        self.ax.add_artist(key)
        self.map_legend = key
        self.legend_args = (robots, discovery, pseudo_depot)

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
        known = list(self.inst.high_tasks)
        known += [low for high in self.inst.high_tasks if high in served for low in high.cluster]
        made, index, tours = self.plan_at(step)
        remaining = [[task for task in tour if task not in served] for tour in tours]
        self.draw_map(step, known, served, remaining)

        done = "  (end)" if step == self.t_end else ""
        self.time_label.configure(text=f"Time: {step} / {self.t_end}{done}")
        if round(float(self.time_scale.get())) != step:
            self.time_scale.set(step)

    def draw_map(self, step, known, served, remaining):
        discovery = self.discovery_view.get()
        self.visible_tasks = known
        self.tooltip.set_visible(False)
        for level, art, color in (("H", self.high_art, INK), ("L", self.low_art, MUTED)):
            shown = [task for task in known if task.level == level]
            art.set_offsets([t.pos for t in shown] or [[float("nan")] * 2])
            art.set_facecolor([ROBOT_COLORS[self.res.served_by[t]] if discovery and t in served
                               else ("none" if t in served else color) for t in shown] or [color])
            art.set_edgecolor(["white" if discovery and t in served else
                               (FAINT if t in served else color) for t in shown] or [color])
        for high, (circle, label) in self.cluster_art.items():
            visible = discovery and high in served
            circle.set_visible(visible)
            label.set_visible(visible)
            if visible:
                robot = self.res.served_by[high]
                circle.set_facecolor(to_rgba(ROBOT_COLORS[robot], .12))
                label.set_color(ROBOT_COLORS[robot])
                label.set_text(f'R{robot+1}')
        known_set = set(known)
        for task, text in self.task_labels.items():
            text.set_visible(self.show_names.get() and task in known_set)

        routes = self.show_routes.get()
        # Tours end back at the depot (tour length counts that leg). A robot with no
        # tasks left goes home too, unless a pseudo-depot policy may park it elsewhere.
        home_when_idle = not issubclass(IDLE_POLICIES[self.res.idle], PseudoDepot)
        for i, path in enumerate(self.res.trajectories):
            if routes:
                seg = path[:step + 1]
                self.trails[i].set_data([p[0] for p in seg], [p[1] for p in seg])
                plan = [path[step]] + [task.pos for task in remaining[i]]
                if remaining[i] or home_when_idle:
                    plan.append(self.inst.depot)
                self.plan_lines[i].set_data([p[0] for p in plan], [p[1] for p in plan])
            self.trails[i].set_visible(routes)
            self.plan_lines[i].set_visible(routes)
        self.robot_art.set_offsets([path[step] for path in self.res.trajectories])
        self.canvas.draw_idle()

    # --- playback -------------------------------------------------------------
    def on_scale(self, value):
        step = round(float(value))
        if step != self.step:
            self.seek(step)

    def seek(self, step):
        """Pause and show `step`, if there is an up-to-date mission to show."""
        if self.busy or self.closed or self.dirty or not hasattr(self, "res"):
            return
        self.pause()
        self.show(step)

    def toggle(self):
        if self.busy or self.closed:
            return
        if self.dirty or not hasattr(self, 'res'):
            self.rerun('play')
            return
        if self.playing:
            self.pause()
            return
        if self.step >= self.t_end:
            self.show(0)
        self.playing = True
        self.play_btn.configure(text="⏸")
        self.timer_id = self.root.after(1000 // STEPS_PER_SECOND, self.tick)

    def pause(self):
        self.playing = False
        if self.timer_id is not None:
            self.root.after_cancel(self.timer_id)
            self.timer_id = None
        if hasattr(self, "play_btn"):
            self.play_btn.configure(text="▶")

    def tick(self):
        self.timer_id = None
        if not self.playing or self.busy or self.closed:
            return
        if self.step < self.t_end:
            self.show(self.step + 1)
            self.timer_id = self.root.after(1000 // STEPS_PER_SECOND, self.tick)
        else:
            self.pause()

    def step_by(self, delta):
        self.seek(self.step + delta)

    def reset(self):
        self.seek(0)

    def jump_end(self):
        if self.busy or self.closed:
            return
        if self.dirty or not hasattr(self, 'res'):
            self.rerun('end')
            return
        self.pause()
        self.show(self.t_end)


def task_names(instance):
    """Number high-level tasks from left to right along the coast (1, 2, …).

    Each low-level task gets its parent high-level task's number and a letter
    suffix in cluster order (1a, 1b, …, then 1aa, 1ab, … after 1z).
    """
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
                    help="algorithm for initial tour construction and replanning upon task discovery")
    ap.add_argument("--idle", choices=list(IDLE_POLICIES),
                    help="idle policy (where robots with no tasks go) to start with")
    ap.add_argument('--service-time', type=int, default=0, help='low-level service duration (0–60; larger values snap to 60)')
    ap.add_argument('--high', type=int, default=30, help='high-level task count (values snap to the range 1–40)')
    ap.add_argument("--predictive", action="store_true", help="estimate hidden work during planning")
    args = ap.parse_args()
    root = tk.Tk()
    Viewer(root, args.algorithm, args.idle, args.service_time, args.high, args.predictive)
    root.mainloop()


if __name__ == "__main__":
    main()
