# 🎓 NUTN 資工系課程理解與畢業規劃 Agent

> 把資工系畢業要求、修課進度與課程資料放在同一個規劃脈絡裡，讓學生看懂課程、比較選項，並安排後續學期的修課方向。

## 專案資訊

| 項目 | 內容 |
| --- | --- |
| 課程 | Semester Project: Making Life at NUTN Better with Agents |
| 專案階段 | Week 4：課程大綱 RAG 與生成比較 |
| 組別 | 個人組，組別編號待補 |
| 組員 | S11259043 鄭珽升 |
| 專案分工 | 問題定義、需求研究、Agent 設計、實作與測試（aka 全部） |
| 題目 | NUTN CS Course & Graduation Planner Agent |
| Baseline Declaration | [Week 3 Baseline Declaration](docs/baseline-declaration.md) |

> 提案方向：先整理 NUTN 資工系的畢業要求、已修進度與系上課程資訊，協助學生理解課程內容，並規劃未來幾個學期的修課選項。
>
> Week 3 baseline 只驗證其中一個技術切片：以固定資料比對畢業要求與學生進度，檢查輸入、輸出、schema 與 grounding。Baseline Declaration 定義同一情境下的 HTTP 200、422、502 驗收案例及可重現的 known failure；它不代表完整產品已經實作。

## 📌 Problem

我在大二下開始想接下來幾年要怎麼修課時，得先自己拼起幾份不同地方的資料：系上的畢業學分、必修與學程課程要看系所資訊；通識課程要到課程／選課網站找；已經修過多少學分則要再到 iSTU 查。資料各自找得到，但開始規劃前，得先手動整理成自己看得懂的進度。

整理出課程清單後，還有另一個問題：課名和每週大綱不一定能讓學生想像一門課會學到什麼、能練到哪些能力，或最後可能做出什麼成果。像「微算機原理與實作」或「計算機圖學」，光看名稱未必知道它和自己的經驗、興趣有什麼關係。結果是學生可以找到資料，卻仍難以把畢業要求、個人進度和課程選擇放在一起比較，也不容易排出有根據的未來學期計畫。

這是從個人經驗整理出的問題，其他資工系學生是否遇到同樣困難，仍需要透過訪談確認。專案先聚焦在一個可觀察的任務：學生準備提早規劃時，需要跨來源整理畢業要求與修課進度，並把系上課程資料轉成較容易比較的資訊；否則只能在不同網站間來回查找，再憑課名或零散印象安排課程。

## 👤 Target User

主要使用者是：

> NUTN 資工系學生，尤其是大二下結束、開始安排大三與大四修課的學生；他想提早規劃畢業，但需要先整理已修進度、畢業要求與系上課程資訊。

主要情境是大二下結束的暑假：學生開始思考未來幾年如何完成畢業要求、對哪些課程有興趣，以及想培養什麼能力。專案先以資工系課程為範圍，不假設所有 NUTN 學生都有相同需求。

## 📖 User Story

> As a NUTN computer science student starting to plan after my sophomore year, I want to organize my graduation requirements and course progress, and compare department courses by their topics, credits, curriculum category, possible outcomes, and past offering records, so that I can make a more informed semester-by-semester study plan.

中文版本：

> 身為一名準備提早規劃的 NUTN 資工系學生，我希望先整理適用的畢業要求與目前修課進度，再依學分、必選修／學程分類、課綱主題與課程明列的成果比較系上課程，並參考歷年開課紀錄安排後續學期，讓我能根據畢業需求和自己的興趣做出較有根據的選擇。

## 🤖 Agent Necessity Test

### 誰遇到這個問題？

大二下結束後開始安排未來修課的 NUTN 資工系學生，尤其是需要跨網站整理已修學分、畢業要求與系上課程資訊的人。

### 目前痛點是什麼？

系上畢業要求、課程與學程資料、通識資訊和個人已修學分分散在不同來源。學生得先自行整理，才能開始比對畢業進度；即使找到系上課程大綱，也未必能從課名與每週主題看出課程可能培養的能力或成果。歷年開課資料或學長姐經驗或許能補充判斷，但來源與可信程度需要分開標示。

### 需要哪些資料或工具？

- 資工系各入學年度適用的畢業規定、必修／選修分類與學程要求
- 系上課程清單、課程大綱及課程公告；過往開課紀錄可用來整理歷史開課情形，但資料年限與完整性仍待確認
- 使用者自行輸入或整理的已修課程、學分、興趣與規劃偏好
- 若課綱有明列，再整理每週主題、評量方式或期末成果；沒有寫明的內容不補成事實
- 學長姐分享可作為經驗參考，但須標明是個人回饋，不與官方課綱混為一談

初期不處理學生帳號密碼，也不直接讀取需要登入的個人紀錄。學生自行提供修課進度，系統再依官方規定協助整理；正式學分紀錄與畢業資格仍由學生登入 iSTU 或洽詢系所確認。通識心得（例如 Dcard 分享）不是本專案核心資料來源。

### Why might an Agent help?

學分加總、必修檢查與條件篩選應由明確規則處理，不需要交給 LLM。Agent 可能有幫助的地方，是先問清楚學生的年級、已修進度、興趣或想培養的能力，再把課綱中的主題整理成較易理解的說明，並依同一組條件比較課程、指出資料來源與不確定之處。這項價值仍要靠後續原型與使用者回饋驗證；若只是查連結或篩選固定欄位，普通網頁會更直接。

例如，使用者可以直接輸入：

```text
我是資工系升大三，依目前進度還有哪些系上畢業要求要安排？
```

例如，使用者對「微算機原理與實作」不熟悉時，Agent 可以先說明課綱列出的每週主題、課程分類與明載的作業或成果，再問使用者想理解哪一部分；它不能把課綱沒寫的專案或學習成效說成確定事實。歷年開課紀錄也只能描述過去的情形，不能保證未來一定開課。

### Could deterministic software solve this better?

畢業學分計算、必修檢核和課程篩選應優先用可重現的程式規則；Agent 不該為了使用 LLM 而取代這些確定性工作。若要證明 Agent 值得存在，需驗證它能否在資料有來源的前提下，協助學生理解課綱、釐清興趣或目標，再比較多門課程與可能的修課路徑。初步要處理的情境包括：

- 根據學生提供的年級、入學年度與修課紀錄，整理適用的畢業要求；完成狀態仍以官方紀錄為準。
- 將多門系上課程的學分、必選修／學程分類與課綱內容整理成可比較的課程資訊。
- 針對學生不熟悉的課程主題追問其經驗或興趣，再解釋課綱與目標可能如何相關，並標出這是根據哪些資料整理的。
- 依歷年資料呈現開課紀錄或規律線索，不將它包裝成未來開課保證；確切時段不以往年資料預測。
- 在來源不足或使用者進度不完整時，明確列出待確認項目，不替學生做正式畢業或升學判定。

## 🧩 Project Scope

### MVP 包含

- 先聚焦 NUTN 資工系與一個入學年度，整理適用的畢業要求、課程分類與學程資訊。
- 讓學生自行輸入已修課程與學分，呈現已整理、待確認與尚未安排的要求；不連接個人帳號。
- 建立系上課程資訊卡，整理學分、必修／選修、所屬學程，以及課綱明載的每週主題、評量或成果。
- 若取得足夠的歷年開課資料，呈現過去開課情形與資料涵蓋範圍；不宣稱能保證未來開課。
- 以「學期」為單位整理候選修課計畫，納入必修要求及學生自選的系選修、通識學分需求；不預測每週上課時段。
- 對課綱或資料做整理時保留來源，並把官方資料、學生輸入與學長姐經驗分開標示。
- 讓學生自行設定興趣或未來偏好作為比較條件；不替學生判定應走推甄、考研或就業。

### 初期不包含

- 儲存或代為輸入學生帳號密碼。
- 直接登入 Ecourse、iSTU 或 iOSA 取得個人資料。
- 代替學生送出申請、選課或活動報名。
- 取代學校正式公告與行政人員的判定。
- 預測教師嚴格程度、課程難度或是否容易取得學分，或把學長姐個人評價當成客觀結論。
- 以往年上課時段推測未來課表，或把歷年開課情形當作下學期的保證。
- 根據班級排名或競賽經歷估算推甄錄取率、替學生決定升學路線。
- 將通識課程心得蒐集（包含 Dcard）或校園活動推薦作為 MVP 核心。
- 一開始就開發多個系統之間的 API 整合。
- 宣稱可以直接判定學生是否符合正式畢業資格。

## 🔗 相關系統

| 系統 | 用途 | 連結 |
| --- | --- | --- |
| 系所網站／課程大綱 | 系上畢業要求、必修／選修與學程資訊、課程主題 | 以 NUTN 資工系公告為準，後續補上核對過的來源 |
| Ecourse／課程選課網站 | 課程資訊與通識課程查詢 | 依 NUTN 校內入口使用；通識是畢業學分的一部分，但不是本專案主軸 |
| iSTU | 學生自行核對已修課程、學分與成績 | [開啟 iSTU](https://academics.nutn.edu.tw/iSTU/) |
| iOSA | 學務相關服務 | [開啟 iOSA](https://student.nutn.edu.tw/iOSA/)；目前不屬於本專案核心流程 |
| ActReg | 校園活動資訊與報名 | [開啟 ActReg](https://campus.nutn.edu.tw/ActReg/)；不納入本專案 MVP |

課程開設與畢業要求仍以當學年度的系所公告、課程資料及校方紀錄為準；本專案整理的歷史趨勢或課程說明不能取代官方資訊。

## 💬 預計支援的使用情境

```text
我是資工系升大三，依我目前修過的課，還有哪些系上必修、系選修學分或學程要求要安排？

「計算機圖學」的課綱列了哪些主題？課綱有沒有提到作業或期末成果？

這門課過去幾年開過幾次？這項資料涵蓋哪些學年，能不能只當作規劃參考？

我對某些技術方向有興趣，哪些系上課程的課綱和這個方向比較相關？
```

Agent／規劃介面的回覆預計包含以下內容。

1. 畢業要求與使用者進度的對照，以及仍須核對的項目
2. 課程學分、必選修／學程分類與課綱主題
3. 課綱明載的評量或成果；未載明時清楚標示「資料未提供」
4. 課程開設歷史、涵蓋學年與資料限制
5. 依使用者條件整理的學期級候選計畫與官方來源

## 🚧 後續工作方向

- 訪談資工系大二下至大四學生，確認「跨來源整理進度」與「看不懂課程內容」是否也是他們遇到的問題。
- 先核對一個入學年度的資工系畢業要求、學程與課程資料，再盤點歷年課程開設紀錄實際涵蓋幾年。
- 以少量課程做課程資訊卡原型，分清楚官方課綱、歷史資料、學生輸入與學長姐經驗。
- 測試 Agent 是否真的比固定篩選介面更能幫助學生理解與比較課程；畢業要求比對仍由明確規則負責。
- 先用學期而非每週時段規劃，並保留來源、不確定性與學生自行確認的步驟。

## 🔎 Week 4 實作：課程大綱 RAG 切片

Week 4 用一門 NUTN 資工系課程驗證：檢索到的課綱證據能不能支撐一段有來源、也知道何時該停下來的課程說明。資料固定為 115 學年度第 1 學期「計算機圖學」[官方課綱](https://ecourse.nutn.edu.tw/public/tea_preview_detail.aspx?cour_no=159024&syear=115&term=1)，只保留人工整理的 5 個事實摘要 chunks 與頁面定位。來源授權尚未確認，因此不大量複製課綱，也不把單一學期的資料當成未來開課保證。

### RAG 在這個切片中負責什麼

RAG 的工作是從這份固定課綱中找出和問題相關的段落，確認回答所需的資訊面向都有證據，再把同一組證據交給回答器。它不負責計算畢業學分、預測未來開課，也不跨 Ecourse、iSTU 等網站抓取資料；這個切片也沒有自動爬蟲或向量資料庫。

目前使用兩種本機詞彙檢索訊號：BM25 字詞相關度與稀疏 TF-IDF cosine 相似度。兩者各自排名後，以 RRF 融合並取 top-k：

```text
課綱 chunks + 使用者問題
  → 中文雙字詞／英文詞元切分
  → BM25 排名 + TF-IDF cosine 排名
  → RRF 融合，取 top-k（本組固定查詢為 3）
  → Evidence gate 檢查必要資訊面向
  → 通過才產生回答；不足就停止
```

這裡的 Hybrid Search 是 BM25 與 TF-IDF 兩種詞彙方法的融合，不是 dense/vector search，也不具備 embedding 的語意泛化能力。中文以重疊雙字詞切分；TF-IDF 使用稀疏詞項權重與 cosine 相似度。RRF 分數為 `1 / (60 + BM25 名次) + 1 / (60 + TF-IDF 名次)`；若某一檢索訊號沒有命中，該路不貢獻分數，兩路都沒有命中時就不回傳候選。最後只保留 top-k（固定查詢設定為 3）。這個切片不呼叫 embedding API，也沒有額外 reranker。Evidence gate 依每個查詢列出的必要面向檢查 chunks 的 metadata；缺少任一面向就回傳 `MISSING_REQUIRED_ASPECT`，不附引用、不呼叫生成器。回答中的引用 ID 也會檢查是否屬於本次選出的 evidence；這項檢查不能取代人工確認內容是否完全正確。

### 固定查詢與範例結果

| 測試 | 檢索與 gate 結果 | 預期行為 |
| --- | --- | --- |
| 一般問法：「計算機圖學的課綱主題和期末專題成果是什麼？」 | 選出 `cg-overview`、`cg-topics`、`cg-final-project`；必要面向覆蓋 3/3 | 可回答，附課程主題與期末成果來源 |
| 改述問法：「這門課會帶我從 OpenGL 學到哪些圖學技術？」 | 選出 `cg-weekly-foundations`、`cg-overview`、`cg-topics`；必要面向覆蓋 2/2 | 可回答，引用 OpenGL 課程目標與課綱主題 |
| 無答案問法：「期末專題一定要用 Unity 做 3D 遊戲嗎？」 | 缺少明確標記為 `project_format` 的證據 | 回傳 `MISSING_REQUIRED_ASPECT`，不附引用，也不呼叫模型 |

本次 Gemini live 回答逐項涵蓋 OpenGL 課程目標、課綱主題與期末專題成果，並分別引用 `cg-overview`、`cg-topics`、`cg-final-project`。回答沒有宣稱課綱未載明的 Unity 或 3D 遊戲要求。

目前有三種回答路徑：Offline 顯示本次選出的 chunks 內容；Gemini Fixture 用固定文字做可重現比較，**不會呼叫 API**；`--live` 才會把通過 gate 的 evidence 送到 Gemini 3.5 Flash-Lite。Offline 與 Fixture 共用相同的選取證據和引用；live 的回答也只根據同一份 frozen evidence 產生。完整檢索 trace、原始與補全後的事實覆蓋率、回答與用量記錄在 `artifacts/week03-generator-comparison.json`。

### 本週評量摘要

依 [Week4 簡報 PDF 第 47–50 頁（頁尾投影片 50–53，標示 Week 03 Project Studio Gate）](slides/Week4-Agentic_AI_Engineering_RAG.pdf)，目前驗收狀態如下：

- **提案與來源卡：已整理在 repo。** README 已說明使用者、問題範圍與拒答界線；`data/source_registry.json` 記錄 authority、permission 狀態、更新頻率、有效範圍、PII、保留與撤回／重建索引規則。README 作為提案內容即可，不另要求一頁版文件；來源授權仍明確標記為未確認。
- **固定檢索評測：主要流程已完成。** 使用 5 個摘要 chunks、3 個 normal／paraphrase／no-answer 查詢，`top_k=3`；檢索 ID、分數、排名與 gate 結果保存在 artifact，acceptable IDs 列於 `eval/fixed_queries.json`。Q01 以 3 個 chunks 支撐 3 個必要面向；Q03 找不到 `project_format` 證據，回傳 `MISSING_REQUIRED_ASPECT`，不附引用、不呼叫生成器。Q01 同時作為多證據案例；acceptable IDs 與結果 trace 分開存放，但可由 `case_id` 對照。
- **Offline／Fixture／Live 比較：驗收通過。** Offline 與 Fixture 使用相同 selected evidence 和 citations；Fixture fact coverage 為 3/3。本次 Gemini live HTTP 200，回答在補全前 fact coverage 為 3/3，補全後仍為 3/3；本次沒有觸發補文，引用 ID 均屬於 selected evidence，`unsupported_numeric_claims` 為空。另有單元測試刻意讓 Gemini 漏掉 `course_approach`，確認程式記錄原始 coverage 2/3，再從 `cg-overview` 補上有來源的標準事實，最終 coverage 為 3/3。

**檢查方式與限制：** Gemini live 必須逐項包含每個 required aspect 的標準 claim 與對應 chunk citation。若回答漏掉某項，系統會從本次 selected evidence 補上該 claim，並記錄補全前後的 coverage 與來源 chunk。這是固定資料集上的明確 claim 檢查，不是一般語意事實驗證；`evidence_coverage` 仍代表生成前 gate 覆蓋率，`unsupported_numeric_claims` 只檢查數字。Q03 no-answer 與 live 漏答補全測試已作為拒答與 failure observation。整體流程可重現，授權狀態與未來課程適用性仍須依來源確認。

從 repo 根目錄執行：

```powershell
python scripts/run_studio_generator_lab.py
python -m unittest discover -s tests -v
```

預設執行會將固定查詢與 Offline／Fixture 比較寫到 `artifacts/week03-generator-comparison.json`，不會發出 API 請求。加上 `--live` 才會實際呼叫 Gemini；Live 與網站 QA 共用標準 Agent Platform + 本機 ADC，使用 `GEMINI_MODEL`、`GOOGLE_CLOUD_PROJECT` 與 `GOOGLE_CLOUD_LOCATION` 設定。Live 會使用該 GCP 專案的配額／帳務，回答與用量也會寫入同一個 artifact。這個小型 RAG 實驗不代表完整畢業規劃產品已完成，也不取代 Week 3 的畢業要求 baseline。

generator lab 的 `--live` 與下方網頁 QA 使用同一條 Google Cloud Agent Platform 呼叫路徑，認證方式都是本機 ADC，不使用 Gemini Developer API Key。`.env` 已列入 `.gitignore`，不可提交或分享；下載的 OAuth Client JSON 也不需要放進 repo。

### 本機問答介面

Gemini 模型由 `GEMINI_MODEL` 設定，預設為 `gemini-3.5-flash-lite`，本機 `.env` 可覆寫；Project ID 與 Location 則分別使用 `GOOGLE_CLOUD_PROJECT`、`GOOGLE_CLOUD_LOCATION`。範本見 `.env.example`。網站 QA 與 generator lab 都使用本機 ADC；程式不讀取 `GEMINI_API_KEY`，也不需要把 ADC 憑證或 OAuth Client JSON 放進 `.env` 或 repo。

課程探索採用桌面三欄、手機單欄的課程卡片；目前只收錄計算機圖學，不以假資料填滿空位。選取卡片後才顯示問答區，可套用預設問題、複製回答及來源，或在失敗時重試。課程內容、期末成果、先備知識與評量由問答查詢，不另放人工摘要。左側導覽以簡潔的票券感細框與圖示標示各功能，目前分頁以深色底凸顯，裝飾保持克制；未完成功能點入會顯示開發中說明。切換分頁保留本次回答，也支援上一頁與直接連結（例如 `/#plan`）；RAG 明細可按需展開。目前後端仍是單課程索引，新增可選課程前須同步實作對應檢索範圍。

右上角以太陽／月亮圖示 switch 切換淺色與深色，並記住本機偏好；尚未選擇時跟隨系統。淺色使用暖紙色，深色使用森林綠與暖金；兩者均使用自帶的 LINE Seed TW＋Geist 網頁字型，不需另外安裝。字型來源、授權與快取說明見 [`web/fonts/README.md`](web/fonts/README.md)，設計規範見 [`DESIGN.md`](DESIGN.md)。

從 repo 根目錄啟動：

```powershell
python -m nutn_agent.web
```

開啟 `http://127.0.0.1:8765`，選取課程卡片後套用問題或自行提問。卡片支援 hover 與鍵盤選取，以底色、外框與圖示表示選取，不顯示 radio 圓點。輸入框只保留問題，外側左右切換是否使用 Gemini，再按「送出查詢」。成功時框線變綠，證據不足、超出範圍或生成失敗時變紅；修改問題或模式即恢復中性。回答直接呈現內容與引用，失敗則說明原因及復原方式，不再顯示 debug 狀態標籤。下方的檢索明細保留成功原因、evidence coverage、前 3 個候選的 BM25、TF-IDF cosine、RRF 分數與採用狀態；分數不是回答正確率。

各分頁大標題優先使用本機已安裝的「華康手札體W7」，未安裝時回退 LINE Seed TW；其 TTC 檔未隨 repo 散布。內文仍使用 LINE Seed TW＋Geist。若日後要讓所有裝置都載入華康字體，需先確認適用的網頁嵌入與散布授權。

預設為不耗用 API 額度的證據摘要；選擇「Gemini · Google Cloud」才會由本機服務使用 Google Gen AI SDK 呼叫 Gemini Enterprise Agent Platform。Project ID 由 `GOOGLE_CLOUD_PROJECT` 指定，預設 location 為 `global`；認證使用本機 ADC，不需要把 API Key 放進瀏覽器或 repo。呼叫會計入該 GCP 專案的用量／帳務。設定方式：

1. 安裝 Python SDK 依賴：`uv sync`。
2. 安裝 [Google Cloud CLI（Windows 官方安裝方式）](https://cloud.google.com/sdk/docs/install-sdk#windows)，並在 PowerShell 設定專案與 ADC：

   ```powershell
   gcloud init
   gcloud config set project project-15f84873-0226-4ce0-afc
   gcloud auth application-default login
   ```

   ADC（Application Default Credentials）是 Google Cloud SDK 自動尋找本機登入憑證的機制；`gcloud auth application-default login` 會開啟瀏覽器，讓你登入並授權本機程式使用該帳號。它與 `gcloud auth login` 的 CLI 登入狀態分開管理。登入需授權 `cloud-platform` 範圍；若 gcloud 回報 scope changed 且只取得 `openid`／`userinfo.email`，ADC 不會建立可呼叫 Vertex AI 的憑證。請改用有此專案權限、且允許授權 Cloud Platform 範圍的帳號；若使用學校 Workspace 帳號，可能需要管理員允許 Google Cloud CLI 的 OAuth 存取。不要用放寬 scope 檢查的方式繞過，因為憑證仍缺少 Cloud API 權限。
3. 在 repo 根目錄的本機 `.env` 設定 `GOOGLE_CLOUD_PROJECT=project-15f84873-0226-4ce0-afc`、`GOOGLE_CLOUD_LOCATION=global`（範本見 `.env.example`）。確認 Google Cloud Console 已對此專案啟用 Agent Platform（Vertex AI）API，且 ADC 登入帳號有 `roles/aiplatform.user` 或等效權限。若組織政策停用 API Key，ADC 是本專案使用 Gemini 的認證方式；不要改用 OAuth Client JSON 來替代 API Key。
4. 啟動：`uv run python -m nutn_agent.web`。

網站不讀取學生個人資料，也不保存提問紀錄。自由提問只用明確關鍵詞判定必要面向，不是通用意圖理解；無法辨識的問題會拒答。此服務只監聽本機位址，**不適合原封不動公開部署**：若要對外提供 Gemini 模式，還需加入身分驗證、用量限制與正式服務部署方式。
