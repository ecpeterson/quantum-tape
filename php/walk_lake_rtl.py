"""Live two-ring co-simulation. RTL requests layers and raw measurements.

The Python decoder monitors the same physical events. No decoded packet,
gate list, predicted decision or correction is sent to the DUT.
"""

import subprocess
from contextlib import contextmanager, nullcontext
from dataclasses import asdict
from pathlib import Path
from tempfile import NamedTemporaryFile

from .walk_lake_channel import wire
from .walk_lake_machine import fold_rows, outputs, packet, steps
from .walk_lake_pair import ReceiverTimeout, Run, installed_timing
from .walk_lake_pins import PinStream
from .walk_lake_program import (
    CLIFFORD_ROUTES,
    CX04,
    HEAD_BLOCKS,
    ROUTES,
    Clifford,
    Issue,
    Measure,
    Parity,
    Readout,
    TakeT,
    When,
    issue,
    pack_sequence,
)
from .walk_lake_rom import FACTORY, write_rom

ROOT = Path(__file__).resolve().parents[1]
SLOTS = tuple(f"{row}{i}" for row in "FWDV" for i in range(7))
INDEX = {q: i for i, q in enumerate(SLOTS)}


def compile_rtl(
    d=7,
    phase=0,
    *,
    build=None,
    spatial=False,
    depth=2,
    protected=False,
    reader_depth=None,
    gates=False,
    cultivation=None,
    strips=None,
    turnout=None,
    flyby=False,
    data_phase=0,
    timing=None,
):
    if d not in range(7, 18, 2):
        raise ValueError("three upper planes require an odd distance from 7 through 17")
    build = Path(build or ROOT / "build" / "lake-rtl").resolve()
    timing = installed_timing(timing, flyby=flyby)
    # A simulator loads its ROM by relative path. Never overwrite the
    # standard ROM when comparing executables from the same build tree.
    if timing != "standard":
        build = build / timing
    build.mkdir(parents=True, exist_ok=True)
    write_rom(build / "walk_lake_layers.hex", packed=timing != "standard")
    if type(depth) is not int or depth < 1:
        raise ValueError("positive FIFO depth required")
    spatial = spatial or protected
    target = (
        f"protected-{depth}" if protected else f"spatial-{depth}" if spatial else "lake"
    )
    reader_params = []
    if data_phase and not flyby:
        raise ValueError("data_phase requires the forward port")
    if flyby:
        from .walk_lake_aperture import check_phase
        check_phase(data_phase)
        if data_phase:
            reader_params.append(f"-Pwalk_lake_cosim.DATA_PHASE={data_phase}")
            target += f"-phase{data_phase}"
        if not protected or strips is not None or turnout is not None:
            raise ValueError("forward port needs the protected 8/9-panel device")
        reader_params.append("-DWALK_LAKE_FLYBY")
        target += "-flyby"
        if timing != "standard":
            reader_params.append("-DWALK_LAKE_FAST")
            target += "-" + timing
        if timing == "short":
            reader_params.append("-DWALK_LAKE_SHORT_SPLIT")
    if cultivation is None:
        cultivation = flyby and timing == "fast" and d == 7
    if cultivation:
        if not flyby or timing != "fast" or d != 7:
            raise ValueError("cultivation requires the d=7 fast forward port")
        from .walk_lake_cultivator_rtl import write_roms
        write_roms(build)
        reader_params.append("-DWALK_LAKE_CULTIVATION")
        target += "-cultivation"
    if turnout is not None:
        if (not protected or strips is not None or len(turnout) != 2 or
                any(type(n) is not int or n < 7 or n * (2*d+2) > 65535 for n in turnout)):
            raise ValueError("turnout needs protected RTL and two module lengths >= 7")
        reader_params += ["-DWALK_LAKE_TURNOUT", *(
            f"-Pwalk_lake_cosim.N{k}={n}" for k,n in zip("FD", turnout)
        )]
        target += "-turnout-" + "-".join(map(str, turnout))
    if strips:
        if max(strips.lengths) * (2*d+2) > 1023:
            raise ValueError("alignment exceeds the RTL row counter")
        reader_params += ["-DWALK_LAKE_STRIPS", *(
            f"-Pwalk_lake_cosim.N{k}={n}" for k,n in zip("FWDV", strips.lengths)
        )]
        target += "-strips-" + "-".join(map(str, strips.lengths))
    if reader_depth is not None:
        if type(reader_depth) is not int or reader_depth < 1 or not protected:
            raise ValueError("positive station FIFO depth requires protected RTL")
        reader_params.append(f"-Pwalk_lake_cosim.READER_DEPTH={reader_depth}")
        target += f"-station-{reader_depth}"
    if gates:
        if not protected:
            raise ValueError("physical gates require the protected controller")
        from .walk_lake_station_gates import write_rom as station_rom

        station_rom(build / "walk_lake_station.hex", d)
        target += "-gates"
    else:
        reader_params.append("-DWALK_LAKE_DESCRIPTOR_ONLY")
    output = build / f"{target}-{d}-{phase % 3}.vvp"
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-Wall",
            f"-I{ROOT / 'tests'}",
            *(
                ["-DWALK_LAKE_PROTECTED", "-DWALK_LAKE_PINS", "-DWALK_LAKE_SEAM_SKIP"]
                if protected
                else []
            ),
            *(
                ["-DWALK_LAKE_SPATIAL", f"-Pwalk_lake_cosim.DEPTH={depth}"]
                if spatial
                else []
            ),
            "-s",
            "walk_lake_cosim",
            f"-Pwalk_lake_cosim.D={d}",
            f"-Pwalk_lake_cosim.PHASE={phase % 3}",
            *reader_params,
            "-o",
            str(output),
            *map(str, sorted((ROOT / "rtl").glob("walk_lake*.sv"))),
            str(ROOT / "tests" / "walk_lake_cosim.sv"),
        ],
        cwd=build,
        check=True,
    )
    return output


@contextmanager
def simulator(
    executable,
    snapshots,
    *,
    service_log=None,
    gate_log=None,
    period=100,
    exact=False,
    comparisons=None,
    upset=False,
    delay_meters=False,
    reader_extra=0,
    source_extra=0,
    data_phase=0,
):
    extra = [f"+snapshots={snapshots.name}"] if snapshots else []
    if type(period) is not int or period < 1:
        raise ValueError("positive period required")
    extra.append(f"+period={period}")
    extra.append(f"+data_phase={data_phase}")
    if exact:
        extra.append("+exact")
    if comparisons:
        extra.append(f"+comparisons={comparisons.name}")
    if upset:
        extra.append("+upset")
    if delay_meters:
        extra.append("+delay_meters")
    if type(reader_extra) is not int or reader_extra < 0:
        raise ValueError("expected nonnegative reader latency in clocks")
    if reader_extra:
        extra.append(f"+reader_extra={reader_extra}")
    if type(source_extra) is not int or source_extra < 0:
        raise ValueError("expected nonnegative source latency in clocks")
    if source_extra:
        extra.append(f"+source_extra={source_extra}")
    if gate_log is not None:
        extra.append(f"+gate_log={Path(gate_log).resolve()}")
    if service_log is not None:
        extra.append(f"+service={Path(service_log).resolve()}")
    with subprocess.Popen(
        ["vvp", str(executable), *extra],
        cwd=executable.parent,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as process:
        try:
            yield process
        finally:
            if process.poll() is None:
                process.terminate()


def layer_ops(kind, n, word):
    for i in range(n):
        op = word >> (12 * i)
        a = SLOTS[op & 31]
        b = SLOTS[op >> 5 & 31]
        yield (
            ("prep", "join", "read")[kind],
            "ZXTY"[op >> 10 & 3],
            a,
            *((b,) if kind == 1 else ("Z",) if kind == 2 and (op >> 5) & 1 else ()),
        )


class SnapshotCheck:
    """Compare all nonempty register words after each simultaneous pass.

    The reference uses unbounded lifetime IDs, the hardware reuses slots.
    Translate during the originating layer, before another lifetime can
    acquire that slot. Zero words are implicit on both sides.
    """

    def __init__(self, run):
        self.run = run
        self.callback = run.ch.ca.trace
        self.words = {}
        self.count = [0] * 4

    def __call__(self, event, **data):
        if event == "state":
            t, k, sub = data["t"], data["k"], data["sub"]
            d = self.run.d
            h = (d + 1) // 2
            for f, field in enumerate(data["fields"]):
                for (i, s, u, v), ages in field.items():
                    (age,) = ages
                    ch = self.run.ch
                    bank = INDEX[ch.geo.life[i].slot] + 7 * (
                        t < ch.spare_until.get(i, 0)
                    )
                    key = (t, k, sub, 2 * bank + s)
                    site = (u - 1) * h + v
                    if k:
                        word = (age + 1) << (32 * site + 8 * f)
                    else:
                        word = sum(
                            ((age + 1) >> j & 1) << (site + j * d * h) for j in range(3)
                        )
                    self.words[key] = self.words.get(key, 0) | word
        if self.callback:
            self.callback(event, **data)

    def verify(self, stream):
        for line in stream:
            *loc, bits = line.split()
            key = tuple(map(int, loc))
            self.run.check(f"snapshot {key}", int(bits, 16), self.words.pop(key, None))
            self.count[key[1]] += 1
        if self.words:
            raise AssertionError(f"missing RTL snapshot {next(iter(self.words))}")


class RTLRun(Run):
    """Reuse the reference simulator for sampling, tracing and verification."""

    def __init__(
        self,
        *args,
        executable=None,
        snapshots=True,
        service_log=None,
        gate_log=None,
        turnout=None,
        flyby=False,
        data_phase=0,
        timing=None,
        spatial=False,
        protected=False,
        upset=False,
        delay_meters=False,
        reader_extra=0,
        source_extra=0,
        depth=2,
        period=100,
        exact=False,
        **kwargs,
    ):
        super().__init__(*args, timing=installed_timing(timing, flyby=flyby), **kwargs)
        self.flyby = flyby
        if data_phase and not flyby:
            raise ValueError("data_phase requires the forward port")
        from .walk_lake_aperture import check_phase
        self.data_phase = check_phase(data_phase)
        if flyby:
            if not protected or turnout is not None or self.ch.motion:
                raise ValueError("forward port requires protected continuous RTL")
            self.ch.geo.resident = True
        self.turnout = turnout
        if turnout is not None and (not protected or self.ch.motion):
            raise ValueError("turnout requires protected continuous RTL")
        self.executable = executable
        self.protected = protected
        self.upset = upset
        self.delay_meters = delay_meters
        self.reader_extra = reader_extra
        self.source_extra = source_extra
        if source_extra and not protected:
            raise ValueError("source buffering needs the protected pin interface")
        if upset and not protected:
            raise ValueError("inject controller upsets only in protected builds")
        self.spatial, self.depth, self.period, self.exact = (
            spatial or protected,
            depth,
            period,
            exact,
        )
        self.snapshots = snapshots
        self.service_log = service_log
        self.gate_log = gate_log
        self.layers = 0
        self.current = None
        self.frames = None
        self.attempt_no = 0

    def _send(self, *numbers):
        self.process.stdin.write(" ".join(map(str, numbers)) + "\n")
        self.process.stdin.flush()

    def _read(self, expect):
        line = self.process.stdout.readline().split()
        if not line or line[0] not in expect:
            raise RuntimeError(f"expected {expect} at {self.ch.t}, got {line}")
        tag = line[0]
        if self.snapshot_file is not None:
            self.observer.verify(self.snapshot_file)
        nums = [
            int(x, 16 if i == 4 and tag in ("L", "C", "A") else 10)
            for i, x in enumerate(line[1:], 1)
        ]
        if tag not in ("V", "Q", "B"):
            self.check(tag + " clock", nums.pop(0), self.ch.t)
        return tag, nums

    def check(self, name, got, expected):
        if got != expected:
            raise AssertionError(
                f"{name} at t={self.ch.t}, block {len(self.steps)}, "
                f"layer {self.layers}: RTL {got!r}, reference {expected!r}"
            )

    def _verify_frames(self):
        if self.frames is None:
            return
        data, known, prepared, valid = self.frames
        self.check("frames", (data, known), (self.data[1], self.evolution.known))
        if self.prepared is not None:
            self.check("prefetch", (valid, prepared), (1, self.prepared[1]))

    def _execute(self, images, coins, strikes, *, legacy):
        cultivated = isinstance(images[0], TakeT) and images[0].supply == "cultivated"
        if cultivated and (not self.flyby or self.timing != "fast" or self.d != 7):
            raise ValueError("cultivation requires the d=7 fast forward port")
        executable = self.executable or compile_rtl(
            self.d,
            self.ch.ca.phase,
            spatial=self.spatial,
            depth=self.depth,
            protected=self.protected,
            turnout=self.turnout,
            flyby=self.flyby,
            data_phase=self.data_phase,
            timing=self.timing,
            strips=self.ch.motion.layout if self.ch.motion else None,
        )
        payload = pack_sequence(im.to_bytes() for im in images)
        if self.protected:
            if self.flyby:
                from .walk_lake_aperture import LENGTHS
                self.pins = PinStream(self.ch, flyby=LENGTHS, data_phase=self.data_phase)
            else:
                self.pins = PinStream(self.ch, turnout=self.turnout)
        with (
            (
                NamedTemporaryFile(mode="r") if self.snapshots else nullcontext()
            ) as self.snapshot_file,
            (
                NamedTemporaryFile(mode="r") if self.protected else nullcontext()
            ) as comparisons,
            simulator(
                executable,
                self.snapshot_file,
                comparisons=comparisons,
                upset=self.upset,
                delay_meters=self.delay_meters,
                reader_extra=self.reader_extra,
                source_extra=self.source_extra,
                service_log=self.service_log,
                gate_log=self.gate_log,
                period=self.period,
                data_phase=self.data_phase,
                exact=self.exact,
            ) as self.process,
        ):
            if self.snapshots:
                self.observer = SnapshotCheck(self)
                self.ch.ca.trace = self.observer
            self._send(len(payload), *payload)
            result = super()._execute(images, coins, strikes, legacy=legacy)
            if self.protected:
                _, (bad, lost, injected) = self._read("B")
                self.check(
                    "control agreement", (bad, lost), (2 if self.upset else 0, 0)
                )
                self.check("upset injected", injected >= 0, self.upset)
                control = {
                    "isolated": bad,
                    "lost": lost,
                    "upset_tick": None if injected < 0 else injected,
                }
                pin_metrics = self.pins.verify(self, comparisons)
            status, values = self._read("QX")
            metrics = {}
            if status == "Q":
                keys = (
                    "period",
                    "stalled_rows",
                    "stall_clocks",
                    "peak_stall",
                    "peak_fill",
                    "queued_rows",
                    "queue_clocks",
                    "peak_wait",
                    "hops",
                    "live_hops",
                    "wraps",
                    "peak_lanes",
                    "row_cycles",
                    "physical_row_cycles",
                    "boundary_slack",
                    "meter_slack",
                    "depth",
                )
                source = None
                if self.source_extra:
                    values, source = values[:-3], values[-3:]
                metrics = dict(zip(keys, values[:-3], strict=True))
                if source is not None:
                    metrics.update(
                        source_clocks=source[0],
                        source_rows=source[1],
                        source_lag=source[2],
                    )
                wait, peak, latency = values[-3:]
                if wait:
                    metrics.update(
                        reader_clocks=wait, upstream_rows=peak, reader_lag=latency
                    )
                self.check("clock period", metrics["period"], self.period)
                for k in ("boundary_slack", "meter_slack"):
                    if metrics[k] == 2**31 - 1:  # stopped before the first such fence
                        metrics[k] = None
                _, values = self._read("X")
            elif self.spatial:
                raise AssertionError("expected spatial RTL executable")
            (
                released,
                exhausted,
                abort,
                reached,
                received,
                active,
                cycles,
                peak,
                outframe,
                read_valid,
                read_bits,
            ) = values
            self.check(
                "status",
                (released, exhausted, abort),
                (result["released"], result["exhausted"], result["rejected"]),
            )
            self.check(
                "reached",
                reached,
                sum(bool(x) << j for j, x in enumerate(self.ch.ca.reached)),
            )
            self.check("receiver", received, self.ch.ca.received)
            self.check(
                "readout",
                (read_valid, read_bits),
                ("readout" in result, result.get("readout", {}).get("value", 0)),
            )
            if released:
                if not read_valid:
                    self._verify_frames()
                self.check("drain", active, 0)
                self.check(
                    "output frame",
                    outframe,
                    0 if read_valid else self.data[1] ^ self.known_frame,
                )
            self.rtl = {
                "layers": self.layers,
                "cycles": cycles,
                "peak_row_cycles": peak,
                "levels": reached,
                "received": received,
                "outframe": outframe if released and not read_valid else None,
            }
            if read_valid:
                self.rtl["read_bits"] = read_bits
            if metrics:
                self.rtl["spatial"] = metrics
            if self.protected:
                self.rtl["control"] = control
                self.rtl["pins"] = pin_metrics
            if self.snapshots:
                self.rtl["snapshots"] = self.observer.count
                self.ch.ca.trace = self.observer.callback
            if self.process.wait(timeout=5):
                raise RuntimeError("vvp failed at termination")
        return result

    def _stimulus(self, first, source=0, reader=None):
        # Lossless sparse encoding. The bench skips an idle interval only
        # when the hardware reports no charges AND no messages.
        if self.protected:
            late = self.pins.detach_reader(reader) if reader is not None else []
            rows, data = self.pins.take()
            self._send(source, *late, rows, *data)
            return
        c = self.ch
        h = (self.d + 1) // 2
        data = []
        prev = None
        rows = 0
        for t, i, s, u, v in c.hits[first:]:
            if t != prev:
                prev = t
                rows += 1
                data.extend((t, 0))
                j = len(data) - 1
            data[j] += 1
            data.append(((2 * INDEX[c.geo.life[i].slot] + s) * self.d + u - 1) * h + v)
        self._send(source, rows, *data)

    def layer(self, ops):
        if self.flyby:
            from .walk_lake_flyby import PAIR, forward_contact

            if PAIR in ops:
                self.check("standalone port", ops, [PAIR])
                self.acquired = None
                _, value = forward_contact(self.ch, data_phase=self.data_phase)
                return [value]
        return super().layer(ops)

    def _physical(self, cmd, meters, *, folded=False):
        c = self.ch
        first = len(c.hits)
        k = len(c.sources)
        nr = len(c.readers)
        old = len(c.changes)
        ops = list(layer_ops(*cmd))
        if (self.current[0] == 34 and isinstance(self.image, TakeT)
                and self.image.supply == "cultivated" and cmd[0] == 0 and cmd[1] == 5):
            # PREP 0x820 here means attach the open F0, with no new reset
            # or launch delay. RTL folds the station's reported face into
            # the first contraction. Undo that XOR on the stimulus side.
            self.check("station attachment", (cmd[2] >> 48) & 4095, 0x820)
            self.check("station slot", ops.pop(), ("prep", "T", "F0"))
            face = self.ch.sources[-1]["correct_checks"]
            self.pins.capture(c.t, "F0", ((x // 2, y // 2) for x, y in face), ())
        old_meter_count = len(self.local_meters or ())
        # The hardware obtains this flag from its own installed layer ROM.
        # Check both halves against the independent reference schedule.
        self.folded = self.packed and cmd[1] <= 2 and bool(cmd[2] >> 95)
        self.check("shared split guard", self.folded, folded)
        records = self.layer(ops)
        self.folded = False
        for op, record in zip(ops, records):
            meters[int(op[2][0] in "DV")].append(record)
        source = 0
        if len(c.sources) > k:
            self.check("single launch", len(c.sources), k + 1)
            shot = c.sources[-1]
            source = shot["correct_x"] | shot["correct_z"] << 1
        # With explicit matching latency, split the source's outgoing
        # check mask from the contemporaneous first walking row. The
        # same stationary port serves both launches and Y reads.
        reader = c.sources[-1] if self.source_extra and len(c.sources) > k else None
        if len(c.readers) > nr:
            self.check("single reader", len(c.readers), nr + 1)
            reader = c.readers[-1]
            source = reader["correct_x"] | reader["correct_z"] << 1
        # Bench transport bundles raw stimulus with two sign pins.
        # The station itself samples on the physical acquisition edge.
        self._stimulus(first, source | ((self.acquired or 0) << 2), reader)
        _, (opening, closing, signs) = self._read("C")
        if not c.ca.rejected:
            if self.h_meters is not None and ops[0][0] != "prep":
                self._send(self.h_meters[-1])
            elif isinstance(self.image, Readout):
                self._send(self.read_raw & 15)
            elif len(self.local_meters or ()) > old_meter_count:
                self._send(self.local_meters[-1])
        tags = []
        if ops[0][0] == "join":
            for at, bits in ((c.links[-1].start, opening), (c.t, closing)):
                for j, contact in enumerate(c.links[-len(ops) :]):
                    if bits >> j & 1:
                        mask = wire(contact.b, contact.axis)
                        if at < c.t:
                            mask ^= wire(contact.a, 2)
                        tags.append((at, contact.a, contact.axis, mask))
        self.check("chart", tags, c.changes[old:])
        for q, i in c.active.items():
            bank = INDEX[q] + 7 * (c.t == c.spare_until.get(i))
            self.check(f"{q} signs", signs >> (3 * bank) & 3, c.ca.word >> (3 * i) & 3)
        self.layers += 1

    def _memory(self, cmd):
        n, probe = cmd
        c = self.ch
        start = len(c.hits)
        if probe:
            self.check("probe length", n, 1 + 2 * c.h)
            c.finish()
        else:
            c.span(n)
        self._stimulus(start)

    def _finish_exhausted(self):
        _, cmd = self._read("M")
        self.check("exhaustion probe", cmd[1], 1)
        self._memory(cmd)

    def _cultivated_issue(self, attempt, block, pc):
        super()._cultivated_issue(attempt, block, pc)
        self._verify_frames()
        _, (req, trial, b, addr, regs, route, inv, fid, hv, _, cv, check, dest) = self._read("I")
        self.check("cultivation issue", (req, trial, b, addr, regs, route, inv, hv, dest),
                   (0, attempt, block, pc, 0, 0, 0, 0, 0))
        if block == 34:
            self.check("accepted port", (cv, check), (1, 0))
        else:
            self.check("empty factory", fid, 11)
        self.current = (b, route, fid)

    def _cultivate(self, i, reports, expected):
        from .walk_lake_cultivation_live import LAP
        from .walk_lake_cultivation_source import Readout
        from .walk_lake_cultivation_install import installed
        from .walk_lake_cultivator_rtl import compile_station, pin_rows

        _, cmd = self._read("M")
        self.check("station lap", cmd, [LAP, 0])
        self._send(pin_rows(reports, compile_station(installed()).taps))
        self._memory(cmd)
        if self.ch.ca.rejected:
            # No station decision may retire after a data-plane abort.
            raise ReceiverTimeout
        _, (early, _, _, _) = self._read("P")
        self.check("station fence", early, 0)
        _, (value, fix, regs, data, known, prepared, valid, boundary,
            done, exhausted, mid, face, detectors) = self._read("V")
        got = Readout(detectors, value >> 1, face)
        self.check("station reports", got, expected)
        last = not got.accepted and i + 1 == self.image.limit
        self.check("station decision", (value & 1, fix, regs, done, exhausted, mid, valid),
                   (int(got.accepted), 0, 0, last, last, self.mid, 0))
        self.frames = data, known, prepared, valid
        self._verify_frames()
        self.current = None
        self.attempt_no = i + int(not got.accepted)
        return got

    def _issue(self, block, head, checks=None):
        self._verify_frames()
        (
            _,
            (req, attempt, b, pc, regs, route, inverse, fid, hv, h, cv, syndrome, dest),
        ) = self._read("I")
        self.check("factory mid destination", dest, 0)
        self.check(
            "issue signals",
            (req, attempt, b, h if hv else None, syndrome if cv and b == 34 else None),
            (len(self.requests), self.attempt_no, block, head, checks),
        )
        # Independent monitor. PC, gate, inverse and meter values are hardware outputs.
        ref = issue(self.image, self.machine, block, head, checks)
        op = Issue(b, pc, regs, ref.after, ROUTES[route], bool(inverse))
        self.check("issue", op, ref)
        self.issues.append(dict(t=self.ch.t, head=head, checks=checks, **asdict(op)))
        self.current = (b, route, fid)
        return op

    def _retire(self, raw, *, early=False):
        if self.current[0] == 42:
            self._send(self.read_raw >> 4)
        elif early or self.current[0] in HEAD_BLOCKS or self.current[0] in (33, 46):
            self._send(raw)
        (
            _,
            (
                value,
                fix,
                regs,
                data,
                known,
                prepared,
                valid,
                boundary,
                done,
                exhausted,
                mid,
            ),
        ) = self._read("V")
        expected_mid = self.mid
        if self.current[0] == 46 and not early:
            expected_mid = (self.mid & 12) | value
        if self.current[0] == 44:
            dest = self.image.dest
            expected_mid = (expected_mid & ~(1 << dest)) | (value << dest)
        self.check("persistent measurement bits", mid, expected_mid)
        if not early:
            if self.current[0] <= 35:
                # FIX has no local write. Its old registers are visible
                # until the request boundary resets them on this edge.
                after = self.issues[-1]["before"] if boundary else regs
                self.check("locals", after, self.issues[-1]["after"])
                self.issues[-1]["after"] = after
            if self.current[0] == 34 and self.issues[-1]["checks"] and not exhausted:
                self.attempt_no += 1
            if boundary:
                self.attempt_no = 0
            self.check(
                "retirement",
                bool(done),
                bool(exhausted or self.ch.terminal_tick is not None),
            )
            self.frames = data, known, prepared, valid
            self.current = None
        return value, fix

    def _decision(self, record):
        raw = record["raw"]
        if record["kind"] == "BASIS":
            e, f = record["meters"]
            raw = e | (f << 1)
        value, fix = self._retire(raw, early=record["kind"] in ("DOCK", "BASIS"))
        self.check("feedback", (value, fix), (record["value"], record["correction"]))
        return super()._decision(dict(record, value=value, correction=fix))

    def block(self, left, right, *, choose=None, finish=False):
        c = self.ch
        if self.current is None:
            self._verify_frames()
            _, (req, attempt, b, _pc, _regs, route, inverse, fid, *_, dest) = (
                self._read("I")
            )
            self.check(
                "tail",
                (req, attempt, b > 35, inverse),
                (
                    len(self.requests),
                    self.attempt_no,
                    True,
                    int(
                        self.image.inverse
                        if isinstance(self.image, Parity)
                        else isinstance(right, Measure) and right.reset in ("Y", "T")
                    ),
                ),
            )
            self.check(
                "mid destination", dest, right.dest if isinstance(right, Measure) else 0
            )
            if isinstance(self.image, (Clifford, Readout, Measure, When, Parity)):
                self.check("standalone issue", b, self.issues[-1]["block"])
            self.current = (b, route, fid)
        block, route, fid = self.current
        # A HOLD on an uninitialized factory has no live signs or inputs.
        factory = "EMPTY" if fid == 11 and left == "EMPTY" else FACTORY[fid]
        fused = (choose is not None and block != 46) or (block == 43 and left == "INIT")
        self.check("factory", factory, "INIT+NARROW" if fused else left)
        if block == 46:
            self.check("parity reader", route, int(self.image.direct))
        if not choose:
            if block == 42:
                name = Readout(route)
            elif block == 43:
                name = "TAKE"
            elif block == 44:
                name = Measure(
                    0 if route & 7 == 7 else route & 7,
                    "Y" if route & 7 == 7 else "ZX"[route >> 3 & 1],
                    "ZXYT"[inverse << 1 | (route >> 4)],
                    dest,
                )
            elif block == 45:
                self.check(
                    "conditional Pauli",
                    (route & 7, "XZ"[route >> 3 & 1], route >> 4),
                    (self.image.wire, self.image.axis, self.image.enabled(self.mid)),
                )
                name = "WAIT"
            else:
                name = CLIFFORD_ROUTES[route] or "WAIT"
            self.check("data", name, CX04 if right == "CX" else right)
        left = "INIT" if self.packed and fused else factory
        folded = (fold_rows(left, steps(left, packed=True))
                  if self.packed and right == "WAIT" else set())
        layer_index = 0
        start = c.t
        meters = [[], []]
        while True:
            tag, cmd = self._read("LMPA")
            if tag == "L":
                self._physical(cmd, meters, folded=layer_index in folded)
                layer_index += 1
            elif tag == "A":
                n, count, word = cmd
                self.check("strip reservation", n, c.motion.reserve)
                first = len(c.hits)
                c.align(list(layer_ops(1, count, word)))
                self._stimulus(first)
            elif tag == "M":
                self._memory(cmd)
            else:
                early, f, d, active = cmd
                self.check("live state", active, any(map(any, c.ca.fields)))
                if not early:
                    break
                suffix = "FIX" if block != 46 else "DIR" if route else "PAR"
                right = suffix + str(choose(meters[1][0]))
            if c.ca.rejected and (tag == "L" or c.terminal_tick is not None):
                raise ReceiverTimeout
        self.check("terminal probe", c.terminal_tick is not None, finish)
        packets = []
        prefetched = "HOLD" if self.packed else "NARROW"
        for name, ms, estimate in zip(
            (prefetched if fused else left, right), meters, (f, d), strict=True
        ):
            slots = outputs(name)
            masks = [wire(c.active[q], s) for s in (0, 1) for q in slots]
            pair = []
            for lane, bits in enumerate(c.readings(masks)):
                pair.append(
                    packet(
                        name,
                        [v[lane] for v in ms],
                        dict(zip(slots, bits[: len(slots)], strict=True)),
                        dict(zip(slots, bits[len(slots) :], strict=True)),
                        packed=self.packed,
                    )
                )
            self.check(f"{name} packet", estimate, pair[1])
            packets.append([pair[0], estimate])
            c.clear(masks)
        stop = c.terminal_tick if finish else c.t
        self.steps.append(
            {
                "start": start,
                "stop": stop,
                "left": left,
                "right": right,
                "packets": packets,
            }
        )
        if block not in HEAD_BLOCKS and block not in (33, 44, 46):
            self._retire(0)
        return packets
