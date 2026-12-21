"""Physical readout sites for the resident d=7 factory.

The simulator serializes measurements in gate order. The machine instead has
one input per lab site. Only the simulation adapter unpacks the record. The
three hardware lane rings independently align those fixed wires with the tape.
"""
from functools import lru_cache

from .walk_lap import compile_lap
from .walk_meter_rtl import _emit_rows, _key, _wiring, layout, rows
from .walk_syndrome import _plan, _record_order


WORDS = ("INIT", "NARROW", "T+Y", "S+NARROW", "DUMP+NARROW", "S", "DUMP",
         "CHECK", "WAIT_OUT", "ACCEPT", "REJECT", "PARK")
COLS = 56
SITES = 32 * COLS


def site(x, y):
    if not (0 <= x < 112 and 0 <= y < 32 and x % 2 == y % 2):
        raise ValueError("not a physical site")
    return COLS * y + x // 2


@lru_cache(maxsize=None)
def site_positions(name):
    """Raw record → lab wire, including the stationary Y source and receiver."""
    if name not in WORDS:
        raise ValueError(f"unreachable resident word {name}")
    if name == "PARK":
        return (tuple(site(*q) for q in _plan(7, "ACCEPT", False, "").outgoing),) * 7
    key = _key(name)
    moving, fixed, cuts = _record_order(compile_lap(7, *key), 7, key[1])
    record = [None] * cuts[-1]
    for (_, q), i in moving.items():
        record[i] = site(*q)
    for _, (x, y), i in fixed:
        record[i] = site(80 + x, y)
    result = tuple(tuple(record[i:j]) for i, j in zip(cuts, cuts[1:]))
    for wires, (n, _) in zip(result, rows(7, name), strict=True):
        if None in wires or len(wires) != n or len(set(wires)) != n:
            raise ValueError("site bus would alias or omit a report")
    return result


def lab_bits(name, step, packed):
    """Test fixture only. No alignment, filtering or parity in the adapter."""
    return sum(((packed >> j) & 1) << wire
               for j, wire in enumerate(site_positions(name)[step]))


def _site_wiring(d, name):
    """Address each tap relative to the origin of its own measurement row."""
    if d != 7:
        raise ValueError("resident geometry is distance seven")
    stride = layout(d)[0]
    positions = site_positions(name)
    for t, (detectors, packet) in enumerate(_wiring(d, name)):
        def aligned(i):
            age, j = divmod(i, stride)
            u = t - age
            if u < 0:
                raise ValueError("history crossed a lap")
            y, col = divmod(positions[u][j], COLS)
            shift = 0 if name == "PARK" else u // 2
            return age * SITES + y * COLS + (col - shift) % COLS

        def terms(indices):
            return tuple(sorted(map(aligned, indices)))

        yield (tuple((bit, terms(ms)) for bit, ms in detectors),
               tuple(map(terms, packet)))


def _ordered_wiring(d, name):
    from .walk_site_order import order

    for t, ((det, packet), labels) in enumerate(zip(_site_wiring(d, name), order(name), strict=True)):
        if t == 111:
            # Constants used by the final_checks and outgoing slices in RTL.
            ports = {"REJECT": 0, "CHECK": 48, "WAIT_OUT": 48,
                     "ACCEPT": 48, "T+Y": 288}.get(name, 240)
            if len(det) != 2 * ports:
                raise ValueError("unsupported final row split")
        elif len(det) > 400:
            raise ValueError("detector row exceeds the 13-word frame")
        yield tuple(det[i] for i in labels), packet


def emit():
    """Meter proper. Its input is the aligned output of walk_report_ring."""
    return _emit_rows(7, WORDS, _ordered_wiring, SITES, "php.walk_site_meter.emit()")


if __name__ == "__main__":
    print(emit(), end="")
