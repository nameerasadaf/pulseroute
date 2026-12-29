"""
Official Meta WhatsApp Cloud API client & delivery verification service.

SECURITY & HONESTY RULES:
- Credentials live strictly in backend environment variables — NEVER exposed to frontend/logs.
- Zero PHI: sends ONLY generic status-change templates directing users to sign in securely.
- NEVER marks a message as sent unless Meta responds HTTP 200/201 with a `messages[0].id` (wamid).
- Delivery statuses (`sent`, `delivered`, `read`, `failed`) update ONLY via HMAC-SHA256 verified
  Meta webhooks (`X-Hub-Signature-256`).
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

import httpx

WHATSAPP_CATEGORIES = (
    "emergency_status",
    "hospital_admission",
    "appointment_reminders",
)

GENERIC_MESSAGES: dict[str, str] = {
    "emergency_status": (
        "PULSEROUTE Update: Your emergency coordination status has changed. "
        "Sign in securely to the PULSEROUTE app to view details. "
        "For immediate emergency help, call 112."
    ),
    "hospital_admission": (
        "PULSEROUTE Update: There is a hospital admission status update linked to your account. "
        "Sign in securely to the PULSEROUTE app to view details. "
        "For urgent help, call 112."
    ),
    "appointment_reminders": (
        "PULSEROUTE Update: You have an appointment status update or reminder. "
        "Sign in securely to the PULSEROUTE app to view details. "
        "No medical details are shared via WhatsApp."
    ),
}

_E164_RE = re.compile(r"^\+?[1-9]\d{7,14}$")
_SAFE_STATUS_ORDER = {
    "not_connected": 0,
    "failed": 1,
    "accepted_by_provider": 2,
    "sent": 3,
    "delivered": 4,
    "read": 5,
}


@dataclass(frozen=True)
class WhatsAppConfig:
    enabled: bool
    api_version: str
    phone_number_id: str
    access_token: str
    app_secret: str
    webhook_verify_token: str
    template_lang: str
    template_names: dict[str, str]

    @property
    def is_send_configured(self) -> bool:
        return bool(self.enabled and self.phone_number_id and self.access_token)

    @property
    def is_webhook_configured(self) -> bool:
        return bool(self.app_secret and self.webhook_verify_token)


def load_whatsapp_config() -> WhatsAppConfig:
    return WhatsAppConfig(
        enabled=os.getenv("WHATSAPP_ENABLED", "false").strip().lower() == "true",
        api_version=os.getenv("WHATSAPP_API_VERSION", "v21.0").strip() or "v21.0",
        phone_number_id=os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip(),
        access_token=os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip(),
        app_secret=os.getenv("WHATSAPP_APP_SECRET", "").strip(),
        webhook_verify_token=os.getenv("WHATSAPP_WEBHOOK_VERIFY_TOKEN", "").strip(),
        template_lang=os.getenv("WHATSAPP_TEMPLATE_LANG", "en_US").strip() or "en_US",
        template_names={
            "emergency_status": os.getenv("WHATSAPP_TEMPLATE_EMERGENCY", "").strip(),
            "hospital_admission": os.getenv("WHATSAPP_TEMPLATE_ADMISSION", "").strip(),
            "appointment_reminders": os.getenv("WHATSAPP_TEMPLATE_APPOINTMENT", "").strip(),
        },
    )


def normalize_e164(phone: str) -> str:
    raw = re.sub(r"[\s\-()]+", "", str(phone or "").strip())
    if not _E164_RE.match(raw):
        raise ValueError("Enter a valid WhatsApp phone number in international format (e.g. +919876543210).")
    return raw.lstrip("+")


def mask_phone(phone: str | None) -> str:
    if not phone:
        return ""
    digits = re.sub(r"\D+", "", str(phone))
    if len(digits) <= 4:
        return "••••"
    return f"+{digits[:2]}{'•' * max(2, len(digits) - 6)}{digits[-4:]}"


def build_generic_message(category: str) -> str:
    if category not in GENERIC_MESSAGES:
        raise ValueError(f"Unsupported notification category: {category}")
    return GENERIC_MESSAGES[category]


def build_meta_payload(
    *,
    to_digits: str,
    category: str,
    config: WhatsAppConfig,
    use_template_if_set: bool = True,
) -> dict[str, Any]:
    """Build official Meta WhatsApp Cloud API payload containing ZERO PHI."""
    template_name = config.template_names.get(category, "") if use_template_if_set else ""
    if template_name:
        return {
            "messaging_product": "whatsapp",
            "to": to_digits,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": config.template_lang},
            },
        }
    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to_digits,
        "type": "text",
        "text": {
            "preview_url": False,
            "body": build_generic_message(category),
        },
    }


def send_whatsapp_message(
    *,
    to_phone: str,
    category: str,
    config: Optional[WhatsAppConfig] = None,
    http_client: Optional[httpx.Client] = None,
) -> dict[str, Any]:
    """
    Send a generic zero-PHI notification through the official Meta WhatsApp Cloud API.
    Returns an honest status record — NEVER claims sent without Meta confirming `messages[0].id`.
    """
    cfg = config or load_whatsapp_config()
    now = datetime.now(timezone.utc).isoformat()
    to_digits = normalize_e164(to_phone)
    message_preview = build_generic_message(category)
    masked = mask_phone(to_digits)

    if not cfg.is_send_configured:
        return {
            "sent": False,
            "delivery_status": "not_connected",
            "provider": "meta_whatsapp_cloud",
            "provider_message_id": None,
            "recipient_masked": masked,
            "category": category,
            "message_preview": message_preview,
            "error": "Meta WhatsApp Cloud API credentials are not enabled on the backend.",
            "created_at": now,
            "updated_at": now,
        }

    url = f"https://graph.facebook.com/{cfg.api_version}/{cfg.phone_number_id}/messages"
    payload = build_meta_payload(to_digits=to_digits, category=category, config=cfg)
    headers = {
        "Authorization": f"Bearer {cfg.access_token}",
        "Content-Type": "application/json",
    }

    owns_client = http_client is None
    client = http_client or httpx.Client(timeout=10.0)
    try:
        resp = client.post(url, json=payload, headers=headers)
        body: dict[str, Any] = {}
        try:
            body = resp.json()
        except Exception:
            body = {}

        if resp.status_code in (200, 201):
            messages = body.get("messages") or []
            wamid = messages[0].get("id") if (isinstance(messages, list) and messages and isinstance(messages[0], dict)) else None
            if wamid:
                return {
                    "sent": True,
                    "delivery_status": "accepted_by_provider",
                    "provider": "meta_whatsapp_cloud",
                    "provider_message_id": str(wamid),
                    "recipient_masked": masked,
                    "category": category,
                    "message_preview": message_preview,
                    "error": None,
                    "created_at": now,
                    "updated_at": now,
                }
            return {
                "sent": False,
                "delivery_status": "failed",
                "provider": "meta_whatsapp_cloud",
                "provider_message_id": None,
                "recipient_masked": masked,
                "category": category,
                "message_preview": message_preview,
                "error": "Provider response did not confirm a message ID.",
                "created_at": now,
                "updated_at": now,
            }

        err_obj = body.get("error") if isinstance(body.get("error"), dict) else {}
        err_code = err_obj.get("code")
        err_msg = str(err_obj.get("message") or f"HTTP {resp.status_code}")[:180]
        return {
            "sent": False,
            "delivery_status": "failed",
            "provider": "meta_whatsapp_cloud",
            "provider_message_id": None,
            "recipient_masked": masked,
            "category": category,
            "message_preview": message_preview,
            "error": f"Provider rejected message ({err_code or resp.status_code}): {err_msg}",
            "created_at": now,
            "updated_at": now,
        }
    except Exception:
        return {
            "sent": False,
            "delivery_status": "failed",
            "provider": "meta_whatsapp_cloud",
            "provider_message_id": None,
            "recipient_masked": masked,
            "category": category,
            "message_preview": message_preview,
            "error": "Unable to reach Meta WhatsApp Cloud API.",
            "created_at": now,
            "updated_at": now,
        }
    finally:
        if owns_client:
            client.close()


def verify_webhook_challenge(
    *,
    mode: str | None,
    verify_token: str | None,
    challenge: str | None,
    config: Optional[WhatsAppConfig] = None,
) -> Optional[str]:
    cfg = config or load_whatsapp_config()
    if not cfg.webhook_verify_token:
        return None
    if mode != "subscribe" or not verify_token or not challenge:
        return None
    if not hmac.compare_digest(verify_token, cfg.webhook_verify_token):
        return None
    return challenge


def verify_webhook_signature(
    *,
    raw_body: bytes,
    signature_header: str | None,
    config: Optional[WhatsAppConfig] = None,
) -> bool:
    """Strictly verify Meta `X-Hub-Signature-256` HMAC-SHA256. Fails closed if secret missing."""
    cfg = config or load_whatsapp_config()
    if not cfg.app_secret:
        return False
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    provided = signature_header.split("=", 1)[1].strip().lower()
    expected = hmac.new(cfg.app_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(provided, expected)


def extract_webhook_statuses(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract verified delivery status transitions (`sent`, `delivered`, `read`, `failed`) from Meta webhook."""
    updates: list[dict[str, Any]] = []
    for entry in (payload.get("entry") or []):
        for change in (entry.get("changes") or []):
            val = change.get("value") or {}
            for st in (val.get("statuses") or []):
                wamid = st.get("id")
                status = str(st.get("status") or "").strip().lower()
                if not wamid or status not in ("sent", "delivered", "read", "failed"):
                    continue
                err_info = None
                if st.get("errors") and isinstance(st["errors"], list) and isinstance(st["errors"][0], dict):
                    e0 = st["errors"][0]
                    err_info = f"{e0.get('code', 'err')}: {str(e0.get('title') or e0.get('message') or 'failed')[:120]}"
                updates.append({
                    "provider_message_id": str(wamid),
                    "delivery_status": status,
                    "timestamp": st.get("timestamp"),
                    "error": err_info,
                })
    return updates


def should_advance_status(current_status: str, new_status: str) -> bool:
    if new_status == "failed":
        return current_status not in ("delivered", "read")
    return _SAFE_STATUS_ORDER.get(new_status, -1) > _SAFE_STATUS_ORDER.get(current_status, -1)
