# Vue + FastAPI 前後端分離遷移計畫

狀態：Vue 前端切換完成；FastAPI／Uvicorn HTTP adapter 已接入目前工作版本，沿用既有 Python domain、API 契約與 `frontend/dist` 靜態入口。

## 決策

採用「先分離責任，再分離部署」的遷移方式：

- 前端改用 Vue 3 + TypeScript + pnpm + Vite+ + Pinia。
- 後端使用 FastAPI／Uvicorn 提供 API 與前端靜態檔；Python 套件與命令由 `uv` 管理，既有 Python domain／Tool-Use／RAG 核心不重寫。
- 第一階段不改 UI 設計、不改 Tool-Use 契約、不改資料語意，也不把保存草稿延伸成實際選課。
- Vue 版已通過 parity 驗收，舊的 `web/` 已移除；後端正式靜態入口改為 `frontend/dist`。

目前的 `nutn_agent.web` 同時定義 FastAPI routes 與本機服務流程；`read_course_data`、RAG、草稿保存與 MCP 保持各自的 Python 模組邊界。這次遷移更換 HTTP adapter，沒有重寫核心流程。

## 目標結構

```text
repo/
├─ frontend/                       # Vue app，pnpm + Vite+
│  ├─ src/
│  │  ├─ app/                      # root layout 與全域 providers
│  │  ├─ components/               # 課程卡、問答區、Tool-Use trace、草稿表單
│  │  ├─ stores/                   # Pinia：catalog、query、draft
│  │  ├─ api/                      # typed fetch；集中處理 HTTP 錯誤
│  │  └─ styles/                   # 從舊版 CSS 原樣搬移後由 Vue 使用
│  ├─ package.json
│  └─ vite.config.ts
├─ nutn_agent/                     # Python domain、RAG、ToolHost、MCP
│  ├─ web.py                       # FastAPI app／HTTP routes／本機靜態入口
│  └─ ...
├─ data/                           # 課程來源與固定 fixture
├─ tests/                          # Python API／domain／Tool-Use tests
└─ docs/
   ├─ frontend-backend-separation-plan.md
   └─ frontend-backend-separation-architecture.html
```

## API 邊界先固定

Vue 先只依賴目前已存在、且可由現有測試驗證的 HTTP surface：

| Endpoint | Vue 用途 | 狀態 |
| --- | --- | --- |
| `GET /api/meta` | 載入課程目錄、範例問題與工具能力 | 保留 |
| `POST /api/ask` | 課程問答；回傳答案、引用、RAG 與 Tool-Use trace | 保留 |
| `POST /api/tool-use` | Week 5 證據與測試流程 | 保留，必要時限制為 debug／驗收入口 |
| `POST /mcp` | `initialize`、`tools/list`、唯讀 `tools/call` | 保留 |
| 既有草稿入口（`/api/tool-use` 的 `save_plan_draft`） | 確認後保存規劃草稿 | 先盤點現有 route，再補 typed contract |

API response 要保留現有的 `status`、`tool_use.trace`、`retrieval.citations`、`generation` 與 draft idempotency 欄位。前端不得自行推導「工具已成功」；只顯示後端回傳的證據。

## UI 原樣搬移策略

以舊版頁面快照與既有 API fixture 為 parity baseline，依下列順序搬移：

1. **建立 snapshot**：記錄 `/courses`、`/plan`、`/about` 等路由的文字、DOM 可存取名稱、課程卡數量、responsive breakpoint 與 Tool-Use 提示。
2. **先搬 CSS 與內容**：Vue component 只負責 template／事件綁定，第一版不重新命名 class、不換色彩、不改 spacing。
3. **先搬課程探索**：`/api/meta` → `catalogStore` → 課程卡與官方來源連結。
4. **再搬 RAG 問答**：`queryStore` 保存 loading、答案、引用、`read_course_data` trace 與錯誤狀態；保留 `使用 Gemini` 切換。
5. **最後搬草稿保存**：`draftStore` 管理課程、學期、備註與確認／重送狀態；空備註仍可保存，未確認不得寫入。
6. **切換驗收**：Vue 對同一組 API fixture 做結果比對，通過後將後端 static entrypoint 切換到 `frontend/dist`，並移除舊靜態頁面。

Parity 不只看畫面截圖，還要包含：鍵盤操作、ARIA label、history URL、空狀態、429／timeout 訊息、Tool-Use 短提示、引用連結與手機版斷點。

## Pinia 邊界

- `catalogStore`：課程清單、目前課程、範例問題、官方來源。
- `queryStore`：問題、回答模式、loading、回答、citations、RAG 結果與 Tool-Use trace。
- `draftStore`：表單值、確認狀態、request ID、保存結果與 idempotency 錯誤。

不先引入全域 event bus、複雜的 domain class 或 API client generator；三個 store 已能覆蓋目前 UI，避免把後端證據模型再複製一份。

## 套件政策

### 第一批

- Frontend runtime：`vue`、`pinia`、`typescript`。
- Frontend toolchain：`vite-plus`，由 `pnpm` workspace 管理；以 `vp dev`、`vp check`、`vp test`、`vp build` 為標準命令。
- Backend API：`fastapi`、`uvicorn`、`pydantic`，由 `uv` 管理。

### 暫不加入

- 不加 Axios：原生 `fetch` 已足夠，且可直接保留現有 JSON contract。
- 已採用 Vue Router history mode：頁面使用 `/courses`、`/plan` 等路徑，正式服務支援直接開啟與重新整理；舊 hash URL 不再支援。
- 不加 Tailwind 或 UI component library：避免改變既有 CSS 視覺。
- 不加 TanStack Vue Query：等有快取、並行查詢或背景 refetch 需求再評估。

## 分階段工作

| 階段 | 產出 | 完成條件 |
| --- | --- | --- |
| 0. 基線 | `9da8ded` | 舊版 29 tests pass，已 push |
| 1. Contract freeze | API response 型別與 endpoint tests | Vue 不需讀 Python 內部模組 |
| 2. Vue shell | `frontend/`、pnpm／Vite+、Vue layout、原 CSS | `vp check`、`vp build` 通過 |
| 3. Course parity | 課程卡、來源連結、課程切換 | 四門課與舊版內容一致 |
| 4. Query parity | RAG、Gemini、Tool-Use trace、錯誤提示 | 課程探索、Gemini、read trace、429／timeout 顯示與檢索 inspector 已完成 |
| 5. Draft parity | 草稿表單與保存流程 | 已完成 Vue `/plan`；空備註可保存，按鈕即確認，write trace 可見；早期 hash snapshot 僅作遷移歷史，不是目前入口 |
| 6. Cutover | 後端 static entrypoint → `frontend/dist` | 已完成；`web/` 已移除，production smoke 通過 |
| 7. FastAPI adapter | FastAPI routes、Uvicorn 啟動與 ASGI endpoint tests | 已完成；既有 API／來源檢查／body 上限與靜態入口保留，86 個後端測試通過 |
| 8. GitHub Actions CI | 鎖定依賴安裝、前後端測試與建置 | 已新增 `.github/workflows/ci.yml`；涵蓋 push main、PR 與手動執行 |

## 已完成的實作切片

Vue 前端完整切片已完成：

1. 不動 `nutn_agent/tool_use.py`、RAG 與 MCP。
2. 建立 `frontend/` 和 `package.json`／`vite.config.ts`。
3. 將 sidebar、brand、課程卡、RAG 問答、Tool-Use evidence、修課草稿與原有開發中頁面搬成 Vue component。
4. 以 `GET /api/meta` 驗證四門課與官方來源。
5. 以 `POST /api/ask` 驗證離線／Gemini 問答與 `read_course_data` trace。
6. 以 `POST /api/tool-use` 驗證空備註保存、`save_plan_draft` write trace 與寫入後狀態。
7. `frontend/dist` 靜態入口與 API smoke 通過，刪除舊 `web/`。
8. 將同一 HTTP surface 移到 FastAPI，使用 Uvicorn 啟動；endpoint tests 改用 ASGI TestClient，保留 local-only host、同源檢查、4 KB request body 上限與靜態檔路徑限制。

後續可再拆分 FastAPI routers 與 Vue components；目前先保留既有 API、Tool-Use 與資料契約。

這樣每一步都可單獨回退，且不會讓前後端拆分與 Tool-Use 功能同時變動。
