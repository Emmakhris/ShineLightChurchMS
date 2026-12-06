from django.db import models
from django.urls import reverse

from apps.core.models import TimeStampedModel
from apps.members.models import Member


class Message(TimeStampedModel):
    class Channel(models.TextChoices):
        SMS = "sms", "SMS"
        EMAIL = "email", "Email"

    class Kind(models.TextChoices):
        MANUAL = "manual", "Sent by a person"
        RECEIPT = "receipt", "Giving receipt"
        BIRTHDAY = "birthday", "Birthday greeting"
        REMINDER = "reminder", "Pledge reminder"

    class Status(models.TextChoices):
        SENT = "sent", "Sent"
        PARTLY = "partly", "Partly sent"
        FAILED = "failed", "Failed"

    channel = models.CharField(max_length=5, choices=Channel.choices, default=Channel.SMS)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.MANUAL)
    subject = models.CharField(max_length=200, blank=True)
    body = models.TextField()
    audience = models.CharField(max_length=200, blank=True, help_text="Who it was sent to, in words.")
    status = models.CharField(max_length=7, choices=Status.choices, default=Status.SENT)
    sent_count = models.PositiveIntegerField(default=0)
    failed_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_channel_display()} to {self.audience or 'members'} ({self.created_at:%d %b %Y})"

    def get_absolute_url(self):
        return reverse("messaging:message_detail", args=[self.pk])


class MessageRecipient(models.Model):
    class Status(models.TextChoices):
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name="recipients")
    member = models.ForeignKey(Member, null=True, blank=True, on_delete=models.SET_NULL, related_name="messages")
    name = models.CharField(max_length=150, blank=True)
    to = models.CharField(max_length=254)
    text = models.TextField(blank=True)
    status = models.CharField(max_length=6, choices=Status.choices)
    error = models.CharField(max_length=255, blank=True)
    provider_ref = models.CharField(max_length=100, blank=True)

    def __str__(self):
        return f"{self.to}: {self.status}"
