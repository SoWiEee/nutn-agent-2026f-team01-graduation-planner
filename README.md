# 🎓 NUTN 資工系課程理解與畢業規劃 Agent

> 把資工系畢業要求、修課進度與課程資料放在同一個規劃脈絡裡，讓學生看懂課程、比較選項，並安排後續學期的修課方向。

## 專案資訊

| 項目 | 內容 |
| --- | --- |
| 課程 | Semester Project: Making Life at NUTN Better with Agents |
| 專案階段 | Week 5：Tool Use、Function Calling 與 MCP |
| 組別 | 個人組，組別編號待補 |
| 組員 | S11259043 鄭珽升 |
| 專案分工 | 問題定義、需求研究、Agent 設計、實作與測試（aka 全部） |
| 題目 | NUTN CS Course & Graduation Planner Agent |
| Baseline Declaration | [Week 3 Baseline Declaration](docs/baseline-declaration.md) |

> 提案方向：先整理 NUTN 資工系的畢業要求、已修進度與系上課程資訊，協助學生理解課程內容，並規劃未來幾個學期的修課選項。
>
> Week 3 baseline 只驗證其中一個技術切片：以固定資料比對畢業要求與學生進度，檢查輸入、輸出、schema 與 grounding。Baseline Declaration 定義同一情境下的 HTTP 200、422、502 驗收案例及可重現的 known failure；它不代表完整產品已經實作。

## 🛠️ Week 5 實作：Tool Use、Function Calling 與 MCP

本週以「讀取課程資料」和「保存規劃草稿」完成一個最小可驗證切片。RAG 問答送出時會先由 Host 執行唯讀工具，再進行檢索；計畫頁保存時才執行寫入。Host 負責 schema／語意檢查、來源狀態、寫入確認與 `request_id` 防重複。MCP 的預設 allowlist 只公開唯讀工具，保存草稿不會送出實際選課。目前課程探索已收錄四門 115-1 資工系課綱，課程資料仍以官方來源與固定 fixture 為準。

- `read_course_data`：唯讀查詢目前課程清單中的本機課綱證據。
- `save_plan_draft`：使用者按下保存後保存本機規劃草稿；相同 request ID 重送只回放結果。
- `get_plan_draft_status`：查詢寫入狀態，不在逾時或結果不明時盲目重做。
- `POST /mcp`：提供 `initialize`、`tools/list`、`tools/call` 的最小 MCP surface。

契約、啟動方式、失敗處理和驗收證據見 [Week 5 Tool-Use／MCP 文件](docs/week05-tool-use-mcp.md)。

## 📌 Problem

我在大二下開始想接下來幾年要怎麼修課時，得先自己拼起幾份不同地方的資料：系上的畢業學分、必修與學程課程要看系所資訊；通識課程要到課程／選課網站找；已經修過多少學分則要再到 iSTU 查。資料各自找得到，但開始規劃前，得先手動整理成自己看得懂的進度。

整理出課程清單後，還有另一個問題：課名和每週大綱不一定能讓學生想像一門課會學到什麼、能練到哪些能力，或最後可能做出什麼成果。像「微算機原理與實作」或「計算機圖學」，光看名稱未必知道它和自己的經驗、興趣有什麼關係。結果是學生可以找到資料，卻仍難以把畢業要求、個人進度和課程選擇放在一起比較，也不容易排出有根據的未來學期計畫。

這是從個人經驗整理出的問題，其他資工系學生是否遇到同樣困難，仍需要透過訪談確認。專案先聚焦在一個可觀察的任務：學生準備提早規劃時，需要跨來源整理畢業要求與修課進度，並把系上課程資料轉成較容易比較的資訊；否則只能在不同網站間來回查找，再憑課名或零散印象安排課程。

## 👤 Target User

主要使用者是：

> NUTN 資工系學生，尤其是大二下結束、開始安排大三與大四修課的學生；他想提早規劃畢業，但需要先整理已修進度、畢業要求與系上課程資訊。

主要情境是大二下結束的暑假：學生開始思考未來幾年如何完成畢業要求、對哪些課程有興趣，以及想培養什麼能力。專案先以資工系課程為範圍，不假設所有 NUTN 學生都有相同需求。

## 📖 User Story

> As a NUTN computer science student starting to plan after my sophomore year, I want to organize my graduation requirements and course progress, and compare department courses by their topics, credits, curriculum category, possible outcomes, and past offering records, so that I can make a more informed semester-by-semester study plan.

中文版本：

> 身為一名準備提早規劃的 NUTN 資工系學生，我希望先整理適用的畢業要求與目前修課進度，再依學分、必選修／學程分類、課綱主題與課程明列的成果比較系上課程，並參考歷年開課紀錄安排後續學期，讓我能根據畢業需求和自己的興趣做出較有根據的選擇。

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

初期不處理學生帳號密碼，也不直接讀取需要登入的個人紀錄。學生自行提供修課進度，系統再依官方規定協助整理；正式學分紀錄與畢業資格仍由學生登入 iSTU 或洽詢系所確認。通識心得（例如 Dcard 分享）不是本專案核心資料來源。

### Why might an Agent help?

學分加總、必修檢查與條件篩選應由明確規則處理，不需要交給 LLM。Agent 可能有幫助的地方，是先問清楚學生的年級、已修進度、興趣或想培養的能力，再把課綱中的主題整理成較易理解的說明，並依同一組條件比較課程、指出資料來源與不確定之處。這項價值仍要靠後續原型與使用者回饋驗證；若只是查連結或篩選固定欄位，普通網頁會更直接。

例如，使用者可以直接輸入：

```text
我是資工系升大三，依目前進度還有哪些系上畢業要求要安排？
```

例如，使用者對「微算機原理與實作」不熟悉時，Agent 可以先說明課綱列出的每週主題、課程分類與明載的作業或成果，再問使用者想理解哪一部分；它不能把課綱沒寫的專案或學習成效說成確定事實。歷年開課紀錄也只能描述過去的情形，不能保證未來一定開課。

### Could deterministic software solve this better?

畢業學分計算、必修檢核和課程篩選應優先用可重現的程式規則；Agent 不該為了使用 LLM 而取代這些確定性工作。若要證明 Agent 值得存在，需驗證它能否在資料有來源的前提下，協助學生理解課綱、釐清興趣或目標，再比較多門課程與可能的修課路徑。初步要處理的情境包括：

- 根據學生提供的年級、入學年度與修課紀錄，整理適用的畢業要求；完成狀態仍以官方紀錄為準。
- 將多門系上課程的學分、必選修／學程分類與課綱內容整理成可比較的課程資訊。
- 針對學生不熟悉的課程主題追問其經驗或興趣，再解釋課綱與目標可能如何相關，並標出這是根據哪些資料整理的。
- 依歷年資料呈現開課紀錄或規律線索，不將它包裝成未來開課保證；確切時段不以往年資料預測。
- 在來源不足或使用者進度不完整時，明確列出待確認項目，不替學生做正式畢業或升學判定。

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
| ActReg | 校園活動資訊與報名 | [開啟 ActReg](https://campus.nutn.edu.tw/ActReg/)；不納入本專案 MVP |

課程開設與畢業要求仍以當學年度的系所公告、課程資料及校方紀錄為準；本專案整理的歷史趨勢或課程說明不能取代官方資訊。

## 💬 預計支援的使用情境

```text
我是資工系升大三，依我目前修過的課，還有哪些系上必修、系選修學分或學程要求要安排？

「計算機圖學」的課綱列了哪些主題？課綱有沒有提到作業或期末成果？

這門課過去幾年開過幾次？這項資料涵蓋哪些學年，能不能只當作規劃參考？

我對某些技術方向有興趣，哪些系上課程的課綱和這個方向比較相關？
```

Agent／規劃介面的回覆預計包含以下內容。

1. 畢業要求與使用者進度的對照，以及仍須核對的項目
2. 課程學分、必選修／學程分類與課綱主題
3. 課綱明載的評量或成果；未載明時清楚標示「資料未提供」
4. 課程開設歷史、涵蓋學年與資料限制
5. 依使用者條件整理的學期級候選計畫與官方來源

## 🚧 後續工作方向

- 訪談資工系大二下至大四學生，確認「跨來源整理進度」與「看不懂課程內容」是否也是他們遇到的問題。
- 先核對一個入學年度的資工系畢業要求、學程與課程資料，再盤點歷年課程開設紀錄實際涵蓋幾年。
- 以少量課程做課程資訊卡原型，分清楚官方課綱、歷史資料、學生輸入與學長姐經驗。
- 測試 Agent 是否真的比固定篩選介面更能幫助學生理解與比較課程；畢業要求比對仍由明確規則負責。
- 先用學期而非每週時段規劃，並保留來源、不確定性與學生自行確認的步驟。

## 🧭 Week 5 系統架構設計：Tool Use、Function Calling 與 MCP

本週把專題從「能回答課綱問題」推進到「每個動作都有契約、授權、結果與證據」。本次只做一個可驗收的讀取動作和一個寫入動作：讀取 NUTN 課程資料、在使用者確認後保存修課規劃草稿。保存草稿不等於選課，也不會登入或修改 iSTU、Ecourse 等校務系統。

完整互動架構可開啟 [Week 5 動態架構圖](docs/week5-tool-use-architecture.html)；圖的 Archify source、驗證方式與本節描述保持同一份系統邊界。

### 系統架構與責任邊界

```text
學生／瀏覽器
   │ 讀取課程、填寫草稿、按下保存即確認
   ▼
本機 Web Host（nutn_agent.web）
   ├─ /mcp：JSON-RPC tools/list、tools/call（預設只公開唯讀工具）
   ├─ /api/tool-use：Host 驗證、確認閘門、結果 trace
   └─ /api/ask：既有 RAG 問答與 Gemini Enterprise 路徑
       │
       ▼
Tool Host（nutn_agent.tool_use）
   ├─ read_course_data ───────▶ data/corpus.json + source_registry.json（唯讀）
   ├─ get_plan_draft_status ──▶ .local/plan_drafts.json（唯讀查詢）
   └─ save_plan_draft ────────▶ .local/plan_drafts.json（確認後 atomic write）
                                  └─ request_id 防重複／不明結果先查狀態

Function Calling（nutn_agent.agent）
   Gemini 提案 → Host schema／語意／權限驗證 → tool 執行
   → functionResponse → Gemini 摘要；模型不能直接觸碰檔案或跳過確認
```

| 元件 | 責任 | 不負責的事 |
| --- | --- | --- |
| Browser／Plan UI | 顯示讀取結果；要求使用者確認規劃草稿寫入 | 不保存 API key；不送出正式選課 |
| `nutn_agent.agent` | 宣告 Gemini function tools，保留 model proposal、tool result、`functionResponse` 與摘要 | 不自動執行寫入；不把模型文字當成成功證據 |
| `nutn_agent.mcp` | 提供最小 `initialize`、`tools/list`、`tools/call` JSON-RPC surface | 不取代 Host 授權；預設不暴露寫入工具 |
| `nutn_agent.tool_use.ToolHost` | 驗證輸入、檢查來源狀態、執行工具、確認寫入與 idempotency | 不判定正式畢業資格；不連校務帳號 |
| `data/corpus.json`／registry | 提供固定課程證據與來源版本 | 不能證明目前開課或學生個人狀態 |
| `.local/plan_drafts.json` | 保存本機規劃草稿，atomic replace | 不是成績資料庫，也不是選課提交紀錄 |
| Gemini Enterprise Agent Platform | 依 Host 回傳的工具結果產生摘要 | 不可自行取得外部工具或執行未授權寫入 |

### 一輪完整流程

1. Gemini 依工具 schema 提出 `read_course_data` 或 `save_plan_draft` 與參數。
2. Host 檢查工具是否在 allowlist、參數格式、課程／學期／來源狀態與資料語意。
3. 唯讀工具可執行；寫入工具若沒有本次使用者確認，停止於 `CONFIRMATION_REQUIRED`。
4. `save_plan_draft` 使用穩定 `request_id`；相同 payload 重送只回傳原 `draft_id`，不同 payload 停止於 `IDEMPOTENCY_KEY_REUSED`。
5. Host 回傳實際結果，不以「模型說已保存」作為成功證據。
6. Gemini 收到 `functionResponse` 後產生摘要；若模型／網路失敗，仍可用 `get_plan_draft_status` 查寫入狀態。

### 工具契約

| 工具 | 必要輸入 | 成功輸出 | 失敗／停止策略 |
| --- | --- | --- | --- |
| `read_course_data` | 目前課程清單中的 `course_id` | 選定課程的 chunks、source ID、版本、URL | 參數錯誤停止；來源故障標為可重試的唯讀錯誤 |
| `save_plan_draft` | `request_id`、`course_id`、`semester`、`plan_note`（可空） | `draft_id`、`persisted=true`、`registration_submitted=false` | 未確認不寫入；逾時／寫入不明先查狀態，不盲目重做 |
| `get_plan_draft_status` | `request_id` | `saved`、`not_found` 或原寫入結果 | 只查狀態，不觸發第二次寫入 |

### Week 5 Project Studio 作業要求與驗收

| 簡報要求 | 本 repo 證據 | 狀態 |
| --- | --- | --- |
| 一個讀取、一個寫入，列出輸入／輸出／前置檢查／是否改資料 | `nutn_agent/tool_use.py`、本節工具契約 | PASS |
| 寫入前確認；拒絕後不寫入 | `tests/test_week5_tool_use.py::test_write_requires_confirmation_and_does_not_write_when_rejected` | PASS |
| 穩定 request ID，重送不產生第二筆 | `test_confirmed_write_is_idempotent`、`replayed=true` | PASS |
| 可重現失敗，記錄錯誤、重試次數、停止位置 | `artifacts/week05-tool-use-evidence.json` 的 `reproducible_failures` | PASS |
| MCP `tools/list` 與唯讀 `tools/call` | artifact 的 `mcp` 區段、`POST /mcp` | PASS |
| 模型提案 → Host 驗證 → tool result → `functionResponse` → 模型摘要 | artifact 的 `function_call_trace` | PASS |
| UI 證據鏈一讀一寫 | `#plan` 的 Tool-Use 證據鏈；可展開 read/write trace | PASS |
| 真實 Gemini 成功呼叫 | `live_status=LIVE_PASS`；本次 run ID：`week5-local-fixture-001` | LIVE_PASS |
| Gemini 429／timeout 可重現失敗 | artifact 的 `reproducible_failures.gemini_429`／`gemini_timeout`、對應單元測試 | PASS（provider mock；`LIVE_FAIL`） |
| GitHub 最新程式、README、`.env.example` 與受測 commit SHA | `b9dae7c6f226dbb8c11cc4a0dae74028698a8a76`（Tool-Use/Gemini live 受測版本；本次架構圖為 docs-only 後續提交） | PASS |

可重跑完整證據：

```powershell
uv run python scripts/run_week5_tool_use_evidence.py --live
python -m unittest discover -s tests -v
```

結果寫入 [`artifacts/week05-tool-use-evidence.json`](artifacts/week05-tool-use-evidence.json)。預設 fixture 會重現 `GEMINI_429` 與 `GEMINI_TIMEOUT`，兩者都記錄 `LIVE_FAIL`、`retries=0` 與 `stop_layer=gemini_provider`，不消耗雲端額度。`--live` 會使用本機 ADC 與 `.env` 的 `GOOGLE_CLOUD_PROJECT`／`GOOGLE_CLOUD_LOCATION`，會消耗該 GCP 專案額度；不含金鑰的設定範本仍在 [`.env.example`](.env.example)。

### 已知限制與補驗證計畫

- 目前 MCP 是課堂用的最小 JSON-RPC `tools/list`／`tools/call` surface，不宣稱已涵蓋完整 Streamable HTTP transport、session 或 OAuth。
- 課程資料是固定的 115-1 fixture；不能證明目前場地／開課狀態，也不能代替正式畢業審查。
- `GEMINI_429`／`GEMINI_TIMEOUT` 已用 deterministic provider mock 驗證分類與停止策略；未刻意對真實 Gemini 配額製造 429／timeout。
- 寫入檔案目前是單一本機 process 的 atomic JSON store；若改成多人或多 process 使用，需換成具交易與唯一鍵約束的儲存層。

後端 API 與正式靜態入口：`uv run python -m nutn_agent.web`，再開啟 `http://127.0.0.1:8765`。啟動前先在 `frontend/` 執行 `vp build`；服務會從 `frontend/dist` 提供 Vue app。使用「修課計畫」頁面可在按下保存後保存草稿；這個按鈕只保存規劃，不會送出選課。

前端已完整遷移到 Vue 3／TypeScript／Pinia／Vite+，課程探索、RAG 課程問答、讀取 Tool-Use trace、修課草稿寫入證據與既有開發中頁面都由 Vue 入口提供：

```powershell
cd frontend
vp install
vp dev --host 127.0.0.1
```

開啟 `http://127.0.0.1:5173/#courses`；前端會把 `/api` 與 `/mcp` 代理到 8765。驗證前端可執行 `vp check`、`vp exec vue-tsc -b`、`vp build`。
