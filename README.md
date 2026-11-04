# 🎓 NUTN 資工系課程理解與畢業規劃 Agent

> 把資工系畢業要求、修課進度與課程資料放在同一個規劃脈絡裡，讓學生看懂課程、比較選項，並安排後續學期的修課方向。

## 專案資訊

| 項目 | 內容 |
| --- | --- |
| 題目 | NUTN CS Course & Graduation Planner Agent |
| 專案階段 | Week 8：Agent Memory Architectures |
| 組別 | 第一組 |
| 組員 | 鄭珽升 S11259043、葉芢杰 S11259041 |
| 專案分工 | 鄭珽升：目前版本的開發、功能整合、單元測試。葉芢杰：整合測試、失敗案例分析、計畫 A/B 比較。 |
| 期中簡報 | [簡報 PDF](assets/midterm-report.pdf) |
| 最新測試結果 | [測試報告與 LIVE 狀態](docs/midterm-test-report.md) |
| 測試案例與備用影片 | [證據索引](docs/midterm-evidence-index.md) |
| 功能導覽 | [文件導覽](docs/README.md) |

### 📚 GitHub 閱讀入口

| 教授想看什麼 | 文件／展示 | 驗證證據或閱讀重點 |
| --- | --- | --- |
| 目前系統如何分工 | [系統架構](docs/architecture.md)、[互動系統總覽](docs/diagrams/system-architecture/system-architecture.html) | RAG、Tool Call、Routing／Chaining、偏好記憶與本機資料界線。 |
| Week 3／4：RAG 回答的根據 | [Baseline Declaration](docs/baseline-declaration.md)、[RAG 概念圖](docs/diagrams/rag-concept.html) | [固定案例與生成比較](artifacts/week03-generator-comparison.json)，包含證據不足時停止。 |
| Tool Call／MCP：工具與寫入確認 | [操作說明](docs/week05-tool-use-mcp.md)、[概念圖](docs/diagrams/tool-call-concept.html) | [呼叫證據](artifacts/week05-tool-use-evidence.json)；讀取與寫入各有檢查，不代表正式選課。 |
| Week 8：偏好記憶與 Dev 檢視 | [設計與驗收說明](docs/week08-agent-memory.md) | [Gemini 課程排序](artifacts/week08-agent-memory-live.json)；[Gemini 記憶批准流程](artifacts/week08-agent-memory-approval-live.json)，涵蓋讀回、排序、更正／撤回提案與批准。 |
| 畢業規則與個人資料界線 | [112 入學規則](docs/graduation-requirements-112.md)、[本機修課紀錄](docs/student-record-import.md) | iSTU 快照沒有通過狀態；自填通過狀態只作自述小計，兩者都不是校方採認。 |
| 實際操作與桌面畫面 | [期中完整 Demo](assets/midterm/full-demo-2026-11-01.mp4)、[Demo 截圖](assets/README.md) | 使用者／Dev 介面與操作證據；影片不是完整 benchmark。 |
| 資料缺口與後續課程安排 | [資料準備狀態](docs/data-readiness.md)、[後續待辦](docs/next-weeks-backlog.md) | 區分已完成的計畫管理與仍需校方資料的條件，不把候選規劃當成完整畢業審核。 |
| 自動檢查 | [GitHub Actions CI](.github/workflows/ci.yml) | FastAPI 測試、Vue lint/format、Vitest、型別檢查與 production build。 |

## 🛠️ Week 8 實作：偏好記憶與 Dev 驗收工具

偏好記憶沿用本機版本化設定。每次開啟「方向探索」，Agent 會受限讀回已確認興趣，供新一輪課程查詢與排序使用。Gemini 可依對話提出新增、更正或撤回提案；使用者在問答結果下方批准後才會寫入，拒絕、模糊或逾期提案都不會改動偏好。「畢業進度」只可編輯計畫預設值，課程興趣不能從設定表單直接改寫或清除。

## 📌 Problem

我在大二下開始想接下來幾年要怎麼修課時，得先自己拼起幾份不同地方的資料：系上的畢業學分、必修與學程課程要看系所資訊；通識課程要到課程／選課網站找；已經修過多少學分則要再到 iSTU 查。資料各自找得到，但開始規劃前，得先手動整理成自己看得懂的進度。

## 👤 Target User

主要使用者是大二下後開始規劃大三、大四修課的 NUTN 資工系學生；本專案不假設其他系學生有相同需求。

## 📖 User Story

> As a NUTN computer science student starting to plan after my sophomore year, I want to organize my graduation requirements and course progress, and compare department courses by their topics, credits, curriculum category, possible outcomes, and past offering records, so that I can make a more informed semester-by-semester study plan.

## 🤖 Agent Necessity Test

### 誰遇到這個問題？

大二下結束後開始安排未來修課的 NUTN 資工系學生，尤其是需要跨網站整理已修學分、畢業要求與系上課程資訊的人。

### 目前痛點是什麼？

系上畢業要求、課程與學程資料、通識資訊和個人已修學分分散在不同來源。學生得先自行整理，才能開始比對畢業進度；即使找到系上課程大綱，也未必能從課名與每週主題看出課程可能培養的能力或成果。歷年開課資料或學長姐經驗或許能補充判斷，但來源與可信程度需要分開標示。

### 需要哪些資料或工具？

- 資工系各入學年度適用的畢業規定、必修／選修分類與學程要求
- 系上課程清單、課程大綱及課程公告；過往開課紀錄可用來整理歷史開課情形，但資料年限與完整性仍待確認
- 使用者自行輸入或整理的已修課程、學分、興趣與規劃偏好
- 若課綱有明列，再整理每週主題、評量方式或期末成果；沒有寫明的內容不補成事實
- 學長姐分享可作為經驗參考，但須標明是個人回饋，不與官方課綱混為一談

### Why might an Agent help?

學分加總、必修檢查與條件篩選應由明確規則處理，不需要交給 LLM。Agent 可能有幫助的地方，是先問清楚學生的年級、已修進度、興趣或想培養的能力，再把課綱中的主題整理成較易理解的說明，並依同一組條件比較課程、指出資料來源與不確定之處。這項價值仍要靠後續原型與使用者回饋驗證；若只是查連結或篩選固定欄位，普通網頁會更直接。

### Could deterministic software solve this better?

畢業學分計算、必修檢核和課程篩選應優先用可重現的程式規則；Agent 的價值仍須驗證：它能否根據有來源的課綱協助學生釐清興趣、理解並比較課程，同時指出資料缺口。

## 🧩 Project Scope

### MVP 包含

- 先聚焦 NUTN 資工系與一個入學年度，整理適用的畢業要求、課程分類與學程資訊。
- 讓學生自行輸入已修課程與學分，呈現已整理、待確認與尚未安排的要求；不連接個人帳號。
- 建立系上課程資訊卡，整理學分、必修／選修、所屬學程，以及課綱明載的每週主題、評量或成果。
- 若取得足夠的歷年開課資料，呈現過去開課情形與資料涵蓋範圍；不宣稱能保證未來開課。
- 以「學期」為單位整理候選修課計畫，納入必修要求及學生自選的系選修、通識學分需求；不預測每週上課時段。
- 對課綱或資料做整理時保留來源，並把官方資料、學生輸入與學長姐經驗分開標示。
- 讓學生自行設定興趣或未來偏好作為比較條件；不替學生判定應走推甄、考研或就業。

### 初期不包含

- 儲存或代為輸入學生帳號密碼。
- 直接登入 Ecourse、iSTU 或 iOSA 取得個人資料。
- 代替學生送出申請、選課或活動報名。
- 取代學校正式公告與行政人員的判定。
- 預測教師嚴格程度、課程難度或是否容易取得學分，或把學長姐個人評價當成客觀結論。
- 以往年上課時段推測未來課表，或把歷年開課情形當作下學期的保證。
- 根據班級排名或競賽經歷估算推甄錄取率、替學生決定升學路線。
- 將通識課程心得蒐集（包含 Dcard）或校園活動推薦作為 MVP 核心。
- 一開始就開發多個系統之間的 API 整合。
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
「計算機圖學」的課綱列了哪些主題與期末成果？
這門課的歷年開課紀錄涵蓋哪些學期？
```

## 🚧 後續工作方向

- 訪談資工系大二下至大四學生，確認「跨來源整理進度」與「看不懂課程內容」是否也是他們遇到的問題。
- 先核對一個入學年度的資工系畢業要求、學程與課程資料，再盤點歷年課程開設紀錄實際涵蓋幾年。
- 以少量課程做課程資訊卡原型，分清楚官方課綱、歷史資料、學生輸入與學長姐經驗。
- 測試 Agent 是否真的比固定篩選介面更能幫助學生理解與比較課程；畢業要求比對仍由明確規則負責。
- 先用學期而非每週時段規劃，並保留來源、不確定性與學生自行確認的步驟。

## 🧭 技術架構與驗收

前端、RAG、Tool Use、MCP、編排執行器與 Week 3–6 驗收證據見[架構文件](docs/architecture.md)；詳細流程與測試 artifact 見上方 GitHub 閱讀入口。

### 期中報告的環境與重現步驟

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
vp build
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
vp exec vue-tsc -b
vp build
```

Gemini 由後端透過 Google Cloud／ADC 呼叫。複製 `.env.example` 為未追蹤的 `.env`，填入 `GOOGLE_CLOUD_PROJECT`，並依環境設定 `GOOGLE_CLOUD_LOCATION`、`GEMINI_MODEL`；預設模型為 `gemini-3.8-flash`。憑證不放入前端或 Git。

依 [Google Cloud 官方說明](https://docs.cloud.google.com/docs/authentication/provide-credentials-adc) 建立具備適當權限的 ADC：

```powershell
gcloud auth application-default login
```

操作時先開啟 `/courses`、選擇計算機圖學，開啟 Gemini 後問「計算機圖學是幾學分？」並查看回答與官方引用。關閉 Gemini、改問「期末專題一定要用 Unity 做 3D 遊戲嗎？」可重現證據不足的停止畫面。記憶提案的操作見[設計與驗收說明](docs/week08-agent-memory.md)，畫面與影片見[證據索引](docs/midterm-evidence-index.md)。

在應用程式原始碼已 commit 後，可重跑同版工具閉環與 HTTP 驗收；這會消耗真實額度並覆寫 `artifacts/midterm-live-write-fix-2026-10-31.json`：

```powershell
uv run --locked python -m scripts.verify_midterm
```

版本 `62ce0a9` 共 7 次 SDK 請求，所有驗收項目通過：寫入後只查同一 request ID 的保存狀態，再產生非空續答，不執行第二次寫入。若模型無法續答，系統另標 Host 核實的保存結果，維持 `LIVE_FAIL`。合成寫入只保存在暫存檔，不改動個人偏好或修課紀錄。

在專案根目錄啟動隔離合成資料展示，再開啟 `http://127.0.0.1:8767/overview`；服務結束後暫存資料清除：

```powershell
uv run --locked python -m scripts.serve_midterm_demo
```
