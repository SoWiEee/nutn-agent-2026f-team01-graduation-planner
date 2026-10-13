# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

本機／課堂展示優先；前端遷移至 Vue 3／TypeScript／Pinia／Vite+，後端目前仍由 Python 標準函式庫提供同源 API，後續再依遷移計畫切換 FastAPI／uv。

## Users

主要是想提早了解資工系課程、規劃未來修課的大二下至大四學生。本週的使用情境是用多門固定課綱檢查課程比較與 RAG 回答是否有證據。

## Product Purpose

讓學生對課程內容及可預期的成果形成較具體的認識；本切片同時讓課堂審查者看見檢索、覆蓋與拒答過程。

## Operating Context

目前載入 NUTN 資工系 115-1 的四份官方課綱人工摘要片段，課程探索先以多門課比較為主要入口。

## Capabilities and Constraints

- 網站以總覽、畢業進度、修課計畫、課程探索、方向探索五個分頁呈現，另有資料來源入口。課程探索與單門課草稿保存已串接 API；總覽提供導引，畢業進度與方向探索提供本次開啟期間的輸入預覽，沒有畢業計算或方向推薦。來源頁顯示公開課綱、112 規則核對狀態、代碼對照缺口與私人匯入筆數摘要。

- BM25 與 TF-IDF 詞彙餘弦相似度經 RRF 融合；沒有 embedding 或語意 reranker。
- 只有必要面向有證據時才回答；Gemini 為可選生成模式，金鑰不得送到瀏覽器。
- 不判定畢業資格、不保證未來開課。可用本機命令匯入使用者提供的最小修課紀錄，私人資料與公開資料分開存放，不送入 Gemini 或工具軌跡；尚無 iSTU 自動登入或直接擷取功能。

## Evidence on Hand

`data/corpus.json`、`data/source_registry.json`、`eval/fixed_queries.json` 與 Week 4 驗收腳本。課程範圍仍是固定的 115-1 資工系官方課綱摘要。

## Product Principles

- 使用者指定 SaaS 工作區布局：淺色為灰白，深色維持炭灰；平面側欄、頂列、清楚的狀態與表單。全站使用 LINE Seed TW＋Geist，移除華康手札體。使用者介面參考 layout.pdf 的分頁結構，開發展示另有工作台。

- 答案與來源同時出現。
- 找不到證據時說明缺口，不用推測補齊。
- 檢索分數要有正確名稱與可追溯片段。
