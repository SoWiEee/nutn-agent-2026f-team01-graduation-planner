# NUTN Planner 系統架構

## 給評閱者：先看目前系統，再看模組概念

本專題整合課程理解、部分畢業要求對照、方向探索與候選修課規劃。整體架構見[互動架構圖](architecture-overview.html)（2026-12-22，依目前程式碼繪製）。圖中標出中央協調者（Orchestrator）、Multi-Agent 分工、以 LangGraph 執行的課程問答（RAG）、寫入提案（Tool Call）、興趣記憶（Memory）與各道安全防護，並註明期末簡報 9 個示範步驟各走到哪一塊。以下各節說明 RAG、Tool Call 與 Memory 的分工；Week 8 記憶驗收見[設計與驗收說明](course-alignment.md#week08---agent-memory)。

學生啟用 Gemini 後，一般對話先由中央協調器在固定任務中分流。模型無法判斷時，顯示可選去處讓學生決定。只有明確選擇本機導覽，才使用本機分流。筆記與既有計畫的明確操作仍由專用流程檢查，保存前需要批准。

顧問可使用近期對話、公開課綱與已批准興趣，整理成可修改的學習目標。模型回答後，Host 在本機依課名和學分比對修課紀錄，列出不宜重排的原因。候選課程會附上修課狀態（已通過、修課中、待確認），讓 Gemini 改推其他課；成績、其他修課紀錄與計畫內容不送模型。協調器分流時會一併回報這輪需不需要課程資料、哪些課名相關；`course_dossier.prepare` 再合併課綱檢索，只給顧問相關課程的詳細資料，其他課各列一行目錄，核對回覆時也只讀回答提到的課。說「試排剛剛那門」時，工作區依上一輪候選 ID 建立預覽。多門課未指定時先詢問，歷年開課只能作為安排依據。回訪可以把已保存的目標、行動與回顧帶回輸入框，學生編輯後自行送出。

![系統架構圖：學生工作台、Multi-Agent、LangGraph 課程問答、寫入提案與 Gemini 閘道](architecture-overview.svg)

HTML 架構圖請下載後用瀏覽器開啟，可點選各區塊看說明；GitHub 頁面只會顯示原始碼，無法呈現互動圖。圖的規格見 `architecture-overview.candidate.json`。

### RAG 負責「回答有沒有根據」

學生選擇課程並提問後，系統讀取已收錄的官方課綱，找出與問題相關的片段；必要面向不足時，最多再擴充搜尋一次。仍不足就說明缺口。證據足夠時，可直接顯示證據摘要，或交給 Gemini 整理回答。模型回答會核對必要事實、引用是否屬於本輪證據，以及數字是否出現在證據中；不合格就停止，不把它當成已核實答案。

### Tool Call 負責「動作有沒有真的完成」

工具把系統能執行的動作定義清楚。模型可以提出讀取課程資料的要求，系統先檢查輸入與權限，再執行讀取，並把實際結果回傳給模型。保存草稿由使用者按下「保存草稿」確認，系統通過檢查後才寫入；相同請求再次送達時，不建立第二份草稿。兩條操作路徑都保留執行紀錄。

MCP 是外部應用探索與呼叫工具的共同介面。目前只開放唯讀能力，仍須經過系統檢查；草稿保存另走使用者確認流程。

目前課程問答頁的資料讀取由系統流程自動觸發，Gemini 可選擇用於回答整理。另外，專題也有獨立驗證過的 Gemini 工具提案流程：模型提出要求、系統執行、結果回傳模型。兩者都使用同一套受控工具，但觸發方式不同。

| 教授想確認的問題 | 圖上對應的概念 |
| --- | --- |
| 答案從哪裡來？ | 課綱資料、證據檢查、來源引用 |
| 課綱沒有寫時怎麼辦？ | 證據不足，說明缺口 |
| 模型能直接改資料嗎？ | 系統檢查、使用者確認、受控執行 |
| 重送會不會保存兩份？ | 相同請求不重複寫入 |
| 怎麼知道工具真的完成？ | 實際結果、執行紀錄 |

目前使用固定學期的課綱資料；單課草稿與整份多學期計畫都只供本機規劃。這些流程不代表正式選課、即時開課查詢或畢業資格審查。

## 技術補充與驗證入口

Week 6 在同一個 `/api/ask` 問答入口比較手寫 Manual 與實際 LangGraph `StateGraph`：框架負責安排步驟與停止路徑，兩者共用資料讀取、檢索、證據 gate 和生成驗證。預設為 LangGraph；只有 Dev 介面提供下一次提問的執行器選項，切換不立即執行，也不自動送出兩份模型請求。關閉 Dev 不重設選擇。保存草稿與 MCP 的權限不變；詳見 [編排方式與 Architecture／Framework Decision Record](course-alignment.md#week06---orchestration)。

這份文件回答三個問題：系統現在由哪些部分組成、RAG 問答怎麼從課綱證據產生回答，以及 Tool Use／Function Calling／MCP 如何把「讀取」與「寫入」控制在可驗證的邊界內。

先記住一個原則：模型可以提出建議，但不能因為模型說「完成了」就當成真的完成。實際工具結果、Host 驗證、寫入狀態與來源證據，才是系統的判定依據。

## 1. 先看目前系統

核對日期：2026-10-16；本節現行流程的程式基準為 `3ed21e5ad1bf17d74e63ab35f581f4a9ae943fab`。這是本機優先的產品，尚未部署為多人校務服務。

目前前端使用 Vue 3／TypeScript／Pinia／Vue Router，透過 pnpm 與 Vite+ 開發、測試及建置；後端使用 FastAPI，並由 Uvicorn 啟動。FastAPI route layer 保留同源檢查、JSON body 上限、前端靜態檔與 SPA 路由；RAG、Tool Host、MCP 及規劃邏輯仍由 `nutn_agent` 內的 Python 模組處理。正式入口提供 `frontend/dist`，開發時由 Vite+ proxy 連接 API。GitHub Actions 對鎖定的 Python／前端依賴執行測試、lint／format、型別檢查與 build。此服務仍只綁定本機位址，尚未提供多人登入或遠端部署能力。

公開資料包含 23 門 115-1 課程資訊、112-1 至 115-1 的 219 筆歷史開課列及 112 入學部分核對規則。課程識別資料不等於每門都有完整課綱；課程代碼的精確課名／學分對照也不等同正式採認。

### 從使用者操作看分工

```mermaid
flowchart TB
    User[學生／評閱者] --> UI[Vue 介面／Dev 工作台]
    UI --> API[FastAPI 同源 API]
    API -->|Gemini 選擇開啟| Coordinator[受限 Gemini 中央協調器]
    API -->|學生選擇本機導覽| Local[本機規則] --> Router[任務交接]
    Coordinator -->|分流失敗| Choice[由學生選擇或重試]
    Coordinator -->|固定任務清單| Router
    Router -->|需要其他功能| Branches[確認後交接既有 Chaining 流程]
    Router -->|方向探索＋相關課名| Team[中央協調器整合結果]
    Team --> Advisor[方向顧問／短期 Gemini 對話]
    Team --> Evidence[公開課綱證據專家／本機檢索]
    Advisor -->|回答與課程意圖| Team
    Evidence -->|候選與引用來源| Team
    Team --> Check[本機核對已修與待確認狀態] --> Preview[學生指定課程後試排]
    Branches --> RAG[課程 RAG 問答]
    RAG --> Public[公開課綱與來源索引]
    RAG -->|明確選用 Gemini| Gemini[可選 Gemini]
    Gemini -->|受限候選與課綱依據| RAG
    API --> Tools[受控 Tool Call／MCP]
    RAG -->|讀取課程資料| Tools
    Tools -->|唯讀查詢| Public
    Tools -->|使用者確認後寫入| Draft[本機單課草稿]
    API -->|載入／保存／清除| Memory[本機偏好記憶]
    API -->|畢業／規劃時讀取| Records[本機修課紀錄]
    Branches --> Plan[比較、畢業對照與候選規劃]
    Plan --> Public
    Plan --> Records
```

圖中各模組都在本機應用內合作，不表示另外部署的服務。偏好、修課紀錄與計畫草稿分開保存；送往 Gemini 的只有候選課程的修課狀態，不含成績與其他修課紀錄。興趣偏好由 Agent 依對話提出新增、修改或撤回提案，只有使用者批准後才會跨對話保留；Dev 顯示切換只開啟檢視工具，不改變資料權限。Gemini 只在使用者明確選用的課程流程中接收提問與公開課綱。

### 目前已接上的入口

| 使用者操作 | 入口與核心分工 | 明確限制 |
| --- | --- | --- |
| 跨頁 Agent 需求分派 | 共用浮動對話列 → `/api/agent/route` 或 `/api/agent/team` → Gemini／本機路由 → 確認後交接既有工作頁 | Gemini 選用時只在固定任務清單內分流或追問；其他任務不會由共用入口直接執行寫入。 |
| 方向探索專家團隊 | `/api/agent/team` → 方向顧問＋本機公開課綱證據專家並行 → Host 整合回答與來源 | 使用已批准興趣和短期對話；修課紀錄與已存計畫未讀取；課程候選只在顧問判定需要課程時顯示。 |
| 課程問答 | `/api/ask` → LangGraph（Dev 可改用 Manual）→ 讀課綱 → 最多一次擴充檢索 → 證據檢查 → 可選 Gemini／離線摘要 | 缺證據即停止；生成後再查必要事實、引用與數字，只使用本輪公開證據。 |
| 比較課程 | `/api/course-comparison` → `course_comparison.compare_courses` | 比較 2–4 門已收錄課程、規則映射、歷史列及證據涵蓋；缺內容就標缺口。 |
| 方向探索 | `/api/interest-matches` → `course_recommendation.interest_matches` | 預設詞彙匹配；明確開啟 Gemini 才傳探索文字及最多五個公開候選供排序，不傳修課紀錄。不等同適性測驗。 |
| 畢業進度與來源 | `/api/student-records` → `student_records`；`/api/sources` 僅提供來源與筆數摘要 | 精確課名／學分作初步映射；僅標準化匯入的自填 `passed` 列入自述小計。iSTU 最小快照沒有通過狀態，不增加通過學分。 |
| 多學期候選 | `/api/semester-plan` → 本機修課狀態＋公開規則與歷史 → 條件式候選 | 逐項顯示「通過」或「未知」；未核對未來開課、先修與衝堂，產生候選時不自動保存。 |
| 整份計畫管理 | `/api/semester-plans` → 建立、列出、載入、修改、刪除；前端匯出 JSON | 學生確認保存後才寫入本機私有檔；來源改變後舊計畫保留且標示需重新核對。 |
| 補資料後繼續 | `/api/planning-workflow` → `plan` → `collect_inputs` → `execute` → `verify` | Manual 手寫狀態；LangGraph 使用 `InMemorySaver`／interrupt／resume。驗證失敗不回傳結果，重啟服務後無法恢復。 |
| 保存單門課草稿 | `/api/tool-use` → ToolHost `save_plan_draft` | 使用者按保存確認本次寫入；`request_id` 防重複。不是上方多學期候選的 CRUD，也不是選課。 |
| 外部唯讀工具呼叫 | `/mcp`、`/api/tools` → `McpServer` → ToolHost | 只公開允許的唯讀工具，不取代 Host 的輸入、來源及權限檢查。 |

課程問答與規劃的兩套流程不能混為一談：`/api/ask` 的 Gemini 用於整理公開課綱；`/api/planning-workflow` 的需求辨識與候選結果是確定性控制模式，不呼叫模型。獨立的 Gemini Function Calling 驗證則由證據 runner 執行，不是 `/api/ask` 自動轉交 `run_gemini_flow()`。

### 資料、儲存及尚未實作

- 公開課程、112 規則、課程對照及歷史開課：`data/`；官方來源與缺口分開保留。
- 私人修課快照／標準化匯入：Git 忽略的 `.local/private/`；只有本機同源讀取；除候選課程的修課狀態外不送模型，也不寫入公開 trace。
- 整份多學期計畫：Git 忽略的 `.local/private/semester_plans.json`；保存學生手動安排、規劃選項與依據版本，來源改變後標示需重新核對。
- 單門課草稿：`.local/plan_drafts.json`，由 ToolHost 保存；與整份多學期計畫分開。設定 `NUTN_PRIVATE_DIR` 時（例如測試後端），草稿也改存到該資料夾。
- 工作階段：記憶體內短期有效，到期、數量上限與「只能用一次」由 `short_lived.ShortLived` 統一處理；LangGraph checkpoint 不代表耐久儲存或 Week 7 Memory CRUD 已完成。
- 偏好／進度記憶政策、自助修課資料管理與完整學生效益評估仍待後續工作；登入／多人隔離也未接上。詳見 [資料準備（歷史版本）](https://github.com/SoWiEee/nutn-agent-2026f-team01-graduation-planner/blob/8349347086511f5eaa866dc8776a9647e7bde878/docs/data-readiness.md) 與 [保留待辦（歷史版本）](https://github.com/SoWiEee/nutn-agent-2026f-team01-graduation-planner/blob/8349347086511f5eaa866dc8776a9647e7bde878/docs/next-weeks-backlog.md)。

### 共用規則寫在哪裡

每項規則只有一份，畫面與 API 都呼叫同一個模組；要改規則先改這裡，並從旁邊的測試開始。

| 規則 | 模組 | 測試 |
| --- | --- | --- |
| 一則對話由誰處理（求助最先，其次是 Gemini 選擇，再來是筆記、記憶、計畫、分流） | `frontend/src/chatTurn.ts` | `chatTurn.test.ts` |
| 課程能不能移到某學期、重新試排時保留哪些安排 | `frontend/src/planArrangement.ts` | `planArrangement.test.ts` |
| 從對話開啟各頁時的說明文字、對焦位置與載入 | `frontend/src/destinations.ts` | `destinations.test.ts` |
| 等待批准的興趣變更（對話與探索筆記顯示同一個提案） | `frontend/src/stores/memoryProposal.ts` | `memoryProposal.test.ts` |
| 依本機修課紀錄完成對話回答 | `nutn_agent/finished_answer.py` | `tests/test_finished_answer.py`、`tests/test_central_agent.py` |
| 私人檔案的鎖定、大小上限與整檔寫入 | `nutn_agent/private_storage.py` | `tests/test_private_storage.py` |
| 對話、提案與補資料的暫存期限 | `nutn_agent/short_lived.py` | `tests/test_short_lived.py` |

## 2. Week 3／4：從可重現 baseline 到 RAG

Week 3 先固定輸入、輸出、schema 與 grounding 的驗證方式；Week 4 再把課程課綱轉成可檢索的 evidence chunks，驗證「回答前先找到必要證據」以及「模型回答要能回到同一批證據」。

```mermaid
flowchart LR
    Q[學生選擇課程並提問]
    Classify{問題在支援範圍內？}
    Unsupported[說明支援範圍]
    Read[受控讀取課程資料]
    Corpus[已收錄的官方課綱]
    Retrieve[找出相關課綱片段]
    Gate{必要面向都有證據？}
    Insufficient[說明證據缺口<br/>提供確認方向]
    Offline[直接顯示證據摘要]
    Gemini[Gemini 依證據整理回答]
    Validate[檢查回答與來源是否一致]
    Response[回答附上課綱引用]

    Q --> Classify
    Classify -->|否| Unsupported
    Classify -->|是| Read
    Corpus --> Read --> Retrieve --> Gate
    Gate -->|否| Insufficient
    Gate -->|是，不使用 Gemini| Offline
    Gate -->|是，使用 Gemini| Gemini
    Offline --> Response
    Gemini --> Validate --> Response
```

### RAG 每一層的意義

| 層 | 實作 | 驗證重點 |
| --- | --- | --- |
| 問題路由 | `nutn_agent.web.classify_question` | 是否能判定要查課程主題、期末成果、評量或先備知識等面向 |
| Tool 讀取 | `ToolHost._read_course_data` | 課程 ID、來源狀態與回傳 chunks 是否合法；這一步先於 RAG |
| 檢索 | `nutn_agent.retrieval.retrieve` | BM25 與 sparse TF-IDF 產生兩個 lexical ranking，再用 RRF 融合；不是 embedding 搜尋 |
| 證據閘門 | `nutn_agent.service.run_query` | top-k 片段是否覆蓋全部 required aspects；不足時停止生成 |
| 生成 | `nutn_agent.generation.generate` | offline 直接整理證據；Gemini 只能使用本輪選定 evidence |
| 回答驗證 | generation validation | 檢查事實覆蓋、引用是否來自 selected evidence、數字是否有來源 |

### Week 3／4 證據入口

- [Week 3 Baseline Declaration（歷史版本）](https://github.com/SoWiEee/nutn-agent-2026f-team01-graduation-planner/blob/8349347086511f5eaa866dc8776a9647e7bde878/docs/baseline-declaration.md)：固定 deterministic baseline 的輸入、輸出、schema、grounding 與 known failure。
- [Week 4 generator comparison artifact](../artifacts/week03-generator-comparison.json)：固定問題、candidate chunks、selected evidence、offline／Gemini fixture 比較、引用一致性與 evidence gate 結果。
- [Week 4 RAG 測試](../tests/test_week4_rag.py)：檢查檢索排序、來源過濾、拒答條件與生成路徑是否使用同一批 evidence。

這些資料證明的是「固定 fixture 下的可重現流程」，不是即時校務資料，也不能證明目前開課或學生已修狀態。

## 3. Week 5：Tool Use、Function Calling 與 MCP

Week 5 把每個動作拆成工具契約與證據鏈。模型提出工具呼叫，Host 負責驗證與授權，工具執行後回傳實際結果；MCP 只是讓外部 client 用一致協定探索／呼叫工具，不會取代 Host 的安全邊界。

### Function Calling 的完整證據鏈

```mermaid
sequenceDiagram
    participant User as 使用者
    participant Model as Gemini
    participant Host as 系統檢查與執行
    participant Store as 課綱資料／規劃草稿

    opt 模型提出讀取要求的驗證流程
        User->>Model: 請了解某門課
        Model->>Host: 提出工具與輸入
        Host->>Host: 檢查輸入、來源與權限
        Host->>Store: 唯讀取得課程資料
        Store-->>Host: 實際資料與來源
        Host-->>Model: 回傳工具結果
        Model-->>User: 根據結果整理說明
    end
    opt 使用者保存規劃草稿的操作流程
        User->>Host: 按「保存草稿」，確認本次寫入
        Host->>Host: 檢查輸入、確認與重複請求
        Host->>Store: 通過檢查才保存，相同請求不重複寫入
        Store-->>Host: 保存結果
        Host-->>User: 顯示草稿與保存狀態
    end
    Note over Host,Store: 未通過檢查就停止；執行過程與結果留下紀錄
```

### 工具契約

| 工具 | 類型 | 必要輸入 | 成功證據 | 停止策略 |
| --- | --- | --- | --- | --- |
| `read_course_data` | 唯讀 | 目前課程清單中的 `course_id` | 課程 chunks、source ID、版本與 URL | 參數錯誤或來源不可用時停止；不把缺資料猜成事實 |
| `save_plan_draft` | 寫入 | `request_id`、`course_id`、`semester`、`plan_note`（可空） | `draft_id`、`persisted=true`、`registration_submitted=false` | 未確認不寫入；相同 request ID 回放；不同 payload 停止 |
| `get_plan_draft_status` | 唯讀 | `request_id` | `saved`、`not_found` 或原寫入結果 | 只查狀態，不重新執行寫入 |

### MCP 的位置與界線

```mermaid
flowchart LR
    Client[MCP client]
    List[tools/list]
    Call[tools/call]
    MCPServer[nutn_agent.mcp]
    Allowlist[read-only allowlist]
    Host[ToolHost]
    Read[read_course_data／get_plan_draft_status]

    Client --> List --> MCPServer
    Client --> Call --> MCPServer --> Allowlist --> Host --> Read
    Host -.-> Block[save_plan_draft<br/>需走 Host confirmation gate]
```

目前 `POST /mcp` 的最小 surface 包含 `initialize`、`tools/list` 與唯讀 `tools/call`。`save_plan_draft` 仍必須經過 `/api/tool-use` 的 `confirmed: true`，因為「能被 MCP 描述」不代表「這一輪可以直接寫入」。

### 錯誤與重試原則

| 情境 | 系統行為 | 為什麼 |
| --- | --- | --- |
| 參數或語意錯誤 | Host 立即停止，回傳錯誤欄位 | schema 合法不代表日期、課程或狀態正確 |
| 唯讀資料暫時故障 | 可由上層有限重試；仍失敗就停止 | 不會造成重複寫入 |
| Gemini 429／timeout | 記錄 `GEMINI_429`／`GEMINI_TIMEOUT`、`retries=0`、`stop_layer=gemini_provider` | 本次作業證據不盲目重送雲端請求 |
| 寫入結果不明 | 先用 `get_plan_draft_status` 查 `request_id` | 直接重做可能產生第二筆草稿 |
| 使用者拒絕寫入 | `CONFIRMATION_REQUIRED`，檔案不變 | 每個寫入動作都要有自己的確認 |

### Week 5 證據入口

- [Week05 - Function Calling](course-alignment.md#week05---function-calling)：工具 schema、MCP request、UI 一讀一寫操作與重跑方式。
- [Week 5 evidence artifact](../artifacts/week05-tool-use-evidence.json)：`function_call_trace`、MCP `tools/list`／`tools/call`、確認閘門、idempotency、429／timeout deterministic failure。
- [Week 5 tests](../tests/test_week5_tool_use.py)：寫入確認、重送、MCP allowlist、工具流程與可重現失敗案例。

## 4. Week 6：控制模式、編排比較與採用決策

課程最新安排為 Agent Design Patterns & Scaffolds。先以相同合成資料比較 Direct RAG、ReAct 與 Plan → Execute → Verify 的軌跡，再在補資料規劃流程採用 Plan → Execute → Verify。這與「手寫或 LangGraph 排程同一流程」是不同問題，不能把 LangGraph 當成第四種控制模式。

| 要確認的事情 | 目前實作與證據 | 不代表 |
| --- | --- | --- |
| 三種控制模式如何處理缺證據 | [三模式軌跡](../artifacts/week06-pattern-trajectories.json) 及 [比較腳本](../scripts/run_week6_pattern_trajectories.py) | 合成資料 scaffold，不是三個真實模型 Agent 的品質 benchmark。 |
| 選定模式是否真的有驗證關卡 | `planning_workflow` 的 `plan`／`collect_inputs`／`execute`／`verify`；錯誤結果回覆 `verification_failed` | 不執行正式畢業審查、選課或長期記憶寫入。 |
| 相同流程能否換編排實作 | 課程 QA 與規劃皆可選 Manual／LangGraph，共用資料與檢查 | 單次速度或已用框架，不證明更便宜、更好或多 Agent。 |

### 課程 QA 的編排比較

`/api/ask` 的 `executor` 接受 `manual` 或 `langgraph`，省略時使用 LangGraph。Manual 以迴圈依序執行節點；LangGraph 以 `StateGraph` 編譯相同節點，透過條件路徑在產生回應時結束。兩者都留下本次執行器、run ID、節點耗時與停止原因；這些是單次執行紀錄，不是持久化對話記憶。

先前 Week 6 比較保留相同課綱、問題分類、工具、檢索、Gemini prompt 與驗證規則。當時 5 個離線案例比較兩個執行器；429／timeout 是注入測試，標為 `LIVE_NOT_RUN`。該次 Gemini 比較為 2 題 × 2 執行器，共 4 次成功請求、2,224 tokens；其中 Q01 Manual 需要一次確定性事實補充。這是 2026-10-13 的歷史紀錄；2026-12-22 用目前程式重跑，5 個離線案例仍一致，2 題 × 2 執行器共 8 次 Gemini 請求都通過，注入的 429／timeout 會重試一次後停止。

本輪[固定案例評估](../artifacts/domain-evaluation-live.json)另以 10 題公開課程問題跑兩種離線執行器，20 次符合預期；5 個合成領域檢查通過。兩門不同課程各跑 Manual／LangGraph 的 Gemini 回答，共 4 次、1,954 tokens、0 次重試，最終回答都通過必要事實、引用與數字檢查；其中 2 次 Manual 回答由程式補足來源已有的必要事實。樣本只支持這些固定輸入的事實與引用核對，不能判斷哪個執行器品質、速度較佳，也不是學生任務效益評估。

課程問答自 2026-12-22 起預設使用 LangGraph，Manual 保留在 Dev 介面供比較；補資料規劃流程仍預設 Manual。兩者步驟與結果相同，少量 Live 樣本不能支持速度或費用排名。完整取捨、重跑方式與限制見 [Week 6 決策紀錄](course-alignment.md#week06---orchestration)，逐次結果見 [Week 6 比較證據](../artifacts/week06-orchestration-evidence.json)。

### 可中斷的規劃流程

`POST /api/planning-workflow` 是修課計畫的補資料入口，與原有 `/api/ask` 課程 RAG 問答分開。需求分流為課綱、入學年度規則與候選規劃；缺欄位時回覆 `needs_input`，前端顯示補充表單，使用者送出後才繼續。流程採 Plan → Execute → Verify；Manual 與 LangGraph 共用來源、候選邏輯及結果檢查。LangGraph 使用條件路徑、記憶體 checkpoint、`interrupt()` 與 `Command(resume=...)`。不執行保存或選課，也不傳個人資料給 Gemini。流程只在本機記憶體中短暫保留，不是多使用者授權或重啟後續接；詳見 [規劃流程與驗證（歷史版本）](https://github.com/SoWiEee/nutn-agent-2026f-team01-graduation-planner/blob/8349347086511f5eaa866dc8776a9647e7bde878/docs/planning-workflow.md)。

Dev 中 `collect_inputs` 的 `paused`／`passed` 分別代表等待補充與恢復，不是重複寫入；`verify` 未通過時會阻止結果回傳。累積耗時包含節點之外的框架成本；單次執行不能判定框架優劣。人工截圖、同條件測試與計時限制分別說明於 [紀錄判讀與人工操作證據（歷史版本）](https://github.com/SoWiEee/nutn-agent-2026f-team01-graduation-planner/blob/8349347086511f5eaa866dc8776a9647e7bde878/docs/planning-workflow.md#如何判讀暫停與恢復)。

## 5. 啟動與驗證

### 開發模式

```powershell
# Terminal 1：後端 API
uv run python -m nutn_agent.web

# Terminal 2：Vue 開發伺服器
cd frontend
vp install
vp dev --host 127.0.0.1
```

開啟 `http://127.0.0.1:5173/courses`。Vue Router 使用 history 路由；Vite+ 會將 `/api` 與 `/mcp` 代理到由 Uvicorn 啟動的 FastAPI `127.0.0.1:8765`。正式 HTTP Host 對已知前端路由提供 SPA 入口，支援直接開啟與重新整理；不存在的靜態檔案與 API 不會回傳 SPA HTML。舊的 hash 分頁網址已捨棄，頁內可存取性與工具紀錄錨點仍保留。

### Production-like 靜態入口

```powershell
cd frontend
vp build
cd ..
uv run python -m nutn_agent.web
```

開啟 `http://127.0.0.1:8765`。FastAPI 會從 `frontend/dist` 提供 Vue build；沒有 build 時會明確回傳前端尚未建置，而不會退回舊版頁面。

### 系統目前不宣稱的事情

- 固定 fixture 不等於即時課程、目前開課或學生個人修課紀錄。
- RAG 不能代替正式畢業審查；正式資格仍要以系所與校方紀錄為準。
- MCP 目前是課堂用的最小 JSON-RPC surface，不宣稱涵蓋完整 Streamable HTTP transport、session 或 OAuth。
- `.local/plan_drafts.json` 是單一本機 process 的草稿 store，不是校務資料庫；多使用者部署前需要交易型儲存與身份／權限設計。
