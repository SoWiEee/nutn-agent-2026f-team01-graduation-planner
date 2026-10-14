import unittest
from urllib.parse import parse_qs

from scripts.import_ecourse_history import fetch_term, parse_offerings, term_label


PAGE = """
<input name='__VIEWSTATE' value='state' type='hidden'>
<input value='validation' type='hidden' name='__EVENTVALIDATION'>
<select name='Drop_syear_term'><option selected value='112,1,N'>112-1</option></select>
<table class='table_gray'><tr><td>Search form</td></tr></table>
<table style='margin-top: 15px' class='striped table_gray'>
  <tr><td>College</td><td>Department</td><td>Course</td><td>Instructor</td><td>Credits</td><td>Schedule</td></tr>
  <tr><td>工學院</td><td> 資訊工程學系 </td>
      <td><a target='_blank' href='tea_preview_detail.aspx?syear=112&amp;term=1&amp;cour_no=123456&amp;course_dep_code=0600'>AI &amp; Data</a><br>[123456]</td>
      <td>Private instructor</td><td>2.5</td><td>Monday 9</td></tr>
  <tr><td>工學院</td><td>數學系</td><td><a href='tea_preview_detail.aspx?cour_no=987654'>Math</a>[987654]</td><td>Instructor</td><td>3</td></tr>
  <tr><td>工學院</td><td>資訊工程學系</td><td>Missing course link [234567]</td><td>Instructor</td><td>3</td><td><a href='tea_preview_detail.aspx?cour_no=234567'>Syllabus</a></td></tr>
  <tr><td>工學院</td><td>資訊工程學系</td><td><a href='https://example.org/public/tea_preview_detail.aspx?cour_no=345678'>Wrong site</a>[345678]</td><td>Instructor</td><td>3</td></tr>
</table>
"""


class _Response:
    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def read(self):
        return PAGE.encode("utf-8")


class _Opener:
    def open(self, request, timeout):
        self.request = request
        return _Response()


class ImportEcourseHistoryTests(unittest.TestCase):
    def test_parses_only_public_course_fields(self):
        self.assertEqual(parse_offerings(PAGE, "112-1"), [{
            "term": "112-1",
            "course_code": "123456",
            "title": "AI & Data",
            "credits": 2.5,
            "detail_url": "https://ecourse.nutn.edu.tw/public/tea_preview_detail.aspx?syear=112&term=1&cour_no=123456&course_dep_code=0600",
        }])

    def test_posts_webforms_state_and_normalizes_term(self):
        opener = _Opener()
        _, rows = fetch_term(opener, PAGE, "112,1,N")
        form = parse_qs(opener.request.data.decode("utf-8"))
        self.assertEqual(form["Drop_syear_term"], ["112,1,N"])
        self.assertEqual(form["__VIEWSTATE"], ["state"])
        self.assertEqual(rows[0]["term"], "112-1")
        self.assertEqual(term_label("115,1,N"), "115-1")

    def test_rejects_a_different_selected_term(self):
        with self.assertRaisesRegex(ValueError, "instead of 112-1"):
            parse_offerings(PAGE.replace("112,1,N", "113,1,N"), "112-1")


if __name__ == "__main__":
    unittest.main()
