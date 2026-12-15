"""Candidate uses of a word in Japanese evidence. No suggested label or lookup."""

import itertools
import re

SENSES = ("business", "accepting", "physical", "vacant")
USES = ("assert", "quote", "ask", "hypothesis")
NEGATIONS = ("plain", "state", "reading", "both", "unclear")
CONTEXTS = ("local", "reported", "question", "premise", "blocked")
QUOTES = {"「": "」", "『": "』", "“": "”", '"': '"', "‘": "’", "〈": "〉", "《": "》"}
PUNCT = "。？！?!！；;"
# Endpoint patterns apply only after finding a frame which actually discusses meaning.
MARK = (
    r"(?:という|っていう|って|との|の|といった)?(?:意味(?:合い)?|語義|読み方|読み|解釈)|"
    r"(?:という|って|の)(?:こと|話)|の意"
)
NEG = (
    r"(?:では|じゃ|で)(?:ない|ありません|なかった|はない)|"
    r"(?:を|は|とは)?(?:指さない|指していない|意味しない|意味していない)|"
    r"(?:では|で|を|と)(?:使っていない|言っていない|用いていない|尋ねていない|聞いていない|使っていません|言っていません)"
)
POS = (
    r"(?:だ|です|だよ|である|だった|でした|だと説明した|と説明した|と定義する|なんだ|なのです|なんです|と明示|と明記|になる|ですと明示|として使う)|"
    r"(?:で|を|と)(?:言った|使った(?:んだ)?|使う|使います|使っています|使ってい?る|使いました|用いた|用いている|聞いた|尋ねた|質問した|尋ねている|聞いている|書いた|述べた)"
)
# These predicates establish a reading only with an explicit meaning noun.
# E.g. 営業中ってことにした need not define a word.
DECLARATIVE = r"(?:(?:ん|の)(?:だ|です))?"
INCLUDED = re.compile(
    r"(?:で(?:言った|使った|使ってい?た)|にした|(?:も|は|を)含(?:め(?:てい?る|る|ています)|む|みます))"
    + DECLARATIVE
)
OMITTED = re.compile(
    r"(?:では?(?:使ってい?ない|言ってい?ない)|(?:も|は|を)含(?:め(?:てい?ない|ない|ていません|ません)|まない|みません))"
    + DECLARATIVE
)
QNEG = (
    r"(?:は|を|も|については|について|のことは|のことも|のことを|かどうかは|かは)?"
    r"(?:(?:尋ね|聞い|訊い|きい|質問し)(?:ていない|てない|ていません|ておりません|ているわけではない|ているのではない|ていたわけではない|た(?:わけ|の|ん|つもり)(?:じゃ|では|は)(?:ない|ありません)|たつもりはない|ているわけじゃない)"
    r"|尋ねなかった|聞かなかった|質問しなかった|問うていない|問わない)"
)
QPOS = (
    r"(?:を|について|かを|かどうかを|のことを|かどうか|か)?"
    r"(?:尋ねている|尋ねてる|尋ねています|尋ねた|聞いている|訊いている|聞いてる|聞いていた|聞いています|聞いただけだ|聞いたんだ|聞きたかった|聞きたい|知りたかった|質問した|質問している|問うている|問いたい|確かめる質問だ|確認する質問だ|知りたいという質問だ)"
)
MEAN = re.compile(r"(?P<what>.+?)(?:" + MARK + r")(?P<tail>.*)")
INTENT = re.compile(
    r"(?:聞きたい|聞いた|知りたい|知りたかった|尋ねた|尋ねている|聞いている|問うている|質問した|言いたい|指している)のは[、，,]?"
)
STATE_NEG = re.compile(
    r"ていない|てない|ていません|ではない|でない|のない|がない|はない|なかった|ません|ない|閉ま|閉じ|休業|閉店|満席"
)
RESERVE = re.compile(
    r"からといって|何時に|いつ開|いつ閉|とは限ら|とは言え|とはいえ|わけでもない|かは未定|決めていない|断定できない|"
    r"とは言っていない|ではないわけ|ないこともない|ないのではない|ないとは|ではないのでは|判断できない"
)
HYP = re.compile(
    r"(?:だと(?:仮定(?:する|した|して|します)|想定する|したら|すれば)|"
    r"だと思う|という仮定なら|だったら|だとすると|(?:だ|だった)?なら(?:ば)?|であれば|でなければ|かもしれ(?:ない|ません)|だろう|の可能性がある)"
)
STATE_OR_WORD = re.compile(r"記録|資料|写真|語句|言葉|単語|台帳|広告|看板|一覧|文字列|調査|営業時間表|案内板")


def decide(sense, framed, negative, use, context):
    """The small projection checked separately in Lean. No fact is inferred."""
    if context == "blocked" or sense is None or not framed or negative in ("both", "unclear"):
        return None
    if context == "reported":
        use = "quote"
    elif context == "premise" and use != "quote":
        use = "hypothesis"
    elif context == "question" and use == "assert":
        use = "ask"
    sign = "exclude" if negative == "reading" else "support"
    return sense, sign, use


def sentences(text):
    """Yield contiguous source intervals. Never split inside a balanced quotation."""
    stack = []
    left = 0
    damaged = False
    for pos, ch in enumerate(text):
        if stack and ch == stack[-1]:
            stack.pop()
        elif ch in QUOTES:
            stack.append(QUOTES[ch])
        elif ch in QUOTES.values():
            damaged = True
        if not stack and ch in PUNCT + "\r\n":
            if text[left : pos + 1].strip():
                yield left, pos + 1, damaged
            left = pos + 1
            damaged = False
    if text[left:].strip():
        yield left, len(text), bool(stack) or damaged


def quote_body(s):
    """A quoted assertion is not a current assertion. A quoted term may be defined."""
    if not s or s[0] not in QUOTES:
        return None
    stack = []
    for i, ch in enumerate(s):
        if stack and ch == stack[-1]:
            stack.pop()
            if not stack:
                return s[1:i], s[i + 1 :]
        elif ch in QUOTES:
            stack.append(QUOTES[ch])
    return None


def normalize_use(part):
    use = "assert"
    text = re.sub(r"\s+", "", part)
    ask = bool(re.search(r"[?？]", text[-2:]))
    s = text.rstrip(PUNCT)
    # A reporting prefix must not make the reproduced words an assertion here.
    reported = re.fullmatch(r"[^「『“‘\"。！？?、，,]{1,16}(?:には|では|は|が|に)[、，,]?([「『“‘\"].+)", s)
    if reported and re.match(r"(?:この語の|この言葉の|ここでの)?意味は", s):
        reported = None
    q = quote_body(reported[1] if reported else s)
    if q:
        inner, after = q
        if reported and not after:
            return None
        if not reported and re.fullmatch(r"と(?:明示|明記)(?:した|する|しています|しました)?", after):
            s = inner.rstrip(PUNCT)
            ask = ask or inner.endswith(("?", "？"))
        elif re.fullmatch(r"(?:と(?:仮定|想定)(?:する|した|します|して)(?:場合)?|かもしれない|だろう)", after):
            use = "hypothesis"
            s = inner.rstrip(PUNCT)
        elif re.fullmatch(
            r"(?:と(?:ある|例示|明示した|明記した|記載|記述|繰り返した|聞かれた|質問した|明示したわけではない|明示していない|言った人はいない|書いてある|記されている|言った|聞いた|説明した|述べた|書かれた|書かれている|述べている)|"
            r"を(?:引用|転記)(?:する|した|して)?|とは言っていない|との記述|という例文)?",
            after,
        ):
            use = "quote"
            s = inner.rstrip(PUNCT)
        elif re.search(r"意味|指す|尋ねて|という話", inner):
            return None
    # From here on quotations must be short terms, not embedded definitions.
    if re.search(r"[「『“‘\"][^」』”’\"]*(?:意味|の話だ|と明示|のことだ|語義)", s):
        return None
    s = re.sub(r'[「」『』“”‘’"]', "", s)
    if RESERVE.search(s):
        return None
    if s.endswith(("でしょうか", "ですか", "ますか", "なのか", "だろうか", "かな", "か")):
        ask = True
        s = re.sub(r"(?:でしょうか|だろうか|なのか|かな|か)$", "", s)
    if ask and s.endswith("の"):
        s = s[:-1]
    if use != "quote" and ask:
        use = "ask"
    h = HYP.search(s)
    if h:
        if use == "assert":
            use = "hypothesis"
        s = s[: h.start()] + ("でない" if h[0] == "でなければ" else "")
    elif re.match(r"もし|仮に|仮定として", s):
        return None
    s = re.sub(
        r"^(?:仮に|もしも?|ここでは|ここでの|ここでいう|つまり|でも|ただし|一方|なお|今回の)[、，,]?", "", s
    )
    s = re.sub(r"(?:よね|よ|ね)$", "", s)
    s = re.sub(r"意味なの?$", "意味", s)
    return s, use


def clean(s):
    return re.sub(r"(?:のかどうか|かどうか|のか|か否か|の有無|か|[、,，])+$", "", s)


def sense_of(body):
    body = clean(body)
    body = re.sub(r"(営業中|受付中)(?:ではない|じゃない|ではありません)$", r"\1", body)
    if re.search(
        r"(?:メモ|記入|記録|転記|書き写|報告|写し|記載|確認|数え|測定|見た|見ていた)(?:した|したこと|し|た)?$",
        body,
    ):
        return None
    body = re.sub(r"ちゃんと|きちんと", "", body)
    if not body or STATE_OR_WORD.search(body) or re.search(r"どちら|どっち|または|あるいは|それとも", body):
        return None
    matches = []
    # Require a predicate or an actual sense expression, not an incidental noun.
    if re.search(
        r"(?:営業(?:中|時間内|して(?:いる|る|いない|ない|います|いません|いた)|する|しない|をしている|を続けている)?|"
        r"開店(?:中|している|していない)?|店が休み|閉店|休業(?:中|日|している)?|店を開けている|"
        r"(?:商売|商い|営業)(?:を|は)?(?:している|してる|していない|してない|始めた|始めている|始めてる|続けている|続く|続いている)|店(?:を|が)やって(?:いる|る|いない|ない))(?:だ|です|である)?$",
        body,
    ):
        matches.append("business")
    if re.search(
        r"(?:受け?付け?(?:中|の可否|[がはを]?(?:もう|すでに|既に)?(?:終了した|締め切った|終わった|終えた|終えている|続いている|続いてる|続く|続けている|済んだ|"
        r"している|していない|してる|してない)|て(?:いる|る|いない|ない|います|いません|くれる|もらえる|くれない|もらえない)|"
        r"可能|できる|られる|られない)|受付|受け付け|申(?:し)?込(?:める|むことができる)|"
        r"(?:注文|予約)を取って(?:くれる|もらえる)|(?:願書|届|届出|申請書|書類)を(?:受け取って|預かって)(?:くれる|もらえる)|"
        r"(?:申請|申し込み|申込|届出)(?:が|を)?(?:まだ|もう)?できる|(?:届|申請書)(?:が|を)?出せる|受理している|(?:申請|申込|注文|届出|願書)を受けている|"
        r"(?:修理|仕事|注文|依頼)を引き受けて(?:いる|くれる|もらえる)|受け?付け?を行っている|手続き(?:が|を)?できる|手続きの可否|受付けている)(?:だ|です|である)?$",
        body,
    ):
        matches.append("accepting")
    opening = re.search(
        r"扉|ドア|引き戸|戸口|シャッター|門|窓(?!口)|網戸|ふた|蓋|柵|戸[をがのには]|物理的|ハッチ|戸板|敷居|出入口|入口",
        body,
    )
    if (
        opening
        and re.search(
            r"開閉|開口|開い|閉ま|開き|すきま|隙間|通れ|閉じ|開く|閉め|開け|閉じる|ずれて|浮いて|上がって|下りて|物理的な状態|の状態",
            body,
        )
    ) or re.search(r"(?:開口部|開き具合|通れる(?:だけの)?(?:隙間|すきま)(?:がある)?|扉|ドア)$", body):
        matches.append("physical")
    if re.search(
        r"空席|空室|空き部屋|(?:コイン)?ロッカー.{0,16}余って|誰も使って(?:い)?ない部屋|空き(?:時間がある|枠|がある|がない|具合|状況|の有無|$)|満席|空いている席|"
        r"(?:席|座席)に(?:人がいない|誰もいない)|(?:席|予約枠|座席|予約|枠).*(?:空い|余っ|残っ|座って(?:いない|ない)|埋まって(?:いない|ない)|座れる)",
        body,
    ):
        matches.append("vacant")
    return matches[0] if len(matches) == 1 else None


def frame(s):
    """Find an explicit meaning, denial, or description of the intended question."""
    if not s:
        return None
    if restricted := re.fullmatch(r"(.+?)(?:に限定|に限る|に限った|に絞った|に限定した|だけを指す)", s):
        return clean(re.sub(r"(?:という|の)?意味$", "", restricted[1])), False
    if negative := re.fullmatch(r"(.+?)(?:についての|の)質問(?:ではない|ではありません)", s):
        return clean(negative[1]), True
    if x := re.fullmatch(
        r"(.+?)(?:を問うものではない|かは別の話だ|かって話はしてない|という意味に取るのは誤りだ|を外した)", s
    ):
        return clean(x[1]), True
    for pattern, deny in (
        (QNEG, True),
        (QPOS, False),
        (
            r"(?:を|は)?(?:指さない|意味しない|指しては?いない|意味しては?いない|指していません|意味していません)",
            True,
        ),
        (
            r"(?:を|は)?(?:指す|指します|意味する|意味します|指している|意味している|指しています|意味しています)",
            False,
        ),
    ):
        match = re.search(r"(?:" + pattern + r")$", s)
        if match:
            what = s[: match.start()]
            what = re.sub(r"(?:という|の)?(?:意味|話|こと)(?:で)?$", "", what)
            return clean(what), deny
    if (front := INTENT.match(s)) or (front := re.match(r"(?:この語の|この言葉の|ここでの)?意味は[、，,]?", s)):
        val = re.sub(r"(?:こと)?(?:だ|です|である)$", "", s[front.end() :])
        return clean(val), False
    m = MEAN.fullmatch(s)
    if m:
        if re.search(r"の話(?:だ|です)?$", s):
            # Topic alone need not choose what the expression meant.
            return None
        if not m["tail"] or re.fullmatch(POS, m["tail"]):
            return clean(m["what"]), False
        if re.fullmatch(NEG, m["tail"]):
            return clean(m["what"]), True
        marker = s[m.end("what") : m.start("tail")]
        if re.search(r"(?:意味(?:合い)?|語義|読み方|読み|解釈)$", marker):
            if INCLUDED.fullmatch(m["tail"]):
                return clean(m["what"]), False
            if OMITTED.fullmatch(m["tail"]) or re.fullmatch(
                r"で(?:言った|使った|用いた)わけ(?:じゃ|では)ない", m["tail"]
            ):
                return clean(m["what"]), True
    return None


def units_for(s):
    """An explicit contrast may supply the frame for an otherwise elliptical half."""
    wrong = re.fullmatch(r"(.+?)を指すというのは誤りで[、，,]?(.+?)(?:こと)?を指す", s)
    if wrong:
        return [(wrong[1], True), (wrong[2], False)]
    excluded = re.fullmatch(r"(.+?)という意味も[、，,]?(.+?)という意味も(?:込めてない|含めない|含めていない)", s)
    if excluded:
        return [(excluded[1], True), (excluded[2], True)]
    # Distributive negation differs from denying the conjunction as a whole.
    parallel = re.fullmatch(
        r"(.+?)(?:という意味|の意味|こと)でもあり[、，,]?(.+?)(?:という意味|の意味|こと)でもある", s
    )
    if parallel:
        return [(clean(p), False) for p in parallel.groups()]
    neither = re.fullmatch(r"(.+?)(?:でも|でもなく)[、,，]?(.+?)でも(?:ない|ありません|なかった)", s)
    if neither:
        parts = [frame(p) for p in neither.groups()]
        if all(parts):
            return [(part[0], True) for part in parts]
    pair_of_terms = re.fullmatch(
        r"(.+?)(?:って|という|の)意味と[、，,]?(.+?)(?:って|という|の)意味の(?:両方|双方)(?:を込めた|を含む|だ)",
        s,
    )
    if pair_of_terms:
        return [(clean(part), False) for part in pair_of_terms.groups()]
    joined = re.fullmatch(
        r"(.+?)(?<!ちゃん)と[、，,]?(.+?)の(?:両方|双方|二つ|二通り)の意味(?:を込めた|を含む|だ|です|で使う|で言った)?",
        s,
    )
    if joined:
        return [(clean(part), False) for part in joined.groups()]
    contrast = re.fullmatch(r"(.+?)(?:ではなくて?|じゃなくて?|でなくて?)[、，,]?(.*)", s)
    if contrast:
        head = frame(re.sub(r"(?:の|わけ)$", "", contrast[1]))
        rhs = frame(contrast[2])
        if rhs:
            left = head[0] if head else clean(contrast[1])
            return [(left, True), rhs]
        if head and re.search(r"(?:だ|です|である)$", contrast[2]):
            return [(head[0], True), (re.sub(r"(?:だ|です|である)$", "", contrast[2]), False)]
        return []
    # In a coordinated *definition*, parse both halves in the shared usage.
    alternatives = re.fullmatch(r"(.+?)のか[、，,]それとも(.+)", s)
    if alternatives:
        parts = [frame(x) for x in alternatives.groups()]
        if all(parts):
            return parts
    two = re.fullmatch(r"(.+?)(?:が|で|ですが|だが|か)[、，,](?:それとも)?(.+)", s)
    if two:
        l = frame(two[1])
        r = frame(two[2])
        if l and r:
            return [l, r]
    parsed = frame(s)
    if not parsed:
        return []
    what, denial = parsed
    both = re.fullmatch(r"(.+?)と(.+?)(?:の両方|の双方|両方)", what)
    return [(both[1], denial), (both[2], denial)] if both else [parsed]


# A sentence can report one person's words and then explain another reading.
# Split on a change of voice or topic, never on a comma inside quotation marks.
SHIFT = re.compile(
    r"(?:けれども?|けど|ものの|に続いて|(?<=引用した)だけで|(?<=ある)が|(?<=あった)が|"
    r"(?<=書いた)が|(?<=言った)が|(?<=述べた)が|(?<=説明された)が)[、，,]?"
)
RECORD = re.compile(
    r"(?:と(?:だけ)?(?:ある|あった|ありました|記載|記録|記した|明示した|説明した|聞いた|聞かれた|"
    r"書かれている|書いてある|書いた|言った|言っていた|言っている|書き写した|メモしてあった|"
    r"述べた|答えた|説明された|書かれていた|引用した|例示|記されている|書かれた|繰り返した)"
    r"|を(?:転記|引用|書き写)(?:した|して|しただけ|する|している)?|との(?:記述|説明|発言).*)$"
)
OTHER_VOICE = re.compile(
    r"(?:彼女?|友人|他人|同僚|係員|担当者|あの人|店員|先方|前任者|相手|あなた|君|利用者|AI)(?:は|が|の言う|によると)"
)
FOCUS = re.compile(r"(?:開いて|あいて|空いて|開く|開閉|開か|空き|開き)")
MENTION = re.compile(
    r"(?:字|文字|表記|言葉|語句|一節|一文|文言|単語|看板|見出し|文面)(?:が|は|の|を|と)|"
    r"(?:時刻|時間帯|開閉時間|営業時間表|文字数|発音|読み仮名|漢字|誤字|例文|見比べ|書き直|話題|"
    r"について調べ|を調べた|載っていた|に触れた|を見かけ|と書かれた文|を数え|という表示|を貼った)"
)
AMBIGUOUS = re.compile(
    r"(?:両方|双方|二つ).*(?:わけでは|わけじゃ|とは限ら|ことはない|を否定)|"
    r"(?:だけ|のみ)(?:じゃな|ではな|を(?:聞|尋|問))|"
    r"わからない|分からない|どちらか|どっちか|不明|らしい|だそうだ|決められない|とも取れる"
)
NAMED = re.compile(r'[「『“‘"]([^」』”’"]+)[」』”’"](?P<case>とは|って|には|は|を|で|と(?:言った|聞いた)のは)')


def clauses(s):
    # Project the positions of unquoted connectives without changing offsets.
    shadow = list(s)
    stack = []
    for i, ch in enumerate(s):
        if stack and ch == stack[-1]:
            stack.pop()
        elif ch in QUOTES:
            stack.append(QUOTES[ch])
        elif not stack:
            continue
        shadow[i] = "\0"
    start = 0
    for m in SHIFT.finditer("".join(shadow)):
        if m.start() > start and s[m.end() :].strip(PUNCT):
            yield s[start : m.start()]
            start = m.end()
    yield s[start:]


def describe(s):
    """Return (text for interpretation, enclosing use, focus made explicit)."""
    s = re.sub(r"\s+", "", s).lstrip("、，,")
    bare = s.rstrip(PUNCT)
    outer = "question" if s.endswith(("？", "?")) else "local"
    if re.search(r"(?:仮定|想定)(?:したら|するなら|してみよう|してみる)", s):
        outer = "premise"
    loc = re.search(r'[「『“‘"]', bare)
    if loc and (q := quote_body(bare[loc.start() :])):
        inner, after = q
        pre = bare[: loc.start()]
        has_definition = re.search(r"意味|指す|のこと|尋ね|聞いて|営業の話|と定義", inner)
        if has_definition and (
            RECORD.fullmatch(re.sub(r"だけ(?:だ|です)?$", "", after))
            or re.fullmatch(r"(?:という|との)(?:一文|文|表現|記述|記載)を(?:引用|転記)した", after)
            or re.search(r"(?:明示|明記)したかどうか", after)
            or re.search(r"引用した|書き写した|転記した", pre)
        ):
            return inner, "reported", False
        if not has_definition and OTHER_VOICE.search(pre) and after:
            outer = "reported"
        # An explicitly different headword is not silently equated with the query.
        term = NAMED.match(bare, loc.start())
        if term and not has_definition:
            if not FOCUS.search(inner) and not re.match(r"(?:を|で)?(?:引用|転記|説明|書き写|尋ね|質問)", after):
                return s, "blocked", False
            if FOCUS.search(inner) and not re.match(r"の意味|という意味|って意味", after):
                # A quoted question's own negation does not negate its paraphrase.
                rest = after
                bridge = re.match(r"(?:とは|って|には|は|を|で|と)[、，,]?", rest)
                if bridge:
                    rest = rest[bridge.end() :]
                    rest = re.sub(r"^(?:言った|尋ねた|聞いた|知りたかった|聞きたかった)のは[、，,]?", "", rest)
                    # A bare copula in this position explains the named expression.
                    if re.search(r"(?:こと|かどうか)(?:だ|です|である|だった)$", rest) and not re.search(
                        r"意味|ということ|ってこと", rest
                    ):
                        rest = re.sub(
                            r"(?:(?<!も)の?こと|かどうか)(?:だ|です|である|だった)$", "という意味", rest
                        )
                    elif rest.endswith("こと") and not re.search(
                        r"のこと|ということ|ってこと|意味|したこと", rest
                    ):
                        rest = rest[:-2] + "という意味"
                    return rest + s[len(bare) :], outer, True
        if has_definition and not re.search(r"[\wぁ-んァ-ヿ一-鿿]", pre):
            s = s[loc.start() :]
    if OTHER_VOICE.match(bare) and re.search(r"という意味で|の意味で|と説明した|と言った|を指すと", bare):
        outer = "reported"
    return s, outer, False


def infer_clause(piece):
    text, context, has_focus = describe(piece)
    # Exclude state and mention distractors within the antecedent, not its consequent.
    h = HYP.search(text)
    relevant = text[: h.start()] if h else text
    if context == "blocked" or MENTION.search(relevant) or AMBIGUOUS.search(relevant):
        return [(None, False, "unclear", "assert", "blocked")]
    if context == "premise":
        text = re.sub(r"ことと(?:仮定|想定)したら[、，,]?.*$", "という意味だと仮定する", text)
        text = re.sub(r"(?:と仮定したら|と想定したら)[、，,]?.*$", "と仮定する", text)
    if has_focus:
        text = re.sub(r"(?:を|は)?(?:知りたかった|聞いた|尋ねた)のは[、，,]?", "", text)
    text = re.sub(r"(確かめる|確認する|知りたいという)質問です", r"\1質問だ", text)
    text = re.sub(r"ことと(?:仮定|想定)", "という意味だと仮定", text)
    text = re.sub(r"ってこと$", "という意味", text)
    normalized = normalize_use(text)
    if not normalized:
        return [(None, False, "unclear", "assert", "blocked")]
    s, use = normalized
    units = units_for(s)
    if not units:
        return [(sense_of(s), False, "plain", use, context)]
    frames = []
    for what, deny in units:
        inner = bool(STATE_NEG.search(what)) and not re.search(r"意味[はを]含め", piece)
        negative = ("both" if inner else "reading") if deny else ("state" if inner else "plain")
        frames.append((sense_of(what), True, negative, use, context))
    return frames


def infer(piece):
    frames = [f for clause in clauses(piece) for f in infer_clause(clause)]
    if any(f[4] == "blocked" for f in frames):
        return frames, "unclear_scope"
    return frames, "unresolved_reading" if any(f[1] for f in frames) else "no_explicit_reading"


# Discourse scope. Event times are local offsets in an ordered event stream.
# A topic shift expires an interval; returning to a word does not undo an edit.
LIVES = ("active", "withdrawn", "replaced", "out_of_focus", "on_hold")


WITHDRAW = re.compile(
    r"取り消(?:す|し|した)|取消(?:し|す)|取りけ(?:す|し)|撤回|"
    r"引っ込め|取り下げ|撤回済み|白紙に戻|なかったことに|なしに(?:する|して)|今のは(?:なし|ナシ|無し)"
)
REVISE = re.compile(
    r"訂正|修正|説明し直|変え(?:る|ます)|言い直|いい直|言い換え直|改め(?:る|ます)|間違えた|間違いだった|誤りだった"
)
PAUSED = re.compile(r"保留|未定に戻|いったん忘れ|一旦忘れ|忘れて|未確定に戻")
PREFIX = re.compile(
    r"^(?:(?:[.…‥・、，,\s]|ごめん(?:なさい)?|すみません|失礼|すまない|ちょっと待って|やっぱり|"
    r"やっぱ|ただ|でも|では|えっと|あの|それから|いったん|一旦|さっきは|私は|僕は|私が|僕が)+)"
)
OBJECT = re.compile(
    r"説明|定義|解釈|発言|言い方|言った|述べた|回答|答え|意味|主張|言葉|言い分|"
    r"前言|直前|取り決め|さっきの|今の|いまの|先ほどの|先程の|先の|あの説明|これは|それは|これを|それを|この案|その案|その話|前の|いま言った"
)
NOT_AN_EDIT = re.compile(
    r"(?:予約|届出|申請|注文|手続き|手配|申し込み|申込み|予定|チケット|契約|購入|参加|イベント|依頼|"
    r"掲載|印刷|配信|予定表|表記|誤字|日付|時刻|金額|人数|営業時間|案内状|時間)(?:の方|だけ)?(?:を|は|も|について|の)?(?:今から|いったん|一旦|すべて|全部)?$"
)
NONLOCAL = re.compile(
    r"もし|仮に|仮定|したら|すれば|なら|するとして|としたら|かもしれ|だろう|らしい|そうだ|"
    r"予定|つもり|する場合|するには|した場合|べき|かどうか|たとえば|例えば|してください|してほしい|"
    r"(?:と|って)(?:言われ|聞かれ|書いて|話して|伝えられ|載|ある|あった)|例文|引用|転記|見本|したい|したかった|消したい|す例|する例|の練習"
)
DENIED = re.compile(
    r"しない|せず|しません|していない|しなかった|したわけ|したことはない|したことがない|したのでは|するわけ|すわけ|"
    r"取り消さ|下げない|下げません|さない|さず|でない|ではない|ではありません|じゃない|ません|するな$|すな$|しなくて"
)
# Only a completed edit form can end an interval. Wishes and necessity claims
# about an edit must not acquire that force just because the verb is present.
COMPLETED = re.compile(
    r"(?:(?:撤回|取消|訂正|修正|取り消し|とりけし)(?:する|した|し|して|します|しました|で|です|だ)?|"
    r"取り消(?:す|し|した|して|します|しました)|(?:取り下げ|引っ込め|改め|変え)(?:る|た|て|ます|ました)|"
    r"(?:白紙に戻|説明し直|言い直|いい直)(?:す|して|した|します|しました)|"
    r"なかったことに(?:する|して|します|した)|(?:今|いま)のは(?:なし|ナシ|無し)(?:で|です)?|"
    r"なしに(?:する|して)|間違えた|間違いだった|誤りだった)(?:よ|ね)?$"
)
NOTICE = re.compile(
    r"説明|意味|言い方|語義|表現|解釈|言葉|定義|発言|話|指す|質問|訂正|修正|"
    r"戻|移|変え|替え|切り替|切りかえ|先に|次は|まず|今度|今は|ほう|の方|後回し|あとで|後で"
)
CHANGE = re.compile(
    r"次は|先に|今度は|まず|今は|について|の話|のこと|へ戻|に戻|へ移|に移|に変|に替|に切り|に絞|の説明|の意味|のほう|の方"
)
TERM_END = re.compile(
    r"^(?:の(?:説明|意味|ほう|方|話|言い方|解釈|定義|訂正|こと|語義)|"
    r"という(?:語|言葉|表現)|(?:に|へ)(?:戻|移|変|替|切り|訂正|修正)|について|を(?:訂正|修正|説明|直す)|"
    r"って(?:いう語|、)|(?:とは|は|には|で|と言ったのは|と聞いたのは))"
)
OPEN_WORD = re.compile(r"開い(?:て|た)|開か|開く|あいて|空いて|閉まって|開き具合")
RESTART = re.compile(
    r"^(?:いや[、，,]|違う[、，,]|訂正[、，,：:]|正しくは|正確には|言い直すと|改めて言うと|"
    r"そうじゃなくて|というより|やはり違う|それは間違い)"
)
BREAK = re.compile(
    r"[、，,](?=(?:いや[、，,]|違う[、，,]|正しくは|訂正(?:する|[、，,：:])|"
    r"(?:今|いま|さっき|直前|先ほど)の(?:説明|発言|定義|意味|答え|は)|次は|今度は))|"
    r"(?<=撤回し)[、，,]|(?<=撤回する)[、，,]|(?<=取り消す)[、，,]|(?<=訂正する)[、，,]|(?<=訂正します)[、，,]|"
    r"(?<=訂正して)[、，,]|(?<=撤回して)[、，,]|(?<=取り消して)[、，,]"
)


def outside(raw):
    """Only top-level delimiter pairs can be a headword. Content never commands."""
    chars = list(raw)
    stack = []
    terms = []
    for i, ch in enumerate(raw):
        if stack and ch == stack[-1][0]:
            _, begin = stack.pop()
            if not stack:
                terms.append((begin, i + 1, raw[begin + 1 : i]))
        elif ch in QUOTES:
            stack.append((QUOTES[ch], i))
        elif not stack:
            continue
        chars[i] = "◇"
    return "".join(chars), terms


def parts(raw):
    hidden, _ = outside(raw)
    a = 0
    if EDITION.match(hidden):
        for bridge in SHIFT.finditer(hidden):
            if EDITION.match(hidden[bridge.end() :]):
                yield a, bridge.start()
                a = bridge.end()
    for sep in BREAK.finditer(hidden):
        if sep.start() < a:
            continue
        # A question, report or conditional governs both joined verbs.
        if (
            hidden[: sep.start()].endswith(("取り消して", "撤回して"))
            and re.search(MEANING_NOUN + GO_WITH, hidden[sep.end() :])
            and (not GO_CHOICE.search(hidden.rstrip(PUNCT)) or LINK_STOP.search(hidden))
        ):
            continue
        if sep.start() > a:
            yield a, sep.start()
        a = sep.end()
    if a < len(raw):
        yield a, len(raw)


def headword(hidden, terms):
    for a, b, label in reversed(terms):
        right = hidden[b:]
        if (
            not label
            or len(label) > 28
            or re.search(r"意味|と明示|ことだ|を指す|撤回|取り消|訂正|。|ではない", label)
        ):
            continue
        explicit_start = re.search(r"(?:次は|今度は|先に|今は|まず|これから|続いて|次に)[、，,]?$", hidden[:a])
        if not TERM_END.match(right) and not (
            explicit_start and re.match(r"(?:だ|です|を説明|について|[。！!]|$)", right)
        ):
            continue
        if re.search(r"(?:説明|解釈|定義|◇)(?:は|とは|って)[、，,]?$", hidden[:a]) and right.startswith("の意味"):
            continue
        if OPEN_WORD.search(label):
            return "opening"
        if re.match(r"を(?:説明|定義|解説)(?:する|します|したい|しよう|し直す)[。！!]*$", right):
            return "opening" if OPEN_WORD.search(label) else "other:" + label
        if explicit_start or (
            NOTICE.search(hidden)
            and (
                CHANGE.search(hidden)
                or REVISE.search(hidden)
                or WITHDRAW.search(hidden)
                or re.search(r"は.+(?:意味|指す)", right)
            )
        ):
            return "other:" + label
    if re.search(r"別の(?:語|言葉|表現|用語)|ほかの語|他の言葉", hidden) and NOTICE.search(hidden):
        return "other:?"
    return None


def intent(raw):
    shadow, terms = outside(raw)
    bare = re.sub(r"\s+", "", shadow).rstrip(PUNCT)
    simple = PREFIX.sub("", bare)
    term = headword(shadow, terms)
    cue = WITHDRAW.search(simple) or REVISE.search(simple) or PAUSED.search(simple)
    action = "observe"
    if cue:
        lead = simple[: cue.start()]
        semantic = not lead or OBJECT.search(lead) or (term and not NOT_AN_EDIT.search(lead))
        if re.search(r"どちらか|片方|いずれか|一方だけ|の(?:方|ほう)だけ", lead):
            semantic = True
        if not NOT_AN_EDIT.search(lead) and semantic:
            action = (
                "withdraw" if WITHDRAW.fullmatch(cue[0]) else "correct" if REVISE.fullmatch(cue[0]) else "pause"
            )
    if action == "observe" and re.search(r"という意味に(?:訂正|修正)|だと訂正|と訂正します", simple):
        action = "correct"
    if re.fullmatch(
        r"(?:やはり|やっぱり|やっぱ|いや、)?(?:違う|間違えた|今のは間違い|それは違う)", simple
    ) and re.search(r"やっぱ|やはり|いや|今の|それは", bare):
        action = "correct"
    if (
        action == "observe"
        and RESTART.match(simple)
        and re.search(r"意味|指す|のこと|違う|撤回|訂正|言い直", simple)
    ):
        action = "correct"
    if simple in {"そうじゃない", "そうではない", "そうじゃなかった"} and re.match(
        r"^(?:いや|ごめん|失礼)", bare
    ):
        action = "correct"
    if simple.startswith(
        ("訂正したのは", "訂正するのは", "取り消したのは", "撤回したのは")
    ) and not OBJECT.search(simple):
        action = "observe"
    mode = "direct"
    if re.search(r"[？?]", shadow) or re.search(r"か$|かな$|のか$|ますか$|すの$", simple):
        mode = "asked"
    elif (
        OTHER_VOICE.search(bare)
        or NONLOCAL.search(bare)
        or (
            cue
            and re.search(
                r"(?:と|って)(?:は|も)?(?:言っ|書|聞|思|伝|述|頼|いう(?:文|例|言葉|語|表現|記述))",
                simple[cue.end() :],
            )
        )
    ):
        mode = "reported_or_conditional"
    elif (
        DENIED.search(simple[cue.start() :] if cue else simple)
        and not RESTART.match(simple)
        and not (action == "correct" and cue is None)
    ):
        mode = "denied"
    elif (
        cue
        and action in {"withdraw", "correct"}
        and not RESTART.match(simple)
        and not COMPLETED.fullmatch(simple[cue.start() :])
    ):
        mode = "unconfirmed"
    elif not bare.strip("◇") or (not cue and any(WITHDRAW.search(t[2]) or REVISE.search(t[2]) for t in terms)):
        mode = "quoted"
    # Revoking a definition about another word is not a request to switch.
    shift = term is not None and action not in {"withdraw", "pause"} and mode == "direct"
    if mode == "direct" and re.search(r"(?:取り消し|撤回)(?:自体|そのもの)?を(?:取り消|撤回)", simple):
        action = "pause"
    if mode == "direct" and term and re.search(r"あとで|後で|後回し|後ほど|ひとまず置", bare):
        action = "pause"
    if mode == "direct" and term and REVISE.search(bare) and CHANGE.search(bare):
        shift = True
    whole = bool(re.search(r"すべて|全て|一切|全部|両方|まとめて|ここまで", simple))
    selected = None
    if cue and action != "observe":
        topic = simple[: cue.start()]
        topic = re.sub(r"(?:の)?(?:説明|意味|解釈|定義|話|発言|ほう|方)?(?:だけ|のみ)?(?:を|は|も)?$", "", topic)
        selected = sense_of(topic)
        if not selected:
            for _, _, label in terms:
                if "意味" in label or "こと" in label:
                    selected = sense_of(re.split(r"(?:という|の|って)?意味|のこと", label)[0])
    if action == "correct" and re.search(r"(?:意味に|だと|に)(?:訂正|修正|言い直)", simple):
        # The named sense in a replacement is the new reading, not the former one.
        selected = None
    if cue and action in {"withdraw", "pause", "correct"}:
        # A named unrelated explanation ("taxes", "time", ...) is not the last definition.
        named = re.search(r"([一-鿿ァ-ヿー]+)の(?:説明|定義|意味|解釈)", simple[: cue.start()])
        if (
            named
            and not selected
            and not term
            and not sense_of(named[1])
            and not re.fullmatch(r"今|先|先程|直前|前|当初|最初|自分|私|僕|最後|先日|上|直近", named[1])
        ):
            action = "observe"
    if action == "correct" and term and term != "opening" and "訂正" in simple and "だけ" in simple:
        shift = False
    if (
        action in {"withdraw", "correct", "pause"}
        and re.search(r"どちらか|片方|いずれか|一方だけ", simple)
        and not selected
    ):
        selected = "?"
    return action, mode, term, shift, whole, selected


def rewrite(raw):
    """Peel off a self-correction marker for interpretation, not for evidence."""
    text = raw.strip()
    text = re.sub(r"^[.…‥・ ]*(?:いや|違う|訂正|ごめん|言い直すと)[、，,：:]\s*", "", text)
    text = re.sub(r"^(?:正しくは|正確には|言い直すと|改めて言うと)[、，,]?\s*", "", text)
    text = re.sub(r"(意味|のこと)[でに](?:言い直|訂正|修正)(?:す|する|します)(?=[。！!]*$)", r"\1だ", text)
    text = re.sub(r"だと訂正(?:する|します)(?=[。！!]*$)", "という意味だ", text)
    if "でも、" not in text:
        text = re.sub(r"(意味|のこと)でもない(?=[。！!]*$)", r"\1ではない", text)
    return text


# Identify the object of an edit before searching earlier speech.
EDIT_VERB = r"(?:取り消す|取り消した|撤回する|撤回した|取り下げる|取り下げた|訂正する|訂正した|修正する)"
INVERTED = re.compile(r"(?P<verb>" + EDIT_VERB + r")のは[、，,]?(?P<object>.+?)(?:だけ|のみ)?(?:です|だ)?$")
EDIT_AT_END = re.compile(r"(?:撤回|取り消|取り下げ|訂正|修正)")
LABELS = {
    "business": r"営業|開店|休業|商い|閉店",
    "accepting": r"受け?付|申請|申し込|申込",
    "physical": r"扉|ドア|開閉|物理|隙間|引き戸|シャッター",
    "vacant": r"空席|席の空き|空き枠|予約枠|満席",
}
REFERENCE = re.compile(r"今の|いまの|前の|先の|先ほどの|さきほどの|さっきの|直前の|上の|その|この|あの|前言")
STATE_REPORT = re.compile(
    r"(?:だと|だったと|ですと|ていると|ていないと|って|と)(?:説明|報告|連絡|案内|伝達|言っ|伝え|述べ|書い|知らせ|話し)"
    r"(?:し?た|した)?(?:件|部分|こと|内容|話|分|箇所)|"
    r"状態報告|現況|営業状況|受付状況|開閉時刻|時刻の|事実の報告"
)
MEANING_EDIT = re.compile(r"意味|読み|解釈|語義|定義|を指す")
AMBIG_TARGET = re.compile(r"どちらか|いずれか|片方|一方だけ|どっちか|どれか|どれを|不明")
PREFACE = re.compile(
    r"^(?:ごめん(?:なさい)?|失礼|すみません|もう一度|もう一回|改めて|再度|再び|やっぱり|[、，,.…‥\s])+"
)
WRITTEN_OPEN = re.compile(r"(?:開いて|あいて|開く)")
WRITTEN_VACANT = re.compile(r"(?:空いて|空く)")


def resolve(part, focus):
    action, mode, name, shift, whole, selected = intent(part)
    outside_text, quoted = outside(part)
    bare = re.sub(r"\s+", "", outside_text).rstrip(PUNCT)
    clean = PREFACE.sub("", bare)
    scope = {"domain": "meaning", "senses": [], "uncertain": False, "sign": None, "match": "recent"}
    # Quoted wording may name the word being corrected. Quoted commands have no force.
    special = False
    for _a, b, label in quoted:
        right = outside_text[b:]
        if re.search(r"意味|説明|取り消|撤回|訂正|[。！]", label):
            continue
        if not (TERM_END.match(right) or re.match(r"の(?:読み|解釈|方|定義|語義)", right)):
            continue
        if re.match(r"ではなく|じゃなく", right):
            continue
        if WRITTEN_VACANT.search(label) and not WRITTEN_OPEN.search(label):
            name = "other:" + label
            shift = bool(re.search(r"次は|今度は|まず|移る|に移|切り替え", bare))
            special = True
        elif WRITTEN_OPEN.search(label):
            name = "opening"
            special = True
        if special:
            break
    inverted = INVERTED.fullmatch(clean)
    verb = EDIT_AT_END.search(clean)
    obj = clean[: verb.start()] if verb else clean
    is_question = bool(re.search(r"[?？]", outside_text) or re.search(r"(?:ですか|かな|のか|ますか)$", bare))
    shield = (
        is_question
        or OTHER_VOICE.search(bare)
        or re.search(
            r"なら|仮に|もし|つもり|撤回したい|訂正したい|必要|例文|見本|という文|と引用|とある|と書|と発言", bare
        )
    )
    if not shield:
        if inverted:
            obj = inverted["object"]
            if re.search(r"説明|意味|読み|定義|解釈|主張|ほう|方|部分|件|報告|発言", obj):
                mode = "direct"
                action = "correct" if inverted["verb"].startswith(("訂正", "修正")) else "withdraw"
                shift = False
        elif re.fullmatch(
            r"(?:今|いま|直前|前|先|さっき|先ほど|さきほど|この|その)(?:の)?"
            r"(?:説明|定義|発言|解釈|話|読み|答え)?(?:は|を)(?:無し|なし|ナシ)(?:で|にする|です)?",
            clean,
        ):
            action, mode, shift = "withdraw", "direct", False
        elif re.fullmatch(r"(?:訂正|修正)(?:する|します)?(?:[、，,：:].*)?", clean):
            action, mode = "correct", "direct"
            obj = ""
        elif (
            verb
            and COMPLETED.fullmatch(clean[verb.start() :])
            and (
                AMBIG_TARGET.search(obj)
                or re.search(r"だけ|のみ|についての説明|を支持|を除外|の読み|の解釈", obj)
                or re.search(r"さきほどの", obj)
            )
            and action == "observe"
            and not NOT_AN_EDIT.search(obj)
        ):
            action = "correct" if verb[0] in ("訂正", "修正") else "withdraw"
            mode = "direct"
    if action not in ("observe", "shift"):
        if not MEANING_EDIT.search(obj) and STATE_REPORT.search(obj):
            scope.update(domain="state_report", match="not_a_definition")
        elif re.search(r"引用の訂正|引用部分|引用した箇所|誤字|表記だけ|予約だけ|日付だけ|時刻だけ", obj):
            scope.update(domain="other", match="not_a_definition")
        if action == "correct" and (not verb or re.search(r"(?:意味に|だと|に)(?:訂正|修正|言い直)", clean)):
            obj = ""
        options = [sense for sense, pattern in LABELS.items() if re.search(pattern, obj)]
        if selected and selected != "?" and not options:
            options = [selected]
        ambiguous = bool(AMBIG_TARGET.search(obj) or selected == "?")
        if len(options) > 1 and not re.search(r"両方|どちらも|双方|いずれも|すべて", obj):
            ambiguous = True
        if options or ambiguous:
            scope.update(
                senses=options, uncertain=ambiguous, match="specified" if not ambiguous else "unresolved"
            )
        if re.search(r"否定した|除外した|退けた", obj):
            scope["sign"] = "exclude"
        elif re.search(r"支持した|肯定した|採った", obj):
            scope["sign"] = "support"
        if scope["domain"] != "meaning" or (name and name != "opening" and inverted):
            shift = False
    if special and name != "opening" and action != "observe":
        shift = False
    return action, mode, name, shift, whole, scope


# Ordered reference is resolved before testing whether the selected row is active.
# No lookup tables of example sentences, external data or user/session metadata.
CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
KANJI = "〇一二三四五六七八九"
# Consume the *entire* digit run, even when it denotes an invalid or absent row.
DIGITS = "0-9０-９〇零一二三四五六七八九十百千万億兆"
NUM = (
    r"(?<!["
    + DIGITS
    + r"])(?:["
    + DIGITS
    + r"]+|ひと|ふた|みっ|よっ|いつ|むっ|なな|やっ|ここの)(?!["
    + DIGITS
    + r"])"
)
POSITION = re.compile(
    r"(?:第)?(" + NUM + r")(?:つ目|番目|件目|個目|点目|文目|番|つめ|ばんめ|度目|回目|箇所目|か所目|行目)|"
    r"第(" + NUM + r")(?:の|項|点)|(?:番号|第)[：:]?(" + NUM + r")|(?:説明|定義|報告|依頼)[番号]*(" + NUM + r")|"
    r"(?<![" + DIGITS + r"])([0-9０-９]+)(?=の(?:説明|報告|依頼|定義)|[をはも])|"
    r"([" + CIRCLED + r"])|[（(](" + NUM + r")[）)]"
)
HEADER = re.compile(
    r"^\s*(?:([①-⑳])|[（(](" + NUM + r")[）)]|(" + NUM + r")[．.：:、）)]|"
    r"(?:第)?("
    + NUM
    + r")(?:つ目|番目|件目|点目)(?:は|[、：:])|第("
    + NUM
    + r")(?:の説明|の定義|項|の報告|の依頼)[：:])\s*"
)
REFERENCE_NOUN = re.compile(
    r"(説明|解釈|定義|読み方|意味づけ|意味|語義|言葉|除外|主張|報告|現況|現状|状態|依頼|頼み|お願い|リクエスト|発言|文|項目)"
)
REQUEST_WORD = re.compile(r"お願い|頼み|頼んだ|依頼|リクエスト|道案内|お願いした|指示")
REPORT_WORD = re.compile(r"現況|現状|報告|状況|実況|目撃|観測|今の状態|案内した|って言ったところ")
DEF_WORD = re.compile(r"意味|解釈|定義|説明|指す|読み|除外|支持|言葉")
REQUEST_FORM = re.compile(
    r"(?:お願い(?:します)?|頼む|(?:して|教えて|送って|買って|買っといて|取って|取っといて|返して|調べて|"
    r"連絡して|届けて|予約して|確認して|待って|持ってきて|取っておいて|見せて|知らせて|かけて|添えて|付けて|送っといて|受け取って|よろしく)"
    r"(?:ね|よ|ほしい|ください|くれる|もらえる|おいて)?)$"
)
REPORT_FORM = re.compile(
    r"(?:今は|現時点|現状|今日は|昨日|さっき|すでに|もう|現在|満席|休業|"
    r"営業中|受付中|全開|閉ま|空席|[一二三四五六七八九十0-9０-９]+(?:人|時|席|分)|"
    r"いた|だった|並んで|閉店|開店|だって|ている|てる|てない|ていない|終了)"
)
EDIT_MARK = re.compile(
    r"撤回|取り消|とりけ|取消|忘れて|取り下げ|引っ込め|なしで|なしに|なかったことに|"
    r"訂正|修正|言い直|取りやめ|保留|白紙に戻|(?:なし|無し|ナシ)(?:ね|よ)?$|無効に"
)
EDIT_FINAL = re.compile(
    r"(?:忘れて(?:ください)?|忘れよう|取り消しで|なかったことにして|取り下げとく|"
    r"取り下げて|撤回して|撤回する|取り消す|訂正する|取り下げる|取りやめる|なしで|なし|無し|ナシ)(?:ね|よ)?$"
)
OUTER_QUESTION = re.compile(r"(?:か|かな|のかな|ますか|だろうか|でしょうか|いいの|ですか)$")
UNSURE = re.compile(r"あれ|あの説明|例の説明|どっちか|どれか|片方|どちらか|一方だけ|いずれか|どちらだったか")
PAIR_SEP = re.compile(r"(?:[、，,]|[でと]|そして|それから|一方)[ 　]*$")
TERM_TOPIC = re.compile(
    r"^(?:は|とは|って(?:のは|いうのは)?|の(?:意味|説明|定義|こと|ほう|方|話)|"
    r"で(?:言った|聞いた|確認)|を(?:説明|訂正|修正)|について|には|に(?:戻|移)|と(?:言った|尋ねた|聞いた)のは)"
)


def number(raw):
    if not raw:
        return 0
    if raw in CIRCLED:
        return CIRCLED.index(raw) + 1
    raw = raw.replace("零", "〇")
    if re.fullmatch("[" + DIGITS + "]+", raw):
        # 0 is invalid. Never fall back to an interior suffix of an unparsed token.
        digits = "".join(str(KANJI.index(c)) if c in KANJI else c for c in raw)
        if digits.isdecimal():
            return int(digits)
        total = 0
        last = 10000
        digit = None
        for c in digits:
            if c.isdecimal():
                if digit is not None or int(c) == 0:
                    return 0
                digit = int(c)
            else:
                unit = {"千": 1000, "百": 100, "十": 10}.get(c)
                if not unit or unit >= last:
                    return 0
                total += (digit or 1) * unit
                last, digit = unit, None
        return total + (digit or 0)
    return {
        "ひと": 1,
        "ふた": 2,
        "みっ": 3,
        "よっ": 4,
        "いつ": 5,
        "むっ": 6,
        "なな": 7,
        "やっ": 8,
        "ここの": 9,
    }.get(raw, 0)


def number_match(m):
    return number(next(x for x in m.groups() if x))


def sequence_reference(s):
    context = re.split(r"(?:はそのままに|は残して|を残し|は維持し|を残して|はそのまま)[、，,]?", s)
    s = context[-1]
    s = re.sub(r"(?:最初|最後|冒頭|はじめ)に[、，,]?", "", s)
    if re.search(r"最後の二つのうち|最後の２つのうち|最後の2つのうち", s):
        return "tail", 2
    if re.search(r"前者|前の(?:ほう|方|文(?!字))|先に言った(?:ほう|方)", s):
        return "pair", 1
    if re.search(r"後者|後の(?:ほう|方|文(?!字))|後に言った(?:ほう|方)", s):
        return "pair", 2
    m = POSITION.search(s)
    if m:
        kind = (
            "label"
            if any(c in CIRCLED + "（(" for c in m[0])
            else "occurrence"
            if m[0].endswith(("度目", "回目", "箇所目", "か所目"))
            else "index"
        )
        return kind, number_match(m)
    if re.search(r"最初|はじめの|冒頭|先頭|初めの|先の(?:方|ほう)|一番前", s):
        return "index", 1
    if re.search(r"最後|直近|直前|末尾|いちばん後|一番後", s):
        return "last", 1
    return None


def term_from(label):
    if re.search(r"意味|説明|撤回|取り消|ことだ|。|[「『]", label):
        return None
    if WRITTEN_OPEN.search(label):
        return "opening"
    return "other:" + label


def named_head(raw):
    hidden, terms = outside(raw)
    for a, b, label in reversed(terms):
        tail = hidden[b:].lstrip()
        if re.search(r"◇(?:は|とは|って|には)[、，,]?$", hidden[:a]) and tail.startswith("の意味"):
            continue
        if (
            (tail.startswith("も") and (not a or hidden[:a].endswith("の")))
            or re.match(r"と(?:もう一度|再び)?(?:書いた|記した|言った)(?:所|ところ|箇所|部分)は", tail)
        ) and TERM_FRAME.search(tail):
            return term_from(label)
        if re.fullmatch(r"(?:閉まって(?:い)?る|空いて(?:い)?る)[?？]?", label) and re.match(
            r"と(?:聞いた|尋ねた|書いた)のは", tail
        ):
            return term_from(label)
        if not TERM_TOPIC.match(tail) or re.match(r"ではなく|じゃなく", tail):
            continue
        if re.search(r"(?:説明|解釈|意味|◇)(?:は|とは|って)[、，,]?$", hidden[:a]) and tail.startswith("の意味"):
            continue
        term = term_from(label)
        if term and (
            term == "opening"
            or DEF_WORD.search(hidden)
            or "の話" in tail
            or re.search(r"(?:分|円|時|人|歩|キロ|個)(?:以内|程度|以上|未満|以下|まで|だ|です|。)", tail)
            or re.search(r"(?:こと|の話|に戻|について|今度|のほう|と定義|の方|のこと|指す)", hidden)
        ):
            return term
    return None


def split_definitions(part):
    """Separate coordinated headword declarations; keep their whole-sentence evidence."""
    shadow, terms = outside(part)
    markers = re.finditer(
        r"[、，,]\s*(?=[①-⑳]|[（(][0-9０-９一二三四五六七八九]+[）)]|[0-9０-９]+[．.：:])", shadow
    )
    cuts = [0] + [m.end() for m in markers]
    for a, b, _label in terms:
        if a == 0 or not TERM_TOPIC.match(shadow[b:]):
            continue
        prev = shadow[max(cut for cut in cuts if cut < a) : a].rstrip()
        if (
            PAIR_SEP.search(prev)
            and re.search(r"(?:意味|のこと|ってこと|の意|を指す|ということ|◇(?:は|って))", prev)
            and not re.search(r"(?:ない|なく|それとも)[、，,]?$", prev)
        ):
            # Preserve the locator before a quoted headword, even when
            # a coordinated statement is separated at a comma.
            start = max(shadow.rfind(p, 0, a) for p in "、，,") + 1
            cuts.append(start if start and LOCATOR.fullmatch(shadow[start:a].strip()) else a)
    cuts = sorted(set(cuts))
    cuts.append(len(part))
    for i, (a, b) in enumerate(itertools.pairwise(cuts)):
        value = part[a:b]
        if i < len(cuts) - 2:
            value = re.sub(r"(?:で|と)?[、，,]\s*$", "", value)
        yield value


SELF = r"(?:(?:私|僕|ぼく|わたし|俺|自分|こちら|うち)(?:自身)?(?:は|も|が)[、，,]?)?"
POINTER = r"(?:この|その)(?:言葉|単語|用語|語句|語|表現)(?:には|は|を|に|で|とは|って)[、，,]?"
REFER = re.compile(r"^" + SELF + POINTER)
MEANING_NOUN = r"(?:意味|定義|解釈|読み方|読み|説明|用法|語義)"
TAKE = (
    r"(?:採用(?:する|した|します|しました)|採る|採った|採ります|支持(?:する|した|します)|受け入れ(?:る|た|ます))"
)
REJECT = r"(?:退け(?:る|た|ます)|除外(?:する|した|します)|否定(?:する|した|します))"
ADOPT = re.compile(
    SELF
    + r"(?:(?P<label>[^「『◇、，,。！？?!]{1,32}?)(?:については|について|では|の)[、，,]?)??"
    + SELF
    + r"(?:[「『](?P<word>[^「『」』]{1,28})[」』]の)?"
    + r"(?:(?P<point>この|その|今の|直前の|先ほどの|さっきの|上の|先の)?"
    + MEANING_NOUN
    + r"|(?P<it>これ|それ))(?:を|は)(?:ここで(?:も|は)?|そのまま|自分のものとして|正式に|私も|僕も)*"
    + TAKE
    + r"(?:よ|ね|よね)?"
)
WRITTEN = re.compile(
    r"^(?:◇+)(?:と(?:書いた|記した|言った|尋ねた|聞いた|書いたりした)(?:件|部分|箇所|ところ)?"
    r"(?:だけど|だけれども?|だが|ですが|だよね|のだが|が|けど|けれども?)?|について(?:だが|だけど)?)$"
)


def discourse_parts(value):
    """Keep the bridge in the first literal clause and the speaker's act in the next."""
    shadow, terms = outside(value)
    if len(terms) == 1:
        for comma in re.finditer(r"[、，,]\s*", shadow):
            prefix, suffix = shadow[: comma.start()], value[comma.end() :]
            if WRITTEN.fullmatch(prefix) and REFER.match(suffix):
                yield value[: comma.end()].rstrip()
                yield suffix
                return
            if (
                comma.start() >= terms[0][1]
                and MEANING_EDIT.search(terms[0][2])
                and (REFER.match(suffix) or ADOPT.fullmatch(suffix.rstrip(PUNCT)))
            ):
                yield value[: comma.end()].rstrip()
                yield suffix
                return
    yield value


def stage(text):
    out = []
    for sentence, (a, b, damaged) in enumerate(sentences(text), 1):
        while a < b and text[a].isspace():
            a += 1
        while b > a and text[b - 1].isspace():
            b -= 1
        if a == b:
            continue
        src = {"start": a, "end": b, "exact": text[a:b]}
        if damaged:
            out.append((sentence, src, "", True))
            continue
        raw = text[a:b]
        for left, right in parts(raw):
            part = raw[left:right]
            if not part.strip() or (not PREFIX.sub("", part.strip()) and right < len(raw)):
                continue
            for clause in discourse_parts(part):
                for sub in split_definitions(clause):
                    if sub.strip():
                        out.append((sentence, src, sub, False))
    return out


# Bind a locally stated word use to an occurrence. Store literal evidence
# separately from the identity used for comparisons. No lookups or coreference API.
PLACE = r"(?:見出し|小見出し|表題|題名|タイトル|本文|脚注|注釈|注記|序文|前書き|あとがき|冒頭|末尾|先頭|文頭|文末|前半|後半|表紙|裏表紙)"
ORD = r"(?:" + NUM + r")(?:回目|度目|箇所目|か所目)"
LOC = re.compile(
    r"(?P<label>" + PLACE + "|" + ORD + r")(?=では|での|は|の|を|だけ|のみ|について|にある|に出|[、，,：:])"
)
WORD = r"(?:[「『](?:開いて(?:い)?る|開いて(?:い)?ない|あいてる)[？?]?[」』]|開いて(?:い)?る)"
LEAD = re.compile(r"^(?:私の|僕の|ここでの|ここでいう)?" + WORD + r"(?:について|とは|は|の|って)?[、，,]?")
SETUP = re.compile(r"(?:開いて(?:い)?る|あいてる).*(?:二|三|２|３|2|3|複数)(?:か所|箇所|つ|点|回|度)")
LONG_MARK = re.compile(
    r"^(?:第)?(" + NUM + r")(?:番目|つ目|件目|点目|番|項)(?:の)?(?:説明|定義|意味|主張|項目)[。！!]*$"
)
DENY_FRAME = r"(?:(?:では|でも|じゃ|で)(?:ない|なかった)|ではありません)"
SITE_END = re.compile(
    r"(?:(?:という|って|の)?(?:意味|こと|定義|用法)|を指す|を指し|を意味し|を意味する|を指さない|を指していない|を指していません)"
    r"(?P<end>"
    + DENY_FRAME
    + r"|だよ?|です|だった|でした|で|にした|とした|である|にする|に替え(?:る|ます)|に変え(?:る|ます)|に訂正(?:する|します))?$"
)
SITE_BRANCH = re.compile(
    r"^(?P<site>[^、，,。！？「」『』]{1,18}?)(?:の(?:ほう|方)は|については|では|は|の(?:ほう|方)?だけ[、，,]?|だけ[、，,]?|(?:の|で|では|にある)"
    + WORD
    + r"(?:は|とは|も))[、，,]?(?P<body>.+)$"
)
RESERVED = re.compile(
    r"今|直前|さっき|先ほど|あれ|どちら|どっち|他|元|一方|両方|訂正|この|その|あの|説明|否定|意味|先の|後の|前の|最初|最後|前者|後者"
)
TERM_FRAME = re.compile(r"(?:こと|意味|説明|定義|と決め|を指す|とする)")
NON_ASSERT = re.compile(
    r"仮に|たとえば|例えば|かもしれ|したら|としても|だとすると|見本|引用|例文|でしょうか|なら|だろう|と言われ|と話した|書いてある|[？?]$"
)


def bind_location(name):
    if name == "最初":
        return "occurrence:1"
    if re.fullmatch(ORD, name):
        return "occurrence:" + str(number(re.sub(r"(?:度目|回目|箇所目|か所目)$", "", name)))
    return "place:" + name


def semantic_body(part):
    part = re.sub(r"(?:よね|ね|よ)$", "", part.strip(" 　、，,").rstrip(PUNCT))
    if part.endswith("意味はない"):
        stem = re.sub(r"(?:という|って|の)?意味はない$", "", part)
        return clean(stem), True, True
    m = SITE_END.search(part)
    negative = bool(
        m
        and (re.fullmatch(DENY_FRAME, m["end"] or "") or re.search("指さない|指していない|指していません", m[0]))
    )
    body = clean((part[: m.start()] if m else part).rstrip("、，,"))
    return body, negative, bool(m)


# A literal locator is licensed by the construction Xの「語」は, not by a
# dictionary of place names. Bind the two dimensions separately. Explicit
# ordinals such as 二つ目 still use the original explanation sequence.
LOCATOR = re.compile(r"([^◇、，,。！？?!\n]{1,40}?)(?:の|での|で|では|にある|に書いた|に出てくる)$")
TOPIC = re.compile(r"(?:とは|は|も|に(?=[^。！？、]{1,55}意味はない)|って(?:いうのは)?)[、，,]?")


def located_parts(value):
    shadow, terms = outside(value)
    if not terms or NON_ASSERT.search(shadow) or OTHER_VOICE.search(shadow) or RESERVE.search(shadow):
        return None
    heads = []
    for a, b, word in terms:
        start = max(shadow.rfind(p, 0, a) for p in "、，,") + 1
        where = LOCATOR.fullmatch(shadow[start:a].strip())
        topic = TOPIC.match(shadow, b)
        term = term_from(word)
        if not where or not topic or not term or not word or len(word) > 28:
            return None
        label = where[1].removeprefix("ここの")
        if re.fullmatch(r"ここで|ここ|私|僕|自分|今回|今|先ほど|さっき|直前|前|他人|誰か|もう一つ", label):
            return None
        if POSITION.fullmatch(label) and not re.fullmatch(ORD, label):
            label = None
        heads.append((start, topic.end(), term, label))
    if heads[0][0] or len(heads) > 20:
        return None
    if all(
        term == "opening" and label and re.fullmatch(PLACE + "|" + ORD, label) for _, _, term, label in heads
    ) and (existing := distribution(value, False)):
        return existing
    pieces = []
    for i, (a, b, term, label) in enumerate(heads):
        end = heads[i + 1][0] - 1 if i + 1 < len(heads) else len(value)
        raw = value[a:end].strip()
        body, deny, framed = semantic_body(value[b:end])
        info = {"key": bind_location(label) if label else None, "label": label, "term": term}
        if framed:
            info["body"] = body
        pieces.append((raw, info, body, deny, framed))
    # Let the regular interpreter handle an independently framed assertion,
    # especially a question, a double negative or another speaker's report.
    shared = len(pieces) > 1 and pieces[-1][4] and not pieces[-1][3]
    for raw, info, body, deny, framed in pieces:
        marked = framed and (raw.rstrip(PUNCT).endswith("意味はない") or raw.rstrip(PUNCT).endswith("を指す"))
        referent = body.removesuffix("状態") if marked and body.endswith("ている状態") else body
        if (
            (len(pieces) > 1 or marked)
            and (framed or shared)
            and (sense := sense_of(referent))
            and not (
                re.search("[、，,]", body)
                or AMBIGUOUS.search(body)
                or HYP.search(body)
                or EDIT_MARK.search(body)
                or (deny and STATE_NEG.search(body))
            )
        ):
            info.update(body=body, reading=sense, deny=deny, framed=framed)
    return [(raw, info) for raw, info, *_ in pieces]


def named_replacement(value):
    """A completed change to a named term or a named site, preserving the evidence."""
    raw = PREFACE.sub("", value.strip().rstrip(PUNCT))
    shadow, terms = outside(raw)
    if (
        NON_ASSERT.search(shadow)
        or OTHER_VOICE.search(shadow)
        or RESERVE.search(shadow)
        or HYP.search(shadow)
        or re.search(r"[?？]", outside(value)[0])
    ):
        return None
    change = re.fullmatch(
        r"([^、，,]{1,64}?)(?:の(?:方|ほう))?(?:の(?:意味|説明|定義|解釈|読み|語義|用法))?"
        r"(?:だけ|のみ)?(?:を|は|だけ|のみ|、)[、，,]?"
        r"(.+?)(?:という|って|の)?意味に(?:直(?:す|した|します|しました)|"
        r"(?:訂正|変更|修正)(?:する|した|します|しました)?|(?:替え|変え)(?:る|た|ます|ました))(?:よ|ね)?",
        shadow,
    )
    if not change or len(terms) > 1 or "◇" in change[2]:
        return None
    label = change[1].removesuffix("について")
    term = None
    if terms:
        a, b, word = terms[0]
        if b != change.end(1) or not (term := term_from(word)):
            return None
        where = LOCATOR.fullmatch(shadow[:a])
        if a and not where:
            return None
        label = where[1] if where else None
    if label and (RESERVED.fullmatch(label) or re.fullmatch(ORD, label)):
        return None
    body = change[2].rsplit("から", 1)[-1]
    sense = sense_of(body)
    if not sense:
        return None
    return [
        (
            value,
            {
                "key": bind_location(label) if label else None,
                "label": label,
                "term": term,
                "body": body,
                "reading": sense,
                "deny": False,
                "framed": True,
                "replacement": True,
            },
        )
    ]


def distribution(value, introduced):
    """Split only coordinated, explicitly framed clauses. Not a general comma splitter."""
    s = value.strip()
    outer, quoted = outside(s)
    if OTHER_VOICE.search(outer) or NON_ASSERT.search(outer) or RESERVE.search(outer):
        return None
    if any("意味" in v or "撤回" in v for _, _, v in quoted):
        return None
    raw = s.rstrip(PUNCT)
    lead = LEAD.match(raw)
    rest = raw[lead.end() :] if lead else raw
    # Do not turn assertions about similarly placed other words into definitions of the query.
    if any(not re.fullmatch(r"開いて(?:い)?(?:る|ない)[?？]?|あいてる[?？]?", v) for _, _, v in quoted):
        return None
    # A repeated particle supplies the scope of the final negation to each clause.
    denied = re.fullmatch(
        r"(.+?)も[、，,]?(.+?)も(?:指していません|指していない|指さない|意味していない|意味しない)", rest
    )
    if denied and not re.search(r"わけ|とは限ら|どちら", rest):
        entries = [(b, sense_of(b)) for b in denied.groups()]
        if all(v for b, v in entries):
            return [(b, {"key": None, "label": None, "body": b, "reading": v, "deny": True}) for b, v in entries]
    if not (
        lead
        or introduced
        or LOC.search(raw)
        or HEADER.match(raw)
        or re.search(PLACE + r"(?:で|の|では|にある)" + WORD, raw)
        or re.search(r"の(?:方|ほう)は|については", raw)
    ):
        return None
    replace = re.fullmatch(
        r"(" + PLACE + "|" + ORD + r")(?:の(?:方|ほう))?(?:の" + WORD + r")?"
        r"(?:の(?:意味|解釈|定義|説明))?(?:だけ|のみ)?(?:を|は|だけ|のみ|、)[、，,]?"
        r"(.+?)(?:という|の)?意味に(?:直す|直します|訂正|変更|修正|替え|変え)(?:る|ます|する|します)?",
        rest,
    )
    if replace:
        label = replace[1]
        body = replace[2].rsplit("から", 1)[-1]
        sense = sense_of(body)
        if sense:
            return [
                (
                    raw,
                    {
                        "key": bind_location(label),
                        "label": label,
                        "body": body,
                        "reading": sense,
                        "deny": False,
                        "framed": True,
                        "replacement": True,
                    },
                )
            ]
    rawpieces = re.split(r"[、，,]", rest)
    if len(rawpieces) > 1 and re.fullmatch(r"(?:という|の)?意味.*", rawpieces[-1]):
        rawpieces[-2:] = ["、".join(rawpieces[-2:])]
    if len(rawpieces) > 1 and re.fullmatch(r".{1,20}?(?:だけ|のみ|については|では|は)", rawpieces[0]):
        rawpieces[:2] = ["、".join(rawpieces[:2])]
    if not rawpieces or len(rawpieces) > 20:
        return None
    items = []
    for piece in rawpieces:
        chunk = piece.strip()
        label = None
        if h := HEADER.match(chunk):
            body = re.sub(r"^は", "", chunk[h.end() :])
        else:
            hit = SITE_BRANCH.match(chunk)
            if not hit:
                return None
            label = hit["site"]
            # An initial expression can introduce a numbered series.
            first = label == "最初" and not items and len(rawpieces) > 1 and re.match(ORD, rawpieces[1].strip())
            if not first and not re.fullmatch(PLACE + "|" + ORD, label):
                if len(rawpieces) == 1 or RESERVED.search(label):
                    return None
                if not re.search("の方は|のほうは|については|では", chunk) and not lead:
                    return None
            body = hit["body"]
        parsed, deny, framed = semantic_body(body)
        sense = sense_of(parsed)
        if not sense and label and re.search(r"開口|隙間|閉じ|開い", parsed):
            sense = sense_of(label + "の" + parsed)
        if not sense or re.search(r"または|それとも|あるいは|のどちら|取り消|撤回", parsed):
            return None
        items.append(
            (
                chunk,
                {
                    "key": bind_location(label) if label else None,
                    "label": label,
                    "body": parsed,
                    "reading": sense,
                    "deny": deny,
                    "framed": framed,
                },
            )
        )
    if not items[-1][1]["framed"]:
        return None
    if all(not meta["label"] for _, meta in items) and len(items) == 1:
        return None
    if items[-1][1]["deny"] and any(not info["framed"] for _, info in items[:-1]):
        return None
    if len(items) == 1 or any(meta["key"] for _, meta in items):
        return items
    return None


def staged(text):
    """Give every emitted unit its original sentence, literal clause and optional site."""
    out = []
    pending = None
    introduced = False
    for sentence, src, raw, broken in stage(text):
        if broken:
            out.append((sentence, src, raw, broken, {}))
            pending = None
            introduced = False
            continue
        raw = raw.strip()
        if label := LONG_MARK.fullmatch(raw):
            pending = number(label[1])
            out.append((sentence, src, raw, False, {"heading": True}))
            continue
        # Numbered ellipses may share the frame at the end of the same sentence.
        source = src["exact"]
        batch = named_replacement(raw) or located_parts(raw) or distribution(raw, introduced)
        if (
            not batch
            and HEADER.match(raw)
            and re.search(r"[、，,]\s*(?:[①-⑳]|[（(])", source)
            and (SITE_END.search(source.rstrip(PUNCT)) and not NON_ASSERT.search(outside(source)[0]))
        ):
            h = HEADER.match(raw)
            body, denied, framed = semantic_body(re.sub("^は", "", raw[h.end() :]))
            sense = sense_of(body)
            if sense and (framed or not semantic_body(source)[1]):
                batch = [(raw, {"key": None, "label": None, "body": body, "reading": sense, "deny": denied})]
        if not batch:
            batch = [(raw, {})]
        start = src["start"]
        if out and out[-1][1] == src:
            start = out[-1][4].get("clause", {}).get("end", start)
        for chunk, meta in batch:
            if pending is not None:
                meta["number"] = pending
                pending = None
            at = text.find(chunk, start, src["end"])
            if at < 0:
                at = text.find(chunk, src["start"], src["end"])
            if at >= 0:
                meta["clause"] = {"start": at, "end": at + len(chunk), "exact": chunk}
                start = at + len(chunk)
            if meta.get("reading"):
                meta["replacement"] = bool(meta.get("replacement") or re.search(r"に(?:替え|変え|訂正)", chunk))
            out.append((sentence, src, chunk, False, meta))
        introduced = bool(SETUP.search(raw) or re.search(r"用法を区別|意味を区別", raw))
    return out


def site_ref(obj, rows):
    hints = [r["label"] for r in rows if r.get("label")]
    # Match a complete nominal phrase first. Neither a known suffix of an
    # unknown name nor a digit embedded in a version is a substitute for it.
    target = PREFACE.sub("", obj)
    if re.fullmatch(
        SELF + r"(?:その|この)(?:否定|肯定|支持|除外|" + MEANING_NOUN + r")(?:だけ|のみ)?(?:を|は|も)?", target
    ):
        return None
    named = re.fullmatch(
        r"([^◇、，,]{1,40}?)(?:の◇+)?(?:の(?:言葉|語義|語|方|ほう))?"
        r"の(?:意味づけ|説明|定義|解釈|語義|指定|意味|読み|報告|依頼|否定|除外|支持|肯定)"
        r"(?:だけ|のみ)?(?:を|は|も)?",
        target,
    )
    if named and hints:
        label = named[1].removesuffix("について")
        if label not in hints:
            label = re.sub(r"^(?:さっき|先ほど|さきほど|今|直前)の", "", label)
        if label in hints and not re.fullmatch(ORD, label):
            return bind_location(label)
        if (
            "の方の" not in target
            and "のほうの" not in target
            and not (
                POSITION.fullmatch(label)
                or re.fullmatch(ORD, label)
                or RESERVED.fullmatch(label)
                or re.fullmatch(
                    r"私|私自身|僕|自分|先|前|後|直近|上|さきほど|いま|言葉|語|用語|定義|読み|解釈", label
                )
                or any(re.search(p, label) for p in LABELS.values())
            )
        ):
            return bind_location(label)
    for label in sorted(set(hints), key=lambda x: (-len(x), x)):
        if re.fullmatch(ORD, label):
            continue
        if re.search(
            r"(?:^|[、，,]|うち)(?:(?:さっき|先ほど|さきほど|今|直前)の)?"
            + re.escape(label)
            + r"(?=の|で|を|は|だけ|について|にある|のみ|に出|$)",
            target,
        ):
            return bind_location(label)
    m = LOC.search(obj)
    if (
        m
        and not re.fullmatch(ORD, m[0])
        and (m[0] not in ("先頭", "末尾", "冒頭") or any(r.get("label") == m[0] for r in rows))
    ):
        return bind_location(m[0])
    return None


def referenced_role(obj):
    if re.search(r"質問|問い", obj) and not DEF_WORD.search(obj):
        return "ask"
    if re.search(r"仮の|仮定|仮説", obj):
        return "hypothesis"
    if re.search(r"の案|紹介した|引用した|を引用|記録に", obj) and not REPORT_WORD.search(obj):
        return "mention"
    if re.search(r"の文(?:だけ|のみ|を|は|だ|です|$)", obj):
        return "sentence"
    return None


def selection(rows, part, action, mode, name, whole, scope, order, meta):
    """Apply explicit selectors to the object, never to a quoted or negated command."""
    hidden = outside(part)[0].strip().rstrip(PUNCT)
    if mode in ("asked", "reported_or_conditional"):
        return action, mode, name, whole, scope, order
    # In “not A but B”, only B supplies the referent of a final withdrawal.
    linked = re.split(r"(?:ではなく(?:て)?|じゃなく(?:て)?|取り消さず|撤回せず|取り下げず)[、，,]?", hidden)
    if (
        len(linked) > 1
        and re.search(r"(?:撤回|取り下げ|取り消)", linked[-1])
        and not (NON_ASSERT.search(hidden) or OTHER_VOICE.search(hidden) or OUTER_QUESTION.search(hidden))
    ):
        hidden = linked[-1]
        action, mode, name, _, whole, scope, order = edit_of(hidden, None)
    if re.search(r"(?:取り消した|撤回した|取り下げた)(?:と|という)(?:発言|報告|説明|話)", hidden):
        return "observe", "unconfirmed", name, whole, scope, None
    if re.search(
        r"(?:取り消さ|撤回し|取り下げ)(?:ない|ず|なかった|ません)|取り消すな$|撤回するな$|"
        r"(?:撤回|取り消し)(?:は|を)?(?:しない|しません|せず|しなかった)",
        hidden,
    ):
        # A second positive conjunct can still have an effect of its own.
        tail = re.split(r"(?:取り消さず|撤回せず|取り下げず)[、，,]", hidden)
        if len(tail) == 1:
            places = sorted({re.escape(r["label"]) for r in rows if r.get("label")})
            options = "|".join(["前者", "後者", PLACE, ORD, *places])
            target = r"(?:" + options + r")(?:の(?:説明|意味|定義|解釈))?(?:だけ|のみ)?(?:を|は|も)?"
            contrast = re.fullmatch(
                target + r"(?:取り消さ|撤回し|取り下げ)ない(?:が|けど|けれども?)[、，,]?"
                r"(" + target + r"((?:撤回|取り消|取り下げ).*))",
                hidden,
            )
            if contrast and COMPLETED.fullmatch(contrast[2]):
                tail = [hidden, contrast[1]]
        if len(tail) > 1 and EDIT_MARK.search(tail[-1]):
            hidden = tail[-1]
            action, mode, name, _, whole, scope, order = edit_of(hidden, None)
        else:
            return "observe", "unconfirmed", name, whole, scope, None
    if NON_ASSERT.search(hidden) or OTHER_VOICE.search(hidden) or OUTER_QUESTION.search(hidden):
        return action, mode, name, whole, scope, order
    if meta.get("replacement"):
        scope.update(object=meta["label"] or "", site=meta["key"], sign=None, senses=[], role="definition")
        return "correct", "direct", meta.get("term") or name, False, scope, None
    final = re.search(
        r"(?:取り消(?:す|します|した|しておく|しておきます)|取り下げ(?:る|ます|た)|"
        r"撤回(?:する|します|した)?|白紙に戻(?:す|します)|引っ込め(?:る|ます))"
        r"(?:よ|ね)?$",
        hidden,
    )
    inv = re.match(r"(?:取り消す|撤回する|取り下げる)のは[、，,]?(.+?)(?:です|だ)?(?:よ|ね)?$", hidden)
    obj = scope.get("object", hidden)
    if action == "correct" and not obj:
        obj = hidden
    if final:
        obj = hidden[: final.start()]
    elif inv:
        obj = inv[1]
    site = site_ref(obj, rows)
    role = referenced_role(obj)
    if site and re.search(r"(?:訂正|修正)(?:する|します)?$", hidden) and not NONLOCAL.search(hidden):
        action, mode = "correct", "direct"
        scope["object"] = obj
    if order and order[0] == "occurrence":
        role = role or domain(obj) or "definition"
    if not order and re.search("先頭|末尾", obj):
        order = sequence_reference(obj)
    if site:
        if site.startswith("place:"):
            # A site name can itself contain a report noun or a version number.
            remainder = obj.replace(site[6:], "", 1)
            if NOT_AN_EDIT.search(remainder) and not domain(remainder):
                return "observe", "unconfirmed", name, whole, scope, order
            if order:
                order = sequence_reference(remainder)
            role = referenced_role(remainder) or domain(remainder) or "definition"
        denied_site = re.search(r"(?:ではない|じゃない|以外の)(?:方|ほう|箇所|部分)", obj)
        if denied_site:
            alternatives = {r["site"] for r in rows if r["kind"] == "definition" and r.get("site")}
            if site not in alternatives:
                return "observe", "unconfirmed", name, whole, scope, order
            alternatives.discard(site)
            if len(alternatives) != 1:
                scope.update(skip_site=site, uncertain=True, role="definition")
                return "withdraw", "direct", name, False, scope, None
            site = next(iter(alternatives))
        # A locator may itself contain a sense word, e.g. 受付の札.
        # Re-read a named sense only in the selector after that locator.
        residual = obj.replace(site[6:], "", 1) if site.startswith("place:") else obj
        named_sense = re.search(r"の(.+?)の(?:意味|読み|解釈|否定|支持|除外|肯定)", residual)
        selected = sense_of(named_sense[1]) if named_sense else None
        scope.update(site=site, senses=[selected] if selected else [])
        if order and order[0] in ("last", "index") and not POSITION.search(obj):
            order = None
        role = role or domain(obj) or "definition"
    # A changed description of a location is not evidence of its identity.
    ref = re.search(r"(?:^|[、，,])([^、，,◇]{1,18})の(?:方|ほう)(?:の|だけ|のみ|を|は)", obj)
    if (
        ref
        and not site
        and not order
        and not RESERVED.search(ref[1])
        and not scope["senses"]
        and any(r.get("site") for r in rows)
    ):
        scope.update(unbound=ref[1])
        role = "definition"
    if role:
        scope["role"] = role
    # A quoted fragment of a definition can sound like a factual report.
    # Only take its sign when the speaker explicitly points inside that definition.
    fragment = re.search(
        r"(?:説明|定義|解釈|意味)のうち[、，,]?[^、，,]+?(?:のこと|という意味|の意味)"
        r"(だ|じゃない|ではない)と(?:言った|述べた|書いた)(?:部分|箇所|ところ)",
        obj,
    )
    if fragment and scope["senses"]:
        scope.update(role="definition", sign="support" if fragment[1] == "だ" else "exclude")
    if re.search(r"否定|除いた|除外した|退けた", obj):
        scope["sign"] = "exclude"
    if re.search(r"支持|肯定", obj):
        scope["sign"] = "support"
    # Identify both the reading and the direction of its use. A withdrawal
    # does not reverse the sign, even when another row names the same sense.
    if re.search(MEANING_NOUN + r"(?:を|は)" + TAKE, obj):
        scope.update(sign="support", role="definition")
    elif re.search(MEANING_NOUN + r"(?:を|は)" + REJECT, obj):
        scope.update(sign="exclude", role="definition")
    if meta.get("joint_choice") and hidden.endswith(("取り消して", "撤回して")):
        final = re.search(r"(?:取り消して|撤回して)$", hidden)
        obj = hidden[: final.start()]
    if (final or inv) and re.fullmatch(
        r"(?:私の|僕の)?(?:今の|直前の|先ほどの|その|この)?採用(?:の判断|の発言)?(?:だけ|のみ)?(?:を|は)?",
        obj.removeprefix(site[6:] + "の") if site and site.startswith("place:") else obj,
    ):
        scope.update(adoption=True, role="definition")
        role = "definition"
    if re.search(r"訂正した後|訂正後|言い直した後|改めた後", obj):
        scope.update(senses=[], role="definition")
        order = None
    if (final or inv) and not re.search(r"もし|希望|つもり|と聞い|という文|例示|言われ|必要|かどうか", hidden):
        qualified = bool(
            site
            or role
            or order
            or scope.get("sign")
            or re.search(r"訂正した後|訂正後", obj)
            or re.fullmatch(r"(?:今の|前の|直前の|さっきの)?(?:お願い|依頼|報告)(?:を|は|だけ|だけを)?", obj)
            or re.search(r"意味づけ|言葉の意味|定義", obj)
            and "してお" in hidden
        )
        if re.search(r"の(?:否定|肯定|支持|除外)", obj) and not scope.get("sign"):
            scope["sign"] = "exclude" if re.search(r"否定|除外", obj) else "support"
        if (site or order) and re.search(
            r"誤字|脱字|表記|書式|文字数|削除の依頼|句読点|改行|フォント|掲載|印刷|配信|予約だけ", obj
        ):
            scope.update(role="other")
            return "observe", "unconfirmed", name, whole, scope, order
        if qualified and not re.search(r"取消し?自体|撤回自体|取り消し自体", hidden):
            action, mode = "withdraw", "direct"
            scope["object"] = obj
    return action, mode, name, whole, scope, order


def domain(raw):
    if REQUEST_WORD.search(raw):
        return "request"
    if REPORT_WORD.search(raw) or (STATE_REPORT.search(raw) and not MEANING_EDIT.search(raw)):
        return "report"
    if DEF_WORD.search(raw):
        return "definition"
    if re.search(r"文目|文の|の文[をはも]", raw):
        return "sentence"
    return None


def edit_of(part, focus):
    action, mode, name, shift, whole, scope = resolve(part, focus)
    hidden, terms = outside(part)
    s = re.sub(r"\s+", "", hidden).rstrip(PUNCT)
    order = sequence_reference(s)
    trigger = EDIT_MARK.search(s)
    if trigger and not re.search(r"[?？]", hidden) and not OUTER_QUESTION.search(s):
        inverse = re.search(
            r"(?:取り消す|撤回する|取り下げる|取り消したい|訂正する|忘れる)のは(?:[、，,])?(.+)", s
        )
        obj = inverse[1] if inverse else s[: trigger.start()]
        if not (
            OTHER_VOICE.search(s)
            or re.search(
                r"たとえば|例えば|例文|という文|を引用|と書い|と言っ|と聞い|と話し|"
                r"なら|かもしれ|したら|する場合|だろう|必要|つもり|せず|したくない|"
                r"しません|撤回しない|取り消さない|しなかった|しないで|したことはない",
                s,
            )
        ):
            specific = bool(
                order
                or UNSURE.search(obj)
                or domain(obj)
                or "くだり" in obj
                or "除いた" in obj
                or "取下げ" in obj
            )
            if specific and (
                (inverse and not re.search(r"ない|ません|方が", obj))
                or EDIT_FINAL.search(s)
                or COMPLETED.fullmatch(s[trigger.start() :])
            ):
                unrelated = (
                    not order
                    and not name
                    and not REFERENCE.search(obj)
                    and re.match(r"^[一-鿿ァ-ヿー]+の(?:説明|解釈|定義)", obj)
                    and not any(re.search(v, obj) for v in LABELS.values())
                    and not re.search(r"戸|窓|門|先|自分|私|直近|最後|最初", obj)
                )
                if not unrelated and not (action == "observe" and NOT_AN_EDIT.search(obj) and not order):
                    action = "correct" if re.search(r"訂正|修正|言い直", trigger[0]) else "withdraw"
                    mode = "direct"
                    shift = False
        if action in {"withdraw", "pause", "correct"}:
            scope["object"] = obj
            if re.search(r"除いた|除外|否定した", obj):
                scope["sign"] = "exclude"
            if RESTART.match(s) or s.startswith(("訂正、", "訂正：")):
                scope["object"] = ""
            if action == "correct" and re.search(r"(?:だと|意味に|に)(?:訂正|修正|言い直)", s):
                scope["object"] = ""
            if not scope["senses"] and scope["object"]:
                for pattern, sense in (
                    (r"空室|席|満室", "vacant"),
                    (r"申込|予約(?!枠)|依頼の受付", "accepting"),
                    (r"戸(?!籍)|門|隙間|窓(?!口)", "physical"),
                    (r"商売|営業中", "business"),
                ):
                    if re.search(pattern, scope["object"]):
                        scope["senses"] = [sense]
                        break
    if action in {"withdraw", "pause", "correct"} and mode == "direct":
        for _a, b, label in terms:
            if not re.search(r"意味|説明|定義|の方|ほう|に関する|だけ|について", hidden[b:]):
                continue
            if term := term_from(label):
                name = term
                break
    return action, mode, name, shift, whole, scope, order


def unit_kind(value):
    shadow = outside(value)[0]
    raw = shadow.rstrip(PUNCT)
    if re.fullmatch(r"(?:これから|今から)?(?:順番に|順に|一つずつ)?説明(?:する|します|しよう)(?:ね|よ)?", raw):
        return "unknown"
    if REQUEST_FORM.search(raw):
        return "request"
    if re.search(r"意味|説明|ということ|ってこと|のこと|定義|を指す|を尋ね|を聞い|という解釈", shadow):
        return "definition"
    if REQUEST_WORD.search(raw):
        return "request"
    if REPORT_FORM.search(raw) or re.search(r".+のは.+[人円時分個台席]$", raw):
        return "report"
    return "unknown"


def resolve_order(pool, order):
    """Index into the immutable sequence, including withdrawn or unsupported rows."""
    typ, n = order
    if n <= 0:
        return [], "missing"
    if typ == "last":
        return pool[-1:], "last"
    if typ == "pair":
        if len(pool) != 2:
            return pool, "uncertain"
        return [pool[n - 1]], "index"
    marked = [r for r in pool if r["number"] is not None]
    if marked:
        hits = [r for r in marked if r["number"] == n]
        if typ != "label" and not hits and 1 <= n <= len(pool) and pool[n - 1]["number"] is None:
            return [pool[n - 1]], "index"
        return hits, "uncertain" if len(hits) > 1 else "number"
    if typ == "label":
        return [], "missing"
    return pool[n - 1 : n] if 1 <= n <= len(pool) else [], "index"


def choose(rows, part, action, name, whole, scope, order, next_part):
    raw = outside(part)[0].rstrip(PUNCT)
    obj = scope.get("object", raw)
    role = domain(obj)
    selected_term = name
    if scope["domain"] == "state_report":
        role = "report"
    if scope["domain"] == "other" and role is None:
        role = "unknown"
    if not role and re.search(r"頼んだ|送付|写真の|送って|注文のお願い", obj):
        role = "request"
    if action == "correct" and (DEF_WORD.search(raw) or re.search("のこと|ってこと", raw)) and not role:
        role = "definition"
    if action == "correct" and not PREFACE.sub("", obj).strip("、，,") and not role and next_part:
        hint = unit_kind(next_part)
        if hint != "unknown":
            role = hint
            selected_term = selected_term or named_head(next_part)
    if not role and (
        name
        or scope["sign"]
        or scope["senses"]
        or RESTART.match(raw)
        or re.search(r"言い直|違う|意味|解釈|読み|前言|訂正", obj)
    ):
        role = "definition"
    if not role and action == "correct" and re.search(r"正しくは|いや|違う|訂正|言い直", raw):
        role = "definition"
    role = scope.get("role", role)
    site = scope.get("site")
    if role in ("ask", "hypothesis", "mention"):
        candidates = [
            r
            for r in rows
            if r["kind"] == "mention" and (role == "mention" or r["claim"] and r["claim"]["use"] == role)
        ]
    elif role == "sentence":
        candidates = list(rows)
    else:
        candidates = [
            r
            for r in rows
            if r["kind"] in ("definition", "report", "request")
            or (r["kind"] == "unknown" and r["number"] is not None)
        ]
        if role:
            candidates = [r for r in candidates if r["kind"] == role]
    if site:
        candidates = [r for r in candidates if r.get("site") == site]
    if scope.get("subject"):
        candidates = [r for r in candidates if scope["subject"] in r["raw"]]
        if len(candidates) > 1:
            scope["uncertain"] = True
    if scope.get("actor"):
        candidates = [
            r
            for r in candidates
            if r.get("basis") and rows[r["basis"][0]].get("attribution", {}).get("exact") == scope["actor"]
        ]
    if scope.get("adoption"):
        candidates = [r for r in candidates if r.get("relation") == "adopt"]
    if scope.get("skip_site"):
        candidates = [r for r in candidates if r.get("site") != scope["skip_site"]]
    method = "site" if site else "named"
    if order:
        if role == "sentence" and order[0] == "index":
            candidates = [r for r in candidates if r["sentence"] == order[1]]
            method = "sentence"
        else:
            # A single statement with two senses is one explanation. Its rows
            # share a group. Duplicate printed item numbers still stay distinct.
            by_group = {}
            for r in candidates:
                g = r["sentence"] if role == "sentence" else r["group"]
                by_group.setdefault(g, []).append(r)
            slots = list(by_group.values())
            if order[0] == "tail":
                candidates = [r for slot in slots[-order[1] :] for r in slot]
                method = "tail"
            elif order[0] == "occurrence" and any(
                (r.get("site") or "").startswith("occurrence:") for r in candidates
            ):
                candidates = [r for r in candidates if r.get("site") == "occurrence:" + str(order[1])]
                method = "uncertain" if len({r["group"] for r in candidates}) > 1 else "occurrence"
            else:
                heads, method = resolve_order([slot[0] for slot in slots], order)
                chosen = {h["id"] for h in heads}
                candidates = [r for slot in slots if slot[0]["id"] in chosen for r in slot]
    ambiguous = scope["uncertain"] or method == "uncertain" or bool(UNSURE.search(obj))
    if selected_term:
        candidates = [r for r in candidates if r["term"] == selected_term]
    if scope["sign"]:
        candidates = [r for r in candidates if r["sign"] == scope["sign"]]
    # Match a repeated subject against its own clause, not the entire sentence.
    about = re.search(r"(?:^|[、，,])([^、，,の]{1,16})についての(?:否定|肯定|除外|支持)", obj)
    if about and not site:
        found = [r for r in candidates if (r.get("body") or "").startswith(about[1])]
        if found:
            candidates = found
    if scope.get("unbound"):
        ambiguous = True
        candidates = [r for r in candidates if r.get("site")]
        if candidates:
            sentence = candidates[-1]["sentence"]
            candidates = [r for r in candidates if r["sentence"] == sentence]
    if scope["senses"] and role not in ("report", "request"):
        candidates = [r for r in candidates if r["sense"] in scope["senses"]]
    if not order and not selected_term and action != "correct":
        # Detached descriptions may repeat part of the original wording.
        repeated = re.search(
            r"([一-鿿ァ-ヿー0-9０-９]+)(?:って|という)(?:いう)?(?:説明|話|報告|言った|のは)", obj
        )
        if repeated:
            hits = [r for r in candidates if repeated[1] in r["raw"]]
            if hits:
                candidates = hits
    if not order and re.search(r"(?:今の|直前の|この)?(?:二|２|2)つの(?:説明|意味|定義|主張)", obj):
        candidates = candidates[-2:]
        whole = True
    if (
        not order
        and not site
        and not whole
        and not selected_term
        and not scope["senses"]
        and not scope["sign"]
        and re.search(r"どちらの|片方|どこかの|いずれか|どっちの", obj)
    ):
        ambiguous = True
    if not order and not whole and (site or selected_term) and not re.search(r"さっき|直前|直近|今の", obj):
        active = [r for r in candidates if r["life"] == "active"]
        if any(r["site"] for r in active) and len({r["group"] for r in active}) > 1:
            candidates, ambiguous = active, True
    if not order and not ambiguous and not whole and candidates:
        last = candidates[-1]
        candidates = [r for r in candidates if r["group"] == last["group"]]
        method = "recent"
    ids = [r["id"] for r in candidates]
    return ids, ("uncertain" if ambiguous and ids else method if ids else "missing"), role


def interpret(part, explicit):
    """The source interval is never taken from these analysis-only paraphrases."""
    # An embedded question specifies the aspect at issue. Its answer may
    # be negative without denying that this was the intended sense.
    asked = re.fullmatch(
        r"[「『]開いて(?:い)?(?:る|ない)[？?]?[」』](?:とは|は|って)[、，,]?"
        r"([^、，,。！？?「」『』]+?)(?:の?かどうかを(?:尋ねた|確かめた|聞いた)(?:んだ|のだ)?|"
        r"の?かと(?:確かめる|確認する|尋ねる)意味(?:だ|です))[よね。！!]*",
        part,
    )
    if asked and not re.search("意味|引用|仮定|例文|と言った", asked[1]) and (sense := sense_of(asked[1])):
        return [(sense, True, "plain", "assert", "local")], "unresolved_reading"
    text = part
    if re.match(r"(?:どちらも|両方とも|いずれも)", text) and re.search(
        r"意味(?:で|では|でも)(?:ない|ありません)", text
    ):
        text = re.sub(r"^(?:どちらも|両方とも|いずれも)", "", text)
    text = re.sub(r"(意味|のこと)でもない(?=[。！!]*$)", r"\1ではない", text) if "でも、" not in text else text
    text = re.sub(r"ってのは[、，,]?", "は", text)
    text = re.sub(r"(?:よ|から)ね(?=[。！!]*$)", "", text)
    text = re.sub(r"聞いてないから(?=[。！!]*$)", "聞いてない", text)
    text = re.sub(r"の話はして(?:い)?ない(?=[よね。！!]*$)", "の話ではない", text)
    text = re.sub(r"かを聞いてるんだ", "かを聞いている", text)
    text = re.sub(r"かなんて聞(?:いちゃ|いて)ない", "かは聞いていない", text)
    text = re.sub(r"の話はしてない", "の話ではない", text)
    text = re.sub(
        r"という(?:意味|解釈)(?:を除外する|は含めて?い?ない|はない)(?=[よね。！!]*$)", "という意味ではない", text
    )
    text = re.sub(r"かどうかは対象外だ", "かどうかは聞いていない", text)
    text = re.sub(
        r"^(?:私|僕|自分|俺)が(聞いた|知りたかった|尋ねた)のは(.+?)かだよ?[。！!]*$",
        r"知りたいのは\2かどうかだ。",
        text,
    )
    text = re.sub(r"(?:の話じゃない|(?:という|って)?意味じゃない)し(?=[。！!]*$)", "の意味じゃない", text)
    text = re.sub(r"かなんて聞いちゃいない", "かは聞いていない", text)
    text = re.sub(r"かって聞いたんだ", "かを聞いたんだ", text)
    text = re.sub(r"か(?:を)?聞い(?:たの|てるんだ)(?=[。！!]*$)", "かを聞いたんだ", text)
    text = re.sub(r"かを聞いたんでもない", "かを聞いたわけではない", text)
    if explicit or re.search(r"開いて(?:い)?る|開いて(?:い)?ない", text):
        text = re.sub(r"かだよ?(?=[。！!]*$)", "かという意味だ", text)
        text = re.sub(r"(?:で|って)(?:確かめ|確認し)たかったのは", "で知りたかったのは", text)
        text = re.sub(r"(?:の意味は|っていうのは)[、，,]?", "は", text)
        text = re.sub(r"かどうか[。！!]*$", "かどうかだ。", text)
    offers, reason = infer(text)
    if re.search(r"仮に|意味にしたら|意味にするなら", outside(part)[0]):
        offers = [
            (s, f, n, "hypothesis", "premise") if u == "assert" else (s, f, n, u, c) for s, f, n, u, c in offers
        ]
    if re.search(r"意味[はを]含め", part):
        offers = [(s, f, "reading" if n == "both" else n, u, c) for s, f, n, u, c in offers]
    return offers, reason


ATTRIBUTION = re.compile(
    r"(?:(?:と(?:も)?|って)(?:ある|あった|書いてある|書かれている|記されている|記載されている|"
    r"述べた|言った|言って(?:い)?た|言って(?:い)?る|説明した|説明して(?:い)?る|話した|書いた|答えた)|"
    r"というのが[^「『◇、，,。！？?!]{1,24}の(?:説明|定義|解釈|考え|意見)(?:だ|です)?|"
    r"との(?:記述|説明|発言)(?:がある|だ|です)|を(?:引用|転記)した)"
    r"(?:ね|よ|が|けど|けれども?)?"
)


QUOTE_GAP = re.compile(r"^\s*$|…|‥|\.{3}|中略|欠落|聞き取れ(?:ない|ず)|判読不能|[（(\[【]省略[）)\]】]")


def quoted_definition(part):
    """Recognise a single explicit, attributed definition, including its own headword."""
    raw = part.rstrip(PUNCT + "、，,")
    outer, words = outside(raw)
    if len(words) != 1 or re.search(r"[？?]", outside(part)[0]) or RESERVE.search(outer) or HYP.search(outer):
        return None
    start, end, inner = words[0]
    if QUOTE_GAP.search(inner):
        return None
    if not ATTRIBUTION.fullmatch(outer[end:]) and (start or end != len(raw)):
        return None
    subject = named_head(inner)
    visible, terms = outside(inner)
    if not terms and re.match(r"^(?:ここでの)?開いて(?:い)?る(?:とは|は|って|の意味は)", inner):
        subject = "opening"
    if not subject or len(terms) > 1 or not TERM_FRAME.search(inner):
        return None
    if EDIT_MARK.search(inner) or OTHER_VOICE.search(inner) or re.search(r"[？?]|[。！!].", visible):
        return None
    # Interpret only the quoted proposition. Its force remains reported.
    readings = interpret(inner, True)[0]
    if subject == "opening" and not any(decide(*v) for v in readings):
        readings = speaker_frame(inner)
    if subject.startswith("other:"):
        # The regular interpreter deliberately blocks definitions of other
        # headwords. Parse the predicate alone while keeping its true subject.
        tail = inner[terms[0][1] :]
        head = TOPIC.match(tail)
        if not head:
            return None
        readings = interpret(tail[head.end() :], False)[0]
    if len(readings) != 1 or not (value := decide(*readings[0])) or value[2] != "assert":
        return None
    located = located_parts(inner)
    origin = located[0][1] if located and len(located) == 1 else {}
    return subject, origin.get("label"), [(*readings[0][:3], "quote", "reported")]


def adoption_source(rows, reported, point):
    """An unnamed adoption must follow one unambiguous quotation.

    A site can select a more distant quotation. Never fall back to another
    site, use, term or another copy merely because it has an equal sense.
    """
    label = point["label"]
    word = term_from(point["word"]) if point["word"] else None
    if point["word"] and not word:
        return None
    if label or word:
        pool = [
            rows[i]
            for i in reported
            if rows[i]["life"] == "active"
            and (not label or rows[i]["label"] == label)
            and (not word or rows[i]["term"] == word)
        ]
    else:
        if not point["point"] and not point["it"]:
            return None
        pool = []
        for row in reversed(rows):
            if row["id"] not in reported:
                break
            pool.append(row)
    if len(pool) == 1 and pool[0]["life"] == "active":
        return pool[0]
    return None


def nearby_word(rows, reported, idx):
    """Return an antecedent only within the immediately preceding, live unit."""
    if not rows or rows[-1]["event"] != idx - 1:
        return None
    prev = rows[-1]
    if prev["life"] != "active" or not prev["term"] or prev["term"] == "unknown":
        return None
    if len(rows) > 1 and prev["group"] == rows[-2]["group"]:
        return None
    if len(rows) > 1 and prev["id"] in reported and rows[-2]["id"] in reported:
        return None
    if prev["claim"] and prev["claim"]["use"] in ("ask", "hypothesis"):
        return None
    if (
        prev.get("relation")
        or named_head(prev["raw"])
        or WRITTEN.fullmatch(outside(prev["raw"])[0].rstrip(PUNCT + "、，,"))
    ):
        return prev
    if prev["id"] in reported:
        return prev
    return None


def speaker_frame(phrase):
    """Normalisation only after binding the term. Ignore questions and reports."""
    if NON_ASSERT.search(phrase) or RESERVE.search(phrase) or HYP.search(phrase) or OTHER_VOICE.search(phrase):
        return []
    bare = re.sub(r"(?:ね|よ|よね)$", "", phrase.rstrip(PUNCT))
    bare = re.sub(r"と(?:明言|断言|明示)(?:する|した|します)$", "", bare)
    bare = re.sub(r"(意味|語義|解釈)(?:がある|があります)$", r"\1だ", bare)
    bare = re.sub(
        r"(意味|語義|解釈)(?:はない|がない|はありません|では?(?:使わない|使いません|用いない|用いません))$",
        r"\1ではない",
        bare,
    )
    for verb, sign in ((TAKE, "plain"), (REJECT, "reading")):
        match = re.fullmatch(r"(.+?)(?:という|って|の)" + MEANING_NOUN + r"(?:を|は)" + verb, bare)
        if match and not STATE_NEG.search(match[1]) and (sense := sense_of(match[1])):
            return [(sense, True, sign, "assert", "local")]
    return interpret(bare, True)[0]


def linked_reading(rows, reported, idx, part, frames, meta, explicit, mode):
    """Bind a separate speech act to its evidence; never alter a prior row."""
    if selection_result := select_word(rows, part):
        return selection_result
    if mode == "direct" and (point := ADOPT.fullmatch(part.rstrip(PUNCT))):
        origin = adoption_source(rows, reported, point)
        if origin is not None:
            denial = "reading" if origin["sign"] == "exclude" else "plain"
            return [(origin["sense"], True, denial, "assert", "local")], ("adopt", origin)
    # A nominal subject before the object of a speech verb can supply the
    # omitted speaker. Do not read it as the narrator's first-person use.
    visible = outside(part)[0]
    if edition := EDITION.match(visible):
        visible = visible[edition.end() :]
        if edition["other"]:
            return [(*f[:3], "quote", "reported") for f in frames if f[4] != "blocked"], None
    if (speaker := SPEECH_OWNER.match(visible)) and not re.fullmatch(SELF_NAME, speaker["who"]):
        meta["attribution"] = in_clause(meta, speaker["who"])
        return [(*f[:3], "quote", "reported") for f in frames if f[4] != "blocked"], None
    voice = re.match(r"^([^◇、，,]{1,18}?)(?:は|が)[、，,]?", visible)
    if (
        voice
        and not re.fullmatch(SELF, voice[0])
        and not REFER.match(part)
        and (
            re.match(r"(?:◇+を|" + POINTER + ")", visible[voice.end() :])
            or re.search(
                r"(?:さん|氏|君|長|主|先生|係|係員|客|担当|職員|店員|友人|友達|先輩|後輩|彼女?|弟|妹|兄|姉|母|父)$",
                voice[1],
            )
            or (
                voice[0].rstrip("、，,").endswith("は")
                and not re.fullmatch(
                    r"(?:今|当時|今回|前|以前|今日|昨日|最初|初め|私|僕|ここ|ここで|以前に)", voice[1]
                )
                and re.search(
                    MEANING_NOUN + r"(?:では?(?:使|用い)|を(?:採|支持|除外|退け))", visible[voice.end() :]
                )
            )
        )
    ):
        if explicit and re.search(r"意味で(?:使|用い|言)", visible):
            meta["attribution"] = in_clause(meta, voice[1])
            meta["reported_usage"] = True
        return [(*f[:3], "quote", "reported") for f in frames if f[4] != "blocked"], None
    if mode not in ("direct", "denied") or meta.get("reading") or meta.get("replacement"):
        return frames, None
    if (
        explicit
        and not any(decide(*f) for f in frames)
        and re.search(
            r"意味(?:はない|がある|では?(?:使わない|使いません|用いない|用いません))[よね。！!]*$", part
        )
    ):
        return speaker_frame(part), None
    if explicit or meta.get("key") or outside(part)[1]:
        return frames, None
    pointer = REFER.match(part)
    source = nearby_word(rows, reported, idx)
    if not source:
        return ([] if pointer else frames), None
    # The speaker may define the referenced word differently from its source.
    # An omission does not grant a licence to lift someone else's attribution.
    body = part[pointer.end() :] if pointer else re.sub("^" + SELF, "", part)
    if not pointer and not re.search(r"意味|読み|用法|解釈|語義|を指す", body):
        return frames, None
    if not pointer and source["id"] in reported and body == part:
        return frames, None
    if not pointer and re.search(r"条件次第|場合に|場合は|によっては|次第では", body):
        return [], None
    values = speaker_frame(body)
    if not values or not all((x := decide(*f)) and x[2] == "assert" for f in values):
        return frames, None
    return values, ("refer" if pointer else "carry", source)


# A source name is a literal locator in the utterance, not an authenticated identity.
SPEAKER = r"[一-鿿々ぁ-ゖァ-ヿーＡ-Ｚａ-ｚA-Za-z0-9]{1,24}"
SELF_NAME = r"(?:私|僕|ぼく|わたし|俺|自分|こちら|うち)(?:自身)?"
SAY = re.compile(
    r"(?P<who>" + SPEAKER + r")(?:が|は|の(?:説明|定義|解釈|発言)(?:は|では)|の言う意味は)(?:こう)?[、，,]?$"
)
DECISION = r"(?:採用(?:する|した|します|しました)|採る|採った|採ります|採りました|支持(?:する|した|します)|受け入れ(?:る|た|ます))"
OMIT = r"(?:除外(?:する|した|します|しました)|除(?:く|いた|きます)|外(?:す|した|します)|含め(?:ない|ません)|退け(?:る|た|ます|ました))"
SAYING = r"(?:と(?:説明した|話した|述べた|答えた|書いた)|(?:と|って)(?:言った|言ってい?[たる]))(?:よ|ね)?"
GO_WITH = r"で(?:いく|行く|いきます|行きます|いくことにした|行くことにした)"
GO_CHOICE = re.compile(MEANING_NOUN + GO_WITH + r"[よね]?$")
MOMENT = r"(?:昨[日夜]|今朝|今日|今夜|朝|昼|夕方|夜|午前|午後|当時|前回|今回|以前|先ほど|さっき|[一二三四五六七八九十0-9０-９]+時(?:半)?)"
SPOKEN_AT = re.compile(r"(?:^|[\s、，,])(" + MOMENT + r")(?=[、，,]|に|の)")
EDITION = re.compile(
    r"(?P<edition>(?P<other>旧版|前版|(?:前|以前|別|他|昔)の版)|現行版|最新版|新版|この版|(?:今|今回|現在)の版)"
    r"(?:では|での|で|の|は)[、，,]?"
)
SPEECH_OWNER = re.compile(
    r"^(?:" + MOMENT + r"[、，,]?)?(?P<who>" + SPEAKER + r")"
    r"(?:(?:が|の)(?:言う|言った|使う|使った|用いた)(?=◇)|によると|の話では(?!な|無|ありま|ございま)|によれば)"
)
OTHER_EDIT = re.compile(
    r"^(?P<who>"
    + SPEAKER
    + r")(?:が|は)[、，,]?(?:最初の|先の|今の|私の|その|この|前の)?"
    + r"(?:"
    + MEANING_NOUN
    + r"|採用)(?:だけ)?(?:を|は)?(?:取り消|取り下げ|撤回)"
)
LINK_STOP = re.compile(
    r"だろう|ですか|でしょうか|かどうか|言っていない|仮に|もし|なら|たら|とは限ら|つもり|例文|見本|"
    r"という文|引用する|引用した|転載|書き写|載せただけ|決めていない|未定|保留|[?？]"
)
SOURCE_NOUN = r"(?:意味(?:づけ)?|定義|解釈|説明|語義|読み(?:方)?|用法|説|案)"
SIGNAL = re.compile(
    r"(?:"
    + DECISION
    + "|"
    + OMIT
    + "|"
    + GO_WITH
    + r"|採り|採用し|除き|除外し|同じ意味|のとおり|の通り|使わない|用いない|(?:使う|用いる)のは)"
)


def segment(text, left, right):
    return {"start": left, "end": right, "exact": text[left:right]}


def in_clause(meta, fragment, last=False):
    p = meta.get("clause")
    if not fragment or not p:
        return None
    n = p["exact"].rfind(fragment) if last else p["exact"].find(fragment)
    if n < 0:
        return None
    a = p["start"] + n
    return {"start": a, "end": a + len(fragment), "exact": fragment}


def source_name(prefix):
    prefix = prefix.strip()
    hit = SAY.search(prefix)
    if not hit:
        return None
    actor = hit["who"]
    if prefix.endswith(("には", "には、")):
        actor = actor.removesuffix("に")
    actor = re.sub(
        r"^(?:初めに|はじめに|最初に|まず|次に|最後に|続いて)(?=.{1,16}(?:さん|氏|君|先生|長|係)$)", "", actor
    )
    actor = re.sub(r"^(?:" + MOMENT + r")(?:の|に)?(?=.{1,16}(?:さん|氏|君|先生|長|係)$)", "", actor)
    if re.fullmatch(MOMENT, actor) or re.fullmatch(
        SELF_NAME + r"|これ|それ|この語|意味|定義|説明|ここ|最初|最後|その人|誰か", actor
    ):
        return None
    return actor


def provenance(part, meta):
    shadow, quotes = outside(part)
    if not quotes:
        return
    a, b, _ = quotes[0]
    actor = source_name(shadow[:a])
    if not actor and (trailing := re.search(r"というのが(" + SPEAKER + r")の(?:定義|説明|解釈)", shadow[b:])):
        actor = trailing[1]
    if actor and not meta.get("attribution"):
        meta["attribution"] = in_clause(meta, actor, not shadow[:a].strip())
    when = SPOKEN_AT.search(shadow[:a])
    if when:
        meta["time"] = in_clause(meta, when[1])


def quoted_value(inner, term):
    if QUOTE_GAP.search(inner):
        return None
    if re.search(r"[?？]|とは限ら|かもしれ|だろう|だと思う|と言って|例文|仮に|撤回|取消|取り下げ", inner):
        return None
    full = quoted_definition("「" + inner + "」")
    if full:
        return full
    if not term or outside(inner)[1] or not TERM_FRAME.search(inner):
        return None
    body, negative, framed = semantic_body(inner)
    sense = sense_of(body)
    if not framed or not sense or (negative and STATE_NEG.search(body)):
        return None
    return term, None, [(sense, True, "reading" if negative else "plain", "quote", "reported")]


def reported_parts(part, context):
    """Find literal quote units under one named term. No carry across an unknown topic."""
    shadow, quotes = outside(part)
    if not quotes or LINK_STOP.search(shadow):
        return None
    bare = shadow.rstrip(PUNCT)
    if len(quotes) == 1:
        a, b, inner = quotes[0]
        desc = re.fullmatch(r"(" + SPEAKER + r")の(?:説明|解釈|定義|言い方)(?:は|では)[、，,]?", shadow[:a])
        if desc and not bare[b:] and (entry := quoted_value(inner, context)):
            return [(part, {"quoted": entry, "who": desc[1]})]
        # In an inline quotation keep the reported and operative clauses disjoint.
        inline = re.fullmatch(r"(?:" + SELF_NAME + r"(?:は|も)[、，,]?)?(" + SPEAKER + r")の", shadow[:a])
        act = re.fullmatch(
            r"(?:という|との)?" + SOURCE_NOUN + r"(?:を|は)(" + DECISION + "|" + OMIT + r")[よね]?", bare[b:]
        )
        if inline and act and (entry := quoted_value(inner, context)):
            kind = "adopt" if re.fullmatch(DECISION, act[1]) else "exclude"
            return [(part[:b], {"quoted": entry, "who": inline[1]}), (part[b:], {"inline": kind})]
    head = quotes[0]
    if re.match(r"(?:について|の(?:定義|意味|語義|説明|用法)(?:について|は))[、，,]?", shadow[head[1] :]):
        context = term_from(head[2])
        quotes = quotes[1:]
    if not quotes or len(quotes) > 12:
        return None
    if len(quotes) == 1 and (not context or not re.fullmatch(SAYING, bare[quotes[-1][1] :])):
        return None
    if len(quotes) > 1 and not context and not all(outside(w[2])[1] for w in quotes):
        return None
    if bare[quotes[-1][1] :] and not re.fullmatch(SAYING, bare[quotes[-1][1] :]):
        return None
    batch = []
    last = 0
    for i, (a, b, inner) in enumerate(quotes):
        start = max(last, max(shadow.rfind(c, 0, a) for c in "、，,") + 1)
        who = source_name(shadow[start:a])
        if not who or not (entry := quoted_value(inner, context)):
            return None
        if not i:
            start = 0
        end = len(part) if i + 1 == len(quotes) else b
        if i + 1 < len(quotes) and (
            bridge := re.match(r"(?:と言い|と述べ|と説明し|と答え)(?=[、，,])", shadow[b:])
        ):
            end += bridge.end()
        batch.append((part[start:end], {"quoted": entry, "who": who}))
        last = end
    return batch


def speech_units(part, context):
    contrast = re.fullmatch(
        r"[「『]([^「」『』。！？?]+)[」』]と(?:ある|書いてある|あるのだ)(?:が|けど|けれども?)[、，,]+"
        r"("
        + SELF_NAME
        + r"が(?:聞いた|尋ねた|確かめた|知りたかった)のは[、，,]?([^、，,。！？?「」『』]+?)かどうか(?:だ|です)[よね。！!]*)",
        part,
    )
    if (
        contrast
        and (original := quoted_value(contrast[1], context or "opening"))
        and (sense := sense_of(contrast[3]))
        and not re.search("意味|って|と言った|例文|仮定", contrast[3])
    ):
        return [
            (part[: contrast.start(2)], {"quoted": original}),
            (contrast[2], {"reading": sense, "deny": False, "term": original[0]}),
        ]
    if names := word_list(part):
        return [
            (
                item,
                {
                    "listed": True,
                    "term": term_from(item),
                    "label": label,
                    "key": bind_location(label) if label else None,
                },
            )
            for item, label in names
        ]
    if bundle := parallel_units(part):
        return bundle
    quoted = reported_parts(part, context)
    if quoted:
        return quoted
    shadow, _words = outside(part)
    # An explicitly conjoined choice is effective only if the whole
    # construction ends in a direct declaration, not an if-clause or report.
    # A subject before the first object also governs the second predicate.
    # Require an explicit self frame or an object-initial clause for an
    # elided second subject. A title or a list of known names cannot decide it.
    if not LINK_STOP.search(shadow) and not re.search(r"言われ|と言っ|と述べ|と話|と書いた。|採りたい", shadow):
        cut = re.search(r"(?<=採り)[、，,]|(?<=採用し)[、，,]|(?<=除き)[、，,]|(?<=除外し)[、，,]", shadow)
        if (
            cut
            and re.search(r"(?:" + DECISION + "|" + OMIT + r")[よね。！!]*$", shadow)
            and not re.match(
                r"^(?!" + SELF_NAME + r"|この|その)[^、，,]{1,16}?(?:さん|氏|君|長|員|先生)(?:は|が)", shadow
            )
        ):
            prefix = shadow[: cut.start()]
            first = re.split("[、，,]", prefix)[-1]
            intro = prefix[: -len(first)] if first else prefix
            subject = re.match(r"^(.{1,24}?)(?:は|が|も)", first)
            if intro and not re.fullmatch(
                r"(?:(?:今回|ここ|今|ただし|一方|まず|"
                + SELF_NAME
                + r"(?:の[^、，,◇]{1,15})?)(?:は|が|も|では)?[、，,]){1,3}",
                intro,
            ):
                return [(part, {})]
            if (
                subject
                and not re.fullmatch(SELF_NAME, subject[1])
                and not re.search(SOURCE_NOUN + r"$", subject[1])
            ):
                return [(part, {})]
            return [(part[: cut.start()], {"joint": True}), (part[cut.end() :], {"joint": True})]
        bridge = re.search(r"(?:書いた|記した|載せた)(?:けど|が|けれども?)[、，,]", shadow)
        if bridge and re.match(POINTER, part[bridge.end() :]) and SIGNAL.search(part[bridge.end() :]):
            return [(part[: bridge.end()], {}), (part[bridge.end() :], {})]
    return [(part, {})]


def attributed_stream(text):
    stream = []
    context = None
    pending = None
    for sentence, src, raw, broken, original in staged(text):
        if broken or not original.get("clause") or original.get("reading") or original.get("heading"):
            stream.append((sentence, src, raw, broken, original))
            context = pending = None
            continue
        shadow, quotes = outside(raw)
        if edition := EDITION.match(shadow):
            original["time"] = in_clause(original, edition["edition"])
            if len(quotes) == 1 and shadow[quotes[0][1] :].startswith("を") and TERM_FRAME.search(shadow):
                original["term"] = term_from(quotes[0][2])
        # Splitting a coordinated withdrawal must not turn the second verb into
        # the narrator's choice when the first explicitly names another agent.
        sentence_shadow = outside(src["exact"])[0]
        if (
            (actor := OTHER_EDIT.match(sentence_shadow))
            and not re.fullmatch(SELF_NAME, actor["who"])
            and not re.search(r"(?:のほう|の方|つ目|番目|記述|箇所|部分|欄)$", actor["who"])
            and not re.match(SELF_NAME + r"(?:は|も|が)", shadow)
        ):
            original["other_edit"] = True
        if shadow.endswith(("取り消して", "撤回して")) and GO_CHOICE.search(sentence_shadow.rstrip(PUNCT)):
            original["joint_choice"] = True
        if pending and len(quotes) == 1 and not shadow.strip("◇" + PUNCT):
            units = [(raw, {"attribution": pending})]
        else:
            units = speech_units(raw, context)
        pending = None
        if not quotes and (
            said := re.search(r"(" + SPEAKER + r")(?:が|は)こう(?:書いた|述べた|話した|言った)[。！!]*$", shadow)
        ):
            actor = re.split(r"に|で", said[1])[-1]
            if actor:
                pending = in_clause(original, actor)
        offset = original["clause"]["start"]
        for value, extra in units:
            piece = value.strip()
            at = text.find(piece, offset, original["clause"]["end"])
            if at < 0 or not piece:
                continue
            offset = at + len(piece)
            meta = {**original, **extra, "clause": segment(text, at, offset)}
            if meta.get("who"):
                meta["attribution"] = in_clause(meta, meta["who"])
            stream.append((sentence, src, piece, False, meta))
        # Bare paraphrases need a locally established quoted headword.
        if not re.fullmatch(
            r"(?:この|その|前の)(?:定義|解釈|説明|意味)(?:を|は)(?:撤回|取り消|取り下げ)(?:し)?て", raw
        ):
            context = None
        if len(quotes) == 1 and not re.search(r"[?？]|仮に|なら", shadow):
            _a, _b, label = quotes[0]
            if re.search(r"意味|用法|定義|について|解釈|語義", shadow) and not TERM_FRAME.search(label):
                context = term_from(label)
            elif TERM_FRAME.search(label) and (definition := quoted_definition(raw)):
                context = definition[0]
    return stream


def missing_source(rows, speaker, time):
    """An incomplete quotation can compete with the only parsed one."""
    for row in rows:
        shadow, words = outside(row["raw"])
        for a, _b, inner in words:
            if not QUOTE_GAP.search(inner) or source_name(shadow[:a]) != speaker:
                continue
            when = SPOKEN_AT.search(shadow[:a])
            if not time or not when or when[1] == time["exact"]:
                return True
    return False


def choice(rows, reported, part, meta):
    """Return None outside this grammar. A recognised ambiguous choice is held."""
    if not reported or not meta.get("clause"):
        return None
    available = [r for r in rows if r["id"] in reported and r["life"] == "active"]
    if meta.get("inline"):
        if marker := re.match(r"(?:という|との)?" + SOURCE_NOUN, part):
            meta["attribution"] = in_clause(meta, marker[0])
        return meta["inline"], available[-1:] if rows and rows[-1]["id"] in reported else []
    bare = part.rstrip(PUNCT)
    shadow, labels = outside(part)
    if LINK_STOP.search(shadow):
        return None
    # An ordinal counts original speech events of this person, not just
    # whichever definitions remain active or have the requested sense.
    named_rank = re.fullmatch(
        SELF
        + r"((?:10|１０|[1-9１-９一二三四五六七八九十])回目)に("
        + SPEAKER
        + r")"
        + r"(?:が|の)(?:言った|述べた|挙げた|示した|説明した)"
        + MEANING_NOUN
        + r"("
        + GO_WITH
        + r"|を採る|を採用する|では使わない|では用いない)[よね]?",
        bare,
    )
    if named_rank:
        person = named_rank[2]
        said = [
            r
            for r in rows
            if r["id"] in reported
            and r.get("attribution", {}).get("exact") == person
            and r["term"] == "opening"
            and r["claim"]
            and r["claim"]["use"] == "quote"
        ]
        events = list(dict.fromkeys(r["event"] for r in said))
        rank = number(named_rank[1][:-2])
        if missing_source(rows, person, None) or not 1 <= rank <= len(events):
            return "unresolved", []
        selected = [r for r in said if r["event"] == events[rank - 1]]
        if len(selected) != 1 or selected[0] not in available:
            return "unresolved", []
        meta["attribution"] = in_clause(meta, person)
        meta["occurrence"] = in_clause(meta, named_rank[1])
        return ("exclude" if named_rank[3].startswith("では") else "adopt"), selected
    if re.fullmatch(
        SELF
        + r"(?:この語は|この言葉は|その語は|ここでは)?(?:どちら|いずれ|両方)の"
        + MEANING_NOUN
        + r"でも(?:使わない|用いない|使いません|用いません)(?:と(?:言った|伝えた|決めた))?[よね]?",
        bare,
    ):
        if (
            len(available) == 2
            and available == rows[-2:]
            and len(reported) == 2
            and available[0]["term"] == available[1]["term"] == "opening"
            and available[0]["sense"] != available[1]["sense"]
            and all(r["sign"] == "support" and r["source"]["end"] <= meta["clause"]["start"] for r in available)
        ):
            return "exclude_both", available
        return "unresolved", []
    if re.fullmatch(SELF + r"同じ" + MEANING_NOUN + r"で(?:使う|使います|用いる|用います|使った)[よね]?", bare):
        if len(available) != 1 or available[0] != rows[-1]:
            return "unresolved", []
        meta["attribution"] = in_clause(meta, re.search(r"同じ" + MEANING_NOUN, bare)[0])
        return "adopt", available
    if not SIGNAL.search(shadow):
        return None
    speaker = None
    named = {r["attribution"]["exact"] for r in available if r.get("attribution")}
    for who in sorted(named, key=lambda s: (-len(s), s)):
        match = re.search(re.escape(who) + r"(?=の|が言|と同じ|が示|が説明|が述べ)", shadow)
        if not match:
            continue
        left = shadow[: match.start()]
        if not re.fullmatch(
            r"(?:(?:今回|ここ|今|ただし|それから|そして|また|一方|なお|まず|次に|この場|この原稿|"
            + SELF_NAME
            + r"(?:の[^、，,◇]{1,15})?|この語|その語|この言葉|その言葉|◇+|"
            + MOMENT
            + r"|[、，,])(?:では|には|に|は|も|が|で|を|の|から|については)?){0,6}",
            left,
        ):
            continue
        speaker = who
        break
    op = None
    if speaker:
        ending = bare[match.end() :].rstrip("よね")
        lead = r"(?:の|が)(?:(?:言う|いう|述べた|示した|説明した|言った|提案した|使う|提示した|挙げた|使った))?"
        # A name can be followed by one site and/or one expressly named word.
        noun = lead + r"(?:(?:[^「『、，,。]{1,20}|[「『][^」』]{1,28}[」』])の){0,2}?" + SOURCE_NOUN
        noun += r"(?:の(?:方|ほう))?"
        if re.fullmatch(
            noun + r"(?:を|は|も|(?:だけ|のみ)(?:を|は)?)(?:そのまま|私も|僕も)?(?:" + DECISION + r")", ending
        ):
            op = "adopt"
        if re.fullmatch(noun + r"(?:を|は|も|から|(?:だけ|のみ)(?:を|は)?)(?:" + OMIT + r")", ending):
            op = "exclude"
        if re.fullmatch(noun + GO_WITH, ending) and GO_CHOICE.search(ending):
            op = "adopt"
        if re.fullmatch(r"と同じ(?:意味|用法|解釈)で(?:使う|用いる|使います|用います|使った)", ending):
            op = "adopt"
        if meta.get("joint") and re.fullmatch(noun + r"(?:を|は)(?:採り|採用し|除き|除外し)", ending):
            op = "adopt" if ending.endswith(("採り", "採用し")) else "exclude"
        if re.fullmatch(noun + r"では(?:使わない|用いない|使いません|用いません)", ending):
            op = "exclude"
        if not op:
            return None
        # Do not drop an explicit locator, even when only one speaker remains.
        qualifier = re.match(
            lead + r"(?:(?:[「『][^」』]{1,28}[」』])の)?"
            r"([^「『、，,。]{1,20}?)の(?:[「『][^」』]{1,28}[」』]の)?" + SOURCE_NOUN,
            ending,
        )
        if qualifier:
            tag = qualifier[1]
            available = [r for r in available if r["label"] == tag or r.get("time", {}).get("exact") == tag]
            if re.fullmatch(MOMENT, tag):
                meta["time"] = in_clause(meta, tag)
    else:
        inv = re.fullmatch(
            r"(?:(?:今回|ここで|今)[、，,]?)?(?:"
            + SELF_NAME
            + r"(?:が|の方が))?("
            + DECISION
            + "|"
            + OMIT
            + r")のは[、，,]?("
            + SPEAKER
            + r")の"
            + SOURCE_NOUN
            + r"(?:だけ|のみ)?(?:だ|です)?(?:よ|ね)?",
            bare,
        )
        use = re.fullmatch(
            r"(?:(?:今回|今|ここ)(?:は|で|では)?[、，,]?)?(?:"
            + SELF_NAME
            + r"が)?(?:用いる|使う)のは[、，,]?("
            + SPEAKER
            + r")の(?:言う|いう|示した)?"
            + SOURCE_NOUN
            + r"(?:だ|です)[よね]?",
            bare,
        )
        if use:
            speaker = use[1]
            op = "adopt"
        elif inv:
            speaker = inv[2]
            op = "adopt" if re.fullmatch(DECISION, inv[1]) else "exclude"
        elif ordinal := re.fullmatch(
            SELF + r"(前者|後者)の" + SOURCE_NOUN + r"(?:を|は)(" + DECISION + "|" + OMIT + r")[よね]?", bare
        ):
            # Two adjacent reported definitions, with a unique item per speaker.
            if (
                len(rows) < 2
                or not all(r in available for r in rows[-2:])
                or len(rows) > 2
                and rows[-3]["id"] in reported
            ):
                return "unresolved", []
            first, second = rows[-2:]
            if not first.get("attribution") or not second.get("attribution") or first["term"] != second["term"]:
                return "unresolved", []
            meta["attribution"] = in_clause(meta, ordinal[1])
            return ("adopt" if re.fullmatch(DECISION, ordinal[2]) else "exclude"), [
                first if ordinal[1] == "前者" else second
            ]
        elif re.fullmatch(SELF + r"(?:その|この|同じ)" + MEANING_NOUN + GO_WITH + r"[よね]?", bare):
            op = "adopt"
        elif (
            re.fullmatch(SELF + r"(?:その|この)" + MEANING_NOUN + r"では(?:使わない|用いない)[よね]?", bare)
            or re.fullmatch(
                SELF + r"(?:この|その|先ほどの|今の)" + SOURCE_NOUN + r"(?:を|は)(?:" + OMIT + r")[よね]?", bare
            )
            or re.fullmatch(
                SELF_NAME
                + r"(?:は|も)(?:その|この)"
                + SOURCE_NOUN
                + r"では"
                + WORD
                + r"を(?:使わない|用いない)(?:と(?:答えた|言った|決めた))?",
                bare,
            )
        ):
            op = "exclude"
        elif re.fullmatch(
            SELF_NAME + r"(?:が|の)(?:言った|使った|用いた)?" + WORD + r"の意味は[、，,]?"
            r"(?:その|この)" + SOURCE_NOUN + r"の(?:通り|とおり)(?:です|だ)?",
            bare,
        ):
            op = "adopt"
        if not op:
            return None

    if not speaker and (pointer := re.search(r"(?:その|この|同じ|先ほどの|今の)" + SOURCE_NOUN, shadow)):
        meta["attribution"] = in_clause(meta, pointer[0])
    if speaker:
        meta["attribution"] = in_clause(meta, speaker)
        available = [r for r in available if r.get("attribution", {}).get("exact") == speaker]
    else:
        # Only explicit reproductions can intervene in a demonstrative reference.
        if not rows or not all(
            r["id"] in reported or re.search(r"載せ|転載|転記|引用", r["raw"])
            for r in rows[rows[-1]["id"] if not available else available[-1]["id"] :]
        ):
            return op, []
    for _, _, word in labels:
        available = [r for r in available if r["term"] == term_from(word)]
    if speaker and (when := re.search(r"(" + MOMENT + r")の" + re.escape(speaker), shadow)):
        available = [r for r in available if r.get("time", {}).get("exact") == when[1]]
        meta["time"] = in_clause(meta, when[1])
    if speaker and available and missing_source(rows, speaker, meta.get("time")):
        return "unresolved", []
    for field in ("label", "time"):
        values = {r["label"] if field == "label" else r["time"]["exact"] for r in available if r.get(field)}
        marked = {v for v in values if v in shadow}
        if marked:
            available = [
                r
                for r in available
                if (r["label"] if field == "label" else r.get("time", {}).get("exact")) in marked
            ]
    return op, available


# Only mark a site from a literal locative; an inferred place is not an identity.
PANEL = r"(?:左側?|右側?|左|右|上段|中段|下段|上欄|下欄|左欄|右欄|上|下|前半|後半)"
CLEAR_WORD = r"(?:この|その)(?:語|表現|言葉|用語)"
DROP = r"(?:撤回する|撤回した|取り消す|取り消した|取り下げる|取り下げた)"


def parallel_units(part):
    visible, words = outside(part)
    raw = part.rstrip(PUNCT)
    if words or LINK_STOP.search(visible) or HYP.search(visible) or OTHER_VOICE.search(visible):
        return None
    pieces = re.split(r"[、，,]", raw)
    if 1 <= len(pieces) <= 4 and all(re.match(PANEL + r"(?:では|は|の方は)", x) for x in pieces):
        bundle = []
        for s in pieces:
            h = re.match("(" + PANEL + r")(?:では|は|の方は)", s)
            body, negative, framed = semantic_body(re.sub(r"(?:を表す|を示す)$", "", s[h.end() :]))
            if not framed or not (sense := sense_of(body)):
                return None
            bundle.append(
                (s, {"key": bind_location(h[1]), "label": h[1], "reading": sense, "deny": negative, "body": body})
            )
        return bundle
    reject = re.fullmatch(
        r"(?:どちらにも|どちらも|両方に|両方とも)[、，,]?(.+?)(?:という|の)意味(?:を|は)(?:持たせない|含めない)",
        raw,
    )
    if reject and (sense := sense_of(reject[1])):
        return [(part, {"reading": sense, "deny": True, "shared": True})]
    # A literal contrast "I exclude X, and use it for Y" asserts both halves.
    paired = re.fullmatch(
        SELF + CLEAR_WORD + r"から(.+?)を除き[、，,](.+?)(?:という|の)意味で(?:使う|用いる)(?:ことにした)?", raw
    )
    if paired and (left := sense_of(paired[1])) and (right := sense_of(paired[2])):
        cut = paired.start(2)
        return [
            (raw[: cut - 1], {"reading": left, "body": paired[1], "deny": True}),
            (raw[cut:], {"reading": right, "body": paired[2], "deny": False}),
        ]
    replacement = re.fullmatch(
        CLEAR_WORD + r"の" + SOURCE_NOUN + r"を[、，,]?(.+?)(?:という|の)?(?:意味|こと)に"
        r"(?:変える|替える|直す|変更する|訂正する)",
        raw,
    )
    if replacement and (sense := sense_of(replacement[1])):
        return [
            (
                part,
                {
                    "reading": sense,
                    "body": replacement[1],
                    "deny": False,
                    "replacement": True,
                    "this_word": True,
                    "term": "opening",
                    "label": None,
                    "key": None,
                },
            )
        ]
    return None


def word_list(part):
    shadow, terms = outside(part)
    if len(terms) != 2 or not all(term_from(x[2]) and not TERM_FRAME.search(x[2]) for x in terms):
        return None
    first, second = terms
    if re.fullmatch(r"と", shadow[first[1] : second[0]]) and re.match(
        r"(?:の順|の二語|を並べ|を記し|を挙げ)", shadow[second[1] :]
    ):
        return [(first[2], None), (second[2], None)]
    if re.match(r"(?:と|を)(?:書|添え|記|載せ|付け)", shadow[second[1] :]):
        parts = re.split("[、，,]", shadow)
        labels = [re.fullmatch(r"(.{1,24}?)(?:には|に|では|は)◇+.*", p) for p in parts]
        if len(labels) == 2 and all(labels):
            return [(item[2], p[1]) for item, p in zip(terms, labels)]
    return None


def select_word(rows, part):
    """Only a two-term list, an explicit selector and an immediately following reference."""
    if not REFER.match(part) or len(rows) < 3:
        return None
    skip = 2 if re.fullmatch(r"(?:二つ|２つ|両方)(?:は|を).{1,8}語.{0,10}", rows[-2]["raw"]) else 1
    options = rows[-skip - 2 : -skip]
    if len(options) != 2 or not all(r.get("listed") for r in options):
        return None
    selector = rows[-1]["raw"]
    if LINK_STOP.search(selector) or not re.search(r"について|に戻|の話|を説明|に移", selector):
        return None
    chosen = [
        r
        for i, r in enumerate(options)
        if ("前者", "後者")[i] in selector or (r["label"] and r["label"] in selector)
    ]
    if len(chosen) != 1:
        return [], None
    body = part[REFER.match(part).end() :]
    values = speaker_frame(body)
    if all((v := decide(*f)) and v[2] == "assert" for f in values) and values:
        return values, ("refer", chosen[0])
    return [], None


def target_edit(rows, part, action, mode, name, whole, scope, order, meta):
    """A reversal of the speaker's judgment does not alter the quoted definition."""
    raw = outside(part)[0].rstrip(PUNCT)
    if LINK_STOP.search(raw) or NONLOCAL.search(raw) or RESERVE.search(raw):
        return action, mode, name, whole, scope, order
    if meta.get("this_word"):
        defs = [r for r in rows if r["kind"] == "definition" and r["life"] == "active"]
        if not defs or defs[-1]["term"] != "opening" or len({r["site"] for r in defs}) > 1:
            return "correct", "unconfirmed", None, False, scope, None
        scope.update(role="definition", object="", senses=[], site=defs[-1]["site"])
        return "correct", "direct", "opening", False, scope, None
    self_report = re.search(DROP + r"のは(" + SELF_NAME + r")の(?:ほう|方)(?:で[、，,].+|だ|です)?$", raw)
    if self_report and len([r for r in rows if r.get("relation") == "adopt" and r["life"] == "active"]) == 1:
        scope.update(role="definition", adoption=True, object="", senses=[], sign=None)
        return "withdraw", "direct", None, False, scope, None
    targeted = re.fullmatch(
        r"(?:いま|今|さっき)?" + DROP + r"のは[、，,]?([^、，,◇]{1,24})についての"
        r"(指定|定義|説明|支持|除外|否定)(?:だけ|のみ)?(?:だ|です)?",
        raw,
    )
    if targeted and not scope["senses"]:
        scope.update(
            role="definition",
            subject=targeted[1].split("の", 1)[0],
            senses=[],
            object=targeted[1],
            sign="exclude" if targeted[2] in ("除外", "否定") else "support" if targeted[2] == "支持" else None,
        )
        return "withdraw", "direct", None, False, scope, None
    adopted = re.search(
        r"([^、，,◇]{1,24}?)の"
        + SOURCE_NOUN
        + r"(?:を|は)"
        + DECISION
        + r"(?:という)?(?:判断|決定|発言|こと|件)",
        raw,
    )
    if adopted and action == "withdraw" and mode == "direct":
        actor = re.sub(r"^.*?のは", "", adopted[1])
        if any(r.get("attribution", {}).get("exact") == actor for r in rows) or re.search(
            r"さん|君|氏|先生", actor
        ):
            scope.update(role="definition", adoption=True, actor=actor, senses=[], sign=None)
    return action, mode, name, whole, scope, order


# These clauses qualify an entire statement, independently of whether
# that statement is submitted as its own source in structured mode.
RELAY_HEADER = re.compile(
    r"^(?:次(?:の(?:言葉|文|発言|説明|定義|話))?|以下|ここから)(?:は|が)"
    r"(?:仮定の例文|引用|例文|仮の話|他人の発言|[^「」『』。、]{1,18}の(?:発言|判断|説明|言葉|意見|伝言|見解|主張))(?:だ|です)?[。!！]?$"
)
QUALIFIES = re.compile(
    r"^(?:今の|さっきの|先ほどの|直前の|これ|以上)(?:説明|文|発言)?(?:は|が)(?:あくまで|ただの|単なる)?"
    r"(?:仮定の例文|例文|引用|仮定|例|思考実験|冗談|仮の話|練習用|"
    r"(?!(?:私|わたし|僕|ぼく|自分|俺|アタシ)の)[^「」『』。、]{1,15}の(?:説明|言葉|判断|発言|主張|意見|伝言|見解|読み|解釈))"
    r"(?:だ|です|だった|でした)?[よね。!！]*$|"
    r"^(?:ただし|但し|もっとも)[、, ]?[^「」『』。？?]{1,55}(?:ときだけ|場合だけ|場合に限る|場合に限ります|が条件だ)[よね。!！]*$"
)


# A status statement gains a second use only if the very next sentence
# explicitly makes that statement the meaning of this particular word.
GLOSS_OF_STATUS = re.compile(
    SELF + r"[「『]開いて(?:い)?る[」』](?:って|は|とは|というのは)[、，,]?"
    r"(?:そういう|そういった|その|こういう|今の|この)(?:意味|語義|意味合い)"
    r"(?:で(?:言った|使った|使う|言っている|使っている|用いた)|だ|です|だよ|のことだ)"
    r"(?:んだ|のだ)?[よね。！!]*"
)
DESCRIPTIONS = {
    "business": r"(?:営業中|営業してい?る)",
    "physical": r"(?:(?:ドア|扉|戸|門)(?:が|は)開いてい?る)",
    "vacant": r"(?:(?:空室|空き部屋|空席|空き)(?:が|は)ある)",
    "accepting": r"(?:(?:(?:予約|依頼|修理|申請|申し?込み?)を)?受け付けてい?る|受付中)",
}


def state_description(rows, idx, part):
    if not rows or not GLOSS_OF_STATUS.fullmatch(part):
        return None
    prev = rows[-1]
    if (
        prev["kind"] != "report"
        or prev["life"] != "active"
        or prev["event"] + 1 != idx
        or prev["term"]
        or prev["claim"]
        or not prev.get("clause")
        or len(rows) > 1
        and rows[-2]["event"] == prev["event"]
    ):
        return None
    status = prev["clause"]["exact"].strip()
    for sense, pattern in DESCRIPTIONS.items():
        if re.fullmatch(
            r"(?:(?:今|いま|現在|今日|本日)(?:も|は)?[、，, ]*)?" + pattern + r"(?:だ|です)?[よね。！!]*", status
        ):
            prev["sense"] = sense
            return prev
    return None


# Keep the speaker, time of the cited words, and scope of the new use
# separate. These are short, explicit forms, not inferred identities.
DELIMITED_OPENING = r"[「『]開いて(?:い)?る[」』]"
PLACE_WORD = (
    r"(?:電話|貼り紙|張り紙|掲示|掲示板|店頭|放送|案内板|案内文|メール|窓口|チラシ|看板|ポスター|ウェブサイト)"
)
EDITION_WORD = r"(?:初版|旧版|前版|新版|改訂版|最新版|現行版)"
MEDIUM = re.compile(r"^(" + PLACE_WORD + r")で" + DELIMITED_OPENING + r"(?:と|って)(?:言う|書く)(?:とき|時)は")
NEXT_MEDIUM = re.compile(
    r"^(今回|今日|今度|現在|今)の(" + PLACE_WORD + "|" + EDITION_WORD + r")(?:では|での|で|の)[、，,]?(.*)$"
)
REPORTED_QUESTION = re.compile(
    r"("
    + SPEAKER
    + r")(?:は|が)[「『]開いて(?:い)?る(?:って|は)[、，,]?([^「」『』。！？?]+?)(?:って|という)(?:こと|意味)(?:なの|ですか|か)?[？?][」』](?:と|って)(?:聞いた|聞いてきた|尋ねた)(?:よ|んだ)?$"
)
OFFERED_SENSE = re.compile(
    r"("
    + SPEAKER
    + r")(?:は|が)[「『]([^「」『』。！？?]+?)(?:って|という)意味に(?:しよう|しませんか)[」』](?:って|と(?:言った|提案した))$"
)
REPORTED_EXPLANATION = re.compile(
    r"(さっき|先ほど|昨日|前回|先日)[、，,]?"
    + DELIMITED_OPENING
    + r"(?:は|って)(.+?)(?:って|と)(?:説明|定義)した[よね]*$"
)
REUSE_TIME = re.compile(
    SELF
    + r"(今日|今回|今)(?:は|も)(昨日|さっき|先ほど|前回|先日)と同じ(?:読み|意味|解釈)で(?:使う|使います|用いる|言う)[よね]*$"
)
REUSE_EXPLANATION = re.compile(
    SELF + r"(?:あの|今の|その|先ほどの|さっきの)(?:説明|定義|解釈|読み)(?:は|を)(?:今|今回|今日)も"
    r"(?:そのまま(?:だ|です)?|維持する|変えない|変更しない)[よね]*$"
)
NEW_SPEAKER = re.compile(
    SELF + r"(" + SPEAKER + r")の(?:言う|いう|示した)?(?:意味|読み|解釈|説明)に(?:変える|変更する|替える)[よね]*$"
)


def simple_sense(body):
    if (
        not body
        or HYP.search(body)
        or STATE_NEG.search(body)
        or QUOTE_GAP.search(body)
        or re.search("という|って|のみ|だけ|または|あるいは|だろう|[、，,◇「」]", body)
    ):
        return None
    return sense_of(body)


def quoted_premise(raw, meta, prior):
    question = REPORTED_QUESTION.fullmatch(raw)
    suggested = OFFERED_SENSE.fullmatch(raw) if prior and prior["term"] == "opening" else None
    remembered = REPORTED_EXPLANATION.fullmatch(raw)
    use = re.fullmatch(
        r"(昨日|前回|先日)(?:は|、)"
        + DELIMITED_OPENING
        + r"(?:を|は)(.+?)(?:って|という)意味で(?:使った|言った|用いた)[よね]*",
        raw,
    )
    remembered = remembered or use
    found = question or suggested or remembered
    if found and (sense := simple_sense(found[2])):
        if remembered:
            meta["time"] = in_clause(meta, found[1])
        else:
            meta["attribution"] = in_clause(meta, found[1])
        meta["speech_form"] = "question" if question else "proposal" if suggested else "past_explanation"
        return ("opening", None, [(sense, True, "plain", "quote", "reported")])
    return None


def current_medium(rows, prior, raw, meta, idx):
    """An explicitly new use can move focus. It does not retract other uses."""
    if spoken := MEDIUM.match(raw):
        meta.update(label=spoken[1], key=bind_location(spoken[1]))
        return None
    target = NEXT_MEDIUM.fullmatch(raw)
    if not target or not prior or prior["term"] != "opening" or not prior.get("label"):
        return None
    old = prior["label"]
    if not (
        (re.fullmatch(PLACE_WORD, old) and re.fullmatch(PLACE_WORD, target[2]))
        or (re.fullmatch(EDITION_WORD, old) and re.fullmatch(EDITION_WORD, target[2]))
    ):
        return None
    content = target[3]
    if not re.search("語義|意味|読み方|解釈", content) or re.search("「|『|[?？]|場合|なら|たら", content):
        return None
    if not (
        re.search(r"未定|未決|決まって|決めて|考え中|検討中", content)
        or re.fullmatch(r"(?:意味|解釈|語義)は.+(?:だ|です)[よね]*", content)
        or re.fullmatch(r".+(?:って|という)意味で(?:使う|用いる|使います)[よね]*", content)
    ):
        return None
    sense = None
    if not re.search("未定|未決|決まって|決めて|考え中|検討中", content):
        reading = re.fullmatch(r"(?:意味|解釈|語義)は(.+?)(?:だ|です)[よね]*", content) or re.fullmatch(
            r"(.+?)(?:って|という)意味で(?:使う|用いる|使います)[よね]*", content
        )
        if not reading or not (sense := simple_sense(reading[1])):
            return None
    meta.update(label=target[2], key=bind_location(target[2]), applies_at=in_clause(meta, target[1]))
    for r in rows:
        if (
            r["term"] == "opening"
            and r["label"] == old
            and r["kind"] == "definition"
            and r["life"] == "active"
            and old != target[2]
        ):
            r.update(life="out_of_focus", end_event=idx)
    return (sense, prior)


def continuation(rows, reported, idx, part, meta):
    if not meta.get("clause") or not rows or rows[-1]["event"] + 1 != idx:
        return None
    prev = rows[-1]
    raw = part.rstrip(PUNCT)
    if prev["term"] != "opening" or prev["life"] != "active":
        return None
    if self_use := re.fullmatch(
        r"(.+?)(?:って|という)意味で(?:使った|言った|用いた)のは" + SELF_NAME + r"(?:だ|です)?[よね]*", raw
    ):
        if not prev["claim"] and WRITTEN_OPEN.search(prev["raw"]) and (sense := simple_sense(self_use[1])):
            return "refer", prev, sense
        return None
    if prev["id"] not in reported or prev["sign"] != "support":
        return None
    if stamped := REUSE_TIME.fullmatch(raw):
        matches = [r for r in rows if r["id"] in reported and r.get("time", {}).get("exact") == stamped[2]]
        if matches == [prev] and not prev.get("attribution"):
            meta["time"] = in_clause(meta, stamped[2])
            meta["applies_at"] = in_clause(meta, stamped[1])
            return "adopt", prev, prev["sense"]
    if prev.get("speech_form") == "past_explanation" and REUSE_EXPLANATION.fullmatch(raw):
        return "adopt", prev, prev["sense"]
    if prev.get("speech_form") == "question" and re.fullmatch(
        SELF + r"(?:その|この)意味で(?:言った|使った|用いた)(?:んだ|のだ)?[よね]*", raw
    ):
        return "adopt", prev, prev["sense"]
    if changed := NEW_SPEAKER.fullmatch(raw):
        who = changed[1]
        if [r for r in rows if r["id"] in reported and r.get("attribution", {}).get("exact") == who] == [
            prev
        ] and not missing_source(rows, who, None):
            meta["attribution"] = in_clause(meta, who)
            return "adopt", prev, prev["sense"]
    return None


# A change to the headword is a change of focus, not a withdrawal.
NEXT_WORD = re.compile(
    r"(?:次|今度)の(?:言葉|語|用語|表現)は[、，,]?[「『]([^「」『』!?？。]{1,38})[」』](?:だ|です)?[よね。、！!]*$"
)
ON_HOLD = re.compile(
    r"[「『]([^「」『』。]{1,28})[」』](?:の(?:ほう|方|定義|意味|説明))?(?:だけ|のみ)?(?:を|は)?"
    r"[、，, ]*(?:いったん|一旦|しばらく)?(?:棚上げ|保留)(?:する|します|しよう|にする|にします)[よね。！!]*$"
)
ONE_MEANING = re.compile(
    r"(?:(?:店|お店|店舗)の)?(営業中?|受付|受け付け|空席|空室|空き|扉の開閉)"
    r"の(?:ほう|方|読み|解釈|意味|定義)(?:だけ|のみ)?(?:を|は)?"
    r"(?:取り下げ|取り消し|撤回し)(?:る|た|ます|ました)[よね。！!]*$"
)
REJECT_LAST = re.compile(
    r"(?:いや|ごめん|ごめんね)[、，, ]*(?:これ|今の|今の説明|直前の説明)(?:は|が)"
    r"(?:違った|間違いだった|間違っていた|誤りだった|言い間違いだった)[よね。！!]*$"
)


def scope_of_edit(rows, part, focus, scope, sentence):
    if (pause := ON_HOLD.fullmatch(part)) and (word := term_from(pause[1])):
        scope.update(role="definition", object="定義")
        return "pause", word
    if (
        (withdraw := ONE_MEANING.fullmatch(part))
        and (sense := sense_of(withdraw[1]))
        and any(r["term"] == focus and r["kind"] == "definition" and r["sense"] == sense for r in rows)
    ):
        scope.update(role="definition", senses=[sense], object="意味")
        return "withdraw", focus
    if REJECT_LAST.fullmatch(part):
        preceding = [r for r in rows if r["sentence"] == sentence - 1 and r["life"] == "active"]
        if preceding and all(r["kind"] == "definition" and r["term"] == focus for r in preceding):
            scope.update(role="definition", object="今の説明", uncertain=len(preceding) > 1)
            return "correct", focus
    return None


def inspect(text, *, decision_spans=()):
    rows = []
    events = []
    review = []
    active_term = "opening"
    group = 0
    reported = set()

    def mark(span, reason):
        review.append({**span, "reason": reason})

    stream = attributed_stream(text)
    for idx, (sentence, span, original, broken, meta) in enumerate(stream):
        clause = meta.get("clause") or span
        if any(left <= clause["start"] and clause["end"] <= right for left, right in decision_spans):
            # The source remains visible in decision_review. Different
            # kinds of withdrawal have different numbering domains.
            continue
        if meta.get("heading"):
            mark(span, "number_heading")
            continue
        if broken:
            mark(span, "quote_boundary")
            continue
        if meta.get("time") and EDITION.match(original):
            span = meta["clause"]
        part = original.strip()
        number_token = meta.get("number")
        header = HEADER.match(part)
        if header and not (
            re.search(r"(?:は|だけ)?(?:なし|ナシ|無し)[よね。！!]*$", part)
            or EDIT_MARK.search(part)
            and re.fullmatch(
                r"(?:を|は|も|だけ|の説明|の報告|の依頼)?.{0,4}(?:撤回|取り消|取り下げ).*", part[header.end() :]
            )
        ):
            number_token = number_match(header)
            part = part[header.end() :]
        explicit = meta.get("term") or named_head(part)
        if (heading := NEXT_WORD.fullmatch(part)) and (word := term_from(heading[1])):
            explicit = word
        action, mode, name, shift, whole, scope, order = edit_of(part, active_term)
        action, mode, name, whole, scope, order = selection(
            rows, part, action, mode, name, whole, scope, order, meta
        )
        action, mode, name, whole, scope, order = target_edit(
            rows, part, action, mode, name, whole, scope, order, meta
        )
        if (
            action == "observe"
            and mode == "direct"
            and (edit := scope_of_edit(rows, part, active_term, scope, sentence))
        ):
            action, name = edit
            whole = False
        if meta.get("other_edit"):
            action, mode = "observe", "reported_or_conditional"
        if meta.get("number") and not explicit and (labels := outside(part)[1]) and labels[0][0] == 0:
            explicit = term_from(labels[0][2])
        if (
            meta.get("reading")
            and (meta.get("label") or number_token is not None)
            and not explicit
            and not meta.get("replacement")
        ):
            explicit = "opening" if WRITTEN_OPEN.search(span["exact"]) else active_term
        if not explicit and name and name != "opening" and shift and action == "correct":
            explicit = name
        next_part = stream[idx + 1][2] if idx + 1 < len(stream) else ""
        nxt = stream[idx + 1][4] if idx + 1 < len(stream) else {}
        # A count of edits is not an ordinal pointing into the existing list.
        # Wait for the following named assertion to supply its own subject.
        if (
            re.fullmatch(
                r"(?:一|１|1|ひと)(?:つ|点|件)(?:訂正|修正)(?:する|します)?[。！!]*", PREFACE.sub("", part)
            )
            and (subject := named_head(next_part))
            and unit_kind(next_part) == "definition"
            and not EDIT_MARK.search(next_part)
            and any((d := decide(*v)) and d[2] == "assert" for v in interpret(next_part, True)[0])
        ):
            action, mode, name, whole, order = "correct", "direct", subject, False, None
            scope.update(object="", role="definition", site=nxt.get("key"))
        if (
            action == "correct"
            and mode == "direct"
            and nxt.get("key")
            and re.fullmatch(r"(?:訂正|修正)(?:する|します)?[。！!]*", part)
        ):
            mark(span, "correction_intro")
            nxt["replacement"] = True
            nxt["intro"] = span
            continue
        prior = rows[-1] if rows and rows[-1]["event"] == idx - 1 else None
        continued = continuation(rows, reported, idx, part, meta) if not meta.get("other_edit") else None
        shifted = current_medium(rows, prior, part.rstrip(PUNCT), meta, idx) if action == "observe" else None
        qualified = []
        if (
            action == "observe"
            and QUALIFIES.fullmatch(part)
            and rows
            and not re.search(r"(?:提案|案[A-Za-z])", part)
        ):
            qualified = [
                r["id"]
                for r in rows
                if r["sentence"] == sentence - 1
                and r["life"] == "active"
                and r["kind"] == "definition"
                and r["term"] == "opening"
                and r["claim"]
                and r["claim"]["use"] == "assert"
            ]
            if qualified:
                action, mode, name, order, scope = "pause", "direct", "opening", None, {}
        if action in {"withdraw", "correct", "pause"}:
            if mode != "direct":
                mark(span, "nonoperative_edit")
                continue
            if (
                action == "correct"
                and explicit
                and (shift or re.search(r"先に|次は|今度は|のほうを|を訂正", part))
            ):
                if explicit != "opening" and re.search(r"これから|ここから|次は|今度は", part):
                    for r in rows:
                        if r["kind"] == "definition" and r["term"] == "opening" and r["life"] == "active":
                            r.update(life="out_of_focus", end_event=idx)
                active_term = explicit
            if qualified:
                chosen, method, role = qualified, "qualification", "definition"
            else:
                chosen, method, role = choose(rows, part, action, name, whole, scope, order, next_part)
            before = [r["life"] for r in rows]
            for index in chosen:
                r = rows[index]
                if r["life"] == "active":
                    r["life"] = (
                        "on_hold"
                        if method == "uncertain" or action == "pause"
                        else ("withdrawn" if action == "withdraw" else "replaced")
                    )
                    r["end_event"] = idx
            events.append(
                {
                    "event": idx,
                    "source": span,
                    "raw": original,
                    "action": action,
                    "role": role,
                    "order": order,
                    "method": method,
                    "chosen": chosen,
                    "before": before,
                    "site": scope.get("site"),
                    "word": name,
                    "sign": scope.get("sign"),
                    "unbound": scope.get("unbound"),
                    "intro": meta.get("intro"),
                    "clause": meta.get("clause"),
                    "after": [r["life"] for r in rows],
                }
            )
            if action != "correct":
                mark(
                    span,
                    "on_hold"
                    if method in ("uncertain", "qualification")
                    else "unresolved_edit"
                    if not chosen
                    else "edit",
                )
                continue
            if (order or meta.get("replacement")) and (not chosen or method == "uncertain"):
                mark(span, "unresolved_edit")
                active_term = "unknown"
                continue
            if chosen and not explicit and rows[chosen[-1]]["kind"] == "definition":
                active_term = rows[chosen[-1]]["term"]
            corrected = rewrite(part)
            if (
                not continued
                and not meta.get("replacement")
                and not re.search(
                    r"という意味|の意味|のこと|を指す|尋ね|聞い|って意味|ってこと|って話|意味ではない", corrected
                )
            ):
                mark(span, "edit")
                continue
            if not continued and not meta.get("replacement"):
                part = corrected
        term = explicit or name or active_term
        shadow, _quotes = outside(part)
        # A separate headword is a separate slot. Only an explicit move ends an interval.
        moves = bool(
            re.search(
                r"次は|先に|今度は|移る|移ろう|話題を変|に戻|別の語|別の言葉|今は別|これから|ここから|の説明に移",
                shadow,
            )
        )
        if heading and explicit:
            moves = True
        if mode == "direct" and (explicit or name) and (action == "observe" or explicit):
            if (
                moves
                and term != "opening"
                and active_term == "opening"
                and not re.search(r"後回し|後で|あとで", shadow)
            ):
                for r in rows:
                    if r["kind"] == "definition" and r["term"] == "opening" and r["life"] == "active":
                        r.update(life="out_of_focus", end_event=idx)
            active_term = term
        elif action == "observe" and mode == "direct" and re.search(r"次は別の語|別の言葉に移", shadow):
            active_term = term = "unknown"
        # A list of two embedded questions requires an explicit introduction.
        introduced = idx > 0 and re.search(
            r"(?:確かめ|聞き|知り|尋ね)た(?:い|かった)のは(?:二|２|2)つ[。:：]?$", stream[idx - 1][2]
        )
        listed = re.fullmatch(r"(.+?か)と[、，,]?(.+?か)(?:だ|です)?[。！!]?", part) if introduced else None
        quoted = (
            (meta.get("quoted") or quoted_definition(part) or quoted_premise(part.rstrip(PUNCT), meta, prior))
            if action == "observe"
            else None
        )
        topic = None
        if meta.get("other_edit"):
            frames, reason = [], "no_explicit_reading"
        elif meta.get("listed"):
            frames, reason = [], "listed_word"
            topic = meta["term"]
            span = meta["clause"]
        elif quoted:
            provenance(part, meta)
            term, label, frames = quoted
            meta.update(label=label, key=bind_location(label) if label else None)
            span = meta.get("clause", span)
            reason = "unresolved_reading"
        elif meta.get("reading"):
            frames = [(meta["reading"], True, "reading" if meta["deny"] else "plain", "assert", "local")]
            reason = "unresolved_reading"
        elif listed:
            frames = [
                (sense_of(x), True, "state" if STATE_NEG.search(x) else "plain", "assert", "local")
                for x in listed.groups()
            ]
            reason = "unresolved_reading"
            span = {
                "start": stream[idx - 1][1]["start"],
                "end": span["end"],
                "exact": text[stream[idx - 1][1]["start"] : span["end"]],
            }
        else:
            frames, reason = interpret(part, bool(explicit))
        connection = None
        both = []
        if (
            idx
            and stream[idx - 1][0] == sentence - 1
            and RELAY_HEADER.fullmatch(stream[idx - 1][2].strip())
            and action == "observe"
            and not quoted
        ):
            # Attribute the reading to the relayed passage only. Keep the
            # heading visible rather than promoting it to a first-person choice.
            heading = stream[idx - 1][1]
            use = "hypothesis" if re.search("仮定|例文|仮の", heading["exact"]) else "quote"
            frames = [(*f[:3], use, "reported") for f in frames if f[4] != "blocked"]
            mark(heading, "context_requires_review")
        elif continued or shifted:
            if continued:
                relation, antecedent, meaning = continued
                if relation == "adopt":
                    span = antecedent["source"]
                    meta.update(key=antecedent["site"], label=antecedent["label"])
            else:
                meaning, antecedent = shifted
                relation = "refer"
            term = active_term = "opening"
            if meaning:
                connection = (relation, antecedent)
                frames = [(meaning, True, "plain", "assert", "local")]
            else:
                frames = []
                reason = "unresolved_reading"
        elif action == "observe" and not quoted and not meta.get("listed") and not meta.get("other_edit"):
            if len(_quotes) == 1 and WRITTEN.fullmatch(shadow.rstrip(PUNCT + "、，,")):
                topic = term_from(_quotes[0][2])
                if topic and mode == "direct":
                    term = active_term = topic
            elif meta.get("clause") and not listed:
                picked = choice(rows, reported, part, meta)
                if picked is None:
                    frames, connection = linked_reading(rows, reported, idx, part, frames, meta, explicit, mode)
                else:
                    how, sources = picked
                    frames = []
                    reason = "unresolved_attribution"
                    if how == "exclude_both":
                        both = sources
                        frames = [(item["sense"], True, "reading", "assert", "local") for item in both]
                    elif len(sources) == 1 and (how == "adopt" or sources[0]["sign"] == "support"):
                        source = sources[0]
                        if source["source"]["end"] <= meta["clause"]["start"]:
                            connection = (how, source)
                            negative = how == "exclude" or source["sign"] == "exclude"
                            frames = [
                                (source["sense"], True, "reading" if negative else "plain", "assert", "local")
                            ]
                if connection:
                    relation, antecedent = connection
                    term = active_term = antecedent["term"]
                    meta.update(key=antecedent["site"], label=antecedent["label"])
                    if relation in ("adopt", "exclude"):
                        span = antecedent["source"]
                        if not meta.get("attribution") and (
                            marking := re.search(
                                r"(?:その|この|先ほどの|直前の|今の|さっきの)" + SOURCE_NOUN + r"|これ|それ",
                                shadow,
                            )
                        ):
                            meta["attribution"] = in_clause(meta, marking[0])
        if (
            not connection
            and not both
            and action == "observe"
            and mode == "direct"
            and (origin := state_description(rows, idx, part))
        ):
            relation, antecedent = "gloss", origin
            connection = (relation, antecedent)
            span = origin["source"]
            term = active_term = "opening"
            frames = [(origin["sense"], True, "plain", "assert", "local")]
        offers = [x for x in (decide(*q) for q in frames) if x]
        current = [v for v in offers if v[2] == "assert"]
        basekind = unit_kind(part)
        role = (
            "definition"
            if current
            or (
                explicit
                and (
                    basekind == "definition" or re.search(r"こと|以内|未満|まで|の話|だ[よね。]|です[。]?", part)
                )
            )
            else basekind
        )
        if EDIT_MARK.search(shadow) and action == "observe" and not current:
            role = "mention"
        if not current and offers:
            role = "mention"
        if (
            mode in {"quoted", "asked", "reported_or_conditional"}
            and not current
            and not offers
            and (basekind != "request" or mode == "quoted")
        ):
            role = "mention"
        if role == "definition" and not offers and re.search(r"引用|報告書|例文|書き写", shadow):
            role = "mention"
        if current and not meta.get("key") and events and events[-1]["action"] == "correct":
            last = events[-1]
            target = last["chosen"]
            if (
                len(target) == 1
                and last["method"] != "uncertain"
                and last["event"] in (idx, idx - 1)
                and rows[target[0]]["term"] == term
                and rows[target[0]].get("site")
                and not any(r["event"] == last["event"] and r["claim"] for r in rows)
            ):
                previous = rows[target[0]]
                meta.update(key=previous["site"], label=previous["label"], inherited=previous["id"])
        if not current and re.search(r"の案は|を紹介した|という提案", shadow):
            role = "mention"
        if not current and meta.get("number") and outside(part)[1]:
            role = "definition"
        if meta.get("listed") or topic and not offers and role in ("unknown", "report"):
            role = "mention"
        group += 1
        for pos, item in enumerate(offers or [None]):
            if both:
                antecedent = both[pos]
                relation = "exclude"
                connection = (relation, antecedent)
                term = active_term = antecedent["term"]
                span = antecedent["source"]
                meta.update(key=antecedent["site"], label=antecedent["label"])
            sense, sign, use = item if item else (None, None, None)
            item_role = "mention" if item and use != "assert" else role
            claim = {"sense": sense, "sign": sign, "use": use, **span} if item else None
            if (quoted or meta.get("reported_usage")) and use == "quote":
                reported.add(len(rows))
            rows.append(
                {
                    "id": len(rows),
                    **{
                        k: meta[k]
                        for k in (
                            "attribution",
                            "time",
                            "listed",
                            "shared",
                            "occurrence",
                            "speech_form",
                            "applies_at",
                        )
                        if meta.get(k)
                    },
                    **({"basis": [antecedent["id"]], "relation": relation} if connection else {}),
                    "source": span,
                    "event": idx,
                    "sentence": sentence,
                    "site": meta.get("key"),
                    "label": meta.get("label"),
                    "clause": meta.get("clause"),
                    "inherited": meta.get("inherited"),
                    "body": meta.get("body"),
                    "number": number_token,
                    "kind": item_role,
                    "term": term if item_role in ("definition", "mention") else None,
                    "raw": original,
                    "group": group,
                    "sense": sense,
                    "sign": sign,
                    "claim": claim,
                    "life": "active",
                    "end_event": None,
                }
            )
        if not offers or any(decide(*q) is None for q in frames):
            mark(span, reason)
        elif any(c[2] == "hypothesis" for c in offers) and re.search("[、，,]", part):
            mark(span, "conditional_remainder")
    claims = []
    for row in rows:
        if row["life"] != "active":
            mark(row["source"], row["life"])
        elif row["claim"]:
            if row["term"] == "opening":
                claims.append(row["claim"])
            else:
                mark(row["source"], "out_of_focus")
    seen = {}
    for v in review:
        key = (v["start"], v["end"])
        if key not in seen or v["reason"] in LIVES:
            seen[key] = v
    result = {
        "status": "ok",
        "claims": claims,
        "unassessed": [seen[k] for k in sorted(seen)],
        "coverage": "partial",
    }
    return result, {"rows": rows, "events": events}


def read(text: str) -> dict:
    if type(text) is not str or not text.strip() or len(text) > 1200 or "\x00" in text:
        raise ValueError("expected 1–1200 nonblank characters without NUL")
    text.encode("utf-8")
    return inspect(text)[0]
