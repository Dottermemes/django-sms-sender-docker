from django.contrib import admin

from .models import SMSMessage


@admin.register(SMSMessage)
class SMSMessageAdmin(admin.ModelAdmin):
    list_display = ("recipient", "provider", "status", "provider_sid", "created_at")
    list_filter = ("provider", "status", "created_at")
    search_fields = ("recipient", "body", "provider_sid")
