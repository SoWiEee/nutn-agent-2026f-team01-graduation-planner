# Week 6：同一個問答流程，兩種編排方式

這週不新增一個聊天機器人，而是把既有「讀課程資料 → 找證據 → 回答」流程，分別用手寫程式和 LangGraph 執行。要比較的是誰安排步驟，不是誰取得更多權限。投影片檔名為 Week6，封面仍使用 Week 05；本文依 Frameworks & Orchestration 主題命名。

## 使用者與開發者各看到什麼

一般使用者照常選課、提問、開啟 Gemini 和查看引用，不需要理解框架。預設執行器仍是 Manual。

開啟右上角 Dev 後，提問區會出現「下一次提問的執行方式」。選擇 Manual 或 LangGraph 不會立即執行，也不會同時送出兩份模型請求。再次按下提問才使用所選執行器；每份回答最多一次 Gemini 請求。關閉 Dev 不清除選擇，亦不變更既有結果。紀錄顯示該次實際執行器，而非目前選項。

開發紀錄包含 run ID、框架版本、節點順序、各步驟與總耗時、停止原因、模型請求嘗試次數與重試次數。這是本次工作階段的紀錄，不是持久化的對話記憶，也不是串流節點進度。

## 保留、替換與轉接

| 分類 | 內容 |
| --- | --- |
| 保留 | 同一份課綱、分類器、受控唯讀工具、檢索排序、證據 gate、Gemini prompt、事實與引用檢查 |
| 替換 | 手寫的逐步執行與提前停止，改由 LangGraph `StateGraph` 的節點／條件路徑安排 |
| Adapter | `/api/ask` 的 `executor` 欄位與共用執行紀錄；Vue Dev 面板提供選項與結果 |

兩種版本執行相同五個步驟：判斷問題、讀取課程、檢索、證據檢查、生成與驗證。問題不支援就在第一步停止；工具失敗不檢索；證據不足不生成；模型失敗不自動重試。框架不連接草稿保存、不取得學生紀錄、不登入 iSTU，也不增加 MCP 工具權限。

本次 Gemini Live 驗證的是 Host 決定讀取後的 RAG 生成流程，不是 Gemini 自主提出 `functionCall`。Week 5 的模型工具提案與 `functionResponse` 證據仍是另一份驗證。

## 重跑方式

先在專案根目錄執行 `uv sync`，然後：

```powershell
uv run python -m unittest discover -s tests -q
uv run python scripts/run_week6_orchestration_evidence.py --output artifacts/week06-offline-rerun.json
```

真實 Gemini 使用既有本機 `.env` 的 Project／model 設定與 Google Cloud ADC，不需要學生系統密碼：

```powershell
uv run python scripts/run_week6_orchestration_evidence.py --live --output artifacts/week06-live-rerun.json
```

Live runner 最多四次請求，單次 HTTP timeout 30 秒，SDK／Host 均不自動重試；首次失敗或品質檢查不通過就停止批次。這不是費用估算器，失敗請求是否計費依供應商規則；請先確認額度。輸出不保存憑證或個人資料。

API 仍為 `POST /api/ask`，增加 `executor: "manual" | "langgraph"`，省略時預設 Manual。未知值在讀取資料或呼叫模型前回覆 400；框架無法載入時回覆服務錯誤，不偷偷改用 Manual。

## 本次驗證

完整來源、run ID、請求內容、工具結果、引用、token 使用量與回答見 [比較紀錄](../artifacts/week06-orchestration-evidence.json)。

| 項目 | 結果 |
| --- | --- |
| 離線同條件比較 | PASS：正常問答、改寫問答、缺證據、不支援、第二門課，共 5 例 × 2 執行器 |
| 工具失敗／缺證據 | PASS：停止後不呼叫生成器 |
| 注入 Gemini 429／timeout | PASS：各執行器各一例，一次嘗試、零重試；`LIVE_NOT_RUN`，不冒稱供應商真實故障 |
| 真實 Gemini | `LIVE_PASS`：2 例 × 2 執行器，4 次請求，共 2,224 tokens |
| 最終引用與事實覆蓋 | PASS：Q01 為 3/3，Q02 為 2/2；無不支持的引用或數字 |
| 原始模型完整性 | 有限制：Q01 Manual 使用一次確定性事實補充，artifact 的 `answer_completion.applied` 為 true |

Live 回答不要求逐字相同，而是核對相同證據、引用、必要事實與停止結果。耗時包含首次 import、graph 編譯與網路延遲；本次樣本不足以推論哪個版本比較快或便宜。

受測版本是未提交的工作樹：紀錄附 base commit 與核心檔案 SHA-256，不把上一個 commit 冒稱成本次程式。瀏覽器實際視覺／點擊驗證仍待補，單元測試與建置不等同 UI Live 成功。

Live 後另修正一行生成後事實檢查失敗的請求計數；`post_live_verification` 保留修改前的受測 hash，另列最終 hash、差異和獨立 mock 驗證。沒有為這項計數修正再消耗 Gemini 額度。

## 一頁 Architecture／Framework Decision Record

**決策：**加入可切換的 LangGraph 編排版本供教學比較，正式預設保留 Manual。框架為 LangGraph 1.2.15，以 `uv.lock` 鎖定。

**原因：**目前流程只有五個明確步驟，手寫版已容易理解。框架版讓狀態與停止路徑有明確結構，後續若要比較控制模式可沿用，但目前沒有足夠證據顯示全面採用更划算。

**成本：**新增框架及其傳遞依賴、圖建立與編譯成本、框架版本相容性維護。沒有加入 checkpoint、持久記憶、multi-agent 或自動重試；這些不是本週必要範圍。

**安全邊界：**模型只整理已通過 gate 的公開課綱證據；輸入、讀取權限、生成結果驗證仍由 Host 控制，寫入確認／防重複機制不變。

**回退：**Dev 選 Manual，或 API 省略 `executor`，即可回到手寫編排。關閉 Dev 只隱藏紀錄，不是回退指令。若未來移除框架，先移除 UI 選項與 graph 分支，再移除依賴並重跑同一套驗證。

**補驗證：**一般／Dev 介面的人工操作；較多課程／問題樣本；若擴大流程，再比較框架的維護成本、品質、延遲與 token 使用。
