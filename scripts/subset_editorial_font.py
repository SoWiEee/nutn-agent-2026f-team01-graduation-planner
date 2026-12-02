"""Build the editorial title font from GenRyuMin2 TW SemiBold; missing characters use system serif.

Run: uv run --with 'fonttools[woff]' python scripts/subset_editorial_font.py GenRyuMin2TW-SB.otf
"""
from pathlib import Path
import re
import sys
from fontTools import subset  # ty: ignore[import-not-found]
from fontTools.ttLib import TTFont  # ty: ignore[import-not-found]

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend/src"


def main():
    app = (SRC / "App.vue").read_text(encoding="utf-8")
    preview = (SRC / "components/PlanningPreview.vue").read_text(encoding="utf-8")
    # Editorial type is limited to page titles and the two intro headings.
    titles = re.findall(r'^\s+title: "([^"]+)"', app, re.M)
    headings = re.findall(r'<h2 id="(?:overview-guide|advisor)-heading">([^<]+)</h2>', preview)
    assert len(titles) >= 6 and len(headings) == 2, "editorial text sources moved"
    text = "".join(titles + headings)
    font = TTFont(sys.argv[1])
    options = subset.Options()
    options.flavor = "woff2"
    worker = subset.Subsetter(options=options)
    worker.populate(unicodes=set(map(ord, text)) | set(range(32, 127)))
    worker.subset(font)
    # The upstream OFL reserves "Source"; the modified subset uses our own family name.
    names = {1: "NUTN Editorial TC", 2: "Regular", 3: "NUTN-Editorial-TC-Subset",
             4: "NUTN Editorial TC", 6: "NUTNEditorialTC", 16: "NUTN Editorial TC", 17: "Regular"}
    for row in font["name"].names:
        if row.nameID in names:
            row.string = names[row.nameID].encode(row.getEncoding())
    target = ROOT / "frontend/public/fonts/nutn-editorial-tc.woff2"
    font.save(target)
    assert set(map(ord, text)) <= set(font.getBestCmap()), "editorial glyph coverage lost"
    print(f"{target.name}: {target.stat().st_size} bytes")


if __name__ == "__main__":
    main()
