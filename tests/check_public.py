"""Check local Markdown destinations against what a fresh checkout receives."""

from functools import lru_cache
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {"build", "dist", ".venv", "node_modules", ".git"}


@lru_cache(maxsize=None)
def anchors(path):
    # ATX headings and explicitly named anchors used in the project guides.
    text = path.read_text()
    ids = set(re.findall(r'<(?:a|h[1-6])\s+(?:name|id)="([^"]+)"', text))
    for heading in re.findall(r"^#{1,6} +(.+)$", text, re.MULTILINE):
        heading = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", heading)
        slug = re.sub(r"[^\w -]", "", heading.lower().strip()).replace(" ", "-")
        name = slug
        suffix = 0
        while name in ids:
            suffix += 1
            name = f"{slug}-{suffix}"
        ids.add(name)
    return ids


def main():
    errors, count = [], 0
    for path in [*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md")]:
        for number, line in enumerate(path.read_text().splitlines(), 1):
            for href in re.findall(r"\]\(([^)\s]+)\)", line):
                url = urlsplit(href)
                if url.scheme or url.netloc:
                    continue
                count += 1
                target = (path.parent / unquote(url.path)).resolve() if url.path else path
                if (not target.is_relative_to(ROOT)
                        or set(target.relative_to(ROOT).parts[:1]) & EXCLUDED
                        or not target.exists()):
                    errors.append(f"{path.relative_to(ROOT)}:{number} missing {href}")
                elif (url.fragment and target.suffix == ".md"
                      and unquote(url.fragment) not in anchors(target)):
                    errors.append(f"{path.relative_to(ROOT)}:{number} missing anchor {href}")
    if errors:
        sys.exit("\n".join(errors))
    print(f"Checked {count} local Markdown destinations")


if __name__ == "__main__":
    main()
