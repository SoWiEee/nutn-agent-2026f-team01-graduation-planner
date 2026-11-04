# 已保存計畫 A/B 比較

此功能只讀取兩份計畫原本保存的 `snapshot` 與 `assignments`，不改動內容、修訂版次或保存時間。它不呼叫 Gemini、不自動合併計畫，也不判定哪份計畫比較好。

## 資料流程與驗證

`POST /api/semester-plans/compare` 接受且只接受：

```json
{"plan_a_id":"00000000-0000-4000-8000-000000000001","plan_b_id":"00000000-0000-4000-8000-000000000002"}
```

ID 必須是標準 UUID 字串；允許同一 ID 與自己比較。API 沿用本機 peer、Host、Origin、Sec-Fetch-Site、JSON Content-Type、32 KiB 大小及嚴格 JSON 檢查。找不到計畫回傳 404，無效輸入／快照回傳 400，非 JSON Content-Type 回傳 415，未授權來源回傳 403；未預期例外回傳不包含私人路徑的 500。回應皆為 `Cache-Control: no-store`。

API 使用 `PlanStore.get()` 取得兩份計畫。該既有方法可能產生目前候選以判斷 `stale`，但比較數據只來自保存快照，不使用新候選；目前來源無法讀取時，沿用 store 的 `stale=true` 提示。比較模組再次沿用 store 的驗證器核對快照結構、課程唯一性、學分加總、學期序列、選項及 assignments 一致性；不重新套用安排，因為保存快照已套用過。

回應包含 `plan_a`、`plan_b`（ID、名稱、revision、basis、stale、選項及統計）、`same_horizon`、`warnings`、`term_comparison`、`courses`、`difference_count`、`notice`。

## 統計定義

每份計畫獨立以其快照的 N 個規劃學期為母體，包含明確存在且安排 0 學分的學期。

- 每學期學分 xᵢ：該學期保存課程的學分總和，先驗證與快照 `total_credits` 相等。
- 規劃總學分：Σxᵢ，只計已安排學分；未安排候選不算入。
- 平均每學期學分 μ：Σxᵢ / N。
- 最高／最低學分：max(xᵢ)／min(xᵢ)，包含零學分學期。
- 母體標準差 σ：sqrt(Σ(xᵢ − μ)² / N)，不是樣本標準差，不除以 N−1。單學期或全部為零時為 0。
- 尚未安排候選數：快照 `unscheduled` 長度，不包含 `pending_confirmation`，也不宣稱為個人剩餘必修數。

後端保留數值精度，介面顯示最多兩位小數。快照須有 1–8 個合法學期，缺損快照不補值計算。

圖表以**實際學期**聯集對齊，`term_comparison` 每列為 `{term, credits_a, credits_b}`。某份計畫未涵蓋該學期時，值為 `null`，介面顯示「不在規劃範圍」；已涵蓋但沒有安排則為 `0`。不同起始學期或規劃長度下，不補零、不強行比較相對第幾學期，也不推論哪份較平均或較好。

## 課程差異

以 `course_key` 建立索引，比對鍵的聯集，依鍵排序輸出。時間複雜度為 O(C log C + T log T)，C 為課程鍵聯集大小，T 為學期聯集大小；不以課名合併同名課程。

每列包含 `course_key`、`title`、`credits`、`term_a`、`term_b`、`type`，另附 `present_a/b`、`title_a/b`、`credits_a/b`、`metadata_changed`：

| type | 意義（A → B） |
| --- | --- |
| unchanged | 兩邊課程存在，安排相同，包含兩邊都未安排 |
| only_a | 僅 A 有此候選課程 |
| only_b | 僅 B 有此候選課程 |
| moved | 兩邊已安排，但學期不同 |
| scheduled | A 未安排，B 已安排 |
| unscheduled | A 已安排，B 未安排 |

`term=null` 與 `present` 合用，以區分課程不存在與存在但未安排。若相同鍵的課名或學分不同，保留各邊的值並發出 metadata 警示；學分不同時通用 `credits` 為 null，不擅選單邊學分。`difference_count` 計算安排／存在或 metadata 有變動的課程，每個鍵最多算一次；`courses` 仍保留相同項目供檢視。

## 解讀限制

依據版本、起始學期、規劃長度、每學期上限不同皆明確警示。`basis_version` 亦包含選項，版本不一致不等於校方資料一定改變。`stale` 表示規劃依據需要重新核對，不直接表示計畫錯誤。

學分只衡量安排數量，不能代表難度、學習效果、先修可行性、時段衝突或未來正式開課，也不作正式畢業資格認定。兩份計畫分別讀取，回應列出各自 revision；若其他本機操作同時更新計畫，使用者可重新比較取得更新後結果。
