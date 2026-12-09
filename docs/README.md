# 專題展示與評閱入口

開發時的瀏覽器驗收：建置前端後執行 `uv run --locked python scripts/verify_student_browser.py`，成功時輸出兩條 `PASS`。

**2026-11-10 產品更新：**方向探索已接入顧問 Skill 的多輪對話、候選排序與排除；確認的目標可帶到比較及計畫，並隨明確保存讀回。真實 Gemini 與 iSTU 的最新成功／失敗狀態見[本輪驗證](student-workflow-validation.md)，不以早期成功替代修正後結果。產品後續見[待辦](next-weeks-backlog.md)與[資料狀態](data-readiness.md)；耐久會話及多人隔離仍未完成。

**各週實作統整：**[各週實作：問題、設計、證據與限制](course-alignment.md)以 `## Week05 - Function Calling` 這類章節，逐週說明設計理由、執行比較、驗證證據與失敗案例。

建議先用 5–10 分鐘看下列四項，再視問題讀細節：

1. [Week08 - Agent Memory](course-alignment.md#week08---agent-memory)：Agent 提出興趣記憶的新增、修改、撤回，使用者批准後才寫入，以及方向探索下方的記憶檢視。
2. [系統架構圖](diagrams/system-architecture/system-architecture.html)：整合 RAG、Tool Call、Routing／Chaining、Memory 與本機個人資料界線。
3. [資料與功能狀態](data-readiness.md)：五個產品情境做到哪裡，哪些仍需官方資料或學生驗證；下一步見[產品待辦](next-weeks-backlog.md)。
4. [固定案例評估結果](../artifacts/domain-evaluation-live.json)：10 題課程問答、5 個合成檢查與 4 次公開資料 Gemini 呼叫的實際結果。

想查特定機制，可看 [RAG 證據流程](diagrams/rag-concept.html)、[Tool Call 概念圖](diagrams/tool-call-concept.html)、[前後端與本機資料邊界](frontend-backend-separation-architecture.html)、[多學期計畫與短期補資料流程](planning-workflow.md)。Manual／LangGraph 編排比較見 [Week06 - Orchestration](course-alignment.md#week06---orchestration)。

互動 HTML 圖請下載後用瀏覽器開啟。這套系統目前供本機展示；候選課程與已保存計畫不等於正式選課或畢業資格核定。
