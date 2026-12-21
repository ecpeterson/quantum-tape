"""Blind common-prefix comparison on one fixed, adaptive experiment."""

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np

from .walk_failure import blocks, words
from .walk_logical import _permutations
from .walk_noisy import Machine
from .walk_program import PAIRS


def compare(directory, other, shots, save=None):
    """Stop each independent reference at its first different actual instruction.

    This compares S requests, release decisions and the output Pauli. A
    different nonzero rejection syndrome alone keeps the same branch.
    No information from truth or the driving decoder enters the reference.
    """
    active = np.ones(shots, bool)
    prev_wrong = np.zeros(shots, np.uint8)
    x, z, y = [np.zeros(shots, np.uint16) for _ in range(3)]
    carry = np.zeros((shots, 0), np.uint8)
    summary = Counter()
    by_t = []
    ends = np.zeros(shots, dtype=np.uint8)
    final = {}
    packets = []
    for lap in range(1, 125):
        with np.load(directory / f"{lap}.npz") as data:
            op = str(data["op"])
            packet = np.zeros(shots, np.uint16)
            take = np.zeros(shots, bool)
            next_carry = None
            for key, nxt, out, ids, events in blocks(data):
                keep = active[ids]
                if not keep.any():
                    continue
                ids = ids[keep]
                take[ids] = key[0] == "S"
                batch = events[keep]
                batch[:, : carry.shape[1]] ^= carry[ids]
                ans = other.decode_rows(key, nxt, batch, out, ids)
                packet[ids] = words(ans[:, :14])
                if next_carry is None:
                    next_carry = np.zeros((shots, out), np.uint8)
                if out:
                    next_carry[ids] = ans[:, 14:][:, ::-1]
            packets.append(packet)
            carry = next_carry
            reading = packet ^ data["raw"]
            if op in PAIRS:
                xp, zp = _permutations(op)
                x, z = xp[x].astype(np.uint16), zp[z].astype(np.uint16)
            elif op == "WAIT+Y":
                y = reading >> 13
            elif op == "FIX":
                z ^= (y ^ (x >> 4) ^ ((reading >> 10) & 1)) * take.astype(np.uint16) << 4
            elif op == "T":
                decision = (x >> 4) ^ ((reading >> 10) & 1)
                different = active & (decision != data["need"])
                expected = data["wrong"] > prev_wrong
                da = ((data["pred"] ^ packet) >> 10) & 1
                this = dict(
                    lap=lap,
                    compared=int(active.sum()),
                    diverged=int(different.sum()),
                    rolling_only_mismatch=int((different & expected).sum()),
                    matching_only_mismatch=int((different & ~expected).sum()),
                    both_mismatch=int((active & expected & ~different).sum()),
                    via_incoming=int((different & (da == 0)).sum()),
                    via_parity=int((different & (da == 1)).sum()),
                )
                by_t.append(this)
                summary.update({k: v for k, v in this.items() if k != "lap"})
                ends[different] = lap
                active &= ~different
            elif op == "CHECK":
                check = (z >> 1) ^ (reading >> 10)
                different = active & ((check == 0) != (data["checks"] == 0))
                final.update(
                    reached_check=int(active.sum()),
                    rolling_reject_only=int((different & (check == 0)).sum()),
                    matching_reject_only=int((different & (check != 0)).sum()),
                    both_reject=int((active & (check != 0) & ~different).sum()),
                    both_accept=int((active & (check == 0) & ~different).sum()),
                )
                ends[different] = lap
                active &= ~different
                x = (x & 1) ^ 1
                z &= 1
            prev_wrong = data["wrong"]
            x ^= reading & 31
            z ^= (reading >> 5) & 31
            if op == "INIT":
                x.fill(0)
            if op == "EXIT":
                diff = active & (data["checks"] == 0) & ((x != data["x"]) | (z != data["z"]))
                final["different_release_frame"] = int(diff.sum())
                ends[diff] = lap
                final["same_branch_and_reply"] = int((ends == 0).sum())
    if save:
        np.savez(save, packets=np.stack(packets), ends=ends)
    return dict(d=other.d, shots=shots, totals=dict(summary), at_check=final, t_requests=by_t)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    report = json.loads((args.directory / "report.json").read_text())
    matcher = Machine(report["d"], report["p"], report["idle"], 0)
    print(
        json.dumps(
            compare(args.directory, matcher, report["shots"], args.directory / "reference.npz"),
            indent=2,
        )
    )
