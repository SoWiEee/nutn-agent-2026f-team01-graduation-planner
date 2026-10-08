---
name: NUTN 資工系課程理解與畢業規劃 Agent
description: 暖紙與炭黑雙主題的課程探索工作區
colors:
  primary: "#79582b"
  primary-hover: "#59401f"
  primary-soft: "#ecdfc8"
  background: "#f6eddd"
  surface: "#fffaf1"
  text: "#302d27"
  text-secondary: "#70614c"
  border: "#d3bc97"
  success: "#425b3b"
  success-soft: "#eaf0df"
  warning: "#8a4827"
  warning-soft: "#f7e6d6"
  dark-background: "#191817"
  dark-surface: "#242220"
  dark-text: "#eee3ca"
  dark-secondary: "#b7b39d"
  dark-border: "#625b50"
  dark-primary: "#dbbd84"
  dark-primary-hover: "#ead5a7"
  dark-primary-soft: "#34302a"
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
    fontFamily: "華康手札體W7, DFHannotateW7-B5, LINE Seed TW, sans-serif"
    fontSize: "30px"
    fontWeight: 400
  course-title:
    fontFamily: "Geist, LINE Seed TW, sans-serif"
    fontSize: "20px"
    fontWeight: 500
  logo:
    fontFamily: "Geist, LINE Seed TW, sans-serif"
    fontSize: "44px"
    fontWeight: 400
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

淺色使用暖紙色與黃銅細線；依使用者最新偏好，深色改為帶暖灰調的炭黑、暖金與米色文字，背景不使用純黑。介面以課程資訊、提問、答案和來源為中心；字體依使用者要求維持 LINE Seed TW＋Geist。表面平整，利用線條和留白分隔工作區。

**Key Characteristics:** 暖紙與炭黑雙主題、典雅票券框線導覽、直接提問、來源可追溯、漸進展開的進階資訊。

## Colors

暖褐與暖金用於連結、焦點和重點。淺色主要按鈕使用深墨色，深色主要按鈕使用暖金。成功與失敗各有獨立的前景／背景組合，狀態也以文字表達。

**The Semantic Color Rule.** 元件使用 `frontend/src/styles/tokens.css` 的語意變數。右上角使用無可見文字的太陽／月亮 switch，以 aria-label 與 aria-checked 提供輔助技術語意。未指定偏好時跟隨系統，切換後保存在 `nutn-color-theme`；停用儲存時仍可切換。

## Typography

內文英文字母、數字使用 Geist，繁體中文使用 LINE Seed TW。各分頁大標題使用本機已安裝的華康手札體W7（DFHannotateW7-B5），未安裝時回退 LINE Seed TW；不將使用者提供的 TTC 散布到 repository。Topbar 文字由 12px 提高為 14px。自帶 WOFF2 僅包含 Geist variable 與 LINE Seed TW Regular／Bold，來源與授權保存在 `frontend/public/fonts/`。

頁面標題在手機縮為 26px；課程卡片標題 20px，問答區標題桌面 20px、手機 18px。內文、回答與輸入文字為 16px，說明及操作文字 12–14px。RAG 分數使用 tabular numerals。回答行高 1.95、最大寬度 72ch。

## Layout

桌面導覽寬度 232px，內容最大寬度 1320px；1190px 以下導覽縮至 208px。雙欄課程卡片位於問答區上方，選取後在下方提問。卡片保留原生 radio 的鍵盤語意，視覺隱藏圓點；以底色、外框與左側重點線表示選取，hover 僅改變顏色，不移動或旋轉。

960px 以下收合整個導覽；側欄內所有分頁直接列出，未完成分頁保留「開發中」，不另設收合分類或數量。課程卡片桌面兩欄，680px 以下單欄。手機選取後卡片縮為課名、類別、學分與學期的精簡樣式，仍保留原生 radio；預設問題橫向捲動，減少送出之前的垂直距離。問答區最大寬度 960px，輸入與答案最大寬度 72ch。680px 以下只保留目前分頁的麵包屑，頂列控制項可換行；400px 以下查詢模式及送出按鈕各占一列。修課計畫先呈現表單，再呈現預覽，手機維持同一閱讀及鍵盤順序。卡片不提供人工內容摘要；RAG 明細可展開，表格可單獨水平捲動。

主要說明、查詢狀態與來源採至少 14px，執行紀錄採 13px；課名使用既有 Bold 字重強調。回答出現時以 180ms 淡入銜接載入狀態，不移動文字；減少動態偏好下停用動畫。

## Elevation & Depth

主要區域使用單線及雙細線分隔，不使用陰影。側欄功能採用簡單圓角細框卡片與線稿圖示；目前頁籤用深色底和細內框標示。小型對稱花飾分隔功能導覽與頁尾文案。課程起始與檢索紀錄沿用細框。手機側欄展開時以背景遮罩區分互動範圍。

## Shapes

操作使用小圓角，提問區及開發中框使用中圓角。一般文字區不包卡片；SVG 只用作一致線寬的操作圖示。

## Components

導覽的目前分頁以底色和 `aria-current` 標示；未完成分頁保留開發中說明與返回連結。切換分頁保留本次回答。

頂部提供使用者／開發展示切換，預設為使用者模式，偏好只保存在目前瀏覽器分頁的 session。切換模式保留記憶體中的結果；只顯示最近一次讀取或寫入的細節，不累積紀錄。一般答案、引用來源與使用者需要的操作資訊維持可見；檢索技術細節及讀寫工具執行軌跡僅在開發展示模式顯示。此顯示偏好不改變 API 或驗證方式。

回答以原始輸出已有的段落、標題、清單及粗體呈現，不額外推測分類或新增事實。所有答案內容以文字節點建立，不把模型文字當 HTML 插入。引用顯示編號與課綱位置，片段 ID 保留在檢索明細；複製仍保留原始答案與來源網址。Gemini 左右切換的框外說明指出：不使用時直接整理證據；使用時依同份證據生成說明並使用 GCP 額度。

證據不足時保留拒答，不生成局部答案；另列出目前候選片段涉及的面向及本次缺口，提供改問按鈕與官方課綱入口。改問只帶入草稿，不自動送出；片段存在不代表原問題已回答，也不將缺口當成課程沒有該內容。範圍外問題則說明目前只支援已收錄課程，並提供範圍內問題。

草稿以 sessionStorage 的版本化資料保存這個分頁的問題與課程選取，不儲存答案、模式或對話歷史。重整恢復時預設不使用 Gemini，不自動查詢；可清除草稿。僅接受目前課程及 500 字內問題，損壞資料或瀏覽器禁止儲存均不阻擋問答。清除草稿在請求期間停用，避免回應與清除操作衝突。

輸入框內僅有「你的問題」與 textarea；外側以左右分段 radio 切換 Gemini，並放置「送出查詢」。問題範例僅帶入文字。請求中停用輸入、模式與範例按鈕，以骨架顯示進度。成功時框線為綠色，失敗為紅色；修改問題或模式時重設。狀態另由隱藏的 live region 提供輔助技術，不在答案上方放 debug 標籤或重複問題。成功直接呈現答案與來源，原因保留在 RAG 紀錄；失敗保留可讀原因與重試／修改入口。淺色框線綠 #34744c、紅 #b23c39；深色綠 #94c8a2、紅 #f1938d。

手機導覽提供 Escape、Tab 焦點循環和背景 inert。選取課程後以 220ms 裁切展開問答區，焦點仍留在課程選項；沒有頁面載入進場動畫。模式底色與查詢框線用短轉場連接操作狀態。側欄、卡片 hover、展開與載入動態尊重 reduced-motion，減少動態時直接顯示最終狀態。主題在樣式載入前套用，避免重整時閃回另一配色。

## Do's and Don'ts

- 新功能沿用同一導覽與標題結構。
- 未實作能力保持明確的開發中狀態。
- 官方事實附來源及適用學期。
- 讓檢索技術細節與讀寫工具軌跡只在開發展示模式顯示；一般引用來源維持可見。
- 內文中文維持 LINE Seed TW、英數維持 Geist，大標題使用本機華康手札體W7；配色切換不更換字型。
- 先讓使用者看見課程及提問，不用大圖或空白展示區推遲操作。
- 不顯示虛構的學生身分、已修學分或畢業完成率。
