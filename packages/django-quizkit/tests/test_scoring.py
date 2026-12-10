from decimal import Decimal

import pytest

from quizkit.scoring import (
    AllOrNothing,
    NegativeMarking,
    PartialCredit,
    QuestionData,
    ScoringStrategy,
    get_scoring,
    normalize_text,
    register_scoring,
    scoring_choices,
)

D = Decimal
SINGLE = QuestionData("single", D(2), frozenset({1}), frozenset({1, 2, 3}))
MULTI = QuestionData("multiple", D(4), frozenset({1, 2}), frozenset({1, 2, 3, 4}))
SHORT = QuestionData("short", D(1), accepted_answers=("Toshkent", "Tashkent"))


class TestAllOrNothing:
    s = AllOrNothing()

    @pytest.mark.parametrize(
        "q,selected,expected",
        [
            (SINGLE, [1], D(2)),
            (SINGLE, [2], D(0)),
            (SINGLE, [], D(0)),
            (MULTI, [1, 2], D(4)),
            (MULTI, [1], D(0)),
            (MULTI, [1, 2, 3], D(0)),
        ],
    )
    def test_choices(self, q, selected, expected):
        assert self.s.score(q, selected) == expected

    def test_foreign_choice_ids_ignored(self):
        assert self.s.score(SINGLE, [1, 999]) == D(2)


class TestPartialCredit:
    s = PartialCredit()

    @pytest.mark.parametrize(
        "selected,expected",
        [
            ([1, 2], D(4)),  # hammasi to'g'ri
            ([1], D(2)),  # yarmi
            ([1, 3], D(0)),  # 1/2 - 1/2
            ([1, 2, 3], D(2)),  # 1 - 1/2
            ([3, 4], D(0)),  # manfiy emas
            ([], D(0)),
        ],
    )
    def test_multiple(self, selected, expected):
        assert self.s.score(MULTI, selected) == expected

    def test_single_behaves_like_all_or_nothing(self):
        assert self.s.score(SINGLE, [1]) == D(2)
        assert self.s.score(SINGLE, [2]) == D(0)

    def test_all_choices_correct_and_extra_wrong(self):
        q = QuestionData("multiple", D(1), frozenset({1, 2}), frozenset({1, 2}))
        assert self.s.score(q, [1]) == D("0.50")

    def test_no_correct_choices(self):
        q = QuestionData("multiple", D(1), frozenset(), frozenset({1, 2}))
        assert self.s.score(q, [1]) == D(0)


class TestNegativeMarking:
    def test_default_penalty_from_settings(self):
        s = NegativeMarking()
        assert s.score(SINGLE, [1]) == D(2)
        assert s.score(SINGLE, [2]) == D("-0.50")
        assert s.score(SINGLE, []) == D(0)

    def test_custom_penalty_and_short(self, settings):
        settings.QUIZKIT = {"NEGATIVE_MARKING_PENALTY": 0.5}
        s = NegativeMarking()
        assert s.score(MULTI, [1]) == D("-2.00")
        assert s.score(SHORT, text_answer="Samarqand") == D("-0.50")
        assert s.score(SHORT, text_answer="  ") == D(0)


class TestShortAnswer:
    @pytest.mark.parametrize("answer", ["Toshkent", "  toshkent ", "TASHKENT"])
    def test_accepted(self, answer):
        assert AllOrNothing().score(SHORT, text_answer=answer) == D(1)

    def test_wrong(self):
        assert PartialCredit().score(SHORT, text_answer="Buxoro") == D(0)

    def test_normalize(self):
        assert normalize_text("  Ko'p   bo'shliq ") == "ko'p bo'shliq"


class TestRegistry:
    def test_get_scoring(self):
        assert isinstance(get_scoring("partial"), PartialCredit)
        with pytest.raises(ValueError):
            get_scoring("nope")

    def test_choices_contain_builtin(self):
        names = [n for n, _ in scoring_choices()]
        assert {"all_or_nothing", "partial", "negative"} <= set(names)

    def test_register_new_strategy(self):
        @register_scoring
        class Half(ScoringStrategy):
            name = "half_test"
            label = "Yarim"

            def score_choices(self, *, correct, selected, total, points):
                return points / 2

        assert get_scoring("half_test").score(SINGLE, [2]) == D(1)

    def test_register_requires_name(self):
        with pytest.raises(ValueError):

            @register_scoring
            class NoName(ScoringStrategy):
                def score_choices(self, **kw):
                    return D(0)
