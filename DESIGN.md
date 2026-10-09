---
name: NUTN 資工系課程理解與畢業規劃 Agent
description: 灰白與炭黑雙主題的課程探索工作區
colors:
  primary: "#343b46"
  primary-hover: "#202329"
  primary-soft: "#e9ecf0"
  background: "#f5f6f8"
  surface: "#ffffff"
  text: "#202329"
  text-secondary: "#5c6470"
  border: "#dce0e5"
  success: "#425b3b"
  success-soft: "#eaf0df"
  query-success: "#34744c"
  query-error: "#b23c39"
  warning: "#8a4827"
  warning-soft: "#f7e6d6"
  dark-background: "#191817"
  dark-surface: "#242220"
  dark-text: "#ececee"
  dark-secondary: "#b0b2b8"
  dark-border: "#444447"
  dark-primary: "#e3e4e8"
  dark-primary-hover: "#ffffff"
  dark-primary-soft: "#323234"
  dark-success: "#c0d3a7"
  dark-success-soft: "#263d2a"
  dark-warning: "#edbb91"
  dark-warning-soft: "#413023"
typography:
  body:
    fontFamily: "Geist, LINE Seed TW, Microsoft JhengHei, sans-serif"
    fontSize: "16px"
    lineHeight: 1.7
  headline:
    fontFamily: "Geist, LINE Seed TW, sans-serif"
    fontSize: "20px"
    fontWeight: 700
  course-title:
    fontFamily: "Geist, LINE Seed TW, sans-serif"
    fontSize: "20px"
    fontWeight: 700
  logo:
    fontFamily: "Geist, LINE Seed TW, sans-serif"
    fontSize: "26px"
    fontWeight: 700
  label:
    fontFamily: "Geist, LINE Seed TW, sans-serif"
    fontSize: "12px"
  data:
    fontFamily: "Geist, LINE Seed TW, sans-serif"
rounded:
  sm: "4px"
  md: "8px"
components:
  button-primary:
    backgroundColor: "{colors.text}"
    textColor: "{colors.surface}"
    rounded: "{rounded.sm}"
    padding: "10px 16px"
  button-primary-dark:
    backgroundColor: "{colors.dark-primary}"
    textColor: "{colors.dark-background}"
    rounded: "{rounded.sm}"
    padding: "10px 16px"
---

# Design System: NUTN 資工系課程理解與畢業規劃 Agent

## Overview

**Creative North Star: "可操作的修課筆記"**

淺色使用灰白與炭灰文字；深色使用炭黑與淺灰文字。介面以課程資訊、提問、答案和來源為中心，字體使用 Geist 與 LINE Seed TW。表面平整，利用線條和留白分隔工作區。

**Key Characteristics:** 灰白與炭黑雙主題、可比較的課程索引、平面導覽、直接提問、來源可追溯、漸進展開的進階資訊。

## Colors

淺色主要按鈕使用深炭灰，深色主要按鈕使用淺灰。成功與失敗各有獨立的前景／背景組合，狀態也以文字表達。

**The Semantic Color Rule.** 元件使用 `frontend/src/styles/tokens.css` 的語意變數。主題切換以 aria-label 與 aria-checked 提供輔助技術語意；切換後保存在 `nutn-color-theme`，停用儲存時仍可切換。

## Typography

內文英文字母、數字使用 Geist，繁體中文使用 LINE Seed TW。Topbar 頁面圖示與標題桌面 20px、手機標題維持 17px；桌面品牌「NUTN 畢業規劃」置中於 Topbar，手機品牌保留在側欄。自帶 WOFF2 僅包含 Geist variable 與 LINE Seed TW Regular／Bold，來源與授權保存在 `frontend/public/fonts/`。

分頁名稱只在 Topbar 顯示，不在內容區重複大標題；課名桌面 20px、手機 18px，課程問答區標題為 18px。內文、回答與輸入文字為 16px，說明及操作文字 12–14px。學分、學期與 RAG 分數使用 tabular numerals。回答行高 1.95、最大寬度 72ch。

## Layout

桌面導覽寬度 216px，1190px 以下縮至 208px，960px 以下隱藏。桌面側欄不顯示品牌文字；收合按鈕位於側欄內，收合後留下可重新展開的 64px 導覽軌。Topbar 以導覽圖示搭配頁面標題，側欄項目使用圖示與文字標籤。PDF 版面在桌面保留左側導覽、頁面標題列與主要內容區；總覽內容置中，課程探索桌面採三欄課程卡片。畢業進度的學分摘要位於頁面內容上方，修課計畫的學期摘要位於計畫表單上方。課程卡片使用原生 radio 鍵盤語意。

課程探索在 961px 以上採三欄卡片，較窄版面轉為直向課程清單；手機保留課名、類別、學分、學期與選取狀態。五個使用者分頁為總覽、畢業進度、修課計畫、課程探索與方向探索。手機內容依單欄閱讀，操作順序與表單順序一致；開發資料來源只在開發模式顯示。桌面課程問答與輸入區沿內容寬度展開，答案仍限制為 72ch；較窄版面問答區最大寬度 960px，輸入最大寬度 72ch。RAG 明細可展開，表格可單獨水平捲動。

主要說明、查詢狀態與來源採至少 14px，執行紀錄採 13px；課名使用既有 Bold 字重強調。回答出現時以 180ms 淡入銜接載入狀態，不移動文字；減少動態偏好下停用動畫。

## Elevation & Depth

課程與導覽使用單線分隔，不使用陰影。導覽列以文字和功能圖示辨識入口，目前頁籤用底色及粗體標示；已開放與開發中功能以留白和細線分組，移除雙層票券框線及無資訊用途的花飾。表單保留輸入邊界，檢索紀錄保留可展開的細框。手機側欄展開時以背景遮罩區分互動範圍。

## Shapes

操作使用小圓角，提問區及開發中框使用中圓角。一般文字區不包卡片；SVG 只用作一致線寬的操作圖示。

## Components

換課時清空上一門課的問題並提供可見與讀屏提示；重選同一門課不清空，重整恢復的問題也保留。索引上方的「開始詢問」移到問答標題並聚焦，不自動送出；查詢期間停用換課。問題與選課的分頁暫存和修課規劃的本機保存分開說明，後者不在重整後自動載入。一般模式的讀屏狀態使用白話，開發展示模式才使用工具名稱。

導覽的目前分頁以底色和 `aria-current` 標示；未完成分頁保留開發中說明與返回連結。切換分頁保留本次回答。

頂部提供可見文字為「Dev」、讀屏標籤為「Dev 開發模式」的 switch，使用原生 button 搭配 switch 語意，預設為關閉，啟用時以綠色呈現。切換偏好維持目前分頁 session；切換模式保留記憶體中的結果，只顯示最近一次讀取或寫入的細節，不累積紀錄。一般答案、引用來源與使用者需要的操作資訊維持可見；檢索技術細節、執行紀錄及開發資料來源僅在開發模式顯示。此顯示偏好不改變 API 或驗證方式。

回答以原始輸出已有的段落、標題、清單及粗體呈現，不額外推測分類或新增事實。所有答案內容以文字節點建立，不把模型文字當 HTML 插入。引用顯示編號與課綱位置，片段 ID 保留在檢索明細；複製仍保留原始答案與來源網址。Gemini 左右切換的框外說明指出：不使用時直接整理證據；使用時依同份證據生成說明並使用 GCP 額度。

證據不足時保留拒答，不生成局部答案；另列出目前候選片段涉及的面向及本次缺口，提供改問按鈕與官方課綱入口。改問只帶入草稿，不自動送出；片段存在不代表原問題已回答，也不將缺口當成課程沒有該內容。範圍外問題則說明目前只支援已收錄課程，並提供範圍內問題。

草稿以 sessionStorage 的版本化資料保存這個分頁的問題與課程選取，不儲存答案、模式或對話歷史。重整恢復時預設不使用 Gemini，不自動查詢；可清除草稿。僅接受目前課程及 500 字內問題，損壞資料或瀏覽器禁止儲存均不阻擋問答。清除草稿在請求期間停用，避免回應與清除操作衝突。

輸入框內僅有「你的問題」與 textarea；外側以左右分段 radio 切換 Gemini，並放置「送出查詢」。問題範例僅帶入文字。請求中停用輸入、模式與範例按鈕，以骨架顯示進度。成功時框線為綠色，失敗為紅色；修改問題或模式時重設。狀態另由隱藏的 live region 提供輔助技術，不在答案上方放 debug 標籤或重複問題。成功直接呈現答案與來源，原因保留在 RAG 紀錄；失敗保留可讀原因與重試／修改入口。淺色框線綠 #34744c、紅 #b23c39；深色綠 #94c8a2、紅 #f1938d。

手機導覽提供 Escape、Tab 焦點循環和背景 inert。目前分頁使用主題反白色，選取課程以框線、底色與勾選表示。勾線、模式底色與查詢框線用 180ms 短轉場連接操作狀態；問答區保持可見，不使用頁面載入或選課進場動畫。預置頁面提交後的摘要以短淡入回應操作。所有動態尊重 reduced-motion，減少動態時直接顯示最終狀態。主題在樣式載入前套用，避免重整時閃回另一配色。

## Do's and Don'ts

- 新功能沿用同一導覽與標題結構。
- 未實作能力保持明確的開發中狀態。
- 官方事實附來源及適用學期。
- 讓檢索技術細節與讀寫工具軌跡只在開發展示模式顯示；一般引用來源維持可見。
- 內文中文維持 LINE Seed TW、英數維持 Geist；配色切換不更換字型。
- 先讓使用者看見課程及提問，不用大圖或空白展示區推遲操作。
- 不顯示虛構的學生身分、已修學分或畢業完成率。
