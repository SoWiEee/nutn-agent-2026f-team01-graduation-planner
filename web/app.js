const $ = (id) => document.getElementById(id);
const pages = {
  courses: {title:'課程探索',description:'了解一門課的內容與成果，再決定它在你的修課計畫裡的位置。'},
  overview: {title:'總覽',description:'把學習進度與下一步，放在同一個地方。',development:'這裡將整理你的修課計畫、畢業進度與待確認事項，讓你一眼看見接下來要做的事。'},
  plan: {title:'修課計畫',description:'用學期安排課程，為未來保留彈性。',development:'這裡將提供學期修課規劃，協助你安排必修、選修與通識課程，逐步整理接下來兩年的學習藍圖。'},
  graduation: {title:'畢業進度',description:'對照入學年度的要求，確認還有哪些門檻。',development:'這裡將對照畢業要求與已修課程，整理學分、學程與各項門檻。需要先完成資料匯入及規則核對。'},
  advisor: {title:'方向探索',description:'從興趣與想培養的能力，找到值得探索的課程。',development:'這裡將協助你釐清興趣、想培養的能力與未來方向，再把這些想法連結到可能的修課選擇。'},
  sources: {title:'資料來源',description:'確認課程與規劃資訊從哪裡來，以及適用的範圍。',development:'這裡將集中顯示官方課綱、畢業要求與開課紀錄的來源、版本及更新狀態。目前可在課程探索中查看官方課綱與回答引用。'},
};
const mobileNavigation = window.matchMedia('(max-width: 960px)');
const appLayout = document.querySelector('.app-layout');
function closeNavigation(restoreFocus = false) {
  $('sidebar').classList.remove('is-open');
  $('sidebar').inert = mobileNavigation.matches;
  $('nav-backdrop').hidden = true;
  appLayout.inert = false;
  document.body.classList.remove('nav-open');
  $('menu-toggle').setAttribute('aria-expanded', 'false');
  if (restoreFocus) $('menu-toggle').focus();
}
function navigate() {
  const requested = window.location.hash.slice(1) || 'courses';
  if (requested === 'main-content') return;
  const page = Object.hasOwn(pages, requested) ? requested : 'courses';
  if (requested !== page) history.replaceState(null, '', '#courses');
  const info = pages[page];
  $('page-title').textContent = info.title;
  $('breadcrumb-title').textContent = info.title;
  $('page-description').textContent = info.description;
  document.title = `${info.title}｜NUTN 修課規劃`;
  $('courses-page').hidden = page !== 'courses';
  $('development-page').hidden = page === 'courses';
  $('page-badge').hidden = page !== 'courses';
  if (page !== 'courses') {
    $('development-title').textContent = `${info.title}正在開發中`;
    $('development-description').textContent = info.development;
  }
  document.querySelectorAll('[data-page]').forEach(link => {
    if (link.dataset.page === page) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  });
  closeNavigation();
}
$('menu-toggle').addEventListener('click', () => {
  $('sidebar').classList.add('is-open'); $('sidebar').inert = false;
  $('nav-backdrop').hidden = false; appLayout.inert = true;
  document.body.classList.add('nav-open');
  $('menu-toggle').setAttribute('aria-expanded', 'true');
  $('sidebar').querySelector('[aria-current="page"]').focus();
});
$('nav-backdrop').addEventListener('click', () => closeNavigation(true));
document.addEventListener('keydown', event => {
  if (!document.body.classList.contains('nav-open')) return;
  if (event.key === 'Escape') { event.preventDefault(); closeNavigation(true); }
  if (event.key === 'Tab') {
    const links = [...$('sidebar').querySelectorAll('a')];
    if (event.shiftKey && document.activeElement === links[0]) { event.preventDefault(); links.at(-1).focus(); }
    else if (!event.shiftKey && document.activeElement === links.at(-1)) { event.preventDefault(); links[0].focus(); }
  }
});
mobileNavigation.addEventListener('change', () => closeNavigation());
window.addEventListener('hashchange', () => { navigate(); $('main-content').focus({preventScroll:true}); window.scrollTo(0, 0); });
document.querySelectorAll('a[data-page], .primary-link, .brand').forEach(link => link.addEventListener('click', () => closeNavigation()));
navigate();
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
      button.addEventListener('click', () => { $('question').value = example; updateCount(); $('question').focus(); });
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
  if (data.generation) {
    const usage = data.generation.usage;
    const tokenNote = usage?.total_tokens != null ? ` · Token ${usage.input_tokens ?? '—'} / ${usage.output_tokens ?? '—'} / ${usage.total_tokens}` : '';
    result.append(node('p', 'hint', `生成：${data.generation.mode === 'gemini_enterprise' ? 'Gemini · Google Cloud' : '證據摘要'}${data.generation.model ? ' · ' + data.generation.model : ''} · LLM ${data.generation.llm_actually_called ? '已呼叫' : '未呼叫'}${data.generation.fact_coverage ? ' · 事實覆蓋 ' + data.generation.fact_coverage : ''}${tokenNote}`));
  }
}
function renderInspector(info) {
  const panel = $('inspector'); panel.hidden = !info; if (!info) return;
  $('coverage').textContent = `${info.covered} / ${info.total}`;
  $('inspector-summary').textContent = `證據覆蓋 ${info.covered} / ${info.total}`;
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
  $('mode').disabled = true;
  $('result').className = 'loading-state';
  $('result').setAttribute('aria-busy', 'true');
  $('result').replaceChildren(node('p', '', '正在查找課綱證據，整理有依據的回答…'), node('div', 'skeleton'), node('div', 'skeleton'), node('div', 'skeleton'));
  $('inspector').hidden = true;
  try {
    const response = await fetch('/api/ask', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question,mode:$('mode').value})});
    const data = await response.json(); if (!response.ok) throw new Error(data.error || '請求失敗');
    renderResult(data); renderInspector(data.retrieval);
    const asked = node('div', 'asked-question', '你的問題'); asked.append(node('strong', '', question)); $('result').prepend(asked);
  } catch (error) { renderResult({status:'generation_failed',reason:`連線或服務錯誤：${error.message}。請確認本機服務正在執行。`}); renderInspector(null); }
  finally { button.disabled = false; button.textContent = '送出問題 →'; $('mode').disabled = false; $('result').setAttribute('aria-busy', 'false'); }
});
function updateCount() { $('character-count').textContent = `${$('question').value.length} / 500`; }
$('question').addEventListener('input', updateCount);
$('question').addEventListener('keydown', event => { if (event.key === 'Enter' && (event.ctrlKey || event.metaKey) && !$('submit').disabled) { event.preventDefault(); $('ask-form').requestSubmit(); } });
$('result').setAttribute('aria-live', 'polite');
loadExamples();
