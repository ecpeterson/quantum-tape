"""Analyze dependency depth of the emitted decoder ROM.

A layer consists of disjoint test-and-clear operations. A site may also
collect signed hints from any number of nearby edges in the same layer.
Hints combine by minimum and matter only on hits that survive the layer.
Packet increments combine by XOR. This is a schedule, not timing closure.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from .walk_dual_rtl import (
    ABSORB,
    DEFER,
    DEG,
    EXIT,
    FINISH,
    HINT,
    PAIR,
    REPEAT,
    UNIT,
    UP,
    WAVE,
)


def programs(target):
    group = []
    for line in (target / "dual.memh").read_text().splitlines():
        word = int(line, 16)
        cmd = word >> 50
        group.append((cmd, (word >> 39) & 2047, (word >> 28) & 2047))
        if cmd == FINISH:
            yield group
            group = []
    if group:
        raise ValueError("unterminated program")


def stages(group):
    """Preserve the exact serial order of competing accesses at each endpoint.

    Partition the pair passes by a longest-path levelization. Treat even a
    read-only DEFER as occupying both endpoints. No arrival can race a hint
    because the only possible change to a hit within a pass is its removal.
    """
    degree = Counter()
    hints = Counter()
    levels = {op: Counter() for op in (UNIT, PAIR, WAVE)}
    epoch = {}
    parent = None
    for cmd, a, b in group:
        if cmd == DEG:
            degree.update((a, b))
        elif cmd == HINT:
            if parent is None:
                raise ValueError("orphan hint")
            hints[parent, a] += 1
        elif cmd in (UNIT, PAIR, WAVE, DEFER):
            kind = PAIR if cmd == DEFER else cmd
            level = 1 + max(epoch.get((kind, a), 0), epoch.get((kind, b), 0))
            epoch[kind, a] = epoch[kind, b] = level
            parent = (kind, level)
            levels[kind][level] += 1
            if cmd == DEFER:
                hints[parent, b] += 1
        elif cmd not in (REPEAT, EXIT, UP, ABSORB, FINISH):
            raise ValueError("unknown instruction")
    data = {
        key: len(levels[cmd]) for key, cmd in (("unit", UNIT), ("double", PAIR), ("wave", WAVE))
    }
    # Load, degree, three unit passes, double pass, short exits,
    # wide pass, remaining exits and packet retirement.
    return dict(
        **data,
        steps=5 + 3 * data["unit"] + data["double"] + data["wave"],
        max_degree=max(degree.values(), default=0),
        simultaneous_pairs=max((n for layer in levels.values() for n in layer.values()), default=0),
        competing_hints=max(hints.values(), default=0),
    )


def audit(target):
    rows = [stages(g) for g in programs(target)]
    if len(rows) != json.loads((target / "rom.json").read_text())["programs"]:
        raise ValueError("ROM count")
    return dict(
        scope="Dependency layering of the actual d=5 ROM, assuming parallel local degree counts, simultaneous hint minima and packet XORs. Steps count abstract rounds, not clock cycles.",
        programs=len(rows),
        maximum={k: max(r[k] for r in rows) for k in rows[0]},
        distribution=dict(sorted(Counter(r["steps"] for r in rows).items())),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    print(json.dumps(audit(parser.parse_args().target), indent=2))
