"""Moodle GIFT formati adapteri.

To'rt savol turining hammasini saqlaydi::

    $CATEGORY: Geografiya

    // izoh qatori
    ::Sarlavha:: O'zbekiston poytaxti? {=Toshkent ~Samarqand #### 1930 yildan beri}

    Qaysilari juft son? {~%50%2 ~%-100%3 ~%50%4}

    Yer Quyosh atrofida aylanadi {TRUE}

    2 + 2 * 2 = ? {=6 =olti}

Savollar bo'sh qator bilan ajratiladi. ``$CATEGORY`` — mavzu, ``####`` — izoh. Qiyinlik va ball
formatda yo'q, eksportda ular tushib qoladi. Esse, raqamli, moslashtirish va rasmli savollar
qo'llanmaydi: ular xato qator sifatida qaytadi.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from html.parser import HTMLParser

from edumind_io.formats.base import (
    FormatAdapter,
    Source,
    Target,
    decode_text,
    read_bytes,
    write_bytes,
)
from edumind_io.formats.tabular import TRUE_FALSE_LABELS
from edumind_io.registry import register
from edumind_io.schema import ChoiceDTO, QuestionDTO, QuestionType
from edumind_io.validation import RawRow, coerce_bool

# Maxsus belgilar "\" bilan yoziladi ("\=" — oddiy tenglik belgisi). O'qishda ular avval vaqtincha
# (Unicode'ning shaxsiy sohasidagi) belgilarga almashtiriladi, shunda tuzilmani ajratish oson.
_SPECIAL = "~=#{}:\\"
_HIDDEN = {char: chr(0xE000 + i) for i, char in enumerate(_SPECIAL + "n")}
_REVEAL = str.maketrans({hidden: "\n" if char == "n" else char for char, hidden in _HIDDEN.items()})
_ESCAPED = re.compile(r"\\([~=#{}:\\n])")

_CATEGORY = re.compile(r"^\$CATEGORY:\s*(.*)$")
_TITLE = re.compile(r"^::(.*?)::\s*", re.DOTALL)
_MARKER = re.compile(r"^\s*\[(html|markdown|moodle|plain)\]\s*")
_WEIGHT = re.compile(r"^%(-?\d+(?:[.,]\d+)?)%")
_BLANK = "_____"  # qavsdan keyin matn bo'lsa, tushib qolgan so'z o'rni (Moodle'dagi kabi)

_TRUE = {"T", "TRUE"}
_FALSE = {"F", "FALSE"}


class _TextExtractor(HTMLParser):
    _BREAKS = {"br", "p", "div", "li", "tr"}
    _MEDIA = {"img", "audio", "video", "object", "iframe"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in self._MEDIA:
            raise ValueError("Rasm yoki media qo'shilgan savol qo'llanmaydi")
        if tag in self._BREAKS:
            self.parts.append("\n")

    def handle_data(self, data):
        self.parts.append(data)


def _html_to_text(html: str) -> str:
    parser = _TextExtractor()
    parser.feed(html)
    parser.close()
    lines = (" ".join(line.split()) for line in "".join(parser.parts).splitlines())
    return "\n".join(line for line in lines if line)


def _split_marker(raw: str, default: str = "moodle") -> tuple[str, str]:
    """``[html]`` kabi format belgisini matndan ajratadi."""
    match = _MARKER.match(raw)
    return (match.group(1), raw[match.end() :]) if match else (default, raw)


def _decode(raw: str, default: str = "moodle") -> str:
    marker, raw = _split_marker(raw.strip(), default)
    text = raw.translate(_REVEAL)
    return _html_to_text(text) if marker == "html" else text.strip()


def _encode(text: str) -> str:
    text = "\n".join(line.rstrip() for line in text.strip().splitlines())
    prefix = "[moodle]" if _MARKER.match(text) else ""
    escaped = "".join(f"\\{char}" if char in _SPECIAL else char for char in text)
    return prefix + escaped.replace("\n", "\\n")


@dataclass
class _Block:
    line: int
    lines: list[str] = field(default_factory=list)


@dataclass
class _Option:
    is_right: bool  # "=" bilan boshlangan
    text: str
    weight: float | None
    feedback: str


def _split_blocks(text: str) -> Iterator[_Block | str]:
    """Savol bloklari va ular orasidagi mavzular (``str``) — fayldagi tartibda."""
    block: _Block | None = None
    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if line.startswith("//"):
            continue
        category = _CATEGORY.match(line)
        if block is not None and (not line or category):
            yield block
            block = None
        if category:
            yield _topic_from_category(category.group(1))
        elif line:
            block = block or _Block(line_no)
            block.lines.append(line)
    if block is not None:
        yield block


def _topic_from_category(path: str) -> str:
    """Kategoriya yo'lining oxirgi qismi: ``$course$/top/Algebra`` -> ``Algebra``."""
    # Nom ichidagi "/" Moodle'da "//" deb yoziladi
    parts = [p.replace("\0", "/").strip() for p in path.replace("//", "\0").split("/")]
    if parts and re.fullmatch(r"\$.*\$", parts[0]):
        parts = parts[1:]
        if parts and parts[0] == "top":
            parts = parts[1:]
    return parts[-1] if parts else ""


def _category_from_topic(topic: str) -> str:
    return " ".join(topic.split()).replace("/", "//") or "$course$/top"


def _parse_options(body: str, marker: str) -> list[_Option]:
    body = re.sub(r"~\s*=", "=", body).strip()
    if body[0] not in "~=":
        raise ValueError("Javoblar '=' yoki '~' belgisi bilan boshlanishi kerak")
    options = []
    for part in re.findall(r"[~=][^~=]*", body):
        text, _, feedback = part[1:].strip().partition("#")
        weight = _WEIGHT.match(text)
        options.append(
            _Option(
                is_right=part[0] == "=",
                text=_decode(text[weight.end() :] if weight else text, marker),
                weight=float(weight.group(1).replace(",", ".")) if weight else None,
                feedback=_decode(feedback, marker),
            )
        )
    return options


def _fill_answers(question: QuestionDTO, body: str, marker: str) -> None:
    """Qavs ichidagi javoblardan savol turi va variantlarini aniqlaydi (Moodle tartibida)."""
    if not body:
        raise ValueError("Esse savol qo'llanmaydi (javoblar qavsi bo'sh)")
    if body.startswith("#"):
        raise ValueError("Raqamli savol ({#...}) qo'llanmaydi")

    if "~" in body:
        options = _parse_options(body, marker)
        has_right = any(o.is_right for o in options)
        question.type = QuestionType.SINGLE if has_right else QuestionType.MULTIPLE
        question.choices = [
            ChoiceDTO(o.text, o.is_right if has_right else (o.weight or 0) > 0) for o in options
        ]
        correct = [o for o, c in zip(options, question.choices, strict=True) if c.is_correct]
    elif "=" in body:
        if "->" in body:
            raise ValueError("Moslashtirish savoli (=a -> b) qo'llanmaydi")
        correct = _parse_options(body, marker)
        if any(o.weight not in (None, 100) for o in correct):
            raise ValueError("Qisqa javobda qisman ball (%50%) qo'llanmaydi")
        question.type = QuestionType.SHORT
        question.answers = [o.text for o in correct]
    else:
        # {T#noto'g'ri javob izohi#to'g'ri javob izohi}
        value, *feedback = body.split("#")
        value = value.strip().upper()
        if value not in _TRUE | _FALSE:
            raise ValueError(f"Javoblarni tushunib bo'lmadi: {{{_decode(body)}}}")
        question.type = QuestionType.TRUE_FALSE
        question.choices = [
            ChoiceDTO(TRUE_FALSE_LABELS[0], value in _TRUE),
            ChoiceDTO(TRUE_FALSE_LABELS[1], value in _FALSE),
        ]
        correct = [_Option(True, value, None, _decode(feedback[1], marker))] if feedback[1:] else []

    if not question.explanation:
        question.explanation = "\n".join(o.feedback for o in correct if o.feedback)


def _parse_question(raw: str, topic: str) -> QuestionDTO:
    text = _ESCAPED.sub(lambda m: _HIDDEN[m.group(1)], raw)
    title = _TITLE.match(text)
    if title:
        text = text[title.end() :]
    marker, _ = _split_marker(text)  # javoblar savol matnining formatini meros oladi

    start, end = text.find("{"), text.rfind("}")
    if start == -1 and end == -1:
        raise ValueError("Javoblar { } qavs ichida berilmagan")
    if start == -1 or end < start:
        raise ValueError("Javoblar qavsi { } to'liq emas")
    body = text[start + 1 : end]
    if "{" in body or "}" in body:
        raise ValueError("Savolda bitta { } qavs bo'lishi kerak")

    stem, rest = text[:start].strip(), text[end + 1 :].strip()
    if rest:
        stem = f"{stem} {_BLANK} {rest}".strip()
    answers, _, explanation = body.partition("####")
    question = QuestionDTO(
        text=_decode(stem, marker) or (_decode(title.group(1)) if title else ""),
        topic=topic,
        explanation=_decode(explanation, marker),
    )
    _fill_answers(question, answers.strip(), marker)
    return question


def _true_false_value(question: QuestionDTO) -> bool | None:
    """Variantlari ``To'g'ri`` / ``Noto'g'ri`` (yoki ha / yo'q) bo'lsa — to'g'ri javob qiymati."""
    try:
        values = [(coerce_bool(c.text), c.is_correct) for c in question.choices]
    except ValueError:
        return None
    if {v for v, _ in values} != {True, False} or len(values) != 2:
        return None
    return next((v for v, is_correct in values if is_correct), None)


def _format_option(sign: str, text: str) -> str:
    encoded = _encode(text)
    if _WEIGHT.match(encoded):  # "%50% chegirma" matni ulush deb o'qilmasin
        sign += "%100%" if sign == "=" else "%0%"
    return sign + encoded


def _format_answers(question: QuestionDTO) -> list[str]:
    if question.type is QuestionType.SHORT:
        return [_format_option("=", a) for a in question.answers if a.strip()]
    if question.type is QuestionType.TRUE_FALSE:
        value = _true_false_value(question)
        if value is not None:
            return ["TRUE" if value else "FALSE"]
    if question.type is QuestionType.MULTIPLE:
        # Moodle'da hammasini belgilab ball olib bo'lmasligi uchun noto'g'ri variant — minus 100%
        share = f"{100 / len(question.correct_choices):.5f}".rstrip("0").rstrip(".")
        return [
            f"~%{share if c.is_correct else '-100'}%{_encode(c.text)}" for c in question.choices
        ]
    return [_format_option("=" if c.is_correct else "~", c.text) for c in question.choices]


def _format_question(question: QuestionDTO) -> str:
    text = _encode(question.text)
    if text.startswith(("//", "$CATEGORY")):
        text = f"::Savol:: {text}"  # aks holda izoh yoki mavzu qatori deb o'qiladi
    lines = [f"{text} {{", *(f"\t{answer}" for answer in _format_answers(question))]
    if question.explanation.strip():
        lines.append(f"\t####{_encode(question.explanation)}")
    return "\n".join([*lines, "}"])


@register
class GiftFormat(FormatAdapter):
    name = "gift"
    label = "GIFT (Moodle)"
    extensions = ("gift",)

    @classmethod
    def sniff(cls, data: bytes) -> bool:
        """Moodle GIFT'ni ``.txt`` qilib eksport qiladi, Aiken'dan mazmuni bo'yicha ajratiladi."""
        text = decode_text(data)
        if re.search(r"^[ \t]*ANSWER[ \t]*:", text, re.MULTILINE | re.IGNORECASE):
            return False
        return bool(re.search(r"(?<!\\)\{[^{}]*(?:\\[{}][^{}]*)*\}", text))

    def read_rows(self, source: Source) -> Iterator[RawRow]:
        topic = ""
        for item in _split_blocks(decode_text(read_bytes(source))):
            if isinstance(item, str):
                topic = item
                continue
            try:
                yield item.line, _parse_question("\n".join(item.lines), topic)
            except ValueError as exc:
                yield item.line, str(exc)

    def supports(self, question: QuestionDTO) -> bool:
        if question.type is QuestionType.SHORT:
            # "->" bo'lgan qisqa javobni GIFT moslashtirish savoli deb o'qiydi
            return any(a.strip() for a in question.answers) and not any(
                "->" in a for a in question.answers
            )
        return bool(question.correct_choices)

    def write(self, questions: Iterable[QuestionDTO], target: Target) -> int:
        blocks: list[str] = []
        topic, written = "", 0
        for q in questions:
            if not self.supports(q):
                continue
            if q.topic.strip() != topic:
                topic = q.topic.strip()
                blocks.append(f"$CATEGORY: {_category_from_topic(topic)}")
            blocks.append(_format_question(q))
            written += 1
        content = "\n\n".join(blocks) + ("\n" if blocks else "")
        write_bytes(target, content.encode("utf-8"))
        return written
