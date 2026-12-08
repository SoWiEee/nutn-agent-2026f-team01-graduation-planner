# Week 11 Optimization

**優化位置在總覽 Agent 呼叫 Gemini 時送出的系統提示。** 總覽的「使用 Gemini 協調」經 [`/api/agent/team`](../nutn_agent/web.py#L743) 進入 [`_gemini_route()`](../nutn_agent/central_agent.py#L185)，再由 [`_route_instruction()`](../nutn_agent/central_agent.py#L32) 組裝 `system_instruction`。本週要改善的是協調器判斷「直接分流」或「先請學生澄清」的能力。

- **A 原版**只描述分流規則，例如單一意圖直接分流，複合或模糊需求先澄清。
- **B 候選**保留同一段指令，並在末尾加入兩筆 [少樣本示範](../nutn_agent/central_agent.py#L23)。「資料結構課綱教哪些主題？」示範回傳 `course_question`。「不確定要先比較課程或安排下學期」示範回傳 `needs_clarification`、兩個選項及一個追問。
- **執行方式**由 [比較腳本](../scripts/compare_week11_router_prompts.py#L103) 呼叫同一個分流函式，切換 `few_shot=False/True`。固定模型、案例、前文、公開資料、工具設定及 JSON 驗證。總覽正常使用時採用 A，B 可透過腳本重跑。

2026-11-21 經 Google Cloud ADC 實跑 `gemini-3.8-flash`。六題涵蓋圖學問答、課程比較、畢業進度、學期計畫、圖學加畢業進度，以及模糊需求。每題依序執行 A、B 各一輪。

| 指標 | A 原版 | B 少樣本 |
| --- | ---: | ---: |
| 分流驗收 | 6／6 `LIVE_PASS` | 6／6 `LIVE_PASS` |
| Gemini SDK 請求嘗試 | 6 | 7 |
| 輸入 token 合計 | 3,718 | 4,246 |
| 總 token 合計 | 4,552 | 5,193 |
| 每題耗時中位數 | 5.15 秒 | 6.32 秒 |

圖學加畢業進度這題，A 問「請問您目前想先查詢計算機圖學的課綱內容，還是先確認這門課在您畢業學分中的認定情況？」B 問「請問你想先查看計算機圖學的課綱主題，還是先確認這門課在畢業進度的採計規則？」兩版都提供「課程問答」與「畢業進度」選項並等待選擇。

**選版結果**：保留 A 作為總覽預設。B 在這六題的通過數持平，輸入 token 約增加 14%。B 的學期計畫案例有一次暫時失敗並重試成功，token 合計只涵蓋服務回報用量的請求。每題只有一組配對且執行順序固定，耗時差異留作本輪觀察。

依課堂 Project Studio 工作單第 77–80 頁核對，本週已把少樣本候選接入原有模型呼叫、用固定條件留下兩版輸出，並記錄品質與用量的觀察。實驗完成，採用決策為維持原版。

逐案輸出、評分、用量與耗時見 [Gemini A/B 實測](../artifacts/week11-router-prompt-comparison.json)。另以學生入口使用的 `/api/agent/team` 實跑一筆圖學提問，得到 `LIVE_PASS`。Gemini 正確分到課程問答、識別計算機圖學並停在確認交接。 [HTTP 實測](../artifacts/week11-router-http-smoke.json)

設定好 ADC 後可重跑比較，將新輸出寫入另一個檔案。

```powershell
uv run --locked python scripts/compare_week11_router_prompts.py --output artifacts/week11-router-prompt-recheck.json
```

Week 10 的中央分工與 Single／Multi 結果可查閱[架構說明](architecture.md)及[比較證據](../artifacts/week08-agent-comparison.json)。
