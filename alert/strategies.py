# alert/strategies.py
# Strategy Pattern — Notification Channel Selection
# SmartCity Prototype
#
# Defines the NotificationStrategy interface and all concrete channel strategies.
# The AlertService uses this pattern to select and invoke the correct notification
# channel(s) per recipient role — without any if/else branching in the service.
#
# In production:
#   SMSStrategy     → calls Twilio REST API
#   EmailStrategy   → calls SendGrid / SMTP
#   PushStrategy    → calls Firebase Cloud Messaging (FCM)
# In this prototype:
#   All strategies print to console (simulated dispatch).

import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from abc import ABC, abstractmethod
from dataclasses import dataclass, asdict, field
from datetime import datetime
import json, uuid


# ─── AlertEvent ────────────────────────────────────────────────────────────────
# The data object passed to every NotificationStrategy.

@dataclass
class AlertEvent:
    node_id:        str
    zone:           str
    parameter:      str    # e.g. "co2_ppm"
    measured_value: float  # actual reading that breached threshold
    threshold:      float  # the configured limit
    severity:       str    # "WARNING" (1000–1299) | "CRITICAL" (>=1300)
    timestamp:      str
    message:        str
    alert_id:       str = field(default_factory=lambda: str(uuid.uuid4())[:8])

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @staticmethod
    def from_json(payload: bytes) -> "AlertEvent":
        d = json.loads(payload.decode("utf-8"))
        return AlertEvent(**d)


# ─── Strategy Interface ────────────────────────────────────────────────────────

class NotificationStrategy(ABC):

    @abstractmethod
    def send(self, alert: AlertEvent, recipient_role: str) -> None:
        """Send the alert to the appropriate channel for the given role."""
        pass

    @abstractmethod
    def channel_name(self) -> str:
        """Human-readable channel name."""
        pass


# ─── Concrete Strategy: SMS ───────────────────────────────────────────────────

class SMSStrategy(NotificationStrategy):

    def channel_name(self) -> str:
        return "SMS"

    def send(self, alert: AlertEvent, recipient_role: str) -> None:
        msg = self._format_sms(alert)
        # In production: POST to Twilio API here
        print(f"  [SMS-STRATEGY]    To: {recipient_role} contacts")
        print(f"  [SMS-STRATEGY]    Msg: {msg}")

    def _format_sms(self, alert: AlertEvent) -> str:
        return (f"[SmartCity ALERT] {alert.severity} | {alert.zone} | "
                f"CO2={alert.measured_value:.0f}ppm "
                f"(limit {alert.threshold:.0f}ppm) | {alert.timestamp}")


# ─── Concrete Strategy: Email ─────────────────────────────────────────────────

class EmailStrategy(NotificationStrategy):

    def channel_name(self) -> str:
        return "Email"

    def send(self, alert: AlertEvent, recipient_role: str) -> None:
        subject, body = self._format_email(alert)
        # In production: POST to SendGrid API here
        print(f"  [EMAIL-STRATEGY]  To     : {recipient_role}@smartcity.edu")
        print(f"  [EMAIL-STRATEGY]  Subject: {subject}")
        print(f"  [EMAIL-STRATEGY]  Body   : {body}")

    def _format_email(self, alert: AlertEvent):
        subject = (f"[{alert.severity}] Air Quality Alert — {alert.zone}")
        body    = (f"Alert ID    : {alert.alert_id}\n"
                   f"             Zone        : {alert.zone}\n"
                   f"             Sensor      : {alert.node_id}\n"
                   f"             CO2 Reading : {alert.measured_value:.0f} ppm "
                   f"(safe limit: {alert.threshold:.0f} ppm)\n"
                   f"             Severity    : {alert.severity}\n"
                   f"             Time        : {alert.timestamp}\n"
                   f"             Action      : {alert.message}")
        return subject, body


# ─── Concrete Strategy: Push Notification ────────────────────────────────────

class PushNotificationStrategy(NotificationStrategy):

    def channel_name(self) -> str:
        return "Push"

    def send(self, alert: AlertEvent, recipient_role: str) -> None:
        payload = self._build_push(alert)
        # In production: POST to Firebase Cloud Messaging API here
        print(f"  [PUSH-STRATEGY]   To     : {recipient_role} app users")
        print(f"  [PUSH-STRATEGY]   Payload: {payload}")

    def _build_push(self, alert: AlertEvent) -> str:
        return (f"title='{alert.severity}: {alert.zone}' "
                f"body='CO2 at {alert.measured_value:.0f}ppm — {alert.message}'")
