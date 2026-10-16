---
name: NUTN 資工系課程理解與畢業規劃 Agent
description: 灰白與炭黑雙主題的課程探索工作區
colors:
  primary: "#343b46"
  primary-hover: "#343b46"
  primary-soft: "#eceff2"
  background: "#f6f7f8"
  surface: "#ffffff"
  text: "#202329"
  text-secondary: "#5c6470"
  border: "#e0e4e8"
  success: "#425b3b"
  success-soft: "#eaf0df"
  query-success: "#34744c"
  query-error: "#b23c39"
  warning: "#8a4827"
  warning-soft: "#f7e6d6"
  dark-background: "#1b1e22"
  dark-surface: "#25292e"
  dark-text: "#f0f1f2"
  dark-secondary: "#b0b7c0"
  dark-border: "#3b4148"
  dark-primary: "#f0f1f2"
  dark-primary-hover: "#ffffff"
  dark-primary-soft: "#30363d"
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
  sm: "8px"
  md: "12px"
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

## 2026-10-15：工作介面的字級與密度

本輪以工作目錄現有的 Geist／Adobe 思源黑體及總覽改版為基礎，維持灰白／炭黑的操作型介面。主要任務標題 24px、次層比較標題 22px，手機課程問答標題 20px；方向探索結果的課程資訊使用 14px，桌面內容限制在 960px。

畢業進度六項摘要以桌面三欄、手機兩欄排列，表格沿用既有 rule 邊框 token。總覽主要操作由箭頭的 hover／focus 位移提示前進方向，避免整個按鈕浮起；減少動態模式保留狀態、移除位移。

本輪以合成回應檢查明暗主題與 390／768／1440px，包含方向探索、鍵盤操作課程比較和條件式規劃。畢業頁另以完整的合成修課回應確認載入後狀態、三欄摘要與無頁面錯誤；沒有讀取真實私人修課資料。

## 2026-10-14：規劃與比較介面精修

沿用灰白／炭黑工作區與 Geist／LINE Seed TW。課程比較的選擇清單預設收合，顯示已選數量；展開區使用原生按鈕、aria-expanded 與 inert，避免關閉時仍可聚焦。尺寸轉場參考 [Transitions.dev Card resize](https://transitions.dev/detail.html?t=card-resize) 的連續展開概念，以 240ms grid row 轉場實作；減少動態時直接切換狀態。

多學期候選以學期順序、課程名稱、學分與來源建立層次，待確認／未排入項目可展開；方向探索先顯示課名與理由，再由使用者展開證據。以留白、細分隔線與字級區分內容，移除方向探索重複的標題外框。手機比較表提供橫向捲動提示，分類使用中文標籤；搜尋完成另有簡短狀態提示。

本輪桌面／手機及明暗主題已實際檢查。公開 demo 的個人進度與規劃結果使用合成回應，來源與操作驗證記錄於 assets/README.md。

## Overview

**Creative North Star: "可操作的修課筆記"**

淺色使用灰白與炭灰文字；深色使用炭黑與淺灰文字。介面以課程資訊、提問、答案和來源為中心，字體使用 Geist 與 LINE Seed TW。表面平整，利用線條和留白分隔工作區。

**Key Characteristics:** 灰白與炭黑雙主題、可比較的課程索引、平面導覽、直接提問、來源可追溯、漸進展開的進階資訊。

## Colors

淺色主要按鈕使用深炭灰，深色主要按鈕使用淺灰。成功與失敗各有獨立的前景／背景組合，狀態也以文字表達。

### Obsidian UI 元件參考

2026-10-11 參考 [Obsidian UI 元件展示](https://www.obsidianui.dev/components) 與 [Dashboard Shell](https://www.obsidianui.dev/docs/dashboard-shell) 的深色設計。採用中性深色表面層次、細分隔線、低彩度選取狀態與一致的圓角控制項；保留既有 layout.pdf 的工作區布局、Geist／LINE Seed TW、綠色 Dev 狀態及藍色 Gemini 星芒。不複製展示站的裝飾動畫、純黑背景或範例數據，也不引入 React／Tailwind／Motion 套件。

此輪本機瀏覽器預覽受到網站權限檢查封鎖，尚未驗證新版畫面的桌面／手機呈現；既有 assets 截圖不是這次調整的驗收證據。主題偏好仍由原有切換控制項管理，不強制覆蓋使用者的淺色偏好。

課程篩選以 Vue `CourseFilter` 實作分段選項，視覺參考 Dashboard Shell 的分段頁籤，但語意保持為原生 radio 群組而非內容分頁。Tab 進入、方向鍵選擇，查詢中停用；只改變課程列表，不送出問題、不清除回答。Dev、Gemini 與放大輸入框仍使用既有 Vue 元件。

**The Semantic Color Rule.** 元件使用 `frontend/src/styles/tokens.css` 的語意變數。主題切換以 aria-label 與 aria-checked 提供輔助技術語意；切換後保存在 `nutn-color-theme`，停用儲存時仍可切換。

## Typography

內文英文字母、數字使用 Geist，繁體中文使用 LINE Seed TW。Topbar 頁面圖示與標題桌面 20px、手機標題維持 17px；桌面品牌「NUTN 畢業規劃」置中於 Topbar，手機品牌保留在側欄。自帶 WOFF2 僅包含 Geist variable 與 LINE Seed TW Regular／Bold，來源與授權保存在 `frontend/public/fonts/`。

分頁名稱只在 Topbar 顯示，不在內容區重複大標題；課名桌面 20px、手機 18px，課程問答區標題為 18px。內文、回答與輸入文字為 16px，說明及操作文字 12–14px。學分、學期與 RAG 分數使用 tabular numerals。回答行高 1.95、最大寬度 72ch。

## Layout

桌面導覽寬度 216px，1190px 以下縮至 208px，960px 以下隱藏。桌面側欄不顯示品牌文字；收合按鈕位於側欄內，與 Topbar 圖示垂直置中同列，收合後留下可重新展開的 64px 導覽軌。Topbar 以導覽圖示搭配頁面標題，側欄項目使用圖示與文字標籤，不在導覽項目顯示預置版徽章；未完成能力仍在頁面內容明示。PDF 版面在桌面保留左側導覽、頁面標題列與主要內容區；總覽內容置中，課程探索桌面採三欄課程卡片。畢業進度的學分摘要位於頁面內容上方，修課計畫的學期摘要位於計畫表單上方。課程卡片使用原生 radio 鍵盤語意，官方課綱連結為卡片內獨立操作，不會選取課程。

課程探索在 961px 以上採三欄緊湊描邊卡片，課名與類別同列、學分與課綱學期在下；篩選位於卡片上方，較窄版面轉為直向課程卡片。手機保留課名、類別、學分、學期與選取狀態。五個主要使用者分頁為總覽、畢業進度、修課計畫、課程探索與方向探索；資料來源列於次要導覽，一般使用者可查看公開來源、112 入學規則缺口、開課資料與代碼對照及個人紀錄筆數摘要。手機內容依單欄閱讀，操作順序與表單順序一致。課程問答以全寬說明列、白底輸入框及分隔線下方的回答排列；問題範例位於輸入框左下、圓形送出操作在右下，Gemini 切換位於框外。答案限制為 72ch；RAG 明細可展開，表格可單獨水平捲動。

主要說明、查詢狀態與來源採至少 14px，執行紀錄採 13px；課名使用既有 Bold 字重強調。回答出現時以 180ms 淡入銜接載入狀態，不移動文字；減少動態偏好下停用動畫。

## Elevation & Depth

課程與導覽使用單線分隔，不使用陰影。導覽列以文字和功能圖示辨識入口，目前頁籤用底色及粗體標示；已開放與開發中功能以留白和細線分組，移除雙層票券框線及無資訊用途的花飾。表單保留輸入邊界，檢索紀錄保留可展開的細框。手機側欄展開時以背景遮罩區分互動範圍。

## Shapes

操作使用 8px 圓角，提問區及課程卡片使用 12px 圓角；Dev switch 與小型快捷操作保留圓形／膠囊形。一般文字區不包卡片；SVG 只用作一致線寬的操作圖示。

卡片與 widget 面板採 `corner-shape: superellipse(1.5)`，包括課程卡片、學期摘要、開發工作台、提問面板與放大輸入對話框。保留既有 `border-radius` 作為輪廓尺寸及不支援瀏覽器的普通圓角 fallback；不使用裁切或遮罩，以免截掉焦點框與內容。此為 Apple 風格的角型調整，不宣稱等同 Apple 原生 continuous corner 的幾何形狀。圓形按鈕、switch、篩選選項與輸入控制項不受影響。

## Components

修課計畫的規劃問答沿用既有字型、灰白／炭灰與平面表單。一般介面依序呈現需求、待補欄位、候選清單與公開來源，不顯示框架細節；Dev 才提供開始前的執行器選擇與節點、暫停／恢復紀錄。流程進行中鎖定執行器，不因切換 Dev 而重新查詢。缺資料是真實待續狀態，不產生假的成功結果；錯誤保留已填內容並提供重新開始。補充資料只在本機記憶體中，避免用累積對話樣式暗示永久保存。候選產生與已有的單門課草稿保存分開，不自動寫入。

2026-10-13 五頁整理：總覽以「可使用／準備介面」分組，避免把未完成能力與可操作服務混為一談；畢業進度與方向探索只呈現本次輸入的摘要，不產生核定或推薦。課程探索以選課、提問、回答為主線，暫存與快捷鍵說明收在原生 details；Gemini 額度說明維持可見。修課計畫縮短格式與保存說明，仍明示保存位置、重整不載入及不送出選課。

問答 composer 接上真實請求狀態：執行中、成功回答、證據不足／範圍外、失敗。只有 answered 且有回答內容才顯示成功；修改問題或模式不沿用上次框線。連線與 Gemini 生成失敗提供使用者主動重試，沒有自動重試或寫入重試；Gemini 重試提醒可能額外消耗額度。主題 switch 固定以「深色模式」命名，用 checked 表達狀態。

動態重點是選取狀態與放大輸入區：短轉場、對話框 160ms 小幅展開，無整頁或卡片進場。減少動態偏好下直接顯示最終狀態。放大輸入區保留原輸入的輔助說明關聯；五頁卡片維持 superellipse(1.5)，控制項沿用語意圓角 tokens。

換課時清空上一門課的問題並提供可見與讀屏提示；重選同一門課不清空，重整恢復的問題也保留。索引上方的「開始詢問」移到問答標題並聚焦，不自動送出；查詢期間停用換課。問題與選課的分頁暫存和修課規劃的本機保存分開說明，後者不在重整後自動載入。一般模式的讀屏狀態使用白話，開發展示模式才使用工具名稱。

導覽的目前分頁以底色和 `aria-current` 標示；未完成分頁保留開發中說明與返回連結。切換分頁保留本次回答。

頂部提供可見文字為「Dev」、讀屏標籤為「Dev 開發模式」的 switch，使用原生 button 搭配 switch 語意，預設為關閉，啟用時以綠色呈現。切換偏好維持目前分頁 session；切換模式保留記憶體中的結果，只顯示最近一次讀取或寫入的細節，不累積紀錄。一般答案、引用來源與使用者需要的操作資訊維持可見；檢索技術細節、執行紀錄及開發資料來源僅在開發模式顯示。此顯示偏好不改變 API 或驗證方式。

回答以原始輸出已有的段落、標題、清單及粗體呈現，不額外推測分類或新增事實。所有答案內容以文字節點建立，不把模型文字當 HTML 插入。引用顯示編號與課綱位置，片段 ID 保留在檢索明細；複製仍保留原始答案與來源網址。Gemini 星芒切換的框外說明指出：關閉時直接整理證據；開啟時依同份證據生成說明並使用 GCP 額度。

證據不足時保留拒答，不生成局部答案；另列出目前候選片段涉及的面向及本次缺口，提供改問按鈕與官方課綱入口。改問只帶入草稿，不自動送出；片段存在不代表原問題已回答，也不將缺口當成課程沒有該內容。範圍外問題則說明目前只支援已收錄課程，並提供範圍內問題。

草稿以 sessionStorage 的版本化資料保存這個分頁的問題與課程選取，不儲存答案、模式或對話歷史。重整恢復時預設不使用 Gemini，不自動查詢；可清除草稿。僅接受目前課程及 500 字內問題，損壞資料或瀏覽器禁止儲存均不阻擋問答。清除草稿在請求期間停用，避免回應與清除操作衝突。

使用者輸入 textarea 不提供拖曳調整大小；各輸入框的展開按鈕開啟較大的原生對話框，共用同一草稿及字數上限，Escape 或關閉按鈕返回原控制項焦點，請求期間沿用停用狀態。課程問題範例僅帶入文字；請求中停用輸入、模式與範例按鈕，以骨架顯示進度。成功時框線為綠色，失敗為紅色；修改問題或模式時重設。狀態另由隱藏的 live region 提供輔助技術，不在答案上方放 debug 標籤或重複問題。成功直接呈現答案與來源，原因保留在 RAG 紀錄；失敗保留可讀原因與重試／修改入口。淺色框線綠 #34744c、紅 #b23c39；深色綠 #94c8a2、紅 #f1938d。

手機導覽提供 Escape、Tab 焦點循環和背景 inert。目前分頁使用低彩度底色與粗體，選取課程以框線、底色與勾選表示。Gemini 模式以可點擊的星芒圖示與「開啟／關閉」文字呈現，具有 switch 語意；未選課或查詢中停用，切換不自動查詢。勾線、模式底色與查詢框線用 180ms 短轉場連接操作狀態；問答區保持可見，不使用頁面載入或選課進場動畫。預置頁面提交後的摘要以短淡入回應操作。所有動態尊重 reduced-motion，減少動態時直接顯示最終狀態。主題沿用掛載時讀取的偏好與系統配色。

## Do's and Don'ts

- 新功能沿用同一導覽與標題結構。
- 未實作能力保持明確的開發中狀態。
- 官方事實附來源及適用學期。
- 讓檢索技術細節與讀寫工具軌跡只在開發展示模式顯示；一般引用來源維持可見。
- 內文中文維持 LINE Seed TW、英數維持 Geist；配色切換不更換字型。
- 先讓使用者看見課程及提問，不用大圖或空白展示區推遲操作。
- 不顯示虛構的學生身分、已修學分或畢業完成率。


## 2026-10-16：個人規劃工作流程

- 畢業進度採 960px 閱讀寬度，先呈現待確認要求與下一步，再提供修課明細與規劃偏好。頁內導覽可直接跳到對應工作區。
- 修課紀錄以學期收合；回訪時更新清單與偏好設定不佔據主要閱讀區。手機將課名、學分與來源放在左側，使用者回報狀態保持可見。
- 灰白／炭灰維持主視覺。綠色表示使用者標示通過或保存回饋；琥珀色表示未知、在修與待核對；紅色用於錯誤、未通過及清除操作。文字仍明確說明狀態，色彩不代表正式採認。
- 原生 disclosure 的展開與箭頭提供短暫連續回饋；減少動態時直接顯示最終狀態。計畫中的歷年來源按需展開，比較表在橫向捲動時保留列標題。
