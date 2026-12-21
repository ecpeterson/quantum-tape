"""Build the two self-contained GitHub Pages views with relative navigation."""

from pathlib import Path

from . import browser_runtime, experiments, viewer, walk_lake_view
from .walk_lake_gallery import gallery

SITE = Path(__file__).resolve().parents[1] / "dist"
PAGES = {"index.html": "Paper companion", "walking-lake.html": "Walking surface code"}

STYLE = """
<style>
#machines{display:flex;align-items:center;gap:clamp(12px,3vw,32px);padding:0 3%;
  background:#102439;color:#c3d9ea;font:600 13px/1.3 system-ui,sans-serif}
#machines a{padding:10px 0;color:inherit;text-decoration:none;border-bottom:3px solid transparent}
#machines a:hover,#machines a:focus-visible{color:white;text-decoration:underline}
#machines a[aria-current]{border-color:#66e5bd;color:white}
#machines a:last-child{margin-left:auto}
@media(max-width:440px){#machines{font-size:11px;gap:9px}}
@media print{#machines{display:none}}
</style>
"""


def hosted(name, html):
    links = []
    for page, title in PAGES.items():
        current = ' aria-current="page"' if page == name else ""
        href = "./" if page == "index.html" else page
        links.append(f'<a href="{href}"{current}>{title}</a>')
    links.append('<a href="https://github.com/ecpeterson/quantum-tape">GitHub ↗</a>')
    nav = '<nav id="machines" aria-label="Quantum Tape Machine">' + "".join(links) + "</nav>"
    if "<body>" not in html or "</head>" not in html:
        raise ValueError(f"Missing page template anchors in {name}")
    return html.replace("</head>", STYLE + "</head>", 1).replace("<body>", "<body>" + nav, 1)


def build():
    if not browser_runtime.PYODIDE.is_dir():
        raise SystemExit("Run npm ci before building the site to embed the Python runtime.")
    SITE.mkdir(exist_ok=True)
    if any(p.name not in PAGES or not p.is_file() or p.is_symlink() for p in SITE.iterdir()):
        raise SystemExit("Unexpected entries in dist/. Use a clean output directory.")
    paper = viewer.render(experiments.gallery(seed=7))
    walking = walk_lake_view.render(gallery(walk_lake_view.recordings()))
    for name, html in (("index.html", paper), ("walking-lake.html", walking)):
        path = SITE / name
        path.write_text(hosted(name, html), encoding="utf-8")
        print(path)


if __name__ == "__main__":
    build()
