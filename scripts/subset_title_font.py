"""Build the page-title font (the highlighted h1) from jf-jinxuan 七分糖 (Bold).

Only the six page titles are kept, so the file stays a few kilobytes. jf-jinxuan is a
commercial justfont typeface; rebuild only from a copy the project is licensed to embed.

Run: uv run --with 'fonttools[woff]' python scripts/subset_title_font.py PATH_TO_jinxuan.otf
"""
from pathlib import Path
import re
import sys
from fontTools import subset  # ty: ignore[import-not-found]
from fontTools.ttLib import TTFont  # ty: ignore[import-not-found]

ROOT = Path(__file__).resolve().parents[1]


def main():
    app = (ROOT / "frontend/src/App.vue").read_text(encoding="utf-8")
    titles = re.findall(r'^\s+title: "([^"]+)"', app, re.M)
    assert len(titles) >= 6, "page titles moved"
    text = "".join(titles)
    font = TTFont(sys.argv[1])
    options = subset.Options()
    options.flavor = "woff2"
    worker = subset.Subsetter(options=options)
    # Titles are Chinese only; leaving Latin out keeps the file small.
    worker.populate(unicodes=set(map(ord, text)) | {0x20})
    worker.subset(font)
    target = ROOT / "frontend/public/fonts/nutn-title-tc.woff2"
    font.save(target)
    assert set(map(ord, text)) <= set(font.getBestCmap()), "title glyph coverage lost"
    print(f"{target.name}: {target.stat().st_size} bytes for {''.join(sorted(set(text)))}")


if __name__ == "__main__":
    main()
