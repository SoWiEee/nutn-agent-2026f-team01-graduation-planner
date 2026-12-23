---
name: NUTN 資工系課程理解與畢業規劃 Agent
description: 溫潤、可核對的課程規劃工作區
colors:
  primary: "#3b5694"
  primary-hover: "#2e4579"
  primary-soft: "#e7ebf4"
  background: "#f7f1e7"
  surface: "#fffbf4"
  surface-subtle: "#fbf6ec"
  text: "#2f2c27"
  text-secondary: "#5f5b54"
  border: "#e4dbcc"
  marker: "#ecd28c"
  success: "#47613f"
  warning: "#7a4c28"
  error: "#9a2f2a"
  dark-background: "#1c1d1b"
  dark-surface: "#262823"
  dark-text: "#f0ede3"
  dark-secondary: "#bfb9ab"
  dark-border: "#4a463d"
  dark-marker: "#5a4a27"
  dark-primary: "#a9badf"
  dark-action: "#52679f"
  dark-success: "#b3cba3"
  dark-warning: "#e6c08f"
  dark-error: "#eea19b"
typography:
  body:
    fontFamily: "NUTN UI TC, Microsoft JhengHei, PingFang TC, sans-serif"
    fontSize: "1rem"
    lineHeight: 1.7
  editorial:
    fontFamily: "NUTN Editorial TC, Songti TC, PMingLiU, Georgia, serif"
    fontWeight: 600
rounded:
  sm: "12px"
  md: "16px"
  lg: "24px"
  pill: "999px"
spacing:
  control: "8px"
  section: "28px"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "#fffbf4"
    rounded: "{rounded.sm}"
    padding: "7px 20px"
  button-primary-hover:
    backgroundColor: "{colors.primary-hover}"
  button-secondary:
    backgroundColor: "transparent"
    textColor: "{colors.text}"
    rounded: "{rounded.sm}"
    padding: "7px 20px"
  button-quiet:
    textColor: "{colors.primary}"
    padding: "7px 8px"
  input:
    backgroundColor: "{colors.surface-subtle}"
    textColor: "{colors.text}"
    rounded: "{rounded.sm}"
  navigation-current:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.primary}"
    padding: "9px 14px"
    rounded: "{rounded.sm}"
---

# Design System: NUTN 修課規劃

## Overview

**Creative North Star: "可操作的修課筆記"**

學生一邊和顧問討論，一邊對照課程、學分和排課結果。米色紙面承接大量文字，藍墨水指出下一步。鉛筆線和螢光筆只標記閱讀位置，讓課名、學期和待確認的變更先被看見。

**Key Characteristics:**

- 左側對話與右側工作區共用一條欄界。
- 每一步只突出一個主要動作。
- 手寫感留在標題與連結，資料保持清晰。

### Notebook marks

鉛筆底線只用在區段標題與連結滑過時。卡片、按鈕和對話欄維持規則圓角。並排卡片共用同一紙色。

## Colors

紙面、卡片、文字與細線構成底色。藍墨水用於主要操作、連結、焦點和當前分頁。深色主題的連結比實心按鈕亮。琥珀色螢光筆只畫在頁面標題。綠、褐、紅分別表示已達成、待核對、失敗；還差的學分是一般資訊，用次要文字色。進度條底色取淡藍墨，沒有進度時也看得見。

## Typography

正文採 NUTN UI TC（Zev Hei TC F 版，英文為其內建的 Mona Sans 調整版），課名和數字沿用無襯線字。裝飾標題可用 NUTN Editorial TC。正文使用 1rem、1.7 行高，按鈕用 0.875rem、1.4 行高。字型來源見 `frontend/public/fonts/README.md`。

## Layout

桌面從 961px 起，品牌對齊左側對話欄，分頁對齊右側內容。拖動欄界時，頂列跟著 `--agent-width` 移動。960px 以下改用窄版配置，頂列維持一行；480px 以下隱藏品牌副標。相鄰控制項留 8px，段落群組留 28px。

對話欄的開場問題排在顧問標題下方，Gemini 說明貼著輸入框。畢業進度在分頁上方列出四類已回報學分與尚差學分。沒有資料的區塊只寫一行說明和連結，虛線空白框留給真正需要放東西的位置。

## Elevation & Depth

同層內容以紙色和細線分隔。卡片用 `--shadow-card`，浮層用 `--shadow-float`，抽屜用 `--shadow-drawer`。深色模式加深陰影。精確值見 `frontend/src/styles/tokens.css`。

## Shapes

按鈕與輸入框共用小圓角，對話窗用中圓角。鉛筆線不取代鍵盤焦點外框。

### Icons

圓線 Keyline Icons（MIT）取自 `frontend/src/icons.ts`。24×24 viewBox，顯示 20px，筆畫 1.75，沿用 currentColor。

## Components

ui-sdk 提供行為、焦點和 ARIA。`app.css` 以 `data-slot` 與 `data-variant` 統一外觀，元件只負責排列。保留 `:not(#v)` 的優先序。

- Button 和 RouterLink 明訂 primary、secondary 或 quiet。主要連結不加鉛筆線，quiet 滑過才加底線。和按鈕排在同一列的連結一律用 quiet，高度、字級與按鈕相同並垂直置中。
- 間距用 4px 倍數，字重只用 400、500、700。時間用 24 小時制（2026年12月22日 07:27），日期統一由 `formatDate.ts` 產生。
- warning 和 danger 只改文字與邊框。
- 整列可點的清單只在名稱畫線，日期與狀態不畫線。同名項目附保存時間，只有例外狀態才加標籤。
- 展開區塊一律用 `UiDisclosure`。放內容區塊時標題是 16px 粗體；放依據、來源或執行紀錄時加 `detail`，標題是 14px 灰字。
- 下拉選單一律用 `UiSelect`，勾選框用 ui-sdk 的 Checkbox。欄位、標籤、勾選框和展開標題的外觀只寫在 `app.css`，元件不另訂大小或邊線。
- 內容區的標題分三級：區塊 22px、次區塊 18px、項目 16px。
- 對話窗、檔案輸入、手風琴和表單欄位用 ui-sdk。

### Controls

一般按鈕與欄位至少高 40px。次要按鈕透明底配鉛筆色邊線，滑過時轉淡藍。停用按鈕透明度為 0.55。輸入框使用淡紙底，左右各留 14px，聚焦時邊線變藍。鍵盤焦點使用 2px 外框，向外留 4px。

分頁至少高 46px。滑過時浮出淡紙色，當前頁用 `aria-current="page"`、實色紙底與粗體藍字標示。

### uispace finish

`uispace.css` 將 @uispace/theme 的亮邊、陰影與彈簧動畫映射到本站配色。未分層的樣式優先。snappy 360ms，gentle 473ms，減少動態時歸零，載入圈改為透明度脈動。常用操作不彈跳：分頁與分段指示條 200ms、進度條 240ms、勾選與圓點 160ms，都用 `--ease-out`；鍵盤焦點框直接出現。開發選項放在設定選單。

## Do's and Don'ts

### Do:

- **Do** keep a single filled action per step.
- **Do** preserve a visible keyboard focus ring.

### Don't:

- **Don't** use status colors as decoration.
- **Don't** pair a pencil underline with a straight rule.
