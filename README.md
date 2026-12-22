# 🎓 NUTN 資工系課程理解與畢業規劃 Agent

> 讓大二後的資工系學生在同一個服務中整理修課進度、探索或釐清方向、比較有來源的課程資訊，再決定下一步學習與是否安排修課計畫。

🎬 **[觀看 Demo 影片（約 3 分鐘）](Agentic%20AI%20Final%20Demo.mp4)**：依期末簡報的 9 個示範步驟錄製，包含畢業學分、離題問題、機器人課程推薦、評分標準問答、證據不足時停止作答、排課並保存下載、批准後記住興趣、拒絕代送選課，以及學號遮蔽。影片中的 Gemini 為即時呼叫，等待時間已快轉；修課紀錄為虛構示範資料。

## 專案資訊

| 項目 | 內容 |
| --- | --- |
| 題目 | NUTN CS Course & Graduation Planner Agent |
| 專案階段 | Week1~14 已完成並驗證 |
| 組別 | 第一組 |
| 組員 | 鄭珽升 S11259043、葉芢杰 S11259041 |
| 專案分工 | 鄭珽升：目前版本的開發、功能整合、單元測試。葉芢杰：整合測試、失敗案例分析、計畫 A/B 比較。 |
| 期末報告 | [期末簡報（PDF）](assets/Agentic%20AI%20Final.pdf) |
| 最新測試結果 | [學生流程與 LIVE 狀態](docs/student-workflow-validation.md) |
| 功能導覽 | [文件導覽](docs/README.md) |

### 從選課問題到帶走一份計畫

左側的課程顧問可跨頁接續對話。右側有「我的首頁」、「探索課程」、「修課計畫」與「畢業進度」。從首頁開啟探索筆記，在設定裡查資料來源。按 `Ctrl + \`（macOS 用 `⌘ + \`）可收合或展開對話。

| 系統畫面（點圖放大） | 學生可以怎麼做 |
| --- | --- |
| [![我的首頁：學分進度與下一步建議](assets/demo-overview.png)](assets/demo-overview.png) | **1. 從一個問題開始**<br>想知道圖學和資料探勘哪門更適合自己？點左側「比較兩門課」，直接進入課程比較區。 |
| [![計算機圖學與資料探勘的課綱比較](assets/demo-course-comparison.png)](assets/demo-course-comparison.png) | **2. 對照兩門課**<br>並排閱讀課綱、評量方式和來源。可下載比較結果，或在顧問欄按「試排計算機圖學」。 |
| [![候選學期與待確認事項](assets/demo-plan-detail.png)](assets/demo-plan-detail.png) | **3. 檢查候選計畫**<br>設定學期數和學分上限，按「用目前設定試排」。必修課會依 112 課程架構表排在對應的上、下學期。檢查安排後按「去確認並命名」。預覽不會自動保存，也不代表學校一定開課。 |
| [![已保存計畫與下載按鈕](assets/demo-plan-management.jpg)](assets/demo-plan-management.jpg) | **4. 保存並帶走**<br>為計畫命名並按「保存計畫」。之後能從「我的首頁」重新開啟，或按「下載計畫」取得 Markdown 檔，帶去和導師討論。 |

畫面使用獨立的示範帳戶與合成修課資料，不含真實學生紀錄。

### 📚 GitHub 閱讀入口

| 教授想看什麼 | 文件／展示 | 驗證證據或閱讀重點 |
| --- | --- | --- |
| 各週實作統整（Week04–Week14） | [各週實作：問題、設計、證據與限制](docs/course-alignment.md) | 每週以引導問題說明設計理由，附流程圖、A/B 比較、測試與 artifact，並記錄失敗案例與目前限制。 |
| 目前系統如何分工 | [系統架構](docs/architecture.md)、[互動架構圖](docs/architecture-overview.html) | Orchestrator、Multi-Agent、LangGraph RAG、Tool Call、Memory 與 Safety。 |
| 畢業規則與個人資料界線 | [112 入學規則](docs/graduation-requirements-112.md) | iSTU 快照沒有通過狀態；自填通過狀態只作自述小計，兩者都不是校方採認。 |
| 實際操作與桌面畫面 | [Demo 影片](Agentic%20AI%20Final%20Demo.mp4)、[學生流程驗證](docs/student-workflow-validation.md) | 使用者／Dev 介面與操作證據；截圖不是完整 benchmark。 |
| 自動檢查 | [GitHub Actions CI](.github/workflows/ci.yml) | FastAPI 測試、Vue lint/format、Vitest、型別檢查與 production build。 |

## 各週實作

各週（Week04 RAG 到 Week14 Safety）的設計理由、執行比較、驗證證據與失敗案例統一整理在 [docs/course-alignment.md](docs/course-alignment.md)。Week14 的七項伺服器端防護與威脅模型見其中的 [Week14 - Safety and Guardrails](docs/course-alignment.md#week14---safety-and-guardrails)。

## 📌 Problem

大二後開始選擇學習方向時，學生可能已有目標，也可能還不知道自己喜歡什麼。畢業規定、課程資料與個人修課紀錄分散在不同來源；學生得先整理進度，再理解課程內容、釐清興趣，才能決定下一步。即使暫時沒有要排課，也需要把困惑與可行的探索行動說清楚。

## 👤 Target User

主要使用者是大二後的 NUTN 資工系學生，包含已有方向、需要安排課程的人，以及尚未確定方向、需要探索的人；本專案不假設其他系學生有相同需求。

## 📖 User Story

> 身為大二後的 NUTN 資工系學生，無論我已有方向或仍在探索，我希望在同一個服務中匯入修課紀錄、釐清興趣與目標，根據可追溯的資料比較課程，選擇下一步學習，並在需要時安排與保存修課計畫。若我還沒準備好選課，能釐清自己的困惑、留下反思或找到具體下一步，也是一個有價值的探索結果。

產品目標是從個人進度、方向探索、課程比較到計畫保存形成連續流程；不要求每次探索都產生固定方向或計畫。候選課程排入學期或計畫保存，是規劃流程的主要成功結果，並非正式選課。

## 🤖 Agent Necessity Test

### 誰遇到這個問題？

大二後開始考慮學習方向的 NUTN 資工系學生：有人已選定領域，需要找合適課程並安排學期；有人仍不確定，需要藉由對話和課程資訊探索。

### 目前痛點是什麼？

系上畢業要求、課程與學程資料、通識資訊和個人已修學分分散在不同來源。學生得先自行整理，才能比對進度；課名與課綱也未必能直接回答「我適合學什麼、下一步做什麼」。歷年開課資料或學長姐經驗可以補充判斷，但來源與可信程度需要分開標示。

### 需要哪些資料或工具？

- 資工系各入學年度適用的畢業規定、必修／選修分類與學程要求
- 系上課程清單、課程大綱及課程公告；過往開課紀錄可用來整理歷史開課情形，但資料年限與完整性仍待確認
- 學生授權取得或自行整理的修課紀錄、興趣與規劃偏好；iSTU 本機匯入已於 11/10 真實取得並核對 58 筆、7 個學期，仍需學生逐筆確認通過狀態
- 若課綱有明列，再整理每週主題、評量方式或期末成果；沒有寫明的內容不補成事實
- 學長姐分享可作為經驗參考，但須標明是個人回饋，不與官方課綱混為一談

### Why might an Agent help?

學分加總、必修檢查與條件篩選應由明確規則處理。Agent 可能有幫助的地方，是依學生已有方向或仍在探索的狀態，協助釐清興趣與目標、整理有來源的課綱主題、比較課程並指出不確定之處。對話品質與學生效益仍需實際驗證；單純查連結或篩選固定欄位可由一般介面處理。

### Could deterministic software solve this better?

畢業學分計算、必修檢核和課程篩選應優先用可重現的程式規則；Agent 的價值仍須驗證：它能否在學生未必有明確目標時，根據有來源的課綱幫助釐清問題、理解並比較課程，形成學生自己認可的下一步。

## 🧩 Project Scope

### 目前已有功能

- [x] 先聚焦 NUTN 資工系與一個入學年度，整理適用的畢業要求、課程分類與學程資訊。
- [x] 在同一服務中取得或匯入學生授權的修課紀錄，呈現已整理、待確認與尚未安排的要求。
- [x] 建立系上課程資訊卡，整理學分、必修／選修、所屬學程，以及課綱明載的每週主題、評量或成果。
- [x] 若取得足夠的歷年開課資料，呈現過去開課情形與資料涵蓋範圍；不宣稱能保證未來開課。
- [x] 以「學期」為單位整理候選修課計畫，納入必修要求及學生自選的系選修、通識學分需求；不預測每週上課時段。
- [x] 對課綱或資料做整理時保留來源，並把官方資料、學生輸入與學長姐經驗分開標示。
- [x] 讓學生透過探索對話釐清興趣或暫定目標，並自行確認作為比較條件；可在尚無確定方向時先留下反思或下一步，不替學生判定應走推甄、考研或就業。

### 實作不包含

- 代替學生送出申請、選課或活動報名。
- 取代學校正式公告與行政人員的判定。
- 預測教師嚴格程度、課程難度或是否容易取得學分，或把學長姐個人評價當成客觀結論。
- 以往年上課時段推測未來課表，或把歷年開課情形當作下學期的保證。
- 根據班級排名或競賽經歷估算推甄錄取率、替學生決定升學路線。

## 🔗 相關系統

| 系統 | 用途 | 連結 |
| --- | --- | --- |
| 系所網站 | 系上畢業要求、必修／選修與學程資訊、課程主題 | [開啟網站](https://csie.nutn.edu.tw/curriculum) |
| Ecourse | 課程資訊與通識課程查詢 | [開啟網站](https://ecourse.nutn.edu.tw/)  |
| iSTU | 學生自行核對已修課程、學分與成績 | [開啟網站](https://academics.nutn.edu.tw/iSTU/) |

## 💬 預計支援的使用情境

```text
我是資工系升大三，依我目前修過的課，還有哪些系上必修、系選修學分或學程要求要安排？
我還不確定喜歡哪個領域；從我修過的課與感興趣的主題看，可以先探索哪些問題或課程？
「計算機圖學」的課綱列了哪些主題與期末成果？
這門課的歷年開課紀錄涵蓋哪些學期？
我想比較兩門課，選一門放進下學期候選計畫；如果還不能決定，先記下我需要查證什麼。
```

## 🧭 技術架構與驗收

### Dev 執行紀錄

在設定開啟「Dev 開發模式」，操作後按頂列的「執行紀錄」。左側可回看本分頁最近 30 次已追蹤的 API 請求與狀態，右側依本次回應顯示各項紀錄，並用長條比較各專家或節點的耗時。對話與課程回答裡的「在執行紀錄查看」會直接開啟該筆紀錄。重新整理、關閉 Dev 或按「清除紀錄」就會清空。JSON 僅匯出摘要，略過提問、興趣文字與工具參數值。Dev 裡聊天的 Gemini 開關會同時帶動課程問答與方向探索；要比較單一功能時，再到該頁切換。

| 示範 | 可以核對的內容 |
| --- | --- |
| [課程問答](assets/demo-dev-tools.png) | 執行節點、RAG 覆蓋率與本次 Run ID |
| [工具與安全](assets/demo-dev-safety.png) | Host 讀取課程、參數檢查、個資遮蔽與證據檢查。Host 呼叫不代表 Gemini 自主選用工具。 |
| [中央分工](assets/demo-dev-team.png) | 各專家的狀態、耗時、模型請求次數、修課紀錄與興趣的讀取結果。拒絕的要求會列在 Safety。 |
| 學期試排 | 試排的學期與課程數、規則檢查結果，以及尚未寫入計畫 |
| [記憶時間軸](assets/demo-dev-memory.png) | 從讀取、提案到人工批准後的版本變更。在紀錄裡展開「記憶時間軸」查看。 |
| [規劃流程](assets/demo-dev-workflow.png) | LangGraph 節點與停止原因。續跑時以流程編號串接不同請求。 |

**課程顧問**　啟用 Gemini 後，說說想做的作品。顧問會整理學習目標並查課綱；Gemini 會知道候選課程中哪些你已修過，改推其他課，本機再核對一次修課紀錄。系上歷年開過、但本學期沒有課綱的選修課（如平行計算），也會列出曾開課的學期。可以說「試排剛剛推薦的那門」查看預覽，或先記下行動，之後從「我的學習任務」接著聊。試排不會保存。

啟動服務後，用 Edge 驗證推薦與試排。此測試會呼叫 Gemini，使用本機修課狀態，前提為計算機圖學已通過、資料探勘可試排。

```sh
uv run --locked python scripts/verify_guided_advisor.py --live
```

前端建置後，可用 Edge 和隔離的合成資料驗收六項功能。加上 `--live` 會使用 ADC 呼叫 Gemini。

```sh
uv run --locked python scripts/verify_dev_browser.py --channel msedge --live
```

前端、RAG、Tool Use、MCP 與編排執行器見[架構文件](docs/architecture.md)，Week04–Week14 驗收證據見[各週實作](docs/course-alignment.md)；詳細流程與測試 artifact 見上方 GitHub 閱讀入口。

### 環境與重現步驟

需要預先安裝 Python 3.10 以上，以及開發工具 [uv](https://docs.astral.sh/uv/)、[Vite+](https://viteplus.dev/guide/)、[pnpm](https://pnpm.io/installation) ，以下示範 Windows Powershell 的安裝指令：

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
irm https://get.pnpm.io/ps1 | iex
irm https://vite.plus/ps1 | iex
```

依照以下步驟即可在 [http://127.0.0.1:8765/](http://127.0.0.1:8765/) 訪問服務：

```powershell
# 在專案根目錄安裝後端依賴
uv sync --locked

# 在 frontend/ 安裝並建置前端
vp install --frozen-lockfile
vp run build

# 回到專案根目錄啟動服務
uv run --locked python -m nutn_agent.web

# 在 frontend/ 啟動前端開發模式進行開發預覽
vp dev --host 127.0.0.1

# 完整驗收指令
uv run --locked python scripts/verify_dev_browser.py --channel msedge --live
```

> Gemini API 由後端透過 Google Cloud/ADC 呼叫。複製 `.env.example` 為未追蹤的 `.env`，填入 `GOOGLE_CLOUD_PROJECT`，並依環境設定 `GOOGLE_CLOUD_LOCATION`、`GEMINI_MODEL`；預設模型為 `gemini-3.8-flash`。
>
> 也可改用 Google AI Studio 的 API key：在 `.env` 設定 `GEMINI_BACKEND=api_key`、`GEMINI_API_KEY`，模型由 `GEMINI_API_MODEL` 指定（預設 `gemini-helium`），思考程度由 `GEMINI_THINKING_LEVEL` 指定（預設 `minimal`）。請使用已開通付費的專案：免費層每天次數很少，內容也可能被 Google 用來改善產品。

## 📦 Resources

- [UI SDK](https://ui-sdk.dev/)
- [UISets](https://uiset.dev/)
- [uispace](https://uispace.dev/)
- [impeccable](https://github.com/pbakaus/impeccable)
- [unslop](https://github.com/heydamir/unslop)
- [taste-skill](https://github.com/leonxlnx/taste-skill)
- [emilkowalski/skills](https://github.com/emilkowalski/skills)
- [Keyline Icons](https://keylineicons.com/)
