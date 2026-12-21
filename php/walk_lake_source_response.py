"""Back-propagate open source labels to the original physical noise channels.

Use sparse detector sets to compile edge lifts or bit masks to test families
of representatives. This only handles the flat source gate alphabet.
"""

from itertools import product


def physical_responses(circuit, weights, *, terminal=None, cut=None, zero=0):
    """Compute responses from the actual gates without the detector error model.

    Each measurement and each Pauli sensitivity carries an XOR mask. sx[q]
    and sz[q] are the effects of inserting X or Z at the current cut on q.
    We only need phase-free Clifford conjugation to track changes in signs.
    """
    sx = [zero] * circuit.num_qubits
    sz = sx.copy()
    if terminal:
        for q, (x, z) in terminal.items():
            sx[q], sz[q] = x, z
    records = [zero] * circuit.num_measurements
    n, i = len(records), circuit.num_detectors

    def include(target, mask):
        q = target.value
        if target.is_measurement_record_target:
            records[n + q] ^= mask
        elif target.is_x_target:
            sz[q] ^= mask
        elif target.is_z_target:
            sx[q] ^= mask
        else:
            raise ValueError(target)

    for k, cmd in reversed(list(enumerate(circuit))):
        if cut is not None and k < cut:
            return
        name = cmd.name
        ts = cmd.targets_copy()
        if name == "TICK":
            continue
        if name in ("DETECTOR", "OBSERVABLE_INCLUDE"):
            if name == "DETECTOR":
                i -= 1
                mask = weights[i]
            else:
                mask = weights[circuit.num_detectors + int(cmd.gate_args_copy()[0])]
            for t in ts:
                include(t, mask)
            continue
        if name == "MPP":
            for group in reversed(cmd.target_groups()):
                n -= 1
                for t in group:
                    include(t, records[n])
            continue
        if name in ("M", "MX"):
            for t in reversed(ts):
                n -= 1
                q = t.value
                if any(cmd.gate_args_copy()):
                    yield records[n]
                sx[q], sz[q] = (records[n], zero) if name == "M" else (zero, records[n])
            continue
        if name in ("X_ERROR", "Z_ERROR", "DEPOLARIZE1", "DEPOLARIZE2") and not any(
            cmd.gate_args_copy()
        ):
            continue
        if name in ("CX", "CZ", "DEPOLARIZE2"):
            for a, b in zip(ts[-2::-2], ts[::-2], strict=True):
                q, r = a.value, b.value
                if name == "CX":
                    sx[q] ^= sx[r]
                    sz[r] ^= sz[q]
                elif name == "CZ":
                    sx[q] ^= sz[r]
                    sx[r] ^= sz[q]
                else:
                    x, y, z, w = sx[q], sz[q], sx[r], sz[r]
                    for u, v in product((zero, x, y, x ^ y), (zero, z, w, z ^ w)):
                        # Includes identity, dropped by the support comparison.
                        yield u ^ v
            continue
        for t in reversed(ts):
            q = t.value
            x, z = sx[q], sz[q]
            if name == "H":
                sx[q], sz[q] = z, x
            elif name == "C_XYZ":
                sx[q], sz[q] = x ^ z, x
            elif name == "C_ZYX":
                sx[q], sz[q] = z, x ^ z
            elif name == "SQRT_X":
                sz[q] = x ^ z
            elif name in ("R", "RX"):
                sx[q] = sz[q] = zero
            elif name == "X_ERROR":
                yield x
            elif name == "Z_ERROR":
                yield z
            elif name == "DEPOLARIZE1":
                yield from (x, z, x ^ z)
            else:
                raise ValueError(name)
    if n or i or any(sx) or any(sz):
        raise ValueError("open reverse flow")


def projected_responses(circuit, n):
    """Distinct physical responses on internal detectors and departing labels."""
    count = circuit.num_detectors
    weights = [frozenset((i,)) for i in range(count + circuit.num_observables)]
    seen = set()
    for signature in physical_responses(circuit, weights, zero=frozenset()):
        if not signature or signature in seen:
            continue
        seen.add(signature)
        hits = tuple(sorted(i for i in signature if i < n))
        labels = tuple(
            sorted(i - count if i >= count else i - n + 2 for i in signature if i >= n)
        )
        yield hits, labels
