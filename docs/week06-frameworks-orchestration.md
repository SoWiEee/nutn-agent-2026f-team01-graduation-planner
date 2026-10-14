# Week 6：控制模式軌跡與編排框架比較

這週不新增一個聊天機器人，而是把「控制模式」和「框架實作」拆成兩個問題：先比較三種控制軌跡，再固定同一個 Plan → Execute → Verify 流程比較 Manual 與 LangGraph。要比較的是誰安排步驟，不是誰取得更多權限。注意：目前 repository 內的 PDF 檔名含 Week6，但封面標示 Week 05；課程行事曆將 Week 6 列為 Agent Design Patterns & Scaffolds，應以授課要求為準。

## 三種控制模式：相同合成資料與工具

軌跡比較使用同一個「這筆修課紀錄能否採計」任務、同一組合成修課列與畢業規則工具，涵蓋缺課程代碼／通過狀態、未知課程代碼、證據完整三種案例。比較 Direct RAG、ReAct 與 Plan → Execute → Verify，不讀取本機 iSTU 明細，也不呼叫模型，讓差異集中在控制流程。

| 模式 | 軌跡 | 證據不足時的行為 |
| --- | --- | --- |
| Direct RAG | 一次讀取紀錄與規則，再依現有證據回答 | 明確回報不足，不計算未核實學分；沒有跨回合等待狀態 |
| ReAct | 讀取紀錄、觀察缺口，再決定是否讀規則或詢問學生 | 暫停並提出缺少的證據；完成資料後才繼續 |
| Plan → Execute → Verify | 先列出必要欄位，再讀來源，最後檢查每個採計條件 | Verify 阻止結果回傳，路由至人工補證；條件完整才計算 |

可重跑的三模式軌跡與同條件結果在 [pattern trajectory evidence](../artifacts/week06-pattern-trajectories.json)：

```powershell
uv run python scripts/run_week6_pattern_trajectories.py
```

這是 deterministic scaffold 比較，不是 LLM 品質或效能基準；不以合成結果推論真實學生紀錄的採認情況。

## 控制模式實作與框架比較

修課規劃流程以 Plan → Execute → Verify 為選定控制模式。`/api/planning-workflow` 的 LangGraph 版本使用 `plan`、`collect_inputs`、`execute`、`verify` 節點及條件路徑；缺欄位時用 `interrupt()` 暫停，收到補充後以 `Command(resume=...)` 繼續。Manual 版本沿用相同資料、來源、條件檢查與補充表單，用來比較框架排程方式，而不是和另一個控制策略比誰輸出更好。

共同驗收條件：

- 缺必要輸入時停在 `collect_inputs`，不執行來源讀取或寫入。
- 完成補充後，兩版本產生相同結果，並留下 `execute`、`verify` trace。
- 注入候選學分加總錯誤時，兩版本都回傳 `verification_failed` 且不回傳結果。
- trace 不包含問題文字、補充內容或修課明細；模型請求與重試維持 `0／0`。

LangGraph 在此提供明確的節點／條件路徑與圖 checkpoint，可讀取中斷和恢復狀態；Manual 保留較少依賴與成本。此工作流程目前採 `InMemorySaver`，不支援服務重啟後恢復，不能據此宣稱 durable persistence、較低維護成本或效能更佳。正式產品預設仍使用 Manual；這是根據目前小型流程與證據作出的採用決策。

`/api/ask` 上既有的課程 RAG Manual/LangGraph A/B 是另一項「同一流程、兩種框架」比較；真實 Gemini Live 證據只涵蓋公開課綱問題，不會讀取或傳送個人修課明細。其結果及限制仍見本文後續紀錄。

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
