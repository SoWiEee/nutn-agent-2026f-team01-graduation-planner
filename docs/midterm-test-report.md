# 期中測試報告

執行日期：2026-11-03（Asia/Taipei）。模型：`gemini-3.8-flash`。受測基準 commit 為 `829d8b1`，當時模型預設及驗收工具含工作區差異；這些來源與報告一併提交發布。精確受測版本見[檔案清單](../artifacts/midterm-2026-11-03/manifest.json)與[來源差異](../artifacts/midterm-2026-11-03/tested-source.patch)，原始紀錄保留執行當時的提交狀態。

2026-11-04 的圖學問答、失敗處理與重試補驗證另列於[第八節](#八114-圖學問答失敗處理與重試補驗證)；該次更新後的應用程式改動**尚未提交**，不與本節 11/3 的版本及次數合併。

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

## 八、11/4 圖學問答、失敗處理與重試補驗證

同一公開問題「計算機圖學的課綱列了哪些主題與期末成果？」、`course_id=computer-graphics`、`mode=gemini_enterprise`，經本機 FastAPI `/api/ask` 真實 HTTP 分別送至 Manual 與 LangGraph。四份原始回應按執行先後保存，舊失敗沒有被新成功覆寫；HTTP 200 仍須檢查 body 的 `status`，不能直接當成回答成功。

| 執行與狀態 | 實際觀察 | 原始證據 |
| --- | --- | --- |
| 更新前 Manual：`LIVE_FAIL` | `generation_failed`、`answer=null`；課綱檢索覆蓋 2/2，兩次模型方法呼叫後，回答未通過逐項證據支持檢查。未保留被拒絕的模型文字或細項判定，不能斷言是真正缺證據或誤擋 | [更新前 Manual](../artifacts/midterm-2026-11-04/graphics-before-manual.json) |
| 更新前 LangGraph：`LIVE_FAIL` | `generation_failed`、`answer=null`；檢索覆蓋 2/2、兩次模型方法呼叫。舊回應只留下泛用 Gemini 失敗訊息，底層例外未記錄；同設定的瀏覽器呼叫曾成功，不能推定 ADC 設定故障 | [更新前 LangGraph](../artifacts/midterm-2026-11-04/graphics-before-langgraph.json) |
| 更新後 Manual：`LIVE_PASS` | `answered`、`gemini-3.8-flash`；必要事實 2/2、逐項支持驗證為 `supported`；3 次模型方法呼叫、1 次應用層重試。回答引用 `[cg-topics]`、`[cg-final-project]`，均在選用課綱片段內 | [更新後 Manual](../artifacts/midterm-2026-11-04/graphics-after-manual.json) |
| 更新後 LangGraph：`LIVE_PASS` | `answered`、`gemini-3.8-flash`；必要事實 2/2、逐項支持驗證為 `supported`；2 次模型方法呼叫、0 次重試。同樣只引用兩個選用片段 | [更新後 LangGraph](../artifacts/midterm-2026-11-04/graphics-after-langgraph.json) |

更新後兩筆回答都以官方 115-1 計算機圖學課綱說明主題與第 18 週的期末專題展示，並指出課綱未限定作品形式；來源卡指向同一份[公開課綱](https://ecourse.nutn.edu.tw/public/tea_preview_detail.aspx?cour_no=159024&syear=115&term=1)。成功的 Manual 診斷只記各階段耗時和重試總數，**沒有記下重試發生的階段或當時 provider code**，不能由 3 次呼叫或耗時推論確切故障。`model_requests` 計的是程式嘗試的 SDK 方法呼叫，不是獨立學生任務或已獲服務端接受的請求。

這次新增結構化的失敗階段、類別、非敏感 provider code 與驗證統計；只有暫時性的 timeout、429 或指定 5xx 會在生成或驗證階段各重試至多一次，驗證重試沿用候選答案。語意拒絕、格式錯誤與權限錯誤不因重試變成成功。若仍失敗，前端應保留問題、說明未通過核對或服務失敗，提供重查、修改及**明確標示並非 Gemini 答案**的本機課綱片段；不得呈現未驗證模型文字。

[11/4 離線檢查與來源雜湊](../artifacts/midterm-2026-11-04/offline-checks.json)記錄後端 **175** 個測試、前端 **17** 個測試檔／**44** 個測試、格式／lint／型別／建置通過。逾時與 503 的重試成功／耗盡、403 與格式錯誤不重試、語意拒絕、兩種執行器的安全診斷傳遞，以及前端故障畫面的 SSR 渲染，均屬 `SIMULATED`／`FAULT_INJECTION`：**離線驗收通過，真實呼叫狀態為 `LIVE_NOT_RUN`**，不能把 mock 當成遭遇過真實 429 或前端真實故障畫面。更新前兩筆只記錄當時 HEAD `1c420917`；更新後兩筆與離線紀錄保存同一 HEAD 及受測原始碼 SHA-256。更新後的原始碼仍有工作區改動，不能稱作已提交版本。

## 九、11/4 最後圖學問答：引用歸屬修正與真實重驗

後續以同一公開圖學題再測時，[LangGraph 格式失敗](../artifacts/midterm-2026-11-04/final-pre-fix-format-langgraph.json)為 `format_invalid`；加入細項診斷後，[Manual](../artifacts/midterm-2026-11-04/final-pre-fix-semantic-manual.json)與[LangGraph](../artifacts/midterm-2026-11-04/final-pre-fix-semantic-langgraph.json)仍各有一項主張被判 `unsupported`。這些 `LIVE_FAIL` 原始回應保留，不能以最後成功覆寫。

[只含公開圖學題與課綱的診斷紀錄](../artifacts/midterm-2026-11-04/final-citation-diagnostic-public.json)捕捉到具體錯配：模型在同一行把 `[cg-topics]` 放在第一句句號後，接著寫第 18 週成果並在句尾附 `[cg-final-project]`。舊切句器先在句號後切開，讓第一句繼承同一行兩個 ID，第二句卻只拿到前一句的 `[cg-topics]`，因此第 18 週成果被拿錯證據核對。修正後，引用與其前面的句子一起切分，不再跨句繼承；用原公開候選重播，四句依序對到 `cg-topics`、`cg-final-project`、`cg-final-project`、`cg-final-project`。這是可重現的引用歸屬錯誤；舊兩筆沒有保存模型原文，不能倒推它們也一定由同一錯誤造成。

| 最後真實 HTTP 驗收 | 結果與限制 | 原始證據 |
| --- | --- | --- |
| Manual：`LIVE_PASS` | `answered`、Gemini `gemini-3.8-flash` 真實生成 1 次、0 重試；必要面向 2/2。原始回答 3 句逐字對回各自引用的公開課綱完整句，`method=exact_public_evidence`、`scope=raw_model_output`，沒有 Host 補完，也沒有第二次 Gemini 語意裁判呼叫 | [final-manual.json](../artifacts/midterm-2026-11-04/final-manual.json) |
| LangGraph：`LIVE_PASS` | `answered`、相同模型真實生成 1 次、0 重試；必要面向 2/2。原始回答 2 句走同一逐字核對；沒有 Host 補完或第二次 Gemini 語意裁判呼叫 | [final-langgraph.json](../artifacts/midterm-2026-11-04/final-langgraph.json) |

兩筆最後回答均引用選用片段 `[cg-topics]`、`[cg-final-project]`，沒有越界引用，並附兩個 HTTPS 公開課綱來源。逐字核對只在**每一完整句**與其所有引用片段的原文相同、必要面向已由模型原始回答覆蓋時通過；改寫、錯引、額外主張或 Host 補完仍由原本 Gemini 逐項驗證及拒絕規則處理。`semantic_verification.status=supported` 在這兩筆代表**確定性原文核對**，不能說成 Gemini 做了第二次語意判斷。

[最後離線檢查與 SHA-256](../artifacts/midterm-2026-11-04/final-offline-checks.json)記錄後端 **185** 個、前端 **49** 個測試通過，以及前端格式／lint、型別與建置通過。否定句、數字變動、截斷反義、錯引、跨來源與多餘主張等拒絕案例是 mock／離線檢查，屬 `LIVE_NOT_RUN`；上表兩次 Gemini HTTP 才是本次 `LIVE_PASS`。紀錄使用當時 HEAD `b2bb5af` 加未提交工作區改動，包含受測來源與證據雜湊；不能只用該 HEAD 代表最後受測版本。
