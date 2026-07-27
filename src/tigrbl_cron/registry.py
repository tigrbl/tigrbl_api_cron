"""Registry for arbitrary task handlers keyed by task name."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from .tables import ScheduledTask


class TaskHandler(Protocol):
    """Callable signature for scheduled task handlers."""

    def __call__(
        self,
        *,
        task: ScheduledTask,
        session: Any,
        scheduled_for: Any,
        now: Any,
    ) -> Awaitable[Any] | Any: ...


_Handler = Callable[..., Awaitable[Any] | Any]
_registry: dict[str, _Handler] = {}


def register_task(
    task_name: str, handler: _Handler | None = None
) -> Callable[[_Handler], _Handler]:
    """Register a handler, either directly or as a decorator."""

    def decorator(fn: _Handler) -> _Handler:
        _registry[task_name] = fn
        return fn

    if handler is not None:
        return decorator(handler)
    return decorator


def unregister_task(task_name: str) -> None:
    """Remove a task handler if it exists."""

    _registry.pop(task_name, None)


def get_handler(task_name: str) -> _Handler | None:
    """Return the handler registered for ``task_name``, if any."""

    return _registry.get(task_name)


def clear_registry() -> None:
    """Remove all registered handlers (useful for testing)."""

    _registry.clear()


__all__ = [
    "TaskHandler",
    "register_task",
    "unregister_task",
    "get_handler",
    "clear_registry",
]
