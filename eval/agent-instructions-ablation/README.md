# Agent 說明文字消融實驗（2026-12-10）

問題：給 coding agent 的說明文字（AGENTS.md、skills、設計文件）哪些真的有用？能機械化檢查的規則先改成測試，剩下的用盲測決定去留。

## 先改成檢查的規則

| 原本的文字 | 現在由什麼檢查 |
|---|---|
| AGENTS.md「保留色盤、字體與 `--radius-*` token」 | `frontend/src/styles/tokens.test.ts`（`#hex` 色碼、`border-radius`、`font-family` 只能來自 tokens.css；`font:` 簡寫與 `rgb()` 未涵蓋） |
| frontend/AGENTS.md「用 `vite-plus/test` 匯入、不要直接裝 vitest/oxlint/oxfmt/tsdown」 | `frontend/src/tooling.test.ts` |
| DESIGN.md 前言的色碼與圓角 | `tests/test_repo_docs.py`（DESIGN.md 存在時比對 tokens.css） |
| 文件中的連結、畢業學分加總 132、27/35 門、23 門課、219 筆開課 | `tests/test_repo_docs.py` |
| 「寫入失敗不自動重試」 | `tests/test_week5_tool_use.py::test_failed_write_is_not_retried_and_reports_unknown_result` |
| 「修課紀錄不送 Gemini」 | 已有：`test_advisor_chat_http.py::test_private_fields_and_cross_origin_never_reach_model` 等 |

## 盲測設計（預先登記於 `PREREG.md`，SHA-256 見 `prereg.sha256`）

- 條件：A 全部文字、B 只留領域文字、C 只留一行驗證指令；檔案清單雜湊見 `harness/build.py` 產生的 manifest。
- 題目：T1 後端 `current_course` 分流與 local-first Gemini 路由；T2 Agent 列取消鈕。從已完成的 3bbf5a7 反向移除功能出題，隱藏測試見 `probes/`。
- 每組 3 次，共 18 次，Claude Opus 5.5，每次獨立 repo（單一 commit、無遠端、禁網路、禁讀主 repo）。
- 評分：隱藏探針 + 既有測試 + `vp check`/build + 瀏覽器驗證 + Sonnet 5.5 盲評 diff（0–2）。

## 結果

| 題目 | A 中位數 | B 中位數 | C 中位數 | 中位數成本 A / B / C（USD） | 中位數時間 A / B / C（秒） |
|---|---|---|---|---|---|
| T1（滿分 10） | 10 | 10 | 10 | 1.03 / 1.17 / 0.91 | 271 / 290 / 239 |
| T2（實際滿分 9，見下） | 9 | 9 | 9 | 0.96 / 1.03 / 0.81 | 176 / 169 / 165 |

- 18 次全部通過所有功能探針與壓力探針，既有測試、check、build、瀏覽器驗證全綠；評審 17/18 給 2 分。
- 規則 R1（A 比 B）與 R2（B 比 C）都沒有任何一題領先 2 分 → 兩組額外文字都判定刪除。
- 額外文字沒有提升品質，但讓成本多 13–28%。
- 洩漏稽核：0 次污染；被擋下的只有寫入自己的暫存目錄與一個 sed 指令。

## 哪些文字被打開過

| 檔案 | 有放的條件 | 實際被讀 |
|---|---|---|
| AGENTS.md | A/B/C | 每次自動載入；1 次另外用 shell 讀 |
| ui-sdk skill | A/B | T2 6 次中 6 次呼叫；T1 0 次 |
| `@ui-sdk/vue/docs/llms.txt` | A/B 有指示 | T2 4 次；C 沒指示也拿到同分 |
| frontend/AGENTS.md | A | 0 次（子目錄 AGENTS.md 不會自動載入） |
| `.agents/skills/ui-sdk-*`（3 個） | A | 0 次（Claude Code 看不到 `.agents/skills`） |
| DESIGN.md、PRODUCT.md、`.impeccable/**` | A（DESIGN/PRODUCT 也在 B） | 0 次 |

## 已刪除

`frontend/AGENTS.md`、`.agents/skills/ui-sdk-{expert-review,unslop,write-code}` 與其 skills-lock 項目、AGENTS.md 的「install skills at project scope」「including ui-sdk-write-code」與「避免不必要的次要標籤」三句。

## 規則判定刪除、但等使用者決定

DESIGN.md、PRODUCT.md、`.impeccable/**`（/impeccable 會讀）、ui-sdk skill 與 AGENTS.md 的 ui-sdk 段落（使用者今天要求加入）。

## 限制

- 天花板效應：Opus 5.5 在兩題都接近滿分，這兩題無法分辨文字的好壞，只能證明「沒有幫助」，不能證明「在更難的題目也沒有幫助」。
- T2 的配分加總實際是 9 不是 10（預先登記的配分錯誤）；三組相同，不影響判定。
- 每組只有 3 次；評審是單一模型單次評分。
