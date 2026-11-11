import fs from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { spawnSync } from "node:child_process";

const root = path.resolve(import.meta.dirname, "..");
const skillBase = path.join(process.env.USERPROFILE, ".codex/plugins/cache/openai-primary-runtime/presentations");
const skillVersion = (await fs.readdir(skillBase)).sort().at(-1);
const skill = path.join(skillBase, skillVersion, "skills/presentations");
const modules = process.env.RUNTIME_NODE_MODULES;
if (!modules) throw new Error("Set RUNTIME_NODE_MODULES to the bundled Node.js packages path");
const { Presentation, PresentationFile } = await import(pathToFileURL(path.join(modules, "@oai/artifact-tool/dist/artifact_tool.mjs")).href);
const { finalizePresentation } = await import(pathToFileURL(path.join(skill, "container_tools/artifact_tool_utils.mjs")).href);

const out = path.join(root, "docs");
const work = path.join(root, "tmp/midterm/deck");
await fs.mkdir(work, { recursive: true });
await fs.mkdir(out, { recursive: true });
const pptxPath = path.join(out, "midterm-report.pptx");
const pdfPath = path.join(out, "midterm-report.pdf");
const C = { green: "#cfe8d1", darkGreen: "#5c8570", text: "#4f5554", muted: "#777e7a", white: "#ffffff", cream: "#f5f8f4", orange: "#e7b98d", red: "#bc766b" };
const deck = Presentation.create({ slideSize: { width: 960, height: 540 } });
let page = 0;

function box(slide, x, y, w, h, fill = "none", stroke = "none", strokeWidth = 0) {
  return slide.shapes.add({ geometry: "rect", position: { left: x, top: y, width: w, height: h }, fill,
    line: { style: "solid", fill: stroke, width: strokeWidth } });
}
function txt(slide, value, x, y, w, h, size = 22, opts = {}) {
  const s = slide.shapes.add({ geometry: "textbox", position: { left: x, top: y, width: w, height: h }, fill: "none",
    line: { style: "solid", fill: "none", width: 0 } });
  s.text = value;
  s.text.style = { typeface: opts.english ? "Arial" : "Microsoft JhengHei", fontSize: size,
    bold: opts.bold ?? false, color: opts.color ?? C.text, alignment: opts.align ?? "left",
    verticalAlignment: opts.valign ?? "middle", autoFit: "shrinkText", wrap: "square", insets: 0,
    lineSpacing: opts.lineSpacing ?? 1.05 };
  return s;
}
function rule(slide, x, y, w, color = C.green, h = 2) { box(slide, x, y, w, h, color); }
function base(title, note = "") {
  const s = deck.slides.add(); page++;
  s.background.fill = C.green;
  box(s, 16, 16, 928, 508, C.white);
  rule(s, 46, 32, 276); rule(s, 640, 32, 272);
  txt(s, "✦", 462, 17, 38, 29, 21, { color: C.green, align: "center" });
  rule(s, 46, 505, 265); rule(s, 649, 505, 264);
  txt(s, String(page), 450, 499, 60, 19, 12, { color: C.muted, align: "center", english: true });
  if (title) txt(s, title, 52, 51, 850, 52, 30, { bold: true, english: /^[\x00-\x7f]+$/.test(title) });
  if (note) s.speakerNotes.text = note;
  return s;
}
function lines(slide, items, x = 65, y = 132, width = 828, gap = 67, size = 22) {
  items.forEach((item, i) => { txt(slide, "•", x, y + i * gap, 20, 45, size, { color: C.darkGreen }); txt(slide, item, x + 28, y + i * gap, width - 28, 48, size); });
}
function step(slide, n, heading, body, x, y, w = 240) {
  txt(slide, String(n).padStart(2, "0"), x, y, 56, 47, 30, { color: C.darkGreen, bold: true, english: true });
  txt(slide, heading, x, y + 53, w, 38, 22, { bold: true });
  txt(slide, body, x, y + 96, w, 115, 17, { color: C.muted, valign: "top" });
}
function note(slide, value) { txt(slide, value, 56, 461, 848, 33, 14, { color: C.muted }); }
async function pic(slide, relativePath, x, y, w, h) {
  const file = path.join(root, relativePath);
  const bytes = await fs.readFile(file);
  slide.images.add({ blob: bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength),
    contentType: "image/png", alt: path.basename(file), fit: "contain",
    position: { left: x, top: y, width: w, height: h } });
}

// The PDF source establishes the pale border, gray text, English headings and Chinese body.
{
  const s = base("");
  txt(s, "Graduation Planner", 85, 151, 790, 70, 52, { english: true, bold: true, align: "center" });
  rule(s, 175, 232, 610);
  txt(s, "以 Agent 協助學生規劃修課與理解畢業要求", 135, 250, 690, 48, 25, { color: C.darkGreen, align: "center" });
  txt(s, "S11259041 葉芢杰     S11259043 鄭珽升", 180, 374, 600, 39, 21, { align: "center" });
  txt(s, "期中報告  ·  2026.11.04", 310, 421, 340, 30, 17, { color: C.muted, align: "center" });
}
{
  const s = base("Problem", "Source: docs/example_slide.pdf, pages 4–5; docs/architecture.md.");
  txt(s, "「想修計算機圖學，還缺哪些畢業要求？下一學期先排什麼？」", 88, 145, 784, 99, 29, { align: "center", bold: true });
  rule(s, 203, 275, 554);
  txt(s, "課綱、歷史開課、個人修課紀錄與畢業規則分散，學生必須自己核對。", 113, 304, 734, 84, 23, { color: C.darkGreen, align: "center" });
}
{
  const s = base("Goal & Scope", "Source: docs/architecture.md; docs/data-readiness.md.");
  lines(s, ["整合課程理解、部分畢業要求對照與候選修課規劃。", "回答要回到公開課綱；缺乏證據時明確說明缺口。", "目前為本機原型，不執行正式選課或畢業資格認定。"], 80, 137, 795, 92, 23);
}
{
  const s = base("Where the Agent Helps", "Source: docs/architecture.md; artifacts/agent-improvements-live.json.");
  txt(s, "確定性程式", 90, 136, 320, 42, 25, { bold: true, color: C.darkGreen });
  txt(s, "Agent / Gemini", 550, 136, 320, 42, 25, { bold: true, color: C.darkGreen });
  rule(s, 90, 190, 330); rule(s, 550, 190, 330);
  txt(s, "學分加總與規則比對\n課程比較與歷史整理\n輸入檢查、權限、寫入", 90, 210, 335, 185, 22, { valign: "top", lineSpacing: 1.33 });
  txt(s, "從自然語句整理問題\n依課綱組織回答與引用\n提出偏好或工具呼叫提案", 550, 210, 335, 185, 22, { valign: "top", lineSpacing: 1.33 });
  note(s, "模型可以提出建議；實際讀寫與結果判定仍由 Host 負責。");
}
{
  const s = base("System Architecture", "Source: docs/architecture.md, current architecture section.");
  const cols = [75, 350, 640];
  ["學生 / Vue 介面", "FastAPI / Host", "資料與服務"].forEach((v,i)=>txt(s,v,cols[i],135,245,45,23,{bold:true,color:C.darkGreen,align:"center"}));
  cols.forEach(x=>rule(s,x,186,245));
  txt(s, "課程問答\n進度與候選計畫\n確認偏好或草稿", 92, 212, 215, 170, 21, { align: "center", valign: "top", lineSpacing: 1.27 });
  txt(s, "Routing / RAG\nToolHost 與驗證\n本機規劃邏輯", 365, 212, 215, 170, 21, { align: "center", valign: "top", lineSpacing: 1.27 });
  txt(s, "公開課綱與規則\n本機私人檔案\n可選 Gemini", 654, 212, 215, 170, 21, { align: "center", valign: "top", lineSpacing: 1.27 });
  txt(s, "→", 316, 257, 40, 40, 32, { color: C.darkGreen, align: "center" });
  txt(s, "→", 601, 257, 40, 40, 32, { color: C.darkGreen, align: "center" });
  note(s, "修課紀錄只保留在本機；Gemini 僅在明確選用的公開課綱流程中使用。");
}
{
  const s = base("Rules & Data", "Source: docs/architecture.md; docs/data-readiness.md; docs/graduation-requirements-112.md.");
  step(s, 1, "公開資料", "115-1 課程資訊 23 門；112-1 至 115-1 歷史開課 219 列。", 77, 139, 240);
  step(s, 2, "112 入學規則", "已建立部分可核對規則，未涵蓋所有學程、通識與例外採計。", 364, 139, 240);
  step(s, 3, "私人資料", "標準化修課紀錄保存在本機，不送 Gemini。缺少通過狀態不計入已通過學分。", 650, 139, 240);
  note(s, "精確課名與學分對照可輔助規劃，但不等同校方正式採認。");
}
{
  const s = base("RAG & Citation", "Source: docs/architecture.md; docs/diagrams/rag-concept.html; artifacts/agent-improvements-live.json.");
  const items = [["提問", "選定課程與問題"], ["檢索", "找課綱片段；必要時擴充一次"], ["證據 Gate", "必要面向不足就停止"], ["回答驗證", "檢查事實、引用與數字"]];
  items.forEach(([h,b],i)=>{const x=55+i*226; txt(s,String(i+1).padStart(2,"0"),x,158,54,48,29,{color:C.darkGreen,bold:true,english:true}); rule(s,x,217,188); txt(s,h,x,238,188,41,22,{bold:true}); txt(s,b,x,287,188,93,18,{valign:"top"});});
  note(s, "真實 Gemini 問答可得到受來源支持的答案；口語題缺「作品形式」證據時回覆 insufficient_evidence。");
}
{
  const s = base("Model-Selected Tool Loop", "Source: artifacts/midterm-live-write-fix-2026-10-31.json, model_selected_read case. Real ADC / Gemini SDK, application commit 62ce0a9.");
  const stages = [["Gemini 提案", "read_course_data"], ["Host 檢查", "名稱與參數"], ["ToolHost 讀取", "公開課綱"], ["回傳結果", "functionResponse"], ["Gemini 續答", "附來源資訊"]];
  stages.forEach(([heading, body],i)=>{ const x=43+i*182; txt(s,String(i+1),x,166,154,39,30,{color:C.darkGreen,english:true,bold:true,align:"center"}); rule(s,x+8,214,138); txt(s,heading,x,238,155,40,19,{align:"center"}); txt(s,body,x,284,155,53,16,{align:"center",english:i===0||i===3}); if(i<4) txt(s,"→",x+150,258,31,40,26,{color:C.darkGreen,align:"center"}); });
  note(s, "新版同版實測：讀取流程 LIVE_PASS。一般 UI 問答由 Host 選擇唯讀工具，觸發方式不同。");
}
{
  const s = base("Tool Boundary", "Source: docs/architecture.md; artifacts/midterm-live-2026-10-31.json.");
  txt(s, "read_course_data", 83, 148, 350, 44, 25, { english:true,bold:true,color:C.darkGreen });
  txt(s, "唯讀公開課綱；模型提案通過 Host 檢查後執行。", 83, 210, 345, 115, 20, { valign:"top" });
  txt(s, "save_plan_draft", 526, 148, 350, 44, 25, { english:true,bold:true,color:C.darkGreen });
  txt(s, "寫入本機草稿；須明確確認，request_id 用於防重送。", 526, 210, 350, 115, 20, { valign:"top" });
  rule(s, 475, 139, 2, C.green, 225);
  note(s, "合成驗收：未確認寫入由 Host 阻擋；重送檢查為確定性 Host 驗證，非 live 模型重試。");
}
{
  const s = base("Routing & Planning", "Source: docs/architecture.md; docs/week06-frameworks-orchestration.md; docs/planning-workflow.md.");
  lines(s, ["本機 Routing 將請求送往問答、比較、探索或規劃流程。", "問答入口可選 Manual 或 LangGraph，兩者共用檢索和驗證。", "多學期候選顯示通過或未知；不自動保存，也不預測未來開課。"], 76, 137, 820, 91, 22);
}
{
  const s = base("Agent Memory", "Source: docs/week08-agent-memory.md; artifacts/agent-improvements-live.json.");
  txt(s, "提出偏好變更", 84, 142, 231, 44, 23, { bold:true,color:C.darkGreen,align:"center" });
  txt(s, "使用者審核", 365, 142, 231, 44, 23, { bold:true,color:C.darkGreen,align:"center" });
  txt(s, "本機保存 / 撤回", 646, 142, 231, 44, 23, { bold:true,color:C.darkGreen,align:"center" });
  rule(s, 92, 205, 773);
  txt(s, "新增、修改與部分撤回有合成 Live 驗證。拒絕提案不寫入；新工作階段不沿用舊指涉。", 92, 235, 775, 142, 24, { align:"center" });
  note(s, "這是偏好記憶，不是完整個人資料長期保存政策。");
}
{
  const s = base("Student Workflow", "Sources: artifacts/midterm-student-flow-2026-10-31.json; assets/midterm/04-light-comparison.png; assets/midterm/05-light-plan-saved.png. Final UI run on a clean local temporary server. No student record was imported.");
  await pic(s, "assets/midterm/04-light-comparison.png", 53, 125, 411, 262);
  await pic(s, "assets/midterm/05-light-plan-saved.png", 496, 125, 411, 262);
  txt(s, "計算機圖學與資料探勘課綱比較", 53, 396, 411, 51, 17, {align:"center",color:C.darkGreen});
  txt(s, "人工調整候選課表後保存本機計畫", 496, 396, 411, 51, 17, {align:"center",color:C.darkGreen});
}
{
  const s = base("Live Evidence", "Source: artifacts/midterm-live-write-fix-2026-10-31.json. Same commit 62ce0a9; public course and disposable synthetic draft only.");
  txt(s, "同版 62ce0a9 · 2026-10-31", 67, 128, 824, 40, 22, { color:C.darkGreen,bold:true });
  lines(s, ["模型選擇讀取與寫入工具迴圈：真實 ADC / Gemini，皆 LIVE_PASS。", "寫入後查相同 request_id，模型續答一次；沒有第二次寫入。", "HTTP LangGraph 課程問答 LIVE_PASS；由 Host 選擇唯讀工具。"], 68, 186, 835, 73, 20);
  note(s, "本輪共 7 次真實 SDK 呼叫；寫入使用合成草稿與測試程式明確確認，不代表瀏覽器寫入核准。");
}
{
  const s = base("Browser Evidence", "Sources: artifacts/midterm-student-flow-2026-10-31.json; assets/midterm/03-light-course-answer.png; assets/midterm/06-light-plan-reloaded.png. Final UI run on clean temporary local server; no student record imported.");
  await pic(s, "assets/midterm/03-light-course-answer.png", 53, 125, 411, 262);
  await pic(s, "assets/midterm/06-light-plan-reloaded.png", 496, 125, 411, 262);
  txt(s, "真實 Gemini 課程回答與公開課綱引用", 53, 396, 411, 51, 17, {align:"center",color:C.darkGreen});
  txt(s, "本機計畫重載，仍顯示已保存第 1 版", 496, 396, 411, 51, 17, {align:"center",color:C.darkGreen});
}
{
  const s = base("Write Loop: Failure and Fix", "Sources: artifacts/midterm-live-2026-10-31.json (historical feb6475 LIVE_FAIL); artifacts/midterm-live-write-fix-2026-10-31.json (62ce0a9 LIVE_PASS); nutn_agent/agent.py at 62ce0a9.");
  txt(s, "先前 · feb6475", 72, 137, 374, 42, 23, { bold:true,color:C.red });
  txt(s, "修正後 · 62ce0a9", 518, 137, 374, 42, 23, { bold:true,color:C.darkGreen });
  rule(s, 72, 191, 374, C.orange); rule(s, 518, 191, 374);
  txt(s, "草稿已保存且回傳 functionResponse，模型後續文字卻為空。驗收標記 LIVE_FAIL。", 72, 216, 374, 151, 20, { valign:"top" });
  txt(s, "只允許一次同 request_id 的狀態查詢，再續答。新版真實寫入迴圈 LIVE_PASS，沒有第二次寫入。", 518, 216, 374, 151, 20, { valign:"top" });
  note(s, "若模型仍無終結回答或供應商失敗，Host 可核實保存狀態，但模型續答仍標 LIVE_FAIL。");
}
{
  const s = base("What Works Now", "Source: docs/architecture.md; artifacts/midterm-live-write-fix-2026-10-31.json; parent same-commit UI verification and backend/frontend test summary.");
  step(s, 1, "已實作並驗證", "課綱問答與比較；候選計畫保存再重載；模型讀寫工具迴圈。", 66, 136, 260);
  step(s, 2, "仍有範圍限制", "此輪未匯入修課紀錄，總覽不能推斷個人剩餘學分；一般篩選器 A/B 未完成。", 356, 136, 260);
  step(s, 3, "未提供 / 不宣稱", "完整畢業審查、正式選課、多人帳號與校務系統自動登入。", 647, 136, 260);
  note(s, "當前同版自動檢查：後端 166、前端 40，皆通過；建置通過。");
}
{
  const s = base("Team Contribution", "Source: team confirmation supplied for this midterm update.");
  txt(s, "S11259041  葉芢杰", 96, 152, 750, 50, 28, { bold:true });
  txt(s, "列為共同組員；目前未提供可核對的個別完成項目。", 96, 207, 740, 55, 21, { color:C.muted });
  txt(s, "S11259043  鄭珽升", 96, 297, 750, 50, 28, { bold:true });
  txt(s, "目前版本的開發、整合與測試。", 96, 352, 740, 55, 21, { color:C.muted });
}
{
  const s = base("Next & Demo", "Sources: docs/next-weeks-backlog.md; artifacts/midterm-student-flow-2026-10-31.json; artifacts/midterm-live-write-fix-2026-10-31.json; assets/midterm/student-flow-light-2026-10-31.mp4. The 58-second silent backup video is an edited replay of step screenshots with held frames, not a continuous OS recording or latency benchmark.");
  txt(s, "接下來", 68, 135, 380, 42, 24, { bold:true,color:C.darkGreen });
  txt(s, "補齊真實學生任務評估與一般篩選器比較；持續核對先修、規則與未來開課資料。", 68, 192, 817, 111, 24, { valign:"top" });
  rule(s, 68, 326, 810);
  txt(s, "Live demo 4 min", 68, 347, 330, 44, 26, { english:true,bold:true,color:C.darkGreen });
  txt(s, "課綱問答與引用 → 課程比較 → 候選計畫保存重載 → CLI 讀寫 trace", 68, 403, 815, 45, 21);
  note(s, "備援：58 秒淺色操作回放（逐步截圖）");
}
{
  const s = base("Q&A");
  txt(s, "謝謝聆聽", 240, 177, 480, 86, 43, { align:"center",bold:true,color:C.darkGreen });
  txt(s, "Graduation Planner", 295, 294, 370, 41, 24, { align:"center",english:true });
}

for (let i = 0; i < deck.slides.items.length; i++) {
  const png = await deck.export({ slide: deck.slides.items[i], format: "png", scale: 1 });
  await fs.writeFile(path.join(work, `slide-${String(i+1).padStart(2,"0")}.png`), new Uint8Array(await png.arrayBuffer()));
}
const draft = path.join(work, "candidate.pptx");
await (await PresentationFile.exportPptx(deck)).save(draft);
const finalizedPath = path.join(work, "finalized/finalized.pptx");
await fs.mkdir(path.dirname(finalizedPath), { recursive: true });
await fs.rm(finalizedPath, { force: true });
await fs.rm(path.join(work, "midterm-report.validation.json"), { force: true });
const final = await finalizePresentation({ workspaceDir: root, candidatePath: draft, finalPath: finalizedPath,
  pythonExecutable: process.env.RUNTIME_PYTHON,
  integrityValidatorPath: path.join(skill, "container_tools/inspect_presentation_package_integrity.py"),
  layoutValidatorPath: path.join(skill, "container_tools/inspect_presentation_layout_geometry.py"),
  layoutArgs: ["--expected-slide-size-emu", "9144000,5143500", "--validate-heading-fit"],
  fontPolicy: { basis: "design", families: ["Arial", "Microsoft JhengHei"], scriptFonts: { ea: "Microsoft JhengHei", symbol: "Microsoft JhengHei" } },
  verifyArtifactToolImport: true, receiptPath: path.join(work, "midterm-report.validation.json") });
if (!final || !(await fs.stat(finalizedPath)).size) throw new Error("PPTX finalization failed");
await fs.copyFile(finalizedPath, pptxPath);
const py = process.env.RUNTIME_PYTHON;
if (!py) throw new Error("Set RUNTIME_PYTHON to the bundled Python path");
const makePdf = spawnSync(py, ["-c", `from reportlab.pdfgen import canvas\nfrom pathlib import Path\nfrom reportlab.lib.utils import ImageReader\npages=sorted(Path(r'${work.replaceAll("\\", "\\\\")}').glob('slide-*.png'))\nc=canvas.Canvas(r'${pdfPath.replaceAll("\\", "\\\\")}',pagesize=(720,405))\nfor p in pages:\n c.drawImage(ImageReader(str(p)),0,0,720,405)\n c.showPage()\nc.save()\nprint(len(pages))`], { encoding:"utf8", timeout:600000 });
if (makePdf.status !== 0) throw new Error(`PDF export failed: ${makePdf.stderr}`);
console.log(JSON.stringify({ slides: deck.slides.items.length, pptxPath, pdfPath }));
