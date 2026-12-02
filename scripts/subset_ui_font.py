"""Build the self-hosted UI font; missing characters use the system CJK fallback.

Run: uv run --with 'fonttools[woff]' python scripts/subset_ui_font.py ZevHeiTC-F-VF.ttf
"""
from pathlib import Path
import sys
from fontTools import subset  # ty: ignore[import-not-found]
from fontTools.ttLib import TTFont  # ty: ignore[import-not-found]
from fontTools.varLib import instancer  # ty: ignore[import-not-found]

ROOT = Path(__file__).resolve().parents[1]


def main():
    source = Path(sys.argv[1])
    text = "".join(
        path.read_text(encoding="utf-8")
        for folder in (ROOT / "frontend/src", ROOT / "data")
        for path in folder.rglob("*")
        if path.suffix in {".vue", ".ts", ".css", ".json"}
    )
    font = TTFont(source)
    # The UI only varies weight; pinning width and ideograph spacing keeps the file small.
    pinned = {"wdth": 100, "IDSP": 0}
    axes = {a.axisTag: pinned[a.axisTag] for a in font["fvar"].axes if a.axisTag in pinned}
    font = instancer.instantiateVariableFont(font, axes)
    required = set(map(ord, text)) & set(font.getBestCmap())
    options = subset.Options()
    options.flavor = "woff2"
    worker = subset.Subsetter(options=options)
    worker.populate(unicodes=set(map(ord, text)) | set(range(32, 127)))
    worker.subset(font)
    # Zev Hei's OFL reserves "Source" and "Mona"; modified fonts use our own family name.
    names = {1: "NUTN UI TC", 2: "Regular", 3: "NUTN-UI-TC-Subset",
             4: "NUTN UI TC", 6: "NUTNUITC", 16: "NUTN UI TC", 17: "Regular", 25: "NUTNUITC"}
    for row in font["name"].names:
        if row.nameID in names:
            row.string = names[row.nameID].encode(row.getEncoding())
    target = ROOT / "frontend/public/fonts/nutn-ui-tc-variable.woff2"
    font.save(target)
    assert required and required <= set(font.getBestCmap()), "UI glyph coverage lost"
    print(f"{target.name}: {target.stat().st_size} bytes")


if __name__ == "__main__":
    main()
