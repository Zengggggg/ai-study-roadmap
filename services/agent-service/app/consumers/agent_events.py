"""Agent queue adapters live separately from graph and domain code."""

from app.infrastructure.messaging.consumers import handle

__all__ = ["handle"]
