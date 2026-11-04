# 期中報告證據索引

整理日期：2026-11-03，2026-11-04 增補圖學問答與重試驗證（Asia/Taipei）。先讀[測試報告](midterm-test-report.md)；本頁按正常／失敗案例、離線檢查、畫面與回放整理現有服務的證據。LIVE 狀態只說明真實呼叫執行情況，驗收結果與模擬性質另外標示。

## 報告材料入口

| 材料 | 位置 | 說明 |
| --- | --- | --- |
| 正式簡報 PDF | [midterm-report.pdf](../assets/midterm-report.pdf) | 使用者於 11/3 更新的 36 頁版本；沿用同一檔案，不重新產生 |
| 程式與閱讀入口 | [GitHub repository](https://github.com/SoWiEee/nutn-agent-2026f-team01-graduation-planner)、[README](../README.md) | 報告、證據與來源一併提交發布；受測基準 `829d8b1` 與當時來源差異分開記錄 |
| 測試報告 | [midterm-test-report.md](midterm-test-report.md) | 最新離線結果、三種 LIVE 狀態、失敗原因與測試範圍 |
| 架構與工具 | [架構文件](architecture.md)、[互動總覽](diagrams/system-architecture/system-architecture.html)、[Tool Use／MCP](week05-tool-use-mcp.md) | UI、模型、工具、來源、狀態與批准的關係 |
| 資料範圍與分工 | [資料準備狀態](data-readiness.md)、[README 專案資訊](../README.md#專案資訊) | 部分 112 入學規則、官方資料缺口，以及實際已提供的成員貢獻 |

## 1. 正常案例與最新執行紀錄

| 案例／證據 | 日期與版本 | 可支持的主張 |
| --- | --- | --- |
| [工具與記憶 HTTP 驗收](../artifacts/midterm-2026-11-03/application-live.json) | 11/3；基準 `829d8b1` 加來源差異；Flash；11 次 SDK 請求 | 模型選工具、實際暫存讀寫、HTTP 課綱問答，以及記憶批准／拒絕／更正／撤回／新 session 讀回 |
| [公開課程領域驗收](../artifacts/midterm-2026-11-03/domain-complete.json) | 11/3；附來源雜湊；4 條真實問答、8 次 SDK 請求 | Manual／LangGraph 的來源、必要面向與數字檢查通過；另含 10 題離線案例與 5 項合成領域檢查 |
| [後端測試輸出](../artifacts/midterm-2026-11-03/backend-tests.txt) | 11/3 | 171 個自動測試通過；不是 171 次真實 Gemini |
| [離線檢查紀錄](../artifacts/midterm-2026-11-03/offline-checks.json) | 11/3 | 前端 41 個測試、格式、lint、型別與正式建置通過 |
| [11/4 圖學 Manual 與 LangGraph 更新後實測](../artifacts/midterm-2026-11-04/graphics-after-manual.json)、[LangGraph](../artifacts/midterm-2026-11-04/graphics-after-langgraph.json) | 11/4；HEAD `1c420917` 加未提交來源差異；`gemini-3.8-flash` | 同一圖學問題兩次真實 HTTP 均 `LIVE_PASS`，課綱覆蓋及支持驗證 2/2、引用兩個選用片段；Manual 3 次方法呼叫／1 重試，LangGraph 2 次／0 重試。成功重試的階段與 provider code 未留存 |
| [11/4 離線檢查與來源雜湊](../artifacts/midterm-2026-11-04/offline-checks.json) | 11/4；未提交工作區來源 SHA-256 | 後端 175、前端 44 個測試與建置檢查通過；mock 故障注入及前端 SSR 故障畫面為 `LIVE_NOT_RUN`，不是實際 Gemini 失敗 |

## 2. 失敗與邊界案例

| 證據 | 內容與狀態 | 報告時的界線 |
| --- | --- | --- |
| [首次領域驗收](../artifacts/midterm-2026-11-03/domain-live.json) | LangGraph 為 `generation_failed`，該批失敗；當時沒有足夠錯誤原因紀錄 | 後來完整四條問答通過，兩份都保留，不只展示成功的一次 |
| [驗收腳本首次中斷](../artifacts/midterm-2026-11-03/application-attempt1-harness-error.json) | 錯誤測試 peer 被本機保護拒絕，腳本未取得 version | 屬測試設定修正；缺少完整 trace，不能當作完整系統驗收 |
| [未確認寫入與重送](../artifacts/midterm-2026-11-03/application-live.json) | `unconfirmed_write`、`duplicate_write`：本機防護檢查通過，未額外呼叫模型 | 原紀錄為 `LIVE_NOT_RUN`，不代表防護未測 |
| [原模型寫入續答失敗](../artifacts/midterm-live-2026-10-31.json) | `feb6475` 的歷史 `LIVE_FAIL` | 對照[修正後紀錄](../artifacts/midterm-live-write-fix-2026-10-31.json)，勿說是本輪新發現 |
| [11/4 更新前圖學 Manual 失敗](../artifacts/midterm-2026-11-04/graphics-before-manual.json)、[LangGraph 失敗](../artifacts/midterm-2026-11-04/graphics-before-langgraph.json) | 同題真實 HTTP 各為 `LIVE_FAIL`；Manual 逐項支持 gate 拒絕，LangGraph 泛用 provider 失敗且原例外未留存 | 都已檢索到 2/2 課綱面向，但無最終答案；不因後續成功而回填成功，也不能由泛用文案斷言 ADC 故障 |

模擬模型回覆與 429／Timeout 故障注入：`SIMULATED`／`FAULT_INJECTION`，見[後端自動測試輸出](../artifacts/midterm-2026-11-03/backend-tests.txt)與[測試報告](midterm-test-report.md)。沒有真實模型呼叫，屬 `LIVE_NOT_RUN`；本機預期防護是否通過另行判斷。

11/4 另以 mock timeout／503／403、驗證拒絕與[前端 SSR 故障畫面](../artifacts/midterm-2026-11-04/offline-checks.json)測重試與安全呈現；離線通過但未在真實瀏覽器製造失敗，仍標 `LIVE_NOT_RUN`。更新後的真實 Manual 雖有 1 次重試，沒有保存該次底層錯誤碼或重試階段。

## 3. 實際系統畫面

以下是既有的瀏覽器實際截圖，**不是 11/3 重跑的新截圖**。較早有合成 API 的畫面在各索引中另有註記，不拿來證明真實 Gemini 或校方採認。

| 畫面 | 日期／版本 | 可以展示什麼 |
| --- | --- | --- |
| [放大課綱回答](../assets/midterm/gemini-answer-zoom-2026-11-01.jpg) | 11/1；`5aca367` | 課綱回答與引用，當次真實 Gemini；讀取工具由 Host 選用 |
| [放大課程比較](../assets/midterm/comparison-zoom-2026-11-01.jpg) | 11/1；`5aca367` | 課程比較的實際介面與資料缺口 |
| [放大保存計畫](../assets/midterm/plan-saved-zoom-2026-11-01.jpg)、[重新載入](../assets/midterm/plan-reloaded-zoom-2026-11-01.jpg) | 11/1；`5aca367` | 人工調整後保存與讀回，使用隔離暫存資料 |
| [證據不足時停止](../assets/midterm/02-evidence-stop-2026-10-31.png) | 10/31；`feb6475` | 本機檢索停止；當次未呼叫 Gemini，`LIVE_NOT_RUN` |
| [其他畫面及來源標示](../assets/midterm/README.md)、[整體介面截圖](../assets/README.md) | 各檔案標示日期 | 查閱實際／合成、版本與資料使用說明 |

## 4. 備用示範錄影

以下皆為 `RECORDING_PLAYBACK`。播放影片或截圖回放不會執行新的 Gemini 呼叫，因此播放本身為 `LIVE_NOT_RUN`；原錄製流程的真實呼叫結果依原日期和紀錄判斷。

| 影片 | 性質與範圍 |
| --- | --- |
| [11/1 完整 Demo](../assets/midterm/full-demo-2026-11-01.mp4) | `88d4b4b`；約 85 秒、1440×900、無聲；淺色隔離展示、空白修課資料，包含問答、比較、調整、保存與重載。開頭移除靜止片段；末尾 CLI 畫面屬 10/31 `62ce0a9` 的另一批證據 |
| [10/31 淺色操作回放](../assets/midterm/student-flow-light-2026-10-31.mp4) | 約 58 秒，由實際操作截圖製成；**不是連續錄影**，時間不能當成延遲量測 |
| [10/31 學生流程原始紀錄](../artifacts/midterm-student-flow-2026-10-31.json) | 問答、比較、候選計畫、人工調整、保存與重載；空白修課資料，不代表真實學生完整畢業進度驗收 |

## 5. 尚無真實執行證據

跨服務重啟的完整對話恢復、多使用者登入與隔離、11/3 新版完整瀏覽器流程，以及真實學生完整畢業資格驗證，均沒有本輪對應的真實執行紀錄，標為 `LIVE_NOT_RUN`。這不代表這些未執行項目已被測出失敗。各項範圍見[測試報告](midterm-test-report.md)第四節。

## 6. 版本與重現

- [manifest.json](../artifacts/midterm-2026-11-03/manifest.json)：基準 commit、模型設定觀察、每份紀錄雜湊。
- [tested-source.patch](../artifacts/midterm-2026-11-03/tested-source.patch)：相對 `829d8b1` 的受測來源差異；不含 `.env` 或憑證。
- [測試報告的重現方式](midterm-test-report.md#六重現方式)：離線與真實模型命令。

本輪報告、證據與受測來源一併提交發布。原始紀錄中的未提交標記描述執行當時的狀態；重現時請使用本次報告提交，或從基準 `829d8b1` 套用所附來源差異，不要只用舊基準版本。

11/4 補驗證仍是未提交工作區版本；新[原始回應與離線紀錄](../artifacts/midterm-2026-11-04/offline-checks.json)包含 HEAD 與受測檔案雜湊，不能以 11/3 的 `tested-source.patch` 代替 11/4 改動。

## 7. 11/4 最後圖學問答驗收

同一公開圖學題的最後兩筆 FastAPI loopback HTTP 回應如下；詳細原因、來源範圍與離線／真實區別見[測試報告第九節](midterm-test-report.md)。

| 證據 | 狀態與可支持的主張 |
| --- | --- |
| [最後 Manual](../artifacts/midterm-2026-11-04/final-manual.json)、[最後 LangGraph](../artifacts/midterm-2026-11-04/final-langgraph.json) | 兩次 `LIVE_PASS`：`answered`、`gemini-3.8-flash`、課綱面向 2/2、各 1 次生成模型請求／0 重試。`exact_public_evidence` 是 Host 對模型原始回答逐完整句的原文核對，**不是第二次 Gemini 語意裁判**；沒有 Host 補完，引用均屬選用公開片段 |
| [公開候選與引用錯配診斷](../artifacts/midterm-2026-11-04/final-citation-diagnostic-public.json) | 真實公開課綱診斷顯示舊切句器把句尾引用錯交下一句；僅含公開題目與模型候選，不含學生紀錄或私人 prompt |
| [先前格式失敗](../artifacts/midterm-2026-11-04/final-pre-fix-format-langgraph.json)、[語意失敗 Manual](../artifacts/midterm-2026-11-04/final-pre-fix-semantic-manual.json)、[語意失敗 LangGraph](../artifacts/midterm-2026-11-04/final-pre-fix-semantic-langgraph.json) | 原 `LIVE_FAIL` 保留；HTTP 200 不代表 body `answered`，沒有把失敗改寫為成功 |
| [最後離線檢查與雜湊](../artifacts/midterm-2026-11-04/final-offline-checks.json) | 後端 185、前端 49 個測試及前端 check／type／build 通過；來源 SHA-256 與證據 SHA-256 可核對，執行時 HEAD `b2bb5af` 且工作區有未提交差異。mock 負面測試本身為 `LIVE_NOT_RUN` |

這些最後證據與舊 11/3、11/4 紀錄並列保留。最後提交版本須包含受測工作區修改，不能以測試時的舊 HEAD 單獨重現。
