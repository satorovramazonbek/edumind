from edumind_io import ChoiceDTO, Difficulty, QuestionDTO, QuestionType, __version__


def test_version():
    assert __version__ == "0.2.0"


def test_question_defaults():
    q = QuestionDTO(text="2 + 2 = ?")
    assert q.type is QuestionType.SINGLE
    assert q.difficulty is Difficulty.MEDIUM
    assert q.choices == []
    assert q.points == 1.0


def test_correct_choices():
    q = QuestionDTO(
        text="Juft sonlar?",
        type=QuestionType.MULTIPLE,
        choices=[ChoiceDTO("2", True), ChoiceDTO("3"), ChoiceDTO("4", True)],
    )
    assert [c.text for c in q.correct_choices] == ["2", "4"]


def test_enums_are_strings():
    assert QuestionType("short") is QuestionType.SHORT
    assert Difficulty.HARD == "hard"
