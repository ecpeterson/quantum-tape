"""Adaptive end-to-end circuit-level sampling on the double tape.

A slab sampler produces syndrome and errors in the signed logical
instrument. The decoder sees only the actual detection events, including
stitched interfaces. Even after a wrong S choice the physical trajectory
continues through the selected branch and joint Born readout.
"""

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pymatching

from .walk_circuit import checks
from .walk_faults import _park, augmented, slab
from .walk_lap import name
from .walk_logical import LogicalBatch
from .walk_program import sequence, split_action
from .walk_syndrome import _plan

PARK = ("PARK", False, "")


@dataclass
class Chunk:
    key: tuple
    rows: np.ndarray
    events: np.ndarray
    errors: np.ndarray
    packet: np.ndarray
    sample: object = None


class Machine:
    """Static circuits and per-template streams of independent gate faults."""

    decoder_name = "matching"

    def __init__(self, d, p, idle, seed, raw=False, receiver_rounds=None):
        self.d, self.p, self.idle, self.raw = d, p, idle, raw
        self.receiver_rounds = d if receiver_rounds is None else receiver_rounds
        if self.receiver_rounds < d:
            raise ValueError("receiver must supply d rounds of lookahead")
        self.rng = np.random.default_rng(seed)
        self.samplers = {}
        self.decoders = {}
        self.prefix = {}

    def draw(self, key, rows, incoming):
        if key not in self.samplers:
            c = (
                _park(self.d, self.p, self.idle, self.receiver_rounds)
                if key == PARK
                else slab(self.d, key, self.p, self.idle)
            )
            seed = int(self.rng.integers(2**62))
            if self.raw and key != PARK:
                from .walk_raw import Sampler

                s = Sampler(self.d, key, c, seed)
            else:
                s = c.compile_detector_sampler(seed=seed)
            self.samplers[key] = s
        sampler = self.samplers[key]
        if self.raw and key != PARK:
            data = sampler.sample(incoming[rows])
            return Chunk(key, rows, data.dets, data.errors, data.packet, data)
        ds, obs = sampler.sample(len(rows), separate_observables=True)
        err = np.zeros((len(rows), 14), np.uint8)
        err[:, : obs.shape[1]] = obs
        # Work in a Pauli gauge with known transport signs removed.
        # Only the two-way Z measurement needs fresh randomness for
        # future adaptivity. The final measurement is sampled separately.
        raw = np.zeros_like(err)
        if key[0] == "T" or split_action(key[0])[0] == "S":
            raw[:, 10] = self.rng.integers(2, size=len(rows), dtype=np.uint8)
        return Chunk(key, rows, ds.view(np.uint8), err, raw)

    def make_decoder(self, key, following):
        if (key, following) not in self.decoders:
            circuit = (
                _park(self.d, self.p or 0.0001, self.idle, self.receiver_rounds)
                if key == PARK
                else augmented(self.d, key, following, self.p or 0.0001, self.idle, self.d)
            )
            dem = circuit.detector_error_model(decompose_errors=True)
            self.decoders[key, following] = pymatching.Matching.from_detector_error_model(dem)
        return self.decoders[key, following]

    def geometry(self, key):
        if key not in self.prefix:
            if key == PARK:
                n = len(checks(self.d))
                info = (n, 0, self.d * n)
            else:
                plan = _plan(self.d, *key)
                info = (
                    len(plan.incoming),
                    len(plan.outgoing),
                    sum(len(r.labels) for r in plan.rounds[: self.d]),
                )
            self.prefix[key] = info
        return self.prefix[key]

    def decode(self, key, following, events, out):
        if not self.p and not self.idle:
            if events.any():
                raise ValueError("events in a noiseless trajectory")
            return np.zeros((len(events), 14 + out), np.uint8)
        dec = self.make_decoder(key, following)
        if dec.num_detectors != events.shape[1]:
            raise ValueError("wrong decoder geometry")
        pred = dec.decode_batch(np.ascontiguousarray(events))
        result = np.zeros((len(events), 14 + out), np.uint8)
        result[:, : pred.shape[1]] = pred
        return result

    def decode_rows(self, key, following, events, out, ids):
        """Stateful decoders use stable shot IDs when adaptive batches regroup."""
        return self.decode(key, following, events, out)


def _branches(req, state):
    if req is None:
        return []
    dock, macro = split_action(req.name)
    if dock == "FIX":
        mask = state.need_s
        suffix = "+" + macro if macro else ""
        return [
            (("S" + suffix, False, ""), np.flatnonzero(mask)),
            (("DUMP" + suffix, False, ""), np.flatnonzero(~mask)),
        ]
    if req.name == "EXIT":
        return [
            (("ACCEPT", False, ""), np.flatnonzero(state.checks == 0)),
            (("REJECT", False, ""), np.flatnonzero(state.checks != 0)),
        ]
    if req.name == "PARK":
        return [(PARK, np.flatnonzero(state.checks == 0))]
    return [((req.name, req.source, req.wait_for), np.arange(state.shots))]


def attempt(engine, shots, seed, raw_p=0.0, slack=1, capture=False, requests=None, observe=None):
    """Execute a batch including adaptive S, accept and the output memory."""
    from .walk_program import Lap

    if not 0 <= raw_p <= 1 or slack < 1 or shots < 1:
        raise ValueError("use raw_p in [0,1], at least one shot and a wait lap")
    rng = np.random.default_rng(seed)
    metrics = ("certified", "calls", "hits", "sent", "groups", "escalated")
    baseline = {k: getattr(engine, k, 0) for k in metrics}
    state = LogicalBatch(shots, seed + 1)
    program = sequence("1", slack) if requests is None else requests
    specs = [*program, Lap("PARK", -1), None]
    blank = np.zeros((shots, 0), np.uint8)
    carry = blank
    count_events = np.zeros(shots, np.int64)
    s_used = np.zeros(shots, np.int64)
    raw_faults = np.zeros(shots, np.int64)
    walking = engine.decoder_name in ("walking", "local-walk")
    heads = dict(decisions=0, flags=0, overrides=0, new_errors=0, removed_errors=0)
    trace = []
    parked = None

    def draw(req, previous):
        nonlocal parked
        # At an ordinary seam all live trajectories have the same cut
        # shape, regardless of the branch selected on either side.
        sector = blank
        if engine.raw and previous and req is not None and req.name != "PARK":
            size = previous[0].sample.outgoing.shape[1]
            sector = np.zeros((shots, size), np.uint8)
            for c in previous:
                sector[c.rows] = c.sample.outgoing
        parts = [engine.draw(k, r, sector) for k, r in _branches(req, state) if len(r)]
        if capture and engine.raw and req is not None and req.name == "PARK" and parts:
            # A stationary receiver measures the same stabilizers each
            # round. Its first d differences integrate to the physical
            # readouts. The perfect closing syndrome is scoring-only.
            (recv,) = parts
            if recv.rows[0] == 0:
                prev = next(q for q in previous if q.rows[0] == 0)
                n = engine.d**2 - 1
                steps = recv.events[0, : engine.d * n].reshape(engine.d, n)
                reports = np.bitwise_xor.accumulate(steps, axis=0) ^ prev.sample.outgoing[0]
                parked = np.packbits(reports, bitorder="little").tobytes().hex()
        return parts

    current = draw(specs[0], [])
    for lap, (req, next_req) in enumerate(zip(specs, specs[1:]), 1):
        early = None
        if req.name == "T" and req.source:
            # The following slab cannot be sampled before we choose the
            # seam. The first d rows already crossed the previous join.
            if (engine.decoder_name != "hierarchy" or next_req is None
                    or split_action(next_req.name)[0] != "FIX" or carry.any()):
                raise ValueError("T+Y needs a continuous hierarchy and immediate FIX")
            (c,) = current
            early = engine.early_t(c.events, c.rows)
            state.need_s[c.rows] = (state.x[c.rows] >> 4) ^ c.packet[:, 10] ^ early
        following = draw(next_req, current)
        predicted, truth, raw = [np.zeros((shots, 14), np.uint8) for _ in range(3)]
        outgoing = max((engine.geometry(c.key)[1] for c in current), default=0)
        next_carry = np.zeros((shots, outgoing), np.uint8)
        templates = np.full(shots, "-", dtype=object)
        for c in current:
            rows = c.rows
            ni, no, _ = engine.geometry(c.key)
            n = c.events.shape[1] - no
            templates[rows] = name(*c.key)
            count_events[rows] += c.events[:, :n].sum(axis=1, dtype=np.int64)
            # carry represents earlier predicted endpoints, never the
            # unobservable physical cut syndrome.
            c.events[:, :ni] ^= carry[rows].astype(bool)
            raw[rows] = c.packet
            truth[rows] = c.errors
            if not no:
                predicted[rows] = engine.decode_rows(c.key, None, c.events, 0, rows)
                continue
            total = 0
            for f in following:
                ids, i, j = np.intersect1d(rows, f.rows, assume_unique=True, return_indices=True)
                if not len(ids):
                    continue
                total += len(ids)
                future_in, _, more = engine.geometry(f.key)
                if future_in != no:
                    raise ValueError("broken interface")
                # XOR away the auxiliary MPP. All subsequent use of
                # this join sees the same physical syndrome.
                f.events[j, :no] ^= c.events[i, n:]
                events = np.concatenate([c.events[i, :n], f.events[j, :more]], axis=1)
                correction = engine.decode_rows(c.key, f.key, events, no, ids)
                predicted[ids] = correction[:, :14]
                next_carry[ids] = correction[:, 14:][:, ::-1]
            if total != len(rows):
                raise ValueError("missing downstream results")
        carry = next_carry
        op = name(req.name, req.source, req.wait_for)
        z = None
        if early is not None and not np.array_equal(early, predicted[current[0].rows, 10]):
            raise ValueError("T sign changed after dispatch")
        if op in ("T", "T+Y"):
            z = (rng.random(shots) < raw_p).astype(np.uint8)
            raw_faults += z
            if walking:
                changed = predicted[:, 10] != engine.graph_a
                heads["decisions"] += shots
                heads["flags"] += int(engine.flags.sum())
                heads["overrides"] += int(changed.sum())
                heads["new_errors"] += int((changed & (truth[:, 10] == engine.graph_a)).sum())
                heads["removed_errors"] += int((changed & (truth[:, 10] != engine.graph_a)).sum())
        if split_action(op)[0] == "FIX":
            s_used += state.need_s
        if op == "CHECK":
            raw[:, 10:] = 0
        if op == "EXIT" and engine.raw:
            discarded = state.discard_x()
            for c in current:
                if c.key[0] == "REJECT":
                    vals = discarded[c.rows] ^ truth[c.rows, 10:11]
                    engine.samplers[c.key].fix_readouts(c.sample, vals)
                    raw[c.rows, 10:11] = vals
        physical = raw ^ truth
        decoded = raw ^ predicted
        state.apply(op, physical, decoded, raw_z=z)
        if op == "CHECK":
            raw[:, 10:] = physical[:, 10:] ^ truth[:, 10:]
            if engine.raw:
                (c,) = current
                engine.samplers[c.key].fix_readouts(c.sample, raw[:, 10:])
        if observe is not None:
            # Post-action instrumentation only. Physical labels and hidden
            # frames are never arguments to the decoder.
            observe(lap, op, raw, predicted, truth, state)
        if capture:
            c = next((c for c in current if 0 in c.rows), None)
            if c is not None:
                item = dict(
                    lap=lap,
                    template=str(templates[0]),
                    raw=raw[0].tolist(),
                    decoded=decoded[0].tolist(),
                    x=int(state.x[0]),
                    z=int(state.z[0]),
                    checks=int(state.checks[0]),
                    need_s=bool(state.need_s[0]),
                    events=int(count_events[0]),
                )
                if walking and op == "T":
                    item["head"] = dict(
                        correction=int(engine.early[0]),
                        flag=int(engine.flags[0]),
                        graph=int(engine.graph_a[0]),
                    )
                if c.sample is not None:
                    item["packed"] = (
                        np.packbits(c.sample.records[0], bitorder="little").tobytes().hex()
                    )
                elif c.key == PARK and parked is not None:
                    item["packed"] = parked
                trace.append(item)
        current = following

    ok = state.checks == 0
    f = state.fidelity[ok]
    bad = state.wrong_s > 0
    result = dict(
        d=engine.d,
        decoder=engine.decoder_name,
        p=engine.p,
        idle=engine.idle,
        raw_p=raw_p,
        shots=shots,
        seed=seed,
        slack=slack,
        raw_records=engine.raw,
        raw_faults=int(raw_faults.sum()),
        events=int(count_events.sum()),
        used_s=int(s_used.sum()),
        wrong_s=int(state.wrong_s.sum()),
        shots_wrong_s=int(bad.sum()),
        accepted_after_wrong_s=int((ok & bad).sum()),
        accepted=len(f),
        perfect=int((f == 1).sum()),
        orthogonal=int((f == 0).sum()),
        infidelity=float(1 - f.mean()) if len(f) else None,
        acceptance=float(ok.mean()),
    )
    if capture:
        result["first"] = dict(
            trace=trace, accepted=bool(ok[0]), fidelity=float(state.fidelity[0]) if ok[0] else None
        )
    if requests is not None:
        result.update(laps=len(specs) - 2, slack=None)
    if engine.receiver_rounds != engine.d:
        result["receiver_rounds"] = engine.receiver_rounds
    if hasattr(engine, "resources"):
        result["resources"] = engine.resources()
    if walking:
        result["head"] = heads
    if engine.decoder_name in ("guarded", "components", "walking"):
        counters = [getattr(engine, k) - baseline[k] for k in metrics]
        result.update(
            zip(
                (
                    "certified_laps",
                    "decoder_laps",
                    "window_hits",
                    "sent_hits",
                    "nonempty_groups",
                    "sent_groups",
                ),
                counters,
            )
        )
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("-d", type=int, choices=(3, 5, 7), default=3)
    p.add_argument("--shots", type=int, default=100)
    p.add_argument("--seed", type=int, default=420)
    p.add_argument("--p", type=float, default=0.0001)
    p.add_argument("--raw-p", type=float, default=0.001)
    p.add_argument("--idle", type=float)
    p.add_argument("--slack", type=int, default=1)
    p.add_argument("--overlap", action="store_true", help="share each intermediate correction with NARROW")
    p.add_argument(
        "--decoder",
        choices=(
            "matching",
            "graph",
            "guarded",
            "components",
            "walking",
            "offers",
            "local-walk",
            "dual",
            "reconsider",
            "hierarchy",
        ),
        default="matching",
    )
    p.add_argument("--check-guard", action="store_true")
    p.add_argument(
        "--six", action="store_true", help="solve isolated groups up to six hits exactly"
    )
    p.add_argument("--bounded", action="store_true", help="bound reconsider edge costs to 160..212")
    p.add_argument("--raw", action="store_true", help="also sample full physical readouts")
    p.add_argument("--save", type=Path)
    a = p.parse_args()
    if (a.six or a.bounded) and a.decoder != "reconsider":
        p.error("--six and --bounded require --decoder reconsider")
    from .walk_graph import (
        ComponentMachine,
        GraphMachine,
        GuardedMachine,
        WalkingMachine,
    )
    from .walk_offers import LocalMachine, LocalWalkingMachine

    cls = dict(
        graph=GraphMachine,
        guarded=GuardedMachine,
        components=ComponentMachine,
        matching=Machine,
        walking=WalkingMachine,
        offers=LocalMachine,
    ).get(a.decoder)
    if a.decoder == "local-walk":
        cls = LocalWalkingMachine
    if a.decoder == "dual":
        from .walk_dual import DualMachine

        cls = DualMachine
    if a.decoder == "hierarchy":
        from .walk_hierarchy_factory import FactoryHierarchy

        if a.d < 5:
            p.error("the spatial hierarchy needs -d 5 or -d 7")
        cls = FactoryHierarchy
    settings = {}
    if a.decoder == "reconsider":
        from .walk_reconsider import Reconsider

        cls = Reconsider
        settings.update(six=a.six, weighted="bounded" if a.bounded else True)
    engine = cls(a.d, a.p, a.p / 10 if a.idle is None else a.idle, a.seed, a.raw, **settings)
    if a.check_guard:
        engine.check = True
    requests = sequence(slack=a.slack, macro="NARROW", overlap=True) if a.overlap else None
    r = attempt(engine, a.shots, a.seed, a.raw_p, a.slack, a.save is not None, requests=requests)
    if a.overlap:
        r.update(slack=a.slack, macro="NARROW", overlap=True)
    if a.save:
        a.save.parent.mkdir(exist_ok=True, parents=True)
        a.save.write_text(json.dumps(r, indent=2) + "\n")
    print(json.dumps({k: v for k, v in r.items() if k != "first"}))


if __name__ == "__main__":
    main()
