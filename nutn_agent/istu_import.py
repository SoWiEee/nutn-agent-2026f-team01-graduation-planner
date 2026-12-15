"""Short-lived, local-only iSTU browser import. CAPTCHA and login stay with the user."""

from __future__ import annotations

import json
import re
import secrets
from threading import Event, Lock, Thread, Timer
from time import monotonic
from urllib.parse import parse_qs, urljoin, urlsplit

from .gemini_gateway import _load_setting
from .record_manager import preview_import
from .student_records import validate_istu_records


ORIGIN = "https://academics.nutn.edu.tw"
LOGIN_URL = f"{ORIGIN}/iSTU/"
COURSES_URL = f"{ORIGIN}/iSTU/T02/QueryStuSelect.aspx"
LOGIN_SECONDS = 300
READY_SECONDS = 600
CAPTCHA_IMAGE = "#ctl00_ContentPlaceHolder1_ValidateImg"
CAPTCHA_FIELD = "#ctl00_ContentPlaceHolder1_txtCode"
CAPTCHA_REFRESH = "#ctl00_ContentPlaceHolder1_LinkButton1"
LOGIN_BUTTON = "#btnLogin"
MAX_CAPTCHA_BYTES = 131_072
MAX_ATTEMPTS = 3
SEMESTER_POSTBACK_TIMEOUT = 15_000
SEMESTER_UPDATE_TIMEOUT = 10_000

_OPTIONS = """() => [...document.querySelectorAll('select')].map((select, index) => ({
  index, value: select.value, onchange: select.getAttribute('onchange') || '',
  options: [...select.options].map(option => ({value: option.value, term: option.textContent.trim()}))
}))"""

_ROWS = """(fallback) => {
  const term = value => {
    const text = String(value || '').replace(/\\s+/g, '');
    const match = text.match(/(\\d{3})(?:學年度|學年)?[-/年第]?([12])(?:學期)?/);
    if (match) return `${match[1]}-${match[2]}`;
    const named = text.match(/(\\d{3})(?:學年度|學年)?(上|下)學期/);
    return named ? `${named[1]}-${named[2] === '上' ? 1 : 2}` : '';
  };
  const rows = [];
  for (const table of document.querySelectorAll('table')) {
    const trs = [...table.querySelectorAll('tr')].filter(tr => tr.closest('table') === table);
    let header = null;
    for (const tr of trs) {
      const cells = [...tr.children].filter(cell => /^(TH|TD)$/.test(cell.tagName));
      const names = cells.map(cell => cell.textContent.replace(/\\s+/g, ''));
      const title = names.findIndex(name => /^(?:(?:科目|課程|選課)(?:名稱|名)?|課程中文名稱|課名)(?:\\(課綱\\))?$/.test(name));
      const credits = names.findIndex(name => /學分(?:數)?/.test(name));
      if (title >= 0 && credits >= 0) {
        header = {title, credits, term: names.findIndex(name => /學年|學期/.test(name))};
        continue;
      }
      if (!header || !cells.length || cells.length <= Math.max(header.title, header.credits)) continue;
      const titleText = cells[header.title].textContent.trim();
      const creditText = cells[header.credits].textContent.trim();
      const rowTerm = header.term >= 0 && cells[header.term] ? term(cells[header.term].textContent) : term(fallback);
      if (rowTerm && titleText && /^\\d+(?:\\.\\d+)?$/.test(creditText))
        rows.push({term: rowTerm, title: titleText, credits: Number(creditText)});
    }
  }
  return rows;
}"""

_QUERY = """() => {
  const labels = new Set(['查詢', '查詢資料', '確認查詢', '確定']);
  const visible = element => {
    const style = getComputedStyle(element), rect = element.getBoundingClientRect();
    return style.visibility !== 'hidden' && style.display !== 'none' && rect.width > 0 && rect.height > 0;
  };
  const candidates = [...document.querySelectorAll('button, input[type=button], input[type=submit], a[href^="javascript:"]')];
  const buttons = candidates.map((element, index) => ({element, index}))
    .filter(({element}) => (!element.tagName.startsWith('A') || /^javascript:\\s*__doPostBack/i.test(element.getAttribute('href') || ''))
      && labels.has((element.innerText || element.value || '').trim())
      && visible(element) && !element.disabled);
  if (buttons.length > 1) return 'ambiguous';
  return buttons.length === 1 ? {index: buttons[0].index} : null;
}"""

_WATCH_COURSE_UPDATE = """(nonce) => {
  const title = /^(?:(?:科目|課程|選課)(?:名稱|名)?|課程中文名稱|課名)(?:\\(課綱\\))?$/;
  const courseTable = () => [...document.querySelectorAll('table')].find(table =>
    [...table.querySelectorAll('tr')].some(tr => tr.closest('table') === table && (() => {
      const names = [...tr.children].filter(cell => /^(TH|TD)$/.test(cell.tagName))
        .map(cell => cell.textContent.replace(/\\s+/g, ''));
      return names.some(name => title.test(name)) && names.some(name => /學分(?:數)?/.test(name));
    })()));
  const state = {nonce, changed: false, table: courseTable()};
  window.__istuCourseUpdate = state;
  const manager = window.Sys?.WebForms?.PageRequestManager?.getInstance?.();
  if (manager) {
    state.endRequest = () => { state.changed = true; };
    manager.add_endRequest(state.endRequest);
  } else {
    state.observer = new MutationObserver(records => {
      const current = courseTable();
      if (current !== state.table || (state.table && records.some(record =>
          state.table.contains(record.target) && (record.type === 'characterData' || record.type === 'childList'))))
        state.changed = true;
    });
    state.observer.observe(document.body, {subtree: true, childList: true, characterData: true});
  }
}"""

_COURSE_UPDATE_DONE = """({nonce, name, value}) => {
  const select = [...document.querySelectorAll('select')].find(item => item.name === name);
  if (!select || select.value !== value) return false;
  const state = window.__istuCourseUpdate;
  if (state?.nonce !== nonce) return document.readyState === 'complete';
  const manager = window.Sys?.WebForms?.PageRequestManager?.getInstance?.();
  return state.changed && !(manager && manager.get_isInAsyncPostBack());
}"""

_STOP_COURSE_WATCH = """nonce => {
  const state = window.__istuCourseUpdate;
  if (state?.nonce !== nonce) return;
  state.observer?.disconnect();
  const manager = window.Sys?.WebForms?.PageRequestManager?.getInstance?.();
  if (manager && state.endRequest) manager.remove_endRequest(state.endRequest);
  delete window.__istuCourseUpdate;
}"""

_DIAGNOSTIC = """() => {
  const tables = [...document.querySelectorAll('table')];
  const kinds = new Set();
  let maxColumns = 0, titleHeaders = 0, creditHeaders = 0;
  for (const table of tables) for (const tr of table.querySelectorAll('tr')) {
    if (tr.closest('table') !== table) continue;
    const names = [...tr.children].filter(cell => /^(TH|TD)$/.test(cell.tagName))
      .map(cell => cell.textContent.replace(/\\s+/g, ''));
    maxColumns = Math.max(maxColumns, names.length);
    if (names.some(name => /^(?:(?:科目|課程|選課)(?:名稱|名)?|課程中文名稱|課名)(?:\\(課綱\\))?$/.test(name))) { kinds.add('title'); titleHeaders++; }
    if (names.some(name => /學分(?:數)?/.test(name))) { kinds.add('credits'); creditHeaders++; }
    if (names.some(name => /學年|學期/.test(name))) kinds.add('term');
  }
  const termOptions = [...document.querySelectorAll('select')].map(select =>
    [...select.options].filter(option => /(\\d{3})(?:學年度|學年)?[-/年第]?[12](?:學期)?|\\d{3}(?:學年度|學年)?[上下]學期/
      .test(option.textContent.replace(/\\s+/g, ''))).length);
  const queryLabels = new Set(['查詢', '查詢資料', '確認查詢', '確定']);
  const queryButtonLabels = [...new Set([...document.querySelectorAll('button, input[type=button], input[type=submit], a[href^="javascript:"]')]
    .filter(element => !element.tagName.startsWith('A') || /^javascript:\\s*__doPostBack/i.test(element.getAttribute('href') || ''))
    .map(element => (element.innerText || element.value || '').trim()).filter(label => queryLabels.has(label)))];
  return {table_count: Math.min(tables.length, 1000), max_columns: Math.min(maxColumns, 1000),
    header_kinds: [...kinds].sort(), academic_select_count: termOptions.filter(Boolean).length,
    parsed_term_count: Math.min(termOptions.reduce((sum, count) => sum + count, 0), 1000),
    title_header_count: Math.min(titleHeaders, 1000), credit_header_count: Math.min(creditHeaders, 1000),
    known_query_button_labels: queryButtonLabels,
    has_ms_ajax_page_request_manager: !!window.Sys?.WebForms?.PageRequestManager};
}"""


def _official(url: str) -> bool:
    parsed = urlsplit(url)
    return (parsed.scheme, parsed.netloc) == ("https", "academics.nutn.edu.tw") and parsed.path.startswith("/iSTU/")


def _term(value: str) -> str | None:
    compact = re.sub(r"\s+", "", value)
    match = re.search(r"(?<!\d)(\d{3})(?:學年度|學年)?[-/年第]?([12])(?:學期)?(?!\d)", compact)
    if match:
        return f"{match[1]}-{match[2]}"
    match = re.search(r"(?<!\d)(\d{3})(?:學年度|學年)?(上|下)學期", compact)
    return f"{match[1]}-{1 if match[2] == '上' else 2}" if match else None


class ImportNotFound(Exception):
    pass


class ImportFailure(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


class ImportConflict(Exception):
    pass


class ImportManager:
    def __init__(self):
        self._lock = Lock()
        self._session: dict | None = None

    def _expire(self):
        session = self._session
        if session and session["status"] in {"waiting_verification", "retrieving", "ready"} and monotonic() >= session["expires"]:
            session["cancel"].set()
            session["source_json"] = None
            session["image"] = None
            session["action"] = None
            session["submitting"] = False
            session["failure_stage"] = ("login" if session["status"] == "waiting_verification"
                                        else "retrieval" if session["status"] == "retrieving" else None)
            session["failure_code"] = "timeout"
            session["diagnostic"] = None
            session["status"] = "failed"
            session["message"] = ("等待 iSTU 登入完成逾時，尚未取得修課資料；請稍後重新連接。"
                                  if session["failure_stage"] == "login" else "匯入已逾時，請重新開始。")

    @staticmethod
    def _public(session: dict) -> dict:
        result = {key: session[key] for key in ("id", "status", "message")}
        result.update(challenge_available=session["image"] is not None,
                      challenge_revision=session["challenge_revision"], submitting=session["submitting"])
        if session["status"] == "ready":
            result["source_json"] = session["source_json"]
        elif session["status"] == "failed" and session["failure_stage"]:
            result["failure_stage"] = session["failure_stage"]
            if session["failure_code"]:
                result["failure_code"] = session["failure_code"]
            if session["diagnostic"] is not None:
                result["diagnostic"] = session["diagnostic"]
        return result

    def start(self) -> dict:
        with self._lock:
            self._expire()
            if self._session and (self._session["status"] in {"waiting_verification", "retrieving", "ready"}
                                  or self._session["worker"].is_alive()):
                return self._public(self._session)
            session = {"id": secrets.token_urlsafe(24), "status": "waiting_verification",
                       "message": "正在載入 iSTU 驗證碼。", "source_json": None,
                       "cancel": Event(), "expires": monotonic() + LOGIN_SECONDS, "failure_stage": None,
                       "failure_code": None, "diagnostic": None, "image": None, "action": None,
                       "challenge_revision": 0, "submitting": False, "attempts": 0}
            session["worker"] = Thread(target=self._run, args=(session,), daemon=True, name="istu-import")
            self._session = session
            session["worker"].start()
            return self._public(session)

    def get(self, import_id: str) -> dict:
        with self._lock:
            self._expire()
            if not self._session or self._session["id"] != import_id:
                raise ImportNotFound
            return self._public(self._session)

    def shutdown(self) -> None:
        with self._lock:
            session = self._session
            if session is None:
                return
            session["cancel"].set()
            session.update(source_json=None, image=None, action=None, submitting=False,
                           status="cancelled", message="服務停止，匯入已取消。")
            worker = session["worker"]
            self._session = None
        # The owning thread closes Playwright; never call its page from the HTTP thread.
        if worker.is_alive():
            worker.join(timeout=20)

    def captcha(self, import_id: str) -> bytes:
        with self._lock:
            self._expire()
            if not self._session or self._session["id"] != import_id:
                raise ImportNotFound
            if self._session["image"] is None:
                raise ImportConflict
            return self._session["image"]

    def verify(self, import_id: str, code: str, challenge_revision: int) -> dict:
        if type(code) is not str or not re.fullmatch(r"[A-Za-z0-9]{4}", code):
            raise ValueError("驗證碼須為四位英數字。")
        if type(challenge_revision) is not int or challenge_revision < 1:
            raise ValueError("驗證碼版本不正確。")
        with self._lock:
            self._expire()
            session = self._require(import_id)
            if (session["status"] != "waiting_verification" or session["image"] is None
                    or session["action"] is not None or session["submitting"]
                    or challenge_revision != session["challenge_revision"] or session["attempts"] >= MAX_ATTEMPTS):
                raise ImportConflict
            session["attempts"] += 1
            session["action"] = ("verify", code)
            session["image"] = None
            session["submitting"] = True
            session["message"] = "正在向 iSTU 送出驗證碼。"
            return self._public(session)

    def refresh(self, import_id: str) -> dict:
        with self._lock:
            self._expire()
            session = self._require(import_id)
            if (session["status"] != "waiting_verification" or session["image"] is None
                    or session["action"] is not None or session["submitting"]):
                raise ImportConflict
            session["action"] = ("refresh", None)
            session["image"] = None
            session["message"] = "正在重新取得驗證碼。"
            return self._public(session)

    def _require(self, import_id: str) -> dict:
        if not self._session or self._session["id"] != import_id:
            raise ImportNotFound
        return self._session

    def cancel(self, import_id: str) -> dict:
        with self._lock:
            if not self._session or self._session["id"] != import_id:
                raise ImportNotFound
            self._session["cancel"].set()
            self._session["source_json"] = None
            self._session["image"] = None
            self._session["action"] = None
            self._session["submitting"] = False
            self._session["failure_stage"] = None
            self._session["failure_code"] = None
            self._session["diagnostic"] = None
            self._session["status"] = "cancelled"
            self._session["message"] = "已取消匯入。"
            return self._public(self._session)

    def _set(self, session: dict, status: str, message: str, source_json: str | None = None,
             failure_stage: str | None = None, failure_code: str | None = None,
             diagnostic: dict | None = None):
        schedule_expiry = False
        with self._lock:
            if self._session is session and not session["cancel"].is_set():
                session.update(status=status, message=message, source_json=source_json,
                               failure_stage=failure_stage, failure_code=failure_code, diagnostic=diagnostic,
                               image=None, action=None, submitting=False,
                               expires=monotonic() + (READY_SECONDS if status == "ready" else LOGIN_SECONDS))
                schedule_expiry = status == "ready"
        if schedule_expiry:
            timer = Timer(READY_SECONDS, self._expire_ready)
            timer.daemon = True
            timer.start()

    def _expire_ready(self):
        with self._lock:
            self._expire()

    def _publish_challenge(self, session: dict, image: bytes, message: str):
        with self._lock:
            if self._session is session and not session["cancel"].is_set():
                session["image"] = image
                session["challenge_revision"] += 1
                session["submitting"] = False
                session["message"] = message

    def _take_action(self, session: dict):
        with self._lock:
            action = session["action"]
            session["action"] = None
            return action

    @staticmethod
    def _capture_challenge(page) -> bytes:
        if not _official(page.url) or urlsplit(page.url).path.lower() not in {"/istu/", "/istu/default.aspx"}:
            raise ImportFailure("challenge_unavailable")
        image = page.locator(CAPTCHA_IMAGE)
        if image.count() != 1 or image.evaluate("element => element.tagName") != "IMG":
            raise ImportFailure("challenge_unavailable")
        src = image.get_attribute("src")
        if not src or urlsplit(urljoin(page.url, src))._replace(query="", fragment="").geturl() != (
                f"{ORIGIN}/iSTU/ValidateCode/rndValidate.aspx"):
            raise ImportFailure("challenge_unavailable")
        image.wait_for(state="visible", timeout=10000)
        page.wait_for_function("selector => { const img = document.querySelector(selector); "
                               "return img && img.complete && img.naturalWidth > 0; }",
                               arg=CAPTCHA_IMAGE, timeout=10000)
        bounds = image.bounding_box()
        if not bounds or not (0 < bounds["width"] <= 512 and 0 < bounds["height"] <= 256):
            raise ImportFailure("challenge_unavailable")
        payload = image.screenshot(type="png", timeout=10000)
        if not payload.startswith(b"\x89PNG\r\n\x1a\n") or len(payload) > MAX_CAPTCHA_BYTES:
            raise ImportFailure("challenge_unavailable")
        return payload

    def _refresh_challenge(self, page, session: dict, message: str):
        if not _official(page.url):
            raise ImportFailure("challenge_unavailable")
        page.locator(CAPTCHA_REFRESH).click(timeout=15000)
        page.wait_for_load_state("domcontentloaded", timeout=10000)
        page.wait_for_timeout(250)
        self._publish_challenge(session, self._capture_challenge(page), message)

    def _submit_verification(self, page, session: dict, code: str) -> bool:
        try:
            if not _official(page.url):
                raise ImportFailure("challenge_unavailable")
            page.locator(CAPTCHA_FIELD).fill(code, timeout=10000)
            if session["cancel"].is_set():
                raise TimeoutError
            with page.expect_response(lambda response: response.request.method == "POST"
                                      and _official(response.url)
                                      and urlsplit(response.url).path.lower() in {"/istu/", "/istu/default.aspx"},
                                      timeout=15000):
                page.locator(LOGIN_BUTTON).click(timeout=15000)
        finally:
            code = ""
        page.wait_for_load_state("domcontentloaded", timeout=10000)
        try:
            self._wait_for_login(page, session["cancel"], min(session["expires"], monotonic() + 3))
            return True
        except TimeoutError:
            if session["cancel"].is_set() or monotonic() >= session["expires"]:
                raise
        if page.locator(CAPTCHA_FIELD).count():
            page.locator(CAPTCHA_FIELD).fill("", timeout=10000)
        return False

    def _run(self, session: dict):
        stage = "login"
        diagnostic = None
        try:
            username = _load_setting("STUDENT_ID")
            password = _load_setting("STUDENT_PASSWD")
            if not username or not password:
                self._set(session, "failed", "尚未設定 iSTU 登入資訊。",
                          failure_stage=stage, failure_code="missing_credentials")
                return
            from playwright.sync_api import sync_playwright
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="msedge", headless=True)
                page = None
                failed = False
                try:
                    context = browser.new_context(accept_downloads=False)
                    context.route("**/*", lambda route: route.continue_() if _official(route.request.url) else route.abort())
                    page = context.new_page()
                    page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=15000)
                    if not _official(page.url):
                        raise ValueError("Unexpected login origin")
                    page.locator("#ctl00_ContentPlaceHolder1_txtAccount").fill(username, timeout=10000)
                    page.locator("#ctl00_ContentPlaceHolder1_txtPassword").fill(password, timeout=10000)
                    username = password = ""
                    self._publish_challenge(session, self._capture_challenge(page), "請輸入畫面中的學校驗證碼。")
                    while True:
                        if session["cancel"].is_set() or monotonic() >= session["expires"]:
                            raise TimeoutError
                        page.wait_for_timeout(250)
                        if not _official(page.url):
                            raise ValueError("Unexpected login origin")
                        action = self._take_action(session)
                        if action is None:
                            continue
                        kind, code = action
                        action = None
                        if kind == "refresh":
                            self._refresh_challenge(page, session, "請輸入新的學校驗證碼。")
                            continue
                        try:
                            accepted = self._submit_verification(page, session, code)
                        finally:
                            code = ""
                        if accepted:
                            break
                        if session["attempts"] >= MAX_ATTEMPTS:
                            raise ImportFailure("verification_rejected")
                        self._refresh_challenge(page, session, "驗證未通過或登入未完成，請輸入新的驗證碼。")
                    stage = "retrieval"
                    self._set(session, "retrieving", "正在讀取修課清單。")
                    if urlsplit(page.url).path.lower() != "/istu/t02/querystuselect.aspx":
                        page.goto(COURSES_URL, wait_until="domcontentloaded", timeout=15000)
                    if not _official(page.url) or urlsplit(page.url).path.lower() != "/istu/t02/querystuselect.aspx":
                        raise ImportFailure("course_page_unavailable")
                    rows = self._read_courses(page, session["cancel"])
                    if not rows:
                        raise ImportFailure("no_course_rows")
                    try:
                        validate_istu_records(rows)
                        source_json = json.dumps({"records": rows}, ensure_ascii=False, separators=(",", ":"))
                        preview_import(source_json.encode("utf-8"))
                    except ValueError:
                        raise ImportFailure("invalid_rows") from None
                except Exception:
                    failed = True
                    if stage == "retrieval" and page is not None:
                        diagnostic = self._diagnostic(page)
                    raise
                finally:
                    try:
                        browser.close()
                    except Exception:
                        if not failed:
                            raise
                self._set(session, "ready", "修課清單已讀取，請先預覽再確認匯入。", source_json)
        except ImportFailure as exc:
            self._set(session, "failed", "無法讀取 iSTU 修課清單，請確認登入與頁面後重試。",
                      failure_stage=stage, failure_code=exc.code, diagnostic=diagnostic)
        except TimeoutError:
            message = ("等待 iSTU 登入完成逾時，尚未取得修課資料；請稍後重新連接。"
                       if stage == "login" else "讀取 iSTU 修課清單逾時，請稍後重新連接。")
            self._set(session, "failed", message, failure_stage=stage, failure_code="timeout",
                      diagnostic=diagnostic)
        except Exception:
            self._set(session, "failed", "無法讀取 iSTU 修課清單，請確認登入與頁面後重試。",
                      failure_stage=stage, failure_code="browser_error", diagnostic=diagnostic)

    @staticmethod
    def _diagnostic(page) -> dict | None:
        try:
            return page.evaluate(_DIAGNOSTIC) if _official(page.url) else None
        except Exception:
            return None

    @staticmethod
    def _watch_course_update(page, nonce: str):
        page.evaluate(_WATCH_COURSE_UPDATE, nonce)
        return nonce

    @staticmethod
    def _wait_course_update(page, nonce: str, name: str, value: str):
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

        try:
            page.wait_for_function(_COURSE_UPDATE_DONE, arg={"nonce": nonce, "name": name, "value": value},
                                   timeout=SEMESTER_UPDATE_TIMEOUT)
        except PlaywrightTimeoutError:
            raise ImportFailure("semester_update_unverified") from None
        finally:
            if _official(page.url):
                page.evaluate(_STOP_COURSE_WATCH, nonce)

    @staticmethod
    def _wait_for_login(page, cancelled: Event, deadline: float) -> None:
        while True:
            if cancelled.is_set() or monotonic() >= deadline:
                raise TimeoutError
            # Sync Playwright dispatches routed browser requests while an API call is running.
            page.wait_for_timeout(250)
            if not _official(page.url):
                raise ValueError("Unexpected login origin")
            if urlsplit(page.url).path.lower() not in {"/istu/", "/istu/default.aspx"}:
                return
            if page.locator("#ctl00_ContentPlaceHolder1_txtAccount").count() == 0:
                page.wait_for_timeout(250)
                if not _official(page.url):
                    raise ValueError("Unexpected login origin")
                if page.locator("#ctl00_ContentPlaceHolder1_txtAccount").count() == 0:
                    return

    @staticmethod
    def _read_courses(page, cancelled: Event) -> list[dict]:
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

        options = page.evaluate(_OPTIONS)
        term_selects = []
        for select in options:
            entries = [(option["value"], term) for option in select["options"]
                       if (term := _term(option["term"]))]
            if entries:
                term_selects.append((select["index"], entries))
        rows = []
        if term_selects:
            index, entries = max(term_selects, key=lambda item: len(item[1]))
            seen_terms = set()
            deadline = monotonic() + 120
            fingerprints = []
            for value, term in entries:
                if term in seen_terms:
                    continue
                seen_terms.add(term)
                if monotonic() >= deadline:
                    raise TimeoutError
                if cancelled.is_set():
                    return []
                select = page.locator("select").nth(index)
                current_value = select.input_value()
                if current_value != value:
                    onchange = select.get_attribute("onchange") or ""
                    has_query = page.evaluate(_QUERY)
                    submits_postback = bool(onchange.strip())
                    if not submits_postback and not isinstance(has_query, dict):
                        raise ImportFailure("semester_navigation_unverified")
                    if submits_postback:
                        nonce = secrets.token_urlsafe(12)
                        ImportManager._watch_course_update(page, nonce)
                        select_name = select.get_attribute("name")
                        if not select_name:
                            page.evaluate(_STOP_COURSE_WATCH, nonce)
                            raise ImportFailure("semester_navigation_unverified")
                        try:
                            with page.expect_response(lambda response: _official(response.url)
                                                      and urlsplit(response.url).path.lower() ==
                                                      "/istu/t02/querystuselect.aspx"
                                                      and response.request.method == "POST"
                                                      and parse_qs(response.request.post_data or "").get(select_name) == [value],
                                                      timeout=SEMESTER_POSTBACK_TIMEOUT) as pending:
                                select.select_option(value, timeout=10000)
                        except Exception:
                            if _official(page.url):
                                page.evaluate(_STOP_COURSE_WATCH, nonce)
                            raise
                        response = pending.value
                        if response.status != 200:
                            if _official(page.url):
                                page.evaluate(_STOP_COURSE_WATCH, nonce)
                            raise ImportFailure("semester_navigation_failed")
                        ImportManager._wait_course_update(page, nonce, select_name, value)
                    else:
                        select.select_option(value, timeout=10000)
                if select.input_value() != value:
                    raise ImportFailure("semester_navigation_unverified")
                if not _official(page.url) or urlsplit(page.url).path.lower() != "/istu/t02/querystuselect.aspx":
                    raise ValueError("Course page changed")
                query = page.evaluate(_QUERY) if _official(page.url) and urlsplit(page.url).path.lower() == "/istu/t02/querystuselect.aspx" else None
                if query == "ambiguous":
                    raise ImportFailure("ambiguous_query_button")
                if isinstance(query, dict):
                    nonce = secrets.token_urlsafe(12)
                    query_select_name = select.get_attribute("name") or ""
                    ImportManager._watch_course_update(page, nonce)
                    try:
                        page.locator("button, input[type=button], input[type=submit], a[href^='javascript:']").nth(query["index"]).click(timeout=10000)
                    except Exception:
                        if _official(page.url):
                            page.evaluate(_STOP_COURSE_WATCH, nonce)
                        raise
                    ImportManager._wait_course_update(page, nonce, query_select_name, value)
                    if not _official(page.url) or urlsplit(page.url).path.lower() != "/istu/t02/querystuselect.aspx":
                        raise ValueError("Course page changed")
                term_rows = page.evaluate(_ROWS, term)
                fingerprints.append(tuple((row["title"], row["credits"]) for row in term_rows))
                rows.extend(term_rows)
            if any(previous and previous == current
                   for previous, current in zip(fingerprints, fingerprints[1:])):
                raise ImportFailure("semester_unchanged")
        else:
            rows = page.evaluate(_ROWS, "")
        return rows


manager = ImportManager()
