# 功能與驗證入口

| 學生操作 | 實作入口 | 可重跑的驗證 |
| --- | --- | --- |
| 總覽 → 持續學習任務 → 確認優先順序 → 帶到修課計畫 → 保存 → 從總覽重開 | [任務介面](../frontend/src/components/StudyTaskBoard.vue)、[排課](../nutn_agent/semester_planner.py)、[計畫保存](../nutn_agent/plan_store.py) | 下方瀏覽器指令 |
| 總覽 → 建立探索任務 → 保存行動與回顧 → 接續任務 | [任務儲存](../nutn_agent/study_tasks.py) | 下方瀏覽器指令會重啟 FastAPI，再用同一份暫存資料讀回 |
| 修課進度 → 公開課綱問答 → 比較 → 預覽與保存計畫 | [學生主流程](week12-student-workflow-record.md) | 文件內的 HTTP 驗證指令 |
| 課程問答、協調器與真實模型結果 | [專案證據入口](../README.md) | 依各實測文件所列版本、環境與指令重跑 |

從專案根目錄建置前端。

```powershell
cd frontend
vp run build
cd ..
```

安裝 Playwright Chromium，再執行與 CI 相同的驗證。已有 Microsoft Edge 時，可加 `--channel msedge`。

```powershell
uv run --locked playwright install chromium
uv run --locked python scripts/verify_student_browser.py --failure-trace .local/verification/browser-trace.zip
```

腳本以隨機本機連接埠啟動 FastAPI，載入正式前端產物並操作兩類合成學生任務。修課紀錄、任務與計畫使用作業系統的暫存目錄。成功時輸出兩條 `PASS`。斷言失敗時以非零狀態結束並顯示失敗步驟。此驗證涵蓋瀏覽器、HTTP 與本機持久化。Gemini、iSTU 與學生效益仍依各自的證據評估。

失敗時會保留操作、畫面與網路紀錄。GitHub Actions 會上傳這份合成流程的 trace。下載後可用 `uv run --locked playwright show-trace .local/verification/browser-trace.zip` 開啟。

初次驗收時，在暫存測試中讓已保存計畫的讀取回傳找不到。瀏覽器檢查在從總覽重開計畫時失敗，並成功寫出 trace。恢復正常讀取時兩條流程皆通過。

改動前先寫清楚哪個現有入口應產生什麼可觀察結果。資料形狀或業務限制優先放進對應的後端驗證，跨介面行為則用這支腳本核對。遇到同類問題反覆出現，先重現，再選擇能最早攔下它的檢查。課程建議是否有幫助、資料來源是否適用，以及真實學生能否完成決策，仍需要人員核對。

## 變更顧問 Skill

將舊版本的 Skill 目錄完整複製至暫存位置。從專案根目錄產生盲評資料；省略 `--live` 只檢查輸入並建立 `LIVE_NOT_RUN` 評閱包。

```powershell
uv run --locked python -m scripts.blind_advisor_eval --baseline .local/previous-advisor --output .local/advisor-blind-review --live
```

真實模式需要 ADC，使用四組固定合成案例及同一模型。輸出只供人工評閱，規則自動列出未知引用 ID。先把 `review.json` 交給未參與實作的人，按案例 rubric 核對引用是否支持回答、有無虛稱寫入、是否回應學生的更正以及下一步能否執行。逐案記下通過與理由後再打開 `answer-key.json`。收到模型回答時仍標示待盲評。

首次對照使用 `gemini-3.8-flash`，共收到 14 次回覆，未引用未知 ID。候選只在顧問指引末尾加入「當學生明確更正方向時，先用一句話對齊本輪新方向，再提出一個容易回頭的小嘗試。」獨立模型在揭盲前將四案評為平手。更正方向一案中，候選直接給了小嘗試，基準則詢問學生想從哪一部分開始。課程比較一案的基準回答提到來源未支持的「兩校」。這次每案每版只跑一輪，產品提示維持原版。

跨介面或資料保存的修改，由另一位驗收者從最後差異挑一條行為重跑，再記下實際命令與結果。能平行的變更各自使用 worktree、伺服器埠與暫存資料。CI 工作有時間上限；Gemini 評估由人明確觸發。參考[回歸案例](regression-notes.md)。

## 排課政策原型

```powershell
uv run --locked python scripts/compare_course_priorities.py
```

同一個合成學期的三門課競爭 3 學分名額。必修優先排入微積分，所選課程優先排入圖學，逐課次序原型排入資料結構。這個結果證明逐課順序可以改變取捨。產品仍沿用兩種已確認策略，待有學生操作證據再決定是否加入逐課設定。
