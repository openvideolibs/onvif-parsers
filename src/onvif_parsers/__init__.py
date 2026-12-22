import typing

from . import errors, model, registry
from .parsers import (
    ajax,  # noqa: F401
    device,  # noqa: F401
    foscam,  # noqa: F401
    hikvision,  # noqa: F401
    openipc,  # noqa: F401
    reolink,  # noqa: F401
    tapo,  # noqa: F401
    uncategorized,  # noqa: F401
)

__version__ = "3.6.0"

__all__ = ["parse"]


async def parse(topic: str, uid: str, msg: typing.Any) -> list[model.EventEntity]:
    """
    Parse an ONVIF event notification message.

    Args:
        topic: The topic string of the ONVIF event notification.
        uid: Unique identifier for the entity.
        msg: The raw event data. zeep.xsd.ComplexType or zeep.xsd.AnySimpleType.

    Returns:
        The parsed EventEntity or an empty list if parsing failed.

    Raises:
        IgnoredTopicError: If the topic is known but intentionally ignored. Callers
            should silently skip these. Subclasses UnknownTopicError.
        UnknownTopicError: If the topic is not registered in the parser registry.
        AttributeError: If the message structure is invalid.
        KeyError: If expected keys are missing in the message.

    """
    if registry.is_ignored(topic):
        raise errors.IgnoredTopicError(f"Topic is intentionally ignored: {topic}")

    parser = registry.get_parser(topic)
    if parser is None:
        raise errors.UnknownTopicError(f"No parser registered for topic: {topic}")

    return await parser(uid, msg)
