import typing
from collections.abc import Callable

from . import model

# Type alias for a parser callable. It should be an async function.
# Args:
#  str: The uid of the entity.
#  Any: The raw event data. zeep.xsd.ComplexType or zeep.xsd.AnySimpleType.
#       TODO: could we make this zeep.Type or zeep.AnyType?
# Returns:
#  Awaitable[model.EventEntity]: The parsed EventEntity.
ParserCallable: typing.TypeAlias = Callable[
    [str, typing.Any], typing.Awaitable[list[model.EventEntity]]
]


class Registry:
    """A registry of parsers."""

    def __init__(self) -> None:
        self.registry: dict[str, ParserCallable] = {}
        self.ignored: set[str] = set()

    def register(self, key: str, f: ParserCallable) -> None:
        """Register a parser function under a given key."""
        if key in self.registry or key in self.ignored:
            raise ValueError(f"Key {key} already registered")

        self.registry[key] = f

    def ignore(self, key: str) -> None:
        """Mark a key as known but intentionally ignored."""
        if key in self.registry or key in self.ignored:
            raise ValueError(f"Key {key} already registered")

        self.ignored.add(key)

    def is_ignored(self, key: str) -> bool:
        """Check if a key is intentionally ignored."""
        return key in self.ignored

    def get(self, key: str) -> ParserCallable | None:
        """Get a parser function by key."""
        return self.registry.get(key)


_REGISTRY = Registry()


def register(topic: str) -> Callable[[ParserCallable], ParserCallable]:
    """Register an onvif parser callable with the given topic."""

    def wrapper(func: ParserCallable) -> ParserCallable:
        _REGISTRY.register(topic, func)
        return func

    return wrapper


def ignore(topic: str) -> None:
    """Mark an onvif topic as known but intentionally ignored."""
    _REGISTRY.ignore(topic)


def is_ignored(topic: str) -> bool:
    """Check if an onvif topic is intentionally ignored."""
    return _REGISTRY.is_ignored(topic)


def get_parser(topic: str) -> ParserCallable | None:
    """Get a parser callable for the given topic."""
    return _REGISTRY.get(topic)
