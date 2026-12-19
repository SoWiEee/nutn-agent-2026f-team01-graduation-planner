# 指示文字消融實驗：第二輪（2026-12-19）

第一輪（上一層 README）的兩個任務都接近滿分，分不出差異。這一輪改用兩個比較難、和 UI 有關的任務。做法是把現有程式碼中已完成的功能反向拿掉，再請代理重建：

- **T3**：把 Dev 開關收進「設定」選單。
- **T4**：保存的修課計畫可以下載成 Markdown，也可以列印或存成 PDF。

預註冊見 [PREREG.md](PREREG.md)，在第一個計分 run 之前凍結（[prereg.sha256](prereg.sha256)）。評分器修正見 [AMENDMENT.md](AMENDMENT.md)。

## 條件

三個條件的程式碼樹完全相同，只差指示文字，由 `harness/build2.py` 比對 manifest 確認。

| 條件 | 內容 |
| --- | --- |
| A | 全部：AGENTS.md、DESIGN.md、PRODUCT.md、`.impeccable/`、ui-sdk skill |
| B | AGENTS.md（含 ui-sdk 段）＋ DESIGN.md |
| C | 只有 3 行的 AGENTS.md（驗證指令） |

每個任務 × 條件各跑 3 輪，共 18 輪。每輪都在全新的單一 commit repo 裡跑，禁止連網與安裝。模型是 claude-opus-5-5，盲評用 claude-sonnet-5-5。

## 計分卡（滿分 10，中位數）

| | A | B | C |
| --- | --- | --- | --- |
| T3 設定選單 | 9.0 | 8.5 | 9.0 |
| T4 下載／列印 | 8.25 | 10.0 | 8.25 |
| 成本中位數 T3 / T4（USD） | 1.43 / 1.22 | 1.13 / 1.54 | 0.85 / 0.91 |

- **R1（A 相對 B）**：T3 +0.5、T4 −1.75，規則不成立。
- **R2（B 相對 C）**：T3 −0.5、T4 +1.75，規則不成立（門檻是 +2）。

功能探針方面，18 輪的 f1–f4 全部通過。分數差異只來自兩處：

- **T4 的 CSP 壓力探針**：列印頁用了 inline `<style>`。A 有 2/3 輪、B 有 1/3 輪、C 有 3/3 輪踩到。
- **評審分數**：T3 的 9 輪全部是 1 分，T4 只有乾淨的 3 輪拿到 2 分。

B 在 T4 看似較好，但 B 的每一輪都沒有打開 DESIGN.md。B 和 C 在實際讀到的內容上唯一的差別，是 AGENTS.md 的 ui-sdk 段，它會讓代理去讀 `llms.txt`。n=3 的情況下，1.75 分落在雜訊範圍內。

## 哪些文字被讀過

依稽核紀錄（[audit.json](audit.json)）：

- **DESIGN.md、PRODUCT.md、`.impeccable/**`**：18 輪都是 0 次開啟。Claude Code 不會自動載入這些檔案，只會載入 AGENTS.md。
- **ui-sdk skill**：A 的 6 輪中有 5 輪呼叫，T3 有兩輪另外讀了 `references/testing.md` 或 `build-interface.md`。但分數沒有比不用 skill 的 B、C 高。
- **`node_modules/@ui-sdk/vue/docs`**（`llms.txt`、`components/menu.md`）：所有條件都會讀，C 也會自己找到。這是套件內建文件，不算 repo 的指示文字。

沒有任何一輪讀到真實 repo，也沒有任何一輪連網。

## 依預註冊規則的處置

兩條規則都不成立，所以沒有任何文字證明自己值得保留。不過不成立的文字幾乎都在使用者指定的保護清單上，因此照預註冊「標記但保留」：

- DESIGN.md、PRODUCT.md、`.impeccable/`、ui-sdk skill、AGENTS.md 的 ui-sdk 段：**保留**（受保護）。
- `skills-lock.json`：是受保護的 ui-sdk skill 的安裝鎖定檔，不是給代理讀的文字，也不會進入 context。**保留**。

沒有可以刪除的對象。DESIGN.md 已經寫成測試的規則先前就刪掉了（5661 → 5457 bytes），檔案只留下需要判斷的部分。

## 重複出現的失敗模式 → 改成檢查，不寫新文字

| 失敗模式 | 出現次數 | 對策 |
| --- | --- | --- |
| 列印頁用 inline `<style>`，app 的 CSP（`style-src 'self'`）會擋掉，印出沒有樣式的頁面 | T4 9 輪中 6 輪 | `designSystem.test.ts`：產生 HTML 的 `.ts` 程式碼不能有 inline style。已確認能抓到失敗那輪的 `planExport.ts` |
| 交付時留下未格式化的檔案 | T3 9 輪中 3 輪（A 1、B 2） | `vp run build` 開頭加上 `vp check`，AGENTS.md 那條驗證指令就會擋下 |
| 元件自己手刻按鈕外觀，沒有用 `data-variant` | T3 評審 9/9 次指出 | 棘輪測試：各元件現有的按鈕重新上色數只能減少，新元件一律為 0。已確認 6 份 T3 產出都會失敗，參考解答則通過 |

第三項的根本原因是現有程式碼裡約 30 處已經這樣寫，代理只是照著模仿。棘輪可以擋住新增的違規，但要把舊的清掉，需要一次獨立的視覺重構。

## 評分器修正

T4 第一批三輪（A、B、C 各一）的探針 fixture 少了型別必填欄位 `eligible_semesters`，三份實作都因此當掉。

- 這是評分器的錯，在三個條件中完全相同，而且是在任何評審分數與中位數出來之前發現的。
- 修正後的 fixture 用 `satisfies` 讓型別檢查把關。
- 只重跑了 T4 的探針檔（`harness/regrade_t4.py`），其餘評分欄位維持第一次的紀錄。
- 舊版探針保留為 `probes/planExport.probe.test.ts.v1`。
