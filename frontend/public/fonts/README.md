# 網頁字型

中英文與數字皆使用本站 NUTN UI TC，畫螢光筆的頁名使用 NUTN Title TC（jf金萱 七分糖），總覽與方向探索的介紹性標題使用 NUTN Editorial TC。字型自行託管並使用 `font-display: swap`。

- `nutn-ui-tc-variable.woff2` 與 `ui/*.woff2`：由 [Zev Hei TC](https://github.com/chiron-fonts/zev-hei-tc) F 版可變字型建立，只保留字重軸（200–900），寬度固定 100、漢字間距固定 0。英文字形來自 Zev Hei 內建的 Mona Sans 調整版。上游 OFL 保留「Source」與「Mona」名稱，修改版改名為 NUTN UI TC。原始版約 59 MB；著作權與授權見 `Zev-Hei-TC-LICENSE.txt`。
  - 核心檔 `nutn-ui-tc-variable.woff2`（598,500 bytes，943 字）收錄 `frontend/src/`、`data/` 與 `nutn_agent/` 文字中的每個字，加上日期時間格式會用到的字，介面本身不會等分段字型。
  - `ui/000.woff2`–`ui/107.woff2`（共約 9.1 MB，13,832 字）依 `scripts/ui_font_slices.txt` 的 unicode-range 分段，涵蓋學生自己輸入的課名與 Agent 回覆；瀏覽器只下載頁面實際用到的分段。分段範圍取自 Google Fonts 對 Noto Sans TC 依使用頻率的切法。
  - `@font-face` 由腳本產生在 `frontend/src/styles/ui-font-faces.css`，不要手動修改。
- `nutn-title-tc.woff2`：從 justfont 的 jf金萱 2.4 七分糖（Bold）建立的 7,396-byte 小子集，只含六個頁名。jf金萱為商用字型，本專案依其授權嵌入；不得另外散布原始字型檔，修改頁名後以有授權的字型檔執行 `uv run --with 'fonttools[woff]' python scripts/subset_title_font.py PATH_TO_金萱2.4七分糖.otf` 重建。
- `nutn-editorial-tc.woff2`：從 [源流明體](https://github.com/ButTaiwan/genryu-font) v2.100 台灣字形版 `GenRyuMin2TW-SB.otf`（600）建立的 27,924-byte 小子集，涵蓋總覽、方向探索的介紹性標題（腳本也一併收錄六個頁名）；上游 OFL 保留「Source」名稱，修改版改名為 NUTN Editorial TC，授權見 `GenRyuMin-LICENSE.txt`。修改頁名或這兩個標題後，從 `GenRyuMin2TW-otf.zip`（SHA-256 `a7b5a531acb30597a7902ef74bd4fd6b606ec47c2c09326eecbaf54875791240`）取出字型，執行 `uv run --with 'fonttools[woff]' python scripts/subset_editorial_font.py PATH_TO_GenRyuMin2TW-SB.otf` 重建；缺字會退回系統宋體。

重建時取得 [ZevHeiTC-F-VF.ttf](https://github.com/chiron-fonts/zev-hei-tc/blob/master/VAR_TTF/ZevHeiTC-F-VF.ttf)，下載至暫存目錄，再執行：

```powershell
uv run --with 'fonttools[woff]' python scripts/subset_ui_font.py PATH_TO_ZevHeiTC-F-VF.ttf
```

本輪原始檔 SHA-256：`8c7dbcbd66579c75890a867f0244d068082e0e4c00b4a2e5e8c78113395c701d`（上游已更新，舊版為 `ac74625f…c898`）。介面文字有新字時重建；Zev Hei 沒有的符號（例如 ↳ ▾ ⠿）仍由系統字型補上。未版本化的 `/fonts/` 使用一天快取並允許驗證，不設定 immutable。
