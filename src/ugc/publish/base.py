"""Publisher interface."""
from __future__ import annotations

from abc import ABC, abstractmethod

from ..models import ContentItem


class Publisher(ABC):
    @abstractmethod
    def publish(self, item: ContentItem) -> str:
        """Publish the item's final video. Return a remote id/url/path reference."""
        raise NotImplementedError
