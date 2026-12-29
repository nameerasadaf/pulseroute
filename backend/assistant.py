import os
from typing import Any, Dict, List, Optional
import httpx

DISCLAIMER = (
    "Informational only: PULSEROUTE Smart Assistant does NOT diagnose medical conditions, "
    "prescribe medication, or replace professional medical judgment. In a life-threatening "
    "emergency, call 112 immediately."
)

SYSTEM_PROMPT = (
    "You are the PULSEROUTE Smart Assistant, an informational healthcare coordination guide. "
    "Help users navigate PULSEROUTE, explain hospital facilities and matching criteria, summarize "
    "user-entered details for emergency handover, and remind users about helpline 112 when urgent. "
    "STRICT SAFETY RULES: Never diagnose medical conditions. Never prescribe or recommend specific "
    "medications or dosages. Never instruct a patient to go home or delay emergency care. "
    "Keep answers concise, calm, structured, and clearly note when data is simulated."
)

def _build_local_reply(message: str, context: Optional[Dict[str, Any]] = None) -> str:
    q = message.lower().strip()
    ctx = context or {}

    if any(k in q for k in ["diagnos", "what do i have", "medicine", "tablet", "dose", "prescrib", "pill", "treatment"]):
        return (
            "I cannot diagnose medical conditions or recommend medications. "
            "If someone is experiencing concerning or urgent symptoms, please call **112** immediately "
            "or proceed to the nearest equipped emergency department for evaluation by a qualified doctor.\n\n"
            "I *can* help you prepare a clear handover summary of the symptoms, allergies, and medical "
            "history you entered so emergency staff can review it faster."
        )

    if any(k in q for k in ["handover", "summary", "share", "staff", "prepare"]):
        patient = ctx.get("patient_name") or "Patient"
        age = ctx.get("age") or "Not specified"
        category = ctx.get("category") or "Not specified"
        allergies = ctx.get("allergies") or "None listed"
        conditions = ctx.get("conditions") or "None listed"
        desc = ctx.get("description") or "Not provided yet"
        hospital = ctx.get("selected_hospital") or "Pending selection"
        return (
            f"**Draft Emergency Handover Summary (Verify with family/patient)**\n"
            f"- **Patient:** {patient} (Age: {age})\n"
            f"- **Emergency Category:** {category}\n"
            f"- **Reported Situation:** {desc}\n"
            f"- **Known Allergies:** {allergies}\n"
            f"- **Existing Conditions:** {conditions}\n"
            f"- **Target Hospital:** {hospital}\n\n"
            "Share this summary with paramedics or triage staff upon arrival. Remember to confirm critical "
            "details verbally. For immediate emergency dispatch, call **112**."
        )

    if any(k in q for k in ["why", "rank", "match", "nearest", "score", "recommend"]):
        return (
            "PULSEROUTE does **not** simply recommend the nearest hospital. Each hospital is scored out of 100 using:\n"
            "1. **Medical speciality suitability** (30 pts)\n"
            "2. **Required equipment availability** (20 pts)\n"
            "3. **Hospital facilities** like Cardiac ICU, Stroke Unit, or Burns ICU (15 pts)\n"
            "4. **Reported bed, ICU & ER capacity** (18 pts)\n"
            "5. **On-duty doctor availability** (9 pts)\n"
            "6. **Distance & estimated travel time** (8 pts)\n\n"
            "If a nearby clinic lacks required specialities or equipment (for example, no Cath Lab for a cardiac case), "
            "it is capped low so a clinically suitable hospital ranks higher. Remember: a hospital is marked "
            "**Confirmed** only after its staff accepts the request in the Hospital Dashboard."
        )

    if any(k in q for k in ["ambulance", "transport", "track", "driver"]):
        return (
            "In the **Ambulance & Tracking** section you can:\n"
            "- Request a simulated ALS/BLS ambulance linked to your emergency request.\n"
            "- Track status progression from *Request submitted* to *Arrived at hospital*.\n"
            "- View the map route between pickup, ambulance, and destination hospital.\n"
            "- Switch to **Own Transportation** if family members are driving directly.\n\n"
            "*Important:* Ambulance tracking in this prototype is **simulated**. For real emergency dispatch in India, call **112**."
        )

    if any(k in q for k in ["hospital portal", "accept", "reject", "staff", "dashboard", "bed"]):
        return (
            "Switch to the **Hospital Administrator** role from the Login/Role Switcher to:\n"
            "- Update open beds, ICU capacity, ER bays, ventilators, specialities, and equipment.\n"
            "- Review incoming emergency requests with patient allergies and context.\n"
            "- **Accept** or **Reject** requests (with a required reason when rejecting).\n\n"
            "Accepting a request immediately updates the **Patient Dashboard** with confirmation and triggers an in-app notification."
        )

    if any(k in q for k in ["how", "use", "start", "where", "navigate", "help"]):
        return (
            "Here is how to navigate PULSEROUTE quickly:\n"
            "1. **Patient Dashboard → New Emergency Request:** Enter details and emergency category.\n"
            "2. **Smart Matching:** Compare ranked hospitals with explanations and map routes.\n"
            "3. **Send Request & Ambulance:** Submit to a suitable hospital (status starts as *Pending Confirmation*) and choose ambulance or self-transport.\n"
            "4. **Hospital Portal:** Log in as Hospital Admin to accept/reject and sync confirmation back to the patient.\n"
            "5. **Doctors & Records:** Browse doctors, request follow-ups, and review sample records/e-prescriptions."
        )

    if any(k in q for k in ["112", "sos", "urgent", "emergency", "no bed", "full"]):
        return (
            "If this is an active medical emergency, **call 112 immediately**. "
            "PULSEROUTE coordinates hospital information and is **not** a replacement for official emergency services.\n\n"
            "If a hospital shows full capacity or has not confirmed yet, never go home or wait passively during an emergency — "
            "head to the nearest equipped emergency department for stabilization and ask emergency teams to coordinate a transfer."
        )

    return (
        "I am the **PULSEROUTE Smart Assistant** (Demo Mode). I can help you:\n"
        "- Explain **how hospital matching ranks** hospitals beyond nearest distance.\n"
        "- **Prepare an emergency handover summary** from the details you entered.\n"
        "- Guide you to **Emergency Request**, **Map & Tracking**, **Hospital Portal**, or **Doctors & Records**.\n"
        "- Clarify what simulated vs. confirmed statuses mean.\n\n"
        "Try asking: *\"Prepare a handover summary\"* or *\"Why wasn't the nearest hospital ranked first?\"*"
    )

async def generate_assistant_reply(message: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if api_key:
        try:
            ctx_line = f"\nCurrent app context (user-entered, non-verified): {context}" if context else ""
            payload = {
                "contents": [
                    {
                        "role": "user",
                        "parts": [{"text": f"{SYSTEM_PROMPT}{ctx_line}\n\nUser question: {message}"}],
                    }
                ],
                "generationConfig": {"temperature": 0.3, "maxOutputTokens": 450},
            }
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}"
            async with httpx.AsyncClient(timeout=12.0) as client:
                resp = await client.post(url, json=payload)
                resp.raise_for_status()
                data = resp.json()
                text = (
                    data.get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
                )
                if text:
                    return {
                        "reply": text.strip(),
                        "mode": "gemini",
                        "disclaimer": DISCLAIMER,
                    }
        except Exception:
            pass

    return {
        "reply": _build_local_reply(message, context),
        "mode": "demo",
        "disclaimer": DISCLAIMER,
    }
