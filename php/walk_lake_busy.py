"""A recorded stress interval on both walking rings during Bell transfer.

In a screen of local seeds 1–21, several timed out. Seed 19 exercises
all four planes, completes the same program, and has a logical failure.
The trace illustrates load and carries no rate estimate.
"""

START = 200584
STOP = 201568
P = 6e-4
SEED = 19


class StressWindow:
    """Replace the channel draws in a window, keeping the normal stream aligned."""

    def __init__(self, normal):
        from .walk_lake_rect import Sampler

        self.normal = normal
        self.extra = Sampler(normal.d, P, seed=SEED)

    def batch(self, t, n, *args, **kwargs):
        if t >= STOP or t + n <= START:
            yield from self.normal.batch(t, n, *args, **kwargs)
            return
        # The interval boundaries are full-span boundaries for this schedule.
        if not (START <= t < t + n <= STOP):
            raise ValueError("stress window would truncate a circuit span")
        # Discard the normal events to preserve every subsequent baseline draw.
        for _ in self.normal.batch(t, n, *args, **kwargs):
            pass
        yield from self.extra.batch(t, n, *args, **kwargs)


def make_run(trace=None, *, run_cls=None):
    from .walk_lake_pair import Run

    run = (run_cls or Run)(d=7, p=3e-5, seed=4, trace=trace)
    run.ch.sampler = StressWindow(run.ch.sampler)
    return run


def record_busy(base, processor):
    """Save only differences from the direct recording, including its frame result."""
    import json

    from .walk_lake_view import BUSY, CHUNK, serialize

    base = json.loads(serialize(base))
    run = json.loads(serialize(processor(False, make=make_run)))
    for name in (
        "life",
        "contacts",
        "sources",
        "decisions",
        "attempts",
        "released",
        "ticks",
    ):
        if run[name] != base[name]:
            raise ValueError(f"the stress interval changed {name}")
    for a, b in zip(base["steps"], run["steps"], strict=True):
        if a != b and not (
            a["left"] == "PORT"
            and all(a[k] == b[k] for k in ("start", "stop", "left", "right"))
        ):
            raise ValueError("unexpected change beyond the PORT packet")
    if run["residual"] != 32 or run["fidelity"] != 0:
        raise ValueError(
            "the stress recording no longer shows the selected logical failure"
        )
    run.update(
        id="busy",
        title="Bell handoff · 20× noise window",
        focus=200889,
        stress={"start": START, "stop": STOP, "p": P, "idle": P / 10, "seed": SEED},
        note="The walking circuits on both rings use 20× noise from tick 200584 through 201567. "
        "This selected shot finishes without timeout but has a logical error (residual frame 32, fidelity 0).",
    )
    if run["chunks"].keys() != base["chunks"].keys():
        raise ValueError("chunk set differs from the reference shot")
    run["chunks"] = {k: v for k, v in run["chunks"].items() if v != base["chunks"][k]}
    if any(
        not START // CHUNK <= int(k) <= (STOP + sum(run["timers"])) // CHUNK
        for k in run["chunks"]
    ):
        raise ValueError("activity changed beyond the stress window and drain")
    patch = {k: v for k, v in run.items() if v != base.get(k)}
    BUSY.write_text(serialize(patch) + "\n")
