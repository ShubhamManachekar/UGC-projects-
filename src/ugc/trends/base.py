"""Trend provider interface."""
from __future__ import annotations

from abc import ABC, abstractmethod

from ..models import Trend


class TrendProvider(ABC):
    source: str

    @abstractmethod
    def fetch(self, niche: str, limit: int = 10) -> list[Trend]:
        """Return trending items relevant to `niche`, best-first."""
        raise NotImplementedError
