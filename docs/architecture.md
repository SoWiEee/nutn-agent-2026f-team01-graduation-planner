# NUTN Planner 系統架構

## 給評閱者：先看兩張概念圖

本專題讓學生先理解課程，再保存修課規劃草稿。以下兩張圖以使用者操作與系統分工為主；程式名稱、API 路徑與資料格式放在後面的技術說明。

- [RAG：先找課綱證據，再回答問題](diagrams/rag-concept.html)
- [Tool Call／MCP：確認後才執行，結果留下紀錄](diagrams/tool-call-concept.html)

HTML 架構圖請下載後用瀏覽器開啟。GitHub 頁面會顯示檔案內容，無法直接呈現互動圖。

### RAG 負責「回答有沒有根據」

學生選擇課程並提問後，系統讀取已收錄的官方課綱，找出與問題相關的片段，再檢查是否涵蓋回答需要的內容。證據足夠時，可直接顯示證據摘要，或交給 Gemini 整理回答；證據不足時，系統說明缺口，讓學生查看課綱或向教師確認。回答附上來源，方便評閱者核對。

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

目前使用固定學期的課綱資料；草稿保存只做規劃筆記。這些流程不代表正式選課、即時開課查詢或畢業資格審查。

## 技術補充與驗證入口

Week 6 在同一個 `/api/ask` 問答入口比較手寫 Manual 與實際 LangGraph `StateGraph`：框架負責安排步驟與停止路徑，兩者共用資料讀取、檢索、證據 gate 和生成驗證。預設為 Manual；只有 Dev 介面提供下一次提問的執行器選項，切換不立即執行，也不自動送出兩份模型請求。關閉 Dev 不重設選擇。保存草稿與 MCP 的權限不變；詳見 [編排方式與 Architecture／Framework Decision Record](week06-frameworks-orchestration.md)。

這份文件回答三個問題：系統現在由哪些部分組成、RAG 問答怎麼從課綱證據產生回答，以及 Tool Use／Function Calling／MCP 如何把「讀取」與「寫入」控制在可驗證的邊界內。

先記住一個原則：模型可以提出建議，但不能因為模型說「完成了」就當成真的完成。實際工具結果、Host 驗證、寫入狀態與來源證據，才是系統的判定依據。

## 1. 先看目前系統

目前產品是一個本機優先的課程理解與修課規劃 Agent：前端讓學生選課、提問與保存規劃草稿；Python 後端保留 RAG、Tool Host、MCP 與 Gemini 整合；課程資料以固定的官方課綱摘要 fixture 驗證。現在的 HTTP adapter 是 Python 標準庫 `http.server`（`nutn_agent.web`），FastAPI 是後續可獨立驗證的遷移階段，不是目前執行中的元件。

```mermaid
flowchart TB
    User[學生／教授／評閱者]

    subgraph Frontend[Vue 前端]
        UI[課程探索與修課計畫 UI]
        State[Pinia：課程目錄／草稿狀態]
        Fetch[Typed fetch API client]
        UI --> State
        UI --> Fetch
    end

    subgraph Host[HTTP Host：nutn_agent.web]
        Meta[GET /api/meta]
        Ask[POST /api/ask]
        ToolAPI[POST /api/tool-use]
        MCP[POST /mcp／GET /api/tools]
        Static[frontend/dist 靜態入口]
    end

    subgraph Core[Python 核心]
        Answer[answer_question]
        Executor{orchestration.execute：選擇編排}
        Manual[Manual：逐步執行與提前停止]
        LangGraph[LangGraph StateGraph：節點與條件路徑]
        Prepare[prepare：判斷問題]
        ReadCourse[read_course：受控讀取]
        Service[retrieve：run_query]
        Retrieval[BM25 + TF-IDF + RRF]
        Gate[evidence_gate：不足就停止]
        Generate[generate：offline／Gemini]
        Validate[共用事實覆蓋／引用／數字檢查]
        ToolHost[ToolHost：schema／語意／確認／idempotency]
        Function[agent.py：manual Function Calling loop]
        McpServer[mcp.py：JSON-RPC MCP surface]
    end

    subgraph Data[資料與狀態]
        Corpus[data/corpus.json]
        Registry[data/source_registry.json]
        Eval[eval/fixed_queries.json]
        Drafts[.local/plan_drafts.json]
    end

    User --> UI
    Fetch -->|HTTP| Host
    Static --> UI
    Meta --> State
    Ask --> Answer
    ToolAPI --> ToolHost
    MCP --> McpServer --> ToolHost
    Function --> ToolHost
    Answer --> Executor
    Executor --> Manual --> Prepare
    Executor --> LangGraph --> Prepare
    Prepare --> ReadCourse --> Service --> Gate --> Generate --> Validate
    ReadCourse --> ToolHost
    Service --> Retrieval
    Retrieval --> Corpus
    Service --> Registry
    Answer --> Registry
    ToolHost --> Corpus
    ToolHost --> Registry
    ToolHost --> Drafts
    Eval -.固定測試問題.-> Service
```

### 元件怎麼分工

| 元件 | 做什麼 | 不做什麼 |
| --- | --- | --- |
| Vue／Pinia | 顯示課程、送出問題、呈現引用與 Tool-Use trace、送出草稿保存；Dev 可選下一次提問的執行器並查看編排紀錄 | 不保存 Gemini 金鑰；不自行判定工具成功；不送出正式選課 |
| `nutn_agent.web` | 提供 API、靜態前端入口，組合 RAG 與工具結果 | 不把模型文字當成寫入證據 |
| `nutn_agent.orchestration` | 以 Manual 或 LangGraph `StateGraph` 執行同一組節點，記錄順序、耗時與停止原因 | 不變更檢查或工具權限；不自動雙跑或重試模型請求 |
| `nutn_agent.service`／`retrieval` | 從允許的課程片段中檢索、融合排序、檢查證據覆蓋 | 不補寫課綱沒有記載的事實 |
| `nutn_agent.tool_use.ToolHost` | 驗證工具輸入、來源狀態、使用者確認、寫入防重複 | 不登入校務系統；不判定正式畢業資格 |
| `nutn_agent.agent` | 執行手動 Function Calling loop，保存 proposal、result、`functionResponse` 與摘要 | 不開啟 SDK 自動執行工具 |
| `nutn_agent.mcp` | 提供最小 JSON-RPC `initialize`、`tools/list`、`tools/call` | 不取代 Host 的授權與確認邏輯 |
| `data/` | 提供固定課綱證據、官方來源 metadata 與測試問題 | 不能證明即時開課、個人修課狀態或正式畢業資格 |

### 目前可操作的兩條主流程

1. **課程問答**：選課 → 送出問題 → 選定編排執行器 → `prepare` 判斷問題 → `read_course` 透過 Host 呼叫 `read_course_data` → `retrieve` 檢索 → `evidence_gate` 檢查 → `generate` 生成與驗證 → UI 顯示答案、引用與 read trace。Manual 與 LangGraph 共用這五個節點；問題不支援、工具失敗或證據不足時都提前停止，模型失敗不自動重試。
2. **保存規劃草稿**：進入修課計畫 → 填寫學期與可選備註 → 按下「保存草稿」即代表本次確認 → Host 執行 `save_plan_draft` → 回傳 `draft_id`、寫入狀態與 write trace。這不等於選課。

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

- [Week 3 Baseline Declaration](baseline-declaration.md)：固定 deterministic baseline 的輸入、輸出、schema、grounding 與 known failure。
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

- [Week 5 Tool-Use／MCP 契約與操作說明](week05-tool-use-mcp.md)：工具 schema、MCP request、UI 一讀一寫操作與重跑方式。
- [Week 5 evidence artifact](../artifacts/week05-tool-use-evidence.json)：`function_call_trace`、MCP `tools/list`／`tools/call`、確認閘門、idempotency、429／timeout deterministic failure。
- [Week 5 tests](../tests/test_week5_tool_use.py)：寫入確認、重送、MCP allowlist、工具流程與可重現失敗案例。
- [Week 5 動態架構圖](week5-tool-use-architecture.html)：可互動查看 Tool Use、Host、MCP 與資料狀態的關係。

## 4. Week 6：編排比較與採用決策

`/api/ask` 的 `executor` 接受 `manual` 或 `langgraph`，省略時使用 Manual。Manual 以迴圈依序執行節點；LangGraph 以 `StateGraph` 編譯相同節點，透過條件路徑在產生回應時結束。兩者都留下本次執行器、run ID、節點耗時與停止原因；這些是單次執行紀錄，不是持久化對話記憶。

比較保留相同課綱、問題分類、工具、檢索、Gemini prompt 與驗證規則。5 個離線案例均比較兩個執行器；429／timeout 是注入測試，標為 `LIVE_NOT_RUN`。真實 Gemini 比較為 2 題 × 2 執行器，共 4 次成功請求、2,224 tokens；其中 Q01 Manual 需要一次確定性事實補充，最終引用與事實覆蓋才完整。這次 Live 驗證的是 Host 先讀取資料的 RAG 生成，不是模型自主提出工具呼叫。

目前保留 Manual 為預設，LangGraph 供教學比較：五個固定步驟尚不足以證明引入框架能降低成本，少量 Live 樣本也不能支持速度或費用排名。完整取捨、重跑方式與限制見 [Week 6 決策紀錄](week06-frameworks-orchestration.md)，逐次結果見 [Week 6 比較證據](../artifacts/week06-orchestration-evidence.json)。

## 5. 啟動與驗證

### 可中斷的規劃流程

`POST /api/planning-workflow` 是修課計畫的補資料入口，與原有 `/api/ask` 課程 RAG 問答分開。需求分流為課綱、入學年度規則與候選規劃；缺欄位時回覆 `needs_input`，前端顯示補充表單，使用者送出後才繼續。流程採 Plan → Execute → Verify；Manual 與 LangGraph 共用來源、候選邏輯及結果檢查。LangGraph 使用條件路徑、記憶體 checkpoint、`interrupt()` 與 `Command(resume=...)`。不執行保存或選課，也不傳個人資料給 Gemini。流程只在本機記憶體中短暫保留，不是多使用者授權或重啟後續接；詳見 [規劃流程與驗證](planning-workflow.md)。

Dev 中 `collect_inputs` 的 `paused`／`passed` 分別代表等待補充與恢復，不是重複寫入；`verify` 未通過時會阻止結果回傳。累積耗時包含節點之外的框架成本；單次執行不能判定框架優劣。人工截圖、同條件測試與計時限制分別說明於 [紀錄判讀與人工操作證據](planning-workflow.md#如何判讀暫停與恢復)。

### 開發模式

```powershell
# Terminal 1：後端 API
uv run python -m nutn_agent.web

# Terminal 2：Vue 開發伺服器
cd frontend
vp install
vp dev --host 127.0.0.1
```

開啟 `http://127.0.0.1:5173/courses`。Vue Router 使用 history 路由；Vite+ 會將 `/api` 與 `/mcp` 代理到 `127.0.0.1:8765`。正式 HTTP Host 對已知前端路由提供 SPA 入口，支援直接開啟與重新整理；不存在的靜態檔案與 API 不會回傳 SPA HTML。舊的 hash 分頁網址已捨棄，頁內可存取性與工具紀錄錨點仍保留。

### Production-like 靜態入口

```powershell
cd frontend
vp build
cd ..
uv run python -m nutn_agent.web
```

開啟 `http://127.0.0.1:8765`。後端會從 `frontend/dist` 提供 Vue build；沒有 build 時會明確回傳前端尚未建置，而不會退回舊版頁面。

### 系統目前不宣稱的事情

- 固定 fixture 不等於即時課程、目前開課或學生個人修課紀錄。
- RAG 不能代替正式畢業審查；正式資格仍要以系所與校方紀錄為準。
- MCP 目前是課堂用的最小 JSON-RPC surface，不宣稱涵蓋完整 Streamable HTTP transport、session 或 OAuth。
- `.local/plan_drafts.json` 是單一本機 process 的草稿 store，不是校務資料庫；多使用者部署前需要交易型儲存與身份／權限設計。
