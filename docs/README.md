# 專題展示與評閱入口

開發時可依[功能與驗證入口](verification.md)找到操作、程式與重跑指令。

11/4 期中報告請先看[使用者更新的簡報 PDF](../assets/midterm-report.pdf)、[11/3 測試報告](midterm-test-report.md)與[證據索引](midterm-evidence-index.md)。本輪工具／記憶流程與完整四條公開課綱問答通過；較早失敗保留作對照。LIVE 狀態、驗收結果和模擬性質分開標示，基準 `829d8b1` 與受測當時來源差異分開記錄，來源與報告一併發布。

備用[淺色完整流程錄影](../assets/midterm/full-demo-2026-11-01.mp4)為 11/1、`88d4b4b`、無聲，並非本輪重錄。10/31 `62ce0a9` 的成功及 `feb6475` 的失敗均保留在證據索引，沒有覆寫成新版本。

**2026-11-10 產品更新：**方向探索已接入顧問 Skill 的多輪對話、候選排序與排除；確認的目標可帶到比較及計畫，並隨明確保存讀回。真實 Gemini 與 iSTU 的最新成功／失敗狀態見[本輪驗證](student-workflow-validation.md)，不以早期成功替代修正後結果。產品後續見[待辦](next-weeks-backlog.md)與[資料狀態](data-readiness.md)；耐久會話及多人隔離仍未完成。

**Week 12 可重播流程：**[合成學生流程紀錄](week12-student-workflow-record.md)列出八個 HTTP 步驟、保存前後界線與可重跑指令；實際 Gemini、iSTU 和瀏覽器操作標示為 `LIVE_NOT_RUN`。

建議先用 5–10 分鐘看下列四項，再視問題讀細節：

1. [Week 8 Memory 設計與驗收](week08-agent-memory.md)：Agent 提出興趣記憶的新增、修改、撤回，使用者批准後才寫入，以及方向探索下方的記憶檢視。
2. [系統架構圖](diagrams/system-architecture/system-architecture.html)：整合 RAG、Tool Call、Routing／Chaining、Memory 與本機個人資料界線。
3. [資料與功能狀態](data-readiness.md)：五個產品情境做到哪裡，哪些仍需官方資料或學生驗證；下一步見[產品待辦](next-weeks-backlog.md)。
4. [固定案例評估結果](../artifacts/domain-evaluation-live.json)：10 題課程問答、5 個合成檢查與 4 次公開資料 Gemini 呼叫的實際結果。

想查特定機制，可看 [RAG 證據流程](diagrams/rag-concept.html)、[Tool Call 概念圖](diagrams/tool-call-concept.html)、[前後端與本機資料邊界](frontend-backend-separation-architecture.html)、[多學期計畫與短期補資料流程](planning-workflow.md)。Week 6 的 Manual／LangGraph 編排比較仍見[前週決策紀錄](week06-frameworks-orchestration.md)。

互動 HTML 圖請下載後用瀏覽器開啟。這套系統目前供本機展示；候選課程與已保存計畫不等於正式選課或畢業資格核定。
