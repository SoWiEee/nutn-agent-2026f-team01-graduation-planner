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
vp test --run
vp exec vue-tsc -b
vp build
```

## 使用者介面與開發展示

右上角的「開發展示」切換按鈕控制技術資訊的顯示，預設關閉。

- 使用者介面：保留課程問答、來源、證據不足的說明、操作進度與草稿保存結果。
- 開發展示：另外顯示檢索分數、生成診斷，以及讀取／保存工具的執行紀錄與 `functionResponse`，供課堂 Demo 查閱。

兩種介面使用同一套 API 與工具流程；切換不送出查詢或保存，也不清除本次答案、輸入或已保存的草稿摘要。顯示偏好保留在目前分頁的 sessionStorage；重新整理後執行紀錄不保留。這不是累積操作歷史或持久化稽核日誌。

切換僅控制畫面，不是權限或安全隔離。使用者介面仍可能收到 API 的診斷資料；真正公開部署前，需另外處理登入、授權與伺服器端診斷資料的存取限制。
