"""Exercise simulation jobs without importing the GUI."""
from queue import Queue
from unittest.mock import Mock

import pytest

from mrta import run
from scripts.data import viewer_jobs as jobs


@pytest.mark.parametrize("service, predictive", [(0, False), (5, False), (60, False), (60, True)])
def test_worker_calculates_only_selected_mission_and_preserves_identity(monkeypatch, service, predictive):
    observed = Mock(wraps=run)
    monkeypatch.setattr(jobs, "run", observed)
    settings = jobs.Settings(2, 0, 3, .5, "greedy", "home", service, predictive)
    outbox = Queue()
    jobs.run_job(settings, outbox)

    status, payload = outbox.get_nowait()
    assert status == "ok", payload
    instance, result = payload
    observed.assert_called_once()
    assert result.service_time == service and result.predictive == predictive
    assert set(result.done_at) == set(instance.all_tasks)
    expected = run(instance, m=2, lam=.5, service_time=service, predictive=predictive)
    assert result.fleet_travel == expected.fleet_travel
    assert outbox.empty()


def test_initial_layout_arrives_before_planning_finishes(monkeypatch):
    outbox = Queue()
    previews = []

    def observe_planning(instance, **kwargs):
        # Inspect the queue at the start of planning without relying on thread timing.
        previews.append(outbox.get_nowait())
        assert outbox.empty()
        return run(instance, **kwargs)

    monkeypatch.setattr(jobs, "run", observe_planning)
    settings = jobs.Settings(2, 0, 3, .5, "greedy", "home", 0)
    jobs.run_job(settings, outbox, preview=True)

    status, payload = outbox.get_nowait()
    assert status == "ok", payload
    [(kind, preview)] = previews
    assert kind == "preview" and len(preview.high_tasks) == 3
    assert payload[0] is preview
    assert outbox.empty()


def test_worker_reports_planning_failure_after_preview(monkeypatch):
    monkeypatch.setattr(jobs, "run", Mock(side_effect=RuntimeError("planning failed")))
    outbox = Queue()
    settings = jobs.Settings(2, 0, 3, .5, "greedy", "home", 0)
    jobs.run_job(settings, outbox, preview=True)

    assert outbox.get_nowait()[0] == "preview"
    assert outbox.get_nowait() == ("error", "RuntimeError: planning failed")
    assert outbox.empty()
