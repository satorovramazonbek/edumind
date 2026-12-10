from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from quizkit.models import Choice, Difficulty, Question, QuestionType, Quiz
from quizkit.services import set_manual_questions

QUESTIONS = [
    (
        "Qizil svetoforda nima qilish kerak?",
        QuestionType.SINGLE,
        [("To'xtash", True), ("Tezlikni oshirish", False), ("Signal berish", False)],
    ),
    (
        "Aholi punktida ruxsat etilgan eng yuqori tezlik (km/soat)?",
        QuestionType.SHORT,
        [("70", True)],
    ),
    (
        "Xavfsizlik kamari faqat oldingi o'rindiqda majburiy.",
        QuestionType.TRUE_FALSE,
        [("To'g'ri", False), ("Noto'g'ri", True)],
    ),
    (
        "Qaysilar ogohlantiruvchi belgilar?",
        QuestionType.MULTIPLE,
        [("Uchburchak", True), ("Qizil hoshiyali uchburchak", True), ("Ko'k doira", False)],
    ),
]


class Command(BaseCommand):
    help = "Demo admin, savollar va test yaratadi"

    def handle(self, *args, **options):
        User = get_user_model()
        admin, created = User.objects.get_or_create(
            username="admin", defaults={"is_staff": True, "is_superuser": True}
        )
        if created:
            admin.set_password("admin12345")
            admin.save()
        if Quiz.objects.exists():
            self.stdout.write("Demo ma'lumotlar allaqachon bor.")
            return
        ids = []
        for text, qtype, choices in QUESTIONS:
            q = Question.objects.create(
                owner=admin, type=qtype, text=text, difficulty=Difficulty.EASY
            )
            Choice.objects.bulk_create(
                Choice(question=q, text=t, is_correct=ok, order=i)
                for i, (t, ok) in enumerate(choices)
            )
            ids.append(q.pk)
        quiz = Quiz.objects.create(
            owner=admin, title="Yo'l harakati qoidalari", is_published=True, time_limit_min=20
        )
        set_manual_questions(quiz, ids)
        self.stdout.write(
            self.style.SUCCESS("Tayyor: admin / admin12345, /quiz/ sahifasini oching")
        )
