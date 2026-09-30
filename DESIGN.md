---
name: NUTN 修課規劃
description: 清楚呈現課程資訊、學生選擇與回答依據的應用程式介面
colors:
  primary: "#4f5ed8"
  primary-hover: "#3b49bb"
  primary-soft: "#edf0ff"
  background: "#f7f8fc"
  surface: "#ffffff"
  text: "#202737"
  text-secondary: "#697386"
  border: "#e4e8f0"
  success: "#217657"
  success-soft: "#edf8f2"
  warning: "#996020"
  warning-soft: "#fff6e8"
typography:
  body:
    fontFamily: "Segoe UI, Microsoft JhengHei, Noto Sans TC, sans-serif"
    fontSize: "15px"
    lineHeight: 1.65
  headline:
    fontFamily: "Segoe UI, Microsoft JhengHei, Noto Sans TC, sans-serif"
    fontSize: "26px"
    fontWeight: 750
  data:
    fontFamily: "Cascadia Code, Consolas, monospace"
rounded:
  sm: "8px"
  md: "14px"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.surface}"
    rounded: "{rounded.sm}"
    padding: "8px 12px"
---

# Design System: NUTN 修課規劃

## Overview

介面服務學生的修課決策，以穩定導覽、可掃讀資訊與直接可用的問答為核心。整體採淺色背景、白色工作區和節制的靛藍色操作提示。設計模式為 Operate；設計方向紀錄為 `c0dbe21e`，本次直接以程式建立可操作介面。

## Colors

靛藍用於主要操作、目前分頁與問答識別。綠色表示有證據支持的回答，琥珀色表示缺證據或失敗。次要資訊使用灰藍字色，內容區域由細邊框分隔。

## Typography

使用同一套繁體中文無襯線字體呈現標題、操作與說明。主標題為 26px，手機為 23px；一般說明為 13–15px，輔助標示為 12px。等寬字體只用於檢索分數與技術資料。

## Layout

桌面導覽寬度為 244px，內容最大寬度為 1240px。課程探索以 280px 課程欄搭配彈性的問答欄；低於 960px 收合側欄，低於 680px 使用單欄。手機內容順序為課程概要、問答、先備知識與評量。RAG 明細獨立於問答下方，透過原生 details 展開。

## Elevation & Depth

主要區域以背景色與 1px 邊框形成層級，不使用陰影。手機側欄展開時使用背景遮罩。

## Shapes

操作與輸入使用小圓角；課程卡、問答區與開發中框使用中圓角。SVG 圖示維持一致線寬。課程識別圖以圖學幾何線條呈現。

## Components

導覽的目前分頁以淡色底、靛藍文字與 aria-current 標示。未完成分頁顯示開發中框、功能說明與返回課程探索的連結。問答需有空白、載入、成功與失敗狀態；回答引用可直接開啟來源。載入時停用送出與模式切換，使用骨架提示。手機側欄提供 Escape 關閉、焦點管理與背景 inert。

## Do's and Don'ts

- 新功能沿用同一導覽與標題結構。
- 未實作能力保持明確的開發中狀態。
- 官方事實附來源及適用學期。
- 讓檢索明細由使用者主動展開。
- 不顯示虛構的學生身分、已修學分或畢業完成率。
