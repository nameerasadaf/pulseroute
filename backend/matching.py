import math
from typing import Any, Dict, List, Optional
from seed_data import EMERGENCY_CATEGORIES

CATEGORY_MAP = {c["id"]: c for c in EMERGENCY_CATEGORIES}

def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def _round_half_up(value: float) -> int:
    # Matches JavaScript Math.round() for non-negative scores (avoids banker's rounding drift)
    return int(math.floor(value + 0.5))

def estimate_travel_mins(distance_km: float) -> int:
    # Generic urban India corridor estimate (no live traffic; simulated)
    road_km = distance_km * 1.32
    mins = _round_half_up((road_km / 26.0) * 60) + 2
    return max(3, mins)

def _case_insensitive_matches(required: List[str], available: List[str]) -> List[str]:
    avail_lower = {item.lower(): item for item in available}
    return [req for req in required if req.lower() in avail_lower]

def rank_hospitals(
    hospitals: List[Dict[str, Any]],
    category_id: str,
    lat: float,
    lng: float,
    required_speciality: Optional[str] = None,
    accepted_hospital_ids: Optional[List[str]] = None,
) -> Dict[str, Any]:
    cat = CATEGORY_MAP.get(category_id, CATEGORY_MAP["other"])
    req_specs = list(cat["required_specialities"])
    if required_speciality and required_speciality.strip():
        custom = required_speciality.strip()
        if custom.lower() not in [s.lower() for s in req_specs]:
            req_specs.insert(0, custom)

    req_equip = cat["required_equipment"]
    req_fac = cat["required_facilities"]
    prefers_icu = cat["prefers_icu"]
    accepted_set = set(accepted_hospital_ids or [])

    results = []
    any_bed_available = False

    for h in hospitals:
        raw_dist = haversine_km(lat, lng, float(h["lat"]), float(h["lng"]))
        road_dist = round(raw_dist * 1.32, 1)
        eta_mins = estimate_travel_mins(raw_dist)

        spec_matches = _case_insensitive_matches(req_specs, h.get("specialities", []))
        equip_matches = _case_insensitive_matches(req_equip, h.get("equipment", []))
        fac_matches = _case_insensitive_matches(req_fac, h.get("facilities", []))

        missing_specs = [s for s in req_specs if s not in spec_matches]
        missing_equip = [e for e in req_equip if e not in equip_matches]
        missing_fac = [f for f in req_fac if f not in fac_matches]

        # 1. Speciality Suitability (0-30)
        spec_ratio = len(spec_matches) / max(1, len(req_specs))
        spec_score = round(spec_ratio * 30, 1)

        # 2. Equipment Availability (0-20)
        equip_ratio = len(equip_matches) / max(1, len(req_equip))
        equip_score = round(equip_ratio * 20, 1)

        # 3. Hospital Facilities (0-15)
        fac_ratio = len(fac_matches) / max(1, len(req_fac))
        fac_score = round(fac_ratio * 15, 1)

        # 4. Bed / ICU / ER Capacity (0-18)
        avail_beds = int(h.get("available_beds", 0))
        icu_avail = int(h.get("icu_available", 0))
        er_avail = int(h.get("er_available", 0))
        if avail_beds > 0 or er_avail > 0:
            any_bed_available = True

        bed_pts = min(6.0, (avail_beds / 12.0) * 6.0)
        er_pts = min(6.0, (er_avail / 5.0) * 6.0)
        if prefers_icu:
            icu_pts = min(6.0, (icu_avail / 4.0) * 6.0)
        else:
            icu_pts = 6.0 if (avail_beds > 0 or er_avail > 0) else 0.0
        capacity_score = round(bed_pts + er_pts + icu_pts, 1)

        # 5. Doctor Availability (0-9)
        docs = int(h.get("doctors_on_duty", 0))
        doc_pts = min(6.0, (docs / 10.0) * 6.0)
        specialist_bonus = 3.0 if spec_matches else 0.0
        doctor_score = round(doc_pts + specialist_bonus, 1)

        # 6. Distance & Estimated Travel Time (0-8) — intentionally smaller weight than clinical fit!
        if road_dist <= 3:
            dist_score = 8.0
        elif road_dist <= 6:
            dist_score = 6.8
        elif road_dist <= 10:
            dist_score = 5.4
        elif road_dist <= 16:
            dist_score = 3.8
        else:
            dist_score = max(1.5, round(8.0 - (road_dist * 0.3), 1))

        total_score = spec_score + equip_score + fac_score + capacity_score + doctor_score + dist_score

        # CRITICAL SAFETY RULE: Nearby clinic must NEVER outrank a suitable hospital if missing core speciality
        is_specialized_case = category_id != "other"
        clinical_mismatch = is_specialized_case and (len(spec_matches) == 0 or (len(equip_matches) / max(1, len(req_equip))) < 0.35)
        if clinical_mismatch:
            total_score = min(total_score, 41.0)

        # If critical beds & ER are full, penalize strongly (but still list as stabilization reference)
        if avail_beds == 0 and er_avail == 0:
            total_score = min(total_score, 32.0)

        final_score = _round_half_up(min(99, max(12, total_score)))

        if final_score >= 76 and not clinical_mismatch:
            tier = "High Clinical Match"
        elif final_score >= 55 and not clinical_mismatch:
            tier = "Moderate Match"
        else:
            tier = "Limited / Stabilization Only"

        reasons: List[str] = []
        warnings: List[str] = []

        if spec_matches:
            reasons.append(f"Matches required specialities: {', '.join(spec_matches)}")
        else:
            warnings.append(f"Missing required speciality ({', '.join(req_specs[:2])})")

        if equip_matches:
            reasons.append(f"Critical equipment listed: {', '.join(equip_matches[:3])}")
        if missing_equip:
            warnings.append(f"Missing listed equipment: {', '.join(missing_equip[:2])}")

        if fac_matches:
            reasons.append(f"Suitable facilities: {', '.join(fac_matches[:3])}")
        if missing_fac:
            warnings.append(f"Missing facility: {', '.join(missing_fac[:2])}")

        if prefers_icu and icu_avail == 0:
            warnings.append("No ICU beds currently reported available (simulated)")
        elif prefers_icu and icu_avail > 0:
            reasons.append(f"{icu_avail} ICU beds & {er_avail} ER bays reported open (simulated)")
        elif avail_beds > 0:
            reasons.append(f"{avail_beds} general beds & {er_avail} ER bays reported open (simulated)")

        if avail_beds == 0 and er_avail == 0:
            warnings.append("Full capacity reported — contact 112 and check backup hospitals for stabilization.")

        if road_dist <= 5:
            reasons.append(f"Short estimated corridor ({road_dist} km, ~{eta_mins} min simulated)")
        else:
            reasons.append(f"Clinical suitability prioritized over distance ({road_dist} km, ~{eta_mins} min simulated)")

        # Acceptance status MUST come from actual hospital dashboard confirmation
        is_confirmed = h["id"] in accepted_set
        acceptance_status = "Confirmed by Hospital" if is_confirmed else "Pending Confirmation"
        if not is_confirmed:
            warnings.append("Unconfirmed: Awaiting direct acceptance from hospital dashboard.")

        results.append({
            **h,
            "distance_km": road_dist,
            "eta_mins": eta_mins,
            "match_score": final_score,
            "suitability_tier": tier,
            "clinical_mismatch": clinical_mismatch,
            "acceptance_status": acceptance_status,
            "is_confirmed": is_confirmed,
            "score_breakdown": {
                "speciality": spec_score,
                "equipment": equip_score,
                "facilities": fac_score,
                "capacity": capacity_score,
                "doctors": doctor_score,
                "travel_time": dist_score,
            },
            "matched_specialities": spec_matches,
            "missing_specialities": missing_specs,
            "matched_equipment": equip_matches,
            "missing_equipment": missing_equip,
            "matched_facilities": fac_matches,
            "missing_facilities": missing_fac,
            "reasons": reasons,
            "warnings": warnings,
        })

    # Rank primarily by clinical score (desc), then ETA (asc) for close ties
    results.sort(key=lambda x: (-x["match_score"], x["eta_mins"]))

    nearest = min(results, key=lambda x: x["distance_km"]) if results else None
    top = results[0] if results else None
    bypassed_nearest = bool(
        nearest and top and nearest["id"] != top["id"] and nearest["distance_km"] < top["distance_km"]
    )

    guidance = None
    if not any_bed_available or (top and top["available_beds"] == 0):
        guidance = {
            "level": "urgent",
            "title": "Alternative Emergency Care Guidance",
            "message": (
                "Current simulated data shows limited or no open beds at one or more centres. "
                "NEVER delay care or send a patient home during an emergency. "
                "Call India's official emergency helpline 112 immediately, proceed to the nearest "
                "equipped emergency department for stabilization, and request inter-hospital transfer if needed."
            ),
        }

    return {
        "category": cat,
        "query": {"lat": lat, "lng": lng, "required_speciality": required_speciality},
        "ranking_note": (
            f"Ranked by clinical suitability, NOT distance alone. "
            + (
                f"{nearest['name']} is closest ({nearest['distance_km']} km) but ranked lower due to "
                f"missing required capabilities for {cat['label']}."
                if bypassed_nearest
                else f"Top recommendation combines speciality readiness and travel time for {cat['label']}."
            )
        ),
        "bypassed_nearest": bypassed_nearest,
        "nearest_hospital_id": nearest["id"] if nearest else None,
        "nearest_hospital_name": nearest["name"] if nearest else None,
        "alternative_guidance": guidance,
        "hospitals": results,
        "is_simulated": True,
    }
