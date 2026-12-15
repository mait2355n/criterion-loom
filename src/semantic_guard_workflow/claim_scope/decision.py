"""Parse bounded Japanese decision clauses into attributed, dated frames.

This is a countercheck on an input assertion. The caller's sign is not an
input to the parser. Only Lean's replay determines which choices survive.
"""

from __future__ import annotations

import re

from . import engine
from .validation import check

ADOPTION = {"accept", "approved", "approve", "adopt", "reject", "decline"}
REFUSAL = {"reject", "decline"}
QUOTED = re.compile(r"「[^「」]*」|『[^『』]*』|“[^“”]*”")
IDENTIFIER = r"[A-Za-z][A-Za-z0-9_.-]{0,63}"
NUM = r"[0-9０-９一二三四五六七八九十百]+"
PROPOSAL = r"(?:提案|案|文案|候補|計画案|選択肢)"
PERSON = r"(?:私|僕|わたし|ぼく|アタシ|自分)"
LABEL = re.compile(r"(?<![A-Za-z0-9_.-])(" + IDENTIFIER + r")(?![A-Za-z0-9_.-])")
VERSION = re.compile(r"(?:の)?第(" + NUM + r")版")
ORDINAL = re.compile(r"(?:第(" + NUM + r")|(" + NUM + r")(?:つ目|番目|件目|個目)|最初|一番目|前者|後者)")
NEG = re.compile(
    r"(?:外す|外した|使わない|使わなかった|やめる|やめた|採ら(?:ない|なかった)|採りません(?:でした)?|(?:採用|承認|採択|受理)し(?:ない|なかった|ません(?:でした)?)|不採用(?:にする|にした|だ|とする|とした|です)?|却下(?:する|だ|した|します|しました)?|反対(?:する|だ|します)?|退ける|退けた|拒否する|見送(?:る|った)|認めない|受け入れない|選ばない)$"
)
POS = re.compile(
    r"(?:採る|採ります|採った|採りました|(?:採用|承認|採択)(?:する|した|します|しました|にする|にした|だ|とする|とした|です)?|賛成(?:する|だ|します)?|受け入れる|受け入れた|可決する|選ぶ|選んだ|使う|使った)$"
)
PAST = r"(?:昨日|きのう|先日|その時|当時|以前|前回|先週|先月|今朝|さっき|先ほど|昨夜|一昨日|当初|前に)"
PRESENT = r"(?:本日|今日|きょう|今も|現在|現時点|今回|今|ここで|この場で)"
VOICE = re.compile(
    r"^(?:(?:私|うち)の)?(?:上司|同僚|先方|他の人|別人|彼女?|担当者|相手|君|あなた|アナタ|AI|第三者|部長|先生|先輩|後輩|父|母|妹|弟|兄|姉|家族|友達|友人|[^、。]{1,14}さん)(?:は|が|の|も|には|いわく|曰く)"
)
INTRO = re.compile(
    r"^(?:ごめん[、, ]|すみません[、, ]|でも[、, ]|だけど[、, ]|けれど[、, ]|先に|いや[、, ]|うん[、, ]|やっぱり|考え直したけど|では|じゃあ|逆に|結果にかかわらず|結果に関わらず|そして|それから|また|続いて|なお|まず|次に|最後に|結論として|結局|改めて|試験用には|試験用に|今回の試験では|"
    + PERSON
    + r"(?:自身)?(?:の判断では|としては|は|が|も)|(?:"
    + PAST
    + "|"
    + PRESENT
    + r")(?:の時点で|も|は|から|には|に)?)[、, ]*"
)
CORRECTION = re.compile(
    r"^(?:(?:先ほど|さっき|前|直前|先|今)の(?:判断|発言|決定|結論|採否|答え|返事|表明|文)を)?(?:訂正|修正|言い直し|撤回して訂正)(?:する|します|した|して|すると)?(?:[、,。:： ]+|$)"
)
CANCEL = re.compile(
    r"(?:撤回(?:する|した|します|しました)?|取り消(?:す|した|します|しました)|取消(?:す|した|します)?|取り下げ(?:る|た|ます|ました)|白紙に戻(?:す|した|します))$"
)
KEEP = re.compile(
    r"(?:(?:維持|継続|踏襲)(?:する|します|した)?|変えない|変更しない|そのまま(?:にする|だ|です)?|変わらない|同じ(?:だ|です)?)$"
)
HOLD = re.compile(
    r"(?:保留|未定|未決|決めていない|決めない|決めかね|まだ決め|決定していない|判断していない|白紙|無効|なしにする)"
)
RISK = re.compile(
    r"撤回|取り消|取り下げ|取消|訂正|白紙|なかったこと|見直|変更|維持|差し替|修正|言い直|やめ|取り違|誤り|間違|なしに|例文|下書き|草案|仮定|冗談|引用|承認|未定|保留|未決|結論|決定|判断|採否|決め|[A-Za-z0-9](?:案(?:で|に|は|も|を)|でい[こく]|に(?:する|しない|した))|外す|使わない|使う|採[らる用]|不採用|却下|賛成|反対|見送"
)
NOT_SPEECH = re.compile(
    r"^(?:仮に|仮の|もし|例えば|たとえば)|(?:場合|なら(?:ば)?[、,]|たら[、,]|かもしれ|という仮定|例文|そうだ|らしい|だろう|予定|つもり|ほしい|ください|べき|と思う|という案|と聞いた|と語った|と書いた|と言った|[?？])"
)
DISCLAIM = re.compile(
    r"(?:下書き|例文|冗談|仮定|草案|書いただけ|引用しただけ|誤記|間違い|嘘|他人の意見|例に過ぎ|まだ決めて|採否は未定|と決めたわけではない)"
)
BIND = re.compile(
    r"(?:その|この|あの|さきほどの|前の|直前の|さっきの|先ほどの|今の|先の|昨日の|前回の)?(?:採否|結論|判断|決定|発言|回答|返事|選択|考え|方針)"
)
DELIMS = {"「": "」", "『": "』", "“": "”", "（": "）", "(": ")", '"': '"'}


def segments(text):
    """Do not split on punctuation inside a quote. Keep code point offsets."""
    stack = []
    start = 0
    for i, ch in enumerate(text):
        if stack and stack[-1] == ch:
            stack.pop()
        elif ch in DELIMS:
            stack.append(DELIMS[ch])
        if not stack and ch in "。！？!?\n；;":
            if text[start : i + 1].strip():
                yield start, i + 1
            start = i + 1
    if text[start:].strip():
        yield start, len(text)


def number(raw):
    import unicodedata

    from .grounding import number as parse

    return parse(unicodedata.normalize("NFKC", raw))


def intro(raw):
    current = raw.strip().rstrip("。！!；;").strip()
    current = re.sub(r"(?:んだ|のだ|だ)?(?:よ|ね)$", "", current)
    # Strip only recognized introductory phrases. An arbitrary prefix
    # can identify a different author, condition, version or beneficiary.
    while match := INTRO.match(current):
        if current[match.end() :].startswith("の"):
            break
        current = current[match.end() :].lstrip()
    return current


def subjects(fragment):
    return list(dict.fromkeys(LABEL.findall(fragment)))


def labels(fragment):
    """Parse a list with shared predicate, without accepting a subpart of p."""
    names = subjects(fragment)
    if not names or len(names) > 16:
        return []
    rest = fragment
    for i, name in enumerate(names):
        exam = re.match(r"^(?:" + PROPOSAL + r"\s*)?[「『“]?" + re.escape(name) + r"[」』”]?(?:案)?", rest)
        if not exam:
            return []
        rest = rest[exam.end() :].strip()
        if i < len(names) - 1:
            sep = re.match(r"(?:も|と|及び|および|ならびに|、|,)[、, ]*", rest)
            if not sep:
                return []
            rest = rest[sep.end() :]
    if not re.fullmatch(
        r"(?:のほう|の方|そのもの|自体|の両方|の双方|の二案|の二つ)?(?:だけ|のみ)?(?:を|は|に|も|とも|ともに|をともに|については|に関しては)?[、, ]*(?:両方とも|両方|どちらも|いずれも|正式に|今は|今回|今回は|そのまま|やはり|ここで|明確に|実際に)?",
        rest,
    ):
        return []
    return names


def declarations(value):
    phrase = re.sub(r"のは(?:今回|今日|今|現在)(?:だ|です)$", "", value)
    phrase = re.sub(r"(?:こと(?:を|は|に)|と)(?:決め(?:た|る|ました)|決定(?:する|した|しました))$", "", phrase)
    phrase = (
        re.sub(r"(?:ことにした|とする)$", "", phrase)
        if re.search(r"(?:採る|採らない|使う|使わない|見送る|外す)ことにした", phrase)
        else phrase
    )
    decided = re.fullmatch(r"(.+?)(?:に決めた|の採用だけ決めた)", phrase)
    if decided and labels(decided[1]):
        return labels(decided[1]), "support"
    informal = re.fullmatch(r"(.+?)(?:で(?:いく|行く|進める|決まり)|に(?:した|する|します))", phrase)
    if informal and labels(informal[1]):
        return labels(informal[1]), "support"
    if (refuse := re.fullmatch(r"(.+?)に(?:しない|しません|しなかった)", phrase)) and labels(refuse[1]):
        return labels(refuse[1]), "exclude"
    m = NEG.search(phrase)
    sign = "exclude"
    if not m:
        m = POS.search(phrase)
        sign = "support"
    if not m:
        return [], ""
    refs = labels(phrase[: m.start()].strip())
    return refs, sign


def target(fragment):
    prefix = fragment.strip().strip("、,")
    if prefix.endswith(("を", "は", "も", "に")):
        prefix = prefix[:-1].strip()
    if prefix in {"それ", "あれ", "これ", "今の", "その件", "直前の", "さっきの"}:
        return "", 0, ""
    order = ORDINAL.match(prefix)
    if order:
        n = number(order[1] or order[2]) if order[1] or order[2] else (2 if order[0] == "後者" else 1)
        prefix = prefix[order.end() :].removeprefix("の").strip()
        if not n:
            return None
    else:
        n = 0
    prefix = re.sub(r"^(?:先ほど|昨日|さっき|本日|今日|先|以前|直前|最初|今)の", "", prefix)
    m = re.fullmatch(
        r"(?:(?:"
        + PROPOSAL
        + r")?\s*("
        + IDENTIFIER
        + r")(?:案)?(?:についての|に対する|を巡る|に関する|の|について)?\s*)?(?:(採用|不採用)(?:の)?)?(?:"
        + BIND.pattern
        + r")?(?:だけ|のみ)?",
        prefix,
    )
    if not m or not (n or prefix):
        return None
    return m[1] or "", n, {"採用": "support", "不採用": "exclude"}.get(m[2], "")


def mentioned_speaker(raw, offset):
    """Locate a named source outside the quotation. Never resolve an identity."""
    person = PERSON_OTHER + r"|担当者|先方|AI|第三者|店長|上長|代表|[一-龥]{1,6}|[ァ-ヿー]{2,12}"
    before = re.match(
        r"\s*(?:(?:"
        + PRESENT
        + "|"
        + PAST
        + r")[、, ]*)?(?:私の|僕の)?("
        + person
        + r")(?:は|が|には)[、, ]*[「『“]",
        raw,
    )
    after = re.search(
        r"[」』”](?:っていうのが|というのが|って言ったのは|と言ったのは)("
        + person
        + r")(?:の(?:意見|言葉|発言|判断|結論)|だ|です|[よね。])",
        raw,
    )
    printed = before or after
    if not printed or re.fullmatch(PRESENT + "|" + PAST + "|" + PERSON, printed[1]):
        return None
    return {"start": offset + printed.start(1), "stop": offset + printed.end(1), "exact": printed[1]}


def frame(
    source,
    a,
    b,
    raw,
    op,
    subject="",
    sign="",
    voice="self",
    period="current",
    version=0,
    ordinal=0,
    immediate=False,
    label=None,
):
    name = mentioned_speaker(raw, a) if voice in ("quotation", "other") else None
    return {
        "source": source,
        **({"reported_by": name} if name else {}),
        "start": a,
        "stop": b,
        "exact": raw,
        "op": op,
        "voice": voice,
        "subject": subject,
        "sign": sign,
        "period": period,
        "version": version,
        "ordinal": ordinal,
        "immediate": immediate,
        **({"label": label} if label else {}),
    }


JOIN = re.compile(
    r"(使って|使い|採用し|採り|採らず|採用せず|不採用|採用|採らない|採る|採用しないが|採らないが|採用したが|採ったが)[、,]\s*(?=(?:"
    + PROPOSAL
    + r")?\s*"
    + IDENTIFIER
    + r"(?:案)?(?:を|は|も|に))"
)
JOIN_VERBS = {
    "使って": "使う",
    "使い": "使う",
    "採用し": "採用する",
    "採り": "採る",
    "採らず": "採らない",
    "採用せず": "採用しない",
    "採用しないが": "採用しない",
    "採らないが": "採らない",
    "採用したが": "採用した",
    "採ったが": "採った",
}
ATTRIBUTED = re.compile(
    r"(?:[^「『“。]{1,28}?(?:さん[がは]|[がは]|の(?:判断|結論|決定|意見|発言)[はが]))?"
    r"[「『“]([^「」『』“”]+)[」』”](?:だった|だ|です|と(?:言った|述べた|書いた|明言した|言ってた|言っていた|記録にある|記されている|説明した|決めた)|"
    r"って(?:言った|言ってた|言っていた|言われた|言ってる|いうのが[^「」『』、。]{1,16}の(?:意見|判断|結論|提案)(?:だ|ね)?)?)?"
)
RATIFY = re.compile(
    r"(?:(?:それ|これ)(?:で(?:いく|行く|進める)|に決めた)|同じ(?:判断|結論|決定)(?:だ|です)?|(?:その|この)(?:意見|結論|判断|決定|案)(?:で(?:いく|行く|進める)|に(?:する|した|決める))|そう決めた(?:んだ)?|(?:同じ|同様の)(?:判断|決定|結論)にした|"
    + PERSON
    + r"(?:が|は)そう決めた(?:んだ)?|(?:これ|それ|以上)が"
    + PERSON
    + r"の(?:結論|判断|決定)(?:だ|です)|"
    r"(?:これ|それ)は" + PERSON + r"が(?:今回|今日)?(?:下した|した)(?:決定|判断)だ|"
    r"(?:その|この)(?:結論|判断|決定)(?:を採る|に決めた|を採用する|を支持する|に賛成する|を採択する))"
)
PARTIAL = re.compile(
    r"(?:の(?:見出し|題名|表記|形式|体裁|配色|一部|挿絵|表紙|レイアウト|名前)|だけの(?:変更|修正))(?:だけ|のみ)?(?:は|を|が)"
)
REFRAIN = re.compile(r"(?:撤回し|取り消さ|取り下げ|変更し)(?:ない|ません|なかった)$")
FUTURE = re.compile(r"^(?:明日|次回|来週|来月|将来)|のは(?:次回|明日|来週|来月)(?:だ|です)$")


def units(text):
    for a, b in segments(text):
        sentence = text[a:b]
        # Modal, quoted and reported predicates can govern the entire
        # coordination. Only split unambiguously direct declarations.
        if not (
            NOT_SPEECH.search(sentence)
            or any(x in sentence for x in DELIMS)
            or VOICE.match(sentence.strip())
            or re.search("と言|と述|らしい|が決め|たら|れば|なら", sentence)
        ):
            for join in JOIN.finditer(text, a, b):
                normalized = text[a : join.start()] + JOIN_VERBS.get(join[1], join[1])
                if not declarations(intro(normalized))[0]:
                    break
                yield a, join.end(), normalized
                a = join.end()
        yield a, b, text[a:b]


INTRODUCES = re.compile(
    r"(?:以下|次(?:の文)?|これから|ここから|ここで紹介するの|今から読むの)(?:は|を|が|も)?"
    r"[^。！？?\n]{0,32}(?:の発言|の決定|の判断|の話|の主張|例文|引用|仮定|読み上げ|想定|見本|下書き)|"
    r"(?:が|は)こう(?:言った|答えた|決めた|書いた|述べた)|とのことだ"
)
RETRO = re.compile(
    r"^(?:これ|それ|今の|前の|直前の|先の|以上|さっきの|先ほどの|ここまで)(?:は|が|のは|の(?:発言|言葉|引用|話|一文|文|説明|判断|結論)は)"
    r"(?:あくまで|単なる|ただの)?(?:.{0,20}?(?:の(?:言葉|発言|意見|判断|結論|原案|台詞|案|決定|説明|引用|例)|が(?:言った|述べた|決めた|書いた))|"
    r"例|例文|引用|仮定|下書き|仮の話|想定|たとえ話|冗談|伝聞|仮案|私の(?:意見|結論|判断|発言|言葉|決定)(?:では|じゃ)ない)"
)
FOCUS = re.compile(
    r"^(?:今回|今|ここで|本日)(?:、)?(?:決める|決めたい|判断する|検討する)のは(?:提案)?(?:("
    + IDENTIFIER
    + r")(?:の)?(?:第("
    + NUM
    + r")版の)?)?([^、。]{1,16}?)(?:での利用|利用|の扱い|の案|での採否|のほう|の方)(?:だ|です)?$"
)
LOCATION = re.compile(r"^([^「」『』。！？、，,]{1,16}?)(?:での採否は|での判断は|においては|では|には|にも)(.*)$")


LIMITATION = re.compile(
    r"(?:ただし|但し|もっとも|前提は|条件は|というのは|といっても|条件付き|例として|に限る|"
    r"(?:場合|とき|限り|時|条件|承認後|成立後|前提)(?:に|だ|だけ|の話|で|です|とする|なら)|"
    r"と仮定|と仮に|という例|の例だ|練習用|例示|実際は未決|まだ決定では|とは決めて|取り消したわけでは)"
)
SELF_CONFIRMATION = re.compile(
    r"(?:これ|それ|今の|前の)(?:は|が|は確かに|のは)"
    + PERSON
    + r"(?:自身)?の(?:判断|結論|決定|発言|言葉)(?:だ|です)?$"
)
SCOPE_TITLE = re.compile(
    r"^(?:今回は|今日(?:は)?|今は)([^「」『』。、，,]{1,16})の(?:採否|扱い|案)を決める(?:よ|ね)?$"
)
PURPOSE_CHOICE = re.compile(
    r"([^「」『』。、，,]{1,18})には(?:採った|採用した|採らなかった|採用しなかった)(?:提案)?("
    + IDENTIFIER
    + r")を[、，, ]+([^「」『』。、，,]{1,18})に(?:は|も)(.+)$"
)


# The mapping itself does not select a proposal. Retain both bindings,
# then let Lean check the choice and any explicit reference to the other.
TAG = r"[一-龥ぁ-ゖァ-ヶー々]{1,14}?(?:札|カード|ラベル|印|記号|箱|紙|番号|選択肢|方|ほう|案)"
MAPPING = re.compile(
    r"(" + TAG + r")(?:は|が)(?:提案)?(" + IDENTIFIER + r")(?:案)?(?:で|、)[、, ]*"
    r"(" + TAG + r")(?:は|が)(?:提案)?(" + IDENTIFIER + r")(?:案)?(?:だ|です)?"
)
ALTERNATIVE = re.compile(r"(?:もう(?:一方|片方|ひとつ|一つ)|残り(?:の一つ|の案)?|他の方|他方)(.+)")
PREFACE_NOUN = re.compile(
    r"^(?:(" + PAST + r"|" + PRESENT + r")の)?"
    r"((?:(?:新しい|新|今度の|次の|今回の|最終|正式|当日|暫定|仮の|大きい|小さい))?"
    r"(?:表紙|見出し|表題|看板|紙面|題名|写真|挿絵|レイアウト|原稿|本文|印刷|配色|意匠|デザイン|配置|ロゴ|"
    r"本番用|本番|見本|本採用|試し刷り|試験|試作|練習|公開版|実装|会場|日程|予定表|会議|企画|献立|行き先|名前|タイトル))"
    r"(?:には|にも|では|でも|に|は|も)[、, ]*(.*)$"
)
CONCESSION = re.compile(
    r"^(?:(?:まだ)?(?:返事|連絡|結果|回答)(?:が|は)(?:来て|出て|届いて|決まって)(?:い)?ない|"
    r"迷った|考えた|悩んだ|見た|確認した)(?:けど|けれど|けれども|が)[、, ]+(.+)"
)
CHANGE_MIND = re.compile(
    r"^(?:(?:あ|あっ|いや)[、, ]*)?(?:(?:ごめん|すみません)[、, ]*)?"
    r"(?:今の|直前の|さっきの)(?:は|発言は|判断は)(?:言い間違い|間違い|誤り|勘違い)(?:だ|です|だった)?$"
)
PERSON_OTHER = r"(?:先輩|後輩|同僚|上司|部長|先生|父|母|姉|兄|妹|弟|家族|友人|友達|相手|彼女?|[^、。]{1,8}さん)"
INSIST = re.compile(r"(?:やはり|やっぱり)?(?:" + PERSON_OTHER + r"の言う(?:とおり|通り))[、, ]+(.+)")
MY_DECISION = re.compile(
    r"^(?:さっき|先ほど|先程|先|今|最初|私|自分)の(?:私の|自分の)?(?:決定|判断|結論|選択)(?:は|を)?(?:変えない|そのまま|維持する|変更しない)$"
)
RENEW = re.compile(r"(?:それ|その案|同じ案)(?:に(?:決めた|した|する)|で(?:いく|行く|進める))")


OWN_WORDS = re.compile(
    r"(?:(?P<self>" + PERSON + r")(?:が|は))?[「『“](?P<words>[^「」『』“”]+)[」』”]"
    r"(?:(?:って|と)(?:言った|決めた|決定した)のは" + PERSON + r"(?:だ|です)?|"
    r"(?(self)と(?:決めた|決定した)のは(?P<when>" + PAST + "|" + PRESENT + r")(?:だ|です)?|(?!)"
    r"))[よね]?"
)
RETOLD = re.compile(
    r"(?:" + PERSON + r"(?:が|は))?([^。、「」『』!?？]+)と(?:言った|決めた)(?:けど|けれども?|が)[、，, ]*"
    r"(?:今の|その発言|その判断|その決定)(?:は|を)(?:撤回する|取り消す|撤回した|取り消した)[よね]?"
)
FOLLOW_ADVICE = re.compile(r"(?:" + PERSON_OTHER + r")(?:に従って|の意見に従い|に賛同して)[、，, ]*(.+)")

PAST_UNDECIDED = re.compile(
    r"(?:"
    + PAST
    + r"|朝|午前中|さっき)(?:の時点では|は|には)[、, ]*(?:まだ)?(?:決めてい?なかった|考え中だった|未定だった|保留だった)[よね]*$"
)
EARLIER_WORDS = re.compile(
    r"(?:"
    + PAST
    + r")(?:は|に|も)?[、, ]*([^、,。！？?「」『』]+?)(?:って|と)(?:言った|返事した|答えた|決めた)[よね]*$"
)
SET_ASIDE = re.compile(
    r"(?:提案)?("
    + IDENTIFIER
    + r")(?:案)?(?:のほう|の方)?(?:は|を|については)(?:まだ)?(?:決めてい?なかった|決めてい?ない|検討中|考え中)(?:だ|です)?$"
)
SWITCH_TARGET = re.compile(
    r"(?:外す|見送る|採らない|採用しない)のは(?:提案)?(" + IDENTIFIER + r")(?:案)?(?:のほう|の方)?(?:だ|です)?$"
)
OTHER_EDITION = re.compile(
    r"(初版|旧版|前版|新版|改訂版)(?:では|で|に)(?:使った|採った|見送った|外した|採用した|採用しなかった)"
    r"(?:提案)?(" + IDENTIFIER + r")(?:案)?(?:は|を)[、，, ]*(初版|旧版|前版|新版|改訂版)(?:では|には|で)(.+)$"
)


def parse(text, source=0, offset=0):
    """Recognize surface forms only. No assumed subject, sign or label."""
    result = []
    waiting = False
    focus = None
    for left, right, fragment in units(text):
        raw = text[left:right]
        s = fragment.strip().rstrip("。！!；;").strip()
        versions = VERSION.findall(s)
        version = number(versions[0]) if len(versions) == 1 else 0
        phrase = intro(VERSION.sub("", s))
        period = "past" if re.search(PAST, s[: max(0, len(s) - len(phrase))]) else "current"
        ids = subjects(s)

        def emit(op, *args, location=(offset + left, offset + right, raw), when=period, **kwargs):
            kwargs.setdefault("period", when)
            result.append(frame(source, *location, op, *args, **kwargs))

        def unresolved(refs=ids, add=emit):
            for ref in refs or [""]:
                add("hold", ref)

        if (
            not ids
            and re.fullmatch(
                r"(?:(?:先|今|以前|さっき|先ほど|直前|最初|[一二三四五六七八九十0-9０-９]+(?:つ目|番目))の|この|その)?"
                r"(?:説明|定義|語義|読み方|解釈|意味)(?:だけ|のみ)?(?:は|を)?"
                r"(?:撤回|取り消|訂正|取り下げ|変更|修正).{0,10}",
                s,
            )
            and any(re.search(r"開いて(?:い)?る|語義|意味|定義", f["exact"]) for f in result)
        ):
            emit("mention", voice="definition")
            continue
        if PAST_UNDECIDED.fullmatch(s):
            emit("mention", voice="past", period="past")
            continue
        if past_words := EARLIER_WORDS.fullmatch(s):
            refs, said = declarations(intro(past_words[1]))
            if len(refs) == 1 and not NOT_SPEECH.search(past_words[1]):
                emit("vote", refs[0], said, version=version, period="past")
            else:
                unresolved()
            continue
        if result and (shift := SWITCH_TARGET.fullmatch(phrase)):
            # Keep the old exclusion and the changed member distinct.
            emit("retarget", shift[1], "exclude", version=version)
            continue
        if result and (pending := SET_ASIDE.fullmatch(phrase)):
            emit("suspend", pending[1], version=version)
            continue
        if (
            focus
            and not focus[0]
            and (rel := OTHER_EDITION.fullmatch(phrase))
            and not VOICE.match(s)
            and not NOT_SPEECH.search(s)
        ):
            refs, sign = declarations("itemは" + rel[4])
            if refs == ["item"] and rel[1] != focus[2] and rel[3] == focus[2]:
                emit("scoped", rel[2], sign, version=version, label=focus[2])
            else:
                emit("hold", rel[2])
            continue
        if INTRODUCES.search(s):
            emit("preface", voice="reported")
            continue
        if result and result[-1]["op"] == "preface":
            emit("report", voice="other")
            continue
        if SELF_CONFIRMATION.fullmatch(s) and result and result[-1]["op"] == "vote":
            emit("aside")
            continue
        if re.match(
            r"^(?:今のは|これ[はが]|それ[はが]|さっきのは|前のは|直前の(?:文|発言)は|以上は)(?:[^。？]{0,24}の(?:話|読み上げ|引用|伝言|例)|質問|仮の話|思考実験|冗談|伝聞|例示|誰かの|仮説)",
            s,
        ):
            if (
                result
                and result[-1]["op"] == "vote"
                and (len(result) < 2 or result[-1]["start"] != result[-2]["start"])
            ):
                emit("reattribute", result[-1]["subject"])
            else:
                emit("hold")
            continue
        # A pair of explicitly introduced names. Resolve neither by a
        # substring of an identifier nor by positional guessing.
        if not focus and not waiting and not version and (named := MAPPING.fullmatch(phrase)):
            for j in (1, 3):
                emit("name", named[j + 1], label=named[j])
            continue
        aliases = [f["label"] for f in result if f["op"] == "name"]
        if aliases and not waiting:
            value = next((name for name in aliases if phrase.startswith(name)), None)
            if value is not None:
                rest = phrase[len(value) :]
                found, sign = declarations("item案" + rest)
                if found == ["item"]:
                    emit("choose", sign=sign, version=version, label=value)
                else:
                    emit("hold")
                continue
            if other := ALTERNATIVE.fullmatch(phrase):
                names, sign = declarations("item案" + other[1])
                if names == ["item"] and result[-1]["op"] == "choose":
                    emit("other", sign=sign, version=version, label=result[-1]["label"])
                else:
                    emit("hold")
                continue
        if CHANGE_MIND.fullmatch(s) and result:
            if waiting or result[-1]["op"] not in ("vote", "decide", "revise", "adopt"):
                emit("hold")
            else:
                waiting = True
                emit("marker", result[-1]["subject"], version=result[-1]["version"])
            continue
        if result and LIMITATION.search(s) and not VOICE.match(phrase):
            # An afterthought may qualify a preceding apparently direct choice.
            # Never turn the conditional into a firm decision.
            if len(ids) == 1:
                emit("hold", ids[0])
            else:
                emit("hold")
            continue
        if RETRO.search(s) and not re.search(
            r"^(?:これ|それ)が" + PERSON + r"の(?:結論|判断|決定)(?:だ|です)$", s
        ):
            if (
                result
                and result[-1]["op"] == "vote"
                and (len(result) < 2 or result[-1]["start"] != result[-2]["start"])
            ):
                emit("reattribute", result[-1]["subject"])
            else:
                emit("hold")
            continue
        # A speaker can identify their own decision after a quotation. A
        # quoted first-person pronoun is not such an identification.
        if own := OWN_WORDS.fullmatch(s):
            words = own["words"].rstrip("。！!")
            choice, direction = declarations(intro(words))
            when = own["when"]
            here = (
                (when and re.fullmatch(PRESENT, when))
                or re.match(PRESENT, words)
                or (not when and re.search(r"(?:って|と)(?:決めた|決定した)のは", s))
            )
            if (
                len(choice) == 1
                and not NOT_SPEECH.search(words)
                and not DISCLAIM.search(words)
                and not re.match(PAST, words)
                and here
                and not (when and re.fullmatch(PAST, when))
            ):
                emit("quote", choice[0], direction, voice="quotation", version=version)
                emit("adopt", choice[0], direction, version=version)
            else:
                emit("mention", voice="quotation")
            continue
        # "I said ... but I take that back" records both speech acts.
        if cancelled := RETOLD.fullmatch(s):
            refs, said = declarations(intro(cancelled[1]))
            if len(refs) == 1 and not NOT_SPEECH.search(cancelled[1]):
                emit("vote", refs[0], said, version=version, period="past")
                emit("cancel", refs[0], said, version=version, immediate=True, period="current")
            else:
                unresolved()
            continue
        if not ids and re.fullmatch(
            r"[^「」『』。、，,]{1,12}(?:の案|の候補|の件)(?:は|を)?[、，, ]*(?:決めた|決めました)[よね]?", s
        ):
            emit("aside")
            continue
        if focus and not focus[0] and not NOT_SPEECH.search(s) and len(ids) == 1:
            # A declared purpose or edition is part of the premise. A
            # use outside it is not the proposition being checked.
            specific = re.fullmatch(r"([^、。]{1,16}?)(?:に|には|では)(.+)", phrase)
            if specific and specific[1] == focus[2] and not VOICE.match(s):
                refs, sign = declarations(specific[2])
                if refs == ids:
                    emit("scoped", refs[0], sign, version=version, label=focus[2])
                    continue
        heading = FOCUS.fullmatch(s.rstrip("よね"))
        if heading:
            focus = (heading[1] or "", number(heading[2]) if heading[2] else 0, heading[3])
            emit("topic", focus[0], version=focus[1])
            continue
        if title := SCOPE_TITLE.fullmatch(s):
            focus = ("", 0, title[1])
            emit("topic")
            continue
        if focus and not focus[0] and not NOT_SPEECH.search(s) and not VOICE.match(s):
            contrast = PURPOSE_CHOICE.fullmatch(s)
            if contrast and contrast[1] != focus[2] and contrast[3] == focus[2]:
                names, sign = declarations("itemを" + contrast[4])
                if names == ["item"]:
                    emit("scoped", contrast[2], sign)
                    continue
            past_scope = re.fullmatch(
                r"(?:" + PROPOSAL + r")?(" + IDENTIFIER + r")の(旧版|前版|原版)(?:は|を)(.+)", s
            )
            if past_scope and focus[2] in {"新版", "最新版", "改訂版"}:
                names, sign = declarations("itemは" + past_scope[3])
                if names == ["item"]:
                    focus = (past_scope[1], 0, focus[2])
                    emit("mention", focus[0], voice="outside")
                    continue
        if focus and focus[0] and phrase.startswith(focus[2]) and not NOT_SPEECH.search(s):
            scoped_value = phrase[len(focus[2]) :]
            refs, sign = declarations("item" + scoped_value)
            if refs == ["item"]:
                emit("scoped", focus[0], sign, version=focus[1])
                continue
        if focus and (location := LOCATION.fullmatch(s)) and not NOT_SPEECH.search(s):
            if location[1] == focus[2]:
                refs, sign = declarations("subject" + location[2])
                if refs == ["subject"] and focus[0] and (not version or version == focus[1]):
                    emit("scoped", focus[0], sign, version=focus[1])
                else:
                    emit("hold", focus[0])
            else:
                emit("mention", voice="outside", version=version)
            continue
        if FUTURE.search(phrase):
            emit("mention", voice="future")
            continue
        topic = re.fullmatch(
            r"(?:"
            + PROPOSAL
            + r")?("
            + IDENTIFIER
            + r")の(?:件|採否|扱い)(?:について|だけど|だが)?[、, ]*(?:ずっと|少し|いろいろ)?(?:迷ってた|迷っていた|考えていた|検討した|悩んだ)?",
            phrase,
        )
        if topic:
            emit("topic", topic[1], version=version)
            continue
        question = re.fullmatch(
            r"(?:"
            + PROPOSAL
            + r")?("
            + IDENTIFIER
            + r")(?:を|は)(採用する|採る|採らない|不採用にする)(?:かって|の|か)?[?？]",
            phrase,
        )
        if question:
            emit(
                "question",
                question[1],
                "support" if question[2] in ("採用する", "採る") else "exclude",
                voice="question",
                version=version,
            )
            continue
        if ATTRIBUTED.fullmatch(phrase) and not re.search(r"(?:もし|仮に|なら|例えば|例文|下書き|仮定)", phrase):
            content = ATTRIBUTED.fullmatch(phrase)[1]
            # Volitional invitations are eligible only as reported proposals.
            names, sign = declarations(re.sub(r"で(?:いこう|行こう)$", "でいく", intro(content)))
            if len(names) == 1:
                emit("quote", names[0], sign, voice="quotation", version=version)
                continue
        foreign = VOICE.match(phrase) and not INSIST.fullmatch(phrase)
        if waiting and (foreign or NOT_SPEECH.search(s)):
            emit("hold")
            waiting = False
        if foreign:
            emit("report", voice="other")
            continue
        # A literal "even if" / "irrespective of" is distinct from a
        # condition precedent. Only a stated decision follows the qualifier.
        independent = re.fullmatch(
            r"[^「『、，,。？!]{1,24}?(?:なくても|にかかわらず|に関係なく)[、, ]*(.+(?:と決めた|と決定した|ことにした))",
            phrase,
        )
        if independent and not LABEL.search(phrase[: independent.start(1)]):
            phrase = intro(independent[1])
        if re.search(r"(?:たら|れば|なら)[、, ]*", s) and not re.search(r"[?？]", s):
            cond = re.fullmatch(r"(.{2,32}?た)ら[、, ]*(.+)", s)
            names, sign = declarations(cond[2]) if cond else ([], "")
            if len(names) == 1 and not NOT_SPEECH.search(cond[2]):
                emit("condition", names[0], sign, voice="conditional", version=version)
            elif (cond := re.fullmatch(r"(.{2,32}?)なら[、, ]*(.+)", s)) and len(
                (decl := declarations(cond[2]))[0]
            ) == 1:
                emit("condition", decl[0][0], decl[1], voice="conditional", version=version)
            else:
                emit("mention", voice="conditional")
            continue
        if NOT_SPEECH.search(s) or (versions and not version):
            if DISCLAIM.search(s) and result:
                unresolved()
            else:
                emit("mention", voice="conditional")
            continue
        # Keep an expressed purpose and its time on the frame. Refrain
        # from discarding arbitrary phrases before a proposal identifier,
        # since they might name someone else or introduce a condition.
        if not focus and (context := PREFACE_NOUN.fullmatch(phrase)):
            if context[1]:
                period = "past" if re.fullmatch(PAST, context[1]) else "current"
            purpose = context[2]
            if purpose.startswith(("試", "仮", "見本", "練習", "暫定")) and period != "past":
                emit("mention", voice="outside", label=purpose)
                continue
            phrase = intro(context[3])
        else:
            purpose = None
        if head := re.fullmatch(r"(?:今日|今回|きょう|本日)の(?:案|候補|採用案|選択)は[、，, ]*(.+)", phrase):
            phrase = intro(head[1])
        if agree := CONCESSION.fullmatch(phrase):
            phrase = intro(agree[1])
            if re.match(PRESENT, agree[1]):
                period = "current"
        if RENEW.fullmatch(phrase) and not (result and result[-1]["op"] == "quote"):
            # Repeating a proposal does not repeat an earlier rejection.
            if (
                result
                and result[-1]["op"] == "vote"
                and result[-1]["sign"] == "support"
                and not waiting
                and (len(result) < 2 or result[-2]["start"] != result[-1]["start"])
            ):
                emit("maintain", sign="support", immediate=True, version=version)
            else:
                emit("hold")
            continue
        if result and MY_DECISION.fullmatch(phrase) and result[-1]["voice"] in ("quotation", "other"):
            # Only the speaker's own immediately preceding *decision*.
            mine = [f for f in result if f["op"] in ("vote", "adopt", "revise", "decide")]
            if len(mine) == 1 and (not result[-1]["subject"] or result[-1]["subject"] == mine[0]["subject"]):
                emit("maintain", mine[0]["subject"], version=version)
            else:
                emit("hold")
            continue
        # A fresh choice may follow a cancellation in the same clause.
        restart = re.fullmatch(
            r"(?:"
            + PROPOSAL
            + r")?("
            + IDENTIFIER
            + r")の(採用|不採用)(?:を)?(?:取り消し|撤回し|取り下げ)[、, ]+(?:今(?:日|回)?は)?(不採用|採用)(?:にする|とする|と決めた)",
            phrase,
        )
        if restart:
            emit("vote", restart[1], "exclude" if restart[3] == "不採用" else "support", version=version)
            continue
        marker = CORRECTION.match(phrase)
        if marker:
            phrase = intro(phrase[marker.end() :])
            if not phrase:
                if waiting:
                    emit("hold")
                waiting = True
                emit("marker")
                continue
        insist = INSIST.fullmatch(phrase) or FOLLOW_ADVICE.fullmatch(phrase)
        if insist:
            phrase = intro(insist[1])
        revise = bool(
            marker or waiting or (insist and any(f["op"] == "vote" and f["subject"] in ids for f in result))
        )
        waiting = False
        # Quoted wording has no force. A separate, present endorsement
        # points back to that quotation without changing its attributed role.
        quoted = re.fullmatch(r"[「『“]([^「」『』“”]+)[」』”](.*)", phrase)
        if quoted and not LABEL.fullmatch(quoted[1]):
            names, sign = declarations(quoted[1].rstrip("。"))
            if len(names) == 1 and not re.search(r"[?？]", quoted[1]):
                emit("quote", names[0], sign, voice="quotation", version=version)
                if re.fullmatch(
                    r"(?:と決めたのは"
                    + PERSON
                    + r"(?:だ|です)|と(?:私は|僕は|自分は)?決めた|が私の(?:決定|結論)だ)",
                    quoted[2],
                ):
                    emit("adopt", names[0], sign, version=version)
            else:
                emit("mention", voice="quotation")
            if revise:
                emit("hold")
            continue
        if RATIFY.fullmatch(phrase) and not (phrase.startswith("そう決めた") and not re.match(PERSON, s)):
            if result and result[-1]["op"] == "quote" and (len(result) == 1 or result[-2]["op"] != "quote"):
                q = result[-1]
                if (
                    (
                        "案で" in phrase
                        or "案に" in phrase
                        or phrase.startswith(("それで", "これで", "それに", "これに"))
                    )
                    and q["sign"] != "support"
                    or version not in (0, q["version"])
                ):
                    emit("hold")
                else:
                    emit("adopt", q["subject"], q["sign"], version=q["version"])
            else:
                emit("hold")
            continue
        if pending := re.fullmatch(
            r"(?:"
            + PROPOSAL
            + r")?("
            + IDENTIFIER
            + r")(?:の採否|について|の件)?(?:は|を|も)?(?:今は|一度|いったん)?(?:保留(?:だ|にする|にした|する|に戻す)?|未定(?:だ)?|未決(?:だ)?)",
            phrase,
        ):
            emit("suspend", pending[1], version=version)
            continue
        if (
            revise
            and result
            and result[-1]["op"] == "marker"
            and len(result) >= 2
            and re.fullmatch(r"(?:採る|採らない|採用|不採用)(?:にする|とする|する|と決めた)?", phrase)
        ):
            previous = result[-2]
            if (
                previous["op"] in ("vote", "decide", "revise")
                and previous["subject"]
                and not (len(result) > 2 and result[-3]["start"] == previous["start"])
            ):
                emit(
                    "revise",
                    previous["subject"],
                    "exclude" if phrase.startswith(("採らない", "不採用")) else "support",
                    version=previous["version"],
                )
            else:
                emit("hold")
            continue
        if result and result[-1]["op"] in ("topic", "question", "vote", "cancel"):
            prior = result[-1]
            if prior["op"] == "question" and re.fullmatch(r"(?:そうする|そう決めた|そのとおり|その通り)", phrase):
                emit("decide", prior["subject"], prior["sign"], version=prior["version"])
                continue
            if prior["op"] != "question" and re.fullmatch(
                r"(?:採る|採らない|採用|不採用)(?:と決めた|に決めた|ことにした|にする|する)?", phrase
            ):
                if (
                    len(result) > 1
                    and result[-2]["source"] == prior["source"]
                    and result[-2]["start"] == prior["start"]
                ):
                    emit("hold")
                    continue
                chosen = "exclude" if phrase.startswith(("採らない", "不採用")) else "support"
                if prior["op"] == "vote" and prior["period"] != "past":
                    if revise:
                        emit("revise", prior["subject"], chosen, version=prior["version"])
                    else:
                        emit("hold", prior["subject"])
                else:
                    emit("decide", prior["subject"], chosen, version=prior["version"])
                continue
        if result and result[-1]["op"] == "condition":
            prior = result[-1]
            raw_condition = prior["exact"].strip()
            cause = (
                raw_condition.split("なら", 1)[0]
                if "なら" in raw_condition
                else raw_condition.split("たら", 1)[0] + "た"
            )
            confirmed = re.match(re.escape(cause) + r"(?:と(?:判明した|分かった|わかった))?ので", phrase)
            if not confirmed and "なら" in raw_condition:
                # A repeated predicate can omit its topic, but a *new*
                # explicit topic can never take its place.
                match = re.fullmatch(r"(.{4,24}?)(?:と判明した|と分かった|とわかった)ので(.+)", phrase)
                if (
                    match
                    and cause.endswith(match[1])
                    and re.fullmatch(r"[^「」『』、。]{1,16}(?:に|が|は|で)", cause[: -len(match[1])])
                ):
                    confirmed = re.match(
                        re.escape(match[1]) + r"(?:と判明した|と分かった|とわかった)ので", phrase
                    )
            if confirmed:
                ending = intro(phrase[confirmed.end() :].lstrip("、, "))
                choice = re.fullmatch(
                    r"(採用|不採用)(?:を|に|と)(?:決める|決めた|決定する|決定した|した|する)", ending
                )
                if choice:
                    emit(
                        "decide",
                        prior["subject"],
                        "support" if choice[1] == "採用" else "exclude",
                        version=prior["version"],
                    )
                    continue
        paired = re.fullmatch(
            r"(?:"
            + PROPOSAL
            + r")?("
            + IDENTIFIER
            + r")と(?:"
            + PROPOSAL
            + r")?("
            + IDENTIFIER
            + r")(?:の件|の扱い)?(?:は|については|について)?[、, ]*前者(?:を|は)(採用|不採用)(?:にし|し|とし)?[、, ]+後者(?:を|は)(採用|不採用)(?:にする|とする|だ)?",
            phrase,
        )
        if paired and paired[1] != paired[2]:
            for n in [1, 2]:
                emit("vote", paired[n], "exclude" if paired[n + 2] == "不採用" else "support", version=version)
            continue
        names, sign = declarations(phrase)
        if names:
            if (
                sign == "exclude"
                and phrase.endswith(("外す", "外した", "やめる", "やめた"))
                and len(names) == 1
                and any(
                    f["op"] in ("vote", "adopt", "decide") and f["subject"] == names[0] and f["sign"] == "support"
                    for f in result
                )
            ):
                revise = True
            if (
                revise
                and result
                and result[-1]["op"] == "marker"
                and (target_id := result[-1]["subject"])
                and names != [target_id]
            ):
                emit("hold", target_id)
                emit("hold")
                continue
            for name in names:
                emit("revise" if revise else "vote", name, sign, period=period, version=version, label=purpose)
            continue
        if revise:
            unresolved()
            continue
        acted = False
        for pattern, op in [(CANCEL, "cancel"), (KEEP, "maintain")]:
            match = pattern.search(phrase)
            if not match:
                continue
            prefix = phrase[: match.start()]
            if op == "maintain":
                prefix = re.sub(r"(?:今|今回|今日)も$", "", prefix)
            link = target(prefix)
            if link is None:
                break
            sub, n, sign = link
            immediate = not sub and bool(re.match(r"^(?:直前|たった今|一つ前)の", phrase))
            if (
                immediate
                and len(result) > 1
                and result[-2]["source"] == result[-1]["source"]
                and result[-2]["start"] == result[-1]["start"]
            ):
                emit("hold")
            else:
                emit(op, sub, sign, ordinal=n, version=version, period=period, immediate=immediate)
            acted = True
            break
        if acted:
            continue
        if (
            PARTIAL.search(phrase)
            and HOLD.search(phrase)
            or REFRAIN.search(phrase)
            or re.search("に変更はない$", phrase)
            or re.fullmatch(r"[^、。]{0,8}案の(?:扱い|採否|方針)を決めた", phrase)
        ) or re.fullmatch(r"そう決めたのは" + PERSON + r"(?:だ|です)", phrase):
            emit("aside")
        elif RISK.search(s) or HOLD.search(s):
            unresolved()
        else:
            emit("aside")
    if waiting:
        if result[-1]["op"] == "marker":
            result[-1]["op"] = "hold"
        else:
            last = result[-1]
            result.append(frame(source, last["start"], last["stop"], last["exact"], "hold"))
    return result


def proposal_context(event, sources):
    """Countercheck the event's complete clause, not a substring of a quote."""
    key = event["key"]
    source = sources[event["source"]]
    text = source["text"]
    a, b = event["span"]
    touching = [(l, r) for l, r in segments(text) if l < b and a < r]
    if not touching:
        return None
    left, right = touching[0][0], touching[-1][1]
    if (text[left:a] + text[b:right]).strip(" 。　\n\t"):
        return None
    content = text[a:b]
    frames = parse(content, 0, a)
    if not frames or len(frames) > 128:
        return None
    return {"sources": [source], "frames": frames, "subjects": [key["subject"]]}


def evaluate(programs):
    if not programs:
        return [], None
    result, _, used = engine.run({"reviews": programs})
    check(len(result["reviews"]) == len(programs), "invalid_discourse")
    results = []
    for program, review in zip(programs, result["reviews"], strict=True):
        check(review["consistent"] and len(review["links"]) == len(program["frames"]), "discourse_mismatch")
        frames = []
        for i, (f, edge) in enumerate(zip(program["frames"], review["links"], strict=True)):
            src = program["sources"][f["source"]]
            check(edge["atFrame"] == i and all(0 <= n < i for n in edge["basis"]), "discourse_order")
            frames.append(dict(f, source=src["id"], actor=src["actor"], **edge))
        results.append(dict(review, frames=frames))
        del results[-1]["links"]
    return results, used


def uncovered(event, others, document):
    """A narrow locator cannot discard a later correction or attribution.

    Separate, typed decisions in the same record remain independent inputs
    to Scope. A missing clause is a veto only. It cannot authorize a vote.
    """
    a, b = event["span"]
    if (a, b) == (0, len(document)):
        return []
    prior = document[:a]
    bounds = list(segments(prior))
    if bounds:
        left, right = bounds[-1]
        if INTRODUCES.search(prior[left:right]):
            return [[left, right]]
    subject = event["key"]["subject"]
    tail = document[b:]
    flagged = []
    for u, v in segments(tail):
        raw = tail[u:v].strip()
        if not raw:
            continue
        pos = [u + b, v + b]
        spk = intro(raw)
        names = subjects(raw)
        covered = any(
            t["id"] != event["id"]
            and t["source"] == event["source"]
            and t["span"][0] <= pos[0]
            and t["span"][1] >= pos[1]
            and t["act"] in {"withdraw", "replace", "assert"}
            and t["key"]["kind"] == "decision"
            for t in others
        )
        if SELF_CONFIRMATION.fullmatch(spk):
            continue
        if (
            RETRO.search(raw)
            or LIMITATION.search(raw)
            or DISCLAIM.search(raw)
            or re.search(r"^(?:今の|直前の|それ|これ)(?:は|が).+(?:話|引用|質問|例|読み上げ|発言|取り消)", raw)
        ):
            if not names or subject in names:
                flagged.append(pos)
            continue
        if covered or (names and subject not in names) or (NOT_SPEECH.search(raw) and not HOLD.search(raw)):
            continue
        if (RISK.search(raw) or HOLD.search(raw)) and not (
            PARTIAL.search(raw) and HOLD.search(raw) or REFRAIN.search(spk)
        ):
            flagged.append(pos)
    return flagged


def crosscheck(events, documents):
    sources = {s["id"]: s for s in documents}
    from .conversation import adjacent
    from .passage import Passages

    passages = Passages(events, documents)
    gaps = passages.gaps(events)
    references = adjacent(events, passages, gaps)
    plans = []
    names = []
    for e in events:
        if e["id"] in references:
            names.append(e["id"])
            plans.append(references[e["id"]][1])
            continue
        if e["key"]["kind"] == "decision" and e["act"] in {"assert", "replace"} and e.get("value") in ADOPTION:
            p = proposal_context(e, sources)
            if p is not None:
                plans.append(p)
                names.append(e["id"])
    results, used = evaluate(plans)
    by_name = dict(zip(names, results, strict=True))
    for event in events:
        if event["id"] in by_name and event["key"]["kind"] == "decision":
            spans = uncovered(event, events, sources[event["source"]]["text"])
            if spans:
                by_name[event["id"]]["uncovered"] = spans
    submitted = {event["id"]: event for event in events}
    for key, (anchor, program, skipped) in references.items():
        by_name[key]["antecedent"] = anchor
        if len(program["sources"]) > 2:
            # A chain can replay cleanly even if an intermediate event
            # was transcribed with the opposite sign. Do not bypass it.
            earlier = submitted[anchor]
            if anchor in gaps or adoption(earlier, by_name.get(anchor)) != earlier["sign"]:
                gaps[key] = [
                    {
                        "source": earlier["source"],
                        "actor": earlier["actor"],
                        "span": earlier["span"],
                        "quote": earlier["quote"],
                        "reason": "unconfirmed_antecedent",
                    }
                ]
        if skipped:
            by_name[key]["intervening"] = skipped
    return by_name, used, gaps


def adoption(row, review):
    if not review or review.get("uncovered"):
        return None
    result = review["decisions"][0]
    if result["subject"] != row["key"]["subject"]:
        return None
    sign = result["sign"]
    if sign and row["value"] in REFUSAL:
        return "exclude" if sign == "support" else "support"
    return sign


def preview(text):
    if not (RISK.search(text) and LABEL.search(text)):
        return None, None
    frames = parse(text)
    labels = list(dict.fromkeys(f["subject"] for f in frames if f["subject"]))
    if not labels or len(frames) > 128:
        return None, None
    # The free text mode has no authenticated person. Its provisional
    # speaker is local to this input, never the user of a different turn.
    result, used = evaluate(
        [{"sources": [{"id": "text", "actor": "speaker", "text": text}], "frames": frames, "subjects": labels}]
    )
    return result[0], used
