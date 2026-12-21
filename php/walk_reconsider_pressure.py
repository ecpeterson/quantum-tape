"""Replay measured fast-clock costs against the resident factory's row and packet clocks.

    python -m php.walk_reconsider_pressure ticks.json -d 7 --capacities 0 4 8 16

One ordered decoder can work through a queue between slow edges. Capacity
counts waiting rows, excluding the one in service. Starting an idle decoder
is immediate, including on a simultaneous completion and enqueue. Service
includes all fast edges needed to take a row, retire it and accept the next.

Slow edge W+i brings row i, beginning with INIT. The last d rows are PARK or
an empty flush. Packet j (zero based) completes on row (j+1)*W+d-1. The frame
logic commits at slow edge (j+2)*W+W//2-7, so the response must be capturable
one slow edge earlier. All comparisons here are inclusive at the capture edge.
"""

import argparse
import json
from functools import lru_cache
from operator import index
from pathlib import Path


def _finish(ticks, budget):
    """Earliest completion times in fast ticks relative to slow edge W."""
    end = []
    previous = 0
    for i, count in enumerate(ticks):
        previous = max(previous, i * budget) + count
        end.append(previous)
    return end


def _free(ticks, deadlines, budget):
    """Fixed cadence with unlimited storage, even past the first missed deadline."""
    end = _finish(ticks, budget)
    head = peak = 0
    for i in range(len(end)):
        arrival = i * budget
        while end[head] <= arrival:
            head += 1
        # Of the i+1 arrived rows, head are finished and one is active.
        peak = max(peak, i - head)
    slack = [edge * budget - end[row] for edge, row in deadlines.items()]
    return dict(
        budget=budget,
        peak_waiting=peak,
        late_packets=sum(t < 0 for t in slack),
        first_late_packet=next((j for j, t in enumerate(slack, 1) if t < 0), None),
        minimum_packet_slack_ticks=min(slack),
    )


def _binding(ticks, deadlines, capacity, budget):
    """Give a contiguous block proving any smaller budget must fail.

    A completion through row r may be required either by packet capture
    or by the arrival r+capacity+1 which needs a slot. Unroll the service
    recurrence to find the first row of the busy interval ending at r.
    """
    end = _finish(ticks, budget - 1)
    constraints = [(edge, row, "packet") for edge, row in deadlines.items()]
    if capacity is not None:
        constraints.extend((i, i - capacity - 1, "fifo") for i in range(capacity + 1, len(ticks)))
    edge, row, kind = min(c for c in constraints if end[c[1]] > c[0] * (budget - 1))
    start = row
    while start and end[start - 1] > start * (budget - 1):
        start -= 1
    work = sum(ticks[start : row + 1])
    periods = edge - start
    if (work + periods - 1) // periods != budget:
        raise ArithmeticError("budget and limiting interval disagree")
    return dict(
        kind=kind,
        first_row=start,
        last_row=row,
        work_ticks=work,
        available_periods=periods,
    )


def _limit(ticks, deadlines, capacity, profile):
    # Each constraint on [a, r] has the form sum(cost[a:r+1]) <= (edge-a)*b.
    # Their intersection is monotone in b. At the peak cost all rows fit.
    low, high = 0, max(ticks)
    while low + 1 < high:
        b = (low + high) // 2
        row = profile(b)
        if row["late_packets"] or (capacity is not None and row["peak_waiting"] > capacity):
            low = b
        else:
            high = b
    return dict(
        capacity=capacity,
        min_budget=high,
        peak_waiting=profile(high)["peak_waiting"],
        binding=_binding(ticks, deadlines, capacity, high),
    )


def _stretch(ticks, deadlines, budget, capacity, quantum):
    """Earliest legal sequence of edge times with holds in multiples of quantum.

    Each edge waits for its nominal spacing, the required FIFO slot and any
    packet due. A hold delays all subsequent slow edges. This recurrence is
    causal and every lower bound is monotone in earlier times. Holding earlier
    than needed cannot produce an earlier final time. The last deadline is
    after the last arrival, when there is no further FIFO space requirement.
    """
    end = []
    shift = pauses = longest = head = peak = packet_pauses = 0
    for i in range(max(deadlines) + 1):
        at = i * budget + shift
        slot = 0
        if capacity is not None and capacity < i < len(ticks):
            slot = end[i - capacity - 1]
        packet = end[deadlines[i]] if i in deadlines else 0
        deficit = max(slot, packet) - at
        if deficit > 0:
            delay = (deficit + quantum - 1) // quantum * quantum
            shift += delay
            at += delay
            pauses += 1
            packet_pauses += packet >= slot
            longest = max(longest, delay)
        if i < len(ticks):
            while head < i and end[head] <= at:
                head += 1
            peak = max(peak, i - head)
            end.append(max(at, end[-1] if end else 0) + ticks[i])
    return shift, pauses, packet_pauses, longest, peak


def _elastic(ticks, deadlines, budget, capacity, fixed):
    if not fixed["late_packets"] and (capacity is None or fixed["peak_waiting"] <= capacity):
        shift = pauses = packet_pauses = longest = fine = 0
        peak = fixed["peak_waiting"]
    else:
        shift, pauses, packet_pauses, longest, peak = _stretch(
            ticks, deadlines, budget, capacity, budget
        )
        fine = _stretch(ticks, deadlines, budget, capacity, 1)[0]
    return dict(
        capacity=capacity,
        extra_rounds=shift // budget,
        paused_edges=pauses,
        packet_pauses=packet_pauses,
        peak_pause_rounds=longest // budget,
        peak_waiting=peak,
        extra_ticks=fine,
    )


def analyze(ticks, d, laps=124, budgets=None, capacities=None):
    """Measure fixed-cadence limits and the holds needed below those limits.

    Each budget is an integer fast clocks per physical comparison period.
    The numeric value is MHz for an assumed 1 us period. The direct interface
    requires every row to complete before the next edge, even the last row.
    A queue of capacity zero can instead use the tail before final capture.
    The capacity-null run always uses unlimited buffering.
    """
    d, laps = index(d), index(laps)
    ticks = tuple(map(index, ticks))
    width = 14 * (d + 1)
    if d < 3 or not d % 2 or laps < 1 or len(ticks) != laps * width + d:
        raise ValueError("expected positive laps at odd d >= 3, with all rows and d flush rows")
    if min(ticks) < 1:
        raise ValueError("every row must have a positive fast-clock service count")
    deadlines = {lap * width + width // 2 - 8: lap * width + d - 1 for lap in range(1, laps + 1)}

    @lru_cache(maxsize=None)
    def profile(b):
        return _free(ticks, deadlines, b)

    unconstrained = _limit(ticks, deadlines, None, profile)
    minimum = unconstrained["min_budget"]
    depth = unconstrained["peak_waiting"]
    if capacities is None:
        capacities = [0, 1, 2, 4, 8, 16, 32, depth]
    capacities = sorted({index(q) for q in capacities if q is not None})
    if capacities and capacities[0] < 0:
        raise ValueError("capacity counts waiting rows and must be nonnegative")
    limits = [_limit(ticks, deadlines, q, profile) for q in capacities] + [unconstrained]
    n = len(ticks)
    if budgets is None:
        budgets = [
            100,
            250,
            500,
            1000,
            (sum(ticks) + n - 1) // n,
            max(1, minimum - 1),
            minimum,
            max(ticks),
        ]
    budgets = sorted(set(map(index, budgets)))
    if not budgets or budgets[0] < 1:
        raise ValueError("need positive fast-clock budgets")
    runs = []
    for b in budgets:
        fixed = profile(b)
        runs.append(
            dict(
                **fixed,
                direct_overruns=sum(t > b for t in ticks),
                direct_extra_rounds=sum((t - 1) // b for t in ticks),
                direct_extra_ticks=sum(max(0, t - b) for t in ticks),
                elastic=[_elastic(ticks, deadlines, b, q, fixed) for q in [*capacities, None]],
            )
        )
    return dict(
        scope=(
            "Fixed RTL service trace, one ordered decoder. Capacity counts waiting rows only, "
            "null means unlimited. Rows are zero-based and packet numbers one-based. "
            "A budget gives the fast ticks per slow period. Free-running misses after the first "
            "are diagnostic. Elastic counts and peaks assume whole-period holds, with packet "
            "pauses counting packet-limited holds including ties. Extra_ticks uses independent "
            "single-tick holds. Clock stretching omits the new measurements, work and faults "
            "that physical waiting would introduce."
        ),
        d=d,
        laps=laps,
        width=width,
        rows=n,
        job_rounds=(laps + 2) * width + 4,
        setup_margin_rounds=width // 2 - 7 - d,
        total_ticks=sum(ticks),
        mean_ticks=sum(ticks) / n,
        p99_ticks=sorted(ticks)[99 * n // 100],
        direct_min=max(ticks),
        deadline_min=minimum,
        waiting_at_deadline_min=depth,
        thresholds=limits,
        runs=runs,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ticks", type=Path)
    parser.add_argument("-d", type=int, required=True)
    parser.add_argument("--laps", type=int, default=124)
    parser.add_argument("--budgets", nargs="+", type=int)
    parser.add_argument("--capacities", nargs="+", type=int)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    result = analyze(
        json.loads(args.ticks.read_text()), args.d, args.laps, args.budgets, args.capacities
    )
    text = json.dumps(result, indent=2)
    if args.save:
        args.save.write_text(text + "\n")
    else:
        print(text)
