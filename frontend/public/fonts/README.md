# 網頁字型

中英文與數字皆使用本站 NUTN UI TC 子集，頁名與兩處介紹性標題使用 NUTN Editorial TC。未收錄字元由系統字型補上，不下載完整中文字型。字型自行託管並使用 `font-display: swap`。

- `nutn-ui-tc-variable.woff2`：519,372 bytes，由 [Zev Hei TC](https://github.com/chiron-fonts/zev-hei-tc) F 版可變字型依 `frontend/src/` 與 `data/` 文字建立子集，只保留字重軸（200–900），寬度固定 100、漢字間距固定 0。英文字形來自 Zev Hei 內建的 Mona Sans 調整版。上游 OFL 保留「Source」與「Mona」名稱，修改版改名為 NUTN UI TC。原始版約 59 MB；著作權與授權見 `Zev-Hei-TC-LICENSE.txt`。
- `nutn-editorial-tc.woff2`：從 [源流明體](https://github.com/ButTaiwan/genryu-font) v2.100 台灣字形版 `GenRyuMin2TW-SB.otf`（600）建立的 27,924-byte 小子集，涵蓋六個頁名與總覽、方向探索的介紹性標題；上游 OFL 保留「Source」名稱，修改版改名為 NUTN Editorial TC，授權見 `GenRyuMin-LICENSE.txt`。修改頁名或這兩個標題後，從 `GenRyuMin2TW-otf.zip`（SHA-256 `a7b5a531acb30597a7902ef74bd4fd6b606ec47c2c09326eecbaf54875791240`）取出字型，執行 `uv run --with 'fonttools[woff]' python scripts/subset_editorial_font.py PATH_TO_GenRyuMin2TW-SB.otf` 重建；缺字會退回系統宋體。

重建時取得 [ZevHeiTC-F-VF.ttf](https://github.com/chiron-fonts/zev-hei-tc/blob/master/VAR_TTF/ZevHeiTC-F-VF.ttf)，下載至暫存目錄，再執行：

```powershell
uv run --with 'fonttools[woff]' python scripts/subset_ui_font.py PATH_TO_ZevHeiTC-F-VF.ttf
```

本輪原始檔 SHA-256：`ac74625fb1a4660cd029df1badf285a9cf2dd0cf5bbec58a078b12c8ad10c898`。新增課名後可重建；缺字仍會使用系統字型。未版本化的 `/fonts/` 使用一天快取並允許驗證，不設定 immutable。
