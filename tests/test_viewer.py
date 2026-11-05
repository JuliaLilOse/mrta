"""Check map semantics without opening a native window."""
from types import SimpleNamespace
import pytest
pytest.importorskip('tkinter')
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.colors import to_rgba
from mrta import make_instance, run
from scripts.gui import Viewer, ROBOT_COLORS, task_names
from scripts.collaboration_metrics import result_metrics


def variable(value):
    return SimpleNamespace(get=lambda: value)






def test_comparison_explains_changed_scenarios_and_weights():
    from dataclasses import replace
    from scripts.viewer_jobs import Settings
    config = Settings(4, 0, 5, .5, 'greedy', 'home', 0)
    metrics = dict(mission_complete=True, energy=100, mean_energy=25, max_energy=40,
        total_wait=200, mean_wait=20, max_completion=50, objective=150, shared_cluster_rate=.25)
    description, rows, note = Viewer.comparison_data(config, metrics,
        replace(config, seed=1, lam=.8), dict(metrics, energy=120))
    assert 'Scenario: 0 → 1' in description
    assert 'different weights' in note and 'different task sets' in note
    assert ('Tour sum', '100.0', '120.0', '+20.0') in rows


@pytest.mark.parametrize('system,delta,num,expected', [
    ('win32', -120, None, 1), ('win32', 240, None, -2),
    ('aqua', -3, None, 3), ('aqua', 2, None, -2),
    ('x11', 0, 4, -1), ('x11', 0, 5, 1),
    ('win32', -1, None, 1),
])
def test_results_wheel_scrolls_panel_across_platforms(system, delta, num, expected):
    calls = []
    canvas = SimpleNamespace(
        yview=lambda: (0, .5),
        tk=SimpleNamespace(call=lambda *args: system),
        yview_scroll=lambda *args: calls.append(args))
    event = SimpleNamespace(delta=delta, num=num)
    assert Viewer.scroll_results(event, canvas) == 'break'
    assert calls == [(expected, 'units')]


def test_results_wheel_leaves_fully_visible_panel_alone():
    canvas = SimpleNamespace(yview=lambda: (0, 1))
    assert Viewer.scroll_results(SimpleNamespace(delta=-120), canvas) is None


def test_mission_metrics_reused_until_result_changes(monkeypatch):
    import scripts.gui as gui
    calls = []
    monkeypatch.setattr(gui, 'result_metrics',
                        lambda result, instance: calls.append(result) or {'result': result})
    viewer = Viewer.__new__(Viewer)
    viewer.res, viewer.inst = object(), object()
    first = viewer.mission_metrics()
    assert viewer.mission_metrics() is first
    assert len(calls) == 1
    viewer.res = object()
    assert viewer.mission_metrics() is not first
    assert len(calls) == 2




@pytest.mark.parametrize('widget_class', ['TSpinbox', 'TCombobox', 'TEntry', 'TScale', 'TButton', 'TCheckbutton', 'Treeview'])
def test_playback_shortcuts_leave_focused_controls_alone(widget_class):
    viewer = Viewer.__new__(Viewer)
    called = []
    event = SimpleNamespace(widget=SimpleNamespace(winfo_class=lambda: widget_class))
    assert viewer.playback_shortcut(event, lambda: called.append(True)) is None
    assert not called


def test_playback_shortcuts_work_on_map():
    viewer = Viewer.__new__(Viewer)
    called = []
    event = SimpleNamespace(widget=SimpleNamespace(winfo_class=lambda: 'Canvas'))
    assert viewer.playback_shortcut(event, lambda: called.append(True)) == 'break'
    assert called == [True]


@pytest.mark.parametrize('widget_class', ['Canvas', 'TScale', 'TButton', 'Treeview', 'Tk'])
@pytest.mark.parametrize('delta', [-1, 1])
def test_arrows_step_timeline_from_playback_surfaces(widget_class, delta):
    v = controller()
    v.step = 50
    v.show = lambda step: (setattr(v, 'step', step), v.time_scale.set(step))
    v.toggle()
    event = SimpleNamespace(widget=SimpleNamespace(winfo_class=lambda: widget_class))
    assert v.timeline_shortcut(event, delta) == 'break'
    assert v.step == 50 + delta
    assert v.time_scale.get() == v.step
    assert not v.playing and not v.root.callbacks


@pytest.mark.parametrize('widget_class', ['TEntry', 'TSpinbox', 'TCombobox', 'Text'])
def test_timeline_arrows_leave_setting_editors_alone(widget_class):
    v = controller()
    event = SimpleNamespace(widget=SimpleNamespace(winfo_class=lambda: widget_class))
    v.timeline_shortcut(event, 1)
    assert v.step == 0


def make_viewer():
    viewer = Viewer.__new__(Viewer)
    viewer.inst = make_instance(seed=0, n_high=5, reveal_prob=1)
    viewer.res = run(viewer.inst, m=4, service_time=5, record=True)
    viewer.names = task_names(viewer.inst)
    viewer.fig = Figure(figsize=(12,7))
    viewer.ax = viewer.fig.add_axes([.03,.16,.94,.8])
    viewer.canvas = FigureCanvasAgg(viewer.fig)
    viewer.idle = variable('home')
    viewer.discovery_view = variable(True)
    viewer.show_names = variable(False)
    viewer.show_routes = variable(False)
    viewer.setup_map()
    return viewer


def test_map_reveals_no_future_tasks_and_colors_actual_completers():
    viewer = make_viewer()
    result = viewer.res
    viewer.draw_map(0, list(viewer.inst.high_tasks), set(), result.plans[0][1])
    assert all(not circle.get_visible() for circle,label in viewer.cluster_art.values())
    assert all(t.level=='H' for t in viewer.visible_tasks)
    viewer.draw_map(result.mission_end, viewer.inst.all_tasks, set(result.done_at), [[] for _ in range(4)])
    assert all(circle.get_visible() for circle,label in viewer.cluster_art.values())
    lows = [t for t in viewer.inst.all_tasks if t.level=='L']
    for task, color in zip(lows, viewer.low_art.get_facecolors()):
        assert tuple(color) == to_rgba(ROBOT_COLORS[result.served_by[task]])
    for high,(circle,label) in viewer.cluster_art.items():
        assert circle.get_facecolor()==to_rgba(ROBOT_COLORS[result.served_by[high]], .12)
        assert circle.get_linewidth()==0
    assert not any(line.get_visible() for line in viewer.trails)




def test_viewer_metrics_match_export_and_keep_zero_work_robots():
    viewer=make_viewer()
    result=viewer.res
    metrics=result_metrics(result,viewer.inst)
    assert metrics['metrics_complete']
    assert metrics['max_completion']==result.makespan
    assert metrics['energy']==result.energy
    assert sum(r['low_tasks'] for r in metrics['robot_work'])==len(result.discovered_by)
    assert metrics['handoff_rate']==result.handoffs/len(result.discovered_by)
    assert len(metrics['robot_work'])==4


class FakeRoot:
    def __init__(self):
        self.callbacks = {}
        self.next_id = 0
        self.destroyed = False

    def after(self, delay, callback):
        self.next_id += 1
        self.callbacks[self.next_id] = callback
        return self.next_id

    def after_cancel(self, key):
        self.callbacks.pop(key, None)

    def fire(self, key):
        self.callbacks.pop(key)()

    def destroy(self):
        self.destroyed = True


class FakeWidget:
    def pack(self, **options):
        self.visible = True

    def pack_forget(self):
        self.visible = False

    def __init__(self):
        self.options = {}

    def configure(self, **options):
        self.options.update(options)

    def set(self, value):
        self.value=value

    def get(self):
        return getattr(self, 'value', 0)


def controller():
    from queue import Queue
    v = Viewer.__new__(Viewer)
    v.root = FakeRoot()
    v.timer_id = v.poll_id = v.settings_id = None
    v.settings_origin = None
    v.busy = v.closed = v.playing = False
    v.play_btn = FakeWidget()
    v.end_btn = FakeWidget()
    v.reset_btn = FakeWidget()
    v.time_scale = FakeWidget()
    v.time_label = FakeWidget()
    v.dirty = False
    v.status_label = FakeWidget()
    v.setting_widgets = [(FakeWidget(), 'readonly'), (FakeWidget(), 'normal')]
    v.step = 0
    v.t_end = 100
    v.res = object()
    v.show = lambda step: setattr(v, 'step', step)
    v.job_queue = Queue(maxsize=1)
    for name, value in [('robots',4),('seed',0),('n_high',5),('lam','.5'),
                         ('algorithm','greedy'),('idle','home'),('service_time',5)]:
        setattr(v, name, variable(value))
    return v


def test_quick_pause_resume_keeps_exactly_one_timer():
    v = controller()
    v.toggle()
    old_timer = v.timer_id
    v.pause()
    v.toggle()
    assert old_timer not in v.root.callbacks
    assert len(v.root.callbacks) == 1
    v.root.fire(v.timer_id)
    assert v.step == 1
    assert len(v.root.callbacks) == 1
    v.pause()
    assert not v.root.callbacks


def test_hidden_routes_do_not_copy_history_and_reenable_correctly():
    v=make_viewer()
    class NoSlices(list):
        def __getitem__(self, key):
            if isinstance(key,slice):
                raise AssertionError('Hidden route history was copied')
            return super().__getitem__(key)
    paths=v.res.trajectories
    v.res.trajectories=[NoSlices(p) for p in paths]
    v.draw_map(v.res.mission_end,v.inst.all_tasks,set(v.res.done_at),[[] for _ in paths])
    assert all(len(line.get_xdata())==0 for line in v.trails)
    v.res.trajectories=paths
    v.show_routes=variable(True)
    v.draw_map(v.res.mission_end,v.inst.all_tasks,set(v.res.done_at),[[] for _ in paths])
    assert all(len(line.get_xdata())==v.res.mission_end+1 for line in v.trails)
    assert all(line.get_visible() for line in v.trails)


def test_async_run_returns_before_work_finishes_and_prevents_duplicate_jobs(monkeypatch):
    from threading import Event, get_ident
    import scripts.gui as gui
    entered, release = Event(), Event()
    calls=[]
    def blocked_job(settings, outbox, horizon, preview=False):
        calls.append(get_ident())
        entered.set()
        release.wait(5)
        outbox.put(('error','test failure'))
    monkeypatch.setattr(gui, 'run_job', blocked_job)
    errors=[]
    monkeypatch.setattr(gui.messagebox, 'showerror', lambda *args:errors.append(args))
    v=controller()
    previous=v.res
    try:
        v.rerun()
        assert entered.wait(2)
        assert v.busy
        assert calls[0] != get_ident()
        assert v.play_btn.options['state']=='disabled'
        assert v.end_btn.options['state']=='disabled'
        v.rerun()
        assert len(calls)==1
        v.root.fire(v.poll_id)  # event loop remains available while job blocks
        assert v.busy and v.res is previous
        release.set()
        v.worker.join(2)
        v.root.fire(v.poll_id)
        assert not v.busy and v.res is previous
        assert errors
        assert [w.options['state'] for w,_ in v.setting_widgets]==['readonly','normal']
        assert not v.root.callbacks
    finally:
        release.set()
        if hasattr(v,'worker'):
            v.worker.join(2)


def test_close_cancels_ui_callbacks_and_ignores_late_result():
    v=controller()
    v.toggle()
    v.poll_id=v.root.after(50,v.poll_job)
    previous=v.res
    v.close()
    assert v.closed and v.root.destroyed
    assert not v.root.callbacks
    v.job_queue.put(('ok',('late instance','late result',{})))
    v.poll_job()
    assert v.res is previous


def test_worker_calculates_only_selected_mission_and_preserves_identity(monkeypatch):
    from queue import Queue
    import scripts.viewer_jobs as jobs
    original=jobs.run
    calls=[]
    def observed(*args,**kwargs):
        calls.append(kwargs['service_time'])
        return original(*args,**kwargs)
    monkeypatch.setattr(jobs,'run',observed)
    q=Queue()
    settings=jobs.Settings(2,0,3,.5,'greedy','home',5)
    jobs.run_job(settings,q)
    status,(inst,res)=q.get_nowait()
    assert status=='ok' and calls==[5]
    assert set(res.done_at)==set(inst.all_tasks)
    assert res.energy==run(inst,m=2,lam=.5,service_time=5).energy


@pytest.mark.parametrize("action", ["play", "end", "pause"])
def test_successful_poll_applies_snapshot(action):
    from scripts.viewer_jobs import Settings,run_job
    v=controller()
    v.pending_settings=Settings(2,0,3,.5,'greedy','home',5)
    v.pending_action=action
    v.pending_step=0
    v.pending_playing=action=='play'
    v.dirty=True
    v.step=75
    v.draw_results=lambda:None
    v.setup_map=lambda:None
    v.time_scale=FakeWidget()
    v.set_busy(True)
    run_job(v.pending_settings,v.job_queue)
    v.poll_job()
    assert not v.busy
    assert v.displayed_settings==v.pending_settings
    assert v.res.service_time==5
    assert v.step==(v.t_end if action=='end' else 0)
    assert v.playing==(action=='play')
    assert not v.dirty


def test_changed_settings_pause_playback_and_actions_request_calculation():
    v=controller()
    v.displayed_settings=v.read_settings()
    v.toggle()
    assert v.playing
    v.service_time=variable(20)
    v.settings_changed()
    assert not v.playing and v.dirty
    assert list(v.root.callbacks)==[v.settings_id]
    assert v.time_scale.options['state']=='disabled'
    requests=[]
    v.rerun=lambda action:requests.append(action)
    v.toggle()
    v.jump_end()
    assert requests==['play','end']
    v.service_time=variable(5)
    v.settings_changed()
    assert not v.dirty
    v.toggle()  # same settings resume without recalculation
    assert v.playing and requests==['play','end']


def test_first_play_or_end_can_start_without_an_existing_mission():
    v=controller()
    del v.res
    v.dirty=True
    requests=[]
    v.rerun=lambda action:requests.append(action)
    v.toggle()
    v.jump_end()
    assert requests==['play','end']
    v.busy=True
    v.toggle()
    v.jump_end()
    assert requests==['play','end']


def test_single_child_circle_contains_sensor_and_child():
    from mrta.problem import Grid, Instance, Task
    v=make_viewer()
    low=Task(1,(8,2),'L')
    high=Task(0,(2,2),'H',(low,))
    v.inst=Instance(Grid(12,8),(0,0),(high,))
    v.res=run(v.inst,m=1,service_time=5,record=True)
    v.names=task_names(v.inst)
    v.setup_map()
    circle,_=v.cluster_art[high]
    assert not circle.get_visible()
    v.draw_map(v.res.mission_end,v.inst.all_tasks,set(v.res.done_at),[[]])
    assert circle.get_visible()
    cx,cy=circle.center
    for task in (high,low):
        assert ((task.pos[0]-cx)**2+(task.pos[1]-cy)**2)**.5 < circle.radius
    assert circle.get_facecolor()[3]==.12


def test_initial_layout_arrives_before_planning_finishes(monkeypatch):
    from threading import Thread, Event
    from queue import Queue, Empty
    import scripts.viewer_jobs as jobs
    entered, release = Event(), Event()
    original_run = jobs.run
    def slow_run(*args, **kwargs):
        entered.set()
        assert release.wait(3)
        return original_run(*args, **kwargs)
    monkeypatch.setattr(jobs, 'run', slow_run)
    settings=jobs.Settings(2,0,3,.5,'greedy','home',0)
    queue=Queue(maxsize=1)
    worker=Thread(target=jobs.run_job,args=(settings,queue),kwargs={'preview':True},daemon=True)
    worker.start()
    try:
        status,inst=queue.get(timeout=2)
        assert status=='preview'
        assert len(inst.high_tasks)==3
        assert entered.wait(2)
        with pytest.raises(Empty):
            queue.get_nowait()
        release.set()
        status,payload=queue.get(timeout=3)
        assert status=='ok' and payload[0] is inst
    finally:
        release.set()
        worker.join(3)


def test_preview_poll_keeps_calculating_without_starting_playback():
    v=controller()
    del v.res
    v.pending_settings=v.read_settings()
    v.pending_action='pause'
    v.dirty=True
    v.set_busy(True)
    preview=make_instance(seed=0,n_high=5)
    seen=[]
    v.draw_initial_map=lambda inst,settings:seen.append((inst,settings))
    v.job_queue.put(('preview',preview))
    v.poll_job()
    assert seen==[(preview,v.pending_settings)]
    assert v.busy and not v.playing and not hasattr(v,'res')
    assert v.poll_id in v.root.callbacks
    assert v.timer_id is None


def test_initial_map_shows_sensors_without_revealing_hidden_tasks():
    from scripts.viewer_jobs import Settings
    v=make_viewer()
    v.time_label=FakeWidget()
    v.draw_initial_map(v.inst,Settings(4,0,5,.5,'greedy','home',5))
    assert len(v.initial_sensor_art.get_offsets())==len(v.inst.high_tasks)
    assert len(v.ax.patches)==0  # no discovered-cluster circles yet
    assert len(v.ax.collections)==6  # sensors, depot, four robots
    assert v.time_label.options['text']=='Time: 0 (preparing)'


def test_setting_changes_are_debounced_and_apply_automatically_paused():
    v=controller()
    v.displayed_settings=v.read_settings()
    requests=[]
    v.rerun=lambda action:requests.append((action,v.read_settings()))
    v.service_time=variable(10)
    v.settings_changed()
    old=v.settings_id
    v.service_time=variable(20)
    v.settings_changed()
    assert old not in v.root.callbacks
    assert len(v.root.callbacks)==1
    v.root.fire(v.settings_id)
    assert len(requests)==1
    assert requests[0][0]=='resume' and requests[0][1].service_time==20
    assert not v.root.callbacks


def test_auto_update_waits_for_valid_input_and_close_cancels_pending_update():
    v=controller()
    requests=[]
    v.rerun=lambda action:requests.append(action)
    v.service_time=variable('')
    v.settings_changed()
    v.root.fire(v.settings_id)
    assert not requests
    assert 'Service time' in v.status_label.options['text']
    assert '0–40' in v.status_label.options['text']
    assert v.status_label.options['foreground']=='#B42318'
    v.service_time=variable(20)
    v.settings_changed()
    assert v.settings_id in v.root.callbacks
    v.close()
    assert not v.root.callbacks and not requests


def test_setting_edit_preserves_time_slider_and_remembers_playback_state():
    v=controller()
    v.displayed_settings=v.read_settings()
    v.step=60
    v.time_scale.set(60)
    v.toggle()
    v.service_time=variable(20)
    v.settings_changed()
    assert v.step==60 and v.time_scale.get()==60
    assert v.settings_origin==(60,True)
    assert not v.playing
    assert v.play_btn.options['text']=='▶'
    assert v.status_label.options['text']==''
    assert v.settings_id in v.root.callbacks


@pytest.mark.parametrize('was_playing', [False, True])
@pytest.mark.parametrize('timestamp', [10, 10000])
def test_automatic_update_returns_to_timestamp_and_resumes_only_if_running(was_playing,timestamp):
    v=controller()
    v.displayed_settings=v.read_settings()
    v.step=timestamp
    v.t_end=10001
    v.playing=was_playing
    v.draw_results=lambda:None
    v.setup_map=lambda:None
    def show(step):
        v.step=step
        v.time_scale.set(step)
    v.show=show
    v.service_time=variable(10)
    v.settings_changed()
    v.service_time=variable(20)  # repeated edits preserve the original playing flag
    v.settings_changed()
    assert v.settings_origin==(timestamp,was_playing)
    v.root.fire(v.settings_id)
    v.worker.join(3)
    assert not v.worker.is_alive()
    v.root.fire(v.poll_id)
    assert v.res.service_time==20
    assert v.step==min(timestamp,v.t_end)
    assert v.time_scale.get()==v.step
    assert v.playing==(was_playing and timestamp<v.t_end)
    assert len(v.root.callbacks)==int(v.playing)
    assert v.settings_origin is None


class FakeTable:
    def __init__(self):
        self.rows={}
    def configure(self, **options):
        self.options=options
    def item(self,key,**kwargs):
        self.rows[key]=kwargs['values']
    def get_children(self):
        return list(self.rows)
    def delete(self,key):
        del self.rows[key]
    def tag_configure(self,*args,**kwargs):
        pass
    def insert(self,*args,**kwargs):
        self.rows[len(self.rows)]=kwargs['values']




def test_results_panel_uses_full_mission_not_playback_time():
    from scripts.viewer_jobs import Settings
    v=make_viewer()
    v.displayed_settings=Settings(4,0,5,.5,'greedy','home',5)
    v.result_config=FakeWidget()
    v.objective_value=FakeWidget()
    v.cluster_value=FakeWidget()
    v.performance_table=FakeTable()
    v.robot_table=FakeTable()
    v.step=0
    v.draw_results()
    initial=dict(v.performance_table.rows)
    assert initial['energy'][0]=='Tour length'
    assert v.result_config.options['text'] == ''
    assert not v.result_config.visible
    assert initial['energy'][1]==f'{v.res.energy:,.1f}'
    assert initial['wait'][1]==f'{v.res.total_wait:,.1f}'
    v.step=v.res.mission_end
    v.draw_results()
    assert v.performance_table.rows==initial
    assert len(v.robot_table.rows)==4
    assert sum(r[2] for r in v.robot_table.rows.values())==v.res.served


def test_status_messages_never_repack_the_layout():
    v = controller()
    def unexpected(*args, **kwargs):
        pytest.fail('Status changes must not add or remove layout space')
    v.status_label.pack = v.status_label.pack_forget = unexpected
    v.set_status('Calculating…')
    assert v.status_label.options['text'] == 'Calculating…'
    v.set_status()
    assert v.status_label.options['text'] == ''
    v.show_input_error('Invalid setting')
    assert v.status_label.options['foreground'] == '#B42318'


def test_upper_caps_snap_typed_values_and_keep_only_one_update():
    import tkinter as tk
    interpreter=tk.Tcl()
    v=controller()
    v.n_high=tk.IntVar(master=interpreter,value=30)
    v.service_time=tk.IntVar(master=interpreter,value=20)
    v.displayed_settings=v.read_settings()
    for var in (v.n_high,v.service_time):
        var.trace_add('write',v.settings_changed)
    v.n_high.set(80)
    v.service_time.set(1000)
    assert v.n_high.get()==40 and v.service_time.get()==40
    assert len(v.root.callbacks)==1
    assert v.read_settings().sensors==40


@pytest.mark.parametrize('idle', ['home','pseudo_depot','pseudo_depot_used'])
@pytest.mark.parametrize('routes', [False,True])
def test_legend_only_lists_active_policy_and_routes(idle,routes):
    from matplotlib.offsetbox import TextArea
    v=make_viewer()
    v.res.idle=idle
    v.show_routes=variable(routes)
    v.setup_map()
    def labels(artist):
        if isinstance(artist,TextArea):
            return [artist.get_text()]
        return [text for child in artist.get_children() for text in labels(child)]
    texts=labels(v.map_legend)
    assert ('pseudo-depot' in texts)==(idle!='home')
    assert ('planned route' in texts)==routes
    assert ('route' in texts)==routes


@pytest.mark.parametrize('value,expected', [(-5,1),(0,1),(1,1),(25,25),(40,40),(100,40)])
def test_sensor_input_snaps_at_both_limits(value,expected):
    import tkinter as tk
    interpreter=tk.Tcl()
    v=controller()
    v.n_high=tk.IntVar(master=interpreter,value=30)
    v.n_high.trace_add('write',v.settings_changed)
    v.n_high.set(value)
    assert v.n_high.get()==expected
    assert v.read_settings().sensors==expected
    assert len(v.root.callbacks)==1


@pytest.mark.parametrize('value,expected', [(-10,0),(0,0),(15,15),(999,999),(1000,999)])
def test_scenario_input_snaps_at_both_limits(value,expected):
    import tkinter as tk
    interpreter=tk.Tcl()
    v=controller()
    v.seed=tk.IntVar(master=interpreter,value=2)
    v.seed.trace_add('write',v.settings_changed)
    v.seed.set(value)
    assert v.seed.get()==expected
    assert v.read_settings().seed==expected
    assert len(v.root.callbacks)==1


@pytest.mark.parametrize('field,label,limits', [('service_time','Service time','0–40'),('n_high','Sensors','1–40'),('seed','Scenario','0–999')])
@pytest.mark.parametrize('bad_value', ['', 'abc', '1.5'])
def test_invalid_numeric_fields_show_red_specific_range(field,label,limits,bad_value):
    v=controller()
    setattr(v,field,variable(bad_value))
    v.settings_changed()
    v.root.fire(v.settings_id)
    assert label in v.status_label.options['text']
    assert limits in v.status_label.options['text']
    assert v.status_label.options['foreground']=='#B42318'
    assert not v.busy


def test_service_time_snaps_both_limits():
    import tkinter as tk
    interpreter=tk.Tcl()
    v=controller()
    v.service_time=tk.StringVar(master=interpreter,value='20')
    v.service_time.trace_add('write',v.settings_changed)
    v.service_time.set('-8')
    assert v.read_settings().service_time==0
    v.service_time.set('900')
    assert v.read_settings().service_time==40
    assert v.status_label.options['foreground']!='#B42318'


def test_draft_is_only_applied_on_commit_and_clamped():
    import tkinter as tk
    interpreter=tk.Tcl()
    v=controller()
    v.service_time=tk.StringVar(master=interpreter,value='20')
    draft=tk.StringVar(master=interpreter,value='35')
    v.service_time.trace_add('write',v.settings_changed)
    assert v.read_settings().service_time==20 and not v.root.callbacks
    v.commit_number(v.service_time,draft,'Service time',0,40)
    assert v.read_settings().service_time==35
    draft.set('999')
    assert v.read_settings().service_time==35
    v.commit_number(v.service_time,draft,'Service time',0,40)
    assert draft.get()=='40' and v.read_settings().service_time==40
    draft.set('bad')
    v.commit_number(v.service_time,draft,'Service time',0,40)
    assert v.read_settings().service_time==40
    assert v.status_label.options['foreground']=='#B42318'




def test_dropdown_selection_clears_highlight_and_focus():
    calls = []
    v = Viewer.__new__(Viewer)
    v.root = SimpleNamespace(focus_set=lambda: calls.append('focus'))
    event = SimpleNamespace(widget=SimpleNamespace(selection_clear=lambda: calls.append('clear')))
    v.clear_dropdown_focus(event)
    assert calls == ['clear', 'focus']






@pytest.mark.parametrize('position', [(0, 0), (79, 0), (0, 39), (79, 39)])
def test_hover_box_stays_inside_map_at_every_corner(position):
    v = make_viewer()
    v.canvas.draw()
    v.tooltip.xy = position
    v.tooltip.set_text('Task 40f (T_L)\nDiscovered by R4 at 1234\nCompleted by R4 at 5678')
    v.position_tooltip(position)
    v.canvas.draw()
    renderer = v.canvas.get_renderer()
    box = v.tooltip.get_bbox_patch().get_window_extent(renderer)
    bounds = v.ax.get_window_extent(renderer)
    assert bounds.x0 <= box.x0 <= box.x1 <= bounds.x1
    assert bounds.y0 <= box.y0 <= box.y1 <= bounds.y1
