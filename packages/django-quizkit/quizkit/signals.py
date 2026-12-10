"""quizkit signallari (Observer pattern).

Loyiha bildirishnoma yuborish kabi ishlarni shu signallarga ulaydi; quizkit esa
bildirishnoma tizimi haqida hech narsa bilmaydi.
"""

from django.dispatch import Signal

#: Test e'lon qilinganda. Argumentlar: ``quiz``.
quiz_published = Signal()

#: Urinish baholanganda (natija chiqqanda). Argumentlar: ``attempt``.
attempt_graded = Signal()
