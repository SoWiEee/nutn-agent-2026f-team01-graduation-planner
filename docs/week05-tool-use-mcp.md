# Week 5：Tool Use、Function Calling 與 MCP

這一週把專案範圍壓在一個可驗證的「一讀一寫」切片：

- 讀取：`read_course_data`，讀取本機索引中的「計算機圖學」課程與來源資訊。
- 寫入：`save_plan_draft`，在使用者按下保存後保存修課規劃草稿；不送出選課、不登入校務系統。
- 查詢寫入結果：`get_plan_draft_status`，用相同 `request_id` 查詢已保存結果。

## 工具契約

| 工具 | 是否改變資料 | 執行前條件 | 成功證據 | 失敗／停止 |
| --- | --- | --- | --- | --- |
| `read_course_data` | 否 | `course_id` 必須是目前課程清單中的 ID，來源必須仍為 `active_for_fixture` | 回傳選定課程 chunks、來源 ID、版本與 URL | 來源停用時停止；唯讀來源故障才可由上層有限重試 |
| `save_plan_draft` | 是 | `request_id`、課程與學期通過 schema／語意檢查，備註可空，且 Host 收到明確確認 | 回傳 `draft_id`、`persisted=true`、`status=saved` | 未確認不寫入；同一 request ID 重送只回放原結果；不同 payload 停止 |
| `get_plan_draft_status` | 否 | `request_id` 格式正確 | 回傳 `saved` 或 `not_found` | 不重做寫入；先查狀態 |

Host 是授權與驗證邊界。模型只能提出 tool call；它不能自行決定是否跳過確認，也不能把合法 JSON 當成事實正確的證明。

## MCP surface

`POST /mcp` 提供 JSON-RPC MCP 的最小唯讀 surface：

- `initialize`
- `tools/list`
- `tools/call`（目前只公開 `read_course_data` 與 `get_plan_draft_status`）

寫入工具不透過這個預設 MCP allowlist 暴露；它要經過 Host 的 `/api/tool-use`，並且送出 `confirmed: true`。這保留了 MCP 與 Host 授權的界線。

```powershell
# 啟動 FastAPI／Uvicorn 服務
uv run python -m nutn_agent.web

# MCP tools/list
Invoke-RestMethod http://127.0.0.1:8765/api/tools

# MCP tools/call：唯讀查詢
Invoke-RestMethod http://127.0.0.1:8765/mcp -Method Post -ContentType 'application/json' -Body (@{
  jsonrpc='2.0'; id=1; method='tools/call'; params=@{
    name='read_course_data'; arguments=@{ course_id='computer-graphics' }
  }
} | ConvertTo-Json -Depth 10)
```

## 寫入與防重複

```powershell
# 第一次沒有確認：HTTP 409、CONFIRMATION_REQUIRED，不建立檔案
Invoke-RestMethod http://127.0.0.1:8765/api/tool-use -Method Post -ContentType 'application/json' -Body (@{
  tool='save_plan_draft'; confirmed=$false; arguments=@{
    request_id='demo-001'; course_id='computer-graphics'; semester='116-1'; plan_note='先閱讀課綱再評估。'
  }
} | ConvertTo-Json -Depth 10)

# 使用者確認後才保存；重送相同 request_id 會得到 replayed=true
Invoke-RestMethod http://127.0.0.1:8765/api/tool-use -Method Post -ContentType 'application/json' -Body (@{
  tool='save_plan_draft'; confirmed=$true; arguments=@{
    request_id='demo-001'; course_id='computer-graphics'; semester='116-1'; plan_note='先閱讀課綱再評估。'
  }
} | ConvertTo-Json -Depth 10)
```

本機保存位置是 `.local/plan_drafts.json`，已加入 `.gitignore`；它不是學生正式成績或選課資料。

## UI Tool-Use 證據

啟動 `uv run python -m nutn_agent.web` 後開啟 `http://127.0.0.1:8765`。FastAPI／Uvicorn 提供 HTTP 入口，RAG 問答與修課計畫頁會在正常操作流程中重現一讀一寫：

1. 在課程探索勾選課程、送出一個 RAG 問題；系統會先自動執行 `read_course_data`，回答下方的 Tool-Use 區塊可展開查看模型提案、Host 驗證、實際結果、`functionResponse` 與停止／重試欄位。
2. 進入修課計畫頁，填寫學期；規劃備註可留空，直接按「保存草稿」即代表使用者確認並執行 `save_plan_draft`，展開 write trace 可查看同一組證據鏈與 `draft_id`。
3. Tool-Use trace 由實際操作流程產生，不需要額外按 debug 按鈕；寫入頁面的短暫狀態會顯示 `工具呼叫中`、`工具完成` 或 `工具停止`。

## 可重跑證據

```powershell
python scripts/run_week5_tool_use_evidence.py
python -m unittest discover -s tests -v
```

證據會寫入 [`artifacts/week05-tool-use-evidence.json`](../artifacts/week05-tool-use-evidence.json)，包含：模型提案、Host 驗證、實際 tool result、`functionResponse`、寫入前確認、重送結果，以及 `GEMINI_429`／`GEMINI_TIMEOUT` 的 deterministic provider failure。預設的 `live_status` 是 `LIVE_NOT_RUN`；只有在已確認要使用雲端額度時才執行 `--live`，並記錄真實 Gemini 成功結果。
