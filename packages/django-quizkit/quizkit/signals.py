"""quizkit signallari.

* Mavzu o'chirilganda savollar o'chmaydi, faqat mavzusiz qoladi (GFK kaskad qilmaydi);
  shu mavzuga tegishli tasodifiy tanlash qoidalari esa o'chiriladi.
* ``quiz_published`` va ``attempt_graded`` (Observer pattern): loyiha bildirishnoma kabi
  ishlarni shularga ulaydi, quizkit esa bildirishnoma tizimini bilmaydi.
"""

from django.contrib.contenttypes.models import ContentType
from django.db.models.signals import post_delete
from django.dispatch import Signal

from quizkit.conf import get_topic_model

#: Test e'lon qilinganda. Argumentlar: ``quiz``.
quiz_published = Signal()

#: Urinish baholanganda (natija chiqqanda). Argumentlar: ``attempt``.
attempt_graded = Signal()


def detach_deleted_topic(sender, instance, **kwargs):
    from quizkit.models import Question, QuizRule

    ct = ContentType.objects.get_for_model(sender)
    Question.objects.filter(topic_ct=ct, topic_id=instance.pk).update(topic_ct=None, topic_id=None)
    # "Istalgan mavzu" qoidasiga aylanib qolmasligi uchun qoida o'chiriladi
    QuizRule.objects.filter(topic_ct=ct, topic_id=instance.pk).delete()


def connect_topic_signals() -> None:
    topic_model = get_topic_model()
    if topic_model is not None:
        post_delete.connect(
            detach_deleted_topic, sender=topic_model, dispatch_uid="quizkit_detach_topic"
        )
