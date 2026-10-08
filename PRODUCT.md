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

- 網站以完整修課規劃產品的導覽架構呈現。課程探索與修課計畫可操作；總覽、畢業進度、方向探索與資料來源先提供明確的開發中頁面。

- BM25 與 TF-IDF 詞彙餘弦相似度經 RRF 融合；沒有 embedding 或語意 reranker。
- 只有必要面向有證據時才回答；Gemini 為可選生成模式，金鑰不得送到瀏覽器。
- 不判定畢業資格、不讀取個人修課資料、不保證未來開課。

## Evidence on Hand

`data/corpus.json`、`data/source_registry.json`、`eval/fixed_queries.json` 與 Week 4 驗收腳本。課程範圍仍是固定的 115-1 資工系官方課綱摘要。

## Product Principles

- 介面以可直接操作的課程探索為主，減少展示性區塊。側欄採簡潔票券卡片與小圖示，裝飾保持克制；淺色採暖紙與暖褐線條，深色採暖灰炭黑與暖金。內文字體維持 LINE Seed TW＋Geist。

- 答案與來源同時出現。
- 找不到證據時說明缺口，不用推測補齊。
- 檢索分數要有正確名稱與可追溯片段。
