# NUTN Planner 前端

這是 NUTN 資工系課程理解與畢業規劃 Agent 的 Vue 3 前端，使用 TypeScript、Pinia 與 Vite+。課程探索、RAG 問答、Tool-Use 證據、修課草稿與原有開發中頁面都已在此入口運作。

## 開發

先啟動後端：

```powershell
uv run python -m nutn_agent.web
```

再在本目錄啟動前端：

```powershell
vp install
vp dev --host 127.0.0.1
```

開啟 `http://127.0.0.1:5173/#courses`。Vite+ dev proxy 會把 `/api` 與 `/mcp` 轉到 `http://127.0.0.1:8765`。

正式靜態入口由後端服務 `frontend/dist`；修改前端後先執行 `vp build`，再啟動後端即可由 `http://127.0.0.1:8765` 開啟整個 Vue app。

## 驗證

```powershell
vp check
vp exec vue-tsc -b
vp build
```
