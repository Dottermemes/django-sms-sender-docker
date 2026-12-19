from django.db import models


class SMSMessage(models.Model):

    class Status(models.TextChoices):
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    class Provider(models.TextChoices):
        SANDBOX = "sandbox", "Sandbox Simulator"
        TWILIO = "twilio", "Twilio Gateway"

    recipient = models.CharField(max_length=20)
    body = models.TextField()
    provider = models.CharField(
        max_length=20,
        choices=Provider.choices,
        default=Provider.TWILIO,
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.FAILED,
    )
    provider_sid = models.CharField(max_length=64, blank=True)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.recipient} ({self.provider} - {self.status})"
