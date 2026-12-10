from pathlib import Path

import pytest

from edumind_io import ChoiceDTO, Difficulty, QuestionDTO, QuestionType

DATA = Path(__file__).parent / "data"


@pytest.fixture
def data_dir() -> Path:
    return DATA


@pytest.fixture
def questions() -> list[QuestionDTO]:
    """Har bir savol turidan bittadan."""
    return [
        QuestionDTO(
            text="O'zbekiston poytaxti?",
            choices=[ChoiceDTO("Samarqand"), ChoiceDTO("Toshkent", True), ChoiceDTO("Buxoro")],
            topic="Geografiya",
            difficulty=Difficulty.EASY,
            explanation="1930 yildan beri",
        ),
        QuestionDTO(
            text="Qaysilari juft son?",
            type=QuestionType.MULTIPLE,
            choices=[ChoiceDTO("2", True), ChoiceDTO("3"), ChoiceDTO("4", True)],
            topic="Matematika",
            points=2,
        ),
        QuestionDTO(
            text="Yer Quyosh atrofida aylanadi",
            type=QuestionType.TRUE_FALSE,
            choices=[ChoiceDTO("To'g'ri", True), ChoiceDTO("Noto'g'ri")],
            difficulty=Difficulty.HARD,
        ),
        QuestionDTO(
            text="2 + 2 * 2 = ?",
            type=QuestionType.SHORT,
            answers=["6", "olti"],
            points=1.5,
        ),
    ]
