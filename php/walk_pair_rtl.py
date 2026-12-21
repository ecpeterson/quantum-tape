"""Closed-loop two-ring RTL co-simulation on circuit-level fault samples.

The quantum host supplies raw observations. At every adaptive boundary we run
the decoder on the available prefix and use the controller output to select
the next circuit. Only the measurement simulator and scorer see Pauli truth.
"""

from dataclasses import replace
import argparse
import json
from pathlib import Path

import numpy as np
import stim

from .walk_pair import Run, Attempt, _draw, _draws, _selector_end, _xor, seam, read_check, transport
from .walk_pair_graph import field
from .walk_factory_theory import mass, signature
from .walk_pair_parts import part
from .walk_teleport_factory import _schedule

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
BUILD = ROOT / "build" / "pair" / "rtl"


def require(ok, *context):
    if not ok:
        raise ValueError(context)


def factory_observation(job, truth, heads, coin):
    """Sample the *raw* CHECK word with no decoder prediction.

    The fair reported T parities are already observed. XOR their difference
    from the installed bits into the T direction fields before contracting the
    noisy Clifford+T instrument. The decoder will reinterpret the four reads.
    """
    packets = job.packets(truth)
    for i in range(15):
        packets[2 + 2 * i] ^= ((heads ^ job.branches) >> i & 1) << 10
    return read_check(packets, job.branches, coin)


def corrected_coin(job, delta, measured):
    """Select an equivalent variate in the corrected outcome's CDF interval.

    Used only for the original score/late-decision cross-check, after the
    controller has chosen release or retirement. All masses are dyadic.
    """
    sig = signature(job.packets(delta), job.branches)
    base = 0.0
    for v in range(measured + 1):
        prob = float(mass(replace(sig, z=sig.z ^ (v << 1)), job.branches)[0])
        if v == measured:
            require(prob > 0, "impossible CHECK outcome", measured)
            return base + prob / 2
        base += prob
    raise ValueError("bad CHECK")


class Experiment(Run):
    """Use the existing circuit and state-vector model as a quantum peripheral.

    With no fixture, sample the raw head bits first, independently of decoder
    output. A fixture instead fixes the five original branch-conditioned draws
    and supplies their raw observations for deterministic equivalence testing.
    """

    def __init__(
        self,
        d,
        p,
        seed,
        *,
        policy="pairs",
        fault=None,
        rtl=True,
        fixture=None,
        limit=3,
        program=None,
        reference_tape=None,
    ):
        super().__init__(d, p, seed, policy=policy, fault=fault, fast=True)
        if not 1 <= limit <= 3:
            raise ValueError("256 packet owners allow one to three full attempts")
        self.rtl = rtl
        if rtl:
            from .walk_pair_cosim import HardwareTape
            from .walk_pair_program import DEFAULT

            if reference_tape is None and program not in (None, DEFAULT):
                raise ValueError("use walk_pair_online.Coupled for programmable RTL")
            self.tape = (reference_tape or HardwareTape)(d, policy=policy)
        if program is not None and fixture is not None:
            raise ValueError("matched noise fixtures use the reference schedule")
        self.program = program
        self.machine = program.machine() if program is not None else None
        self.fixture = fixture
        self.limit = limit
        self.upstream = []
        self.decisions = []
        self.cuts = []
        self.dock_raw = None
        self.beats = []

    def control(self, result, stage, through, raw=None):
        from .walk_pair_control import drive, transactions

        # Freeze each retired prefix. The station simulation consumes only
        # the new beats at this cut, with the remaining fields still unknown.
        current = transactions(self, result.word, stage=stage, upstream=self.upstream, raw=raw)
        require(
            current[: len(self.beats)] == self.beats,
            "late change to a retired controller beat",
            through,
        )
        delta = current[len(self.beats) :]
        self.beats = current
        self.tape.log[-1]["beats"] = [[b.index, b.packet, b.compute, b.raw, b.zz] for b in delta]
        out = drive(
            self, result.word, stage=stage, limit=self.limit, upstream=self.upstream, raw=raw
        )
        self.tape.log[-1].update(controller=out["cycles"], stage=stage, through=through)
        return out

    def attempt(self):
        d, p, rng, L = self.d, self.p, self.rng, self.lap
        n = len(self.attempts)
        start = 35 * n * L
        bits = rng.getrandbits(15)
        if self.fixture is not None:
            # Preserve the original per-template Stim sampling order. The
            # pre-sampled vector is a test fixture; fail on any divergence.
            expected = list(_schedule(bits))
            draws = _draws(d, p, rng, expected[:34])
            registers = _draws(d, p, rng, ["WAIT"] * 34 + ["WAIT" if n else "CX"])
            heads, raw_check = self.fixture[n]
        else:
            heads, raw_check = bits, 0
        job = Attempt([], 0, rng.random(), [], start)
        self.attempts.append(job)
        self.upstream.append((0, 0))
        head = None
        for i in range(34):
            t = start + i * L
            run_cx = self.machine is not None and self.machine.step(i, head=head)[1]
            gate = "CX" if run_cx else "WAIT"
            name = list(_schedule(job.branches))[i]
            if self.fixture is not None:
                require(name == expected[i], "branch diverged from fixture", n, i, name)
                f, c = draws[i], registers[i]
            else:
                (f,) = _draw(d, p, name, rng.getrandbits(62))
                (c,) = _draw(d, p, gate, rng.getrandbits(62))
            job.names.append(name)
            job.indices.append(self.tape.add(part(d, name), t, f))
            self.segments.append((self.tape.add(part(d, gate), t, c, True), gate))
            if name != "T+Y":
                continue
            k = i // 2 - 1
            cut = t + d + 2 + self.tape.delays[-1]
            require(cut < t + L, "late T decision", k)
            decoded = self.tape.solve(through=cut)
            live = (1 << (k + 1)) - 1
            self.upstream[n] = (heads & live, 0)
            if self.rtl:
                answer = self.control(decoded, k, cut)["attempts"][-1]
                installed = answer["branches"]
            # Check only after taking the hardware output. The oracle is also
            # used in stand-alone software runs to find interesting seeds.
            packets = job.packets(decoded.word)
            expected_heads = (
                heads ^ signature(packets + [0] * (35 - len(packets)), job.branches).selector
            ) & live
            if self.rtl:
                require(installed == expected_heads, "head", n, k, installed, expected_heads)
                job.branches = installed
            else:
                job.branches = expected_heads
            head = (job.branches >> k) & 1
            self.cuts.append((job, i, decoded.word))
            self.decisions.append(
                dict(
                    t=cut, kind="head", slot=k, raw=(heads >> k) & 1, value=(job.branches >> k) & 1
                )
            )
        t = start + 34 * L
        solution = self.tape.solve(through=t - 1)
        if self.fixture is None:
            raw_check = factory_observation(job, self.tape.faults, heads, job.coin)
        self.upstream[n] = (heads, raw_check)
        if self.rtl:
            status = self.control(solution, "check", t - 1)["attempts"][-1]
            check, release = status["syndrome"], status["accepted"]
            require(status["branches"] == job.branches, "attempt", n, status)
            require(status["retry"] == (not release and n + 1 < self.limit), "retry", n, status)
        else:
            check = raw_check ^ (signature(job.packets(solution.word), job.branches).z >> 1)
            release = check == 0
        if self.machine is None:
            run_cx = n == 0
            if self.rtl:
                require(status["cx"] == run_cx, "wrong reference CX", status)
        else:
            _, run_cx, _ = self.machine.step(34, head=head, checks=check)
            if release:
                _, self.invert_s, _ = self.machine.step(35, head=head, checks=check)
        delta = solution.word ^ self.tape.faults
        if self.fixture is None:
            job.coin = corrected_coin(job, delta, check)
        job.check(delta)
        require(job.syndrome == check and job.accepted == release, "CHECK", job.syndrome, check)
        job.accepted = release
        self.cuts.append((job, 33, solution.word))
        self.decisions.append(
            dict(t=t - 1, kind="check", raw=raw_check, value=check, cx=run_cx, release=release)
        )
        last = "PORT" if release else "REJECT"
        gate = "CX" if run_cx else "WAIT"
        job.names.append(last)
        (draw,) = _draw(d, p, last, rng.getrandbits(62))
        if self.fault and release:
            draw = _xor(draw, *seam(d, self.fault))
        self.port = self.tape.add(part(d, last), t, draw)
        if self.fixture is not None:
            c = registers[-1]
        else:
            (c,) = _draw(d, p, gate, rng.getrandbits(62))
        self.segments.append((self.tape.add(part(d, gate), t, c, True), gate))
        return job

    def choose_dock(self, raw, early):
        self.dock_raw = raw
        cut = self.tape.blocks[self.tail].start + _selector_end(self.d) + self.tape.delays[-1]
        if self.rtl:
            j = self.control(early, "select", cut, raw)["decision"]
            require(j == super().choose_dock(raw, early), "S decision", j)
        else:
            j = super().choose_dock(raw, early)
        self.decisions.append(dict(t=cut, kind="dock", raw=raw, value=j))
        return j

    def verify(self, final):
        for job, i, prefix in self.cuts:
            diff = job.packets(prefix ^ final)
            require(not any(diff[:i]) and (i == 33 or not diff[i] & 1024), "late change", i)
        return len(self.cuts)

    def run(self, *, record=True):
        result = super().execute(limit=self.limit, record=record, verify=True)
        if not self.rtl:
            return result
        if result["exhausted"]:
            solved = self.tape.solve()
            out = self.control(solved, "final", None)
            require(
                out["exhausted"]
                and out["cx_count"] == result["cx_count"]
                and out["decision"] is None,
                "incorrect exhaustion",
            )
            result.update(
                checked=self.verify(solved.word),
                rtl=dict(
                    events=self.decisions, passes=self.tape.log, controller=out, limit=self.limit
                ),
            )
            return result
        solved = self.tape.final
        out = self.control(solved, "final", None, self.dock_raw)
        require(
            out["decision"] == result["decision"] and out["cx_count"] == result["cx_count"],
            "wrong final control",
            out,
        )
        for job, attempt in zip(self.attempts, out["attempts"], strict=True):
            require(
                (job.branches, job.syndrome) == (attempt["branches"], attempt["syndrome"]),
                "wrong replay",
            )
        from .walk_pair_instrument import joined, kraus

        word = solved.word

        def signs(w):
            a = self.attempts[-1]
            return joined(
                signature(a.packets(w), a.branches),
                transport(self.segments, w),
                field(w, self.port),
                field(w, self.tail),
                out["decision"],
            )

        require(out["frame"] == signs(word).output, "wrong final frame", out)
        if not result["pending"]:
            # Residual in the joined convention includes the factory Z
            # discrepancy, which score() keeps in the resource vector.
            residual = signs(self.tape.faults).output ^ out["frame"]
            z = self.attempts[-1].state(self.tape.faults ^ word).z
            require(residual == result["residual"] ^ z * 544, "wrong scored frame")
            # Contract the whole five-qubit operation with the returned
            # register value. Keep the earlier score as a differential check.
            delta = signs(self.tape.faults ^ word)
            require(
                delta.selector == result["truth"] ^ out["decision"] ^ self.invert_s
                and not delta.checks,
                "wrong branch signs",
            )
            # Work in the input basis immediately before the last outward CX.
            # If the programmed prefix contains an even number of CXs,
            # the ideal and actual maps have the same extra permutation
            # on their inputs, which cancels in the trace overlap.
            nominal = 544 if self.invert_s and out["decision"] else 0
            channel = replace(
                delta, selector=delta.selector ^ self.invert_s, output=residual ^ nominal
            )
            op = kraus(channel, self.attempts[-1].branches, out["decision"])
            angle = (-1 if self.invert_s else 1) * np.pi / 4
            target = np.array([np.exp(1j * angle * ((i ^ (i >> 4)) & 1)) for i in range(32)])
            f = float(abs(np.vdot(target, np.diag(op))) ** 2 / (32 * np.vdot(op, op).real))
            require(abs(result["fidelity"] - f) < 1e-12, "wrong scored operation")
            out["fidelity"] = min(1.0, f)
        result.update(
            rtl=dict(
                events=self.decisions,
                passes=self.tape.log,
                mode="matched" if self.fixture is not None else "live",
                limit=self.limit,
                filter=self.tape.policy,
                controller=out,
            )
        )
        return result


def record(key):
    from .walk_pair_control import observations
    from .walk_pair_cosim import canonical

    if key == "live":
        from .walk_pair_online import Coupled

        description = dict(
            id=key,
            title="Live RTL · retry",
            focus=34 * 112,
            note="The controller chooses each noisy continuation. The first CHECK retires F0 and the replacement goes through the S dock.",
        )
        hw = Coupled(7, 2e-4, 4024, full_audit=True)
        baseline = Experiment(7, 2e-4, 4024, rtl=False).run()
    else:
        # Generate quantum inputs independently. Only meter taps survive
        # into the RTL run. No claims from the reference enter any stage.
        records = json.loads((DOCS / "walk-pair-traces.json").read_text())["runs"]
        baseline = next(row for row in records if row["id"] == key)
        description = {k: baseline[k] for k in ("id", "title", "focus", "note")}
        args = baseline["d"], baseline["p"], baseline["seed"]
        kwargs = dict(
            policy="pairs" if key == "repair" else "guard", fault="YY" if key == "seam" else None
        )
        source = Run(*args, **kwargs, fast=True)
        source.execute()
        taps = observations(source, source.tape.solve().word)
        hw = Experiment(*args, **kwargs, fixture=taps)
    actual = hw.run()
    for attr in (
        "hits",
        "checked",
        "attempts",
        "raw",
        "ready",
        "decision",
        "fidelity",
        "residual",
        "pending",
        "cx_count",
        "laps",
    ):
        require(actual[attr] == baseline[attr], key, "mismatch", attr)
    require(canonical(actual) == canonical(baseline), key, "commit mismatch")
    if key == "live":
        save(BUILD / "live-online.json", hw.trace)
    actual.update(description)
    save(
        BUILD / f"{key}-raw.json",
        [(b << 20) + i + 1 for b, block in enumerate(hw.tape.blocks) for i in block.hits],
    )
    return actual


def save(name, data):
    name.parent.mkdir(parents=True, exist_ok=True)
    tmp = name.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, allow_nan=False, separators=(",", ":")) + "\n")
    tmp.replace(name)


KEYS = ("live", "seam", "retry", "noise", "memory", "repair")


def publish():
    from .walk_pair_machine import integrated
    from .walk_pair_stream import attach

    records = []
    for key in KEYS:
        row = json.loads((BUILD / f"{key}.json").read_text())
        reports = json.loads((BUILD / f"{key}-raw.json").read_text())
        row["rtl"].update(integrated(row, reports))
        attach(
            row,
            json.loads((BUILD / "live-online.json").read_text())
            if row["rtl"].get("streamFeedback")
            else None,
        )
        records.append(row)
    save(DOCS / "walk-pair-rtl.json", dict(stim=stim.__version__, runs=records))
    print(DOCS / "walk-pair-rtl.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--only", choices=KEYS, nargs="+", help="Write selected records in build/pair/rtl"
    )
    parser.add_argument(
        "--publish", action="store_true", help="Assemble previously generated records"
    )
    args = parser.parse_args()
    if not args.publish:
        for key in args.only or KEYS:
            print("Starting", key, flush=True)
            row = record(key)
            print(key, row["laps"], row["hit_count"], row["stages"], row["fidelity"], flush=True)
            save(BUILD / f"{key}.json", row)
    if not args.only:
        publish()
