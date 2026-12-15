"""Conservative equality checks for a few Japanese constructions, without changing the original."""

import re

_TERM = r"[一-鿿ァ-ヶー々A-Za-z０-９0-9]{1,32}"
_RANGES = {
    "未満": r"に満たない|を下回る|未満の?",
    "以下": r"を超えない|以下の?",
    "以上": r"を下回らない|以上の?",
    "超": r"を超える|より大きい",
}


_DIGITS = str.maketrans("〇一二三四五六七八九", "0123456789")
_COUNT = re.compile(
    r"(?<![一二三四五六七八九十百千万億〇0-9])([一二三四五六七八九]?十[一二三四五六七八九]?|[一二三四五六七八九〇])(?=人|名|冊|個|枚|件|つ|回|分|時|日|本|箱|部|台|組|割|円|日目)"
)


def counted(m):
    raw = m[1].translate(_DIGITS)
    if "十" not in raw:
        return raw
    tens, ones = raw.split("十")
    return (tens or "1") + (ones or "0")


def quantity_form(text: str) -> str:
    # Keep the original wording inside a quotation or a code literal.
    if re.search(r"[「『“\x22\x60]", text):
        return text
    return _COUNT.sub(counted, text)


def quote_frame(s: str):
    # Keep exact quoted words, reporter, and reporting verb together.
    verb = r"(話した|言った|述べた|書いた|説明した|答えた|記した|報告した)"
    quote = r"(「[^「」]+」|『[^『』]+』)"
    left = re.fullmatch(f"({_TERM})(は|が)、?" + quote + r"と" + verb, s)
    right = re.fullmatch(quote + f"と、?({_TERM})(は|が)" + verb, s)
    if left:
        return left[1], left[2], left[3], left[4]
    if right:
        return right[2], right[3], right[1], right[4]
    return None


def case_frame(s: str):
    # Require one unambiguous predicate and the same marked arguments. Do not sort arbitrary words.
    if len(s) > 200 or re.search(r"[。「『」』\x22\n]|ただし|以外|なら|場合|のみ|だけ|前者|後者", s):
        return None
    m = re.fullmatch(r"([^はも、]{1,30}まで)、?(" + _TERM + ")も(" + _TERM + ")も([^、]+)", s)
    if m:
        return "both", *m.groups()
    m = re.fullmatch(
        r"(" + _TERM + ")と(" + _TERM + ")は(?:どちらも|いずれも)、?([^はも、]{1,30}まで)([^、]+)", s
    )
    if m:
        return "both", m[3], m[1], m[2], m[4]
    # A quantifier is bound to its full preceding restrictor, including relative clauses.
    m = re.fullmatch(r"([^、。]{1,50}(?:半数|全員|大半|過半数|\d+割|\d+%))が、?([^、。]+)", s)
    if m:
        return "quantified", m[1], m[2]
    m = re.fullmatch(
        r"([^、。]+)のは、?([^、。]{1,50}(?:半数|全員|大半|過半数|\d+割|\d+%))(?:だ|です|である)", s
    )
    if m:
        return "quantified", m[2], m[1]
    m = re.fullmatch(f"({_TERM})は({_TERM}付き)に(決まった|決定した)", s)
    if m:
        return "chosen", *m.groups()
    m = re.fullmatch(f"({_TERM}付き)で({_TERM})することに(決まった|決定した)", s)
    if m:
        return "chosen", m[2], m[1], m[3]
    if "は、" in s:
        topic, tail = s.split("は、", 1)
        m = re.fullmatch(f"({_TERM})が({_TERM})に(.+)", tail)
        if m:
            return "transfer", topic, m[1], m[2], m[3]
        m = re.fullmatch(f"({_TERM})に({_TERM})が(.+)", tail)
        if m:
            return "transfer", topic, m[2], m[1], m[3]
    m = re.fullmatch(r"(.{1,45})を([一-鿿ァ-ヶー々]{1,16}する)", s)
    if m:
        return "object", m[1], m[2]
    m = re.fullmatch(r"([一-鿿ァ-ヶー々]{1,16}する)のは、?(.{1,45})", s)
    if m:
        return "object", m[2], m[1]
    return None


def argument_move(topic: str, fronted: str) -> bool:
    # Limit topic-to-object reading to an inanimate item and a simple, unchanged predicate.
    if len(topic) + len(fronted) > 400 or re.search(
        r"[、。「」『』\n]|のみ|場合|限り|以外|条件|だけ", topic + fronted
    ):
        return False
    m = re.fullmatch(
        r"([^を]{0,32}(?:資料|楽譜|原稿|書類|図面|写真|図表|台本|送料|費用|部数|金額|数字|値|表|冊子|チケット|申込書))は"
        r"([^はがを]+(?:に|で))(渡した|配った|届けた|配布した|確かめた|調べた|使わない|使用しない|掲載しない)",
        topic,
    )
    if not m:
        return False
    return fronted in (m[2] + m[1] + "を" + m[3], m[2] + "は" + m[1] + "を" + m[3])


def explicit_same(a: str, b: str) -> bool:
    for parse in (quote_frame, case_frame):
        frame = parse(a)
        if frame is not None and frame == parse(b):
            return True
    if argument_move(a, b) or argument_move(b, a):
        return True
    if not re.search(r"[「『\x22]", a + b):

        def when(t):
            return re.sub(
                r"(開館|開演|開場|閉館|開店|開始|終了|提出|到着|期限|締切|受付|入館|発送)より(前|後)に",
                r"\1\2に",
                t,
            )

        if when(a) == when(b):
            return True
    return False


def reading(s: str):
    """Keep subject, direction, scope, connective and strict endpoints distinct."""
    if not s or len(s) > 300 or re.search(r"[「『“\x22\x60【】\n。]|(?:ただし|例外|または別)", s):
        return None
    for op, variants in _RANGES.items():
        m = re.fullmatch(
            r"([一-鿿ァ-ヶー々A-Za-z]{1,32}さ?)(?:が)?([0-9]+(?:\.[0-9]+)?(?:ミリ|キロ|センチ|秒|分|時間|人|枚|冊|件|円|個|回|%|[a-zA-Z]{1,5})?)"
            + "(?:"
            + variants
            + r")(.+)",
            s,
        )
        if m:
            return ("bound", op, *m.groups())
    # A single cleft putting emphasis on the subject. Do not reorder unmarked nouns.
    m = re.fullmatch(f"({_TERM})が({_TERM}(?:に|へ|を).+)", s)
    if m:
        return ("subject", m[1], m[2])
    m = re.fullmatch(f"({_TERM}(?:に|へ|を).+)のは({_TERM})(?:だ|です|である)", s)
    if m:
        return ("subject", m[2], m[1])
    m = re.fullmatch(f"({_TERM})(?:と|・)({_TERM})((?:には|では|については|の両方).+)", s)
    if m:
        return ("pair", *m.groups())
    # Explicitly inclusive disjunction only. Do not drop 一方だけ.
    m = re.fullmatch(
        f"({_TERM})(?:か|と|または)({_TERM})(?:の|のうち、?)"
        r"(?:少なくとも(?:どちらか)?一方|どちらか一方(?:または|もしくは)両方)"
        r"(?:なら|に当たれば|であれば)(.+)",
        s,
    )
    if m:
        return ("inclusive", *m.groups())
    m = re.fullmatch(f"({_TERM})を(?:禁じる|禁止する)のは({_TERM})(?:だけ|のみ)", s)
    if m:
        return ("forbid-only", m[1], m[2])
    m = re.fullmatch(f"({_TERM})(?:に限って|でのみ)({_TERM})(?:禁止|を禁止する|を禁じる)", s)
    if m:
        return ("forbid-only", m[2], m[1])
    return None


def paired_reference(a: str, b: str) -> bool:
    # Only one adjacent, unchanged pair. Never treat a general demonstrative as a named referent.
    if len(a) + len(b) > 800 or a.count("。") != 1 or b.count("。") != 1:
        return False
    intro, tail = a.split("。")
    other, end = b.split("。")
    if intro != other or re.search("[「『、」』・]", intro + tail + end):
        return False
    m = re.fullmatch(f"({_TERM})と({_TERM})(?:に|は|で|が|を)([^と。]+)", intro)
    if not m or m[1] == m[2]:
        return False
    for index, word in ((1, "前者"), (2, "後者")):
        name = m[index]
        if (
            re.fullmatch(f"(?:{_TERM}は)?{re.escape(name)}(?:に|へ|を|の|で).*", tail)
            and tail.count(name) == 1
            and word not in tail
            and tail.replace(name, word) == end
        ):
            return True
    return False


def cosmetic(a: str, b: str) -> bool:
    if not (a and b):
        return False
    style = r"太字|細字|斜体|ゴシック体|明朝体|太め|細め"
    pattern = re.compile(
        r"((?:見出し|タイトル|本文|脚注|小見出し)[はを].{0,72}?)("
        + style
        + r")((?:で|に)(?:記す|する|組む|表示する|印刷する|設定する))"
    )
    x, y = pattern.fullmatch(a), pattern.fullmatch(b)
    return bool(x and y and (x[1], x[3]) == (y[1], y[3]) and not re.search("意味|区別|示す|必須|のみ", x[1]))


def decoration(s: str) -> bool:
    return bool(
        re.fullmatch(
            r"(?:(?:冒頭|末尾|欄外|ページ下)の)?(?:飾り|飾り罫|区切り線|装飾)?[ ＊*―─━●◇◆■☆★〜＝・]+", s
        )
    )


def same_reading(a: str, b: str) -> bool:
    if a == b or cosmetic(a, b) or explicit_same(a, b):
        return True
    if not a or not b:
        return False
    ra = reading(a)
    return (ra is not None and ra == reading(b)) or paired_reference(a, b) or paired_reference(b, a)
