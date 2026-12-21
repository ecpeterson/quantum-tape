"""Conservative NARROW calendar for a growing stack of timed planes.

Every physical phase (prepare, join, split, read, reuse) gets a separate
time slot. See docs/walking-lake-patient.md for the separation argument.
"""

import itertools
from dataclasses import dataclass, replace

from .walk_lake_compact import geometry
from .walk_lake_overlap import Schedule
from .walk_lake_signs import audit_signs
from .walk_lake_spaced import windows
from .walk_program import SLOTS


@dataclass(frozen=True)
class Calendar:
    d: int
    first: int = 12
    levels: int = 3
    rotate: bool = False

    @classmethod
    def scaled(cls, d, first=12):
        """Reserve at least two patch-width drift times on the last plane.

        A finite sizing convention, not an estimate of the erosion constant.
        Fix the prefix as d grows and retain at least three message planes.
        """
        plan = cls(d, first)
        while plan.timers[-1] < 6 * d:
            plan = replace(plan, levels=plan.levels + 1)
        return plan

    def __post_init__(self):
        if any(type(i) is not int for i in (self.d, self.first, self.levels)):
            raise ValueError("integer clock and distance required")
        if self.d < 7 or self.d % 2 == 0 or self.first < 2 or self.levels < 1:
            raise ValueError(
                "need odd d >= 7, timer >= 2 and at least one message plane"
            )

    @property
    def timers(self):
        upper = [self.first * 3**i for i in range(self.levels)]
        if self.rotate:
            # A matched control. Change the drift phase at successive
            # promotions after the first without changing total time.
            for i in range(1, len(upper) - 1):
                upper[i] += 1
                upper[-1] -= 1
        return (7, *upper)

    @property
    def drain(self):
        return sum(self.timers)

    @property
    def slot(self):
        # Four-tick alignment allows insertion of complete pairs of
        # walking directions. The last receiver join takes 2*drain.
        return 4 * ((2 * self.drain + 3) // 4)

    @property
    def revolution(self):
        return SLOTS * (2 * self.d + 2)

    def windows(self):
        h = self.slot
        plan = list(windows(self.d, h, 3 * h, h))
        # Preserve the port positions. Give the first preparation and
        # the last read an entire quiet slot on the outside as well.
        missing = max(h - plan[0].rounds, h - plan[-1].rounds, 0)
        extra = ((missing + self.revolution - 1) // self.revolution) * self.revolution
        for k in (0, -1):
            if plan[k].joins or plan[k].prep or plan[k].read:
                raise ValueError("expected empty end windows")
            plan[k] = replace(plan[k], rounds=plan[k].rounds + extra)
        return tuple(plan)

    def schedule(self):
        geom = geometry(self.d, self.windows())
        audit_signs(geom)
        events = self.switches(geom)
        if any(u - t < self.slot for t, u in itertools.pairwise(events)):
            raise ValueError("adjacent changes too close")
        return self.decoder_schedule(geom)

    def decoder_schedule(self, geom):
        """Same local rules for the proof circuit and live contact charts.

        The caller checks the appropriate calendar and sign conditions.
        """
        if self.d != geom.d:
            raise ValueError("geometry and timer distances differ")
        return Schedule(
            geom,
            timers=self.timers,
            drift_periods=(0,) + (3,) * self.levels,
            live_radii=(min(5, (self.d - 1) // 2), 2, 1),
            live_guard="isolated",
            retain_departures=True,
            receiver=True,
        )

    @staticmethod
    def switches(geom):
        changes = {0, geom.times - 1}
        for c in geom.contacts:
            changes.update((c.start, c.stop))
        for life in geom.life:
            if life.prep:
                changes.add(life.birth)
            if life.read:
                changes.add(life.end)
        return sorted(changes)
