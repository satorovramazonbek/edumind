from django.core.management.base import BaseCommand

from apps.assessment.services import close_expired_attempts


class Command(BaseCommand):
    help = "Vaqti tugagan urinishlarni saqlangan javoblar bilan avtomatik topshiradi."

    def handle(self, *args, **options):
        closed = close_expired_attempts()
        self.stdout.write(self.style.SUCCESS(f"Yakunlangan urinishlar: {closed}"))
