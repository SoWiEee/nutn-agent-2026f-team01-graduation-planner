# NUTN Planner 系統架構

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
        Service[RAG service：run_query]
        Retrieval[BM25 + TF-IDF + RRF]
        Generate[offline／Gemini generation]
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
    Answer --> ToolHost
    Answer --> Service --> Retrieval
    Answer --> Generate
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
| Vue／Pinia | 顯示課程、送出問題、呈現引用與 Tool-Use trace、送出草稿保存 | 不保存 Gemini 金鑰；不自行判定工具成功；不送出正式選課 |
| `nutn_agent.web` | 提供 API、靜態前端入口，組合 RAG 與工具結果 | 不把模型文字當成寫入證據 |
| `nutn_agent.service`／`retrieval` | 從允許的課程片段中檢索、融合排序、檢查證據覆蓋 | 不補寫課綱沒有記載的事實 |
| `nutn_agent.tool_use.ToolHost` | 驗證工具輸入、來源狀態、使用者確認、寫入防重複 | 不登入校務系統；不判定正式畢業資格 |
| `nutn_agent.agent` | 執行手動 Function Calling loop，保存 proposal、result、`functionResponse` 與摘要 | 不開啟 SDK 自動執行工具 |
| `nutn_agent.mcp` | 提供最小 JSON-RPC `initialize`、`tools/list`、`tools/call` | 不取代 Host 的授權與確認邏輯 |
| `data/` | 提供固定課綱證據、官方來源 metadata 與測試問題 | 不能證明即時開課、個人修課狀態或正式畢業資格 |

### 目前可操作的兩條主流程

1. **課程問答**：選課 → 送出問題 → Host 先呼叫 `read_course_data` → RAG 檢索 → 證據足夠才生成 → UI 顯示答案、引用與 read trace。
2. **保存規劃草稿**：進入修課計畫 → 填寫學期與可選備註 → 按下「保存草稿」即代表本次確認 → Host 執行 `save_plan_draft` → 回傳 `draft_id`、寫入狀態與 write trace。這不等於選課。

## 2. Week 3／4：從可重現 baseline 到 RAG

Week 3 先固定輸入、輸出、schema 與 grounding 的驗證方式；Week 4 再把課程課綱轉成可檢索的 evidence chunks，驗證「回答前先找到必要證據」以及「模型回答要能回到同一批證據」。

```mermaid
flowchart LR
    Q[學生問題＋course_id]
    Classify{classify_question<br/>判定問題面向}
    Unsupported[unsupported<br/>停止，不進行生成]
    Read[read_course_data<br/>唯讀取得課程 chunks]
    Normalize[以 tool result 建立<br/>本輪 RAG corpus]
    Retrieve[run_query]
    BM25[BM25 lexical score]
    TFIDF[TF-IDF cosine score]
    RRF[RRF fusion<br/>k=60，取 top-k]
    Gate{必要面向都有證據？}
    Insufficient[insufficient_evidence<br/>列出缺口，不生成]
    Offline[offline<br/>證據摘要]
    Gemini[Gemini Enterprise<br/>依固定證據生成]
    Validate[coverage／citation／numeric<br/>validation]
    Response[AskResponse：answer<br/>retrieval／generation／tool_use]

    Q --> Classify
    Classify -->|無法判定或超出範圍| Unsupported
    Classify -->|required_aspects| Read --> Normalize --> Retrieve
    Retrieve --> BM25
    Retrieve --> TFIDF
    BM25 --> RRF
    TFIDF --> RRF
    RRF --> Gate
    Gate -->|否| Insufficient
    Gate -->|是| Offline
    Gate -->|是且 mode=gemini_enterprise| Gemini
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
    participant Model as Gemini／Function Calling
    participant Host as Host validation
    participant Tool as ToolHost
    participant Store as 課程資料／草稿檔
    participant Model2 as Gemini summary

    Model->>Host: model proposal：name＋arguments
    Host->>Host: schema、語意、來源／權限檢查
    alt 讀取工具
        Host->>Tool: read_course_data(course_id)
        Tool->>Store: read-only
        Store-->>Tool: course chunks＋source metadata
        Tool-->>Host: tool_result
    else 寫入工具且未確認
        Host-->>Model: functionResponse：CONFIRMATION_REQUIRED
    else 寫入工具且已確認
        Host->>Tool: save_plan_draft(arguments)
        Tool->>Store: atomic write with request_id
        Store-->>Tool: persisted result／replayed result
        Tool-->>Host: tool_result
    end
    Host-->>Model: functionResponse：result or error
    Host->>Host: 保存 trace：proposal／validation／result／response
    Host-->>Model2: tool result
    Model2-->>Host: summary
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

## 4. 啟動與驗證

### 開發模式

```powershell
# Terminal 1：後端 API
uv run python -m nutn_agent.web

# Terminal 2：Vue 開發伺服器
cd frontend
vp install
vp dev --host 127.0.0.1
```

開啟 `http://127.0.0.1:5173/#courses`。Vite+ 會將 `/api` 與 `/mcp` 代理到 `127.0.0.1:8765`。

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
