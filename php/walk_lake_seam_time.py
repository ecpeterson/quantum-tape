"""Paired tests of delayed L1 closure on the forward Bell aperture."""

from .walk_lake_channel import OnlinePlanes
from .walk_lake_short import joint, live, rows


class Resident(OnlinePlanes):
    resident = True


class Extended(OnlinePlanes):
    """Rejected control. Keep every L1 link open for the extra time."""

    def __getitem__(self, t):
        planes = super().__getitem__(t)
        p = planes[1]
        width = 2 * self.sched.delta[1] + 2 + self.sched.timers[1]
        for c in self.sched.geom.contacts:
            if c.stop <= p.t and t < c.start + width:
                p.seams[c.a, c.axis] = c.b
                p.back[c.b, c.axis] = c.a
        return planes


def joint_study(control=Resident):
    return [joint(d, p, b * 3 * 2048, 54030 + d + int(p * 1e6), control=control)
            for p, sizes in [(3e-5, (16, 8)), (3e-4, (16, 8)), (1e-3, (4, 4))]
            for d, b in zip((7, 9), sizes, strict=True)]


def live_pair(d, p, n, seed):
    old, new = [], []
    before = live(d, p, n, seed, outcomes=old)
    after = live(d, p, n, seed, resident=True, outcomes=new)
    fixed, harmed = [], []
    for shot, ((bad, _, count), (fail, _, control)) in enumerate(zip(old, new, strict=True)):
        if count != control:
            raise AssertionError("unpaired noise")
        if bad != fail:
            (fixed if bad else harmed).append(shot)
    return dict(before=before, after=after, rescued=fixed, harmed=harmed)


def live_study():
    return [live_pair(d, p, n, 84100 + d + int(p * 1e6))
            for p, sizes in [(3e-5, (2049, 1026)), (3e-4, (2052, 2052))]
            for d, n in zip((7, 9), sizes, strict=True)]


def experiments():
    from .walk_lake_split_pairs import PARTS, study

    yield "pairs7", lambda: {name: study(name) for name in PARTS}
    yield "pairs9", lambda: {name: study(name, 9) for name in PARTS}
    yield "extended", lambda: {
        name: study(name, resident=False) for name in ("opening", "joint", "cross", "memory")
    }
    yield "subsets", lambda: {
        "resident": rows(7, exhaustive=True, control=Resident),
        "extended": rows(7, exhaustive=True, control=Extended),
    }
    yield "joint", joint_study
    yield "live", live_study


def main():
    import argparse
    import json
    from pathlib import Path

    jobs = dict(experiments())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--part", choices=jobs, help="run only one comparison")
    parser.add_argument("--check", action="store_true", help="compare with archived counts")
    args = parser.parse_args()
    if args.check:
        path = Path(__file__).resolve().parents[1] / "docs" / "walk-lake-seam-time.json"
        saved = json.loads(path.read_text())
    report = {}
    for name, run in jobs.items():
        if args.part and args.part != name:
            continue
        report[name] = run()
        if args.check:
            if json.loads(json.dumps(report[name])) != saved[name]:
                raise SystemExit(f"Changed results in {name}")
            print("Reproduced", name, flush=True)
    if not args.check:
        print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
