"""Report recurring failures once per outage without storing raw errors."""

from __future__ import annotations

import logging
from dataclasses import dataclass


@dataclass(slots=True)
class FailureNotice:
    logger: logging.Logger
    area: str
    reason: str | None = None

    def failed(self, reason: str) -> None:
        if reason != self.reason:
            self.logger.warning("%s: %s", self.area, reason)
            self.reason = reason

    def recovered(self) -> None:
        if self.reason is not None:
            self.logger.info("%s: recovered", self.area)
            self.reason = None
