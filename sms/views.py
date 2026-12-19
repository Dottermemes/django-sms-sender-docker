from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .feedback import (
    DispatchStatus,
    SMSDispatchResult,
    build_safe_log_detail,
    normalize_provider_result,
    push_sms_feedback,
)
from .forms import SMSForm
from .models import SMSMessage
from .strategies import get_default_provider_key


def _dispatch_sms(
    recipient: str,
    body: str,
    provider: str | None = None,
) -> SMSDispatchResult:
    selected_provider = provider or get_default_provider_key()
    try:
        from . import services
    except ImportError:
        return SMSDispatchResult(
            status=DispatchStatus.UNCONFIGURED,
            recipient=recipient,
            provider=selected_provider,
        )

    send_fn = getattr(services, "send_sms", None)
    if not callable(send_fn):
        return SMSDispatchResult(
            status=DispatchStatus.UNCONFIGURED,
            recipient=recipient,
            provider=selected_provider,
        )

    try:
        raw_result = send_fn(recipient, body, provider=selected_provider)
    except (ConnectionError, TimeoutError, OSError):
        return SMSDispatchResult(
            status=DispatchStatus.CONNECTION_ERROR,
            recipient=recipient,
            provider=selected_provider,
        )
    except Exception:
        # Never expose raw provider exceptions or credentials to the UI.
        return SMSDispatchResult(
            status=DispatchStatus.PROVIDER_ERROR,
            recipient=recipient,
            provider=selected_provider,
        )

    return normalize_provider_result(
        raw_result,
        recipient=recipient,
        provider=selected_provider,
    )


def _persist_sms_attempt(
    recipient: str,
    body: str,
    provider: str,
    result: SMSDispatchResult,
) -> SMSMessage:
    """Save every validated SMS send attempt to the database for history and persistence."""
    record_status = (
        SMSMessage.Status.SENT
        if result.status == DispatchStatus.SUBMITTED
        else SMSMessage.Status.FAILED
    )
    resolved_provider = (
        result.provider
        if result.provider in SMSMessage.Provider.values
        else provider
    )
    return SMSMessage.objects.create(
        recipient=recipient,
        body=body,
        provider=resolved_provider,
        status=record_status,
        provider_sid=result.provider_sid[:64],
        error_message=build_safe_log_detail(result),
    )


def home(request):
    if request.method == "POST":
        form = SMSForm(request.POST)
        if form.is_valid():
            recipient = form.cleaned_data["recipient"]
            body = form.cleaned_data["body"]
            provider = form.cleaned_data["provider"]

            result = _dispatch_sms(recipient, body, provider=provider)
            _persist_sms_attempt(recipient, body, provider, result)
            push_sms_feedback(request, result)
            return redirect("home")

        messages.warning(
            request,
            "Please fix the highlighted errors below before sending your SMS.",
        )
    else:
        form = SMSForm()

    status_filter = request.GET.get("status", "all").strip().lower()
    queryset = SMSMessage.objects.all()
    if status_filter in {SMSMessage.Status.SENT, SMSMessage.Status.FAILED}:
        queryset = queryset.filter(status=status_filter)
    else:
        status_filter = "all"

    context = {
        "form": form,
        "history": queryset[:25],
        "status_filter": status_filter,
        "active_default_provider": get_default_provider_key(),
        "sent_count": SMSMessage.objects.filter(status=SMSMessage.Status.SENT).count(),
        "failed_count": SMSMessage.objects.filter(status=SMSMessage.Status.FAILED).count(),
    }
    return render(request, "sms/home.html", context)


@require_POST
def delete_message(request, pk: int):
    """Delete an individual SMS log entry (POST + CSRF protected)."""
    record = get_object_or_404(SMSMessage, pk=pk)
    recipient = record.recipient
    record.delete()
    messages.info(request, f"Removed SMS log entry for {recipient}.")
    return redirect("home")
