from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import User
from .roles import sync_user_group


@receiver(post_save, sender=User)
def assign_role_group(sender, instance: User, created: bool, update_fields=None, **kwargs):
    if kwargs.get("raw"):
        return
    if created or update_fields is None or "role" in update_fields:
        sync_user_group(instance)
