from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.contrib.messages import get_messages
from django.test import Client, TestCase
from django.urls import reverse

from .feedback import DispatchStatus, SMSDispatchResult
from .forms import SMSForm
from .models import SMSMessage
from .strategies import (
    SMSDispatcher,
    SMSProviderStrategy,
    SandboxSMSStrategy,
    TwilioSMSStrategy,
    get_strategy,
)


class SMSFormValidationTests(TestCase):
    """Server-side validation tests for SMSForm."""

    def test_valid_e164_phone_and_message(self):
        form = SMSForm(
            data={
                "recipient": "+639171234567",
                "body": "Hello from IT 120 Django SMS app!",
            }
        )
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data["recipient"], "+639171234567")

    def test_valid_phone_with_formatting_spaces_is_normalized(self):
        form = SMSForm(
            data={
                "recipient": "+63 917 123 4567",
                "body": "Testing separator normalization.",
            }
        )
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data["recipient"], "+639171234567")

    def test_empty_phone_number_fails_validation(self):
        form = SMSForm(data={"recipient": "", "body": "Hello"})
        self.assertFalse(form.is_valid())
        self.assertIn("recipient", form.errors)

    def test_empty_message_fails_validation(self):
        form = SMSForm(data={"recipient": "+639171234567", "body": ""})
        self.assertFalse(form.is_valid())
        self.assertIn("body", form.errors)

    def test_whitespace_only_message_fails_validation(self):
        form = SMSForm(data={"recipient": "+639171234567", "body": "    \n\t  "})
        self.assertFalse(form.is_valid())
        self.assertIn("body", form.errors)

    def test_phone_missing_plus_prefix_fails_validation(self):
        form = SMSForm(data={"recipient": "09171234567", "body": "Hello"})
        self.assertFalse(form.is_valid())
        self.assertIn("recipient", form.errors)
        self.assertIn("+", form.errors["recipient"][0])

    def test_phone_with_letters_fails_validation(self):
        form = SMSForm(data={"recipient": "+63abc12345", "body": "Hello"})
        self.assertFalse(form.is_valid())
        self.assertIn("recipient", form.errors)

    def test_phone_too_short_fails_validation(self):
        form = SMSForm(data={"recipient": "+63123", "body": "Hello"})
        self.assertFalse(form.is_valid())
        self.assertIn("recipient", form.errors)

    def test_invalid_provider_choice_fails_validation(self):
        form = SMSForm(
            data={
                "provider": "unknown_gateway",
                "recipient": "+639171234567",
                "body": "Hello",
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("provider", form.errors)


class SMSViewAndFeedbackTests(TestCase):
    """Integration tests for UI rendering, CSRF, input preservation, feedback, and CRUD."""

    def setUp(self):
        self.url = reverse("home")

    def test_home_page_renders_compose_form_and_csrf_token(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Compose SMS")
        self.assertContains(response, "csrfmiddlewaretoken")
        self.assertContains(response, "Send SMS")
        self.assertContains(response, "Strategy Pattern")

    def test_csrf_protection_rejects_post_without_token(self):
        csrf_client = Client(enforce_csrf_checks=True)
        response = csrf_client.post(
            self.url,
            data={"recipient": "+639171234567", "body": "Test"},
        )
        self.assertEqual(response.status_code, 403)

    def test_invalid_submission_preserves_entered_values(self):
        response = self.client.post(
            self.url,
            data={"recipient": "invalid-phone", "body": "Keep this message text"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "invalid-phone")
        self.assertContains(response, "Keep this message text")
        self.assertContains(response, "alert-warning")

    @patch("sms.views._dispatch_sms")
    def test_successful_provider_response_shows_submitted_not_delivered(self, mock_dispatch):
        mock_dispatch.return_value = SMSDispatchResult(
            status=DispatchStatus.SUBMITTED,
            recipient="+639171234567",
            provider="twilio",
            provider_sid="SM123456",
            delivery_verified=False,
        )
        response = self.client.post(
            self.url,
            data={"provider": "twilio", "recipient": "+639171234567", "body": "Hello!"},
            follow=True,
        )
        msgs = [str(m) for m in get_messages(response.wsgi_request)]
        self.assertTrue(any("successfully submitted" in m.lower() for m in msgs))
        self.assertFalse(any("confirmed as delivered" in m.lower() for m in msgs))
        self.assertContains(response, "alert-success")
        self.assertEqual(SMSMessage.objects.count(), 1)
        saved = SMSMessage.objects.first()
        self.assertEqual(saved.status, SMSMessage.Status.SENT)
        self.assertEqual(saved.provider, SMSMessage.Provider.TWILIO)
        self.assertEqual(saved.provider_sid, "SM123456")

    @patch("sms.views._dispatch_sms")
    def test_missing_credentials_shows_safe_error_notification(self, mock_dispatch):
        mock_dispatch.return_value = SMSDispatchResult(
            status=DispatchStatus.INVALID_CREDENTIALS,
            recipient="+639171234567",
            provider="twilio",
        )
        response = self.client.post(
            self.url,
            data={"provider": "twilio", "recipient": "+639171234567", "body": "Hello!"},
            follow=True,
        )
        self.assertContains(response, "alert-error")
        self.assertContains(response, "credentials are missing or invalid")
        self.assertEqual(SMSMessage.objects.filter(status=SMSMessage.Status.FAILED).count(), 1)

    @patch("sms.views._dispatch_sms")
    def test_provider_connection_error_shows_error_notification(self, mock_dispatch):
        mock_dispatch.return_value = SMSDispatchResult(
            status=DispatchStatus.CONNECTION_ERROR,
            recipient="+639171234567",
            provider="twilio",
        )
        response = self.client.post(
            self.url,
            data={"provider": "twilio", "recipient": "+639171234567", "body": "Hello!"},
            follow=True,
        )
        self.assertContains(response, "alert-error")
        self.assertContains(response, "Could not connect to the SMS provider")

    @patch("sms.views._dispatch_sms")
    def test_rejected_sms_request_shows_error_notification(self, mock_dispatch):
        mock_dispatch.return_value = SMSDispatchResult(
            status=DispatchStatus.REJECTED,
            recipient="+639171234567",
            provider="twilio",
        )
        response = self.client.post(
            self.url,
            data={"provider": "twilio", "recipient": "+639171234567", "body": "Hello!"},
            follow=True,
        )
        self.assertContains(response, "alert-error")
        self.assertContains(response, "rejected by the provider")

    @patch("sms.views._dispatch_sms")
    def test_unconfigured_provider_shows_honest_warning(self, mock_dispatch):
        mock_dispatch.return_value = SMSDispatchResult(
            status=DispatchStatus.UNCONFIGURED,
            recipient="+639171234567",
            provider="twilio",
        )
        response = self.client.post(
            self.url,
            data={"provider": "twilio", "recipient": "+639171234567", "body": "Hello!"},
            follow=True,
        )
        self.assertContains(response, "alert-warning")
        self.assertContains(response, "not configured yet")

    def test_sandbox_end_to_end_submission_persists_record(self):
        response = self.client.post(
            self.url,
            data={
                "provider": "sandbox",
                "recipient": "+639171234567",
                "body": "Sandbox integration test",
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Sandbox Simulator")
        self.assertEqual(SMSMessage.objects.count(), 1)
        record = SMSMessage.objects.first()
        self.assertEqual(record.status, SMSMessage.Status.SENT)
        self.assertEqual(record.provider, SMSMessage.Provider.SANDBOX)
        self.assertTrue(record.provider_sid.startswith("SBX-"))

    def test_status_filter_returns_matching_records_only(self):
        SMSMessage.objects.create(
            recipient="+639171111111",
            body="Sent message",
            provider=SMSMessage.Provider.SANDBOX,
            status=SMSMessage.Status.SENT,
        )
        SMSMessage.objects.create(
            recipient="+639172222222",
            body="Failed message",
            provider=SMSMessage.Provider.TWILIO,
            status=SMSMessage.Status.FAILED,
        )

        sent_resp = self.client.get(f"{self.url}?status=sent")
        self.assertContains(sent_resp, "Sent message")
        self.assertNotContains(sent_resp, "Failed message")

        failed_resp = self.client.get(f"{self.url}?status=failed")
        self.assertContains(failed_resp, "Failed message")
        self.assertNotContains(failed_resp, "Sent message")

    def test_delete_message_removes_record_and_rejects_get(self):
        record = SMSMessage.objects.create(
            recipient="+639179999999",
            body="Delete me",
            provider=SMSMessage.Provider.SANDBOX,
            status=SMSMessage.Status.SENT,
        )
        delete_url = reverse("delete_message", kwargs={"pk": record.pk})

        get_resp = self.client.get(delete_url)
        self.assertEqual(get_resp.status_code, 405)
        self.assertEqual(SMSMessage.objects.count(), 1)

        post_resp = self.client.post(delete_url, follow=True)
        self.assertEqual(post_resp.status_code, 200)
        self.assertEqual(SMSMessage.objects.count(), 0)


class StrategyPatternTests(TestCase):
    """Unit tests verifying the Strategy Pattern implementation."""

    def test_get_strategy_resolves_concrete_implementations(self):
        self.assertIsInstance(get_strategy("sandbox"), SandboxSMSStrategy)
        self.assertIsInstance(get_strategy("twilio"), TwilioSMSStrategy)
        with self.assertRaises(ValueError):
            get_strategy("unsupported")

    def test_dispatcher_swaps_strategies_at_runtime(self):
        class CustomStubStrategy(SMSProviderStrategy):
            provider_key = "custom"
            display_name = "Custom Stub"

            def send(self, recipient: str, body: str) -> SMSDispatchResult:
                return SMSDispatchResult(
                    status=DispatchStatus.SUBMITTED,
                    recipient=recipient,
                    provider=self.provider_key,
                    provider_sid="CUSTOM-001",
                )

        dispatcher = SMSDispatcher(SandboxSMSStrategy())
        first = dispatcher.dispatch("+639171234567", "First")
        self.assertEqual(first.provider, "sandbox")
        self.assertTrue(first.provider_sid.startswith("SBX-"))

        dispatcher.set_strategy(CustomStubStrategy())
        second = dispatcher.dispatch("+639171234567", "Second")
        self.assertEqual(second.provider, "custom")
        self.assertEqual(second.provider_sid, "CUSTOM-001")

    def test_twilio_strategy_blocks_missing_or_placeholder_credentials(self):
        strategy = TwilioSMSStrategy(
            account_sid="your_twilio_account_sid",
            auth_token="",
            from_number="+10000000000",
        )
        result = strategy.send("+639171234567", "Hello")
        self.assertEqual(result.status, DispatchStatus.INVALID_CREDENTIALS)
        self.assertEqual(result.provider, "twilio")

    def test_twilio_strategy_submits_with_valid_mocked_client(self):
        strategy = TwilioSMSStrategy(
            account_sid="AC1234567890",
            auth_token="secret_token_value",
            from_number="+15551234567",
        )
        mock_client = MagicMock()
        mock_client.messages.create.return_value = SimpleNamespace(sid="SM999888777")

        with patch.object(strategy, "_create_twilio_client", return_value=mock_client):
            result = strategy.send("+639171234567", "Live test")

        self.assertEqual(result.status, DispatchStatus.SUBMITTED)
        self.assertEqual(result.provider_sid, "SM999888777")
        self.assertFalse(result.delivery_verified)
        mock_client.messages.create.assert_called_once_with(
            to="+639171234567",
            from_="+15551234567",
            body="Live test",
        )

    def test_twilio_strategy_handles_network_connection_error(self):
        strategy = TwilioSMSStrategy(
            account_sid="AC1234567890",
            auth_token="secret_token_value",
            from_number="+15551234567",
        )
        with patch.object(
            strategy, "_create_twilio_client", side_effect=ConnectionError("Network down")
        ):
            result = strategy.send("+639171234567", "Network test")

        self.assertEqual(result.status, DispatchStatus.CONNECTION_ERROR)
        self.assertEqual(result.provider, "twilio")

    def test_twilio_strategy_maps_auth_and_rejected_rest_exceptions(self):
        from twilio.base.exceptions import TwilioRestException

        strategy = TwilioSMSStrategy(
            account_sid="AC1234567890",
            auth_token="secret_token_value",
            from_number="+15551234567",
        )

        auth_client = MagicMock()
        auth_client.messages.create.side_effect = TwilioRestException(
            status=401, uri="/Messages.json", msg="Authenticate", code=20003
        )
        with patch.object(strategy, "_create_twilio_client", return_value=auth_client):
            auth_res = strategy.send("+639171234567", "Auth fail test")
        self.assertEqual(auth_res.status, DispatchStatus.INVALID_CREDENTIALS)

        rejected_client = MagicMock()
        rejected_client.messages.create.side_effect = TwilioRestException(
            status=400, uri="/Messages.json", msg="Unverified number", code=21608
        )
        with patch.object(strategy, "_create_twilio_client", return_value=rejected_client):
            rej_res = strategy.send("+639171234567", "Rejected test")
        self.assertEqual(rej_res.status, DispatchStatus.REJECTED)
