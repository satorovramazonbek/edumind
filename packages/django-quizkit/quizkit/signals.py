"""Mavzu o'chirilganda savollar o'chmaydi, faqat mavzusiz qoladi (GFK kaskad qilmaydi)."""

from django.contrib.contenttypes.models import ContentType
from django.db.models.signals import post_delete

from quizkit.conf import get_topic_model


def detach_deleted_topic(sender, instance, **kwargs):
    from quizkit.models import Question

    Question.objects.filter(
        topic_ct=ContentType.objects.get_for_model(sender), topic_id=instance.pk
    ).update(topic_ct=None, topic_id=None)


def connect_topic_signals() -> None:
    topic_model = get_topic_model()
    if topic_model is not None:
        post_delete.connect(
            detach_deleted_topic, sender=topic_model, dispatch_uid="quizkit_detach_topic"
        )
