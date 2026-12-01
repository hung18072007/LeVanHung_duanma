import logging
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from core_shared.database import generate_uuid7

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class DomainEvent:
    """Sự kiện miền chuẩn hóa để giao tiếp lỏng giữa các module trong Modular Monolith."""

    event_name: str
    payload: dict[str, Any]
    event_id: str = field(default_factory=lambda: str(generate_uuid7()))
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))


EventHandler = Callable[[DomainEvent], Awaitable[None]]


class InProcessEventBus:
    """Event bus nội bộ cho Phase 0-2, dễ mở rộng sang Redis Streams khi tách service."""

    def __init__(self) -> None:
        self._handlers: dict[str, list[EventHandler]] = defaultdict(list)

    def subscribe(self, event_name: str, handler: EventHandler) -> None:
        self._handlers[event_name].append(handler)

    async def publish(self, event: DomainEvent) -> None:
        handlers = self._handlers.get(event.event_name, [])
        for handler in handlers:
            try:
                await handler(event)
            except Exception:
                logger.exception(
                    "Lỗi xử lý domain event",
                    extra={
                        "extra_fields": {
                            "event_name": event.event_name,
                            "event_id": event.event_id,
                        }
                    },
                )

    def clear(self) -> None:
        self._handlers.clear()


event_bus = InProcessEventBus()
