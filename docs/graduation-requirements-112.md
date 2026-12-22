# 國立臺南大學資工系 112 學年度入學：畢業要求資料核對

核對日：2026-10-09（Asia/Taipei）。對象是日間學士班、112 學年度入學學生。這是規劃用的來源整理，不是個人畢業資格審查。結構化資料見 [`graduation_rules_112.json`](../data/planning/graduation_rules_112.json)，整體標記為 `partial_verified`。

## 來源與適用版本

| 來源 | 本次用途與定位 |
| --- | --- |
| [教務處「112年度入學學生適用課程表」資工系 PDF](https://academic.nutn.edu.tw/gac220/document/course/112_%E8%AA%B2%E7%A8%8B%E8%A1%A8/112%E8%B3%87%E5%B7%A5.pdf) | 第 1 頁分類與課程規劃說明、第 2–3 頁專業必修表；明列 112 入學適用。教務處[課程表索引](https://academic.nutn.edu.tw/gac220/Course.html)提醒系所後續修改應以系所公告為主。PDF 本身未標修訂日。 |
| [通識中心「112學年度通識課程架構暨選課注意事項」](https://genedu.nutn.edu.tw/download/lessonFile_20231120095231.pdf) | 112 新生通識必修、領域選修及通識學習護照；通識中心[歷年課程架構索引](https://genedu.nutn.edu.tw/lesson2.html)將其列在 112 入學項下。 |
| [國立臺南大學學則](https://academic.nutn.edu.tw/upload/cht/158/3781_file_1.pdf) | 第 15、44、48 條；目前教務處[共同法規索引](https://academic.nutn.edu.tw/index.php?id=3764&index=3&lang=cht&option=module&task=showlist)所列版本，最後列有 115 年 6 月 25 日教育部備查。此現行版本已刪除服務學習畢業門檻。 |
| [英語文能力檢定標準實施辦法](https://student.nutn.edu.tw/freshInfo/freshFiles/%E5%9C%8B%E7%AB%8B%E8%87%BA%E5%8D%97%E5%A4%A7%E5%AD%B8%E8%8B%B1%E8%AA%9E%E6%96%87%E8%83%BD%E5%8A%9B%E6%AA%A2%E5%AE%9A%E6%A8%99%E6%BA%96%E5%AF%A6%E6%96%BD%E8%BE%A6%E6%B3%95.pdf) | 113 年 4 月 10 日修正；第 2–3、6–8 條說明學士班適用、檢核、替代及免適用。 |
| [學生通識護照實施要點](https://genedu.nutn.edu.tw/download/lawFile_20250325103039.pdf) | 113 年 10 月 16 日修正；第 2–4 點規範日間部學生通識活動場次及認證。[通識中心法規索引](https://genedu.nutn.edu.tw/law1.html)標示修訂日期。 |
| [學術倫理教育課程實施要點](https://academic.nutn.edu.tw/upload/cht/158/3789_file_1.pdf) | 108 年 11 月 6 日修正；第 2–4 條涵蓋 112 入學學士班及線上測驗。 |

## 已能直接記錄的規則

- 資工系最低畢業學分為 **132**。112 課表分為通識 28、院核心必修 4、系專業必修 70、系專業選修 10、自由選修至少 20；合計 132。自由選修可選本系、外系、外校專業課程，該表明示通識課程不認列為自由選修。這是分類門檻，不能用「總學分達 132」單獨替代。[資工系 112 課表，第 1 頁](https://academic.nutn.edu.tw/gac220/document/course/112_%E8%AA%B2%E7%A8%8B%E8%A1%A8/112%E8%B3%87%E5%B7%A5.pdf)
- 通識 28 分為校核心 10（中文閱讀與書寫 4、英文 4、體育 2）及領域選修 18。領域選修須從五大領域至少修三個領域；體育的 2 學分已在校核心內，不能再額外加算一次。[通識中心 112 課表，課程表及選課注意事項](https://genedu.nutn.edu.tw/download/lessonFile_20231120095231.pdf)
- 院核心必修是科技法律 2 學分及運算思維與程式設計 2 學分。系專業必修表列 27 門、合計 70 學分；各科代碼、英文名稱與學分已逐門收錄於 JSON，依課表第 2–3 頁順序核對。授課學期（大一上到大四上）也逐門收錄在 JSON 的 `term`，試排時必修固定排在該學期，已錯過的補在之後最早的同一個上或下學期，(二) 一定晚於 (一)。授課學期欄是規劃，不能當成 115-1 或未來學期實際開課證據。原始 PDF 網址在 2026-12-22 回應 404，內容依先前保存的副本核對。[資工系 112 課表，第 1–3 頁](https://academic.nutn.edu.tw/gac220/document/course/112_%E8%AA%B2%E7%A8%8B%E8%A1%A8/112%E8%B3%87%E5%B7%A5.pdf)
- 系上領域學程有應用資訊、智慧計算、雲端網路三種；每一學程通過規劃課程三門可取得證書，資工系學生至少取得兩個學程證書始可畢業。課表的短句是「至少需取得兩個以上領域學程證書」。[資工系 112 課表，第 1 頁課程規劃說明三](https://academic.nutn.edu.tw/gac220/document/course/112_%E8%AA%B2%E7%A8%8B%E8%A1%A8/112%E8%B3%87%E5%B7%A5.pdf)
- 112 入學日間部學生須在學習護照系統認證至少 **12 場**通識教育活動；校外活動最多登錄兩場，已採為通識選修學分的博雅教育講座不可再計入護照場次。[通識護照要點，第 2–4 點](https://genedu.nutn.edu.tw/download/lawFile_20250325103039.pdf)
- 學則第 44 條還要求各學期操行及格，並通過英語文、通識護照、學術倫理檢核；第 48 條把畢業資格交由系所初審、教務處複審。[現行學則，第 44、48 條](https://academic.nutn.edu.tw/upload/cht/158/3781_file_1.pdf) 英語辦法的學士班標準有多種替代，例如 TOEIC 550、IELTS 4.0 或 CSEPT 180，且檢定有效時間、部分學生免適用、英語加強班替代及系所可訂更嚴標準均須一併考慮；JSON 因此不把單一分數當成通用門檻。[英語辦法，第 2–3、6–8 條](https://student.nutn.edu.tw/freshInfo/freshFiles/%E5%9C%8B%E7%AB%8B%E8%87%BA%E5%8D%97%E5%A4%A7%E5%AD%B8%E8%8B%B1%E8%AA%9E%E6%96%87%E8%83%BD%E5%8A%9B%E6%AA%A2%E5%AE%9A%E6%A8%99%E6%BA%96%E5%AF%A6%E6%96%BD%E8%BE%A6%E6%B3%95.pdf)
- 學術倫理課程適用 107 學年度起入學學士班。通過線上課程總測驗才能領取畢業證書；已修過並出具證明者可免修。[學術倫理要點，第 2–4 條](https://academic.nutn.edu.tw/upload/cht/158/3789_file_1.pdf) 現行學則第 44 條未列服務學習為畢業門檻，[學務處修正公告](https://osa.nutn.edu.tw/index.php?group=sa1&lang=cht&temp=info3)亦確認取消。[現行學則，第 44 條](https://academic.nutn.edu.tw/upload/cht/158/3781_file_1.pdf)

## 尚待系所或個案確認

- 教務處索引要求後續系所修改以系所公告為主。系所的 [112 中文課程地圖](https://csie.nutn.edu.tw/cht/course/undergraduateInstitute/file_subjectMap/112.pdf)與[112 英文課程地圖](https://csie.nutn.edu.tw/eng/course/undergraduateInstitute/file_subjectMap/112.pdf)在搜尋可見版本中列出的各學程選課數及名單不一致；核對前，JSON 將 `eligible_courses` 留為 `null`。不能據此把某門課自動算入領域學程。
- 轉學、抵免、課名或代碼變動、重修、替代課程、雙主修，以及特定身分的英語檢核差異，都需依校方審核；現有資料未驗證個人例外。通識中心 112 文件在本次直接開啟時出現 502，已由其官方搜尋索引交叉核對核心數字，但個別課程採計仍待查。這也是整體狀態維持 `partial_verified` 的原因。[教務處課程表索引](https://academic.nutn.edu.tw/gac220/Course.html)、[通識中心歷年架構索引](https://genedu.nutn.edu.tw/lesson2.html)
- 這份規則沒有學生已修成績或認證紀錄，也沒有歷史開課或未來開課證據。正式畢業認定仍依系所及教務處複審。[現行學則，第 48 條](https://academic.nutn.edu.tw/upload/cht/158/3781_file_1.pdf)
