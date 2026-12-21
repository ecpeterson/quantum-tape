"""Package the §5.3 simulator and optional Pyodide distribution for a browser."""

from base64 import b64encode
from functools import lru_cache
import gzip
from hashlib import sha256
import json
from pathlib import Path


PACKAGE = Path(__file__).parent
PYODIDE = PACKAGE.parent / "node_modules" / "pyodide"
VERSION = "0.27.7"

# Hashes of the files in the pinned npm tarball. The small export uses these
# same hashes for browser subresource integrity when Run is first requested.
INTEGRITY = {
    "pyodide.js": "sha256-tMsjpTq6GcIhZZuftAovGCgdaFaR3AZkf7Cv0Ggbr5g=",
    "pyodide.asm.js": "sha256-a0yQ3ltxcoc/BPIYhNDp0idOMF/jIRZVj+Pk++NhjVE=",
    "pyodide.asm.wasm": "sha256-pQ3RhD+AWgt8RbYQN+4Neybf6F7+DhjvlaNK0k5AH18=",
    "python_stdlib.zip": "sha256-FmEVNHJuXYrCvY+SZBCy3LjW9JqiSRNGNTO0V6IRXBY=",
    "pyodide-lock.json": "sha256-nEW5FgAadQ9BAvwodJTz6rIVkJx1NcYmog24D9YzPiw=",
}

# Only ship the simulation and its imports. Don't include arbitrary local
# files or the user's working directory in the exported application.
MODULES = (
    "__init__", "browser_runtime", "experiments", "circuit", "state", "s2_1_tapes",
    "s3_locations", "s4_3_gadgets", "s4_3_steane", "s4_4_transport", "s4_5_blocks",
    "s4_5_memory", "s4_tiles", "s5_1_encoded", "s5_1_interfaces",
    "s5_2_operations", "s5_3_processor", "s5_3_system", "s5_3_transport", "s6_fast",
    "s6_1_transport", "s6_3_controls", "s6_5_encoded", "s6_6_compilation", "s6_demo",
)


def _pack(data):
    return b64encode(gzip.compress(data, compresslevel=3, mtime=0)).decode("ascii")


@lru_cache(maxsize=1)
def _runtime(directory):
    files = {}
    for name, expected in INTEGRITY.items():
        data = (directory / name).read_bytes()
        if "sha256-" + b64encode(sha256(data).digest()).decode("ascii") != expected:
            raise ValueError(f"unexpected {name} in {directory}, run npm ci to restore Pyodide {VERSION}")
        files[name] = _pack(data)
    return files


def bundle():
    """Return inert HTML data. No simulated shot or source is sent elsewhere."""
    files = _runtime(PYODIDE) if PYODIDE.is_dir() else None
    sources = {f"{name}.py": (PACKAGE / f"{name}.py").read_text(encoding="utf-8")
               for name in MODULES}
    data = dict(version=VERSION, integrity=INTEGRITY, files=files,
                sources=_pack(json.dumps(sources).encode()))
    payload = json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")
    offline = "true" if files else "false"
    notice = (f'<!-- Pyodide {VERSION}, MPL-2.0. Source and notices available at '
              f'https://github.com/pyodide/pyodide/tree/{VERSION} -->')
    return notice + f'<div hidden id="pythonRuntime" data-offline="{offline}">{payload}</div>'


def _locations(program, levels, *, compiled=False):
    """Count separately logged ring locations, excluding packed interface faults."""
    from .s4_3_steane import encoder, GATES_PER_NODE

    w, t = program.width, program.ticks
    u = t if program.extension else 0
    n = 7 ** levels
    nodes = (n - 1) // 6
    fresh = 2*n + nodes*sum(len(gate)-1 for gate in encoder())
    decode = n + nodes*GATES_PER_NODE
    # H, CS.a, CS.b and the meter all run even when the payload bypasses
    # them. CS has two extra stream-edge preparations and one extra pair.
    preparations = w + 4*t + u + 2
    moves = (w+13)*t + 3*u
    switches = 7*t + 2*u
    injections = 3*(t+1) + u
    passes = 2*((w+10)*t + 2*u) if levels else 0
    gates = t + 4*(t+1)  # H plus two CNOTs per CS
    quantum = preparations*fresh + n*((0 if compiled else 2*moves) + 6*switches + gates)
    quantum += (injections+passes)*(fresh+3*n)
    return quantum, (t+injections+passes)*decode


def _protected_bits(program):
    """§5.1 protected columns per padded tick, travelling taps and clock tail."""
    from .s5_1_interfaces import LOOKAHEAD, N
    t = program.ticks
    wires, taps = (3279, 29) if program.extension else (2364, 21)
    return (t + (-t % N))*wires + t*taps + LOOKAHEAD


def simulate(request):
    """Browser entry point. Bound live Python + JSON + JS copies before a shot."""
    from .circuit import Circuit
    from .experiments import system_experiment
    from .s4_3_steane import GATES_PER_NODE
    from .s5_2_operations import compile_circuit
    from .s5_3_transport import count_swaps

    options = json.loads(request)
    circuit = Circuit.parse(options.pop("circuit"))
    if options.pop("device", None) == "grid":
        from .s6_demo import simulate_grid
        return json.dumps(simulate_grid(circuit, **options), separators=(",", ":"), allow_nan=False)
    levels = options["levels"]
    if type(levels) is not int or not 0 <= levels <= 4:
        raise ValueError("Select a level from 0 to 4.")
    program = compile_circuit(circuit, max_ticks=100000, max_ops=1000000)
    visits = program.width * program.ticks
    swap_p = options.get("swap_p")
    gates, bits = _locations(program, levels, compiled=swap_p is not None)
    p, logic = options["physical_p"], options.get("logic_p")
    logic_rate = p if logic is None else logic
    broadcast = options.get("broadcast", False)
    if type(broadcast) is not bool:
        raise ValueError("Choose local or broadcast wiring.")
    swaps = swap_p * count_swaps(program, levels, broadcast) if swap_p else 0
    expected = p*gates + logic_rate*bits + swaps
    # Approximate bytes per clean visit and per error. At L3/4 sparse
    # checks shrink clean visits, but each error can expand wide masks.
    size = visits*(1000, 1800, 4000, 2000, 4000)[levels]
    size += expected*(100, 160, 300, 900, 5000)[levels]
    size += 100*swaps  # original coordinates plus equivalent gate address
    # One output character and a plane number + bit position per sparse flip.
    n = 7**levels
    size += _protected_bits(program) * (1 + 24*(n*p + (n-1)//6 * GATES_PER_NODE * logic_rate))
    if expected > 150000 or size > 96*1024**2:
        raise ValueError(f"Estimated {expected:,.0f} ring faults and {size/1024**2:,.0f} MiB "
                         "of trace. Reduce the fault rates, level or circuit length "
                         "for the browser, or run the Python CLI.")
    run = system_experiment(circuit, trace=True, full=True, max_ticks=100000,
                            max_visits=100000, **options)
    return json.dumps(run, separators=(",", ":"), allow_nan=False)
