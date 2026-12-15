"""Observable behavior for linked utterances. No external records or credentials."""

import copy
import itertools
import unittest

from semantic_guard_workflow.claim_scope import audit_claim_scope as audit
from semantic_guard_workflow.claim_scope import engine
from semantic_guard_workflow.claim_scope.decision import evaluate, parse
from semantic_guard_workflow.claim_scope.reader import inspect
from semantic_guard_workflow.claim_scope.reading import timeline


def record(*statements, subject="p", kind="decision", value="adopt"):
    doc = {"schema_version": "claim-scope/v1", "sources": [], "events": [], "through_end": True}
    for i, (actor, text, sign) in enumerate(statements):
        source = f"source{i}"
        doc["sources"].append({"id": source, "actor": actor, "text": text})
        doc["events"].append(
            {
                "id": f"e{i}",
                "source": source,
                "origin": actor,
                "writer": actor,
                "act": "assert",
                "quote": text,
                "span": [0, len(text)],
                "value": value,
                "sign": sign,
                "binding": "explicit",
                "key": {
                    "kind": kind,
                    "subject": subject,
                    "slot": "judgment",
                    "scope": "q",
                    "time": "today",
                    "version": 1,
                },
            }
        )
    return doc


def view(text, actor="user", subject="p"):
    return {"sources": [{"id": "s", "actor": actor, "text": text}], "frames": parse(text), "subjects": [subject]}


class ParsingTests(unittest.TestCase):
    def test_question_scope_and_attribution(self):
        for text in [
            "「pを採る。qも採る」と言ったのは別人だ。",
            "上司はこう言った。提案pを採る。",
            "提案pは採る？",
            "提案pを採るなら、予算は？",
            "「提案pを採る」。これは例文だ。",
        ]:
            with self.subTest(text=text):
                entries = parse(text)
                self.assertNotIn("vote", [f["op"] for f in entries])
                for row in entries:
                    self.assertEqual(row["exact"], text[row["start"] : row["stop"]])


@unittest.skipUnless(engine.LEAN.is_file(), "Lean 4.36.0 required")
class DiscourseTests(unittest.TestCase):
    def result(self, doc):
        before = copy.deepcopy(doc)
        result = audit(doc)
        self.assertEqual(doc, before)
        self.assertEqual(result["status"], "ok", result.get("error"))
        self.assertEqual(result["human_decision"], "pending")
        self.assertFalse(result["external_effects"])
        return result

    def decision(self, text, want, subject="p"):
        outcomes = []
        for sign in ("support", "exclude"):
            report = self.result(record(("user", text, sign), subject=subject))
            claim = report["claims"][0]
            if claim["state"] == "active":
                outcomes.append(sign)
            if "decision_review" in claim:
                for i, step in enumerate(claim["decision_review"]["frames"]):
                    self.assertEqual(step["exact"], text[step["start"] : step["stop"]])
                    self.assertTrue(all(j < i for j in step["basis"]))
        self.assertEqual(outcomes, [want] if want else [], text)
        return claim.get("decision_review")

    def test_five_held_decisions_and_their_controls(self):
        common = "提案pも提案qも採らない。"
        review = self.decision(common + "提案qについての判断を取り消す。", "exclude")
        self.assertEqual(review["frames"][-1]["basis"], [1])
        self.decision(common + "提案pについての判断を取り消す。", None)
        review = self.decision("提案pを採る。訂正する。提案pは採らない。", "exclude")
        self.assertEqual(review["frames"][-1]["basis"], [0])
        self.decision("提案pを採らない。訂正する。提案pは採る。", "support")
        self.decision("提案pを採らない。提案pは採る。", None)
        base = "提案pを採る。提案qを採る。"
        self.decision(base + "二つ目の決定を撤回する。", "support")
        self.decision(base + "一つ目の決定を撤回する。", None)
        past = "昨日は提案pを採ると決めた。"
        self.decision(past, None)
        self.decision(past + "今日は白紙に戻した。", None)
        current = self.decision(past + "今日もその決定を維持する。", "support")
        self.assertEqual([s["period"] for s in current["frames"]], ["past", "current"])
        self.assertEqual(current["frames"][1]["basis"], [0])

    def test_source_actor_is_not_a_label_in_the_quote(self):
        for text, sign in [
            ("提案pを採る。今のは私の発言だ。", "support"),
            ("提案pを採る。今のは部長の発言だ。", None),
            ("提案pを採らない。訂正する。部長の発言だ。", None),
            ("提案pを採らない。これは昨日の話だ。", None),
            ("提案pを採る。ただし予算が通った場合だけだ。", None),
            ("部長は「提案pを採らない」と言った。今日は同じ判断にした。", "exclude"),
            ("部長は「提案pを採らない」と言った。先週は同じ判断にした。", None),
            ("「pを採用する」。これは上司の意見だ。", None),
            ("提案pの見出しだけを採る。", None),
            ("提案pそのものを採る。広報紙の見出しだけは保留だ。", "support"),
            ("昨日は提案pと提案qを採った。今は採らない。", None),
        ]:
            self.decision(text, sign)
        for actor in ("external", "unknown", "ai"):
            self.assertNotEqual(
                self.result(record((actor, "pを採る。", "support")))["claims"][0]["state"], "active"
            )

    def test_partial_quote_cannot_hide_a_correction(self):
        first = "提案pを採る。"
        for rest, active in [
            ("ただし予算が下りた場合だけだ。", False),
            ("これは部長の意見だ。", False),
            ("訂正する。提案pは採らない。", False),
            ("提案qは採らない。", True),
        ]:
            doc = record(("user", first + rest, "support"))
            doc["events"][0].update(quote=first, span=[0, len(first)])
            case = self.result(doc)
            self.assertEqual(case["claims"][0]["state"] == "active", active, rest)
            if not active:
                self.assertIn("decision_context_omitted", case["issues"][0]["issues"])
                self.assertTrue(case["claims"][0]["decision_review"]["uncovered"])

    def test_cross_turn_adoption_and_maintaining_are_distinct(self):
        doc = record(("ai", "提案pを採らない。", "exclude"), ("user", "私もその結論を採る。", "exclude"))
        result = self.result(doc)
        self.assertEqual([x["state"] for x in result["claims"]], ["candidate", "active"])
        proof = result["claims"][1]["decision_review"]
        self.assertEqual(proof["antecedent"], "e0")
        self.assertEqual([r["actor"] for r in proof["frames"]], ["ai", "user"])
        for key, other in [("scope", "elsewhere"), ("subject", "q"), ("version", 2), ("time", "later")]:
            altered = copy.deepcopy(doc)
            altered["events"][0]["key"][key] = other
            self.assertNotEqual(self.result(altered)["claims"][1]["state"], "active", key)
        doc["sources"].insert(1, {"id": "missing", "actor": "ai", "text": "別の話。"})
        self.assertEqual(self.result(doc)["claims"][1]["state"], "uncertain")
        for actor in ("user", "ai", "external", "unknown"):
            d = record(
                (actor, "昨日は提案pを採ると決めた。", "support"),
                ("user", "今日もその決定を維持する。", "support"),
            )
            d["events"][0]["key"]["time"] = "yesterday"
            r = self.result(d)
            self.assertEqual(r["claims"][1]["state"] == "active", actor == "user")
            d["through_end"] = False
            self.assertNotIn("active", [c["state"] for c in self.result(d)["claims"]])

    def test_structural_correction_requires_the_same_original_and_speaker(self):
        d = record(("user", "提案pを採る。", "support"), ("user", "訂正する。提案pを採らない。", "exclude"))
        d["events"][-1].update(act="replace", target={"id": "e0"})
        self.assertEqual([c["state"] for c in self.result(d)["claims"]], ["superseded", "active"])
        d["events"][-1]["key"]["version"] = 2
        self.assertNotEqual(self.result(d)["changes"][0]["state"], "applied")

    def test_revision_in_one_version_never_grants_another(self):
        statement = "今回決めるのはpの第2版の本番利用だ。試験では第1版を採用した。本番では採用しない。"
        doc = record(("user", statement, "exclude"))
        self.assertEqual(self.result(doc)["claims"][0]["state"], "uncertain")
        doc["events"][0]["key"]["version"] = 2
        self.assertEqual(self.result(doc)["claims"][0]["state"], "active")
        self.decision("提案pの第1版を採る。提案qの第2版は採らない。", "support")

    def test_four_meanings_and_basis(self):
        examples = [
            (
                "放送の「開いてる」は玄関の扉が開いているという意味で使う。ノートには『掲示の「開いてる」は申請を受け付けているという意味』とある。掲示についてはこの定義をここでも採用する。",
                [("physical", "support"), ("accepting", "support")],
                "adopt",
            ),
            (
                "「開いてる」と書いた件だけど、この言葉は診察の申込みを受け付けているという意味で使った。",
                [("accepting", "support")],
                "refer",
            ),
            (
                "『「開いてる」は空室があるという意味だ』というのが先方の説明だ。私はこの語に空き部屋があるという意味はないと断言する。",
                [("vacant", "exclude")],
                "refer",
            ),
            (
                "「開いてる」は営業中という意味で使う。席に空きがあるという意味では使わない。営業の読みを採るという発言だけ撤回する。",
                [("vacant", "exclude")],
                "carry",
            ),
        ]
        for text, expected, relation in examples:
            ans = self.result({"text": text})
            self.assertIsNone(ans["answer"])
            self.assertTrue(ans["timeline"]["consistent"])
            self.assertEqual(
                [(r["sense"], r["sign"]) for r in ans["candidates"] if r["use"] == "assert"], expected
            )
            active = next(x for x in ans["rows"] if x.get("relation") == relation)
            cited = ans["rows"][active["basis"][0]]
            self.assertLessEqual(cited["clause"]["end"], active["clause"]["start"])
            if relation == "adopt":
                self.assertEqual(cited["use"], "quote")
                self.assertEqual(active["use"], "assert")
            if relation == "carry":
                self.assertEqual(cited["life"], "withdrawn")
                self.assertEqual(active["life"], "active")
            sense, sign = expected[-1]
            doc = record(("user", text, sign), subject="open", kind="meaning", value=sense)
            checked = self.result(doc)["claims"][0]
            self.assertEqual(checked["state"], "active")
            self.assertTrue(checked["reading_evidence"]["consistent"])

    def test_cross_turn_definition_is_not_a_reprint(self):
        for phrase, sign, want in [
            ("私はその定義を採用する。", "support", True),
            ("私もこの意味で使う。", "support", True),
            ("私はその意味では使わない。", "exclude", True),
            ("私はその意味では使わない。", "support", False),
            ("これは引用しただけだ。", "support", False),
            ("この定義を載せる。", "support", False),
            ("その定義を採用する？", "support", False),
            ("その定義を採用しない。", "exclude", False),
        ]:
            d = record(
                ("ai", "「開いてる」は営業中の意味。", "support"),
                ("user", phrase, sign),
                subject="open",
                kind="meaning",
                value="business",
            )
            self.assertEqual(self.result(d)["claims"][1]["state"] == "active", want, phrase)

    def test_attribution_not_interchangeable_even_with_same_sense(self):
        text = "「開いてる」について、川田さんは「店が営業中のこと」、林さんは「店が営業中のこと」と説明した。今回、私が採るのは林さんの定義だ。"
        report = self.result({"text": text})
        linked = next(row for row in report["rows"] if row.get("relation") == "adopt")
        self.assertEqual(linked["attribution"]["exact"], "林さん")
        self.assertEqual(report["rows"][linked["basis"][0]]["attribution"]["exact"], "林さん")
        raw = timeline(text, inspect(text)[1])
        self.assertTrue(engine.run(raw)[0]["consistent"])
        for key, changed in [
            ("basis", [0]),
            ("sign", "exclude"),
            ("term", "other"),
            ("basis", []),
            ("basis", [linked["id"]]),
            ("basis", [0, 1]),
        ]:
            bad = copy.deepcopy(raw)
            bad["rows"][linked["id"]][key] = changed
            self.assertFalse(engine.run(bad)[0]["consistent"], key)

    def test_subject_permutation_and_independence(self):
        inputs = []
        expected = []
        for subject, other in (("p", "p2"), ("alpha", "alpha2"), ("z32", "z")):
            for one, two in itertools.product(("採る", "採らない"), repeat=2):
                for order in (1, 2):
                    text = f"提案{subject}を{one}。提案{other}を{two}。{order}つ目の判断を撤回する。"
                    inputs.append(view(text, subject=subject))
                    expected.append(None if order == 1 else ("support" if one == "採る" else "exclude"))
        result, _ = evaluate(inputs)
        self.assertEqual([d["decisions"][0]["sign"] for d in result], expected)
        for review in result:
            self.assertEqual(len(review["slots"]), 2)
            self.assertEqual([v["original"] for v in review["slots"]], [0, 1])

    def test_engine_rejects_bad_anchors_and_ignores_foreign_actor(self):
        data = view("提案pを採る。")
        data["frames"][0]["exact"] = "p"
        out = engine.run({"reviews": [data]})[0]["reviews"][0]
        self.assertFalse(out["consistent"])
        self.assertIsNone(out["decisions"][0]["sign"])
        data = view("提案pを採る。", actor="ai")
        data["sources"].append({"id": "other", "actor": "user", "text": "ありがとう。"})
        self.assertIsNone(evaluate([data])[0][0]["decisions"][0]["sign"])

    def test_uncovered_context_crosses_source_boundaries(self):
        for prefix, suffix, actor, active in [
            ("次は上司の発言だ。", "", "user", False),
            ("", "今のは上司の発言だ。", "user", False),
            ("", "ただし審査に通った場合だけだ。", "user", False),
            ("", "ただし、案qは審査に通った場合に限る。", "user", True),
            ("", "ただし審査に通った場合だけだ。", "external", True),
            ("", "これは私の判断だ。", "user", True),
            ("", "案pの採用を撤回する。", "user", False),
        ]:
            doc = record(("user", "案pを採る。", "support"))
            doc["sources"].insert(0 if prefix else 1, {"id": "extra", "actor": actor, "text": prefix or suffix})
            result = self.result(doc)
            self.assertEqual(result["claims"][0]["state"] == "active", active, prefix + suffix)
            if not active:
                self.assertIn("context_requires_review", result["issues"][0]["issues"])
                evidence = result["issues"][0]["evidence"][0]
                self.assertEqual(evidence["source"], "extra")
                self.assertEqual(evidence["quote"], prefix or suffix)

    def test_adoption_reaffirmed_by_the_same_person(self):
        d = record(
            ("ai", "案pを採る。", "support"),
            ("user", "その判断を採用する。", "support"),
            ("user", "その決定を維持する。", "support"),
        )
        report = self.result(d)
        self.assertEqual([r["state"] for r in report["claims"]], ["candidate", "active", "active"])
        history = report["claims"][-1]["decision_review"]
        self.assertEqual([f["actor"] for f in history["frames"]], ["ai", "user", "user"])
        self.assertEqual([f["basis"] for f in history["frames"]], [[], [0], [1]])
        for field, value in [("sign", "exclude"), ("binding", "tentative")]:
            bad = copy.deepcopy(d)
            bad["events"][1][field] = value
            self.assertNotEqual(self.result(bad)["claims"][-1]["state"], "active")
        d["through_end"] = False
        self.assertNotIn("active", [r["state"] for r in self.result(d)["claims"]])

    def test_colloquial_decisions_and_labels(self):
        for t, expected in [
            ("妹は「今回はp案でいく」って。私もその案でいくよ。", "support"),
            ("妹は「今回はp案でいく」って。私はまだ考え中。", None),
            ("妹は「p案は採らない」って。私もその案でいくよ。", None),
            ("彼は「p案を外す」と言った。私はその意見でいくよ。", "exclude"),
            ("前回はp案にしたよ。今回もそれに決めた。", "support"),
            ("前回は提案pも提案qも採った。今回もそれに決めた。", None),
            ("今日の本番にp案は使わない。", "exclude"),
            ("青い札はp案で、緑の札はq案だ。今回は青い札を採る。", "support"),
            ("青い札はp案で、緑の札はq案だ。今回は緑の札を採る。", None),
            ("青い札はp案で、緑の札はq案だ。今回は緑の札を採る。もう一方は外す。", "exclude"),
            ("青い札はp案で、青い札はq案だ。今回は青い札を採る。", None),
            ("青い札はp案で、緑の札はp案だ。今回は緑の札を採る。もう一方は外す。", None),
        ]:
            self.decision(t, expected)
        data = view("青い札はp案で、緑の札はq案だ。今回は青い札を採る。")
        self.assertEqual(data["frames"][-1]["op"], "choose")
        data["frames"][-1]["label"] = "緑の札"
        self.assertIsNone(evaluate([data])[0][0]["decisions"][0]["sign"])

    def test_ordinal_and_time_cannot_be_rewritten(self):
        history = "朝、坂さんが「『開いてる』は営業中って意味だよ」って言ってた。夜、坂さんが「『開いてる』は営業中って意味だよ」って言ってた。"
        for ordinal, n in [("一", 0), ("２", 1), ("三", None)]:
            text = history + "私は" + ordinal + "回目に坂さんが言った意味でいくよ。"
            report = self.result({"text": text})
            self.assertTrue(report["timeline"]["consistent"])
            assertions = [r for r in report["rows"] if r["use"] == "assert"]
            if n is None:
                self.assertEqual(assertions, [])
                continue
            self.assertEqual(assertions[0]["basis"], [n])
            raw = timeline(text, inspect(text)[1])
            raw["rows"][-1]["basis"] = [1 - n]
            self.assertFalse(engine.run(raw)[0]["consistent"])
        text = history + "私は夜の坂さんの意味を採用する。"
        raw = timeline(text, inspect(text)[1])
        self.assertEqual(raw["rows"][-1]["basis"], [1])
        self.assertTrue(engine.run(raw)[0]["consistent"])
        raw["rows"][-1]["basis"] = [0]
        self.assertFalse(engine.run(raw)[0]["consistent"])

    def test_qualifiers_and_joint_exclusions(self):
        head = "「開いてる」は営業中という意味で使う。"
        for raw, expected in [
            ("次は上司の発言だ。" + head, []),
            (head + "今のは上司の説明だ。", []),
            (head + "これは私の説明だ。", ["support"]),
            (head + "今のは仮定の例文だ。", []),
            (head + "ただし申込み済みの場合に限る。", []),
            (
                "姉は「『開いてる』は営業中って意味だよ」って言ってた。姉は「……」って言ってた。私は姉の読みでいく。",
                [],
            ),
            ("私は「開いてる」を、営業中って意味で言ったわけじゃないよ。", ["exclude"]),
        ]:
            r = self.result({"text": raw})
            self.assertTrue(r["timeline"]["consistent"], raw)
            self.assertEqual([c["sign"] for c in r["candidates"] if c["use"] == "assert"], expected, raw)
        quoted = "港さんは『「開いてる」は修理を受け付けているという意味』と答えた。高瀬さんが『「開いてる」は空席の意味』と話した。"
        result = self.result({"text": quoted + "この語はどちらの意味でも使わないと伝えた。"})
        self.assertEqual([r["basis"] for r in result["rows"] if r.get("relation") == "exclude"], [[0], [1]])
        self.assertTrue(result["timeline"]["consistent"])
        self.assertFalse(
            [
                r
                for r in self.result({"text": quoted + "どちらの意味でも使わない？"})["candidates"]
                if r["use"] == "assert"
            ]
        )

    def test_decisions_and_definitions_have_different_numbering(self):
        opening = "「開いてる」は営業中という意味で使う。空席があるという意味は含まない。"
        choices = "提案pを採る。提案qを採る。"
        for noun, remaining, q in [("決定", 2, None), ("説明", 1, "support")]:
            t = opening + choices + "二つ目の" + noun + "を撤回する。"
            r = self.result({"text": t})
            self.assertTrue(r["timeline"]["consistent"])
            self.assertEqual(len([a for a in r["candidates"] if a["use"] == "assert"]), remaining)
            self.assertEqual(
                {a["subject"]: a["sign"] for a in r["decision_review"]["decisions"]}, {"p": "support", "q": q}
            )
            self.assertEqual([e["chosen"] for e in r["edits"]], [[1]] if noun == "説明" else [])

    def test_explicit_gloss_preserves_report(self):
        intro = "今も営業中だよ。"
        for tail, positive in [
            ("「開いてる」ってそういう意味で言ったよ。", True),
            ("「開いてる」って言ったのは誰？", False),
            ("「開いてる」ってそういう意味？", False),
            ("", False),
        ]:
            report = self.result({"text": intro + tail})
            self.assertTrue(report["timeline"]["consistent"])
            self.assertEqual(report["rows"][0]["kind"], "report")
            self.assertIsNone(report["rows"][0]["use"])
            if positive:
                latest = report["rows"][-1]
                self.assertEqual(
                    (latest["relation"], latest["basis"], latest["sense"]), ("gloss", [0], "business")
                )
                self.assertEqual((latest["source"]["exact"], latest["clause"]["exact"]), (intro, tail))
                fake = timeline(intro + tail, inspect(intro + tail)[1])
                fake["rows"][-1]["source"] = fake["rows"][-1]["clause"]
                self.assertFalse(engine.run(fake)[0]["consistent"])
            else:
                self.assertFalse([r for r in report["candidates"] if r["use"] == "assert"])

    def test_identified_choice_and_third_person_controls(self):
        for text, sign in [
            ("「今回はpを採る」って言ったのは姉だよ。", None),
            ("「今回はpを採る」って言ったのは私だよ。", "support"),
            ("私が「pを見送る」と決めたのは前回だよ。", None),
            ("私が「pを見送る」と決めたのは今回だよ。", "exclude"),
            ("今回はpを採る。部長は「pは外す」って。私は部長に従ってpを外すよ。", "exclude"),
            ("今回はpを採る。部長は「pは外す」って。私は自分の決定を変えない。", "support"),
            ("私はpを見送ると言ったけど、今のは撤回する。今回は保留にする。", None),
            ("私はpを見送ると言ったけど、今のは撤回する。今回はpでいく。", "support"),
            ("母は「今回はpでいこう」って。私もそれでいくよ。", "support"),
            ("母は「今回はpでいこう」って。紹介しただけ。", None),
        ]:
            self.decision(text, sign)

    def test_purpose_and_period_are_separate(self):
        prefix = "電話で「開いてる」と言うときは、注文を受け付けてるって意味だよ。"
        for end, expected in [
            ("今回の貼り紙ではどの意味で使うか決めてないよ。", []),
            ("今回の貼り紙では入り口の戸が開いているって意味で使うよ。", ["physical"]),
        ]:
            r = self.result({"text": prefix + end})
            self.assertTrue(r["timeline"]["consistent"])
            self.assertEqual(r["rows"][0]["site"], "place:電話")
            self.assertEqual(r["rows"][0]["life"], "out_of_focus")
            self.assertEqual(r["rows"][-1]["site"], "place:貼り紙")
            self.assertEqual([x["sense"] for x in r["candidates"] if x["use"] == "assert"], expected)
        y = "昨日は「開いてる」を窓が開いているって意味で使ったよ。"
        now = "今日は昨日と同じ意味で使うよ。"
        r = self.result({"text": y + now})
        self.assertNotIn("attribution", r["rows"][0])
        self.assertEqual(r["rows"][1]["time"]["exact"], "昨日")
        self.assertEqual(r["rows"][1]["applies_at"]["exact"], "今日")
        self.assertEqual(r["rows"][1]["basis"], [0])
        data = timeline(y + now, inspect(y + now)[1])
        data["rows"][-1]["appliesAt"]["exact"] = "明日"
        self.assertFalse(engine.run(data)[0]["consistent"])

    def test_only_explicit_agreement_with_a_question(self):
        intro = "友達が「開いてるって、空席があるってこと？」って聞いてきた。"
        for response, expected in [("僕はその意味で言ったんだ。", 1), ("僕はまだ答えてないよ。", 0), ("", 0)]:
            r = self.result({"text": intro + response})
            self.assertTrue(r["timeline"]["consistent"])
            self.assertEqual(r["rows"][0]["speech_form"], "question")
            self.assertEqual(r["rows"][0]["use"], "quote")
            self.assertEqual(r["rows"][0]["attribution"]["exact"], "友達")
            self.assertEqual(len([c for c in r["candidates"] if c["use"] == "assert"]), expected)
        source = "部長は「pを採る」と言った。私は同じ結論だよ。"
        report = self.result({"text": source})
        self.assertEqual(report["decision_review"]["frames"][0]["reported_by"]["exact"], "部長")
        data = view(source)
        data["frames"][0]["reported_by"]["exact"] = "課長"
        self.assertFalse(engine.run({"reviews": [data]})[0]["reviews"][0]["consistent"])

    def test_changing_the_excluded_member_does_not_adopt_the_old_one(self):
        text = "r1とr3は使って、r2は外すよ。あ、ごめん。外すのはr3のほうだよ。"
        r = self.result({"text": text})["decision_review"]
        self.assertEqual(
            {d["subject"]: d["sign"] for d in r["decisions"]}, {"r1": "support", "r2": None, "r3": "exclude"}
        )
        self.assertEqual(r["frames"][-1]["effect"], "retarget")
        self.assertEqual(r["frames"][-1]["basis"], [2, 1])
        r = self.result({"text": text.replace("r3のほう", "r4のほう")})["decision_review"]
        self.assertIsNone(next(v["sign"] for v in r["decisions"] if v["subject"] == "r4"))

    def test_later_definition_focus_and_scoped_pause(self):
        turns = [
            ("営業の意味だ。いや、これは違った。知りたいのは申請できるかどうかだ。", ["accepting"], "replaced"),
            ("空席の意味だ。次の言葉は『遅い』です。受付をしていないという意味だ。", [], "out_of_focus"),
            (
                "「開いてる」は営業の意味。「近い」は歩いてすぐのこと。『開いてる』のほうだけ、いったん棚上げしよう。",
                [],
                "on_hold",
            ),
            (
                "「開いてる」は営業の意味。「近い」は歩いてすぐのこと。『開いてる』のほうだけ、いったん棚上げしようか？",
                ["business"],
                "active",
            ),
            ("営業と受付の両方の意味だ。店の営業のほうは取り下げます。", ["accepting"], "withdrawn"),
            ("営業と受付の両方の意味だ。店の営業のほうは取り下げません。", ["business", "accepting"], "active"),
        ]
        for text, values, state in turns:
            r = self.result({"text": text})
            self.assertTrue(r["timeline"]["consistent"])
            self.assertEqual(r["rows"][0]["life"], state, text)
            self.assertEqual([c["sense"] for c in r["candidates"] if c["use"] == "assert"], values, text)

    def test_explicit_question_content_and_separate_lemmas(self):
        cases = [
            ("開いているとは、届出を預かってもらえるかの意味だよ。", ["accepting"]),
            ("「開いてない？」は、交換の受付がもう終わったのかと確かめる意味だ。", ["accepting"]),
            ("『開いてる？』って、戸が一センチ以上ずれているかどうかを尋ねたんだ。", ["physical"]),
            ("『開いてる』は、隣の座席に人がいないかどうかの意味です。", ["vacant"]),
            ("「受付の意味ではない」とあるが、私が聞いたのは店が営業中かどうかだ。", ["business"]),
            ("隣の座席に人がいないかどうかを確かめて。", []),
        ]
        for text, values in cases:
            r = self.result({"text": text})
            self.assertTrue(r["timeline"]["consistent"])
            self.assertIsNone(r["answer"])
            self.assertEqual([c["sense"] for c in r["candidates"] if c["use"] == "assert"], values, text)
        different = self.result(
            {"text": "「開いてる」は「営業中」の意味で、「空いてる」は「空席がある」の意味だ。"}
        )
        self.assertEqual([r["term"] for r in different["rows"]], ["opening", "other:空いてる"])
        self.assertEqual([c["sense"] for c in different["candidates"]], ["business"])
        other = self.result({"text": "「閉まってる？」と尋ねたのは、戸に隙間がないかどうかだ。"})
        self.assertEqual(other["rows"][0]["term"], "other:閉まってる？")
        self.assertFalse(other["candidates"])

    def test_interpreted_and_native_decision_replay(self):
        data = {"reviews": [view("提案pを採る。訂正する。提案pを採らない。")]}
        expected = engine.run(data, force_source=True)
        self.assertEqual(expected[0], engine.run(data)[0])
        self.assertEqual(expected[0]["reviews"][0]["decisions"][0]["sign"], "exclude")
