---
name: NUTN 資工系課程理解與畢業規劃 Agent
description: 溫潤、可核對的課程規劃工作區
colors:
  primary: "#3d5a9e"
  primary-hover: "#2e4785"
  primary-soft: "#e6ebf6"
  background: "#f8f0e5"
  surface: "#fffaf2"
  text: "#302d28"
  text-secondary: "#625f58"
  border: "#e5dbcb"
  cozy-sage: "#d6dae2"
  cozy-peach-soft: "#f7dfcd"
  success: "#4c6545"
  warning: "#81502b"
  error: "#9d302b"
  dark-background: "#1d1e1c"
  dark-surface: "#272924"
  dark-text: "#f1eee3"
  dark-secondary: "#c1bbac"
  dark-border: "#aaa18d65"
  dark-cozy-sage: "#272b30"
  dark-cozy-peach-soft: "#2a303d"
  dark-primary: "#a7bfff"
  dark-primary-hover: "#cbd8ff"
  dark-success: "#b9d0a8"
  dark-warning: "#efc493"
typography:
  body:
    fontFamily: "NUTN UI TC, sans-serif"
    fontSize: "16px"
    lineHeight: 1.7
  editorial:
    fontFamily: "NUTN Editorial TC, Songti TC, PMingLiU, Georgia, serif"
    fontWeight: 600
rounded:
  sm: "12px"
  md: "16px"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "#fffaf2"
    rounded: "{rounded.sm}"
    padding: "7px 20px"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text}"
    rounded: "{rounded.sm}"
    padding: "7px 20px"
---

# Design System: NUTN 修課規劃

## Overview

**可操作的修課筆記。** 學生在桌面工作區核對真實修課紀錄、探索公開課程、比較課程、建立候選學期，最後由本人確認保存。參考 [Ohm Design](https://design.ohmmmm.com/) 的清楚控件層級和 [Kevin Ngo](https://kevintngo.com/) 的溫暖留白與編輯感；只借用設計原則，不複製元件、藝術素材或字型。Vue 3 與無樣式 ui-sdk 提供互動語意，本站 CSS 定義外觀。

## Colors

淺色以奶油米畫布、象牙白表面與深咖啡文字承載閱讀。深粉筆藍標示主要操作、連結與焦點，與深色的粉筆藍同一色相；淺藍灰和暖桃色用於區分面板。深色借用 [Awesome UI SDK](https://awesome-ui-sdk.dev/) 的炭黑紙面、暖白墨色、石墨線與粉筆藍。頁名以馬克筆標示，鉛筆線用於目前分頁與主要段落。成功、待確認與失敗各有文字標示。色彩由 `frontend/src/styles/tokens.css` 定義。

## Typography

正文、表單、按鈕、課名及數據使用自行託管的 NUTN UI TC（Zev Hei TC F 版子集，中英文同一套字型）。字級只用 `tokens.css` 的六個角色：`--text-xs` 13px 註記、`--text-sm` 14px 次要說明、`--text-md` 16px 正文、`--text-lg` 18px 區段標題、`--text-xl` 22px 面板標題、`--text-2xl` 26px 頁內主標；行高用 `--leading-body` 1.7 與 `--leading-tight` 1.4，字重只用 400／600／700。輔助說明以 `--muted` 與較小字級退後，不另加標籤。頁名、總覽的「從修課進度走到下學期安排」與方向探索的「和 Agent 探索課程方向」使用 NUTN Editorial TC 600；這是源流明體台灣字形版的小子集，其他標題和儀表數據維持無襯線。正文閱讀寬度約 72ch，學分與學期採 tabular numerals。字型來源、授權和缺字 fallback 見 `frontend/public/fonts/README.md`。

## Layout

筆記標記用在需要辨認位置的地方。課程探索用色塊與雙筆觸標出目前入口；畢業進度把目前資料和建議下一步放在一起；修課計畫以鉛筆線分隔候選和保存區。方向探索從自由輸入開始，主題捷徑可略過。資料來源提供分類跳轉，總覽的下一步集中在概況下方。

桌面工作區採內縮的藍灰側欄與奶油色畫布。總覽用暖桃色標示 Agent 對話區，以藍灰區分修課紀錄、以奶油白承載已保存計畫。沿用面板本身的色彩與間距區分內容，減少外框和重複的說明。這輪的配色與布局參考 [Code and Chill 的音樂儀表板影片](https://www.threads.com/@_code_and_chill_/post/Df4sWAYj-Qr)。

桌面側欄與頂列維持目前頁名和任務導航；總覽先顯示跨頁 Agent 輸入與個人概況，其他頁保留同一對話入口。課程先選單門再提問，比較為獨立的 2–4 門任務；畢業進度按未匯入、待確認與可規劃狀態提供下一步；規劃依設定、候選核對、人工保存、保存後讀回排序。來源連結、適用學期與未核定限制靠近結果，未支持的回答不顯示成成功。

## Elevation & Depth

課程卡、摘要、比較與表單用細線與留白形成層次，不堆疊邊框和陰影。柔和浮動陰影只給跨頁 Agent 等需要與頁面分離的表面。背景、焦點、選取色與捲軸跟隨主題。動態採約 180ms 的短轉場，不做整頁進場或持續裝飾；`prefers-reduced-motion` 直接顯示最終狀態。

## Shapes

操作使用 12px 圓角、約 40px 可見高度、7px 垂直與 20px 水平內距，讓文字周圍寬而不厚；保留鍵盤焦點及足夠點擊範圍。面板使用 16px 圓角。`corner-shape: superellipse(1.5)` 只做支援瀏覽器的角型精修，普通 `border-radius` 為 fallback，不使用遮罩裁切焦點。

筆記風格採略微錯開的雙筆線與不封口邊角。`.notebook-frame` 用在跨頁 Agent 和總覽導讀，次要按鈕沿用同一筆框；SVG 以九宮格切片保留角落比例，不拉粗筆觸。密集課程資料、表格與輸入框維持平整。筆框不改變控制項的點擊範圍，裝飾層使用 `pointer-events: none`。

## Components

- **鉛筆底線**：一般文字連結在 hover／鍵盤焦點顯示，側欄目前頁面持續顯示；保留原本的鍵盤焦點框。
- **紙膠帶**：方向探索的開場標題使用一小段斜貼膠帶，作為筆記標記，不覆蓋文字、不重複鋪滿卡片。
- **素描月亮**：主題切換使用輪廓與短排線，維持原有 switch 語意與狀態標籤。
- **雙主題筆觸**：`--notebook-frame`、`--notebook-underline` 與 `--tape` 提供淺暗版本；原創 SVG 位於 `frontend/public/notebook-*.svg`，未複製參考站素材。這些裝飾直接顯示，不加入循環動畫。

主要按鈕為實色、次要為細框、輕量操作以連結或文字按鈕呈現；清除／拒絕不能借成功綠色。輸入與選單用低彩度表面、1px 邊框及明確焦點；placeholder 和停用態仍須可辨。共用尺寸使用 `--control-*`，避免各頁重訂高度。User 顯示必要來源與限制；Dev 才顯示執行軌跡、模型用量與工具細節，Dev 不是權限邊界。焦點、載入、空結果、錯誤、停用、成功及待確認均須有可讀文字和鍵盤路徑。SVG 操作圖示維持一致線條，不以 emoji 代替。

## Do's and Don'ts

- 官方課綱、112 規則部分核對與歷年開課有不同適用範圍；不宣稱完整畢業核定或保證未來開課。
- iSTU 由本機服務連接，驗證碼由本人輸入，取得清單須預覽後確認取代；未知修課狀態不計入通過。
- Gemini 使用範圍在啟用前明示；修課明細與已保存計畫不送模型。真正寫入記憶或計畫均保留人為批准／保存。
- 不顯示虛構的學生身分、學分或完成率；不把 Dev 模式當權限開關。
