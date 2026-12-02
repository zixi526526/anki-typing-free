"""Automated unit tests for Anki Typing Free core extraction & matching engine.

Covers acceptance test cases T01-T15
plus synthetic recognition and passage card fixtures.
"""

import os
import sys
import unittest

# Allow importing the addon package directly from intermediate directory.
ADDON_PARENT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "anki_typing_free")
)
if ADDON_PARENT not in sys.path:
    sys.path.insert(0, ADDON_PARENT)

from core import (
    CardTextIndex,
    MatchStatus,
    MatcherConfig,
    extract_card_regions,
    extract_text_regions,
    get_lemmas,
    match_input,
    normalize_text,
    tokens_match_inflection,
)


SILVER_BULLET_FRONT = "<div class='front'>silver bullet</div>"
SILVER_BULLET_BACK = (
    "<div class='meaning'>a simple solution to a difficult problem</div>"
    "<div class='example'>There is no <b>silver</b> <i>bullet</i> for this issue.</div>"
)


class TestRequirementScenarios(unittest.TestCase):
    def setUp(self):
        self.index = CardTextIndex.from_html(
            1001, SILVER_BULLET_FRONT, SILVER_BULLET_BACK
        )

    def test_t01_front_phrase_matches(self):
        res = match_input("silver bullet", self.index)
        self.assertEqual(res.status, MatchStatus.MATCHED)

    def test_t02_back_phrase_matches_without_flip(self):
        res = match_input("simple solution", self.index)
        self.assertEqual(res.status, MatchStatus.MATCHED)
        self.assertEqual(res.matched_side, "back")

    def test_t03_any_region_word_phrase_or_sentence(self):
        for text in [
            "silver",
            "bullet",
            "a simple solution to a difficult problem",
            "There is no silver bullet for this issue.",
        ]:
            with self.subTest(text=text):
                self.assertEqual(match_input(text, self.index).status, MatchStatus.MATCHED)

    def test_t04_typo_unmatched(self):
        res = match_input("silver bullte", self.index)
        self.assertEqual(res.status, MatchStatus.UNMATCHED)

    def test_t05_valid_word_not_in_card_unmatched(self):
        res = match_input("ballet", self.index)
        self.assertEqual(res.status, MatchStatus.UNMATCHED)

    def test_t06_case_and_whitespace_normalization(self):
        for text in [
            "Silver Bullet",
            "  silver   bullet  ",
            "silver\t\nbullet",
            "silver\u00a0bullet",
        ]:
            with self.subTest(text=text):
                self.assertEqual(match_input(text, self.index).status, MatchStatus.MATCHED)

    def test_t07_inline_html_tags_do_not_break_phrase(self):
        html = (
            "<p>The journal <span class='target-mark'><b>acc</b><i>ept</i>ed</span> "
            "the <u>revised</u> manuscript.</p>"
        )
        idx = CardTextIndex.from_html(2, html, "")
        self.assertEqual(
            match_input("The journal accepted the revised manuscript.", idx).status,
            MatchStatus.MATCHED,
        )
        self.assertEqual(match_input("accepted", idx).status, MatchStatus.MATCHED)

    def test_t08_ignore_attributes_css_script_comments_hidden_audio(self):
        html = """
        <style>.secret-css { color: red; /* hiddenstyletoken */ }</style>
        <script>const secretJsToken = "nevermatchjs";</script>
        <!-- secretcommenttoken -->
        <div style="display: none">hiddendisplaytoken</div>
        <div hidden>hiddenattrtoken</div>
        <div aria-hidden="true">ariahidtoken</div>
        <a class="replay-button soundLink" href="obsidian://secreturltoken">replaybtn</a>
        <p data-secret="attrtoken" title="titletoken">Visible text [sound:secret_audio_123.mp3] here.</p>
        """
        idx = CardTextIndex.from_html(3, html, "")
        self.assertEqual(match_input("Visible text here.", idx).status, MatchStatus.MATCHED)
        for forbidden in [
            "secret-css",
            "hiddenstyletoken",
            "secretJsToken",
            "nevermatchjs",
            "secretcommenttoken",
            "hiddendisplaytoken",
            "hiddenattrtoken",
            "ariahidtoken",
            "secreturltoken",
            "replaybtn",
            "attrtoken",
            "titletoken",
            "secret_audio_123",
            "sound:",
        ]:
            with self.subTest(forbidden=forbidden):
                self.assertEqual(
                    match_input(forbidden, idx).status,
                    MatchStatus.UNMATCHED,
                )

    def test_t09_no_cross_side_or_cross_block_concatenation(self):
        idx = CardTextIndex.from_html(
            4,
            "<div>alpha beta</div><div>gamma delta</div>",
            "<div>epsilon zeta</div>",
        )
        self.assertEqual(match_input("beta gamma", idx).status, MatchStatus.UNMATCHED)
        self.assertEqual(match_input("delta epsilon", idx).status, MatchStatus.UNMATCHED)
        self.assertEqual(match_input("alpha beta", idx).status, MatchStatus.MATCHED)
        self.assertEqual(match_input("epsilon zeta", idx).status, MatchStatus.MATCHED)

    def test_t10_repeated_submission_independent(self):
        for _ in range(5):
            self.assertEqual(
                match_input("silver bullet", self.index).status, MatchStatus.MATCHED
            )

    def test_t14_empty_and_unavailable(self):
        self.assertEqual(match_input("", self.index).status, MatchStatus.EMPTY)
        self.assertEqual(match_input("   \t\n ", self.index).status, MatchStatus.EMPTY)
        unavail = CardTextIndex.unavailable(99)
        self.assertEqual(match_input("silver", unavail).status, MatchStatus.UNAVAILABLE)
        self.assertEqual(match_input("", unavail).status, MatchStatus.EMPTY)

    def test_optional_strict_whole_word_and_loose_punctuation(self):
        # Default allows substring 'sil'
        self.assertEqual(match_input("sil", self.index).status, MatchStatus.MATCHED)
        # Strict whole-word blocks 'sil' but allows 'silver' and 'silver bullet'
        strict_cfg = MatcherConfig(strict_whole_word=True)
        self.assertEqual(
            match_input("sil", self.index, strict_cfg).status, MatchStatus.UNMATCHED
        )
        self.assertEqual(
            match_input("silver", self.index, strict_cfg).status, MatchStatus.MATCHED
        )
        self.assertEqual(
            match_input("silver bullet", self.index, strict_cfg).status,
            MatchStatus.MATCHED,
        )
        # Loose punctuation allows omitting trailing period
        loose_cfg = MatcherConfig(loose_punctuation=True)
        self.assertEqual(
            match_input("There is no silver bullet for this issue", self.index, loose_cfg).status,
            MatchStatus.MATCHED,
        )
        # Case sensitive mode
        cs_cfg = MatcherConfig(case_sensitive=True)
        self.assertEqual(
            match_input("Silver Bullet", self.index, cs_cfg).status,
            MatchStatus.UNMATCHED,
        )
        self.assertEqual(
            match_input("silver bullet", self.index, cs_cfg).status,
            MatchStatus.MATCHED,
        )


class TestEnglishInflections(unittest.TestCase):
    strict = MatcherConfig(strict_whole_word=True)

    def assertFormsMatch(self, inflected, base):
        for query, region in ((inflected, base), (base, inflected)):
            with self.subTest(query=query, region=region):
                result = match_input(query, CardTextIndex(1, [region]), self.strict)
                self.assertEqual(result.status, MatchStatus.MATCHED)
                self.assertEqual(result.matched_side, "front")
                self.assertTrue(result.matched_via_inflection)

    def test_regular_and_irregular_plurals(self):
        for inflected, base in [
            ("bullets", "bullet"), ("studies", "study"), ("leaves", "leaf"),
            ("leaves", "leave"), ("boxes", "box"), ("children", "child"),
            ("mice", "mouse"), ("criteria", "criterion"), ("analyses", "analysis"),
        ]:
            self.assertFormsMatch(inflected, base)
        self.assertTrue({"leaves", "leave", "leaf"} <= get_lemmas("Leaves"))

    def test_verb_forms(self):
        for base, forms in [
            ("accept", ("accepted", "accepting", "accepts")),
            ("go", ("went", "gone", "going")),
            ("run", ("ran", "running")),
            ("stop", ("stopped", "stopping")),
            ("study", ("studied", "studying")),
            ("write", ("wrote", "written")),
            ("went", ("gone",)),
        ]:
            for form in forms:
                self.assertFormsMatch(form, base)

    def test_comparatives_and_superlatives(self):
        for base, forms in [
            ("good", ("better", "best")),
            ("well", ("better", "best")),
            ("big", ("bigger", "biggest")),
            ("happy", ("happier", "happiest")),
        ]:
            for form in forms:
                self.assertFormsMatch(form, base)

    def test_possessives_and_contractions(self):
        for possessive, base in [
            ("children's", "child"), ("students'", "student"),
            ("children’s books", "child book"),
        ]:
            self.assertFormsMatch(possessive, base)
        result = match_input("student's", CardTextIndex(1, ["student"]), self.strict)
        self.assertTrue(result.matched_via_inflection)
        # The exact matcher treats the apostrophe as a word boundary.
        result = match_input("student", CardTextIndex(1, ["student's"]), self.strict)
        self.assertEqual(result.status, MatchStatus.MATCHED)
        self.assertFalse(result.matched_via_inflection)
        self.assertTrue({"child", "children", "children's"} <= get_lemmas("children's"))
        self.assertTrue({"student", "students", "students'"} <= get_lemmas("students'"))
        index = CardTextIndex(1, ["Don't accept the terms.", "Children's books"])
        for loose in (False, True):
            cfg = MatcherConfig(strict_whole_word=True, loose_punctuation=loose)
            self.assertTrue(match_input("Don't accept the term", index, cfg).matched_via_inflection)
            self.assertTrue(match_input("child book", index, cfg).matched_via_inflection)
            self.assertEqual(match_input("t accept the term", index, cfg).status, MatchStatus.UNMATCHED)

    def test_contiguous_phrases_and_sentences(self):
        self.assertFormsMatch("important limitations", "important limitation")
        self.assertFormsMatch("They prepared fresh meals", "They prepare fresh meal")
        self.assertFormsMatch("practice-boxes", "practice box")
        index = CardTextIndex(1, ['They found "important limitations." after testing.'])
        self.assertTrue(match_input("important limitation", index, self.strict).matched_via_inflection)
        self.assertEqual(match_input("found limitation", index, self.strict).status, MatchStatus.UNMATCHED)

    def test_oov_neologisms(self):
        for inflected, base in [
            ("microplastics", "microplastic"), ("tokenizers", "tokenizer"),
            ("selfies", "selfie"), ("emojis", "emoji"),
            ("refactored", "refactor"), ("glorpies", "glorpy"), ("glorpxes", "glorpx"),
            ("zorbled", "zorble"), ("zorbled", "zorbl"), ("zorbling", "zorble"),
            ("zorbling", "zorbl"), ("glorpped", "glorp"), ("glorpping", "glorp"),
        ]:
            self.assertFormsMatch(inflected, base)

    def test_known_word_typos_and_stemmer_traps(self):
        for query, region in [
            ("studed", "study"), ("runing", "run"), ("stoped", "stop"),
            ("accpeted", "accept"), ("goed", "go"), ("childs", "child"),
            ("university", "universal"), ("policy", "police"), ("organization", "organ"),
            ("qing", "q"), ("zzed", "zz"),
        ]:
            with self.subTest(query=query, region=region):
                self.assertFalse(tokens_match_inflection(query, region))
                self.assertEqual(
                    match_input(query, CardTextIndex(1, [region]), self.strict).status,
                    MatchStatus.UNMATCHED,
                )

    def test_token_boundaries_and_no_cross_region_matching(self):
        index = CardTextIndex.from_html(
            1, "<div>silver</div><div>bullet</div><div>fresh meals</div>", "<div>boxes</div>"
        )
        for query in ("sil", "silver bullets", "meal box", "fresh boxes", "1 2", "猫"):
            with self.subTest(query=query):
                self.assertEqual(match_input(query, index, self.strict).status, MatchStatus.UNMATCHED)
        self.assertEqual(match_input("sil bullet", CardTextIndex(2, ["silver bullets"])).status,
                         MatchStatus.UNMATCHED)

    def test_case_sensitive_token_shapes(self):
        cfg = MatcherConfig(case_sensitive=True, strict_whole_word=True)
        for query, region in [
            ("Silver Bullet", "silver bullet"), ("Silver Bullets", "silver bullets"),
            ("Silver bullets", "silver bullet"), ("SILVER BULLETS", "SILVER bullet"),
            ("BuLLeTs", "BuLLet"),
        ]:
            with self.subTest(query=query, region=region):
                self.assertEqual(match_input(query, CardTextIndex(1, [region]), cfg).status,
                                 MatchStatus.UNMATCHED)
        for query, region in [
            ("Silver Bullets", "Silver Bullet"), ("SILVER BULLETS", "SILVER BULLET"),
            ("Children's Books", "Child Book"),
        ]:
            with self.subTest(query=query, region=region):
                self.assertTrue(match_input(query, CardTextIndex(1, [region]), cfg).matched_via_inflection)

    def test_internal_punctuation_follows_setting(self):
        loose = MatcherConfig(loose_punctuation=True)
        for query, region in [
            ("silver, bullets", "silver bullet"), ("silver bullets", "silver, bullet"),
            ("silver + bullets", "silver bullet"),
        ]:
            with self.subTest(query=query, region=region):
                index = CardTextIndex(1, [region])
                self.assertEqual(match_input(query, index).status, MatchStatus.UNMATCHED)
                self.assertTrue(match_input(query, index, loose).matched_via_inflection)
        index = CardTextIndex(1, ['(silver, bullet)'])
        self.assertTrue(match_input("silver, bullets", index).matched_via_inflection)
        self.assertTrue(match_input("(silver, bullets)", index).matched_via_inflection)

    def test_opt_out_exact_priority_and_match_flags(self):
        index = CardTextIndex(1, ["bullet"], ["bullets"])
        exact = match_input("bullet", index, self.strict)
        self.assertEqual((exact.status, exact.matched_side), (MatchStatus.MATCHED, "front"))
        self.assertFalse(exact.matched_via_inflection)
        # Existing substring behavior still takes priority when whole-word matching is off.
        self.assertFalse(match_input("bullet", CardTextIndex(1, ["bullets"])).matched_via_inflection)

        index = CardTextIndex(1, ["went"], ["going"])
        for card_index, side in ((index, "both"), (CardTextIndex(1, [], ["going"]), "back")):
            result = match_input("go", card_index, self.strict)
            self.assertEqual((result.status, result.matched_side), (MatchStatus.MATCHED, side))
            self.assertTrue(result.matched_via_inflection)

        disabled = MatcherConfig(strict_whole_word=True, match_inflections=False)
        self.assertEqual(match_input("go", index, disabled).status, MatchStatus.UNMATCHED)
        self.assertFalse(match_input("went", index, disabled).matched_via_inflection)
        for query, status in (("", MatchStatus.EMPTY), ("zebra", MatchStatus.UNMATCHED)):
            result = match_input(query, index)
            self.assertEqual(result.status, status)
            self.assertFalse(result.matched_via_inflection)


class TestSyntheticCardTemplates(unittest.TestCase):
    """Synthetic fixtures for inline markup, separate regions and HTML entities."""

    def test_recognition_card(self):
        front_html = """
        <main><article><header><span class="type-badge">Recognition</span>
        <span class="task-route">Read and recall</span></header>
        <section><div><span class="prompt-line">prepare · verb</span>
        <span class="prompt-line">They <b>prepare</b> fresh meals every day.</span></div>
        <div>[sound:example_word.mp3]</div></section></article></main>
        """
        back_html = """
        <main><article><section id="answer"><div class="section-label">Meaning</div>
        <div>准备；预备</div></section><div>They <b>prepare</b> fresh meals every day.</div>
        <div>他们每天准备新鲜的饭菜。</div>
        <aside><div><span class="rail-label">Definition</span><div>to make something ready for use</div></div>
        <div><span class="rail-label">Collocations</span><div>prepare a meal<br>prepare for a trip</div></div>
        <div><span class="rail-label">Word forms</span><div>preparation (n.)<br>well prepared (adj.)</div></div></aside>
        </article></main>
        """
        idx = CardTextIndex.from_html(2001, front_html, back_html)
        strict_cfg = MatcherConfig(strict_whole_word=True)
        for phrase in ["prepare", "They prepare fresh meals every day.", "fresh meals",
                       "make something ready", "prepare a meal", "prepare for a trip",
                       "well prepared", "preparation"]:
            with self.subTest(phrase=phrase):
                self.assertEqual(match_input(phrase, idx, strict_cfg).status, MatchStatus.MATCHED)
        for phrase in ["verb They", "verbThey", "example_word"]:
            self.assertEqual(match_input(phrase, idx).status, MatchStatus.UNMATCHED)

    def test_passage_entities_and_quotes(self):
        front_html = "<main><div>Describe an imaginary garden.</div></main>"
        back_html = """
        <main><div id="answer">
        <p>Here&#x27;s a description of a small garden.</p>
        <p>It has a <b>shaded path</b> and a place to <b>enjoy the afternoon sun</b>.</p>
        </div><aside><div><span class="rail-label">Vocabulary</span>
        <div>shaded path<br>afternoon sun</div></div>
        <div><a href="https://example.invalid/example_hidden_path">Sample reference</a></div></aside></main>
        """
        idx = CardTextIndex.from_html(2002, front_html, back_html)
        for phrase in ["Here's a description of a small garden.", "Here’s a description",
                       "shaded path", "enjoy the afternoon sun."]:
            self.assertEqual(match_input(phrase, idx).status, MatchStatus.MATCHED)
        self.assertEqual(match_input("example_hidden_path", idx).status, MatchStatus.UNMATCHED)


if __name__ == "__main__":
    unittest.main(verbosity=2)
