"""Two simultaneous clusters that need nine slots in one radius-4 engine.

The six-fault NARROW challenge sits near column 70. Three additional
two-qubit faults near column 42 send three more hits to radius 4. The
clusters reach different banks when that level has three engines.

    python -m php.walk_pool_combo > docs/walk-pool-combo.json
"""
from dataclasses import replace
import json

from . import walk_stream_channels as channels
from .walk_outer_witness import CHALLENGE, _explanations, _verify
from .walk_stream_inputs import _circuit


# Local detector IDs in the second lap. The page offset refers to the
# sorted physical channel list. Stim checks each signature independently.
COMBO = CHALLENGE + (
    (45770, 9, (44882, 45756, 45769, 45770)),
    (46631, 10, (45768, 46620, 46630, 46631)),
    (46635, 11, (45780, 45781, 46634, 46635)),
)


def combo(slabs):
    """Inject both clusters on an otherwise quiet prescribed continuation."""
    clean = [replace(s,hits=(),mask=0) for s in slabs]
    book = channels.book(11,"NARROW")
    if clean[1].name!="NARROW" or len(clean[1].pos)!=len(book):
        raise ValueError("expected d=11 NARROW on lap 2")
    hits = set()
    for anchor,index,group in COMBO:
        if book[anchor][index]!=(group,0) or not hits.isdisjoint(group):
            raise ValueError("changed or overlapping physical mechanism")
        hits.update(group)
    clean[1] = replace(clean[1],hits=tuple(sorted(hits)))
    return clean


def witness():
    """Force each fault and the whole nine-fault burst in Stim."""
    circuit = _circuit(11,"NARROW",0.001)
    return _verify(circuit,_explanations(circuit,COMBO),COMBO)


if __name__=="__main__":
    print(json.dumps(witness(),indent=2))
