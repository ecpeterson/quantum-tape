"""Paired offline diagnostic for the physical filter on two isolated slabs.

The three arms share a graph and samples. A unit-weight matcher finishes
every syndrome, isolating the filter's effect on packet errors from the
question of whether finite boxes clear the syndrome. The numbers apply
only to the two isolated laps with perfect cut probes.

The top-level counts compare matching alone to the complete filter plus
matching. The no_singletons counts use the same baseline and restrict the
filter to two or more hits. The enable_singletons counts measure the
effect of adding singletons back to this restricted filter.

    python -m php.walk_filter_control > docs/walk-filter-control.json
"""

import argparse
import json
from random import Random
import sys

import numpy as np
import pymatching
import stim

from .walk_incidence import incidence
from .walk_stream_channels import book,select
from .walk_stream_inputs import _circuit


RATES = (1e-5,3e-5,1e-4,3e-4,1e-3)


def matcher(edges):
    """First parallel column in input order, even if its sign is zero."""
    graph = pymatching.Matching()
    seen = set()
    for edge in edges:
        ids = tuple(sorted(edge.detectors))
        if ids in seen:
            continue
        seen.add(ids)
        if edge.label>>14 or len(ids) not in (1,2):
            raise ValueError("bad incidence column")
        flags = {j for j in range(14) if (edge.label>>j)&1}
        if len(ids)==1:
            graph.add_boundary_edge(ids[0],weight=1,fault_ids=flags)
        else:
            graph.add_edge(*ids,weight=1,fault_ids=flags)
    graph.ensure_num_fault_ids(14)
    return graph


def _pack(matrix):
    if matrix.shape[1]>14:
        raise ValueError("packet wider than 14 bits")
    return matrix.astype(np.uint16) @ (1<<np.arange(matrix.shape[1],dtype=np.uint16))


def counts(before,after,mask):
    """Categorize every shot by whether the measured sign error is nonzero."""
    a,b = before&mask,after&mask
    both = (a!=0)&(b!=0)
    return dict(both_clean=int(np.sum((a==0)&(b==0))),
                introduced=int(np.sum((a==0)&(b!=0))),
                rescued=int(np.sum((a!=0)&(b==0))),
                both_wrong=int(np.sum(both)),
                changed_among_both_wrong=int(np.sum(both&(a!=b))),
                without_filter_wrong=int(np.count_nonzero(a)),
                with_filter_wrong=int(np.count_nonzero(b)))


def paired(graph,pages,events,truth,selector):
    if len(pages)!=events.shape[1] or len(pages)!=graph.num_detectors:
        raise ValueError("incompatible detector order")
    residual = np.zeros_like(events)
    multi_residual = np.zeros_like(events)
    front = np.zeros(len(events),dtype=np.uint16)
    multi_front = np.zeros_like(front)
    singleton = {}
    for u,page in enumerate(pages):
        for group,label in page:
            if len(group)==1:
                singleton.setdefault(u,label)
    for j,row in enumerate(events):
        hits = tuple(map(int,np.flatnonzero(row)))
        word,left,winners = select(hits,pages)
        front[j] = word
        residual[j,list(left)] = True
        # Singletons rank last at every hit. Removing them cannot change
        # a larger proposal's votes. Undo precisely the winning singletons.
        multi_residual[j,list(left)] = True
        for group in winners:
            if len(group)==1:
                u, = group
                word ^= singleton[u]
                multi_residual[j,u] = True
        multi_front[j] = word
    direct = _pack(graph.decode_batch(events))
    tail = _pack(graph.decode_batch(residual))
    filtered = front^tail
    before,after = truth^direct,truth^filtered
    multi = truth^multi_front^_pack(graph.decode_batch(multi_residual))
    # Count introductions and rescues when enabling singleton proposals
    # on top of the filter already containing pairs, triples and quadruples.
    def enable_singletons(mask):
        both = counts(multi,after,mask)
        both["without_singletons_wrong"] = both.pop("without_filter_wrong")
        both["with_singletons_wrong"] = both.pop("with_filter_wrong")
        return both
    result = dict(shots=len(events),hits=int(events.sum()),residual_hits=int(residual.sum()),
                  any_packet=counts(before,after,16383),
                  no_singletons=dict(residual_hits=int(multi_residual.sum()),
                                     any_packet=counts(before,multi,16383)),
                  enable_singletons=dict(any_packet=enable_singletons(16383)))
    if selector:
        result["selector"] = counts(before,after,1024)
        result["no_singletons"]["selector"] = counts(before,multi,1024)
        result["enable_singletons"]["selector"] = enable_singletons(1024)
    # Witnesses identify repeatable rows under the stated simulator build.
    for kind,condition in (("introduced",(before==0)&(after!=0)),
                           ("rescued",(before!=0)&(after==0))):
        where = np.flatnonzero(condition)
        if len(where):
            j = int(where[0])
            result[kind+"_example"] = dict(shot=j,hits=int(events[j].sum()),
                residual_hits=int(residual[j].sum()),truth=int(truth[j]),
                direct=int(direct[j]),front=int(front[j]),tail=int(tail[j]))
    return result


def trial(name,shots,seeds):
    pos,edges,_ = incidence(7,name)
    graph = matcher(edges)
    # Cache the local proposals, preserving the order from Book. No other
    # table is needed because the two scoring ports terminate this slab.
    pages = tuple(book(7,name))
    if len(pages)!=len(pos):
        raise ValueError("wrong isolated slab size")
    rows = []
    for p,seed in zip(RATES,seeds,strict=True):
        sampler = _circuit(7,name,p).compile_detector_sampler(seed=seed)
        events,obs = sampler.sample(shots,separate_observables=True)
        data = paired(graph,pages,events,_pack(obs),name=="T+Y")
        print(name,p,data["any_packet"],data.get("selector",""),
              data["enable_singletons"],file=sys.stderr,flush=True)
        rows.append(dict(p=p,seed=seed,**data))
    return dict(detectors=len(pos),edges=graph.num_edges,parallel_discarded=len(edges)-graph.num_edges,
                rates=rows)


def compare(shots,seed):
    if shots<1:
        raise ValueError("need at least one shot")
    rng = Random(seed)
    result = dict(distance=7,shots_per_row=shots,seed=seed,stim=stim.__version__,
                  pymatching=pymatching.__version__,isolated_slabs=True,matching_weight=1,
                  scoring="14-bit packet and, for T+Y, bit 10 before frame propagation",
                  filter="intact physical signatures before the same matching decoder")
    for name in ("NARROW","T+Y"):
        result[name] = trial(name,shots,[rng.getrandbits(63) for _ in RATES])
    return result


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shots",type=int,default=4096)
    parser.add_argument("--seed",type=int,default=418919)
    args = parser.parse_args()
    print(json.dumps(compare(args.shots,args.seed),indent=2))
