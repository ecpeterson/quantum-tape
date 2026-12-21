"""Causal matching trial for *classical readout flips* across live factory laps.

The quantum operations, projective measurements and feedback hardware
are ideal. An independently flipped reported bit changes all parities
using that record. End a trajectory on its first divergent branch so
that the replay never uses a counterfactual future. This is a bounded
history reference with unrestricted matching hardware.
"""
from functools import lru_cache

import numpy as np
import pymatching
from scipy.sparse import csc_matrix

from .walk_bus import verify_record
from .walk_factory import Controller
from .walk_lap import compile_lap
from .walk_syndrome import _plan


def _sparse(rows, n):
    lengths = np.fromiter(map(len, rows), dtype=np.int32)
    i = np.repeat(np.arange(len(rows)), lengths)
    j = np.fromiter((m for row in rows for m in row), dtype=np.int32)
    result = csc_matrix((np.ones(len(i), np.uint8), (i, j)), shape=(len(rows), n))
    result.data &= 1
    result.eliminate_zeros()
    return result


def _rows(group):
    return [[group.oldest+int(k) for k in row if k < group.stop-group.oldest]
            for row in group.terms]


def _key(lap):
    return lap['op'], lap['source'], lap['wait_for']


class MatchWindow:
    """One committed lap and a prefix of the next, in physical record order."""

    def __init__(self, d, current, following, lookahead):
        code = compile_lap(d, *current)
        plan = _plan(d, *current)
        self.n = code.circuit.num_measurements
        self.keys = list(code.signs)
        self.incoming = len(plan.incoming)
        self.outgoing = len(plan.outgoing)
        rows, constants = [], []
        for g in plan.rounds:
            rows.extend(_rows(g)[:len(g.labels)])
            constants.extend(g.expected[:len(g.labels)])
        last = plan.rounds[-1]
        carry = _rows(last)[len(last.labels):]
        if len(carry) != self.outgoing:
            raise ValueError("bad outgoing check count")
        more = 0
        if following == ("PARK", False, ""):
            # Repeated measurements of the same checks during handoff.
            # Their ideal values come from the physical output sector.
            n = self.outgoing
            if not n or current[0] != "ACCEPT":
                raise ValueError("only park a released output")
            for t in range(lookahead):
                for j in range(n):
                    m = self.n + t*n + j
                    rows.append((carry[j] if not t else [m-n]) + [m])
                    constants.append(0)
            more = n*lookahead
        elif following is not None:
            future = _plan(d, *following)
            if plan.outgoing != future.incoming:
                raise ValueError("nonmatching interface")
            for t, group in enumerate(future.rounds[:lookahead]):
                for j, ms in enumerate(_rows(group)[:len(group.labels)]):
                    past = carry[j] if t == 0 and j < self.outgoing else []
                    rows.append(past + [self.n+k for k in ms])
                constants.extend(group.expected[:len(group.labels)])
                more = group.stop
        self.more = more
        self.expected = np.array(constants, dtype=np.uint8)
        self.h = _sparse(rows, self.n+more)
        self.f = _sparse(list(code.signs.values()) + carry, self.n+more)
        if np.any(np.diff(self.h.indptr) > 2):
            raise ValueError("a readout fault has more than two endpoints")
        # All locations have the same probability. A parallel-edge tie
        # is broken in circuit order, with no information about the faults.
        self.matcher = pymatching.Matching.from_check_matrix(
            self.h, faults_matrix=self.f, weights=1.0,
            merge_strategy='smallest-weight')

    def decode(self, bits, carry):
        """Return corrected sign words, outgoing check signs and rejection mask."""
        if bits.ndim != 2 or bits.shape[1] != self.n+self.more:
            raise ValueError("supply exactly one lap and the selected lookahead")
        if carry.shape != (len(bits), self.incoming):
            raise ValueError("incomplete incoming frame")
        events = (self.h @ bits.T).T & 1
        events ^= self.expected
        events[:, :self.incoming] ^= carry
        invalid = np.zeros(len(bits), dtype=bool)
        try:
            prediction = self.matcher.decode_batch(np.ascontiguousarray(events))
        except ValueError:
            # An incorrect old commitment can make a closed component odd.
            # Count the affected trajectories as failures.
            prediction = np.zeros((len(bits), self.f.shape[0]), np.uint8)
            for i, v in enumerate(events):
                try:
                    prediction[i] = self.matcher.decode(v)
                except ValueError:
                    invalid[i] = True
        raw = (self.f @ bits.T).T & 1
        corrected = raw ^ prediction
        return corrected[:, :len(self.keys)], corrected[:, len(self.keys):], invalid


@lru_cache(maxsize=48)
def window(d, current, following, lookahead):
    return MatchWindow(d, current, following, lookahead)


def _continuation(d, terminal, k, seed, stationary):
    """Sample k receiver memory rounds, leaving its logical state unread.

    The statistics of ideal memory checks depend only on the incoming
    physical stabilizer signs. Reconstruct that sector from the ideal
    reference record and sample a Clifford representative inside it.
    The receiver reports get the same noise as all other measurements.
    """
    import stim
    from .walk_circuit import checks, step
    from .walk_program import SLOTS

    last = _plan(d, *_key(terminal))
    g = last.rounds[-1]
    raw = np.unpackbits(np.frombuffer(bytes.fromhex(terminal['packed']), dtype=np.uint8),
                        bitorder='little')
    signs = [sum(int(raw[m]) for m in row) % 2 for row in _rows(g)[len(g.labels):]]
    if stationary:
        # Order receiver reports by check center. In the stationary
        # cycle each measurement contracts and expands one identical
        # stabilizer. It does not update either logical representative.
        a = step(d, stationary=True)
        direct = {q: {q} for q in last.outgoing}
        if (a.contract != direct or a.expand != direct or any(a.observable.values())):
            raise ValueError("expected direct stationary checks on D0")
        bits = np.packbits(signs*k, bitorder='little')
        return dict(op="PARK", source=False, wait_for="", packed=bits.tobytes().hex())
    generators = []
    patch = checks(d)
    for q, sign in zip(last.outgoing, signs, strict=True):
        b, support = patch[q]
        h = stim.PauliString(0)
        for x, y in support:
            i = y*SLOTS*(d+1)+x//2
            if len(h) <= i:
                h += stim.PauliString(i+1-len(h))
            h[i] = b
        generators.append(-h if sign else h)
    sim = stim.TableauSimulator(seed=seed)
    sim.set_state_from_stabilizers(generators, allow_underconstrained=True)
    c = compile_lap(d, "WAIT", False, "CHECK").circuit
    ticks = [i for i, op in enumerate(c) if op.name == "TICK"]
    sim.do(c[:ticks[6*k]])
    bits = np.packbits(sim.current_measurement_record(), bitorder='little')
    return dict(op="WAIT", source=False, wait_for="CHECK", packed=bits.tobytes().hex())


def trial(shot, *, shots=100, p=.001, seed=420, lookahead=None, receiver="open"):
    """Replay a fixed sampled ideal trajectory, adding independent reporting errors.

    With receiver="open" the terminal frame has an open time boundary.
    A "moving" or "parked" receiver supplies k noisy memory rounds at
    handoff. Neither measures a logical observable of the output.
    """
    if shots < 1 or not 0 <= p < .5 or shot['slack'] < 1:
        raise ValueError("use positive shots, p in [0, 1/2) and at least one slack lap")
    d = shot['d']
    if receiver not in ("open", "moving", "parked"):
        raise ValueError("expected an open, moving or parked receiver")
    k = d if lookahead is None else lookahead
    if not 1 <= k <= shot['width']//2-6:
        raise ValueError("lookahead would miss dispatch")
    verify_record(shot)
    rng = np.random.default_rng(seed)
    trace = shot['trace']
    machines = [Controller() for _ in range(shots)]
    live = np.ones(shots, bool)
    stats = dict(shots=shots, p=p, seed=seed, d=d, lookahead=k, receiver=receiver, invalid=0,
                 wrong_s=0, wrong_release=0, wrong_frame=0)
    carry = np.zeros((shots, 0), np.uint8)
    tail = np.zeros((shots, 0), np.uint8)
    def portion(lap, start, stop):
        if start == stop:
            return np.empty((shots, 0), np.uint8)
        rec = np.frombuffer(bytes.fromhex(lap['packed']), dtype=np.uint8)
        bits = np.unpackbits(rec, bitorder='little')[start:stop]
        length = stop-start
        noisy = np.broadcast_to(bits, (shots, length)).copy()
        # Draw the binomial count first, then uniformly place distinct flips.
        n = rng.binomial(noisy.size, p)
        if n:
            noisy.flat[rng.choice(noisy.size, n, replace=False)] ^= 1
        return noisy

    for j, lap in enumerate(trace):
        nxt = trace[j+1] if j+1 < len(trace) else None
        if nxt is None and receiver != "open" and lap['op'] == 'ACCEPT':
            nxt = _continuation(d, lap, k, seed, receiver == "parked")
        w = window(d, _key(lap), _key(nxt) if nxt else None, k)
        rest = portion(lap, tail.shape[1], w.n)
        prefix = portion(nxt, 0, w.more)
        data = np.concatenate((tail, rest, prefix), axis=1)
        tail = prefix  # Use the very same noisy measurements next time.
        signs, carry, invalid = w.decode(data, carry)
        stats['invalid'] += int(np.count_nonzero(invalid & live))
        live &= ~invalid
        for i in np.flatnonzero(live):
            ctl = machines[i]
            ctl.latch(lap['op'], dict(zip(w.keys, signs[i].tolist())))
            if lap['op'] == 'T' and ctl.need_s != lap['branch']:
                stats['wrong_s'] += 1
                live[i] = False
            if lap['op'] == 'CHECK' and bool(ctl.checks) != bool(lap['syndrome']):
                stats['wrong_release'] += 1
                live[i] = False
        carry[~live] = 0
        if not live.any():
            break
    if shot['accepted']:
        wrong = np.array([[ctl.x, ctl.z] != list(shot['frame']) for ctl in machines])
        stats['wrong_frame'] = int(np.count_nonzero(live & wrong))
        # Score the stabilizer sector separately, only after all decisions
        # and frame updates. A discrepancy at the cut may be correctable.
        final = _plan(d, *_key(trace[-1])).rounds[-1]
        reference = np.unpackbits(np.frombuffer(bytes.fromhex(trace[-1]['packed']),
                                                 dtype=np.uint8), bitorder='little')
        checks = [sum(int(reference[m]) for m in row) % 2
                  for row in _rows(final)[len(final.labels):]]
        sector = (carry != checks).any(axis=1)
        stats['wrong_sector'] = int(np.count_nonzero(live & sector))
        stats['full_agree'] = int(np.count_nonzero(live & ~wrong & ~sector))
    stats['agree'] = int(live.sum()) - stats['wrong_frame']
    return stats
