"""Coordination of read-only inspection and change detection.

The engine uses the safe Polling strategy by default. CDC and Trigger remain
explicit, server-specific options; starting a monitor never installs them.
"""
from __future__ import annotations

from typing import Any

from core import event_manager as ev
from core.config import ConnectionConfig
from core.scheduler import Scheduler
from database.connection import probe_server
from database.inspector import Inspector
from monitoring.change_detector import PollingStrategy
from monitoring.event_reader import is_schema_operation


class MonitorEngine:
    """Heart of the desktop monitor: connection, baseline and polling cycle."""

    def __init__(self, config: ConnectionConfig, events: ev.EventManager) -> None:
        self.config = config
        self.events = events
        self.scheduler = Scheduler()
        self.inspector: Inspector | None = None
        self.server_info: dict[str, Any] = {}
        self.connected = False
        self._schema: Any = None
        self._owns_inspector = False
        self._poll_strategy: Any = None

    # --- connection ------------------------------------------------------
    def test_connection(self) -> dict[str, Any]:
        try:
            self.config.validate()
            info = probe_server(self.config)
            self.events.publish(ev.EVENT_DB_CONNECTED, info)
            return info
        except Exception as exc:
            self.events.publish(ev.EVENT_DB_ERROR, {"error": str(exc)})
            raise

    def connect(self, database: str | None = None) -> dict[str, Any]:
        """Open an owned read-only Inspector for the selected database."""
        if self.scheduler.running:
            self.stop()
        info = self.test_connection()
        target = database or self.config.database
        new_inspector = Inspector(self.config, target)
        if self.inspector is not None and self._owns_inspector:
            self.inspector.close()
        self.inspector = new_inspector
        self._owns_inspector = True
        self._schema = None
        self._poll_strategy = None
        self.server_info = info
        self.connected = True
        return info

    def attach_inspector(
        self,
        config: ConnectionConfig,
        inspector: Inspector,
        schema: Any = None,
        server_info: dict[str, Any] | None = None,
    ) -> None:
        """Attach the Inspector owned by Database Explorer.

        This lets the Live Monitor use the same configuration/schema that the
        user just inspected. The explorer keeps ownership of its Inspector;
        each polling cycle uses its own short-lived read-only connection.
        """
        if inspector is None:
            raise ValueError("An inspector is required.")
        if self.scheduler.running:
            self.stop()
        if (
            self.inspector is not None
            and self._owns_inspector
            and self.inspector is not inspector
        ):
            self.inspector.close()
        self.config = config
        self.inspector = inspector
        self._schema = schema
        self.server_info = dict(server_info or {})
        self.connected = True
        self._owns_inspector = False
        self._poll_strategy = None

    # --- monitoring ------------------------------------------------------
    def start(self, interval_seconds: float = 5.0) -> None:
        if not self.connected or self.inspector is None:
            raise RuntimeError("ابتدا اتصال و بازرسی دیتابیس را انجام دهید.")
        database = getattr(self.inspector, "database", None) or self.config.database
        if not database or not str(database).strip():
            raise RuntimeError("ابتدا دیتابیس موردنظر را در کاوشگر انتخاب کنید.")
        if self._poll_strategy is None:
            self._poll_strategy = PollingStrategy(
                config=self.config,
                database=database,
                full_database=True,
            )
        if not self.scheduler.running:
            if interval_seconds <= 0:
                raise ValueError("بازهٔ زمانی باید بزرگ‌تر از صفر باشد.")
            # A new run always takes a fresh baseline; old values are not
            # reported as changes after stopping and starting again.
            reset = getattr(self._poll_strategy, "reset", None)
            if reset is not None:
                reset()
            # Publish the run boundary before Scheduler.start(): its worker may
            # execute the first poll immediately.  Live views must accept only
            # events belonging to this new run, never the preceding baseline.
            self.events.publish(ev.EVENT_MONITOR_STARTED, {"interval": interval_seconds})
            self.events.publish(
                ev.EVENT_MONITOR_STATUS,
                {"status": "running", "message": "مانیتور Polling فعال است"},
            )
            try:
                self.scheduler.start(interval_seconds, self._poll_once)
            except Exception as exc:
                self.events.publish(ev.EVENT_MONITOR_STOPPED, {})
                self.events.publish(
                    ev.EVENT_MONITOR_STATUS,
                    {"status": "error", "message": str(exc)},
                )
                raise

    def stop(self) -> None:
        if self.scheduler.running:
            self.scheduler.stop()
            self.events.publish(ev.EVENT_MONITOR_STOPPED, {})

    def _poll_once(self) -> None:
        if self._poll_strategy is None:
            return
        try:
            changes = self._poll_strategy.poll()
            for change in changes:
                event_type = (
                    ev.EVENT_SCHEMA_CHANGE_DETECTED
                    if is_schema_operation(change.operation)
                    else ev.EVENT_CHANGE_DETECTED
                )
                self.events.publish(event_type, change.to_dict())
        except Exception as exc:
            self.events.publish(
                ev.EVENT_MONITOR_STATUS, {"status": "error", "message": str(exc)}
            )
            return
        warnings = getattr(self._poll_strategy, "warnings", [])
        if warnings:
            self.events.publish(
                ev.EVENT_MONITOR_STATUS,
                {"status": "running", "message": " | ".join(warnings)},
            )

    def status(self) -> dict[str, Any]:
        return {
            "connected": self.connected,
            "monitoring": self.scheduler.running,
            "strategy": getattr(self._poll_strategy, "name", None),
            "server": self.server_info.get("serverName"),
        }

    def close(self) -> None:
        self.stop()
        if self.inspector is not None and self._owns_inspector:
            self.inspector.close()
        self.inspector = None
        self._schema = None
        self._poll_strategy = None
        self.connected = False
        self._owns_inspector = False
