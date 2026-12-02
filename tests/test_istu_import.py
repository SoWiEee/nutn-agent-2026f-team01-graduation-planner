"""Bounded import state and course extraction regression checks."""

import json
import struct
import unittest
from threading import Event, get_ident
from time import monotonic, sleep
from types import SimpleNamespace
from unittest.mock import patch

from nutn_agent import istu_import
from nutn_agent.record_manager import preview_import


class FakeWorker:
    def __init__(self, *args, **kwargs):
        self.alive = True

    def start(self):
        pass

    def is_alive(self):
        return self.alive


def _active_session(manager: istu_import.ImportManager) -> dict:
    session = manager._session
    assert session is not None
    return session


class ImportManagerTests(unittest.TestCase):
    def test_shutdown_scrubs_pending_data_and_waits_for_owning_worker(self):
        manager = istu_import.ImportManager()
        with patch.object(istu_import, "Thread", FakeWorker):
            manager.start()
        session = manager._session
        assert session is not None
        session.update(image=b"private image", action=("verify", "aB12"), source_json="private records")
        joined = []
        session["worker"].join = lambda timeout: joined.append(timeout)
        manager.shutdown()
        self.assertTrue(session["cancel"].is_set())
        self.assertIsNone(session["image"])
        self.assertIsNone(session["action"])
        self.assertIsNone(session["source_json"])
        self.assertIsNone(manager._session)
        self.assertEqual([20], joined)
        manager.shutdown()

    def test_single_worker_cancel_scrubs_payload_and_gates_restart(self):
        manager = istu_import.ImportManager()
        with patch.object(istu_import, "Thread", FakeWorker):
            first = manager.start()
            self.assertEqual(first, manager.start())
            self.assertNotIn("source_json", first)
            source = json.dumps({"records": [{"term": "115-1", "title": "測試課程", "credits": 3}]}, ensure_ascii=False)
            manager._set(_active_session(manager), "ready", "完成", source)
            self.assertEqual(source, manager.get(first["id"])["source_json"])
            self.assertEqual("iSTU_student_page", preview_import(source.encode())["source"])
            cancelled = manager.cancel(first["id"])
            self.assertEqual("cancelled", cancelled["status"])
            self.assertNotIn("source_json", cancelled)
            self.assertIsNone(_active_session(manager)["source_json"])
            self.assertEqual(cancelled, manager.start())  # Browser thread still owns the session.
            _active_session(manager)["worker"].alive = False
            second = manager.start()
            self.assertNotEqual(first["id"], second["id"])
            with self.assertRaises(istu_import.ImportNotFound):
                manager.get(first["id"])

    def test_expiry_clears_ready_payload_and_prevents_late_worker_update(self):
        manager = istu_import.ImportManager()
        timers = []

        class FakeTimer:
            def __init__(self, seconds, callback):
                self.seconds = seconds
                self.callback = callback
                timers.append(self)

            def start(self):
                pass

        with patch.object(istu_import, "Thread", FakeWorker), patch.object(istu_import, "Timer", FakeTimer):
            result = manager.start()
            manager._set(_active_session(manager), "ready", "完成", "private")
            self.assertEqual(istu_import.READY_SECONDS, timers[0].seconds)
            _active_session(manager)["expires"] = 0
            timers[0].callback()  # The ready payload is erased without another API call.
            self.assertIsNone(_active_session(manager)["source_json"])
            self.assertEqual("failed", manager.get(result["id"])["status"])
            manager._set(_active_session(manager), "ready", "完成", "private")
            self.assertNotIn("source_json", manager.get(result["id"]))

    def test_captcha_get_queues_only_explicit_human_actions(self):
        manager = istu_import.ImportManager()
        with patch.object(istu_import, "Thread", FakeWorker):
            result = manager.start()
            import_id = result["id"]
            self.assertEqual((False, 0, False),
                             (result["challenge_available"], result["challenge_revision"], result["submitting"]))
            with self.assertRaises(istu_import.ImportConflict):
                manager.captcha(import_id)
            manager._publish_challenge(_active_session(manager), b"image-only", "請輸入驗證碼。")
            self.assertEqual(b"image-only", manager.captcha(import_id))
            self.assertEqual(b"image-only", manager.captcha(import_id))
            self.assertEqual(1, manager.get(import_id)["challenge_revision"])
            for code in ("123", "12345", "ab$1", "a\n12"):
                with self.assertRaises(ValueError):
                    manager.verify(import_id, code, 1)
            with self.assertRaises(istu_import.ImportConflict):
                manager.verify(import_id, "AB12", 2)
            pending = manager.verify(import_id, "AB12", 1)
            self.assertTrue(pending["submitting"])
            self.assertFalse(pending["challenge_available"])
            self.assertNotIn("AB12", json.dumps(pending))
            with self.assertRaises(istu_import.ImportConflict):
                manager.verify(import_id, "CD34", 1)
            with self.assertRaises(istu_import.ImportConflict):
                manager.refresh(import_id)
            self.assertEqual(("verify", "AB12"), manager._take_action(_active_session(manager)))
            self.assertIsNone(_active_session(manager)["action"])
            manager._publish_challenge(_active_session(manager), b"new-image", "請重新輸入。")
            self.assertEqual(2, manager.get(import_id)["challenge_revision"])
            refreshed = manager.refresh(import_id)
            self.assertFalse(refreshed["challenge_available"])
            self.assertEqual(("refresh", None), manager._take_action(_active_session(manager)))
            manager._publish_challenge(_active_session(manager), b"third-image", "請輸入。")
            self.assertEqual(3, manager.get(import_id)["challenge_revision"])
            manager.verify(import_id, "EF56", 3)
            manager._take_action(_active_session(manager))
            manager._publish_challenge(_active_session(manager), b"fourth-image", "請輸入。")
            manager.verify(import_id, "GH78", 4)
            manager._take_action(_active_session(manager))
            manager._publish_challenge(_active_session(manager), b"fifth-image", "請輸入。")
            with self.assertRaises(istu_import.ImportConflict):
                manager.verify(import_id, "IJ90", 5)
            manager.cancel(import_id)
            self.assertIsNone(_active_session(manager)["image"])
            self.assertIsNone(_active_session(manager)["action"])
            with self.assertRaises(istu_import.ImportConflict):
                manager.captcha(import_id)

    def test_cancel_and_ttl_erase_pending_code(self):
        manager = istu_import.ImportManager()
        with patch.object(istu_import, "Thread", FakeWorker):
            result = manager.start()
            manager._publish_challenge(_active_session(manager), b"image", "請輸入。")
            manager.verify(result["id"], "AB12", 1)
            _active_session(manager)["expires"] = 0
            failed = manager.get(result["id"])
            self.assertEqual("timeout", failed["failure_code"])
            self.assertIsNone(_active_session(manager)["action"])
            self.assertIsNone(_active_session(manager)["image"])
            self.assertNotIn("AB12", json.dumps(failed))

    def test_verify_clicks_once_and_cancel_prevents_click(self):
        class Page:
            url = istu_import.LOGIN_URL

            def __init__(self):
                self.fills = []
                self.clicks = 0

            def locator(self, _selector):
                return self

            def fill(self, value, **_kwargs):
                self.fills.append(value)

            def click(self, **_kwargs):
                self.clicks += 1

            def expect_response(self, predicate, **_kwargs):
                response = SimpleNamespace(request=SimpleNamespace(method="POST"),
                                           url=istu_import.LOGIN_URL)
                assert predicate(response)
                class Wait:
                    def __enter__(self):
                        return self

                    def __exit__(self, *_args):
                        pass

                return Wait()

            def wait_for_load_state(self, *_args, **_kwargs):
                pass

        manager = istu_import.ImportManager()
        page = Page()
        session = {"cancel": Event(), "expires": monotonic() + 5}
        with patch.object(manager, "_wait_for_login", return_value=None):
            self.assertTrue(manager._submit_verification(page, session, "AB12"))
        self.assertEqual(["AB12"], page.fills)
        self.assertEqual(1, page.clicks)
        session["cancel"].set()
        with self.assertRaises(TimeoutError):
            manager._submit_verification(page, session, "CD34")
        self.assertEqual(1, page.clicks)

    def test_refresh_clicks_only_school_refresh_control(self):
        class Page:
            url = istu_import.LOGIN_URL
            clicked = []

            def locator(self, selector):
                self.selector = selector
                return self

            def click(self, **_kwargs):
                self.clicked.append(self.selector)

            def wait_for_load_state(self, *_args, **_kwargs):
                pass

            def wait_for_timeout(self, _milliseconds):
                pass

        manager = istu_import.ImportManager()
        with patch.object(istu_import, "Thread", FakeWorker), \
             patch.object(manager, "_capture_challenge", return_value=b"next-image"):
            result = manager.start()
            page = Page()
            manager._refresh_challenge(page, _active_session(manager), "新版")
            self.assertEqual([istu_import.CAPTCHA_REFRESH], page.clicked)
            self.assertEqual(b"next-image", manager.captcha(result["id"]))
            self.assertEqual(1, manager.get(result["id"])["challenge_revision"])

    def test_browser_calls_stay_on_one_worker_thread(self):
        calls = []
        main_thread = get_ident()

        class Page:
            url = istu_import.LOGIN_URL

            def goto(self, url, **_kwargs):
                calls.append(("goto", get_ident()))
                self.url = url

            def locator(self, _selector):
                calls.append(("locator", get_ident()))
                return self

            def fill(self, _value, **_kwargs):
                calls.append(("fill", get_ident()))

            def wait_for_timeout(self, _milliseconds):
                calls.append(("wait", get_ident()))
                sleep(0.01)

        class Browser:
            def new_context(self, **_kwargs):
                calls.append(("new_context", get_ident()))
                return SimpleNamespace(route=lambda *_args: calls.append(("route", get_ident())), new_page=Page)

            def close(self):
                calls.append(("close", get_ident()))

        class Playwright:
            chromium = SimpleNamespace(launch=lambda **kwargs: Browser() if kwargs["headless"] is True else None)

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                pass

        manager = istu_import.ImportManager()
        with patch.object(istu_import, "_load_setting", return_value="secret"), \
             patch.object(manager, "_capture_challenge", return_value=b"image"), \
             patch.object(manager, "_submit_verification", return_value=True), \
             patch.object(manager, "_read_courses", return_value=[
                 {"term": "115-1", "title": "資料結構", "credits": 3}]), \
             patch("playwright.sync_api.sync_playwright", return_value=Playwright()):
            result = manager.start()
            deadline = monotonic() + 2
            while not manager.get(result["id"])["challenge_available"] and monotonic() < deadline:
                sleep(0.01)
            self.assertTrue(manager.get(result["id"])["challenge_available"])
            manager.verify(result["id"], "AB12", 1)
            while manager.get(result["id"])["status"] == "waiting_verification" and monotonic() < deadline:
                sleep(0.01)
            ready = manager.get(result["id"])
            self.assertEqual("ready", ready["status"])
            self.assertFalse(ready["challenge_available"])
            self.assertIn("source_json", ready)
        self.assertTrue(calls)
        self.assertEqual(1, len({thread for _, thread in calls}))
        self.assertNotEqual(main_thread, calls[0][1])

    def test_term_and_origin_fail_closed(self):
        for text in ("115-1", "115學年度第1學期", "114學年下學期", "1132"):
            self.assertIsNotNone(istu_import._term(text))
        for text in ("學號11512345", "115-3", "115年11月10日"):
            self.assertIsNone(istu_import._term(text))
        self.assertTrue(istu_import._official(istu_import.COURSES_URL))
        for url in ("http://academics.nutn.edu.tw/iSTU/", "https://academics.nutn.edu.tw.evil/iSTU/",
                    "https://academics.nutn.edu.tw:444/iSTU/", "https://academics.nutn.edu.tw/evil"):
            self.assertFalse(istu_import._official(url))

    def test_table_extraction_returns_only_minimal_fields(self):
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="msedge", headless=True)
                try:
                    page = browser.new_page()
                    page.set_content("<table><tr><th>科目名稱</th><th>學分</th><th>成績</th><th>學號</th></tr>"
                                     "<tr><td>資料結構</td><td>3</td><td>98</td><td>secret-id</td></tr></table>")
                    rows = page.evaluate(istu_import._ROWS, "115學年度第1學期")
                    self.assertEqual([{"term": "115-1", "title": "資料結構", "credits": 3}], rows)
                    self.assertNotIn("98", json.dumps(rows))
                    self.assertNotIn("secret-id", json.dumps(rows))
                finally:
                    browser.close()
        except Exception as exc:
            self.fail(f"Edge extraction check unavailable: {type(exc).__name__}")

    def test_captcha_capture_is_exact_bounded_img_png(self):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            try:
                context = browser.new_context()

                def handle(route):
                    if not istu_import._official(route.request.url):
                        route.abort()
                        return
                    if route.request.url.endswith("/rndValidate.aspx"):
                        route.fulfill(status=200, content_type="image/svg+xml", body=(
                            '<svg xmlns="http://www.w3.org/2000/svg" width="120" height="40">'
                            '<rect width="120" height="40" fill="black"/></svg>'))
                    else:
                        route.fulfill(status=200, content_type="text/html", body=(
                            '<body style="width:900px;height:700px"><img '
                            'id="ctl00_ContentPlaceHolder1_ValidateImg" '
                            'src="ValidateCode/rndValidate.aspx" width="120" height="40"></body>'))

                context.route("**/*", handle)
                page = context.new_page()
                page.goto(istu_import.ORIGIN + "/iSTU/Default.aspx")
                image = istu_import.ImportManager._capture_challenge(page)
                self.assertTrue(image.startswith(b"\x89PNG\r\n\x1a\n"))
                self.assertLessEqual(len(image), istu_import.MAX_CAPTCHA_BYTES)
                self.assertEqual((120, 40), struct.unpack(">II", image[16:24]))
                page.locator(istu_import.CAPTCHA_IMAGE).evaluate("img => img.width = 700")
                with self.assertRaises(istu_import.ImportFailure):
                    istu_import.ImportManager._capture_challenge(page)
                page.locator(istu_import.CAPTCHA_IMAGE).evaluate("img => img.src = 'https://evil.example/image'")
                with self.assertRaises(istu_import.ImportFailure):
                    istu_import.ImportManager._capture_challenge(page)
            finally:
                browser.close()

    def test_nested_layout_table_does_not_duplicate_course_rows(self):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            try:
                page = browser.new_page()
                page.set_content("<table><tr><td><table>"
                                 "<tr><th>科目名稱</th><th>學分</th></tr>"
                                 "<tr><td>資料結構</td><td>3</td></tr>"
                                 "</table></td></tr></table>")
                self.assertEqual([{"term": "115-1", "title": "資料結構", "credits": 3}],
                                 page.evaluate(istu_import._ROWS, "115-1"))
                with patch.object(istu_import, "_official", return_value=True):
                    diagnostic = istu_import.ImportManager._diagnostic(page)
                self.assertEqual({"table_count": 2, "max_columns": 2,
                                  "header_kinds": ["credits", "title"],
                                  "academic_select_count": 0, "parsed_term_count": 0,
                                  "title_header_count": 1, "credit_header_count": 2,
                                  "known_query_button_labels": [],
                                  "has_ms_ajax_page_request_manager": False}, diagnostic)
                self.assertNotIn("資料結構", json.dumps(diagnostic, ensure_ascii=False))
            finally:
                browser.close()

    def test_login_wait_dispatches_scheduled_post_and_redirect(self):
        from playwright.sync_api import sync_playwright

        seen = []
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            try:
                context = browser.new_context()

                def handle(route):
                    self.assertTrue(istu_import._official(route.request.url))
                    if route.request.url.endswith("/fixture/login"):
                        seen.append(route.request.method)
                        route.fulfill(status=200, content_type="text/plain", body="ok")
                    elif route.request.url.endswith("/Default.aspx"):
                        route.fulfill(status=200, content_type="text/html", body=(
                            "<input id='ctl00_ContentPlaceHolder1_txtAccount'>"
                            "<script>setTimeout(() => fetch('/iSTU/fixture/login', {method:'POST'})"
                            ".then(() => location.href='/iSTU/fixture/home'), 50)</script>"))
                    else:
                        route.fulfill(status=200, content_type="text/html", body="<p>signed in</p>")

                context.route("**/*", handle)
                page = context.new_page()
                page.goto(istu_import.ORIGIN + "/iSTU/Default.aspx")
                istu_import.ImportManager._wait_for_login(page, Event(), monotonic() + 3)
                self.assertEqual(["POST"], seen)
                self.assertTrue(page.url.endswith("/fixture/home"), page.url)
            finally:
                browser.close()

    def test_login_wait_accepts_same_url_after_login_form_disappears(self):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            try:
                context = browser.new_context()

                def handle(route):
                    self.assertTrue(istu_import._official(route.request.url))
                    route.fulfill(status=200, content_type="text/html", body=(
                        "<input id='ctl00_ContentPlaceHolder1_txtAccount'>"
                        "<script>setTimeout(() => document.body.innerHTML='<p>signed in</p>', 50)</script>"))

                context.route("**/*", handle)
                page = context.new_page()
                page.goto(istu_import.ORIGIN + "/iSTU/Default.aspx")
                istu_import.ImportManager._wait_for_login(page, Event(), monotonic() + 3)
                self.assertTrue(page.url.endswith("/Default.aspx"))
                self.assertEqual(0, page.locator("#ctl00_ContentPlaceHolder1_txtAccount").count())
            finally:
                browser.close()

    def test_semester_switch_must_change_course_table(self):
        class Select:
            value = "a"

            def nth(self, _index):
                return self

            def input_value(self):
                return self.value

            def get_attribute(self, _name):
                return None

            def select_option(self, _value, timeout):
                pass

        class Page:
            url = istu_import.COURSES_URL

            def evaluate(self, script, arg=None):
                if script == istu_import._OPTIONS:
                    return [{"index": 0, "options": [
                        {"value": "a", "term": "114-1"}, {"value": "b", "term": "115-1"}]}]
                return [{"term": arg, "title": "不變的課程", "credits": 3}]

            def locator(self, _selector):
                return Select()

            def wait_for_load_state(self, _state, timeout):
                pass

        with self.assertRaises(ValueError):
            istu_import.ImportManager._read_courses(Page(), Event())

    def test_query_button_renders_rows_and_other_actions_are_ignored(self):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            try:
                page = browser.new_page()
                page.route(istu_import.COURSES_URL, lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8", body="""<select><option value="a">115-1</option></select>
                  <button onclick="document.querySelector('#result').innerHTML='<table><tr><th>課程中文名稱</th><th>學分</th></tr><tr><td>資料結構</td><td>3</td></tr></table>'">查詢</button>
                  <button onclick="window.danger=true">刪除</button><div id="result"></div>"""))
                page.goto(istu_import.COURSES_URL)
                rows = istu_import.ImportManager._read_courses(page, Event())
                self.assertEqual([{"term": "115-1", "title": "資料結構", "credits": 3}], rows)
                self.assertFalse(page.evaluate("() => window.danger === true"))
            finally:
                browser.close()

    def test_delayed_semester_postback_rows_keep_their_selected_term(self):
        from playwright.sync_api import sync_playwright

        def html(selected, title):
            return (f'<form method="post"><select name="term" onchange="this.form.submit()">'
                    f'<option value="one" {"selected" if selected == "one" else ""}>115-1</option>'
                    f'<option value="two" {"selected" if selected == "two" else ""}>114-2</option>'
                    f'</select></form><table><tr><th>科目名稱</th><th>學分</th></tr>'
                    f'<tr><td>{title}</td><td>3</td></tr></table>')

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            try:
                context = browser.new_context()

                def handle(route):
                    if route.request.method == "POST":
                        sleep(0.7)
                        selected = "two" if "term=two" in (route.request.post_data or "") else "one"
                        title = "114課程" if selected == "two" else "115課程"
                    else:
                        selected, title = "one", "115課程"
                    route.fulfill(status=200, content_type="text/html; charset=utf-8", body=html(selected, title))

                context.route(istu_import.COURSES_URL, handle)
                page = context.new_page()
                page.goto(istu_import.COURSES_URL)
                self.assertEqual([
                    {"term": "115-1", "title": "115課程", "credits": 3},
                    {"term": "114-2", "title": "114課程", "credits": 3}],
                    istu_import.ImportManager._read_courses(page, Event()))
            finally:
                browser.close()

    def test_ajax_dom_commit_after_post_response_is_awaited(self):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            try:
                context = browser.new_context()
                initial = """<form><select name="term" onchange="fetch(location.pathname,{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:'term='+this.value}).then(()=>setTimeout(()=>{document.querySelector('table').outerHTML='<table><tr><th>科目名稱</th><th>學分</th></tr><tr><td>114課程</td><td>3</td></tr></table>'},700))">
                  <option value="one" selected>115-1</option><option value="two">114-2</option></select></form>
                  <table><tr><th>科目名稱</th><th>學分</th></tr><tr><td>115課程</td><td>3</td></tr></table>"""
                context.route(istu_import.COURSES_URL, lambda route: route.fulfill(
                    status=200, content_type="text/html; charset=utf-8", body=initial))
                page = context.new_page()
                page.goto(istu_import.COURSES_URL)
                self.assertEqual([
                    {"term": "115-1", "title": "115課程", "credits": 3},
                    {"term": "114-2", "title": "114課程", "credits": 3}],
                    istu_import.ImportManager._read_courses(page, Event()))
            finally:
                browser.close()

    def test_changed_term_without_postback_or_query_fails_closed(self):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            try:
                page = browser.new_page()
                page.route(istu_import.COURSES_URL, lambda route: route.fulfill(
                    status=200, content_type="text/html; charset=utf-8", body=(
                        '<select><option value="one">115-1</option><option value="two">114-2</option></select>'
                        '<table><tr><th>科目名稱</th><th>學分</th></tr>'
                        '<tr><td>115課程</td><td>3</td></tr></table>')))
                page.goto(istu_import.COURSES_URL)
                with self.assertRaises(istu_import.ImportFailure) as error:
                    istu_import.ImportManager._read_courses(page, Event())
                self.assertEqual("semester_navigation_unverified", error.exception.code)
            finally:
                browser.close()

    def test_adjacent_identical_semester_fingerprints_fail_closed(self):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            try:
                page = browser.new_page()
                page.route(istu_import.COURSES_URL, lambda route: route.fulfill(
                    status=200, content_type="text/html; charset=utf-8", body="""<select>
                      <option value="one">115-1</option><option value="two">114-2</option>
                      <option value="three">114-1</option></select>
                      <button onclick="const v=document.querySelector('select').value;
                        document.querySelector('#course').outerHTML = v === 'three'
                          ? '<table id=course><tr><th>科目名稱</th><th>學分</th></tr><tr><td>不同課程</td><td>3</td></tr></table>'
                          : '<table id=course><tr><th>科目名稱</th><th>學分</th></tr><tr><td>相同課程</td><td>3</td></tr></table>'">查詢</button>
                      <table id="course"><tr><th>科目名稱</th><th>學分</th></tr><tr><td>相同課程</td><td>3</td></tr></table>"""))
                page.goto(istu_import.COURSES_URL)
                with self.assertRaises(istu_import.ImportFailure) as error:
                    istu_import.ImportManager._read_courses(page, Event())
                self.assertEqual("semester_unchanged", error.exception.code)
            finally:
                browser.close()

    def test_login_timeout_is_safe_and_never_mutates_old_records(self):
        class FakeCancel:
            def wait(self, _seconds):
                return False

            def is_set(self):
                return False

            def set(self):
                pass

        class FakePage:
            url = istu_import.LOGIN_URL

            def goto(self, url, **_kwargs):
                self.url = url

            def locator(self, _selector):
                return self

            def fill(self, _value, **_kwargs):
                pass

        class FakeBrowser:
            closed = False

            def new_context(self, **_kwargs):
                return SimpleNamespace(route=lambda *_args: None, new_page=FakePage)

            def close(self):
                self.closed = True

        class FakePlaywright:
            def __init__(self, browser):
                self.chromium = SimpleNamespace(launch=lambda **_kwargs: browser)

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                pass

        manager = istu_import.ImportManager()
        browser = FakeBrowser()
        with patch.object(istu_import, "Thread", FakeWorker), \
             patch.object(istu_import, "_load_setting", return_value="secret"), \
             patch.object(manager, "_capture_challenge", return_value=b"png"), \
             patch("playwright.sync_api.sync_playwright", return_value=FakePlaywright(browser)), \
             patch("nutn_agent.record_manager.replace_import") as replace:
            result = manager.start()
            _active_session(manager)["cancel"] = FakeCancel()
            _active_session(manager)["expires"] = 0
            manager._run(_active_session(manager))
            failed = manager.get(result["id"])
            self.assertEqual("failed", failed["status"])
            self.assertEqual("login", failed["failure_stage"])
            self.assertIn("登入完成逾時", failed["message"])
            self.assertNotIn("secret", json.dumps(failed))
            self.assertNotIn("source_json", failed)
            self.assertTrue(browser.closed)
            replace.assert_not_called()

    def test_same_url_error_page_redirect_back_to_login_fails_closed(self):
        class FakePage:
            url = istu_import.LOGIN_URL

            def goto(self, _url, **_kwargs):
                self.url = istu_import.LOGIN_URL  # Course request redirects to login.

            def locator(self, _selector):
                return self

            def fill(self, _value, **_kwargs):
                pass

            def count(self):
                return 0  # Error page has no account form either.

            def wait_for_timeout(self, _milliseconds):
                pass

        class FakeBrowser:
            closed = False

            def new_context(self, **_kwargs):
                return SimpleNamespace(route=lambda *_args: None, new_page=FakePage)

            def close(self):
                self.closed = True
                raise RuntimeError("private browser-close failure")

        class FakePlaywright:
            def __init__(self, browser):
                self.chromium = SimpleNamespace(launch=lambda **_kwargs: browser)

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                pass

        manager = istu_import.ImportManager()
        browser = FakeBrowser()
        with patch.object(istu_import, "Thread", FakeWorker), \
             patch.object(istu_import, "_load_setting", return_value="secret"), \
             patch.object(manager, "_capture_challenge", return_value=b"png"), \
             patch.object(manager, "_take_action", return_value=("verify", "1234")), \
             patch.object(manager, "_submit_verification", return_value=True), \
             patch("playwright.sync_api.sync_playwright", return_value=FakePlaywright(browser)), \
             patch.object(istu_import, "preview_import") as preview:
            result = manager.start()
            manager._run(_active_session(manager))
            failed = manager.get(result["id"])
            self.assertEqual(("failed", "retrieval", "course_page_unavailable"),
                             (failed["status"], failed["failure_stage"], failed["failure_code"]))
            self.assertNotIn("source_json", failed)
            self.assertNotIn("secret", json.dumps(failed))
            self.assertNotIn("private browser-close failure", json.dumps(failed))
            self.assertTrue(browser.closed)
            preview.assert_not_called()


if __name__ == "__main__":
    unittest.main()
