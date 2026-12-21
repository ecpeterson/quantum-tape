"""Link the reusable gate, parity and geometry fields of the d=7 sequencer."""

import json
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from . import walk_pair_gates as gates
from . import walk_pair_logical as logical
from . import walk_pair_parities as parities
from . import walk_pair_stencils as stencils
from .walk_pair_grid_image import BUILD, NAMES
from .walk_pair_parts import _path


def link(folder, layouts, stats):
    """One instruction per template round. Unpopulated opcodes are illegal."""
    flows = logical.FlowROM()
    gate = gates.write(folder, flows)
    flow_ptr, flow = flows.write(folder)
    compare = parities.write(folder)
    n = 4096
    ptrs = [int(w, 16) for w in (folder / "gate_round.hex").read_text().splitlines()]
    words = [0] * n
    shape = [int(w, 16) for w in (folder / "shape.hex").read_text().splitlines()]
    bases = [0]
    size = 0
    for code, name in enumerate(NAMES, 1):
        bases.append(size)
        size += (shape[code] >> 32) & 0xFFFFF
        descs = parities.descriptors(code)
        for t, desc in enumerate(descs):
            i = (code << 8) + t
            gate_ptr = ptrs[i]
            if (desc & 65535) and (desc & 65535) != (layouts[i] & 65535):
                raise ValueError(("detector row misaligned", name, t))
            if t + 1 < len(descs):
                record = gate["rounds"][f"{code}/{t}"]
                mpp = (desc >> 26) & 511
                if (gate_ptr & 511) != mpp or mpp + record["reads"] != (desc >> 16) & 1023:
                    raise ValueError(("gate and measurement counts differ", name, t))
            elif gate_ptr:
                raise ValueError("gates on terminal probe")
            words[i] = desc | gate_ptr << 139 | layouts[i] << 179 | flow_ptr[i] << 233
    if size != stats["vertices"] or len(ptrs) != n:
        raise ValueError("wrong image extent")
    stats["bytes"] += stencils._write(folder, "origin", 19, bases, 16)
    directory = stencils._write(folder, "station", 248, words, n)
    info = {
        "stencils": stats,
        "gates": gate,
        "comparisons": compare,
        "flows": flow,
        "directory": directory,
        "bytes": directory + sum(d["bytes"] for d in (compare, gate, stats, flow)),
    }
    (folder / "manifest.json").write_text(json.dumps(info, indent=1) + "\n")
    return info


@lru_cache(maxsize=1)
def image():
    digest = sha256(repr(NAMES).encode())
    for module in (gates, parities, stencils, logical):
        digest.update(Path(module.__file__).read_bytes())
    digest.update(Path(__file__).read_bytes())
    for name in ("CX", "PORT", "FIX0", "FIX1"):
        digest.update(_path(7, name).name.encode())
    path = BUILD / ("micro-" + digest.hexdigest()[:16])
    if not path.exists():
        BUILD.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=BUILD) as tmp:
            folder = Path(tmp) / "micro"
            folder.mkdir()
            link(folder, *stencils.write(folder))
            folder.rename(path)
    return path


if __name__ == "__main__":
    path = image()
    print(path, json.loads((path / "manifest.json").read_text())["bytes"], "bytes")
