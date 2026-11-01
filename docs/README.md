# 專題展示與評閱入口

11/4 期中報告請先看 [逐頁口頭完稿、示範流程和證據索引](../assets/report.md)、[期中簡報 PDF](../assets/midterm-report.pdf)。目前受測版本為 `62ce0a9`，2026-10-31 的讀取、寫入續答及 HTTP 問答實測通過；另附[淺色完整流程錄影](../assets/midterm/full-demo-2026-11-01.mp4)（2026-11-01，版本 88d4b4b；無聲）。先前 `feb6475` 的失敗紀錄保留作修正對照。

建議先用 5–10 分鐘看下列三項，再視問題讀細節：

1. [Week 8 Memory 設計與驗收](week08-agent-memory.md)：Agent 提出興趣記憶的新增、修改、撤回，使用者批准後才寫入，以及方向探索下方的記憶檢視。
2. [系統架構圖](diagrams/system-architecture/system-architecture.html)：整合 RAG、Tool Call、Routing／Chaining、Memory 與本機個人資料界線。
3. [資料與功能狀態](data-readiness.md)：五個產品情境做到哪裡，哪些仍需官方資料或學生驗證。
4. [固定案例評估結果](../artifacts/domain-evaluation-live.json)：10 題課程問答、5 個合成檢查與 4 次公開資料 Gemini 呼叫的實際結果。

想查特定機制，可看 [RAG 證據流程](diagrams/rag-concept.html)、[Tool Call 概念圖](diagrams/tool-call-concept.html)、[前後端與本機資料邊界](frontend-backend-separation-architecture.html)、[多學期計畫與短期補資料流程](planning-workflow.md)。Week 6 的 Manual／LangGraph 編排比較仍見[前週決策紀錄](week06-frameworks-orchestration.md)。

互動 HTML 圖請下載後用瀏覽器開啟。這套系統目前供本機展示；候選課程與已保存計畫不等於正式選課或畢業資格核定。
