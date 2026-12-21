"""Single-shot decoder driven by the actual dispatch and detector clocks.

The current sheet has no successor until the master issues one, usually
near mid-lap. The first d rows of the successor complete the older
packet. Remap the remaining live vertices and packet bank in place. No
row is given to Rolling twice and no correction sees a future report.
"""

from .walk_dual import MASK, WIDTH, Rolling, forward
from .walk_noisy import PARK


class Live:
    """Drive one fresh DualMachine through INIT to the EXIT boundary.

    issue(key) occurs immediately before that clock's detector comparison.
    push(bits) consumes a single comparison row from the meter. retire(key)
    returns the 14-bit correction for the preceding lap after d further
    rounds. A released patch retains its pending state for the receiver.
    """

    def __init__(self, engine):
        if engine.stats or engine.live:
            raise ValueError("need a fresh decoder for a new recording")
        self.engine = engine
        self.line = None

    def issue_clock(self):
        """Default lead for a whole command on the six-bit tree."""
        return self.line.g.a.nt // 2 - 6

    def issue(self, key):
        line = self.line
        if line is None:
            if key[0] != "INIT":
                raise ValueError("the first issue must be INIT")
            self.line = Rolling(self.engine.make_decoder(key, ...), self.engine.stats)
            return
        if line.g.following is not ... or line.t != self.issue_clock():
            raise ValueError("unexpected issue clock")
        line.g = self.engine.make_decoder(line.g.key, key)

    def push(self, bits, *, labels=None):
        """Look up the graph vertex of each active detector wire."""
        line = self.line
        if line is None:
            raise ValueError("measurement before INIT")
        g = line.g
        if g.following is ... and line.t >= self.issue_clock():
            raise ValueError("missing issue")
        start, end = g.cuts[line.t : line.t + 2]
        if end - start != len(bits):
            raise ValueError("wrong detector row width")
        active = bits.nonzero()[0]
        if labels is not None:
            if len(labels) != len(bits):
                raise ValueError("wrong detector label width")
            # Preserve the reference tie order even when the output pins
            # have been renumbered. Only active labels are looked up.
            active = sorted(labels[i] for i in active)
        line.push({start + int(i): 1 for i in active})
        line.stats["rows"] += 1

    def retire(self, key):
        line = self.line
        g = line.g
        if key != g.key or g.following is ...:
            raise ValueError("missing or wrong retiring operation")
        if g.following is None:
            # No receiver after REJECT. Let the last rows age and retire.
            if line.t != g.a.nt:
                raise ValueError("incomplete rejection")
            for _ in range(g.d):
                line.push({})
        if line.t != g.a.nt + g.d or any(v < g.n for v in (*line.q, *line.up)):
            raise ValueError("early or late decoder retirement")
        word = sum(b << i for i, b in enumerate(line.pred[:WIDTH]))
        line.stats["packets"] += 1
        if g.following is None:
            if line.q or line.up or any(line.pred[WIDTH:]):
                raise ValueError("unclosed rejection")
            return word

        # The upper packet now becomes the lower one. A hint carrying
        # an old frame increment crosses the gate by Pauli conjugation.
        op = g.following[0]
        line.hints = {
            v - g.n: {(m >> WIDTH) ^ forward(m & MASK, op): 1 for m in hints}
            for v, hints in line.hints.items()
            if v in line.q
        }
        line.q = {v - g.n: b for v, b in line.q.items()}
        line.up = {v - g.n: b for v, b in line.up.items()}
        line.pred = line.pred[WIDTH:] + [0] * WIDTH
        line.t = g.d
        line.stats["pending_packets"] += int(any(line.pred))
        line.stats["live_hits"] += len(line.q)
        line.stats["live_promotions"] += len(line.up)
        # After EXIT the next location is determined by occupancy.
        following = {"ACCEPT": PARK, "REJECT": None, "PARK": None}.get(op, ...)
        line.g = self.engine.make_decoder(g.following, following)
        return word
