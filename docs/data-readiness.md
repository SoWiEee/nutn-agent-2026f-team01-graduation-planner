# 規劃資料準備狀態

這份文件整理目前資料與功能邊界，不代表正式畢業審核或選課功能。新增公開資料供本機展示與評估；測試學生樣本完全合成。使用者的真實修課紀錄另留在 Git 忽略的本機私有儲存，不納入共享資料或測試。

## 現有證據與缺口

目前的 [`corpus.json`](../data/corpus.json) 與 [`source_registry.json`](../data/source_registry.json) 收錄 23 門 115-1 資工系課程識別資料及官方來源卡，其中部分課程另有課題摘要；[`course_offerings_history.json`](../data/planning/course_offerings_history.json) 收錄 112-1 至 115-1 共 219 筆公開歷史開課列。課綱資料可支持已收錄課程的初步比較，但單一學期課綱不能證明其他學期開課，也不能充當適用入學年度的畢業規則。畢業進度頁可將本機紀錄與 112 學年度具名專業必修／選修、院核心及通識核心作精確課名／學分對照，仍不是完整畢業審核。

本次共享資料：

| 檔案 | 現在可用於 | 不代表 |
| --- | --- | --- |
| [`student_example.json`](../data/planning/student_example.json) | 匿名自填已修課程、興趣與一個學期候選計畫；課程 ID 對應現有來源卡 | 真實學生紀錄、正式學分採認、116-1 確定開課 |
| [`official_data_status.json`](../data/planning/official_data_status.json) | 記錄 112 入學畢業規則的部分核對狀態，以及歷史／候選學期開課缺口 | 完整核定規則、個人畢業資格、歷史頻率或未來課表 |
| [`course_offerings_history.json`](../data/planning/course_offerings_history.json) | 112-1 至 115-1 的 219 筆公開資工系開課列，支援歷史明細與候選學期季節參考 | 112-1 以前的完整歷史、課程代碼等價、未來開課保證 |
| [`graduation_rules_112.json`](../data/planning/graduation_rules_112.json) | 112 入學適用的學分分類、27 門專業必修、35 門具名專業選修及其他畢業條件；逐項保留來源與定位 | 已核定的學程採計、通識個別採計或個案例外 |
| [`evaluation_cases.json`](../data/planning/evaluation_cases.json) | 七個原先規劃的產品情境與預期，檔內仍標 `not_run` | 不能把另一份課程問答評估當成這七個情境已完成 |

使用者已選定先核對 112 學年度入學，來源與未解問題見 [112 畢業要求核對](graduation-requirements-112.md)。規則包維持 `partial_verified`：已核對的要求與尚待系所確認的學程採計、抵免及個案例外分開記錄。既有 113 入學學生資料仍是合成範例，不能套用 112 規則或推定為使用者本人。

其他入學年度仍需另外核對。開課紀錄需記錄涵蓋學期及課程對應，再談「過去開過幾次」。候選學期的實際課程與時段須另核當期公告。學生自填進度仍應由學生比對 iSTU 正式紀錄，不能由範例推定資格。

本機提供[標準化修課紀錄匯入](student-record-import.md)、iSTU 最小欄位快照讀取與 `GET /api/sources` 來源摘要。畢業進度頁會把紀錄精確對照至 112 具名專業必修／選修、院核心及通識核心；只有標準化匯入中使用者標示 `passed` 的課程會增加對應自述小計。同名同學分只做初步對照，不等同正式採認。iSTU 快照不含通過狀態，因此只顯示匹配結果，不增加已通過學分。通識領域選修、自由選修、學程、非學分條件與個案例外尚未完成分類或映射。明細只留在 Git 忽略的 `.local/private/` 及本機同源端點，不送入 Gemini；以上不是校方核定。

## README 情境 1–5 的實作狀態

| 項目 | 已完成的切片 | 目前限制 |
| --- | --- | --- |
| 1. 修課紀錄與規則對照 | 畢業進度顯示精確名稱／學分匹配、四類具名要求小計、逐項清單及未解要求；只有明確 `passed` 狀態計入。 | iSTU 快照無通過狀態；通識領域選修、自由選修、學程、非學分條件、抵免和例外仍待規則映射。 |
| 2. 官方課程比較 | 可比較 2–4 門已收錄課程的學分、112 規則映射、歷史列與課綱證據涵蓋，並連回來源。 | 23 門課綱只涵蓋 115-1，未收錄的課綱面向明確顯示缺資料。 |
| 3. 歷年開課 | 比較頁列出精確課名／學分匹配的歷史課程與學期，資料範圍為 112-1 至 115-1。 | 同名同學分不是課程代碼等價或學分採認；未涵蓋更早資料，且不推論未來開課。 |
| 4. 興趣方向探索 | 本機詞彙匹配公開課綱；可選擇 Gemini 排序本機最多五個公開候選並產生有引用的理由。 | Gemini 開啟後會傳送使用者探索文字及公開課綱片段至 Google Cloud；不傳修課紀錄或成績。未驗證 Agent 比普通搜尋／篩選的效益。 |
| 5. 多學期規劃 | 本機依 112 規則、使用者狀態與歷史開課學期產生條件式候選；可手動調整並保存、載入、修改、刪除、匯出整份計畫。核對頁區分「通過」與「未知」。 | 不查未來正式課表、先修限制或時段衝突；資料缺失時不能當作個人剩餘畢業需求。 |

五項已有可操作切片，尚未組成完整畢業審核或可信的全學程排課。學分和條件判斷採確定性程式；課程問答與方向探索的 Gemini 都是可選功能，私人修課資料不會傳出本機。整份計畫保存於 Git 忽略的本機私有檔；修課資料或規則變更後，舊計畫保留並標示需要重新核對。短期規劃問答狀態仍會在 15 分鐘後失效，不因保存計畫而變成持久對話記憶。

## 固定案例評估已確認的範圍

[課程問答與規劃核對結果](../artifacts/domain-evaluation-live.json)固定於 `a30dd2b`：10 個公開課程問題在 Manual 與 LangGraph 離線流程各執行一次，20 次均符合預期；另有 5 個合成資料／規劃檢查通過。兩門不同課程各用兩種執行器進行 Gemini 問答，共 4 次公開資料呼叫，最終回答都通過來源、必要事實與數字檢查，合計 1,954 個輸入與輸出 tokens、0 次重試。其中兩次 Manual 回答由程式補足來源中已有的必要事實。這是固定案例的事實與引用核對，沒有語意評分者、真實學生任務或一般搜尋介面對照，不能據此宣稱哪個執行器品質或速度較好。

後續修正本機計畫快照讀取驗證後，[離線固定案例](../artifacts/domain-evaluation.json)已在 `3ed21e5` 重新執行：10 題 × 2 種執行器及 5 項合成檢查仍符合預期。四次 Gemini 呼叫保留上段的 `a30dd2b` 紀錄，沒有當作新版本重新執行。

原先的七個[產品情境](../data/planning/evaluation_cases.json)仍標 `not_run`；本次新評估使用另一組公開課程問題及合成資料檢查。兩組範圍不可合併成單一通過率。

## Week 6–14：由資料到可驗收功能的路線

以下依使用者於 2026-10-14 提供的最新課程安排。Week 6 收尾完成課程問答的固定案例核對、候選計畫檢查及本機整份計畫管理；偏好／進度記憶、自助紀錄管理及完整產品效益評估仍留到對應週次。需求與驗收條件見 [後續週次待辦](next-weeks-backlog.md)。

既有框架比較及 Architecture／Framework Decision Record 已完成，見 [Week 6 文件](week06-frameworks-orchestration.md)。文件名稱與舊 PDF 週次不一致，不代表框架比較仍未實作；耐久記憶與完整 benchmark 也不能因為已有暫停／恢復或單元測試就標為完成。

| 週次／日期 | 主題與課堂產出 | 目前狀態／保留工作 |
| --- | --- | --- |
| 6／10/14 | Agent Design Patterns & Scaffolds：三種 Pattern 的 Trajectory 比較；實作並論證一種控制模式 | 已有 Direct RAG、ReAct、Plan → Execute → Verify 的合成軌跡及選定模式；Manual／LangGraph 可暫停、恢復並驗證結果。這是控制流程證據，不是 LLM 品質 benchmark。 |
| 7／10/21 | Agent Memory Architectures：Preference／State／Memory CRUD；Memory Policy 或不採用理由 | 整份計畫管理已提供本機保存、修改、刪除與匯出；偏好／進度記憶、自助修課紀錄管理、可撤回同意與正式政策仍未完成。短期 checkpoint 不等同長期記憶。 |
| 8／10/28 | Multi-Agent Systems：Single Agent vs. Three Agents A/B；Midpoint Demo 與架構比較 | 保留三 Agent 實作與同條件 A/B，未以現有單流程冒稱多 Agent。 |
| 9／11/04 | Optimization：固定條件的品質／成本／延遲實驗；一項 Optimization Experiment | 保留冷／暖執行、token、成本及品質的受控量測與一項最佳化，現有單次耗時只作診斷。 |
| 10／11/11 | Data for Agentic Systems：Curated Trace Dataset、Error Taxonomy、Project Data Card | 保留去識別資料集、錯誤分類、來源與限制的資料卡；不直接把私人紀錄或 demo 當共享訓練資料。 |
| 11／11/18 | Evaluation Fundamentals：Eagle Rising Benchmark；Evaluation Design Review | 已有 10 題公開課程問答與 5 個合成檢查的固定案例結果；仍需正式學生任務評估、原七個產品情境及普通搜尋／篩選基線。 |
| 12／11/25 | LLM-as-Judge & Eval Infrastructure：Code Grader／LLM Judge 校準；混合 Graders 與 Eval Report Draft | 保留 grader、人工校準與報告，不提前呼叫 Judge 或預設 Agent 比基線更好。 |
| 13／12/02 | Agent Safety & Guardrails：Red Team、Approval、Audit Log；Threat Model／Safety Review | 保留系統性安全評估；任何較早新增的寫入仍需當下有輸入驗證、確認與隱私保護，不能延後補。 |
| 14／12/09 | Coding & Software Agents：Issue → Plan → Code → Test → Diff → PR → Review；Architecture／Code／Evaluation Review 與 RC | 保留完整變更與審查證據鏈及 release candidate，不把平日 commit／push 視為已完成 RC 作業。 |

提醒／通知仍未實作；若後續課程納入，需先定義同意、停止與刪除規則。此項不擅自填入本次未提供的課程日期。

## 隱私與記憶建議（尚未實作）

- 學生進度由本人輸入，需明確區分「自填／待核對」與官方資料；不收帳密、成績或原始成績單到 repo。
- 若日後保存個人記憶，先取得可撤回的同意；提供查看、改正、刪除及匯出途徑。只保存規劃所需欄位，將個人資料與公開課綱、評估 trace 分開存放。
- 提醒預設關閉，由學生選擇內容與期限；通知不揭露詳細修課紀錄。保留期間與刪除時點應在接入真實使用者前確定。

來源頁已讀取官方資料狀態、112 規則來源、課程代碼對照與歷史開課範圍，私人匯入則只回傳筆數摘要。畢業進度頁目前把本機修課紀錄與 112 年具名專業必修／選修、院核心及通識核心作精確課名／學分對照；只有標準化匯入中由使用者標示為 `passed` 的項目，才會列入各分類的自述小計，而且同一要求只計一次。iSTU 快照未含通過狀態，故不增加通過學分。通識領域選修、自由選修、領域學程、非學分條件及個案例外仍待分類或確認；此頁不能取代完整畢業判定。資料一致性與匯入安全測試也不等於校方畢業資格核定。
