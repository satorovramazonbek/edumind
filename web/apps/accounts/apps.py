from django.apps import AppConfig
from django.db.models.signals import post_migrate


class AccountsConfig(AppConfig):
    name = "apps.accounts"
    label = "accounts"
    verbose_name = "Foydalanuvchilar"

    def ready(self):
        from . import signals  # noqa: F401

        # sender berilmaydi: barcha ilovalarning ruxsatlari yaratilgandan keyin ham ishlashi uchun
        post_migrate.connect(_create_groups, dispatch_uid="accounts_create_role_groups")


def _create_groups(sender, **kwargs):
    from .roles import ensure_role_groups

    ensure_role_groups()
