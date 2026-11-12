"""Build the self-hosted UI font; missing characters use the system CJK fallback.

Run: uv run --with 'fonttools[woff]' python scripts/subset_ui_font.py SOURCE.woff2
"""
from pathlib import Path
import sys
from fontTools import subset
from fontTools.ttLib import TTFont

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
    required = set(map(ord, text)) & set(font.getBestCmap())
    options = subset.Options()
    options.flavor = "woff2"
    worker = subset.Subsetter(options=options)
    worker.populate(unicodes=set(map(ord, text)) | set(range(32, 127)))
    worker.subset(font)
    # The upstream OFL reserves "Source"; modified fonts use our own family name.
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
