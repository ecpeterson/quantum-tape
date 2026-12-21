"""Check the committed signs in a three-patch surgery record."""


def validate(trace):
    if tuple(trace["pairs"]) != (0, 1, 0) or len(trace["starts"]) != 3:
        raise ValueError("expected three successive AB, BC, AB operations")
    frames = trace["frames"]
    if len(frames) <= trace["steps"] or len(trace["truth"]) != 6:
        raise ValueError("incomplete record")
    if not 0 < min(trace["starts"]) or max(trace["starts"]) >= trace["steps"]:
        raise ValueError("bad seam clock")
    locked = [None] * 6
    for t, frame in enumerate(frames):
        if frame["t"] != t or len(frame["layers"]) != len(trace["lags"]):
            raise ValueError(f"missing clock or layer at t={t}")
        for key in ("raw", "correction", "committed"):
            if len(frame[key]) != 6:
                raise ValueError(f"missing {key} bits at t={t}")
        for j, bit in enumerate(frame["committed"]):
            if locked[j] is not None and bit != locked[j]:
                raise ValueError(f"changed a committed bit at t={t}")
            if bit is not None:
                if frame["raw"][j] is None or bit != frame["raw"][j] ^ frame["correction"][j]:
                    raise ValueError(f"inconsistent sign at t={t}")
                locked[j] = bit
