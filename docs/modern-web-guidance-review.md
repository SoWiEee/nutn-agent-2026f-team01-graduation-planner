# Modern Web Guidance 改善紀錄

依 [Chrome Modern Web Guidance](https://developer.chrome.com/docs/modern-web-guidance?hl=zh-tw) 改善本機服務，範圍為前次審核的五項缺口。

| 項目 | 已實作與驗證 |
| --- | --- |
| 字型 | 中文介面子集從 5,374,996 降為 225,912 bytes（當時的靜態子集；目前的可變字型子集見 fonts/README）；修改版更名並保留 OFL。未收錄字元使用系統字型。重建方式見 fonts/README。 |
| 快取與壓縮 | 字型一天快取與 ETag 304；雜湊 JS/CSS immutable 並支援 gzip；靜態 HTML no-cache；私人 API no-store。HTTP 回歸測試通過。 |
| 文字縮放 | 字級改用 rem、正文 1rem，保留無單位行高，加入 text-scale progressive enhancement。 |
| 首次載入 | 比較、規劃、來源與 Dev 面板拆成非同步區塊；規劃首次進入才掛載，跨頁仍保留狀態。Agent 交接會先載入目的元件。 |
| 未保存修改 | 只有 dirty 計畫才註冊 beforeunload；還原與卸載後移除。真元件 DOM 操作測試通過。 |

後端全套 258 項、前端全套 85 項測試通過；格式、lint、Vue 型別檢查與 production build 通過。這些測試是本機／合成案例，未重新呼叫 Gemini。

主 JS entry 從約 283 KB 拆為約 113 KB，其他功能各自成塊；此數字不是整個首屏傳輸量，不能直接推論 LCP／INP 改善幅度。

仍需獨立驗收：真實使用者 Core Web Vitals、200% 文字放大與 OS 文字縮放、跨瀏覽器、螢幕閱讀器。尚未宣稱全指南或 WCAG 全面符合。字型子集需隨新課名重建，未重建時缺字會使用系統字型。
