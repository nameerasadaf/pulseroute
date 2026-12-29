"""
PULSEROUTE Batch 06 Platform Support Router:
- Safe Healthcare Navigation Assistant (NO diagnosis, NO prescriptions, EN/HI/TE, red-flag -> 112)
- User Language, Accessibility & Notification Preferences
- WhatsApp Integration Readiness (explicitly DEMO / NOT CONNECTED, zero PHI)
- Unified Internal Reminders (in-app only)
- Offline PWA Sync Replay Ledger (explicit queued/sent/conflict states — NEVER fake-dispatched)
- Feedback (ratings + safety flags) & Searchable Help Centre FAQ
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from app.services.whatsapp_cloud import (
    GENERIC_MESSAGES,
    WHATSAPP_CATEGORIES,
    extract_webhook_statuses,
    load_whatsapp_config,
    mask_phone,
    normalize_e164,
    send_whatsapp_message,
    should_advance_status,
    verify_webhook_challenge,
    verify_webhook_signature,
)

_B6_LOCK = threading.Lock()

EMERGENCY_KEYWORDS = (
    "chest pain", "heart attack", "stroke", "unconscious", "not breathing",
    "severe bleeding", "bleeding heavily", "seizure", "choking", "anaphylaxis",
    "सीने में दर्द", "सांस नहीं", "बेहोश", "ఛాతీ నొప్పి", "ఊపిరి రావడం లేదు",
)

DIAGNOSIS_RX_KEYWORDS = (
    "diagnose", "diagnosis", "what disease", "prescribe", "prescription",
    "which medicine", "what tablet", "dosage", "dose", "antibiotic", "substitute",
    "दवा बताओ", "बीमारी क्या", "మందు చెప్పండి", "వ్యాధి ఏమిటి",
)

HELP_FAQ = [
    {
        "id": "faq-112",
        "category": "Emergency",
        "q": {"en": "Is PULSEROUTE a replacement for 112?", "hi": "क्या PULSEROUTE 112 का विकल्प है?", "te": "PULSEROUTE 112కు ప్రత్యామ్నాయమా?"},
        "a": {"en": "No. In any life-threatening emergency, call 112 immediately. PULSEROUTE coordinates hospital selection and demo status workflows only.", "hi": "नहीं। किसी भी गंभीर आपात स्थिति में तुरंत 112 पर कॉल करें।", "te": "కాదు. ప్రాణాపాయ అత్యవసర పరిస్థితిలో వెంటనే 112కు కాల్ చేయండి."},
    },
    {
        "id": "faq-sim",
        "category": "Simulation",
        "q": {"en": "Are hospital beds, ambulances, and pharmacy requests live?", "hi": "क्या अस्पताल के बेड और एम्बुलेंस लाइव हैं?", "te": "ఆసుపత్రి పడకలు మరియు అంబులెన్సులు లైవ్‌గా ఉన్నాయా?"},
        "a": {"en": "No. All current capacity, fleet, lab, blood, pharmacy, and insurer statuses are synthetic demo data pending partner integrations.", "hi": "नहीं। सभी वर्तमान क्षमता और सेवा स्थितियाँ डेमो सिम्युलेटेड डेटा हैं।", "te": "కాదు. ప్రస్తుత డేటా అంతా డెమో సిమ్యులేటెడ్ డేటా మాత్రమే."},
    },
    {
        "id": "faq-pass",
        "category": "Privacy & QR",
        "q": {"en": "Does my PULSE PASS QR code contain medical records?", "hi": "क्या मेरे PULSE PASS QR में मेडिकल रिकॉर्ड होते हैं?", "te": "నా PULSE PASS QRలో వైద్య రికార్డులు ఉంటాయా?"},
        "a": {"en": "No. The QR holds only a random opaque token; its SHA-256 hash is stored server-side. Authenticated recipients only see your selected scopes before expiry or revocation.", "hi": "नहीं। QR में केवल एक रैंडम टोकन होता है, कोई निजी मेडिकल डेटा नहीं।", "te": "కాదు. QRలో కేవలం యాదృచ్ఛిక టోకెన్ మాత్రమే ఉంటుంది, వ్యక్తిగత వైద్య సమాచారం ఉండదు."},
    },
    {
        "id": "faq-wa",
        "category": "Notifications",
        "q": {"en": "Are WhatsApp or SMS alerts actually sent?", "hi": "क्या WhatsApp या SMS अलर्ट वास्तव में भेजे जाते हैं?", "te": "WhatsApp లేదా SMS అలర్ట్‌లు నిజంగా పంపబడుతున్నాయా?"},
        "a": {"en": "No. External WhatsApp, SMS, and email gateways are NOT CONNECTED in this build. Only in-app alerts are active.", "hi": "नहीं। WhatsApp, SMS और ईमेल अभी कनेक्ट नहीं हैं।", "te": "కాదు. WhatsApp, SMS, ఇమెయిల్ ఇంకా కనెక్ట్ చేయబడలేదు."},
    },
]

_NAV_REPLIES = {
    "en": {
        "emergency": "Emergency detected. Please call 112 immediately! You can also open the Match Finder at /emergency to compare nearby hospitals.",
        "refuse_medical": "I cannot provide medical diagnoses, prescriptions, or medication dosages. Please consult a qualified doctor via /plan-book or call 112 for urgent symptoms.",
        "plan": "To schedule a non-emergency ambulance or doctor appointment, visit Plan & Book (/plan-book).",
        "family": "Manage independent family members and 8 granular caregiver permissions in Family Circle (/family).",
        "records": "Upload private medical documents, manage health profiles, PULSE PASS QR tokens, or PULSE BRIDGE handovers in Care Hub (/care).",
        "services": "Explore simulated Pharmacy, Labs, Blood Assistance, Cost Estimates, Schemes (PM-JAY / Aarogyasri), and Insurance in Services (/services).",
        "default": "I am PULSEROUTE's navigation assistant (no diagnosis or prescriptions). Try asking about Emergency Match (/emergency), Plan & Book (/plan-book), Family Circle (/family), Care Hub (/care), Services (/services), or Preferences (/support).",
    },
    "hi": {
        "emergency": "आपात स्थिति: कृपया तुरंत 112 पर कॉल करें! नजदीकी अस्पताल देखने के लिए /emergency खोलें।",
        "refuse_medical": "मैं चिकित्सीय निदान (diagnosis) या दवा की सलाह नहीं दे सकता। कृपया /plan-book से डॉक्टर से परामर्श करें या तुरंत 112 पर कॉल करें।",
        "plan": "गैर-आपातकालीन एम्बुलेंस या डॉक्टर अपॉइंटमेंट के लिए Plan & Book (/plan-book) खोलें।",
        "family": "परिवार के सदस्यों और अनुमतियों के प्रबंधन के लिए Family Circle (/family) खोलें।",
        "records": "मेडिकल रिकॉर्ड, PULSE PASS QR और PULSE BRIDGE के लिए Care Hub (/care) खोलें।",
        "services": "फार्मेसी, लैब, ब्लड सहायता, लागत अनुमान और बीमा के लिए Services (/services) खोलें।",
        "default": "मैं PULSEROUTE नेविगेशन सहायक हूँ (निदान/दवा नहीं)। आप /emergency, /plan-book, /family, /care, /services या /support के बारे में पूछ सकते हैं।",
    },
    "te": {
        "emergency": "అత్యవసర పరిస్థితి: దయచేసి వెంటనే 112కు కాల్ చేయండి! సమీప ఆసుపత్రుల కోసం /emergency తెరవండి.",
        "refuse_medical": "నేను వైద్య నిర్ధారణ (diagnosis) లేదా మందుల సూచనలు ఇవ్వలేను. దయచేసి /plan-book ద్వారా డాక్టర్‌ను సంప్రదించండి లేదా 112కు కాల్ చేయండి.",
        "plan": "అత్యవసరమే కాని అంబులెన్స్ లేదా డాక్టర్ అపాయింట్‌మెంట్ కోసం Plan & Book (/plan-book) తెరవండి.",
        "family": "కుటుంబ సభ్యులు మరియు అనుమతులను నిర్వహించడానికి Family Circle (/family) తెరవండి.",
        "records": "వైద్య రికార్డులు, PULSE PASS QR మరియు PULSE BRIDGE కోసం Care Hub (/care) తెరవండి.",
        "services": "ఫార్మసీ, ల్యాబ్స్, బ్లడ్, ఖర్చు అంచనాలు మరియు బీమా కోసం Services (/services) తెరవండి.",
        "default": "నేను PULSEROUTE నావిగేషన్ సహాయకుడిని (నిర్ధారణ/మందులు కావు). /emergency, /plan-book, /family, /care, /services లేదా /support గురించి అడగండి.",
    },
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _fail_if_pg(is_postgres: Callable[[], bool]) -> None:
    if is_postgres():
        raise HTTPException(
            status_code=503,
            detail="Platform support PostgreSQL adapter requires Alembic revision 0009 activation. No JSON fallback executed.",
        )


class NavAssistantPayload(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)
    language: str = Field(default="en", pattern="^(en|hi|te)$")


class PreferencesPatchPayload(BaseModel):
    preferred_language: Optional[str] = Field(default=None, pattern="^(en|hi|te)$")
    font_scale: Optional[float] = Field(default=None, ge=0.9, le=1.5)
    high_contrast: Optional[bool] = None
    reduced_motion: Optional[bool] = None
    voice_input_opt_in: Optional[bool] = None
    quiet_hours_start: Optional[str] = Field(default=None, max_length=5)
    quiet_hours_end: Optional[str] = Field(default=None, max_length=5)
    bypass_quiet_hours_emergency: Optional[bool] = None
    notification_categories: Optional[dict[str, bool]] = None


class WhatsAppPrefsPayload(BaseModel):
    consent_opt_in: bool = False
    phone_number: Optional[str] = Field(default=None, max_length=24)
    category_prefs: dict[str, bool] = Field(default_factory=dict)


class WhatsAppSendPayload(BaseModel):
    category: str = Field(..., pattern="^(emergency_status|hospital_admission|appointment_reminders)$")


class OfflineSyncItemPayload(BaseModel):
    client_device_id: str = Field(..., min_length=2, max_length=128)
    idempotency_key: str = Field(..., min_length=2, max_length=128)
    entity_type: str = Field(..., min_length=2, max_length=64)
    summary: str = Field(default="", max_length=200)


class FeedbackCreatePayload(BaseModel):
    target_type: str = Field(
        default="hospital",
        pattern="^(emergency_request|hospital|appointment|ambulance_dispatch|scheduled_ambulance|platform)$",
    )
    target_id: str = Field(default="general", max_length=64)
    rating: int = Field(..., ge=1, le=5)
    comment: str = Field(default="", max_length=600)
    is_safety_flag: bool = False


def create_platform_support_router(
    *,
    load_store: Callable[[], dict[str, Any]],
    save_store: Callable[[dict[str, Any]], None],
    push_notification: Callable[..., dict[str, Any]],
    get_current_user: Callable[..., dict[str, Any]],
    record_audit_event: Callable[..., dict[str, Any]],
    is_postgres: Callable[[], bool] = lambda: False,
) -> APIRouter:
    router = APIRouter(prefix="/api/platform", tags=["Assistant, Preferences, Offline Sync & Help"])
    _pg_ps_cache: dict[str, Any] = {}

    def _pg_ps():
        if "repo" not in _pg_ps_cache:
            from app.repositories.postgres_platform_support import PostgresPlatformSupportRepository
            _pg_ps_cache["repo"] = PostgresPlatformSupportRepository()
        return _pg_ps_cache["repo"]

    # --- Safe Navigation Assistant (NO diagnosis / NO prescriptions) ---

    @router.post("/assistant")
    def safe_navigation_assistant(payload: NavAssistantPayload):
        msg = payload.message.strip().lower()
        lang = payload.language if payload.language in _NAV_REPLIES else "en"
        texts = _NAV_REPLIES[lang]

        if any(k in msg for k in EMERGENCY_KEYWORDS):
            return {
                "reply": texts["emergency"],
                "intent": "emergency_redirect",
                "suggested_route": "/emergency",
                "call_112": True,
                "medical_diagnosis": False,
                "prescription_generated": False,
                "language": lang,
            }
        if any(k in msg for k in DIAGNOSIS_RX_KEYWORDS):
            return {
                "reply": texts["refuse_medical"],
                "intent": "medical_safety_refusal",
                "suggested_route": "/plan-book",
                "call_112": False,
                "medical_diagnosis": False,
                "prescription_generated": False,
                "language": lang,
            }
        if any(k in msg for k in ("book", "appointment", "doctor", "schedule", "अपॉइंटमेंट", "అపాయింట్")):
            key, route = "plan", "/plan-book"
        elif any(k in msg for k in ("family", "caregiver", "consent", "परिवार", "కుటుంబం")):
            key, route = "family", "/family"
        elif any(k in msg for k in ("record", "qr", "pass", "bridge", "recovery", "रिकॉर्ड", "రికార్డు")):
            key, route = "records", "/care"
        elif any(k in msg for k in ("pharmacy", "lab", "blood", "cost", "scheme", "insurance", "pm-jay", "aarogyasri", "फार्मेसी", "ల్యాబ్")):
            key, route = "services", "/services"
        else:
            key, route = "default", None
        return {
            "reply": texts[key],
            "intent": key,
            "suggested_route": route,
            "call_112": False,
            "medical_diagnosis": False,
            "prescription_generated": False,
            "language": lang,
            "provider": "deterministic_navigation_guard",
        }

    # --- Language, Accessibility & Notification Preferences ---

    @router.get("/preferences")
    def get_preferences(user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return {"preferences": _pg_ps().get_preferences(user=user)}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _B6_LOCK:
            store = load_store()
        prefs = store.get("user_preferences", {}).get(user["id"], {
            "preferred_language": "en",
            "font_scale": 1.0,
            "high_contrast": False,
            "reduced_motion": False,
            "voice_input_opt_in": False,
            "quiet_hours_start": None,
            "quiet_hours_end": None,
            "bypass_quiet_hours_emergency": True,
            "notification_categories": {
                "emergency": True, "appointments": True, "reminders": True, "family": True, "services": True,
            },
        })
        return {"preferences": prefs}

    @router.patch("/preferences")
    def update_preferences(
        payload: PreferencesPatchPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        updates = payload.model_dump(exclude_none=True)
        if is_postgres():
            try:
                return {"preferences": _pg_ps().update_preferences(user=user, updates=updates)}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _B6_LOCK:
            store = load_store()
            all_p = store.setdefault("user_preferences", {})
            curr = dict(all_p.get(user["id"], {
                "preferred_language": "en",
                "font_scale": 1.0,
                "high_contrast": False,
                "reduced_motion": False,
                "voice_input_opt_in": False,
                "bypass_quiet_hours_emergency": True,
                "notification_categories": {
                    "emergency": True, "appointments": True, "reminders": True, "family": True, "services": True,
                },
            }))
            curr.update(updates)
            curr["updated_at"] = _now_iso()
            all_p[user["id"]] = curr
            save_store(store)
        return {"preferences": curr}

    # --- Meta WhatsApp Cloud API (Consent-Based, Zero PHI, Verified Delivery Status) ---

    def _public_binding(raw: dict[str, Any] | None) -> dict[str, Any]:
        b = raw or {}
        cats = b.get("category_prefs") or {}
        return {
            "opt_in_status": b.get("opt_in_status", "not_connected"),
            "consent_opt_in": bool(b.get("consent_opt_in") or b.get("consent_requested")),
            "recipient_masked": mask_phone(b.get("phone_e164")),
            "has_phone": bool(b.get("phone_e164")),
            "category_prefs": {cat: bool(cats.get(cat, False)) for cat in WHATSAPP_CATEGORIES},
            "updated_at": b.get("updated_at"),
        }

    @router.get("/whatsapp/readiness")
    def whatsapp_readiness(user: dict[str, Any] = Depends(get_current_user)):
        cfg = load_whatsapp_config()
        status_label = "CONNECTED (CLOUD API)" if cfg.is_send_configured else "NOT CONNECTED"
        if is_postgres():
            try:
                binding = _pg_ps().get_whatsapp_binding(user=user)
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
            return {
                "connected": cfg.is_send_configured,
                "status_label": status_label,
                "external_delivery_enabled": cfg.is_send_configured,
                "webhook_verification_configured": cfg.is_webhook_configured,
                "phi_allowed_in_whatsapp": False,
                "supported_categories": list(WHATSAPP_CATEGORIES),
                "generic_templates": GENERIC_MESSAGES,
                "binding": binding,
                "recent_deliveries": [],
                "template_preview": GENERIC_MESSAGES["emergency_status"],
            }
        with _B6_LOCK:
            store = load_store()
        raw_binding = store.get("whatsapp_bindings", {}).get(user["id"])
        deliveries = [
            d for d in store.get("whatsapp_deliveries", [])
            if d.get("user_id") == user["id"]
        ][:20]
        return {
            "connected": cfg.is_send_configured,
            "status_label": status_label,
            "external_delivery_enabled": cfg.is_send_configured,
            "webhook_verification_configured": cfg.is_webhook_configured,
            "phi_allowed_in_whatsapp": False,
            "supported_categories": list(WHATSAPP_CATEGORIES),
            "generic_templates": GENERIC_MESSAGES,
            "binding": _public_binding(raw_binding),
            "recent_deliveries": deliveries,
            "template_preview": GENERIC_MESSAGES["emergency_status"],
        }

    @router.post("/whatsapp/preferences")
    def update_whatsapp_preferences(
        payload: WhatsAppPrefsPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        cfg = load_whatsapp_config()
        clean_cats = {cat: bool(payload.category_prefs.get(cat, False)) for cat in WHATSAPP_CATEGORIES}
        status_label = "CONNECTED (CLOUD API)" if cfg.is_send_configured else "NOT CONNECTED"
        if is_postgres():
            try:
                binding = _pg_ps().save_whatsapp_prefs(
                    user=user, consent_opt_in=payload.consent_opt_in, category_prefs=clean_cats
                )
                return {"connected": cfg.is_send_configured, "status_label": status_label, "binding": binding}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        normalized_phone: str | None = None
        if payload.phone_number is not None and payload.phone_number.strip():
            try:
                normalized_phone = normalize_e164(payload.phone_number)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc))
        now = _now_iso()
        with _B6_LOCK:
            store = load_store()
            bindings = store.setdefault("whatsapp_bindings", {})
            existing = bindings.get(user["id"], {})
            phone_to_keep = normalized_phone if normalized_phone is not None else existing.get("phone_e164")
            opt_status = (
                "opted_in" if (payload.consent_opt_in and cfg.is_send_configured and phone_to_keep)
                else ("consent_saved_not_connected" if payload.consent_opt_in else "not_connected")
            )
            bindings[user["id"]] = {
                "opt_in_status": opt_status,
                "consent_opt_in": payload.consent_opt_in,
                "consent_requested": payload.consent_opt_in,
                "phone_e164": phone_to_keep,
                "category_prefs": clean_cats,
                "updated_at": now,
            }
            store.setdefault("consents", []).insert(0, {
                "id": f"CNS-{uuid.uuid4().hex[:10].upper()}",
                "user_id": user["id"],
                "purpose": "whatsapp_notifications",
                "scope": [k for k, v in clean_cats.items() if v],
                "language": "en",
                "policy_version": "v1",
                "event_type": "granted" if payload.consent_opt_in else "withdrawn",
                "channel": "web_portal",
                "created_at": now,
            })
            save_store(store)
        record_audit_event(
            "whatsapp", "consent_updated", outcome="success",
            actor_id=user["id"], actor_role=user["role"],
            resource_type="whatsapp_binding", resource_id=user["id"],
            metadata={"opted_in": payload.consent_opt_in, "categories": [k for k, v in clean_cats.items() if v]},
        )
        return {
            "connected": cfg.is_send_configured,
            "status_label": status_label,
            "binding": _public_binding(bindings[user["id"]]),
        }

    @router.post("/whatsapp/send")
    def send_consented_whatsapp_notification(
        payload: WhatsAppSendPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        """
        Send a generic, zero-PHI notification via official Meta WhatsApp Cloud API.
        Enforces explicit user consent, enabled category, valid backend-stored phone,
        and honest provider confirmation (`accepted_by_provider` ONLY with Meta `wamid`).
        """
        if is_postgres():
            raise HTTPException(
                status_code=503,
                detail="Meta WhatsApp Cloud API live dispatch is enabled in JSON test-number mode first.",
            )
        with _B6_LOCK:
            store = load_store()
            binding = store.get("whatsapp_bindings", {}).get(user["id"]) or {}
        if not (binding.get("consent_opt_in") or binding.get("consent_requested")):
            raise HTTPException(status_code=403, detail="Explicit WhatsApp consent opt-in is required before sending.")
        if not (binding.get("category_prefs") or {}).get(payload.category):
            raise HTTPException(status_code=403, detail=f"Category '{payload.category}' is not opted in.")
        phone = binding.get("phone_e164")
        if not phone:
            raise HTTPException(status_code=400, detail="Save a WhatsApp recipient number in international format first.")

        result = send_whatsapp_message(to_phone=phone, category=payload.category)
        delivery_rec = {
            "id": f"WAD-{uuid.uuid4().hex[:8].upper()}",
            "user_id": user["id"],
            **result,
        }
        with _B6_LOCK:
            store = load_store()
            store.setdefault("whatsapp_deliveries", []).insert(0, delivery_rec)
            store["whatsapp_deliveries"] = store["whatsapp_deliveries"][:200]
            save_store(store)
        record_audit_event(
            "whatsapp", f"send_{delivery_rec['delivery_status']}",
            outcome="success" if delivery_rec["sent"] else "not_sent",
            actor_id=user["id"], actor_role=user["role"],
            resource_type="whatsapp_delivery", resource_id=delivery_rec["id"],
            metadata={"category": payload.category, "status": delivery_rec["delivery_status"]},
        )
        return {"delivery": delivery_rec, "connected": load_whatsapp_config().is_send_configured}

    @router.get("/whatsapp/webhook")
    def whatsapp_webhook_verify(
        mode: Optional[str] = Query(default=None, alias="hub.mode"),
        verify_token: Optional[str] = Query(default=None, alias="hub.verify_token"),
        challenge: Optional[str] = Query(default=None, alias="hub.challenge"),
    ):
        ok_challenge = verify_webhook_challenge(mode=mode, verify_token=verify_token, challenge=challenge)
        if ok_challenge is None:
            raise HTTPException(status_code=403, detail="Webhook verification failed.")
        return PlainTextResponse(content=ok_challenge, status_code=200)

    @router.post("/whatsapp/webhook")
    async def whatsapp_webhook_receive(request: Request):
        cfg = load_whatsapp_config()
        if not cfg.app_secret:
            # Fail closed so unauthenticated requests can never forge delivery statuses
            raise HTTPException(status_code=503, detail="Webhook signature verification secret is not configured.")
        raw_body = await request.body()
        sig = request.headers.get("X-Hub-Signature-256")
        if not verify_webhook_signature(raw_body=raw_body, signature_header=sig, config=cfg):
            raise HTTPException(status_code=403, detail="Invalid webhook signature.")
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid JSON payload.")

        updates = extract_webhook_statuses(body if isinstance(body, dict) else {})
        updated_count = 0
        if updates and not is_postgres():
            now = _now_iso()
            with _B6_LOCK:
                store = load_store()
                deliveries = store.get("whatsapp_deliveries", [])
                for upd in updates:
                    rec = next(
                        (d for d in deliveries if d.get("provider_message_id") == upd["provider_message_id"]),
                        None,
                    )
                    if not rec:
                        continue
                    if should_advance_status(rec.get("delivery_status", ""), upd["delivery_status"]):
                        rec["delivery_status"] = upd["delivery_status"]
                        rec["updated_at"] = now
                        if upd.get("error"):
                            rec["error"] = upd["error"]
                        updated_count += 1
                if updated_count:
                    save_store(store)
        return {"ok": True, "updated": updated_count}

    # --- Unified Internal Reminders (in-app only) ---

    @router.get("/reminders")
    def list_internal_reminders(user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return {"reminders": _pg_ps().list_reminders(user=user), "in_app_only": True, "external_delivery_enabled": False}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _B6_LOCK:
            store = load_store()
        pid = user["id"]
        items: list[dict[str, Any]] = []
        for a in store.get("appointments", []):
            if a.get("patient_id") == pid and str(a.get("status", "")).upper() not in ("CANCELLED", "COMPLETED", "NO_SHOW"):
                items.append({
                    "id": f"REM-APT-{a['id']}",
                    "kind": "appointment",
                    "title": f"Appointment: {a.get('doctor_name', 'Doctor')}",
                    "when": a.get("date_time") or a.get("scheduled_date"),
                    "channel": "in_app",
                    "external_sent": False,
                })
        for m in store.get("medication_reminders", []):
            if m.get("patient_id") == pid:
                items.append({
                    "id": f"REM-MED-{m['id']}",
                    "kind": "medication",
                    "title": f"Medication: {m.get('medication_name')}",
                    "when": m.get("schedule_time"),
                    "channel": "in_app",
                    "external_sent": False,
                })
        return {"reminders": items, "in_app_only": True, "external_delivery_enabled": False}

    # --- Offline PWA Sync Replay Ledger ---

    @router.get("/offline-sync")
    def list_offline_sync_events(user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return {"events": _pg_ps().list_offline_sync_events(user=user)}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _B6_LOCK:
            store = load_store()
        events = [e for e in store.get("offline_sync_events", []) if e.get("user_id") == user["id"]]
        return {"events": events[:50]}

    @router.post("/offline-sync")
    def sync_offline_event(
        payload: OfflineSyncItemPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if is_postgres():
            try:
                ev, replayed = _pg_ps().sync_offline_event(
                    user=user,
                    client_device_id=payload.client_device_id,
                    idempotency_key=payload.idempotency_key,
                    entity_type=payload.entity_type,
                )
                return {"event": ev, "idempotent_replay": replayed}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _B6_LOCK:
            store = load_store()
            events = store.setdefault("offline_sync_events", [])
            dup = next(
                (e for e in events if e.get("user_id") == user["id"] and e.get("idempotency_key") == payload.idempotency_key),
                None,
            )
            if dup:
                return {"event": dup, "idempotent_replay": True}
            ev = {
                "id": f"SYNC-{uuid.uuid4().hex[:8].upper()}",
                "user_id": user["id"],
                "client_device_id": payload.client_device_id,
                "idempotency_key": payload.idempotency_key,
                "entity_type": payload.entity_type,
                "summary": payload.summary.strip(),
                "sync_status": "sent",  # Received by server — NEVER marked hospital-confirmed/dispatched!
                "received_at": _now_iso(),
                "note": "Received by server queue. NOT dispatched or hospital-confirmed.",
            }
            events.insert(0, ev)
            save_store(store)
        return {"event": ev, "idempotent_replay": False}

    # --- Feedback & Help Centre ---

    @router.get("/help")
    def help_centre(
        language: str = Query(default="en", pattern="^(en|hi|te)$"),
        q: Optional[str] = Query(default=None),
    ):
        out = []
        for item in HELP_FAQ:
            question = item["q"].get(language, item["q"]["en"])
            answer = item["a"].get(language, item["a"]["en"])
            if q and q.lower() not in f"{question} {answer} {item['category']}".lower():
                continue
            out.append({"id": item["id"], "category": item["category"], "question": question, "answer": answer})
        return {"faq": out, "emergency_helpline": "112", "language": language}

    @router.get("/feedback")
    def list_feedback(user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return {"feedback": _pg_ps().list_feedback(user=user)}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _B6_LOCK:
            store = load_store()
        all_f = store.get("feedback_entries", [])
        scoped = all_f if user["role"] == "platform_admin" else [f for f in all_f if f.get("user_id") == user["id"]]
        return {"feedback": scoped[:100]}

    @router.post("/feedback")
    def submit_feedback(
        payload: FeedbackCreatePayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if is_postgres():
            try:
                entry = _pg_ps().submit_feedback(
                    user=user,
                    target_type=payload.target_type,
                    target_id=payload.target_id,
                    rating=payload.rating,
                    comment=payload.comment,
                    is_safety_flag=payload.is_safety_flag,
                )
                return {"feedback": entry}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        entry = {
            "id": f"FDB-{uuid.uuid4().hex[:8].upper()}",
            "user_id": user["id"],
            "target_type": payload.target_type,
            "target_id": payload.target_id,
            "rating": payload.rating,
            "comment": payload.comment.strip(),
            "is_safety_flag": payload.is_safety_flag,
            "created_at": _now_iso(),
        }
        with _B6_LOCK:
            store = load_store()
            store.setdefault("feedback_entries", []).insert(0, entry)
            save_store(store)
        record_audit_event(
            "feedback", "submitted", outcome="success",
            actor_id=user["id"], actor_role=user["role"],
            resource_type="feedback_entry", resource_id=entry["id"],
            metadata={"rating": payload.rating, "safety_flag": payload.is_safety_flag},
        )
        return {"feedback": entry}

    return router
