# 本機修課紀錄匯入

此功能只接受使用者自行準備的標準化 JSON。程式不連接 iSTU、不登入、不接收帳密，也不解析 iSTU 網頁或原始成績單；目前尚未確認 iSTU 匯出檔的實際格式。請先在自己的電腦上將資料整理為下列格式，且不要把輸入檔、學號、姓名、密碼、成績或原始成績單放進 Git 儲存庫、聊天內容或工具紀錄。

```json
{
  "records": [
    {"term": "115-1", "course_code": "159024", "title": "計算機圖學", "credits": 3, "status": "passed"}
  ]
}
```

每筆只允許 `term`、`course_code`、`title`、`credits`、`status`；狀態只能是 `passed`、`failed`、`in_progress`、`unknown`。狀態由使用者明確提供，程式不從分數推定。學期格式為三位數學年加 `-1` 或 `-2`。最多 500 筆、256 KiB，不能重複同一學期與課程代碼。匯入失敗不會改動既有紀錄，錯誤訊息不回顯資料值。

在專案根目錄執行：

```powershell
uv run python -m scripts.import_student_records --input C:\path\to\normalized-records.json --confirm
```

已有匯入時，只有再加 `--replace` 才會取代。紀錄保存在 `.local/private/student_records.json`，此路徑已被 Git 忽略，且不會送入問答、LLM 或公開來源資料。請只在自己控制的本機使用；若不再需要，可自行刪除該檔與原始輸入檔。

`GET /api/sources` 提供公開來源、112 入學規則核對狀態、資料缺口、課程代碼對應表，以及私人紀錄的匯入狀態與筆數摘要。端點要求本機 Host；有 Origin 時須同源，跨站 `Sec-Fetch-Site` 請求會被拒絕。摘要不包含個人修課明細。現有四筆代碼只對應 115-1 課綱的開課代碼；`curriculum_code` 全為 `null` 且狀態為 `unverified`。同一開課代碼和學期可對應課綱課程，但不代表該課可計入任何畢業要求。其他學期或代碼只計為未對應，絕不以課名模糊比對。
