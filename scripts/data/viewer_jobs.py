"""Simulation jobs with no dependency on Tk or plotting."""
from dataclasses import dataclass
from mrta import make_instance, run


@dataclass(frozen=True)
class Settings:
    robots: int
    seed: int
    sensors: int
    lam: float
    algorithm: str
    idle: str
    service_time: int
    predictive: bool = False


def run_job(settings, outbox, horizon=10000, preview=False):
    """Optionally send the initial layout, then one success/error; never access Tk.

    The instance and result travel together so identity-based task keys remain
    valid. Only one worker is allowed at a time by the viewer. Only the selected
    mission is calculated: no additional service-zero comparison is needed.
    """
    try:
        inst = make_instance(seed=settings.seed, n_high=settings.sensors)
        if preview:
            outbox.put(('preview', inst))
        result = run(inst, m=settings.robots, lam=settings.lam, horizon=horizon,
                     algorithm=settings.algorithm, idle=settings.idle,
                     service_time=settings.service_time, record=True, predictive=settings.predictive)
        outbox.put(('ok', (inst, result)))
    except Exception as exc:
        outbox.put(('error', f'{type(exc).__name__}: {exc}'))
