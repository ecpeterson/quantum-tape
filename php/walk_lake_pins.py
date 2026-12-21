"""Independent circuit-side pin placement and RTL comparison scoreboard."""

from collections import defaultdict
from itertools import groupby

from .walk_lake_channel import toggle

ROWS = "FWDV"


class PinStream:
    def __init__(self, channel):
        self.channel = channel
        self.pitch = channel.cal.d + 1
        self.width = 28 * self.pitch**2
        self.rows = defaultdict(set)
        self.counts = [0, 0]
        self.checked = 0
        self.seam = 0
        channel.pin_tap = self.capture
        # Some directed tests initialize an input syndrome explicitly.
        # At reset all patches are single and only interior sites exist.
        for i, s, u, v in channel.pending:
            if u == channel.cal.d:
                raise ValueError("initial detector on an unopened seam")
            w = 2 * v + ((u + s) % 2)
            self.capture(0, channel.geo.life[i].slot, [(w, u) if s else (u, w)], ())

    def capture(self, t, slot, old, new):
        """Place both rectangle outputs on fixed check-center ports.

        The second half of the sample is at the *outgoing* physical
        location on the same edge. RTL decides which comparison uses it.
        """
        for half, centers in enumerate((old, new)):
            for x, y in centers:
                toggle(self.rows[t], self.address(t, slot, half, x, y))

    def address(self, t, slot, half, x, y):
        p = self.pitch
        X = (int(slot[1]) * p + (t + half) // 2 + x) % (7 * p)
        Y = ROWS.index(slot[0]) * p + y
        panel = (Y // p) * 7 + X // p
        return half * self.width + panel * p * p + (X % p) * p + Y % p

    def detach_reader(self, shot):
        """Send the stationary face separately, when the matcher finishes."""
        t = shot["t"]
        slot = self.channel.geo.life[shot["i"]].slot
        checks = set(shot["raw_checks"]) ^ set(shot["correct_checks"])
        late = sorted(self.address(t, slot, 0, x // 2, y // 2) for x, y in checks)
        for pin in late:
            toggle(self.rows[t], pin)
        self.counts[0] += len(late)
        return [len(late), *late]

    def take(self):
        stream = []
        n = 0
        for t, ports in sorted(self.rows.items()):
            if ports:
                stream.extend((t, len(ports), *sorted(ports)))
                n += 1
                for pin in ports:
                    self.counts[pin // self.width] += 1
        self.rows.clear()
        return n, stream

    def verify(self, run, monitor):
        """Check hardware outputs, including events that die on entry."""
        d = self.pitch - 1
        h = self.pitch // 2
        life = self.channel.geo.life
        for t, items in groupby(self.channel.hits, key=lambda e: e[0]):
            line = monitor.readline().split()
            if len(line) != 2:
                raise AssertionError(f"missing hardware comparison at {t}")
            exp = 0
            for _, i, s, u, v in items:
                slot = life[i].slot
                col = (int(slot[1]) + t // (2 * self.pitch)) % 7
                lane = 2 * (7 * ROWS.index(slot[0]) + col) + s
                exp |= 1 << ((lane * d + u - 1) * h + v)
                self.checked += 1
                self.seam += u == d
            run.check(
                f"comparison at tick {t}", (int(line[0]), int(line[1], 16)), (t, exp)
            )
        if extra := monitor.readline():
            raise AssertionError("extra comparison: " + extra)
        return {
            "contraction_bits": self.counts[0],
            "expansion_bits": self.counts[1],
            "checked_hits": self.checked,
            "seam_hits": self.seam,
        }


def recording(name):
    """Resample the physical stimulus for a replay, without a decoder tap."""
    import base64
    import gzip
    import struct

    from .walk_lake_pair import Run

    if name == "busy":
        from .walk_lake_busy import make_run

        sim = make_run()
    elif name == "burst":
        from .walk_lake_showcase import make_run

        sim = make_run()
    else:
        sim = Run(d=7, p=3e-5, seed=7 if name == "retry" else 4, strike=name == "retry")

    pins = PinStream(sim.ch)
    output = sim.execute()
    records = bytearray()
    counts = [0, 0]
    for t, ports in sorted(pins.rows.items()):
        for pin in sorted(ports):
            counts[pin // pins.width] += 1
            records.extend(struct.pack("<IH", t, pin))
    return {
        "ticks": output["ticks"],
        "hits": output["hits"],
        "counts": counts,
        "peak": max(sorted(pins.rows), key=lambda tick: len(pins.rows[tick])),
        "events": base64.b64encode(gzip.compress(records, mtime=0)).decode(),
    }


def main():
    import json
    from concurrent.futures import ProcessPoolExecutor
    from pathlib import Path

    names = ["pass", "retry", "busy", "burst"]
    doc = Path(__file__).resolve().parents[1] / "docs"
    with ProcessPoolExecutor(4) as pool:
        traces = dict(zip(names, pool.map(recording, names), strict=True))
    for row in json.loads((doc / "walk-lake-protected.json").read_text()):
        if row["id"] in traces:
            data = traces[row["id"]]
            if data["counts"] != [
                row["pins"]["contraction_bits"],
                row["pins"]["expansion_bits"],
            ] or (data["ticks"], data["hits"]) != (row["ticks"], row["hits"]):
                raise ValueError(f"stimulus mismatch for {row['id']}")
    (doc / "walk-lake-inputs.json").write_text(
        json.dumps(traces, separators=(",", ":")) + "\n"
    )


if __name__ == "__main__":
    main()
