"""Ideal wire roles for the recorded two-ring schedule.

Uppercase letters A through E are computer input bits, lowercase are the
five fresh factory variables. A split introduces J (j on the factory).
T and Y+ denote fresh resource coordinates, a prime a new coordinate
after a basis change. These names follow computational-basis parities
up to Pauli frames. They say nothing about amplitudes, byproducts,
decoder success or logical fidelity.
"""

from itertools import groupby


def _name(bits, names):
    return "⊕".join(ch for k, ch in enumerate(names) if bits >> k & 1) or "|0⟩"


def labels(run):
    """Sparse [tick, name] histories by lifetime and one factory rotation tour."""
    life = run["life"]
    initial = {"X": "|+⟩", "Z": "|0⟩"}
    roles = [[[p["birth"], initial.get(p["prep"], p["slot"])]] for p in life]
    rotations = []
    result = {"roles": roles, "rotations": rotations}
    if not run["steps"]:
        return result
    data_names = list("ABCDEJ")
    factory_names = "abcdej"

    def tag(i, t, name):
        history = roles[i]
        if t < history[-1][0] or t >= (life[i]["end"] or float("inf")):
            raise ValueError("role outside its lifetime")
        if t == history[-1][0]:
            history[-1][1] = name
        elif history[-1][1] != name:
            history.append([t, name])

    def at(q, t):
        (i,) = (
            i
            for i, p in enumerate(life)
            if p["slot"] == q and p["birth"] <= t < (p["end"] or float("inf"))
        )
        return i

    def route(rows, inputs, contacts, stop):
        """Replay CX, SWAP or NARROW using actual contacts and retirements.

        As in walk_pair_labels.computer, update a transfer at its source
        read and a split at its contact end. Ignore independent contacts
        on the other ring and those with the T/Y dock.
        """
        names = data_names if rows == "DV" else factory_names
        slots = {r + str(k) for r in rows for k in range(5)}
        pairs = [
            c
            for c in contacts
            if life[c["a"]]["slot"] in slots and life[c["b"]]["slot"] in slots
        ]
        groups = [list(cs) for _, cs in groupby(pairs, key=lambda c: c["start"])]
        start = pairs[0]["start"]
        bits = {at(rows[0] + str(k), start): b for k, b in enumerate(inputs)}
        for i, val in bits.items():
            tag(i, start, _name(val, names))
        for j, group in enumerate(groups):
            until = groups[j + 1][0]["start"] if j + 1 < len(groups) else stop
            tick = group[0]["stop"]
            for c in group:
                u, v = c["a"], c["b"]
                retiring = [
                    i for i in (u, v) if life[i]["end"] and life[i]["end"] <= until
                ]
                if not retiring:
                    old, new = (u, v) if u in bits else (v, u)
                    if new in bits or c["axis"] != 1:
                        raise ValueError("expected XX split into zero")
                    bits[old] ^= 32
                    bits[new] = 32
                    continue
                (src,) = retiring
                dst = v if src == u else u
                tick = max(tick, life[src]["end"])
                value = bits.pop(src)
                if dst not in bits:
                    bits[dst] = value
                else:
                    # ZZ equates the two labels. Substitute for J on
                    # both rows, even when its other half also moved.
                    equation = value ^ bits[dst]
                    if not equation & 32 or c["axis"] != 0:
                        raise ValueError("expected ZZ resolving a split")
                    for i, symbol in bits.items():
                        if symbol & 32:
                            bits[i] = symbol ^ equation
            for i, val in bits.items():
                tag(i, tick, _name(val, names))
        outputs = {life[i]["slot"]: val for i, val in bits.items()}
        return [outputs[rows[0] + str(k)] for k in range(5)]

    def replace(k, tick, symbol):
        # A reset to |0⟩ has constant coordinate zero. A new superposition
        # gets its own bit, even if another copy of its input survives.
        computer[k] = 0
        if symbol:
            while symbol in data_names:
                symbol += "′"
            computer[k] = 1 << len(data_names)
            data_names.append(symbol)
        tag(at(f"D{k}", tick), tick, _name(computer[k], data_names))

    initial_bits = (1, 2, 4, 8, 16)
    computer = list(initial_bits)
    factory = initial_bits
    for k, val in enumerate(computer):
        tag(at("D" + str(k), 0), 0, _name(val, data_names))
    for s in run["sources"]:
        tag(s["i"], s["t"], "Y+" if s["kind"] == "Y" else "T")

    for block in run["steps"]:
        t, stop, left = block["start"], block["stop"], block["left"]
        contacts = [c for c in run["contacts"] if t <= c["start"] < stop]
        right = block["right"]
        operation = right[0] if isinstance(right, (tuple, list)) else right
        if operation in ("CX", "SWAP", "FIX0", "FIX1"):
            computer = route("DV", computer, contacts, stop)
        elif operation in ("PAR0", "PAR1", "DIR0", "DIR1"):
            # Up to the two measured offsets, the ZZ chain copies D2's
            # coordinate. XX then splits the D4 coordinate with V4.
            first, second, *rest = contacts
            coord = _name(computer[2], data_names)
            tag(first["b"], first["stop"], coord)
            tag(second["b"], second["stop"], coord)
            if rest:
                (xx,) = rest
                tag(xx["a"], xx["stop"], "J")
                tag(xx["b"], xx["stop"], "K")
            for k in (3, 4):
                replace(k, life[at(f"D{k}", stop - 1)]["birth"], None)
        elif operation == "TAKE":
            # Replace the D4 preparation label when the D5 X read completes
            # the transfer, following the same convention as route().
            replace(4, life[at("D5", t)]["end"], "T")
        elif operation == "H":
            # Only the middle (XX) leg changes the computational basis.
            (middle,) = (
                p for p in life if p["slot"] == "V4" and t <= p["birth"] < stop
            )
            name = _name(computer[4], data_names)
            if "⊕" in name:
                name = f"({name})"
            replace(4, middle["end"], name + "′" if computer[4] else "|+⟩")
        elif isinstance(right, dict) and "reset" in right:
            k = right["wire"]
            fresh = at(f"D{k}", stop - 1)
            symbol = {"Z": None, "X": "|+⟩", "Y": "Y+", "T": "T"}[right["reset"]]
            replace(k, life[fresh]["birth"], symbol)
        if left.startswith("INIT"):
            factory = initial_bits
        if left.endswith("NARROW"):
            factory = route("FW", factory, contacts, stop)
        if left == "T+Y" and len(rotations) < 15:
            rotations.append(_name(factory[4], factory_names))
        if left == "CHECK":
            done = max(life[at(f"F{k}", t)]["end"] for k in range(1, 5))
            tag(at("F0", t), done, "T?")
        if left == "PORT":
            tag(at("F0", t), t, "T")
            for c in contacts:
                u, v = c["a"], c["b"]
                slots = life[u]["slot"], life[v]["slot"]
                bell = {("W6", "W0"): "β", ("W5", "D5"): "γ"}.get(slots)
                if bell:
                    tag(u, c["stop"], bell)
                    tag(v, c["stop"], bell)
            done = max(life[at(q, t)]["end"] for q in ("F0", "W0", "W6", "W5"))
            tag(at("D5", done), done, "T")
    return result
