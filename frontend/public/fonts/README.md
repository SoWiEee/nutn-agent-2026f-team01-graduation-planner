# 網頁字型

英文字母與數字使用 Inter；中文正文使用本站 NUTN UI TC 子集，兩處介紹性標題使用 NUTN Editorial TC。未收錄字元由系統字型補上，不下載完整中文字型。字型自行託管並使用 `font-display: swap`。

- `nutn-ui-tc-variable.woff2`：225,912 bytes，由 Adobe Source Han Sans TW 依 `frontend/src/` 與 `data/` 文字建立子集。修改版依 OFL 保留名稱條款改名為 NUTN UI TC。原始版約 5.37 MB；原始著作權與授權保留於 `Source-Han-Sans-LICENSE.txt`。
- `inter-variable.woff2`：來自 [Inter 官方倉庫](https://github.com/rsms/inter/blob/master/docs/font-files/InterVariable.woff2)，未修改；授權見 `Inter-LICENSE.txt`。
- `nutn-editorial-tc.woff2`：從 [Noto Serif TC](https://fonts.google.com/specimen/Noto+Serif+TC) 的 600 字重建立的 17,156-byte 小子集，只涵蓋總覽與方向探索的介紹性標題；授權見 `Noto-Serif-TC-LICENSE.txt`。新標題若缺字會退回系統宋體，正式加入時須重建子集。

重建時取得 [Adobe 官方來源](https://github.com/adobe-fonts/source-han-sans/blob/release/Variable/WOFF2/TTF/Subset/SourceHanSansTW-VF.ttf.woff2)，下載至暫存目錄，再執行：

```powershell
uv run --with 'fonttools[woff]' python scripts/subset_ui_font.py PATH_TO_SOURCE.woff2
```

本輪原始檔 SHA-256：`02d13bf72beafab07aa4a738477e7bccf6ed5cfc29d17b24908fb3b67e9f9318`。新增課名後可重建；缺字仍會使用系統字型。未版本化的 `/fonts/` 使用一天快取並允許驗證，不設定 immutable。
