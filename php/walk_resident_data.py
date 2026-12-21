"""Paired factory samples. Identical rows and signs feed all decoder variants."""
import argparse
import json
from pathlib import Path
from random import Random

import numpy as np
import stim

from .walk_port_rank import layout
from .walk_stream_inputs import _circuit, _mask, _schedule
from .walk_stream_rtl import BUILD

ROOT = BUILD.parent / "resident"
RATES = (1e-5, 3e-5, 1e-4, 3e-4, 1e-3)


def _joined(rows):
    """Combine sparse slabs, including both contributions at a common cut."""
    ids, counts = np.unique(np.concatenate(rows), return_counts=True)
    return ids[counts % 2 == 1].tolist()


def sample(out, n=128, seed=9001, rates=RATES, *, d=7):
    """Write groups of independent jobs on a prescribed branch.

    A draw always includes every detector, even on shots that will fail.
    A shared port is the symmetric difference of the two sets of probes.
    """
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rng = Random(seed)
    names = tuple(_schedule())
    lengths, terminals = {}, {}
    for name in dict.fromkeys(names):
        incoming, outgoing, rows = layout(d, name)
        lengths[name] = sum(map(len, rows))
        terminals[name] = len(incoming if name == "PARK" else outgoing)
    if terminals["PARK"] != d*d-1:
        raise ValueError("unexpected terminal port")
    with (out / "shots.txt").open("w") as f:
        for k,p in enumerate(rates):
            # Sample each template in batches, including fresh noise on
            # repeated occurrences. Keep signs as unfolded local packets.
            base = 0
            # Keep sparse integer arrays until the last lap. Python sets of
            # millions of individual hit IDs get expensive at larger d.
            hits = [[] for _ in range(n)]
            masks = [[] for _ in range(n)]
            samplers = {}
            for name in names:
                if name not in samplers:
                    c = _circuit(d,name,p)
                    if c.num_detectors != lengths[name]+terminals[name] or c.num_observables > 14:
                        raise ValueError("physical detector or packet layout mismatch")
                    samplers[name] = c.compile_detector_sampler(seed=rng.getrandbits(63))
                dets,obs = samplers[name].sample(n,separate_observables=True)
                for j in range(n):
                    hits[j].append(base + np.flatnonzero(dets[j]))
                    masks[j].append(_mask(obs[j]))
                del dets, obs
                base += lengths[name]
            total = 0
            for j in range(n):
                joined = _joined(hits[j])
                total += len(joined)
                print(k,j,len(joined),*masks[j],*joined,file=f)
            f.flush()
            print(p, n, total, flush=True)
    meta = dict(distance=d, seed=seed, stim=stim.__version__, n=n, rates=rates, names=names)
    (out/"samples.json").write_text(json.dumps(meta,indent=2)+"\n")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path)
    parser.add_argument("-d","--distance",type=int,default=7)
    parser.add_argument("--shots",type=int,default=128)
    parser.add_argument("--seed",type=int,default=9001)
    parser.add_argument("--rates",type=float,nargs="+",default=RATES)
    args=parser.parse_args()
    folder = ROOT if args.distance == 7 else ROOT.parent/"scale"/f"d{args.distance}"
    sample(args.out or folder/"noise",args.shots,args.seed,args.rates,d=args.distance)
