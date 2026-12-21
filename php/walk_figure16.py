"""Digitize Figure 16 from the published vector PDF. Requires pypdf.

    python -m php.walk_figure16 2609.11457v2.pdf > figure16.json

The original runs' sample counts are not tabulated in the paper. The
following inversion relies on the plotted bars being Wilson 95% intervals.
All marker centers and both caps are checked against each reconstructed
integer ratio. These are estimates, not an original Monte Carlo log.
"""

import json
import re
import sys
from hashlib import sha256
from math import log
from pathlib import Path
from statistics import NormalDist, linear_regression

from pypdf import PdfReader

PAPER = "https://arxiv.org/pdf/2609.11457v2#page=76"


def extract(path):
    page = PdfReader(path).pages[75]
    objects = page["/Resources"]["/XObject"]
    (form,) = [
        x.get_object()
        for x in objects.values()
        if x.get_object().get("/PTEX.FileName", "").endswith("phenom_winner.pdf")
    ]
    stream = form.get_data().decode("latin1")

    def markers(m):
        # The plot positions independent marker glyphs using cumulative
        # translation operations. Main axes in PDF points are linear in p
        # and log10(P_fail). The inset axes are both linear.
        x = y = 0
        rows = []
        for dx, dy in re.findall(rf"1 0 0 1 ([-.\d]+) ([-.\d]+) cm /M{m} Do", stream):
            x += float(dx)
            y += float(dy)
            if m < 15:
                p = 0.004 + (x - 93.094481) * 0.010 / (344.358853 - 93.094481)
                rate = 10 ** ((y - 46.788067) / 36.03389319545 - 7)
                rows.append((round(p, 8), rate))
            else:
                size = 7 + (x - 184.881356) * 24 / (257.84853 - 184.881356)
                slope = 5 + (y - 84.086955) * 5 / (108.89008 - 84.086955)
                rows.append((round(size), slope))
        return rows

    result = dict(
        source=PAPER,
        sha256=sha256(path.read_bytes()).hexdigest(),
        figure=form["/PTEX.FileName"],
        gamma=dict(markers(15)),
        rows=[],
    )
    z = NormalDist().inv_cdf(0.975)
    for j, size in enumerate(range(7, 32, 6)):
        curve = markers(10 + j)
        assert len(curve) == 13
        small = [(log(p), log(y)) for p, y in curve if p <= 0.006]
        slope = linear_regression(*zip(*small)).slope
        assert abs(result["gamma"][size] - slope) < 1e-6
        for (p, y), (p1, low), (p2, high) in zip(
            curve, markers(2 * j), markers(2 * j + 1), strict=True
        ):
            assert p == p1 == p2 and 0 < low < y < high
            estimates = [z * z * a * (1 - a) / (a - y) ** 2 for a in (low, high)]
            n = round(sum(estimates) / 2)
            f = round(n * y)
            assert all(abs(v - n) < 0.06 for v in estimates)
            assert abs(n * y - f) < 0.001
            result["rows"].append(
                dict(
                    L=size, p=p, figure=y, low=low, high=high, inferred_shots=n, inferred_failures=f
                )
            )

    result["inference"] = (
        "Marker heights and caps from page 76 of arXiv:2609.11457v2, "
        "Figure 16. Wilson 95% inversion at both caps recovers integer "
        "counts. Counts are inferred, not a published shot log."
    )
    return result


if __name__ == "__main__":
    print(json.dumps(extract(Path(sys.argv[1])), indent=2))
