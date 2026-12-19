"""SMS service entrypoint wrapping the Strategy Pattern dispatcher."""

from .feedback import SMSDispatchResult
from .strategies import SMSDispatcher, get_strategy


def send_sms(
    recipient: str,
    body: str,
    provider: str | None = None,
) -> SMSDispatchResult:
    """Resolve the requested SMS strategy and dispatch the message."""
    strategy = get_strategy(provider)
    dispatcher = SMSDispatcher(strategy)
    return dispatcher.dispatch(recipient, body)
