class UnknownTopicError(Exception):
    """Raised when an unknown topic is encountered in an ONVIF event notification."""


class IgnoredTopicError(UnknownTopicError):
    """
    Raised when a topic is known but intentionally ignored.

    Callers should silently skip these events. It subclasses UnknownTopicError so
    callers that don't know about it still treat the topic as unhandled.
    """
