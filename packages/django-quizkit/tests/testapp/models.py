"""Faqat testlar uchun: quizkit loyiha modellarini bilmasligini tekshiruvchi soxta modellar."""

from django.db import models


class Course(models.Model):
    title = models.CharField(max_length=100)

    def __str__(self):
        return self.title


class Topic(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="topics")
    title = models.CharField(max_length=100)

    def __str__(self):
        return self.title


class Tag(models.Model):
    """TOPIC_MODEL bo'lmagan boshqa model."""

    name = models.CharField(max_length=50)

    def __str__(self):
        return self.name
