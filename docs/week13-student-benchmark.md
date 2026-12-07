# Week13 固定學生流程 Benchmark

從專案根目錄重跑固定案例，產生 [JSON 報告](../artifacts/week13-student-benchmark.json)：

```powershell
uv run --locked python scripts/run_week13_student_benchmark.py
uv run --locked python -m unittest tests.test_week13_benchmark -v
```

這是 **deterministic in-process** 程式評分基線，使用 FastAPI `TestClient`、公開課綱與歷年開課資料，以及臨時目錄中的合成學生修課紀錄和計畫。沒有呼叫 Gemini、iSTU 或真實瀏覽器，也不讀寫使用者既有 `.local/private`；報告標示 `LIVE_NOT_RUN`。每次執行會重寫預設報告；如需保留既有檔，可用 `--output .local/week13-recheck.json`。

| 固定案例 | 必須成立的條件 |
| --- | --- |
| `graphics_grounded` | 圖學課綱問題獲得回答；引用 ID 均位於選中的公開證據片段；模型呼叫 0 次。 |
| `unsupported_project_format` | 課綱未支持 Unity 3D 遊戲必須交付的說法；回答為空、缺口指向 `project_format`，模型呼叫 0 次。 |
| `synthetic_plan_preview_no_write` | 合成紀錄可產生條件式候選，挑選課程 ID 仍保留；預覽後計畫清單與檔案皆空。 |
| `synthetic_plan_explicit_save_readback` | 只有明確呼叫保存後才出現版本 1 的檔案；讀回同一非空 snapshot 與 ID。 |

報告固定包含 `schema_version`、`generated_at`、`source_commit`、`source_state`、`source_sha256`、`mode`、`live_status`、`passed`、`total` 與 `cases`。各案例有 `id`、`title`、`expected`、`actual`、`status`、`elapsed_ms`、`evidence`；`expected`／`actual` 是少量結構化檢查值，`evidence` 僅列公開引用 ID 或合成保存摘要。`source_commit` 是當時 HEAD；若來源仍未提交，`source_state=working_tree`，應以來源 SHA-256 對照執行版本。時間是單機執行時間，不能推論雲端服務延遲或一般學生效益。

本機同源只讀 `GET /api/dev/student-benchmark` 提供 repo 內固定的離線報告。總覽開啟 Dev Mode 即可展開逐案結果。

## Gemini 真實評估

沿用產品的 `POST /api/ask`，選 Gemini Enterprise 與預設 Manual 執行器。兩題各跑三次，固定課程、問題、公開資料與模型。實測使用 `gemini-3.8-flash`，記錄全部六次結果。

| 案例 | 結果 | 呼叫與判定 |
| --- | --- | --- |
| 有據的圖學課綱問答 | 3／3 `LIVE_PASS` | 三次均有 Gemini 成功回應，引用在選取的上下文內，正式證據核對回報 `supported`。 |
| 缺少 Unity 專題形式的證據 | 3／3 `LIVE_PASS` | 三次均在證據關卡停止，模型呼叫數皆為 0。這是實際路徑對缺證據的處理結果。 |

六次為小樣本，涵蓋課程問答與證據關卡。預覽及保存仍見上述離線基準。結果保留在[獨立實測報告](../artifacts/week13-gemini-benchmark.json)，其中來源雜湊對應執行當時的檔案，報告讀取端點在這輪執行之後加入。總覽 Dev Mode 從 `GET /api/dev/gemini-benchmark` 讀取同一份報告。兩個報告端點缺檔或解析失敗時回 503，成功與錯誤回應皆使用 `no-store`。

重跑實測需備妥 Google Cloud ADC 與專案設定。將輸出另存即可保留既有證據。

```powershell
uv run --locked python -m scripts.run_week13_gemini_benchmark --attempts 3 --output .local/week13-gemini-recheck.json
```
