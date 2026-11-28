import typing

import pytest

import onvif_parsers
from onvif_parsers import errors, model, registry


@registry.register("decorator_test_topic")
async def parser1(uid: str, _: typing.Any) -> list[model.EventEntity]:
    return [
        model.EventEntity(
            uid=uid,
            name="Test",
            platform="sensor",
        )
    ]


def test_get_parser_none():
    """Getting a non-registered parser returns None."""
    parser = registry.get_parser("non_existent_topic")
    assert parser is None


@pytest.mark.asyncio
async def test_registration_works():
    """Registering a parser works as expected."""
    registry.register("test_topic1")(parser1)
    parser = registry.get_parser("test_topic1")
    assert parser is not None
    assert callable(parser)
    assert await parser("entity_1", None) == [
        model.EventEntity(uid="entity_1", name="Test", platform="sensor")
    ]


@pytest.mark.asyncio
async def test_decorator_registration():
    """Registering a parser via decorator works as expected."""
    parser = registry.get_parser("decorator_test_topic")
    assert parser is not None
    assert callable(parser)
    assert await parser("entity_1", None) == [
        model.EventEntity(uid="entity_1", name="Test", platform="sensor")
    ]


def test_double_registration():
    """Registering the same topic twice raises ValueError."""
    registry.register("test_topic2")(parser1)

    with pytest.raises(ValueError, match="already registered"):
        registry.register("test_topic2")(parser1)


def test_ignore():
    """Ignoring a topic marks it ignored without registering a parser."""
    registry.ignore("ignored_topic1")

    assert registry.is_ignored("ignored_topic1")
    assert registry.get_parser("ignored_topic1") is None
    assert not registry.is_ignored("non_existent_topic")


def test_double_ignore():
    """Ignoring the same topic twice raises ValueError."""
    registry.ignore("ignored_topic2")

    with pytest.raises(ValueError, match="already registered"):
        registry.ignore("ignored_topic2")


def test_ignore_registered():
    """Ignoring a registered topic, or registering an ignored one, raises."""
    registry.register("test_topic3")(parser1)
    with pytest.raises(ValueError, match="already registered"):
        registry.ignore("test_topic3")

    registry.ignore("ignored_topic3")
    with pytest.raises(ValueError, match="already registered"):
        registry.register("ignored_topic3")(parser1)


@pytest.mark.asyncio
async def test_parse_ignored():
    """Parsing an ignored topic raises IgnoredTopicError, an UnknownTopicError."""
    registry.ignore("ignored_topic4")

    with pytest.raises(errors.IgnoredTopicError, match="intentionally ignored"):
        await onvif_parsers.parse("ignored_topic4", "entity_1", None)

    assert issubclass(errors.IgnoredTopicError, errors.UnknownTopicError)
