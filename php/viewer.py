"""Export the trace explorer and its local Python simulation worker."""
import json
from pathlib import Path

from .experiments import gallery
from .browser_runtime import _pack, bundle
from .s4_3_microscope import microscope


WEB = Path(__file__).with_name("web")


def render(data):
    html = (WEB / "index.html").read_text()
    modules = ("diagrams", "system", "extraction", "physical", "sites", "recovery",
               "engine", "simulation", "control", "fabric", "wires", "paint",
               "banks", "protection", "line", "compiled", "ring_controls", "array", "fault_delta", "fault_trail",
               "ribbon_draw", "ribbon", "atlas", "grid_steps", "program", "grid_run", "grid_address",
               "grid_feedback", "grid_overview", "grid_physical", "comparison", "instruction", "replay")
    source = "\n".join((WEB / f"{f}.js").read_text() for f in modules)
    style = "\n".join((WEB / f"{f}.css").read_text()
                      for f in ("style", "atlas", "ribbon", "program", "grid_run", "grid_physical",
                                "comparison", "instruction"))
    if data.get("systems") or data.get("grids"):
        data = dict(data, microscope=microscope())
    if "match" in data:
        # The long-tape shot alone is about 40 MiB of mostly repeated
        # visit data. Expand only if the reader opens that circuit.
        match = data["match"]
        run = match["tape"]
        tape = json.dumps(run, separators=(",", ":"), allow_nan=False)
        summary = dict(ticks=run["ticks"], total=run["elapsed"], setup=run["width"],
                       routing_swaps=sum(s["kind"] == "route" for s in run["comparison_steps"]),
                       physical_swaps=run["stats"]["quantum_swaps"],
                       cs=next(s["pulse"] for s in run["comparison_steps"] if s["kind"] == "apply"))
        data = dict(data, match=dict(name=match["name"], grid=match["grid"],
                                     tape=summary, tape_gzip=_pack(tape.encode())))
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    return (html.replace("<!-- LICENSE -->", "<!--\n" + (WEB.parents[1] / "LICENSE").read_text() + "-->")
                .replace("/* STYLE */", style)
                .replace("<!-- RUNTIME -->", bundle() if data.get("systems") or data.get("grids") else "")
                .replace("/* REPLAY */", source)
                .replace("/* TRACE */", payload))


def export(path, custom=None, **options):
    html = render(gallery(custom, **options))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html)
