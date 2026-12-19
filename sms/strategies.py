"""Software Design Pattern Implementation: Strategy Pattern for SMS Providers.

This module decouples SMS dispatching logic from concrete gateway implementations:
  - SMSProviderStrategy (Abstract Strategy): defines the shared send() contract.
  - TwilioSMSStrategy   (Concrete Strategy): dispatches live SMS via Twilio REST API.
  - SandboxSMSStrategy  (Concrete Strategy): simulates SMS submission locally and
                                             writes structured output to container logs.
  - SMSDispatcher       (Context): holds a strategy and delegates SMS submission
                                   without depending on provider-specific SDKs.
"""

from abc import ABC, abstractmethod
import logging
import os
import uuid

from .feedback import DispatchStatus, SMSDispatchResult

logger = logging.getLogger("sms.strategies")

PLACEHOLDER_VALUES = {
    "",
    "change-me",
    "your_twilio_account_sid",
    "your_twilio_auth_token",
    "+10000000000",
}

TWILIO_AUTH_ERROR_CODES = {20003, 20005, 20008}
TWILIO_REJECTED_ERROR_CODES = {21211, 21408, 21606, 21608, 21610, 21612, 21614}


def _read_setting_or_env(name: str, default: str = "") -> str:
    """Read configuration from Django settings when available, else os.environ."""
    try:
        from django.conf import settings as django_settings

        if django_settings.configured and hasattr(django_settings, name):
            val = getattr(django_settings, name)
            if val is not None:
                return str(val).strip()
    except Exception:
        pass
    return os.environ.get(name, default).strip()


class SMSProviderStrategy(ABC):
    """Abstract Strategy interface implemented by every SMS gateway provider."""

    provider_key: str = ""
    display_name: str = ""

    @abstractmethod
    def send(self, recipient: str, body: str) -> SMSDispatchResult:
        """Submit an SMS message and return a normalized SMSDispatchResult."""
        raise NotImplementedError


class SandboxSMSStrategy(SMSProviderStrategy):
    """Concrete Strategy: Local sandbox simulator for safe testing and Docker demos."""

    provider_key = "sandbox"
    display_name = "Sandbox Simulator"

    def send(self, recipient: str, body: str) -> SMSDispatchResult:
        sandbox_sid = f"SBX-{uuid.uuid4().hex[:12].upper()}"
        logger.info(
            "[SandboxSMSStrategy] Simulated SMS submission | sid=%s | to=%s | chars=%d",
            sandbox_sid,
            recipient,
            len(body),
        )
        return SMSDispatchResult(
            status=DispatchStatus.SUBMITTED,
            recipient=recipient,
            provider=self.provider_key,
            provider_sid=sandbox_sid,
            delivery_verified=False,
        )


class TwilioSMSStrategy(SMSProviderStrategy):
    """Concrete Strategy: Live SMS submission through the Twilio REST API."""

    provider_key = "twilio"
    display_name = "Twilio Gateway"

    def __init__(
        self,
        account_sid: str | None = None,
        auth_token: str | None = None,
        from_number: str | None = None,
    ) -> None:
        self.account_sid = (
            account_sid
            if account_sid is not None
            else _read_setting_or_env("TWILIO_ACCOUNT_SID")
        )
        self.auth_token = (
            auth_token
            if auth_token is not None
            else _read_setting_or_env("TWILIO_AUTH_TOKEN")
        )
        self.from_number = (
            from_number
            if from_number is not None
            else _read_setting_or_env("TWILIO_FROM_NUMBER")
        )

    def _has_valid_credentials(self) -> bool:
        values = [self.account_sid, self.auth_token, self.from_number]
        return all(v and v.lower() not in PLACEHOLDER_VALUES for v in values)

    def _create_twilio_client(self):
        from twilio.rest import Client as TwilioClient

        return TwilioClient(self.account_sid, self.auth_token)

    def send(self, recipient: str, body: str) -> SMSDispatchResult:
        if not self._has_valid_credentials():
            logger.warning(
                "[TwilioSMSStrategy] Blocked send to %s: Twilio credentials missing or placeholder.",
                recipient,
            )
            return SMSDispatchResult(
                status=DispatchStatus.INVALID_CREDENTIALS,
                recipient=recipient,
                provider=self.provider_key,
                error_detail="Twilio credentials are missing or not configured in environment variables.",
            )

        try:
            from twilio.base.exceptions import TwilioRestException
        except ImportError:
            logger.error("[TwilioSMSStrategy] twilio SDK package is not installed.")
            return SMSDispatchResult(
                status=DispatchStatus.UNCONFIGURED,
                recipient=recipient,
                provider=self.provider_key,
                error_detail="Twilio Python SDK is not installed.",
            )

        try:
            client = self._create_twilio_client()
            message = client.messages.create(
                to=recipient,
                from_=self.from_number,
                body=body,
            )
            provider_sid = str(getattr(message, "sid", ""))
            logger.info(
                "[TwilioSMSStrategy] Submitted SMS to Twilio | sid=%s | to=%s",
                provider_sid,
                recipient,
            )
            return SMSDispatchResult(
                status=DispatchStatus.SUBMITTED,
                recipient=recipient,
                provider=self.provider_key,
                provider_sid=provider_sid,
                delivery_verified=False,
            )
        except TwilioRestException as exc:
            code = getattr(exc, "code", None)
            http_status = getattr(exc, "status", None)
            logger.warning(
                "[TwilioSMSStrategy] Twilio API error | status=%s | code=%s | to=%s",
                http_status,
                code,
                recipient,
            )
            if code in TWILIO_AUTH_ERROR_CODES or http_status in {401, 403}:
                return SMSDispatchResult(
                    status=DispatchStatus.INVALID_CREDENTIALS,
                    recipient=recipient,
                    provider=self.provider_key,
                    error_detail="Twilio authentication failed (check Account SID and Auth Token).",
                )
            if code in TWILIO_REJECTED_ERROR_CODES or http_status == 400:
                return SMSDispatchResult(
                    status=DispatchStatus.REJECTED,
                    recipient=recipient,
                    provider=self.provider_key,
                    error_detail=f"Twilio rejected the recipient or request (code {code}).",
                )
            return SMSDispatchResult(
                status=DispatchStatus.PROVIDER_ERROR,
                recipient=recipient,
                provider=self.provider_key,
                error_detail=f"Twilio returned an unexpected error (HTTP {http_status}).",
            )
        except (ConnectionError, TimeoutError, OSError):
            logger.error(
                "[TwilioSMSStrategy] Network connection error while reaching Twilio for %s.",
                recipient,
            )
            return SMSDispatchResult(
                status=DispatchStatus.CONNECTION_ERROR,
                recipient=recipient,
                provider=self.provider_key,
                error_detail="Network failure while connecting to Twilio.",
            )
        except Exception as exc:
            # Handle requests.exceptions.RequestException / connection errors without
            # tightly coupling to requests or exposing credentials.
            exc_name = type(exc).__name__.lower()
            if any(tok in exc_name for tok in ("connection", "timeout", "network", "request")):
                logger.error(
                    "[TwilioSMSStrategy] HTTP transport error (%s) for %s.",
                    type(exc).__name__,
                    recipient,
                )
                return SMSDispatchResult(
                    status=DispatchStatus.CONNECTION_ERROR,
                    recipient=recipient,
                    provider=self.provider_key,
                    error_detail="Could not reach Twilio servers due to a connection error.",
                )
            logger.exception("[TwilioSMSStrategy] Unexpected failure while sending SMS.")
            return SMSDispatchResult(
                status=DispatchStatus.PROVIDER_ERROR,
                recipient=recipient,
                provider=self.provider_key,
                error_detail="Unexpected error occurred while submitting to Twilio.",
            )


class SMSDispatcher:
    """Context class in the Strategy Pattern.

    Delegates SMS delivery to the currently active SMSProviderStrategy and allows
    runtime switching via set_strategy() without modifying calling views.
    """

    def __init__(self, strategy: SMSProviderStrategy) -> None:
        self._strategy = strategy

    @property
    def strategy(self) -> SMSProviderStrategy:
        return self._strategy

    def set_strategy(self, strategy: SMSProviderStrategy) -> None:
        """Swap the active SMS provider strategy at runtime."""
        if not isinstance(strategy, SMSProviderStrategy):
            raise TypeError("strategy must be an instance of SMSProviderStrategy.")
        self._strategy = strategy

    def dispatch(self, recipient: str, body: str) -> SMSDispatchResult:
        """Execute SMS submission through the configured strategy."""
        try:
            return self._strategy.send(recipient, body)
        except (ConnectionError, TimeoutError, OSError):
            return SMSDispatchResult(
                status=DispatchStatus.CONNECTION_ERROR,
                recipient=recipient,
                provider=self._strategy.provider_key,
                error_detail="Connection error while dispatching SMS.",
            )
        except Exception:
            logger.exception("[SMSDispatcher] Unhandled strategy error.")
            return SMSDispatchResult(
                status=DispatchStatus.PROVIDER_ERROR,
                recipient=recipient,
                provider=self._strategy.provider_key,
                error_detail="Unexpected provider error during dispatch.",
            )


STRATEGY_REGISTRY: dict[str, type[SMSProviderStrategy]] = {
    SandboxSMSStrategy.provider_key: SandboxSMSStrategy,
    TwilioSMSStrategy.provider_key: TwilioSMSStrategy,
}


def get_default_provider_key() -> str:
    """Return the configured default strategy key, falling back to 'sandbox'."""
    configured = _read_setting_or_env("SMS_DEFAULT_PROVIDER") or _read_setting_or_env(
        "SMS_PROVIDER", "sandbox"
    )
    key = configured.lower()
    return key if key in STRATEGY_REGISTRY else SandboxSMSStrategy.provider_key


def get_strategy(provider_key: str | None = None) -> SMSProviderStrategy:
    """Instantiate the requested SMSProviderStrategy by key."""
    key = (provider_key or get_default_provider_key()).strip().lower()
    strategy_cls = STRATEGY_REGISTRY.get(key)
    if strategy_cls is None:
        raise ValueError(f"Unsupported SMS provider strategy: '{key}'.")
    return strategy_cls()
