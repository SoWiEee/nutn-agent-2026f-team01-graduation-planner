# 🎓 NUTN 資工系課程理解與畢業規劃 Agent

> 讓大二後的資工系學生在同一個服務中整理修課進度、探索或釐清方向、比較有來源的課程資訊，再決定下一步學習與是否安排修課計畫。

🎬 **[觀看 Demo 影片（約 3 分鐘）](Agentic%20AI%20Final%20Demo.mp4)**：一位第一次使用的學生開啟 Gemini，從 Agent 起手問題一路走過方向探索、畢業進度、課綱問答與比較、修課計畫，最後下載與列印自己的計畫。影片中的 Gemini 為即時呼叫，等待時間已快轉；修課紀錄為虛構示範資料。

## 專案資訊

| 項目 | 內容 |
| --- | --- |
| 題目 | NUTN CS Course & Graduation Planner Agent |
| 專案階段 | Week 14 Agent Safety and Risks，威脅模型與伺服器端防護 |
| 組別 | 第一組 |
| 組員 | 鄭珽升 S11259043、葉芢杰 S11259041 |
| 專案分工 | 鄭珽升：目前版本的開發、功能整合、單元測試。葉芢杰：整合測試、失敗案例分析、計畫 A/B 比較。 |
| 最新測試結果 | [學生流程與 LIVE 狀態](docs/student-workflow-validation.md) |
| 功能導覽 | [文件導覽](docs/README.md) |

### 📚 GitHub 閱讀入口

| 教授想看什麼 | 文件／展示 | 驗證證據或閱讀重點 |
| --- | --- | --- |
| 各週實作統整（Week04–Week14） | [各週實作：問題、設計、證據與限制](docs/course-alignment.md) | 每週以引導問題說明設計理由，附流程圖、A/B 比較、測試與 artifact，並記錄失敗案例與目前限制。 |
| 目前系統如何分工 | [系統架構](docs/architecture.md)、[互動架構圖](docs/architecture-overview.html) | RAG、Tool Call、Routing／Chaining、偏好記憶與本機資料界線。 |
| 畢業規則與個人資料界線 | [112 入學規則](docs/graduation-requirements-112.md)、[本機修課紀錄](docs/student-record-import.md) | iSTU 快照沒有通過狀態；自填通過狀態只作自述小計，兩者都不是校方採認。 |
| 實際操作與桌面畫面 | [Demo 影片](Agentic%20AI%20Final%20Demo.mp4)、[Demo 截圖](assets/README.md) | 使用者／Dev 介面與操作證據；截圖不是完整 benchmark。 |
| 資料缺口與後續課程安排 | [資料準備狀態](docs/data-readiness.md)、[後續待辦](docs/next-weeks-backlog.md) | 區分已完成的計畫管理與仍需校方資料的條件，不把候選規劃當成完整畢業審核。 |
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

**目前可用：**修課紀錄可預覽後確認匯入／取代、補充狀態及清除；興趣記憶須批准才寫入。「方向探索」已接入顧問 Skill 與多輪 Gemini 對話，可調整候選排序、排除課程，確認目標後帶到比較與修課計畫；目標隨計畫明確保存。候選計畫預設依規則／資料順序安排，也可由學生確認改為挑選課程優先；兩者仍受歷史開課及學分限制，不是興趣最佳化。iSTU 服務內登入匯入已於 11/10 真實取得 58 筆、7 個學期，逐學期課名及學分均與現有正確紀錄一致；本人在服務內完成圖形驗證，取得後仍須確認才取代。耐久 Gemini 對話與多人隔離仍待開發。詳見[本輪驗證](docs/student-workflow-validation.md)、[後續待辦](docs/next-weeks-backlog.md)與[資料狀態](docs/data-readiness.md)。

總覽也可建立並[接續本機學習任務](docs/study-tasks.md)：學生確認排課優先順序後，才帶入候選計畫；行動與回顧另由學生明確保存。這是單使用者任務狀態，不是耐久 Gemini 對話或多人帳號。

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

### MVP 包含

- 先聚焦 NUTN 資工系與一個入學年度，整理適用的畢業要求、課程分類與學程資訊。
- 在同一服務中取得或匯入學生授權的修課紀錄，呈現已整理、待確認與尚未安排的要求；JSON 與 iSTU 登入匯入均可用；本次真實擷取已核對 58 筆、7 個學期。
- 建立系上課程資訊卡，整理學分、必修／選修、所屬學程，以及課綱明載的每週主題、評量或成果。
- 若取得足夠的歷年開課資料，呈現過去開課情形與資料涵蓋範圍；不宣稱能保證未來開課。
- 以「學期」為單位整理候選修課計畫，納入必修要求及學生自選的系選修、通識學分需求；不預測每週上課時段。
- 對課綱或資料做整理時保留來源，並把官方資料、學生輸入與學長姐經驗分開標示。
- 讓學生透過探索對話釐清興趣或暫定目標，並自行確認作為比較條件；可在尚無確定方向時先留下反思或下一步，不替學生判定應走推甄、考研或就業。

### 初期不包含

- 保存學生帳號密碼、繞過人機驗證，或在未經學生確認下匯入／取代個人紀錄；規劃中的 iSTU 匯入若需互動式登入或人機驗證，仍需學生操作。
- 直接登入 Ecourse 或 iOSA 取得個人資料。
- 代替學生送出申請、選課或活動報名。
- 取代學校正式公告與行政人員的判定。
- 預測教師嚴格程度、課程難度或是否容易取得學分，或把學長姐個人評價當成客觀結論。
- 以往年上課時段推測未來課表，或把歷年開課情形當作下學期的保證。
- 根據班級排名或競賽經歷估算推甄錄取率、替學生決定升學路線。
- 將通識課程心得蒐集（包含 Dcard）或校園活動推薦作為 MVP 核心。
- 一次整合 Ecourse、iOSA 等非核心系統。
- 宣稱可以直接判定學生是否符合正式畢業資格。

## 🔗 相關系統

| 系統 | 用途 | 連結 |
| --- | --- | --- |
| 系所網站／課程大綱 | 系上畢業要求、必修／選修與學程資訊、課程主題 | 以 NUTN 資工系公告為準，後續補上核對過的來源 |
| Ecourse／課程選課網站 | 課程資訊與通識課程查詢 | 依 NUTN 校內入口使用；通識是畢業學分的一部分，但不是本專案主軸 |
| iSTU | 學生自行核對已修課程、學分與成績 | [開啟 iSTU](https://academics.nutn.edu.tw/iSTU/) |
| iOSA | 學務相關服務 | [開啟 iOSA](https://student.nutn.edu.tw/iOSA/)；目前不屬於本專案核心流程 |

## 💬 預計支援的使用情境

```text
我是資工系升大三，依我目前修過的課，還有哪些系上必修、系選修學分或學程要求要安排？
我還不確定喜歡哪個領域；從我修過的課與感興趣的主題看，可以先探索哪些問題或課程？
「計算機圖學」的課綱列了哪些主題與期末成果？
這門課的歷年開課紀錄涵蓋哪些學期？
我想比較兩門課，選一門放進下學期候選計畫；如果還不能決定，先記下我需要查證什麼。
```

## 🚧 後續工作方向

下一步依[產品待辦與驗收條件](docs/next-weeks-backlog.md)推進：已可用的 iSTU 匯入持續核對、探索對話與課程比較改善、完整對話持久化與多人隔離，以及學生效益／資料缺口驗證。歷史技術驗收只支持當時測過的能力，不等於整體產品已被驗證。

## 🧭 技術架構與驗收

前端、RAG、Tool Use、MCP 與編排執行器見[架構文件](docs/architecture.md)，Week04–Week14 驗收證據見[各週實作](docs/course-alignment.md)；詳細流程與測試 artifact 見上方 GitHub 閱讀入口。

### 環境與重現步驟

需要預先安裝 Python 3.10 以上，以及開發工具 [uv](https://docs.astral.sh/uv/)、[Vite+](https://viteplus.dev/guide/)、[pnpm](https://pnpm.io/installation) ，以下示範 Windows Powershell 的安裝指令：

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
irm https://get.pnpm.io/ps1 | iex
irm https://vite.plus/ps1 | iex
```

1. 首先在專案根目錄安裝後端依賴：

```powershell
uv sync --locked
```

2. 在 `frontend/` 安裝並建置前端：

```powershell
vp install --frozen-lockfile
vp run build
```

3. 回到專案根目錄啟動服務，再開啟 [http://127.0.0.1:8765/](http://127.0.0.1:8765/)：

```powershell
uv run --locked python -m nutn_agent.web
```

4. 在 `frontend/` 啟動前端開發模式進行開發預覽：

```powershell
vp dev --host 127.0.0.1
```

5. 在 `frontend/` 執行前端檢查：

```powershell
vp check
vp run build
```

Gemini 由後端透過 Google Cloud／ADC 呼叫。複製 `.env.example` 為未追蹤的 `.env`，填入 `GOOGLE_CLOUD_PROJECT`，並依環境設定 `GOOGLE_CLOUD_LOCATION`、`GEMINI_MODEL`；預設模型為 `gemini-3.8-flash`。憑證不放入前端或 Git。

本機 iSTU 匯入需已安裝 Microsoft Edge，並在未追蹤的 `.env` 設定 `STUDENT_ID` 與 `STUDENT_PASSWD`。從「畢業進度 → 個人修課紀錄」連接 iSTU，在同一頁自行輸入學校的圖形驗證碼，再按「送出驗證碼」；後端使用臨時無介面瀏覽器接續登入。取得清單後先預覽、再確認取代；失敗不覆寫原紀錄，詳見[匯入說明](docs/student-record-import.md)。

依 [Google Cloud 官方說明](https://docs.cloud.google.com/docs/authentication/provide-credentials-adc) 建立具備適當權限的 ADC：

```powershell
gcloud auth application-default login
```

在頂端 Agent 開啟 Gemini 後問「計算機圖學是幾學分？」，選擇課程問答即可在課程頁查看回答與官方引用。關閉 Gemini、改問「期末專題一定要用 Unity 做 3D 遊戲嗎？」可重現證據不足的停止畫面。記憶提案的操作見[設計與驗收說明](docs/course-alignment.md#week08---agent-memory)。Dev 模式保留各功能的輸入框與 Gemini 開關，方便比較本機與 Gemini 結果。

[Chrome Modern Web Guidance 改善與驗證範圍](docs/modern-web-guidance-review.md)
