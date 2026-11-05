"""Opt-in native checks for stable map geometry during settings updates.

MRTA_TEST_TK=1 python -m pytest tests/test_viewer_native.py -q
"""
import os
import time
import pytest

pytestmark = pytest.mark.skipif(os.environ.get('MRTA_TEST_TK') != '1',
                                reason='requires an explicitly enabled graphical desktop')


@pytest.fixture
def viewer(monkeypatch):
    import tkinter as tk
    from tkinter import ttk
    from scripts.gui import Viewer
    root = tk.Tk()
    theme = ttk.Style(root).theme_use()
    rerun = Viewer.rerun
    monkeypatch.setattr(Viewer, 'rerun', lambda self, *args: None)
    v = Viewer(root, n_high=5)
    v._native_rerun = rerun.__get__(v, Viewer)
    root.update_idletasks()
    assert ttk.Style(root).theme_use() == theme
    try:
        yield v
    finally:
        v.close()


def map_geometry(v):
    v.root.update_idletasks()
    canvas = v.canvas.get_tk_widget()
    return canvas.winfo_rootx(), canvas.winfo_rooty(), canvas.winfo_width(), canvas.winfo_height()


def test_status_and_busy_changes_do_not_shift_map(viewer):
    v = viewer
    original = map_geometry(v)
    v.set_busy(True)
    v.set_status('Calculating…')
    assert map_geometry(v) == original
    v.set_busy(False)
    v.set_status()
    assert map_geometry(v) == original
    v.show_input_error('Sensors: enter a whole number from 1–40.')
    assert map_geometry(v) == original


def test_compact_settings_centered_values_and_native_summary_boxes(viewer):
    from tkinter import ttk
    v = viewer
    assert len(v.setting_widgets) == 7
    assert [type(w) for w, _ in v.setting_widgets] == [
        ttk.Spinbox, ttk.Combobox, ttk.Combobox, ttk.Combobox, ttk.Combobox,
        ttk.Spinbox, ttk.Spinbox]
    assert v.setting_widgets[0][0] is v.scenario_widget
    assert len({w.winfo_y() for w, _ in v.setting_widgets}) == 1
    assert v.setting_widgets[0][0].master.winfo_reqwidth() <= v.root.winfo_width()
    assert isinstance(v.objective_box, ttk.LabelFrame)
    assert isinstance(v.clusters_box, ttk.LabelFrame)
    assert v.discovery_view.get() and v.show_routes.get() and not v.show_names.get()
    for table in (v.performance_table, v.comparison_table):
        for key in table['columns'][1:]:
            assert str(table.column(key, 'anchor')) == 'center'
    for key in v.robot_table['columns']:
        assert str(v.robot_table.column(key, 'anchor')) == 'center'


def test_real_recalculation_preserves_map_geometry(viewer):
    v = viewer
    errors = []
    v.root.report_callback_exception = lambda *args: errors.append(args)
    v.rerun = v._native_rerun
    def wait_for(predicate):
        deadline = time.monotonic() + 10
        while not predicate():
            assert not errors, errors
            assert time.monotonic() < deadline
            v.root.update()
            time.sleep(.01)
    v.rerun('pause')
    wait_for(lambda: hasattr(v, 'res') and not v.busy)
    assert not v.comparison_open
    assert not v.comparison_section.winfo_manager()
    v.toggle_compare_section()
    reference = v.comparison_reference
    assert reference is not None
    assert v.comparison_section.winfo_manager() == 'pack'
    v.toggle_compare_section()
    assert not v.comparison_open
    assert not v.comparison_section.winfo_manager()
    assert v.comparison_reference is reference
    original = map_geometry(v)
    transitions = []
    set_busy = v.set_busy
    def record_busy(value):
        set_busy(value)
        transitions.append((value, map_geometry(v)))
    v.set_busy = record_busy
    v.service_input.set('5')
    v.commit_number(v.service_time, v.service_input, 'Service time', 0, 40)
    assert map_geometry(v) == original
    wait_for(lambda: not v.busy and v.res.service_time == 5)
    assert map_geometry(v) == original
    assert [value for value, _ in transitions] == [True, False]
    assert all(geometry == original for _, geometry in transitions)
    v.toggle_compare_section()
    v.root.update_idletasks()
    assert v.comparison_reference is reference
    assert len(v.comparison_table.get_children()) == 8
    assert 'Service time: 0 → 5' in v.comparison_label.cget('text')
    assert map_geometry(v) == original
    assert not errors


def test_single_panel_has_no_notebook_and_starts_collapsed(viewer):
    from tkinter import ttk
    def descendants(widget):
        for child in widget.winfo_children():
            yield child
            yield from descendants(child)
    assert not any(isinstance(widget, ttk.Notebook) for widget in descendants(viewer.results_panel))
    assert not viewer.comparison_open
    assert not viewer.comparison_section.winfo_manager()


def test_focused_slider_arrows_move_exactly_one_step(viewer):
    from mrta import make_instance, run
    from scripts.gui import task_names
    v = viewer
    v.inst = make_instance(n_high=3)
    v.res = run(v.inst, record=True)
    v.names = task_names(v.inst)
    v.t_end = len(v.res.trajectories[0]) - 1
    v.dirty = False
    v.setup_map()
    v.time_scale.configure(to=v.t_end)
    v.update_playback_controls()
    v.show(10)
    v.time_scale.focus_force()
    v.root.update()
    for key, expected in [('Right', 11), ('Left', 10)]:
        v.time_scale.event_generate(f'<KeyPress-{key}>')
        v.root.update()
        assert v.step == expected
        assert round(float(v.time_scale.get())) == expected
    for start, key in [(0, 'Left'), (v.t_end, 'Right')]:
        v.show(start)
        v.time_scale.event_generate(f'<KeyPress-{key}>')
        v.root.update()
        assert v.step == start
