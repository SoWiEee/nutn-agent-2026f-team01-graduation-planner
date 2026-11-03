# 期中測試報告

執行日期：2026-11-03（Asia/Taipei）。模型：`gemini-3.8-flash`。受測基準 commit 為 `829d8b1`，當時模型預設及驗收工具含工作區差異；這些來源與報告一併提交發布。精確受測版本見[檔案清單](../artifacts/midterm-2026-11-03/manifest.json)與[來源差異](../artifacts/midterm-2026-11-03/tested-source.patch)，原始紀錄保留執行當時的提交狀態。

本輪沒有傳送真實學生的修課紀錄、成績、密碼或已保存偏好。課程問答使用專案收錄的公開課綱；記憶與草稿寫入使用合成文字和暫存檔。實際畫面與備用影片另見[證據索引](midterm-evidence-index.md)。

## 狀態如何閱讀

依教授公告：

> 模擬測試、故障注入與錄製回放須清楚標示。真實呼叫未執行、失敗或成功，請分別如實記錄為 `LIVE_NOT_RUN`、`LIVE_FAIL` 或 `LIVE_PASS`。

| 真實呼叫狀態 | 意義 |
| --- | --- |
| `LIVE_NOT_RUN` | 沒有執行真實 Gemini 呼叫。包含純本機檢查、模擬模型回覆與模擬故障；播放錄影也不會產生新的真實呼叫 |
| `LIVE_FAIL` | 已嘗試執行真實 Gemini 呼叫，但呼叫或模型回覆流程失敗；根因以實際紀錄為準，不把模擬異常當成真實故障 |
| `LIVE_PASS` | 真實 Gemini 呼叫流程成功完成；是否符合資料、寫入或其他驗收條件，仍在案例的驗收結果另列 |

LIVE 狀態與「測試是否通過」分開看。`LIVE_NOT_RUN` 不等於失敗：未經批准的寫入被本機程式擋下，或資料不足而不呼叫模型，都可以是正確行為。自動測試通過不能直接標成真實呼叫成功。

**合成輸入不等於模擬模型。** 本輪使用合成興趣，但真的透過 ADC 呼叫 Gemini，這些呼叫仍記錄真實狀態。模擬回覆／故障注入則沒有連線模型，另標 `SIMULATED`／`FAULT_INJECTION`；錄影、截圖回放標 `RECORDING_PLAYBACK`，並保留原錄製日期與當時呼叫狀態。

## 一、本輪可確認的結果

| 測試層級 | 結果 | 證據 |
| --- | --- | --- |
| Python 自動測試 | **171 個通過** | [執行輸出](../artifacts/midterm-2026-11-03/backend-tests.txt) |
| 前端自動測試 | **16 個測試檔、41 個測試通過** | [離線檢查紀錄](../artifacts/midterm-2026-11-03/offline-checks.json) |
| 前端格式、lint、型別與建置 | 全部通過；格式 56 檔、lint 43 檔 | [離線檢查紀錄](../artifacts/midterm-2026-11-03/offline-checks.json) |
| 現有服務的工具與記憶流程 | **8 條真實模型流程通過，11 次 SDK 請求**；另有 2 項不呼叫模型的本機防護檢查通過 | [實際後端驗收](../artifacts/midterm-2026-11-03/application-live.json) |
| 公開課程領域驗收 | **10 題離線案例 × 2 執行器、5 項合成領域檢查通過；4 條真實模型問答通過，8 次 SDK 請求** | [完整領域驗收](../artifacts/midterm-2026-11-03/domain-complete.json) |

現有服務的 HTTP 測試真的使用 FastAPI、Gemini 提案與暫存檔；批准由測試程式送出，並非使用者實際點擊瀏覽器。以下案例的真實呼叫狀態與驗收結果均可從原始 JSON 對照。

## 二、LIVE_PASS：真實流程成功的案例

| 案例 | 驗收結果與實際觀察 | 證據位置 |
| --- | --- | --- |
| 模型選擇唯讀工具 | Gemini 提出 `read_course_data`，Host 執行，工具結果回到模型並產生文字 | application-live：`model_selected_read` |
| 確認後保存草稿 | 測試程式明確確認，模型選擇 `save_plan_draft`，實際寫入暫存檔並續答；不是正式選課 | application-live：`model_selected_write` |
| HTTP 課綱問答 | 透過 LangGraph 問圖學學分並取得回答；這條讀取由 Host 選用 | application-live：`http_langgraph_qa` |
| 拒絕記憶提案 | Gemini 提出新增，拒絕後檔案內容沒有變更 | application-live：`http_memory_rejection` |
| 批准保存與重新讀回 | 批准前不寫入；批准後從新 MemoryAgent 實例讀回同一暫存檔 | application-live：`http_memory_approval` |
| 新 session 讀取興趣 | 不傳舊 session ID，模型選擇讀取已保存偏好，得到相同興趣 | application-live：`http_memory_new_session_read` |
| 更正與撤回 | 將互動設計改成聲音設計；批准後更新，再批准撤回 | application-live：`http_memory_update`、`http_memory_withdrawal` |
| Manual／LangGraph 課程問答 | 圖學、資料結構各用兩種執行器回答，來源與條件檢查通過 | domain-complete：4 筆 `live_queries` |

## 三、LIVE_FAIL：有執行真實呼叫但未成功的案例

| 案例 | 預期 | 實際結果與原因 | 處理與補驗證狀態 |
| --- | --- | --- | --- |
| 領域問答的首次 LangGraph 執行 | 有足夠課綱時回答 | 首批紀錄為 `generation_failed`；當時摘要沒有足夠錯誤細節，無法確定原因 | [首次紀錄](../artifacts/midterm-2026-11-03/domain-live.json)保留。修正驗收器過早停止、補上原因欄位後，完整四條問答通過；不是已證明修復模型或服務問題 |

歷史失敗另有 10/31、`feb6475` 的模型寫入續答：工具已保存草稿，但模型沒有產生最終文字，原紀錄為 `LIVE_FAIL`。見[原始失敗](../artifacts/midterm-live-2026-10-31.json)及[之後的修正驗證](../artifacts/midterm-live-write-fix-2026-10-31.json)。這是不同批次，不能以後來成功覆寫當時失敗。

另有一次驗收腳本錯誤：[首次中斷紀錄](../artifacts/midterm-2026-11-03/application-attempt1-harness-error.json)。測試端未設成 loopback，被本機同源保護正確拒絕；已修正測試設定與逐段保存紀錄。首次顯示的寫入失敗沒有完整 trace，不能拿來推定根因，也不能算完整驗收。

## 四、LIVE_NOT_RUN：未執行真實呼叫的案例

| 項目 | 原因與已知範圍 |
| --- | --- |
| 跨服務重啟的完整對話恢復 | 現行短期 session 仍有期限。這次讀回的是已核准偏好，不是整段對話恢復 |
| 登入、多使用者資料隔離 | 仍是本機單人原型；本機同源保護與固定 `local_user` 不代表完成多人帳號隔離 |
| 11/3 版完整瀏覽器學生流程與批准點擊 | 本輪完成 HTTP 與自動測試，未重錄瀏覽器流程。現有 10/31、11/1 畫面與影片按各自版本列在索引 |
| 真實學生已修課資料下的完整畢業資格正確性 | 本輪採合成資料；完整規則、校方採認與學生效益仍未完成驗證 |
| 未確認寫入、相同 request ID 重送 | 本輪 Host 檢查已通過，但該兩項沒有額外呼叫 Gemini，因此原始紀錄標 `LIVE_NOT_RUN`，不能誤說未檢查 |
| 模擬模型回覆與 429／Timeout 故障注入 | `SIMULATED`／`FAULT_INJECTION`；使用假回覆或模擬例外驗證程式行為，沒有真實 Gemini 請求，不能說實際遇到或製造過 429 |
| 證據不足時停止 | 本機檢索判斷不應生成，關閉 Gemini 的實際畫面見證據索引；驗收結果為預期停止，不是模型失敗 |
| 備用錄影與逐步截圖回放 | `RECORDING_PLAYBACK`；播放時沒有新呼叫。原影片中的真實執行結果仍按原日期與版本另外標示 |

## 五、這次補齊的驗收缺口

- 補實際 HTTP 記憶提案、拒絕、批准、更正、撤回、新 session 讀回，以及新實例讀檔確認。
- 領域驗收不再因第一個失敗就跳過剩餘案例；實際 SDK 預算改成最多 12 次，容納四條問答與生成後的證據檢查。新增離線回歸測試，確保第一題失敗仍保留結果並繼續其他題。
- 驗收工具可指定新輸出路徑，不覆寫 10/31 舊證據；工作區版本明確保存來源雜湊，重要階段完成就先落盤。

## 六、重現方式

以下只使用公開課綱、合成興趣與暫存儲存；會消耗真實 Gemini 額度。`--allow-dirty` 會記錄工作區來源，不能據此宣稱受測程式已提交。

```powershell
uv run --locked python -m unittest discover -s tests
uv run --locked python -m scripts.verify_midterm --allow-dirty --output .local/midterm-application-recheck.json
uv run --locked python -m scripts.run_domain_evaluation --live --output .local/midterm-domain-recheck.json
```

前端在 `frontend/` 執行 `vp check`、`vp test --run`、`vp exec vue-tsc -b`、`vp build`；這些本機檢查不呼叫 Gemini。

## 七、簡報可使用的結果摘要

> 11/3 重跑後，171 個後端測試與 41 個前端測試通過。實際工具讀寫、課綱問答與偏好批准流程成功；公開課綱的 Manual／LangGraph 四條問答最後一批均通過。較早的真實執行失敗仍保留。本機防護、模擬故障與影片回放沒有新的 Gemini 呼叫，標為 LIVE_NOT_RUN，並另外說明驗收結果。
