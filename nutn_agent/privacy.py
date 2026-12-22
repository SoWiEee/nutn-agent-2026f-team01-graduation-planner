"""Replace personal identifiers in user free text before it can reach Gemini."""

from __future__ import annotations

import json
import re

# Patterns read a plain copy: full-width letters, digits and ＠．－＿＋（）／： become ASCII and
# zero-width characters disappear. Only the matched part of the original text is ever replaced.
_WIDE = {code: chr(code - 0xFEE0) for span in ((0xFF10, 0xFF19), (0xFF21, 0xFF3A), (0xFF41, 0xFF5A))
         for code in range(span[0], span[1] + 1)}
_WIDE |= {ord(wide): plain for wide, plain in zip("＠．－＿＋（）／：　", "@.-_+()/: ")}
_INVISIBLE = frozenset("\u200b\u200c\u200d\u2060\ufeff\u00ad")
# Record and proposal IDs are random hex; digits inside one are never personal data.
_HEX_ID = re.compile(r"(?<![0-9A-Za-z])(?:[0-9a-f]{64}|[0-9a-f]{32})(?![0-9A-Za-z])")

# Prompts carry user text inside JSON, where a line break is the two characters "\n". Read as letters
# they would hide the boundary before an identifier, so patterns see blanks there instead.
_ESCAPE = re.compile(r'\\(?:u[0-9A-Fa-f]{4}|["\\/bfnrt])')

_SURNAMES = ("陳林黃張李王吳劉蔡楊許鄭謝郭洪邱曾廖賴徐周葉蘇莊呂江何蕭羅高潘簡朱鍾彭游詹胡施沈余盧梁趙顏柯翁魏孫"
             "戴范方宋鄧杜傅侯曹薛丁卓馬董唐藍石蔣溫湯程姚姜紀連馮古康汪田鄒尤巫鐘黎涂龔嚴韓袁阮童陸夏柳邵錢伍倪")
# After a bare 「我是」 surnames that also start ordinary words (高三、方便、周一…) are left out.
_CLEAR_SURNAMES = "陳林黃張李王吳劉蔡楊許鄭謝郭洪邱廖賴徐蘇莊呂蕭羅潘鍾彭詹胡沈盧梁趙顏柯翁魏孫范鄧曹薛董蔣溫湯程姚馮鄒龔韓袁阮"
_COMPOUND = r"歐陽|司徒|上官|諸葛|張簡"
_NOT_A_NAME = (r"(?!許多|程式|程度|高中|高職|韓國|.(?:同學|老師|教授|先生|小姐|助教|學長|學姊|中生|職生|年級|..?(?:推薦|介紹)))")
_NAME_END = (r"(?=$|[\s,，。.、；;：:！!？?)）」\"\\]|是|就讀|目前|現在|今年|來自|學號|請問|請教|想|要|在|也|正在|剛|有|同學|[(\[【/-])")
_NOT_A_PASSWORD = r"(?!(?i:required|needed|wrong|incorrect|invalid|not|the|too|my|very|case)\b|[A-Za-z]{1,20}\s?(?:過|的?嗎))"
# ASCII only, so 「密碼是什麼」 stays; a quote ends it, and a comma does unless more follows directly.
_PASSWORD = r"(?:[!#-+\--\[\]-~]|,(?=[A-Za-z0-9])){4,64}+"

# A named group "pii" limits the replacement to that part; the label before it stays readable.
_RULES = tuple((re.compile(pattern), placeholder) for pattern, placeholder in (
    (rf"(?i:密碼|password|passwd|pwd)\s{{0,8}}(?:(?i:is)\s{{0,8}}(?=[:=]))?(?:就?是|為|[:=])\s{{0,8}}[:=]?\s{{0,8}}[「『“\"']?{_NOT_A_PASSWORD}"
     rf"(?![A-Za-z_.]+\()(?P<pii>{_PASSWORD})", "[密碼]"),
    # Without 「是」 or a colon only a value with a digit counts: 「密碼 hunter22」, not 「密碼 hash」.
    (rf"(?i:密碼|(?:password|passwd|pwd)\s{{1,8}}is)\s{{0,8}}[「『“\"']?(?=[!-~]{{0,63}}\d)(?P<pii>{_PASSWORD})", "[密碼]"),
    (r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+\s?(?:@|\(at\)|\[at\])\s?[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}", "[email]"),
    (r"(?<![A-Za-z0-9])[A-Za-z][-\s]?[1289]\d{8}(?!\d)", "[身分證]"),
    (r"(?<!\d)(?!(?:19|20)\d\d[ -])(?![01 -]{16,19}(?!\d))\d{4}([ -]?)\d{4}\1\d{4}\1\d{4}(?!\d)", "[卡號]"),
    (r"(?<!\d)3[47]\d{2}([ -]?)\d{6}\1\d{5}(?!\d)", "[卡號]"),
    (r"(?<![\d+])(?:\(?\+?886\)?[-.\s]?\(?0?|\(?0)(?:9\d{2}\)?[-.\s]?\d{3}[-.\s]?\d{3}|9[-.\s]?\d{4}[-.\s]?\d{4})(?!\d)",
     "[手機]"),
    # Without a separator only 9 or 10 digits count, so terms (115-1) and dates never look like one.
    (r"(?<![\d/.\-+])(?:(?:\(?\+?886\)?[-\s]?\(?0?[2-8]\d?\)?[-\s]?|\(0[2-8]\d?\)[-\s]?|0[2-8]\d?[-\s])"
     r"\d{3,4}[-\s]?\d{3,4}|0[2-8]\d{7,8})(?!\d)", "[電話]"),
    # Separators count only when the letter is there; eight bare 0/1 digits are binary, not an ID.
    (r"(?<![A-Za-z0-9])(?<!\d\.)(?<!課號)(?<!課號[ :是])(?<!課號[:是] )(?<!代碼)(?<!代碼[ :是])(?<!代碼[:是] )(?:[A-Za-z][-_.–\s]?1[01](?:[-_.–\s]?\d){6}|(?![01]{8})1[01]\d{6})(?!\d)", "[學號]"),
    (r"學號\s{0,8}(?:是|為|:)?\s{0,8}(?P<pii>[A-Za-z]?\d{8})(?!\d)", "[學號]"),
    (r"(?:生日|出生(?:年月日|日期)?)[是為在:\s]{0,10}(?P<pii>(?:(?:民國|西元)\s?)?\d{2,4}\s?[/.\-年 ]\s?\d{1,2}\s?[/.\-月 ]\s?\d{1,2}日?"
     r"|\d{6,8}(?!\d)|\d{1,2}[月/]\d{1,2}日?)", "[生日]"),
    (r"(?:住在?|家在|住址|地址)(?:是|:)?\s{0,8}(?P<pii>(?:\d{3,6}\s?)?[\u4e00-\u9fff]{2,3}[市縣](?:[^,，。;；\s]|[ \u3000]){2,44}?"
     r"\d{1,5}\s?號(?:之\d{1,3})?(?:\d{1,3}樓)?(?:之\d{1,3})?)", "[地址]"),
    # An explicit label is enough on its own; what follows a name is often not punctuated.
    (rf"(?:我叫做?|我的名字(?:是|叫做?|(?=:))|姓名(?:是|:)|本人(?:是|叫))\s{{0,8}}:?\s{{0,8}}[「『“\"]?"
     rf"(?P<pii>{_NOT_A_NAME}(?:(?:{_COMPOUND})|[{_SURNAMES}])[\u4e00-\u9fff]{{1,2}})", "[姓名]"),
    # A bare 「我是」 needs a clear surname plus exactly two characters, so 「我是大三學生」 stays.
    (rf"(?:我是|本人)\s{{0,8}}:?\s{{0,8}}[「『“\"]?(?P<pii>{_NOT_A_NAME}(?:(?:{_COMPOUND})|[{_CLEAR_SURNAMES}])[\u4e00-\u9fff]{{2}}(?<![生人的者])){_NAME_END}",
     "[姓名]"),
    (r"(?i:my name is)\s+(?P<pii>[A-Z][a-z]+(?:[ -][A-Z][a-z]+){0,2})", "[姓名]"),
    (r"(?i:\bi am|\bi'm)\s+(?![A-Z][a-z]*ing\b)(?P<pii>[A-Z][a-z]+(?:[ -][A-Z][a-z]+){1,2})", "[姓名]"),
))
PLACEHOLDERS = ("[姓名]", "[學號]", "[email]", "[手機]", "[密碼]", "[身分證]", "[卡號]", "[電話]", "[生日]", "[地址]")


def _plain(text: str) -> tuple[str, list[int]]:
    """The copy patterns read, with the original position of each of its characters."""
    kept = [index for index, char in enumerate(text) if char not in _INVISIBLE]
    return "".join(text[index] for index in kept).translate(_WIDE), kept


def _secret_patterns() -> list[tuple[re.Pattern[str], str]]:
    """The configured password and student ID, as typed, JSON-escaped, or (ID only) with separators."""
    from .gemini_gateway import _load_setting  # Lazy: the gateway imports the audit log, which imports this module.

    patterns = []
    # shortcut: secrets under 4 characters are skipped to avoid shredding ordinary text.
    password = _plain(_load_setting("STUDENT_PASSWD"))[0]
    if len(password) >= 4:
        escaped = json.dumps(password, ensure_ascii=False)[1:-1]
        patterns.append((re.compile("|".join(re.escape(form) for form in dict.fromkeys((escaped, password)))), "[密碼]"))
    student_id = _plain(_load_setting("STUDENT_ID"))[0]
    if len(student_id) >= 4:
        patterns.append((re.compile(r"[-_.–\s]?".join(re.escape(char) for char in student_id), re.IGNORECASE), "[學號]"))
    return patterns


def redact(text: str) -> tuple[str, list[str]]:
    """Return redacted text and one placeholder per finding; raw values are never returned."""
    plain, origin = _plain(text)
    blanked = _ESCAPE.sub(lambda match: " " * len(match[0]), plain)
    taken = bytearray(len(plain))  # Marks what a finding or a record ID already covers.
    for match in _HEX_ID.finditer(plain):
        taken[match.start():match.end()] = b"\1" * (match.end() - match.start())
    found: list[tuple[int, int, str]] = []

    def add(start: int, end: int, placeholder: str) -> None:
        if not any(taken[start:end]):
            taken[start:end] = b"\1" * (end - start)
            found.append((start, end, placeholder))

    for pattern, placeholder in _secret_patterns():
        for match in pattern.finditer(plain):
            add(*match.span(), placeholder)
    for pattern, placeholder in _RULES:
        for match in pattern.finditer(blanked):
            add(*match.span("pii" if "pii" in pattern.groupindex else 0), placeholder)

    pieces, position = [], 0
    for start, end, placeholder in sorted(found):
        pieces += [text[position:origin[start]], placeholder]
        position = origin[end - 1] + 1
    return "".join(pieces) + text[position:], [placeholder for *_, placeholder in found]


def has_placeholder(text: str) -> bool:
    return any(placeholder in text for placeholder in PLACEHOLDERS)
