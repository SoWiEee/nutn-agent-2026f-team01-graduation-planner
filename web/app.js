const $ = (id) => document.getElementById(id);
const labels = {course_approach:'教學方式與目標',course_topics:'課程主題',final_outcome:'期末成果',project_format:'專題指定形式',assessment:'評量方式',course_identity:'課程身分與學分',prerequisites:'先備知識',weekly_sequence:'每週學習順序'};
const text = (value) => document.createTextNode(String(value ?? ''));
function node(tag, className, value) { const el = document.createElement(tag); if (className) el.className = className; if (value !== undefined) el.append(text(value)); return el; }
function clear(el) { el.replaceChildren(); }
async function loadExamples() {
  try {
    const response = await fetch('/api/meta');
    if (!response.ok) throw new Error('meta failed');
    const meta = await response.json();
    meta.examples.forEach(example => {
      const button = node('button', '', example); button.type = 'button';
      button.addEventListener('click', () => { $('question').value = example; $('question').focus(); });
      $('examples').append(button);
    });
  } catch { $('examples').append(node('span', '', '範例暫時無法載入，仍可自行輸入問題。')); }
}
function renderResult(data) {
  const result = $('result'); clear(result); result.className = '';
  const success = data.status === 'answered';
  const statusName = {answered:'已回答 · 證據足夠',insufficient_evidence:'停止回答 · 證據不足',unsupported:'不在目前範圍',generation_failed:'生成失敗 · 可重試'}[data.status] || '處理失敗';
  result.append(node('span', 'status' + (success ? '' : ' fail'), statusName));
  if (data.answer) result.append(node('div', 'answer', data.answer));
  const reason = node('div', 'reason'); reason.append(node('strong', '', success ? '成功原因' : '停止／失敗原因'), node('p', '', data.reason)); result.append(reason);
  if (data.retrieval?.citations?.length) {
    const cites = node('div', 'citations'); cites.append(node('strong', '', '引用來源'));
    data.retrieval.citations.forEach(c => {
      const link = node('a', '', `[${c.chunk_id}] ${c.locator}`); link.href = c.url; link.target = '_blank'; link.rel = 'noopener noreferrer'; cites.append(link);
    }); result.append(cites);
  }
  if (data.generation) result.append(node('p', 'hint', `生成：${data.generation.mode === 'gemini_live' ? 'Gemini' : '證據摘要'} · LLM ${data.generation.llm_actually_called ? '已呼叫' : '未呼叫'}${data.generation.fact_coverage ? ' · 事實覆蓋 ' + data.generation.fact_coverage : ''}`));
}
function renderInspector(info) {
  const panel = $('inspector'); panel.hidden = !info; if (!info) return;
  $('coverage').textContent = `${info.covered} / ${info.total}`;
  $('coverage-note').textContent = info.missing_aspects.length ? `缺少：${info.missing_aspects.map(a => labels[a] || a).join('、')}` : '必要面向皆有 top-k 證據';
  $('index-version').textContent = info.index_version;
  $('retrieval-time').textContent = `Top-${info.top_k} · 檢索 ${info.latency_ms} ms`;
  const aspects = $('aspects'); clear(aspects);
  info.required_aspects.forEach(a => { const ids = info.aspect_evidence[a] || []; aspects.append(node('span', 'aspect' + (ids.length ? '' : ' missing'), `${labels[a] || a} · ${ids.length ? ids.join(', ') : '缺證據'}`)); });
  const rows = $('rows'); clear(rows);
  info.candidates.forEach((c, i) => {
    const tr = node('tr'); const first = node('td'); first.append(node('strong', '', `${i + 1}. ${c.chunk_id}`), node('small', '', c.locator));
    const details = node('details'); details.append(node('summary', '', '查看證據摘要'), node('p', '', c.text)); first.append(details); tr.append(first);
    [c.bm25_score,c.tfidf_cosine_score,c.rrf_score].forEach(n => tr.append(node('td', 'number', Number(n).toFixed(4))));
    tr.append(node('td', '', c.selected ? '採用' : '未採用')); rows.append(tr);
  });
  if (!info.candidates.length) { const tr = node('tr'); const td = node('td', '', '沒有符合的片段。'); td.colSpan = 5; tr.append(td); rows.append(tr); }
}
$('ask-form').addEventListener('submit', async event => {
  event.preventDefault(); const question = $('question').value.trim(); if (!question) return;
  const button = $('submit'); button.disabled = true; button.textContent = '正在查找…';
  $('query-id').textContent = '處理中'; $('result').className = 'empty'; $('result').replaceChildren(node('p', '', '正在檢索課綱證據…')); $('inspector').hidden = true;
  try {
    const response = await fetch('/api/ask', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question,mode:$('mode').value})});
    const data = await response.json(); if (!response.ok) throw new Error(data.error || '請求失敗');
    $('query-id').textContent = question.length > 22 ? question.slice(0, 22) + '…' : question;
    renderResult(data); renderInspector(data.retrieval);
  } catch (error) { renderResult({status:'generation_failed',reason:`連線或服務錯誤：${error.message}。請確認本機服務正在執行。`}); renderInspector(null); }
  finally { button.disabled = false; button.textContent = '查找答案 →'; }
});
loadExamples();
