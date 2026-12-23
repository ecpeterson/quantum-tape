"""Independent circuit-side pin placement and RTL comparison scoreboard."""

from collections import defaultdict
from itertools import groupby

from .walk_lake_channel import toggle

ROWS = "FWDV"


class PinStream:
    def __init__(self, channel, *, turnout=None, flyby=None, data_phase=0):
        self.channel = channel
        self.pitch = channel.cal.d + 1
        self.motion = getattr(channel, "motion", None)
        self.lengths = self.motion.layout.lengths if self.motion else (7,) * 4
        self.flyby = flyby
        if data_phase and flyby is None:
            raise ValueError("data_phase requires the forward port")
        if flyby is not None:
            from .walk_lake_aperture import check_phase
            self.data_phase = check_phase(data_phase, flyby)
            if self.motion or turnout is not None:
                raise ValueError("expected exactly one physical layout")
            nf, nd = flyby
            self.lengths = (nf, nf, nd, nd)
        self.width = sum(self.lengths) * self.pitch**2
        self.turnout = turnout
        if turnout is not None:
            self.width = (2 * sum(turnout) + 2) * self.pitch**2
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
        """Pack check centers by physical strip, then column, then height.

        After crossing a vertical seam the second patch is on its own
        ring. Both origins coincide at the same fixed bridge, but the
        two displacements and circumferences can differ.
        """
        p = self.pitch
        row = ROWS.index(slot[0]) + y // p
        if self.flyby is not None:
            # Both halves of a vertical joint originate at their own
            # moving address. During XX those addresses happen to agree.
            # The logical W6-W0 horizontal seam crosses the factory wrap.
            j = (int(slot[1]) + x // p) % 7
            if row == 1 and j >= 5:
                j += self.lengths[row] - 7
            if row >= 2:
                j += self.data_phase
            col = (j*p + (t + half)//2 + x % p) % (self.lengths[row]*p)
            return half*self.width + (sum(self.lengths[:row])*p + col)*p + y % p
        if self.turnout is not None:
            from .walk_lake_turnout import Port, panel

            f, d = self.turnout
            # Rectangle coordinates may span a horizontal seam. Split
            # before assigning the lane so W6 -> W0 wraps on the long strip.
            j = (int(slot[1]) + x // p) % 7
            name = ROWS[row] + str(j)
            _, index = panel(name, self.turnout)
            base = (0, f, 2*f+2, 2*f+2+d)[row]
            col = (index*p + (t+half)//2 + x%p) % (self.turnout[row//2]*p)
            if name in ("W5", "D5") and "W5" in self.channel.active:
                # Simulated physical pin stimulus only. Neither the
                # predicted cut nor the lifetime IDs cross into RTL.
                lives = self.channel.geo.life
                w = lives[self.channel.active["W5"]]
                other = self.channel.active.get("D5")
                if other is not None and lives[other].birth == w.birth:
                    h = self.channel.h
                    port = Port(p-1, self.turnout, w.birth, w.birth+h, w.birth+2*h)
                    start = port.starts[row-1]
                    u = (t+half-start)//2 + x%p
                    if t < start or u < p:
                        base, col = 2*f+row-1, u%p
            return half*self.width + (base*p + col)*p + y%p
        cut = self.motion.position(t + half, row) if self.motion else t + half
        # The occupied W interval is W1...W6,W0. Its seam across W6-W0
        # must stay contiguous even with extra physical panels in W.
        j = int(slot[1])
        if self.motion:
            j = self.motion.layout.column(row, j)
        col = (j * p + cut // 2 + x) % (self.lengths[row] * p)
        return half * self.width + (sum(self.lengths[:row]) * p + col) * p + y % p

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

    def verify(self, run, monitor, *, stop=None):
        """Check hardware outputs, including events that die on entry."""
        d = self.pitch - 1
        h = self.pitch // 2
        life = self.channel.geo.life
        for t, items in groupby(self.channel.hits, key=lambda e: e[0]):
            if stop is not None and t >= stop:
                break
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


class PipelinePins(PinStream):
    """Two-strip B profile. W5 lands on D4 at the same physical aperture."""

    def __init__(self, channel, *, data_phase=5):
        super().__init__(channel, flyby=(8, 9), data_phase=data_phase)

    def address(self, t, slot, half, x, y):
        # W5 is the chart origin for the whole joined rectangle. Only
        # coordinates beyond its lower edge belong to the D4 half.
        if slot == "W5" and y >= self.pitch:
            slot, y = "D4", y - self.pitch
        return super().address(t, slot, half, x, y)

    def remove_cultivation(self):
        """Keep only the raw F0 samples. RTL supplies the correction face."""
        for shot in self.channel.sources:
            if shot["kind"] == "accepted":
                if shot["t"] % 128 or self.channel.geo.life[shot["i"]].slot != "F0":
                    raise ValueError("cultivation face outside the station")
                self.capture(shot["t"], "F0",
                             ((x // 2, y // 2) for x, y in shot["correct_checks"]), ())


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
