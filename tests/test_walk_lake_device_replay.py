"""Direct raw T on the uncompressed integrated top, including the physical pins.

The reference samples the whole job independently. Only the serialized program
and local instrument inputs cross into the device. Gate plans and comparisons
are outputs.
"""

import subprocess
import unittest
from importlib.util import find_spec
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
HAVE = all(find_spec(k) for k in ("numpy", "stim", "pymatching"))


def stimulus(path, seed, strips=None, *, turnout=None, flyby=None, timing="standard",
             cultivation=False, data_phase=0):
    from php.walk_lake_auto_t import branch_score
    from php.walk_lake_bounded_join import bounded_matching
    from php.walk_lake_buffer_bound import certify
    from php.walk_lake_pair import Run
    from php.walk_lake_pins import PinStream
    from php.walk_lake_program import compile_parity_t, pack_sequence

    design = certify(7)["design"]
    if cultivation:
        from php.walk_lake_flyby import _FlybyRun
        sim = _FlybyRun(seed=seed, p=2e-6, reverse=False, timing="fast", strike=True,
                        data_phase=data_phase)
    else:
        sim = Run(seed=seed, p=2e-6, strips=strips, timing=timing)
    pins = PinStream(sim.ch, turnout=turnout, flyby=flyby, data_phase=data_phase)
    ops = compile_parity_t(supply="cultivated" if cultivation else "raw", direct=True)
    job = pack_sequence(i.to_bytes() for i in ops)
    with bounded_matching():
        result = sim.execute_sequence(job)
    if (
        not result["released"]
        or result["residual"]
        or not result["hits"]
        or branch_score(sim, meter_bits=4)["max_entry_error"] > 1e-10
    ):
        raise ValueError("invalid reference shot")
    if cultivation:
        from php.walk_lake_cultivator_rtl import write_roms, pin_rows
        program = write_roms(path)
        reject, accepted, take, second, basis, parity, _ = sim.decisions
        raw = take["raw"]
        with (path / "cult.txt").open("w") as stream:
            for attempt in (reject, accepted):
                reports = pin_rows(int(attempt["reports"], 16), program.taps)
                for row, gate in zip(reports.splitlines(), program.gates, strict=True):
                    print(row, f"{gate:x}", file=stream)
    else:
        first, second, basis, parity, _ = sim.decisions
        raw = [first["raw"]]
    zz = basis["meters"][0] | (basis["meters"][1] << 1)
    (path / "meters.txt").write_text(" ".join(map(str, (*raw, second["raw"], zz))) + "\n")
    # Give only the correct bit on the matching acquisition edge. The
    # physical port is poisoned at all other times, even on a held plan.
    life = sim.ch.geo.life
    captures = {}
    for bit, slot in enumerate(("D3", "D4")):
        old = next(q for q in life if q.slot == slot and q.end and q.end > basis["t"])
        t = old.end - 1 + (design["pitch"] if old.read == "Y" else 0)
        captures[t] = captures.get(t, 0) | (1 << bit)
    poison = parity["raw"] ^ 3
    (path / "job.txt").write_text(f"{poison:x} {len(job)} {job.hex(' ')}\n")
    with (path / "stations.txt").open("w") as stations:
        for shot in sim.ch.sources + sim.ch.readers:
            if shot["kind"] == "accepted":
                # The local endpoint adds this face at the first contraction.
                pins.capture(shot["t"], "F0", ((x // 2, y // 2) for x, y in shot["correct_checks"]), ())
                continue
            k = "launch_rows" if shot["kind"] == "T" else "reader_rows"
            signs = shot["correct_x"] | shot["correct_z"] << 1
            face = sum(1 << i for i in pins.detach_reader(shot)[1:])
            print(shot["t"], design[k], signs, f"{face:x}", file=stations)
    with (path / "pins.txt").open("w") as rows:
        for t in range(result["ticks"]):
            sample = sum(1 << i for i in pins.rows.get(t, ()))
            print(f"{poison ^ captures.get(t, 0):x} {sample:x}", file=rows)
    return sim, pins, result


def run_device(path, full, *, strips=False, turnout=False, flyby=False, timing="standard",
               cultivation=False, data_phase=0):
    from php.walk_lake_rom import write_rom
    from php.walk_lake_station_gates import write_rom as station_rom

    write_rom(path / "walk_lake_layers.hex", packed=timing != "standard")
    flags = ["-DWALK_LAKE_PROTECTED", "-DWALK_LAKE_PINS", "-DWALK_LAKE_SPATIAL"]
    if cultivation:
        flags.append("-DWALK_LAKE_CULTIVATION")
    if flyby:
        flags += ["-DWALK_LAKE_FLYBY", f"-Pwalk_lake_device_replay.DATA_PHASE={data_phase}"]
        if timing != "standard":
            if cultivation:
                from php.walk_lake_aperture import rendezvous
                joint = rendezvous(256 + 3*328, 16, data_phase=data_phase)
                flags.append(f"-Pwalk_lake_device_replay.FLYBY_JOIN={joint}")
                walk = ((joint + 1656 + 111) // 112) * 112 + 5376
            else:
                walk = {"fast": 4032, "short": 3696}[timing]
            flags += ["-DWALK_LAKE_FAST", f"-Pwalk_lake_device_replay.FLYBY_WALK={walk}"]
            if timing == "short":
                flags.append("-DWALK_LAKE_SHORT_SPLIT")
    if turnout:
        flags.append("-DWALK_LAKE_TURNOUT")
    if strips:
        flags.append('-DWALK_LAKE_STRIPS')
    if full:
        station_rom(path / "walk_lake_station.hex")
    else:
        flags.append("-DWALK_LAKE_DESCRIPTOR_ONLY")
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            *flags,
            "-s",
            "walk_lake_device_replay",
            "-o",
            "device.vvp",
            *sorted((ROOT / "rtl").glob("walk_lake*.sv")),
            ROOT / "tests/walk_lake_device_replay.sv",
        ],
        cwd=path,
        check=True,
        timeout=120,
    )
    subprocess.run(["vvp", "-N", "device.vvp"], cwd=path, check=True, timeout=1200 if cultivation else 600)


@unittest.skipUnless(
    HAVE and which("iverilog") and which("vvp"), "walking dependencies and Icarus"
)
class DeviceReplay(unittest.TestCase):
    def check(self, label, actual, expected):
        self.assertEqual(actual, expected, label)

    def replay(self, seed, *, full, y):
        from php.walk_lake_emission import verify

        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            sim, pins, r = stimulus(path, seed)
            self.assertEqual(bool(sim.ch.readers), y)
            self.assertEqual((r["terminal_tick"], r["ticks"]), (4368, 5025))
            run_device(path, full)
            audit = verify(
                path / "plans.txt", sim.record(), 7, r["terminal_tick"], full=full
            )
            self.assertEqual(audit["rows"], 4368)
            self.assertEqual(audit["joins"], 2)
            self.assertEqual(audit["T"], 8)
            self.assertEqual(audit.get("MY", 0), 16 if y else 0)
            if full:
                self.assertEqual(audit["words"], 93_929_472)
            with (path / "comparisons.txt").open() as log:
                self.assertEqual(pins.verify(self, log)["checked_hits"], r["hits"])
            expected = []
            before, prepare, basis, parity, when = sim.decisions
            for step, req, issue, decision in zip(
                sim.steps,
                sim.requests,
                sim.issues,
                (before, prepare, parity, when),
                strict=True,
            ):
                if decision is parity:
                    expected.append(
                        f"basis {basis['t']} {basis['value']} {basis['correction']}"
                    )
                    expected.append(f"samples {parity['raw']}")
                if decision is when:
                    expected.append(f"probe {req['mid']} {req['known']}")
                # WHEN updates known_frame on issue without writing a meter.
                value = decision["value"] if decision is not when else 0
                expected.append(
                    f"commit {req['stop']} {issue['block']} {value} "
                    f"{decision.get('correction', 0)} {step['packets'][1][1]} "
                    f"{req['mid']} {req['data'][1]} {req['known']}"
                )
            expected.append(
                f"release {1 + int(y)} {r['mid']} {sim.data[1] ^ sim.known_frame}"
            )
            self.assertEqual((path / "results.txt").read_text().splitlines(), expected)
            return sim, pins

    def test_cultivation_device(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            sim, pins, r = stimulus(path, 1, flyby=(8, 9), cultivation=True)
            run_device(path, True, flyby=True, timing="fast", cultivation=True)
            with (path / "comparisons.txt").open() as log:
                self.assertEqual(pins.verify(self, log)["checked_hits"], r["hits"])
            self.assertEqual((path / "results.txt").read_text().splitlines()[-1],
                             f"release {len(sim.ch.readers)} {r['mid']} {sim.data[1] ^ sim.known_frame}")

    def test_flyby_device(self):
        # The raw path must keep the aperture closed. Run the full emitter
        # with station waits and held plans, then check the observations.
        from php.walk_lake_emission import verify

        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            sim, pins, result = stimulus(path, 29, flyby=(8, 9))
            run_device(path, True, flyby=True)
            audit = verify(path / "plans.txt", sim.record(), 7, result["terminal_tick"], full=False)
            self.assertEqual(audit["rows"], 4368)
            with (path / "comparisons.txt").open() as log:
                self.assertEqual(pins.verify(self, log)["checked_hits"], result["hits"])
            self.assertEqual((path / "results.txt").read_text().splitlines()[-1],
                f"release 2 {result['mid']} {sim.data[1] ^ sim.known_frame}")

    def test_turnout_device(self):
        # The raw path must keep both loops empty. Run the full emitter
        # with station waits and held plans, then check the observations.
        from php.walk_lake_emission import verify

        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            sim, pins, result = stimulus(path, 29, turnout=(8, 9))
            run_device(path, True, turnout=True)
            audit = verify(path / "plans.txt", sim.record(), 7, result["terminal_tick"], full=False)
            self.assertEqual(audit["rows"], 4368)
            with (path / "comparisons.txt").open() as log:
                self.assertEqual(pins.verify(self, log)["checked_hits"], result["hits"])
            self.assertEqual((path / "results.txt").read_text().splitlines()[-1],
                f"release 2 {result['mid']} {sim.data[1] ^ sim.known_frame}")

    def test_strip_device(self):
        from php.walk_lake_strips import Strips
        from php.walk_lake_strip_grid import verify
        from tests.test_walk_lake_direct_rtl import report_errors

        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            with report_errors((2, 8)):
                sim, pins, result = stimulus(path, 3, Strips())
            self.assertEqual(result["terminal_tick"], 4280)
            self.assertEqual(len(sim.ch.readers), 1)
            run_device(path, False, strips=True)
            audit = verify(path / "plans.txt", sim.record())
            self.assertEqual(audit["rows"], result["terminal_tick"])
            with (path / "comparisons.txt").open() as log:
                self.assertEqual(pins.verify(self, log)["checked_hits"], result["hits"])
            self.assertEqual((path / "results.txt").read_text().splitlines()[-1],
                f"release 2 {result['mid']} {sim.data[1] ^ sim.known_frame}")

    def test_xy_full_bus(self):
        self.replay(29, full=True, y=True)

    def test_xx_descriptors(self):
        self.replay(2, full=False, y=False)

    def test_nonempty_reader_queue(self):
        # Seed 29's two station windows contain only quiet rows. During the
        # MY wait here, a walking fault is queued behind a late, nonzero
        # reader face. The station also returns a nonzero sign correction.
        from tests.test_walk_lake_direct_rtl import report_errors

        with report_errors((2, 8)):
            sim, pins = self.replay(3, full=False, y=True)
        (shot,) = sim.ch.readers
        self.assertTrue(shot["correct_z"])
        self.assertTrue(set(shot["raw_checks"]) ^ set(shot["correct_checks"]))
        self.assertTrue(
            any(pins.rows.get(shot["t"] + i) for i in range(shot["rounds"]))
        )
