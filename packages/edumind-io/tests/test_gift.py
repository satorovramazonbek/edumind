import io

import pytest

from edumind_io import ChoiceDTO, QuestionDTO, QuestionType, convert, detect_format, get_format
from edumind_io.formats import AikenFormat, GiftFormat

gift = get_format("gift")


def parse_text(text: str):
    return gift.parse(io.BytesIO(text.encode("utf-8")))


def one(text: str) -> QuestionDTO:
    result = parse_text(text)
    assert not result.errors, result.errors
    (question,) = result.questions
    return question


def error(text: str) -> str:
    result = parse_text(text)
    assert not result.entries
    return result.errors[0].message


def round_trip(*questions: QuestionDTO) -> list[QuestionDTO]:
    buffer = io.BytesIO()
    assert gift.write(questions, buffer) == len(questions)
    return gift.read(buffer)


def choices(question):
    return [(c.text, c.is_correct) for c in question.choices]


def test_sample_file(data_dir):
    result = gift.parse(data_dir / "questions.gift")
    assert not result.errors
    single, multiple, true_false, short, missing_word = result.questions
    assert [e.row for e in result.entries] == [5, 13, 17, 20, 22]

    assert single.text == "O'zbekiston poytaxti qaysi shahar?"
    assert single.type is QuestionType.SINGLE
    assert choices(single) == [("Samarqand", False), ("Toshkent", True), ("Buxoro", False)]
    assert single.topic == "Geografiya" and single.explanation == "1930 yildan beri"

    assert multiple.type is QuestionType.MULTIPLE and multiple.topic == "Matematika"
    assert choices(multiple) == [("2", True), ("3", False), ("4", True)]
    assert true_false.type is QuestionType.TRUE_FALSE
    assert choices(true_false) == [("To'g'ri", False), ("Noto'g'ri", True)]
    assert short.type is QuestionType.SHORT and short.answers == ["6", "olti"]
    assert missing_word.text == "Python'da funksiya _____ kalit so'zi bilan e'lon qilinadi."


def test_broken_sample_file(data_dir):
    result = gift.parse(data_dir / "broken.gift")
    assert [e.question.text for e in result.entries] == ["To'g'ri savol"]
    assert [(e.row, e.message) for e in result.errors] == [
        (2, "Javoblar { } qavs ichida berilmagan"),
        (4, "Javoblar qavsi { } to'liq emas"),
        (6, "Esse savol qo'llanmaydi (javoblar qavsi bo'sh)"),
        (8, "Raqamli savol ({#...}) qo'llanmaydi"),
        (10, "Moslashtirish savoli (=a -> b) qo'llanmaydi"),
        (12, "Aynan bitta to'g'ri javob bo'lishi kerak (hozir 2 ta)"),
        (14, "Kamida bitta to'g'ri javob belgilanishi kerak"),
    ]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("Savol {=a ~b} va {=c ~d}", "bitta { } qavs"),
        ("Savol } {", "to'liq emas"),
        ("Savol {balki}", "tushunib bo'lmadi: {balki}"),
        ("Savol {a ~b =c}", "boshlanishi kerak"),
        ("Savol {=%50%a =b}", "qisman ball"),
        ('[html]<p>Rasm <img src="x.png"></p> {T}', "Rasm yoki media"),
    ],
)
def test_errors(text, message):
    assert message in error(text)


@pytest.mark.parametrize(
    ("value", "expected"), [("T", True), ("true", True), ("F", False), ("FALSE", False)]
)
def test_true_false_values(value, expected):
    q = one(f"Savol {{{value}}}")
    assert choices(q) == [("To'g'ri", expected), ("Noto'g'ri", not expected)]


def test_escaped_characters():
    q = one(r"::Sarlavha:: x \= \{1\: 2\} \~ \# \\n \n yangi qator {=a\=b ~c\~d}")
    assert q.text == "x = {1: 2} ~ # \\n \n yangi qator"
    assert choices(q) == [("a=b", True), ("c~d", False)]


def test_feedback_of_correct_answer_becomes_explanation():
    assert one("S {=a#to'g'ri izoh ~b#xato izoh}").explanation == "to'g'ri izoh"
    assert one("S {T#xato izoh#to'g'ri izoh}").explanation == "to'g'ri izoh"
    assert one("S {=a#izoh ~b ####umumiy}").explanation == "umumiy"


def test_html_text_is_cleaned_and_format_is_inherited():
    q = one(r"[html]<p>Bu <b>nima</b>?</p><p>a &lt; b</p> {=<p>ha</p> ~[plain]<b>}")
    assert q.text == "Bu nima?\na < b"
    assert choices(q) == [("ha", True), ("<b>", False)]


def test_angle_brackets_are_kept_in_plain_text():
    assert choices(one("type(3.0)? {=<class 'float'> ~<class 'int'>}"))[0][0] == "<class 'float'>"


def test_title_is_used_when_text_is_empty():
    assert one("::Yer yumaloq:: {T}").text == "Yer yumaloq"


@pytest.mark.parametrize(
    ("category", "topic"),
    [
        ("Algebra", "Algebra"),
        ("$course$/top/Default for Kurs/Algebra", "Algebra"),
        ("$course$/top", ""),
        ("Fan/Kirish//Chiqish", "Kirish/Chiqish"),
    ],
)
def test_category_is_topic(category, topic):
    assert one(f"$CATEGORY: {category}\n\nSavol {{T}}").topic == topic


def test_all_types_round_trip(questions):
    back = round_trip(*questions)
    for before, after in zip(questions, back, strict=True):
        assert (after.text, after.type, after.topic) == (before.text, before.type, before.topic)
        assert choices(after) == choices(before)
        assert (after.answers, after.explanation) == (before.answers, before.explanation)


@pytest.mark.parametrize(
    "text",
    [
        "// izoh emas",
        "$CATEGORY: mavzu emas",
        "::sarlavha:: emas",
        "[html] tegi nima?",
        "Natija: {'a': 1} = ~x # izoh",
        'print("a\\nb") nima chiqaradi?\n\n// ikkinchi qator',
        "C:\\new\\table",
    ],
)
def test_tricky_text_round_trip(text):
    question = QuestionDTO(
        text=text,
        choices=[ChoiceDTO(text, True), ChoiceDTO("%50% chegirma"), ChoiceDTO("a -> b")],
        explanation=text,
        topic="A/B",
    )
    (back,) = round_trip(question)
    assert (back.text, back.explanation, back.topic) == (text, text, "A/B")
    assert choices(back) == choices(question)


def test_three_correct_choices_and_custom_true_false_labels():
    multiple = QuestionDTO(
        text="Uchta to'g'ri",
        type=QuestionType.MULTIPLE,
        choices=[ChoiceDTO(c, c != "d") for c in "abcd"],
    )
    custom = QuestionDTO(
        text="Suv 0 °C da",
        type=QuestionType.TRUE_FALSE,
        choices=[ChoiceDTO("muzlaydi", True), ChoiceDTO("qaynaydi")],
    )
    buffer = io.BytesIO()
    gift.write([multiple], buffer)
    assert "~%33.33333%a" in buffer.getvalue().decode()
    back = round_trip(multiple, custom)
    assert choices(back[0]) == choices(multiple)
    # Boshqa matnli variantlar TRUE/FALSE ga sig'maydi, matni saqlanishi uchun bir javobli bo'ladi
    assert back[1].type is QuestionType.SINGLE and choices(back[1]) == choices(custom)


def test_topic_is_reset_for_questions_without_topic():
    def tf(topic):
        return QuestionDTO(
            text=f"savol {topic}",
            type=QuestionType.TRUE_FALSE,
            choices=[ChoiceDTO("Ha", True), ChoiceDTO("Yo'q")],
            topic=topic,
        )

    assert [q.topic for q in round_trip(tf(""), tf("A"), tf("A"), tf(""))] == ["", "A", "A", ""]


def test_short_answer_with_arrow_is_skipped():
    q = QuestionDTO(text="Annotatsiya?", type=QuestionType.SHORT, answers=["-> int"])
    assert gift.write([q], io.BytesIO()) == 0


def test_short_answer_that_looks_like_weight():
    q = QuestionDTO(text="Chegirma?", type=QuestionType.SHORT, answers=["%50%"])
    assert round_trip(q)[0].answers == ["%50%"]


def test_detect_format_by_content(data_dir):
    data = (data_dir / "questions.gift").read_bytes()
    assert isinstance(detect_format("moodle.txt", io.BytesIO(data)), GiftFormat)
    assert isinstance(detect_format(data_dir / "questions.txt"), AikenFormat)
    aiken = b"Lug'at {} qanday tur?\nA. dict\nB. set\nANSWER: A\n"
    assert isinstance(detect_format("a.txt", io.BytesIO(aiken)), AikenFormat)
    assert detect_format("a.csv", io.BytesIO(b"text\n{T}")).name == "csv"


def test_convert_txt_gift_to_xlsx(data_dir, tmp_path):
    src = tmp_path / "moodle.txt"
    src.write_bytes((data_dir / "questions.gift").read_bytes())
    report = convert(src, tmp_path / "q.xlsx")
    assert (report.read, report.written, report.errors) == (5, 5, [])
