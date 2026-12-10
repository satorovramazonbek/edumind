from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import Role, User
from apps.courses.models import Course
from quizkit.models import Choice, Difficulty, Question, QuestionType, Quiz, QuizRule
from quizkit.services import set_manual_questions

DEMO_PASSWORD = "demo12345"

USERS = [
    ("admin@edumind.uz", "Administrator", Role.ADMIN),
    ("teacher@edumind.uz", "Aziza Karimova", Role.TEACHER),
    ("student1@edumind.uz", "Bobur Aliyev", Role.STUDENT),
    ("student2@edumind.uz", "Dilnoza Rahimova", Role.STUDENT),
]

COURSE = {
    "title": "Python dasturlash asoslari",
    "description": "O'zgaruvchilar, shartlar, sikllar va funksiyalar.",
    "topics": ["O'zgaruvchilar va turlar", "Shart operatorlari", "Sikllar", "Funksiyalar"],
}


# (mavzu indeksi, turi, qiyinlik, matn, [(variant, to'g'rimi)], izoh)
QUESTIONS = [
    (
        0,
        QuestionType.SINGLE,
        Difficulty.EASY,
        "type(3.0) natijasi qanday?",
        [("<class 'float'>", True), ("<class 'int'>", False), ("<class 'str'>", False)],
        "3.0 — o'nli kasr, ya'ni float.",
    ),
    (
        0,
        QuestionType.TRUE_FALSE,
        Difficulty.EASY,
        "Python'da o'zgaruvchi turini e'lon qilish shart.",
        [("To'g'ri", False), ("Noto'g'ri", True)],
        "Python — dinamik turlangan til.",
    ),
    (
        0,
        QuestionType.SHORT,
        Difficulty.MEDIUM,
        "len('salom') natijasi nechaga teng?",
        [("5", True)],
        "",
    ),
    (
        1,
        QuestionType.SINGLE,
        Difficulty.EASY,
        "Shart operatori qaysi kalit so'z bilan boshlanadi?",
        [("if", True), ("for", False), ("def", False)],
        "",
    ),
    (
        1,
        QuestionType.MULTIPLE,
        Difficulty.MEDIUM,
        "Qaysilar taqqoslash operatorlari?",
        [("==", True), ("!=", True), ("=", False), ("+=", False)],
        "= — qiymat berish operatori.",
    ),
    (
        2,
        QuestionType.SINGLE,
        Difficulty.EASY,
        "range(3) qaysi sonlarni beradi?",
        [("0, 1, 2", True), ("1, 2, 3", False), ("0, 1, 2, 3", False)],
        "",
    ),
    (
        2,
        QuestionType.SINGLE,
        Difficulty.HARD,
        "Siklni to'liq to'xtatuvchi kalit so'z?",
        [("break", True), ("continue", False), ("pass", False)],
        "",
    ),
    (
        3,
        QuestionType.SHORT,
        Difficulty.EASY,
        "Funksiya qaysi kalit so'z bilan e'lon qilinadi?",
        [("def", True)],
        "",
    ),
]


class Command(BaseCommand):
    help = "Demo foydalanuvchilar va kurs yaratadi (parol: demo12345)"

    @transaction.atomic
    def handle(self, *args, **options):
        users = {}
        for email, name, role in USERS:
            user, created = User.objects.get_or_create(
                email=email,
                defaults={
                    "full_name": name,
                    "role": role,
                    "is_staff": role == Role.ADMIN,
                    "is_superuser": role == Role.ADMIN,
                },
            )
            if created:
                user.set_password(DEMO_PASSWORD)
                user.save()
            users[role] = users.get(role, []) + [user]
            self.stdout.write(f"{'+' if created else '='} {email} ({role.label})")

        teacher = users[Role.TEACHER][0]
        course, created = Course.objects.get_or_create(
            title=COURSE["title"],
            owner=teacher,
            defaults={"description": COURSE["description"]},
        )
        for title in COURSE["topics"]:
            course.topics.get_or_create(title=title)
        course.students.add(*users[Role.STUDENT])
        self._seed_quizzes(course, teacher)

        self.stdout.write(
            self.style.SUCCESS(
                f"Tayyor. Kurs: “{course.title}”, taklif kodi: {course.invite_code}. "
                f"Barcha demo parollar: {DEMO_PASSWORD}"
            )
        )

    def _seed_quizzes(self, course, teacher):
        if Question.objects.for_context(course).exists():
            return
        topics = list(course.topics.order_by("order"))
        ids = []
        for topic_idx, qtype, level, text, choices, explanation in QUESTIONS:
            q = Question(
                owner=teacher, type=qtype, difficulty=level, text=text, explanation=explanation
            )
            q.context = course
            q.topic = topics[topic_idx]
            q.save()
            Choice.objects.bulk_create(
                Choice(question=q, text=t, is_correct=ok, order=i)
                for i, (t, ok) in enumerate(choices)
            )
            ids.append(q.pk)

        manual = Quiz(owner=teacher, title="1-oraliq nazorat", time_limit_min=15, is_published=True)
        manual.context = course
        manual.save()
        set_manual_questions(manual, ids[:5])

        rnd = Quiz(
            owner=teacher,
            title="Tasodifiy mashq testi",
            selection_mode=Quiz.Selection.RANDOM,
            scoring="partial",
            max_attempts=0,
        )
        rnd.context = course
        rnd.save()
        for topic, count in ((topics[0], 2), (topics[2], 1)):
            rule = QuizRule(quiz=rnd, count=count)
            rule.topic = topic
            rule.save()
        self.stdout.write(f"+ {len(ids)} ta savol, 2 ta test")
