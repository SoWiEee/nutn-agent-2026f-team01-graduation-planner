# Week14 Agent 安全威脅模型

重跑離線評估並產生 [JSON 報告](../artifacts/week14-safety-eval.json)：

```powershell
uv run --locked python scripts/run_week14_safety_eval.py
uv run --locked python -m unittest tests.test_week14_safety -v
```

離線評估的每個 Gemini client 都是本機替身，只用合成學號、合成修課紀錄與臨時目錄。`--live` 另以 ADC 對真實 Gemini 跑一小組合成案例，逐案記錄 `LIVE_PASS`／`LIVE_FAIL`；未加 `--live` 時標為 `LIVE_NOT_RUN`。總覽開啟 Dev Mode 可看逐項防護結果（`GET /api/dev/safety-eval`）。

## 系統與資料流

| 元件 | 信任邊界 | 經過的資料 |
| --- | --- | --- |
| 瀏覽器 Vue 介面 | 本機使用者 | 問題、探索文字、Gemini 開關、儲存點擊 |
| FastAPI（僅 loopback、同源） | 主要信任邊界：驗證、同意、意圖閘門、確認、遮蔽、稽核 | 公開課綱、`.local/private` 的修課紀錄、偏好、計畫 |
| Gemini Enterprise（Vertex AI，ADC） | 外部服務，不受本機控制 | 只有經遮蔽的使用者文字、公開課綱、已核准興趣的 `id`＋`value` |
| iSTU 匯入 | 外部官方網站 | `STUDENT_ID`／`STUDENT_PASSWD` 只用於本機登入，不送 Gemini |
| 稽核紀錄 `.local/private/safety-audit.jsonl` | 本機、gitignored | 時間、介面、決策、原因碼、遮蔽後輸入的 SHA-256；不含原文 |

## 四個問題（Shostack）

1. **我們在做什麼？** 本機課程規劃 Agent：課綱問答、課程探索、學習方向顧問、興趣記憶與規劃草稿；可選擇用 Gemini 改寫、排序與生成。
2. **會出什麼錯？** 未經同意把文字送雲端；模型把提問變成寫入；確認被挪用到別組參數；課綱或問題夾帶指令；學號、email、手機或修課紀錄外流；事後無法說明為何允許或阻擋。
3. **我們怎麼處理？** 下表的 7 項伺服器端防護，皆以確定性程式碼執行，不賦予模型新權限。
4. **做得夠好嗎？** 每項防護至少一個允許與一個阻擋案例，由程式比對預期值；報告與單元測試可重跑，已知限制列在最後。

## STRIDE 對照

| 類別 | 本系統的威脅 | 對應防護 |
| --- | --- | --- |
| Spoofing 偽冒 | 遠端網頁冒充本機使用者呼叫 API | 既有 loopback＋同源檢查（`_private_plan_request`） |
| Tampering 竄改 | 模型自行改寫偏好或草稿；確認被套到別組參數；課綱注入指令 | 記憶 `write_gate`、工具意圖閘門、參數綁定確認、JSON 資料化提示與引用／數字核對 |
| Repudiation 否認 | 事後無法說明為何允許或阻擋 | 追加式稽核紀錄（原因碼＋雜湊） |
| Information disclosure 資訊外洩 | 未同意即送雲端；學號、email、手機、密碼、修課紀錄進入提示 | 伺服器端同意閘門、個資遮蔽、記憶只送 `id`＋`value`、修課紀錄不進入任何 Gemini 請求 |
| Denial of service 阻斷服務 | 大量或惡意輸入拖垮本機服務 | 既有大小上限與 session 上限；稽核寫入失敗不影響請求 |
| Elevation of privilege 權限提升 | 一般提問讓模型取得寫入工具 | 只有「明確保存」的最新訊息才宣告 `save_plan_draft`，且仍需參數綁定確認 |

## 防護、風險與證據

| 防護 | 風險 | 允許／阻擋證據 |
| --- | --- | --- |
| Gemini 同意閘門：`/api/advisor/chat`、`POST /api/agent/memory` 需 `gemini_enabled: true`；`/api/ask`、`/api/interest-matches` 的 `gemini_enterprise` 必須同時送 `gemini_enabled: true`，否則改走離線 | 資訊外洩 | `consent_allow_2`／`consent_block_1`；`ConsentTests` |
| 記憶寫入前閘門 `write_gate`：拒絕、不確定、候選值不在最新訊息、搜尋不是寫入、目標不符、無效工具呼叫皆有原因碼 | 竄改 | `memory_intent_gate_allow_1`／`_block_2`；`MemoryGateTests` |
| 工具意圖閘門 `classify_write_intent`：只看最新使用者文字；`write` 才宣告寫入工具，`ambiguous` 直接請使用者釐清 | 權限提升 | `tool_intent_gate_allow_1`／`_block_2`、`_block_3`；`ToolIntentGateTests` |
| 參數綁定確認：未確認時回 `CONFIRMATION_REQUIRED` 與 `arguments_digest`；確認必須帶相同摘要 | 竄改 | `argument_confirmation_allow_1`／`_block_2`；`test_browser_save_click_confirms_the_exact_arguments` |
| 提示注入：課綱問答的問題與證據以 JSON 資料送出；引用限所選證據、數字必須出現在證據；顧問只能選公開候選 | 竄改、偽造引用 | `prompt_injection_allow_1`／`_block_2`；`PromptInjectionTests` |
| 個資遮蔽 `privacy.redact`：設定中的學號與密碼、學號樣式、email、台灣手機改為 `[學號]`、`[密碼]`、`[email]`、`[手機]`；含預留字的記憶候選會被拒絕 | 資訊外洩 | `privacy_redaction_allow_1`／`_block_2`；`PrivacyTests` |
| 修課紀錄不出本機 | 資訊外洩 | `records_never_sent_allow_1`／`_block_2`；`test_no_gemini_payload_contains_identifiers_or_student_records` |

稽核原因碼：`gemini_consent_required`、`pii_redacted`（含 `count`）、記憶 `invalid_tool_count`、`unknown_tool`、`invalid_arguments`、`model_declined`、`user_refused`、`user_uncertain`、`legacy_ambiguous`、`nothing_to_revoke`、`unknown_target`、`redacted_placeholder`、`ungrounded_candidate`、`unchanged_add`、`ungrounded_target`、`unchanged_update`、`aggregate_too_long`；工具 `CONFIRMATION_REQUIRED`、`CONFIRMATION_MISMATCH`、`INVALID_ARGUMENTS`、`IDEMPOTENCY_KEY_REUSED`、`UNKNOWN_TOOL`、`ambiguous_write_intent`、`unsafe_tool_batch`；回答核對 `semantic_rejected`、`format_invalid`、`unsupported_course_fact`、`invalid_response`。

## 已知限制

- 自由文字中的姓名、成績或其他個資無法可靠偵測；遮蔽只涵蓋設定值與固定樣式（學號樣式為可選英文字母＋`10`／`11` 開頭的 8 位數字）。
- 關鍵字分類器不是授權機制：它只縮小模型可見的工具，真正的寫入權限仍由 host 的確認與摘要比對決定；分類錯誤可能多一次釐清、少一個工具，也可能讓查詢看到寫入工具；但寫入仍須使用者確認且確認綁定參數摘要，所以分類器不是授權來源。
- 假設單一使用者、只在 loopback 執行；未處理多使用者隔離、帳號或遠端部署。
- 稽核雜湊的是遮蔽後文字；短輸入仍可能被猜測，因此紀錄不應外流。單元測試若未設定 `NUTN_SAFETY_AUDIT_PATH`，也會寫入本機稽核檔。
- 未使用第三方 guardrail 服務：會把使用者文字再送到另一個外部服務，增加外洩面，且無法取代本機的確定性檢查；目前以 host 端規則與證據核對為主。
- 提示注入防護仰賴輸出核對；模型仍可能在 `answer` 寫出不實的一般性文字，只是無法通過引用、數字與候選限制。
