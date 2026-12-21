"""Consume a published Y state at a moving ZZ head, testing S on |+>.

    python -m php.walk_s /tmp/gidney-y.zip -d 3 5 7 --shots 20000

See walk_y.py for the source data, attribution and download command.
A perfect final probe reads the surviving patch. This is a channel test
with unrestricted final matching. It does not ask a decoder for a T branch.
"""
import argparse
from zipfile import ZipFile

import stim

from .walk_circuit import checks, data_sites, logical_sites, step
from .walk_head import head_records, parity_head
from .walk_y import _check_complete, _launch, _operators, _read_pauli, read_archive


def experiment(archive, d, before=2, after=2):
    """B starts in Y, A in X. Probe Y_A conditioned on ZZ, X_B and the source sign."""
    if min(before, after) < 1:
        raise ValueError("walk at least one round on both sides of the head")
    pitch = 2*d+2
    end = before + d + after
    args = dict(before=before, after=after, moving=True)
    pair = parity_head(d, "X", **args)
    xx = head_records(d, "X", **args)
    zz = head_records(d, "Z", **args)
    sites = {i: tuple(map(int, xy)) for i, xy in pair.get_final_qubit_coordinates().items()}

    # Rigidly displace the Y station to the right slot. Ancillas used by
    # the stationary source become ordinary ring hardware after launch.
    prep, bank, previous, source = _launch(archive, d)
    ids = {(x+pitch, y): i for (x, y), i in bank.items()}
    c = stim.Circuit()
    for op in prep:
        if op.name in ("QUBIT_COORDS", "DETECTOR"):
            x, *rest = op.gate_args_copy()
            c.append(op.name, op.targets_copy(), [x+pitch, *rest])
        else:
            c.append(op)
    for q in sites.values():
        if q not in ids:
            ids[q] = len(ids)
            c.append("QUBIT_COORDS", [ids[q]], q)
    prepare_a = len(c)
    c.append("RX", [ids[q] for q in sorted(data_sites(d))])
    offset = c.num_measurements

    def record(ms):
        return [stim.target_rec(m - c.num_measurements) for m in sorted(ms)]

    def join(table, t):
        for q, ms in table.items():
            c.append("DETECTOR", record(ms), [*q, d//2+2+t])

    # Reuse the moving head exactly up to its destructive readouts.
    # Replace the first X-only comparisons on B with a complete interface.
    tick = 0
    m = {}
    for op in pair:
        if op.name == "TICK":
            if tick == 6:
                old = {(x+pitch, y): sign for (x, y), sign in previous.items()}
                first = step(d, 0, offset=pitch)
                join({q: old[q] ^ {m[s] for s in support}
                      for q, support in first.contract.items()}, 0)
            tick += 1
            if tick > 6*end:
                break
            c.append(op)
            m = {}
        elif tick == 0:
            continue
        elif op.name == "DETECTOR":
            x, y, t, _ = op.gate_args_copy()
            if t or x < pitch:
                c.append("DETECTOR", op.targets_copy(), [x, y, d//2+2+t])
        else:
            qs = [sites[a.value] for a in op.targets_copy()]
            if op.name in ("M", "MX"):
                m.update({q: c.num_measurements+j for j, q in enumerate(qs)})
            c.append(op.name, [ids[q] for q in qs])

    def last_signs(dx):
        return {q: {m[s] for s in support}
                for q, support in step(d, end-1, offset=dx).expand.items()}

    def transport(indices):
        # The final measurement suffix of the reference experiment is
        # replaced below. Its prefix and measurement indices are unchanged.
        return {offset+i for i in indices if offset+i < cut}

    cut = c.num_measurements
    # Y_A X_B = i (X_A X_B) Z_A. Both factors have explicit transport
    # frames in the existing X- and Z-basis experiments.
    sign = source ^ transport(xx["xx"]) ^ transport(zz["left"]) ^ transport(zz["zz"])
    c.append("TICK")
    b_sites = sorted(data_sites(d, end, offset=pitch))
    b = {q: cut+i for i, q in enumerate(b_sites)}
    c.append("MX", [ids[q] for q in b_sites])
    sign ^= {b[q] for q in logical_sites(d, "X", end, offset=pitch)}
    # Also test the channel for an open data input, before adding any
    # scoring probes. Stim's signed flows test the two Pauli generators.
    gate = c[:prepare_a] + c[prepare_a+1:]
    def logical(basis, t):
        p = stim.PauliString(len(ids))
        for q in logical_sites(d, basis, t):
            p[ids[q]] = basis
        return p
    x, z = logical("X", 0), logical("Z", 0)
    xo, zo = logical("X", end), logical("Z", end)
    z_sign = transport(zz["left"])
    if not gate.has_all_flows([
        stim.Flow(input=x, output=1j*xo*zo, measurements=sorted(sign)),
        stim.Flow(input=z, output=zo, measurements=sorted(z_sign)),
        stim.Flow(input=1j*x*z, output=-xo, measurements=sorted(sign ^ z_sign)),
    ]):
        raise ValueError("bad S channel flow")
    last = last_signs(pitch)
    join({q: last[q] ^ {b[s] for s in support}
          for q, (basis, support) in checks(d, end, offset=pitch).items()
          if basis == "X"}, end)

    # Close A with commuting ideal measurements, used only to score the test.
    stabilizers, y = _operators(d, end, ids)
    last = last_signs(0)
    join({q: last[q] ^ {_read_pauli(c, p)} for q, p in stabilizers.items()}, end)
    sign.add(_read_pauli(c, y))
    c.append("OBSERVABLE_INCLUDE", record(sign), 0)
    _check_complete(c)
    if c.reference_sample()[sorted(sign)].sum() % 2:
        raise ValueError("expected positive corrected Y")
    return c


def active_noise(circuit, p=.001):
    """Use the walking ring's active-gate convention, keeping final MPP perfect."""
    if not 0 <= p <= .1:
        raise ValueError("expected noise probability in [0, 0.1]")
    out = stim.Circuit()
    for op in circuit:
        name = op.name
        if name in ("M", "MX"):
            out.append(name, op.targets_copy(), p)
            continue
        out.append(op)
        if name in ("R", "RX"):
            out.append("X_ERROR" if name == "R" else "Z_ERROR", op.targets_copy(), p)
        elif name in ("H", "SQRT_X", "C_XYZ", "C_ZYX"):
            out.append("DEPOLARIZE1", op.targets_copy(), p)
        elif name in ("CX", "CZ"):
            out.append("DEPOLARIZE2", op.targets_copy(), p)
        elif name not in ("TICK", "DETECTOR", "OBSERVABLE_INCLUDE", "QUBIT_COORDS", "MPP"):
            raise ValueError(f"unexpected operation {op}")
    return out


def main():
    import numpy as np
    import pymatching

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive")
    parser.add_argument("-d", nargs="+", default=[3, 5, 7], type=int)
    parser.add_argument("--shots", type=int, default=10000)
    parser.add_argument("--p", type=float, default=.001)
    parser.add_argument("--seed", type=int, default=420)
    args = parser.parse_args()
    if args.shots < 1 or args.p <= 0:
        parser.error("positive shots and noise probability required")
    with ZipFile(read_archive(args.archive)) as archive:
        for d in args.d:
            c = active_noise(experiment(archive, d), args.p)
            dem = c.detector_error_model(decompose_errors=True)
            matching = pymatching.Matching.from_detector_error_model(dem)
            sampler = c.compile_detector_sampler(seed=args.seed)
            wrong = 0
            for i in range(0, args.shots, 4096):
                events, flips = sampler.sample(min(4096, args.shots-i), separate_observables=True)
                wrong += int(np.count_nonzero(matching.decode_batch(events) ^ flips))
            print(f"d={d}  detectors={c.num_detectors}  shortest graphlike error="
                  f"{len(dem.shortest_graphlike_error())}  wrong Y={wrong}/{args.shots}",
                  flush=True)


if __name__ == "__main__":
    main()
