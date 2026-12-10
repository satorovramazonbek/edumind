from django.apps import AppConfig


class QuizkitConfig(AppConfig):
    name = "quizkit"
    verbose_name = "QuizKit"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from quizkit.signals import connect_topic_signals

        connect_topic_signals()
