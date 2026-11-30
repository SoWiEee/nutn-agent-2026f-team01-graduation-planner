# 持續學習任務（本機單使用者）

總覽的「持續學習任務」可建立「已有方向」或「仍在探索」的任務。任務名稱、學生自己寫的目標、挑選的公開課程、提議的排課優先順序、後續行動及回顧，保存在本機 `.local/private/study_tasks.json`。伺服器重啟後可從總覽的「接續任務」載回；瀏覽器只持有任務 ID。這是可恢復的**任務狀態**，不是 Gemini 對話歷史或多人身分驗證。

1. 建立任務只保存**提議**，不改動修課紀錄、計畫或通過狀態。
2. 學生查看提議並按「確認這個優先順序」，才會記下已確認策略。每次更新要求目前 revision，過期版本回 409；未確認前無法保存行動或帶入計畫。
3. 按「帶到修課計畫建立候選」時，計畫頁以任務 ID 向本機伺服器重新讀取已確認的目標與課程，並將 `required_first`／`selected_first` 策略套入候選排課。後者只改候選處理次序，仍受學分上限、歷年開課季節與現有驗證約束；排不進的課程顯示原因。學生須再核對並明確按「保存計畫」；已保存計畫包含所用策略及版本依據。
4. 行動與回顧是學生自行撰寫的紀錄，最多 5 項行動，至少 1 項才能回顧。保存回顧不表示學校已採認、課程已選上或行動已完成。

5. 任務最多保存 30 筆。選取不再需要的任務後，可按「刪除任務」並確認，以釋出空間。刪除會一併移除該任務的行動與回顧。

API 是本機同源私有路由：`GET/POST /api/study-tasks`、`GET/DELETE /api/study-tasks/{id}`、`POST /api/study-tasks/{id}/transition`。刪除請求須提供目前的 `expected_revision`。讀回應 `no-store`；目前沒有跨裝置同步或多人資料隔離。

## 可重現驗證

在專案根目錄執行：

```powershell
uv run --locked python -m unittest tests.test_study_tasks tests.test_plan_store tests.test_semester_planner -v
```

`tests.test_study_tasks` 全部使用臨時私人目錄和**合成學生情境**，不讀真實修課檔、不呼叫 Gemini 或 iSTU：

- 已有方向：挑選圖學、確認「先排挑選課程」、保存下一步行動及回顧；新建 Store 仍可讀回，未確認先保存和舊 revision 重送都被拒絕。
- 仍在探索：不挑課程也能保存方向、確認、保存非選課行動與回顧；重建 Store 後可接續。
- 合成歷史開課與畢業要求競逐同一 3 學分名額：兩種已確認策略改變候選先後，未排入項保留學分上限原因，且 `basis_version` 不同。

此驗證是 deterministic in-process simulation，不是學生實測或真實未來開課保證。
