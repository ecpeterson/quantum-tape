"""§5.2, Figure 12. Clock-by-clock reference for the ideal operation bank.

Use chip = Figure12(width, extension=True) for a bank with the extra §2.1
T path. chip.run(codes) takes decoded Eq. (24) symbols and returns one raw
readout bit per symbol. Data occupy chip.state indices 0 through width-1
after the drain. For a closer look, feed one symbol at a time with tick().

The memory ring rotates register labels. Every open path has its own fixed
registers, swaps its contents forward, and runs its gate even when idle.
Only the station offsets are shared with the optimized driver.
"""

from collections import deque

from .s5_2_operations import CS, H, IDLE, MIN_WIDTH, MR, T
from .s5_3_processor import STATIONS
from .state import State


class Figure12:
    def __init__(self, width: int, *, seed=0, extension=False, max_terms=262144):
        if width < MIN_WIDTH:
            raise ValueError("tape is shorter than the operation bank")
        self.time = 0
        self.memory = deque((-s) % width for s in range(width))
        self.drain = STATIONS[CS][2] + 1
        self.control = deque([IDLE] * (self.drain + 1), maxlen=self.drain + 1)

        # One register for every logical station along each auxiliary path.
        self.readout = width
        count = width + 1

        def allocate(op):
            nonlocal count
            enter, _, leave = STATIONS[op]
            start = count
            count += leave - enter + 1
            return range(start, count)

        self.h = allocate(H)
        self.t = allocate(T) if extension else None
        self.first = allocate(CS)
        self.second = allocate(CS)
        self.state = State(count, seed=seed, max_terms=max_terms)

    def _advance(self, path):
        # The output has been ejected or uncomputed. Reuse that clean |0>
        # as the new input and shift all other registers forward one station.
        for i in range(len(path) - 1, 0, -1):
            self.state.swap(path[i], path[i - 1])

    def _single(self, op, path, apply):
        enter, gate, leave = STATIONS[op]
        if self.control[enter] == op:
            self.state.swap(self.memory[enter], path[0])
        apply(path[gate - enter])
        if self.control[leave] == op:
            self.state.swap(self.memory[leave], path[-1])
        elif op == H and self.time >= leave - gate:
            # Discard a known |+> by unpreparing it. A sampled discard here
            # would consume random draws needed for the actual Z readouts.
            self.state.h(path[-1])
        self._advance(path)

    def _controlled_phase(self):
        enter, gate, leave = STATIONS[CS]
        a, b = self.first, self.second
        # The same pulse takes two successive slots at the same switch.
        if self.control[enter] == CS:
            self.state.swap(self.memory[enter], a[0])
        if self.control[enter + 1] == CS:
            self.state.swap(self.memory[enter], b[0])

        # ADV: b skips one stage before CS and traverses one extra after it.
        # The two routes therefore have equal total delay.
        self.state.cs(a[gate - enter], b[gate - enter - 1])

        if self.control[leave] == CS:
            self.state.swap(self.memory[leave], a[-1])
        if self.control[leave + 1] == CS:
            self.state.swap(self.memory[leave], b[-1])
        self._advance(a)
        self._advance(b)

    def tick(self, code=IDLE):
        """Sample one input symbol and return the current readout pin."""
        if code not in (IDLE, MR, H, CS) and not (code == T and self.t):
            raise ValueError("symbol unavailable on this bank")
        if self.control[0] == CS and code != IDLE:
            raise ValueError("CS occupies the following slot too")
        if code == CS and (self.time + 1) % len(self.memory) == 0:
            raise ValueError("§5.2 uses open boundaries for adjacent gates")
        self.control.appendleft(code)

        # Measure and reset. The fixed meter receives |1> on a bypass.
        station = STATIONS[MR][1]
        self.state.reset(self.readout, 1)
        if self.control[station] == MR:
            self.state.swap(self.memory[station], self.readout)
        bit = self.state.measure(self.readout)

        self._single(H, self.h, self.state.h)
        if self.t:
            self._single(T, self.t, self.state.t)
        self._controlled_phase()
        self.memory.rotate()
        self.time += 1
        return bit

    def run(self, codes):
        """Feed a legal program, drain the last pair, and align the pin."""
        bits = bytearray(self.tick(code) for code in codes)
        length = len(bits)
        bits.extend(self.tick() for _ in range(self.drain))
        delay = STATIONS[MR][1]
        return bits[delay:delay + length]
