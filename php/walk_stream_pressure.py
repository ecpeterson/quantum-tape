"""Event-based cycle model for walk_stream_ingress and walk_stream_stage.

All cycle numbers identify the enabled rising edge of a transfer. Cycle 0
is the first offered input after reset. The model assumes adequate hit
capacity at every stage, fixed ROM latency and a ready sink.
"""
from collections import Counter


def scan_costs(pos, rows, b, period, *, groups=None):
    """Return SCAN clocks for each width-b interval and six drain intervals.

    pos contains the full (time,x,y) table in comparison units. rows are
    incoming detector IDs, which can be grouped into smaller intervals.
    period is the circumference in lab bins. Supply the full number of
    width-b groups (including empty groups, excluding padding) when it
    is known to avoid rescanning all detector positions for each bank.
    The centers seen at a step depend only on the latest four groups.
    A hit erased by a winner at
    retirement has age at least three and will leave the scan window
    before the next step.
    """
    if b <= 0 or period % b or period < 4*b:
        raise ValueError("need at least four aligned spatial cells")
    if groups is None:
        groups = 1 + max((t for t, x, y in pos), default=-1)//b
    if groups < 1:
        raise ValueError("need time-stamped detector positions")
    centers = [[] for _ in range(groups+6)]
    circumference = period//b
    for row in rows:
        for hit in row:
            t, x, y = pos[hit]
            if not 0 <= t//b < groups:
                raise ValueError("hit outside scheduled intervals")
            # The +1 shift on each coordinate only renames centers.
            centers[t//b].extend(((x//b+i) % circumference, y//b+j)
                                 for i in range(4) for j in range(4))
    costs = []
    active = Counter()
    anchors = 0
    for n, new in enumerate(centers):
        active.update(new)
        anchors += len(new)
        if n >= 4:
            old = centers[n-4]
            anchors -= len(old)
            for c in old:
                active[c] -= 1
                if not active[c]:
                    del active[c]
        # Every anchor tests 16 centers. The first slot for each unique
        # center takes one extra read per *other* covered detector.
        costs.append(anchors + (anchors-len(active)))
    return costs


def timing(rows, levels, *, period=64, depth=8, latency=1, channel_span=None):
    """Schedule accepted rows, stage commits and the final egress end edge.

    Each level is (child intervals per group, survivor rows, SCAN costs).
    Include a survivor row for every group, even empty groups. Append the
    six padding costs only to the SCAN series. period is the number of
    clocks between an actual row transfer and the next offered row. depth
    includes the active serializer row, excluding the output register.
    latency counts DRAIN clocks for a nonempty SCAN at each stage.
    """
    if not len(rows) or min(period, depth, latency) < 1:
        raise ValueError("need input rows and positive period, FIFO depth and latency")
    sizes = [len(rows)]
    pad = [6]*len(levels)
    if channel_span is not None:
        pad[0] = 2*channel_span
    for j,(ratio, survivors, costs) in enumerate(levels):
        if ratio < 1:
            raise ValueError("invalid group ratio")
        size = (sizes[-1]+ratio-1)//ratio
        if len(survivors) != size or len(costs) != size+pad[j] or any(v < 0 for v in costs):
            raise ValueError("need one survivor row per group and six padding costs")
        sizes.append(size)

    commits = [[] for _ in levels]
    ready = [0]*len(sizes)
    last = None

    def receive(j, i, end):
        """A row has transferred, including its end token, into stage j."""
        nonlocal last
        if j == len(levels):
            last = end
            return
        ratio, survivors, costs = levels[j]
        final = i == sizes[j]-1
        if not final and (i+1) % ratio:
            ready[j] = end+1  # remain in LOAD
            return
        start = end+1  # PREP
        current = i//ratio
        delay = 1 if j==0 and channel_span is not None else latency
        for n in range(current, current + (1+pad[j] if final else 1)):
            scan = int(costs[n])
            close = start+1+scan+(delay if scan else 0)
            if n < pad[j]:
                start = close+2  # NEXT, then LOAD or padding PREP
                continue
            commits[j].append(close)
            k = n-pad[j]
            # Once the next stage is in LOAD it takes the entire row,
            # including the end token, without an intervening stall.
            sent = max(close+1, ready[j+1]) + len(survivors[k])
            receive(j+1, k, sent)
            start = sent+2  # NEXT, then LOAD or padding PREP
        ready[j] = start

    accepted, popped = [], []
    end = -1
    for i, row in enumerate(rows):
        offer = accepted[-1]+period if i else 0
        push = max(offer, popped[i-depth]) if i >= depth else offer
        accepted.append(push)
        # Same-edge pop and push is legal. Issue into the ingress output
        # register can overlap consumption of the previous row's end.
        issue = max(push+1, end)
        first = max(issue+1, ready[0])
        end = first + len(row)
        # For an empty row its end token can sit in the output register
        # throughout a downstream stall. The row FIFO is already free.
        popped.append(end-1 if len(row) else issue)
        receive(0, i, end)

    return dict(accepted=accepted, commits=commits, last=last,
                stalls=accepted[-1]-period*(len(rows)-1))
