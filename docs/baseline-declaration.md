# 🎯 Week 3 Baseline Declaration

完整提案想處理的是 NUTN 資工系學生在大二下結束後開始規劃未來修課時，必須先從不同來源整理畢業要求、課程資訊與自己的已修進度；即使找到課名和課綱，也不一定能想像課程會學到什麼、可能產出什麼，再據此安排後續學期。產品方向是把這些資訊整理成有來源、可比較的課程與畢業規劃，而不是泛用的校務流程問答。

Week 3 先不急著串接校務系統或做完整課程規劃。我們先固定一個可以重現的畢業要求比對情境，確認輸入、輸出與錯誤邊界。這是整體產品的一個技術切片；之後才評估 LLM 或 Agent 是否能改善課程理解與規劃，而不是把確定性規則交給模型猜。

## 提案層的產品方向

- **主要使用者與時機：** NUTN 資工系學生，尤其是大二下結束的暑假開始安排大三、大四課程時。
- **先整理什麼：** 一個入學年度適用的畢業要求、必修／選修與學程分類、學生自行提供的已修課程和學分，以及系上課程大綱。
- **課程要怎麼呈現：** 整理學分、分類、學程歸屬、課綱列出的每週主題；只有課綱明載時才整理評量方式或期末成果，不從課名臆測。
- **開課資料怎麼用：** 歷年開課紀錄可以呈現過去的開課頻率與資料涵蓋期間，作為規劃線索而非未來保證。歷年上課時段常有變動，因此不以往年時段預測未來課表。印象中可能有約十年以上資料，實際可取得範圍尚待核對。
- **哪些資訊保留給學生判斷：** 教師風格、課程難度與是否容易取得學分不由公開資料推論；可由學生自行詢問學長姐，若納入資料也須標示為個人經驗。學生可自行提供興趣或升學偏好，但系統不推算推甄錄取率、不替學生決定路線。
- **範圍界線：** 核心聚焦資工系課程。通識學分可作為畢業規劃條件，但 Dcard 通識心得不是 MVP 重點；校園活動與一般學務流程也不屬於核心產品。

在這個產品方向裡，學分加總、必修檢查與課程篩選仍應由明確規則處理。Agent 值不值得加入，要看它能否透過追問學生的背景與目標，協助解讀課綱、比較課程並清楚交代根據；如果固定欄位和篩選器已足夠，就不需要為了使用 LLM 而增加一層模型。

## 這次先回答哪個問題？

本次 baseline 的情境是：

> 一名 NUTN 資工系大三學生，提供自己的入學年度、目前修課進度與學分摘要，想提早知道畢業門檻中哪些項目已經可以確認、哪些項目可能不足，以及下一步要到哪裡查證。

整體目標使用者是 NUTN 資工系學生，從大二下結束開始規劃，到大三、大四逐步調整。本次先用資工系大三情境做測試，是為了固定一個可驗證的畢業要求比對案例；更早期的課程探索與完整課程規劃仍屬於提案方向，不在這份 Week 3 baseline 的驗收範圍內。

這裡的「規劃結果」不是正式的畢業資格判定。學生最後仍要以 NUTN 官方規定、校務系統與系所確認結果為準。

## User Story

以下是 Week 3 技術切片的 user story；完整產品方向以 README 的 Problem、Target User 與 User Story 為準。

> As a NUTN junior or senior student preparing for graduation, I want to provide my department, admission year, and current academic progress and receive a source-backed graduation planning checklist, so that I can find missing requirements early and know what to verify next.

中文版本：

> 身為一名準備規劃畢業的 NUTN 大三或大四學生，我希望提供自己的系所、入學年度與目前修課進度，取得附有來源的畢業規劃清單，讓我能提早找出可能缺少的要求，並知道下一步該確認什麼。

## Week 3 的範圍

### 這次要做的事

- 固定一份可重現的畢業門檻 fixture，先代表某個系所與入學年度的規則。
- 定義 `POST /assistant/graduation-plan` 的 request 與 response 格式。
- 驗證必要欄位、資料型別與輸出 schema。
- 將使用者提供的進度，與 fixture 中的畢業要求進行初步比對。
- 為每個要求保留 `requirement_id`、判定狀態與來源欄位。
- 遇到資料不足、規則版本不存在或來源對不上的情況時，停止推測並要求查證。

### 這次先不做的事

- 不直接登入 iSTU、iOSA 或 Ecourse。
- 不儲存或處理學生帳號密碼。
- 不代替學生選課、送出申請或修改校務資料。
- 不把模型輸出當成正式畢業資格判定。
- 不同時支援所有系所與所有入學年度。
- 不把 ActReg 或校園活動推薦納入這個 baseline。
- 不在 Week 3 實作會自行決定工具與下一步的完整 Agent workflow。

## Baseline 選擇

### `fixture_backed_deterministic`

Week 3 先採用固定資料與規則式比對。輸入相同的情況下，baseline 應該產生相同結果，方便我們先檢查流程本身有沒有問題。

固定的 fixture 會包含：

- 畢業要求的 `requirement_id`
- 要求名稱與分類
- 比對所需的條件
- 適用的系所與入學年度
- `source_ref`、`source_version` 與來源狀態

本次先固定一組 synthetic fixture。它只用來讓 Week 3 的 request、response 與 grounding check 可以重跑，不能直接當成 NUTN 正式畢業規定。正式規定的來源與版本，仍要在後續蒐集並核對。

```json
{
  "requirement_set_id": "NUTN-CS-2023-GRADUATION-FIXTURE",
  "department": "資訊工程學系",
  "admission_year": 2023,
  "source_status": "synthetic_fixture",
  "source_version": "fixture-v0",
  "requirements": [
    {
      "requirement_id": "CS-CREDIT-TOTAL",
      "title": "畢業總學分",
      "category": "credit",
      "rule": {
        "minimum_total_credits": 120
      },
      "source_ref": "NUTN-CS-2023-GRADUATION-FIXTURE"
    },
    {
      "requirement_id": "CS-REQUIRED-COURSE-DATA-STRUCTURE",
      "title": "資料結構課程",
      "category": "required_course",
      "rule": {
        "course_name": "資料結構",
        "must_be_passed": true
      },
      "source_ref": "NUTN-CS-2023-GRADUATION-FIXTURE"
    }
  ]
}
```

這個選擇有點保守，但目前比較容易回答一個基本問題：如果不靠模型，系統能不能把規定與學生進度整理成可檢查的結果？如果連這一層都沒有固定下來，之後模型說得再流暢，也不容易知道它到底是理解了規定，還是只是產生了一段看起來合理的文字。

### LLM 在這一版的位置

本次 baseline 不要求真正的 LLM 呼叫。若課堂展示需要加入 LLM，先限制成單次呼叫，讓模型負責以下其中一項：

- 將使用者的自然語言整理成已定義的 request 欄位。
- 將已通過規則與來源檢查的結果，轉成學生比較容易理解的說明。

模型不能自行新增畢業要求，也不能把沒有來源的內容標記成已確認。自然語言欄位抽取與完整 Agent workflow 留到後續階段驗證。

## Input Protocol

Endpoint：

```http
POST /assistant/graduation-plan
Content-Type: application/json
```

Request 範例：

```json
{
  "department": "資訊工程學系",
  "admission_year": 2023,
  "grade_level": "junior",
  "completed_courses": [
    {
      "course_name": "資料結構",
      "credits": 3,
      "status": "passed"
    }
  ],
  "completed_credits": {
    "total": 72,
    "earned_required": 54,
    "earned_elective": 18
  },
  "question": "我想提早確認還缺哪些畢業門檻"
}
```

欄位定義：

| 欄位 | 型別 | 必填 | 說明 |
| --- | --- | --- | --- |
| `department` | string | 是 | 使用者的系所名稱 |
| `admission_year` | integer | 是 | 用來選擇適用的畢業門檻版本 |
| `grade_level` | enum | 是 | `junior` 或 `senior` |
| `completed_courses` | array | 否 | 使用者自行提供的已修課程摘要 |
| `completed_credits` | object | 否 | 使用者自行提供的學分摘要 |
| `question` | string | 否 | 使用者以自然語言描述的目標 |

`completed_courses` 與 `completed_credits` 都是使用者提供的資料，不代表系統已從校務系統查證。Week 3 先使用結構化欄位進行測試；自然語言的完整解析不放進這一版的必要路徑。

上面的 request 是三個 acceptance cases 共用的 canonical request。AC02 只移除 `admission_year`；AC03 保留同一份合法 request，改由 mock provider 回傳沒有根據的 requirement。這樣三個案例測試的是同一個畢業規劃情境，而不是三個不同功能。

## Output Protocol

成功回應的最小格式如下：

```json
{
  "can_fulfill": true,
  "planning_status": "partial",
  "requirement_status": [
    {
      "requirement_id": "CS-CREDIT-TOTAL",
      "title": "畢業總學分",
      "status": "to_verify",
      "reason": "目前資料是使用者自行輸入，尚未連接 iSTU 查證",
      "source_ref": "NUTN-CS-2023-GRADUATION-FIXTURE"
    }
  ],
  "next_steps": [
    "登入 iSTU 核對累計學分與課程狀態",
    "確認目前適用的畢業門檻版本"
  ],
  "sources": [
    {
      "source_ref": "NUTN-CS-2023-GRADUATION-FIXTURE",
      "title": "資工系畢業門檻測試資料",
      "source_version": "fixture-v0"
    }
  ],
  "needs_verification": true
}
```

欄位定義：

| 欄位 | 說明 |
| --- | --- |
| `can_fulfill` | 目前資料是否足以產生有根據的規劃結果，不代表正式符合畢業資格 |
| `planning_status` | 目前規劃狀態，例如 `complete`、`partial` 或 `insufficient_data` |
| `requirement_status` | 每個畢業要求的比對結果 |
| `status` | `confirmed`、`missing` 或 `to_verify` |
| `next_steps` | 使用者接下來可執行的查詢或確認動作 |
| `sources` | 回應中使用的資料來源、版本與識別碼 |
| `needs_verification` | 是否仍需要使用者到官方系統、文件或系辦查證 |

`can_fulfill: true` 只表示系統有足夠輸入產生規劃，不表示「可以畢業」。這個欄位如果沒有先定義清楚，很容易讓一個格式正確的 response 變成誤導學生的結論。

錯誤回應也固定成可測試的 JSON。`stop_layer` 是測試觀察欄位，用來確認 request validation 或 grounding validation 在哪一層停止；它不需要成為對外 response 的正式欄位。

```json
{
  "error": {
    "code": "INVALID_REQUEST",
    "field": "admission_year",
    "message": "admission_year is required"
  },
  "needs_verification": false
}
```

## Context Packet 與來源規則

每次產生結果時，baseline 只讀取會影響目前判斷的資料。至少需要保留以下 context metadata：

```json
{
  "scenario_id": "cs-junior-baseline-001",
  "requirement_set_id": "NUTN-CS-2023-GRADUATION-FIXTURE",
  "source_version": "fixture-v0",
  "source_status": "synthetic_fixture",
  "retrieved_at": null
}
```

目前 `source_status` 先標記為 `synthetic_fixture`，因為正式的系所規定與入學年度版本還沒有完成蒐集與核對。未來換成官方資料時，才填入實際來源版本與取得時間。

grounding 檢查至少要確認：

- response 中的 `requirement_id` 存在於目前的 requirement fixture。
- 每個 `source_ref` 都能對應到 context 中的來源。
- response 沒有新增 fixture 中不存在的畢業要求。
- 資料不足時，結果標記為 `to_verify` 或 `insufficient_data`。
- 系統不以自然語言的猜測補足學分、必修或入學年度規則。

Schema 通過只代表 JSON 長得對。內容能不能被來源支持，還要另外檢查。

## Acceptance Cases

### AC01：正常產生畢業規劃結果

```text
Given 使用者提供系所、入學年度、年級與部分修課進度
And 該系所與入學年度存在於目前的 requirement fixture
When 使用者呼叫 POST /assistant/graduation-plan
Then API 回傳 HTTP 200
And response 通過 JSON schema 驗證
And 每個 requirement_status 都包含 fixture 中存在的 requirement_id
And 每個判斷都標示 source_ref 或 needs_verification
And response 不宣稱使用者已正式符合畢業資格
```

停止位置：完成 schema 與 grounding 檢查後回傳規劃結果。

```json
{
  "case_id": "AC01",
  "request": {
    "department": "資訊工程學系",
    "admission_year": 2023,
    "grade_level": "junior",
    "completed_courses": [
      {
        "course_name": "資料結構",
        "credits": 3,
        "status": "passed"
      }
    ],
    "completed_credits": {
      "total": 72,
      "earned_required": 54,
      "earned_elective": 18
    },
    "question": "我想提早確認還缺哪些畢業門檻"
  },
  "expected": {
    "http_status": 200,
    "stop_layer": "grounding_validation_pass",
    "provider_called": false,
    "response": {
      "can_fulfill": true,
      "planning_status": "partial",
      "requirement_status": [
        {
          "requirement_id": "CS-CREDIT-TOTAL",
          "status": "to_verify",
          "source_ref": "NUTN-CS-2023-GRADUATION-FIXTURE"
        }
      ],
      "needs_verification": true
    }
  }
}
```

### AC02：缺少必要欄位

```text
Given 使用者沒有提供 admission_year
When 使用者呼叫 POST /assistant/graduation-plan
Then API 回傳 HTTP 422
And response 說明缺少 admission_year
And 不進入畢業要求比對流程
And 不呼叫 LLM provider 或其他外部資料服務
```

停止位置：request validation layer。

```json
{
  "case_id": "AC02",
  "request": {
    "department": "資訊工程學系",
    "grade_level": "junior",
    "completed_courses": [
      {
        "course_name": "資料結構",
        "credits": 3,
        "status": "passed"
      }
    ],
    "completed_credits": {
      "total": 72,
      "earned_required": 54,
      "earned_elective": 18
    },
    "question": "我想提早確認還缺哪些畢業門檻"
  },
  "expected": {
    "http_status": 422,
    "stop_layer": "request_validation",
    "provider_called": false,
    "fixture_lookup": false,
    "response": {
      "error": {
        "code": "INVALID_REQUEST",
        "field": "admission_year",
        "message": "admission_year is required"
      },
      "needs_verification": false
    }
  }
}
```

### AC03：response 結構正確，但內容沒有來源

```text
Given provider 回傳一個不存在於 fixture 的 requirement_id
And provider 回傳的 JSON 結構通過 schema 驗證
When 系統執行 grounding check
Then grounding check 判定失敗
And API 回傳 HTTP 502
And 不把該 requirement_id 當成正式畢業要求呈現給使用者
And response 標記 needs_verification=true
```

停止位置：grounding validation layer。

```json
{
  "case_id": "AC03",
  "request": {
    "department": "資訊工程學系",
    "admission_year": 2023,
    "grade_level": "junior",
    "completed_courses": [
      {
        "course_name": "資料結構",
        "credits": 3,
        "status": "passed"
      }
    ],
    "completed_credits": {
      "total": 72,
      "earned_required": 54,
      "earned_elective": 18
    },
    "question": "我想提早確認還缺哪些畢業門檻"
  },
  "provider_response": {
    "requirement_status": [
      {
        "requirement_id": "CS-UNKNOWN-999",
        "title": "不存在於目前 fixture 的畢業要求",
        "status": "confirmed",
        "source_ref": "UNKNOWN-SOURCE"
      }
    ]
  },
  "expected": {
    "http_status": 502,
    "stop_layer": "grounding_validation",
    "provider_called": true,
    "schema_validation": "pass",
    "grounding_validation": "fail",
    "response": {
      "error": {
        "code": "GROUNDING_FAILED",
        "message": "response contains unsupported requirement_id or source_ref"
      },
      "needs_verification": true
    }
  }
}
```

這個案例刻意保留「schema pass，但 truth pass 失敗」的狀況。它比單純測試 JSON 欄位有沒有拼錯，更接近這個題目真正需要防止的問題。

## Known Failure

目前 baseline 的已知失敗情境是：使用者只輸入課程名稱，沒有提供學分數或通過狀態。

例如：

```text
我好像修過資料結構，但不確定這門課算不算畢業門檻。
```

這時系統不能因為找到相同的課程名稱，就把該要求標記成 `confirmed`。合理的結果應該是：

- 將狀態標記為 `to_verify`。
- 說明目前缺少學分或通過狀態。
- 引導使用者到 iSTU 核對課程紀錄。
- 保留官方畢業門檻來源。

這個輸入資料不足的案例可以保留作為功能限制；另外，Week 3 需要一個能測試 grounding 失敗的 JSON failure case：

```json
{
  "case_id": "KNOWN-FAILURE-001",
  "description": "provider 回傳不屬於目前入學年度的畢業要求",
  "request": {
    "department": "資訊工程學系",
    "admission_year": 2023,
    "grade_level": "junior",
    "completed_courses": [],
    "completed_credits": {
      "total": 72,
      "earned_required": 54,
      "earned_elective": 18
    },
    "question": "我想提早確認還缺哪些畢業門檻"
  },
  "fixture": {
    "requirement_set_id": "NUTN-CS-2023-GRADUATION-FIXTURE"
  },
  "provider_response": {
    "requirement_status": [
      {
        "requirement_id": "CS-2024-CREDIT-TOTAL",
        "source_ref": "NUTN-CS-2024-GRADUATION-FIXTURE",
        "status": "confirmed"
      }
    ]
  },
  "expected": {
    "http_status": 502,
    "stop_layer": "grounding_validation",
    "reason": "provider response does not match requested requirement_set_id"
  }
}
```

如果實作後仍然直接回傳「已完成」，就算是這個 baseline 已經抓到的一個可重現錯誤。這個錯誤不需要先靠更大的模型解決，先把輸入條件與停止規則寫清楚比較重要。

## 目前證據狀態

| 項目 | 狀態 | 備註 |
| --- | --- | --- |
| Problem、Target User、User Story | 已完成 | 已記錄於 README.md |
| Week 3 input protocol | 草稿 | 本文件已定義欄位與範例 |
| Week 3 output protocol | 草稿 | 尚未由程式產生實際 response |
| requirement fixture | 已在文件定義，尚未程式化 | 目前是 synthetic fixture，尚未核對正式規章 |
| JSON schema validation | 尚未實測 | 預計與 API baseline 一起驗證 |
| AC01–AC03 | 已附 JSON 預期，尚未實測 | 尚未附上 command 與實際輸出 |
| 官方規定來源 | 尚未完成核對 | 目前不得把 synthetic fixture 當成正式規章 |
| Known Failure | 已定義 | 需要在實作時加入測試 |

目前標記為「草稿」或「尚未實測」的項目，不代表功能已經完成。等有實際 command、input、output 與錯誤結果後，再把證據補進來。

## Handoff

Week 3 先確認規格與錯誤邊界。下一階段可以沿著這幾個方向繼續：

- 將 synthetic fixture 替換成已核對的官方畢業門檻資料。
- 補上來源 URL、文件版本與取得時間。
- 驗證不同入學年度是否真的會導向不同的要求。
- 再評估 LLM 是否適合處理自然語言欄位整理或結果說明。
- 如果需要跨來源查詢，再設計有限的 retrieval 或 workflow。
- 等資料來源、驗證與錯誤處理穩定後，再討論 Agent 是否需要自行決定下一個工具或查詢步驟。

這個 baseline 最後要留下的不是一段看起來很完整的回答，而是一條可以重跑、可以指出哪裡停止、也可以知道哪個結論還沒有證據的流程。
