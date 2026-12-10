"""Moodle Aiken formati adapteri.

Aiken faqat bir javobli savollarni saqlaydi::

    O'zbekiston poytaxti qaysi shahar?
    A. Samarqand
    B. Toshkent
    C. Buxoro
    ANSWER: B

Savollar bo'sh qator bilan ajratiladi. Mavzu, qiyinlik va izoh formatda yo'q, shuning uchun
eksportda ular tushib qoladi. Variant harfidan keyin ``.`` yoki ``)`` qo'yiladi.
"""

from __future__ import annotations

import re
import string
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

from edumind_io.formats.base import (
    FormatAdapter,
    Source,
    Target,
    decode_text,
    read_bytes,
    write_bytes,
)
from edumind_io.registry import register
from edumind_io.schema import ChoiceDTO, QuestionDTO, QuestionType
from edumind_io.validation import RawRow

_OPTION = re.compile(r"^([A-Z])\s*[.)]\s+(.*\S)\s*$")
_ANSWER = re.compile(r"^ANSWER\s*:\s*(.*?)\s*$", re.IGNORECASE)
LETTERS = string.ascii_uppercase


@dataclass
class _Block:
    line: int
    text: list[str] = field(default_factory=list)
    options: list[tuple[str, str]] = field(default_factory=list)
    error: str | None = None


@register
class AikenFormat(FormatAdapter):
    name = "aiken"
    label = "Aiken (Moodle)"
    extensions = ("txt", "aiken")

    def read_rows(self, source: Source) -> Iterator[RawRow]:
        lines = decode_text(read_bytes(source)).splitlines()
        block: _Block | None = None

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue

            answer = _ANSWER.match(line)
            if answer:
                if block is None:
                    yield line_no, "ANSWER qatoridan oldin savol yo'q"
                else:
                    yield block.line, self._finish(block, answer.group(1))
                block = None
                continue

            option = _OPTION.match(line)
            if option and block is not None:
                letter, text = option.groups()
                expected = LETTERS[len(block.options)]
                if letter != expected and block.error is None:
                    block.error = f"Variant harfi {expected!r} bo'lishi kerak edi, {letter!r} keldi"
                block.options.append((letter, text))
                continue

            if block is not None and block.options:
                # Variantlardan keyin yana matn: oldingi savolda ANSWER qatori yo'q edi
                yield block.line, "ANSWER qatori topilmadi"
                block = None
            if block is None:
                block = _Block(line=line_no)
            block.text.append(line)

        if block is not None:
            yield block.line, "ANSWER qatori topilmadi"

    @staticmethod
    def _finish(block: _Block, answer: str) -> QuestionDTO | str:
        letter = answer.strip().upper()
        letters = [opt[0] for opt in block.options]
        if block.error:
            return block.error
        if not block.options:
            return "Savolda javob variantlari yo'q"
        if len(letter) != 1 or letter not in letters:
            return f"ANSWER qiymati variantlar orasida yo'q: {answer!r}"
        return QuestionDTO(
            text=" ".join(block.text),
            type=QuestionType.SINGLE,
            choices=[ChoiceDTO(text, opt == letter) for opt, text in block.options],
        )

    def supports(self, question: QuestionDTO) -> bool:
        return (
            question.type in (QuestionType.SINGLE, QuestionType.TRUE_FALSE)
            and len(question.correct_choices) == 1
            and 2 <= len(question.choices) <= len(LETTERS)
        )

    def write(self, questions: Iterable[QuestionDTO], target: Target) -> int:
        blocks: list[str] = []
        for q in questions:
            if not self.supports(q):
                continue
            lines = [" ".join(q.text.split())]
            answer = ""
            for letter, choice in zip(LETTERS, q.choices, strict=False):
                lines.append(f"{letter}. {' '.join(choice.text.split())}")
                if choice.is_correct:
                    answer = letter
            lines.append(f"ANSWER: {answer}")
            blocks.append("\n".join(lines))
        content = "\n\n".join(blocks) + ("\n" if blocks else "")
        write_bytes(target, content.encode("utf-8"))
        return len(blocks)
