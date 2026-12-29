import { EMERGENCY_CATEGORIES } from '../data/demoSeed';

export function haversineKm(lat1, lng1, lat2, lng2) {
  const R = 6371;
  const rad = (d) => (d * Math.PI) / 180;
  const p1 = rad(lat1);
  const p2 = rad(lat2);
  const dp = rad(lat2 - lat1);
  const dl = rad(lng2 - lng1);
  const a = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

export function estimateTravelMins(distanceKm) {
  const roadKm = distanceKm * 1.32;
  return Math.max(3, Math.round((roadKm / 26) * 60) + 2);
}

const matchesCI = (required, available = []) => {
  const set = new Set(available.map((x) => x.toLowerCase()));
  return required.filter((req) => set.has(req.toLowerCase()));
};

export function rankHospitalsClient({
  hospitals,
  category,
  lat,
  lng,
  requiredSpeciality = '',
  acceptedHospitalIds = [],
}) {
  const cat = EMERGENCY_CATEGORIES.find((c) => c.id === category) || EMERGENCY_CATEGORIES[EMERGENCY_CATEGORIES.length - 1];
  const reqSpecs = [...cat.required_specialities];
  if (requiredSpeciality.trim() && !reqSpecs.some((s) => s.toLowerCase() === requiredSpeciality.trim().toLowerCase())) {
    reqSpecs.unshift(requiredSpeciality.trim());
  }
  const acceptedSet = new Set(acceptedHospitalIds);
  let anyBedAvailable = false;

  const ranked = hospitals.map((h) => {
    const rawDist = haversineKm(lat, lng, Number(h.lat), Number(h.lng));
    const roadDist = Math.round(rawDist * 1.32 * 10) / 10;
    const etaMins = estimateTravelMins(rawDist);

    const specMatches = matchesCI(reqSpecs, h.specialities);
    const equipMatches = matchesCI(cat.required_equipment, h.equipment);
    const facMatches = matchesCI(cat.required_facilities, h.facilities);

    const missingSpecs = reqSpecs.filter((s) => !specMatches.includes(s));
    const missingEquip = cat.required_equipment.filter((e) => !equipMatches.includes(e));
    const missingFac = cat.required_facilities.filter((f) => !facMatches.includes(f));

    const specScore = Math.round((specMatches.length / Math.max(1, reqSpecs.length)) * 30 * 10) / 10;
    const equipScore = Math.round((equipMatches.length / Math.max(1, cat.required_equipment.length)) * 20 * 10) / 10;
    const facScore = Math.round((facMatches.length / Math.max(1, cat.required_facilities.length)) * 15 * 10) / 10;

    const availBeds = Number(h.available_beds || 0);
    const icuAvail = Number(h.icu_available || 0);
    const erAvail = Number(h.er_available || 0);
    if (availBeds > 0 || erAvail > 0) anyBedAvailable = true;

    const bedPts = Math.min(6, (availBeds / 12) * 6);
    const erPts = Math.min(6, (erAvail / 5) * 6);
    const icuPts = cat.prefers_icu ? Math.min(6, (icuAvail / 4) * 6) : availBeds > 0 || erAvail > 0 ? 6 : 0;
    const capacityScore = Math.round((bedPts + erPts + icuPts) * 10) / 10;

    const docs = Number(h.doctors_on_duty || 0);
    const doctorScore = Math.round((Math.min(6, (docs / 10) * 6) + (specMatches.length > 0 ? 3 : 0)) * 10) / 10;

    let distScore = 1.5;
    if (roadDist <= 3) distScore = 8;
    else if (roadDist <= 6) distScore = 6.8;
    else if (roadDist <= 10) distScore = 5.4;
    else if (roadDist <= 16) distScore = 3.8;
    else distScore = Math.max(1.5, Math.round((8 - roadDist * 0.3) * 10) / 10);

    let total = specScore + equipScore + facScore + capacityScore + doctorScore + distScore;
    const isSpecialized = category !== 'other';
    const clinicalMismatch =
      isSpecialized && (specMatches.length === 0 || equipMatches.length / Math.max(1, cat.required_equipment.length) < 0.35);
    if (clinicalMismatch) total = Math.min(total, 41);
    if (availBeds === 0 && erAvail === 0) total = Math.min(total, 32);

    const finalScore = Math.round(Math.min(99, Math.max(12, total)));
    let tier = 'Limited / Stabilization Only';
    if (finalScore >= 76 && !clinicalMismatch) tier = 'High Clinical Match';
    else if (finalScore >= 55 && !clinicalMismatch) tier = 'Moderate Match';

    const reasons = [];
    const warnings = [];
    if (specMatches.length) reasons.push(`Matches required specialities: ${specMatches.join(', ')}`);
    else warnings.push(`Missing required speciality (${reqSpecs.slice(0, 2).join(', ')})`);

    if (equipMatches.length) reasons.push(`Critical equipment listed: ${equipMatches.slice(0, 3).join(', ')}`);
    if (missingEquip.length) warnings.push(`Missing listed equipment: ${missingEquip.slice(0, 2).join(', ')}`);

    if (facMatches.length) reasons.push(`Suitable facilities: ${facMatches.slice(0, 3).join(', ')}`);
    if (missingFac.length) warnings.push(`Missing facility: ${missingFac.slice(0, 2).join(', ')}`);

    if (cat.prefers_icu && icuAvail === 0) warnings.push('No ICU beds currently reported available (simulated)');
    else if (cat.prefers_icu && icuAvail > 0) reasons.push(`${icuAvail} ICU beds & ${erAvail} ER bays reported open (simulated)`);
    else if (availBeds > 0) reasons.push(`${availBeds} general beds & ${erAvail} ER bays reported open (simulated)`);

    if (availBeds === 0 && erAvail === 0) warnings.push('Full capacity reported — contact 112 and check backup hospitals.');
    reasons.push(
      roadDist <= 5
        ? `Short estimated corridor (${roadDist} km, ~${etaMins} min simulated)`
        : `Clinical suitability prioritized over distance (${roadDist} km, ~${etaMins} min simulated)`
    );

    const isConfirmed = acceptedSet.has(h.id);
    if (!isConfirmed) warnings.push('Unconfirmed: Awaiting direct acceptance from hospital dashboard.');

    return {
      ...h,
      distance_km: roadDist,
      eta_mins: etaMins,
      match_score: finalScore,
      suitability_tier: tier,
      clinical_mismatch: clinicalMismatch,
      acceptance_status: isConfirmed ? 'Confirmed by Hospital' : 'Pending Confirmation',
      is_confirmed: isConfirmed,
      score_breakdown: {
        speciality: specScore,
        equipment: equipScore,
        facilities: facScore,
        capacity: capacityScore,
        doctors: doctorScore,
        travel_time: distScore,
      },
      matched_specialities: specMatches,
      missing_specialities: missingSpecs,
      matched_equipment: equipMatches,
      missing_equipment: missingEquip,
      matched_facilities: facMatches,
      missing_facilities: missingFac,
      reasons,
      warnings,
    };
  });

  ranked.sort((a, b) => b.match_score - a.match_score || a.eta_mins - b.eta_mins);

  const nearest = ranked.reduce((best, cur) => (!best || cur.distance_km < best.distance_km ? cur : best), null);
  const top = ranked[0] || null;
  const bypassedNearest = Boolean(nearest && top && nearest.id !== top.id && nearest.distance_km < top.distance_km);

  const alternativeGuidance =
    !anyBedAvailable || (top && top.available_beds === 0)
      ? {
          level: 'urgent',
          title: 'Alternative Emergency Care Guidance',
          message:
            'Current simulated data shows limited or no open beds. Never delay care or go home during an emergency. Call 112 immediately, go to the nearest equipped emergency department for stabilization, and request inter-hospital transfer if needed.',
        }
      : null;

  return {
    category: cat,
    query: { lat, lng, required_speciality: requiredSpeciality },
    ranking_note: bypassedNearest
      ? `Ranked by clinical suitability, NOT distance alone. ${nearest.name} is closest (${nearest.distance_km} km) but ranked lower due to missing required capabilities for ${cat.label}.`
      : `Top recommendation combines speciality readiness and travel time for ${cat.label}.`,
    bypassed_nearest: bypassedNearest,
    nearest_hospital_id: nearest?.id || null,
    nearest_hospital_name: nearest?.name || null,
    alternative_guidance: alternativeGuidance,
    hospitals: ranked,
    is_simulated: true,
  };
}

export function localAssistantReply(message, ctx = {}) {
  const q = message.toLowerCase();
  if (/diagnos|what do i have|medicine|tablet|dose|prescrib|pill|treatment/.test(q)) {
    return 'I cannot diagnose medical conditions or prescribe medications. For urgent or concerning symptoms, please call **112** immediately or visit the nearest equipped emergency department. I *can* summarize the details you entered to share with emergency staff.';
  }
  if (/handover|summary|share|staff|prepare/.test(q)) {
    return [
      '**Draft Emergency Handover Summary (Verify verbally with staff)**',
      `- **Patient:** ${ctx.patient_name || 'Patient'} (Age: ${ctx.age || 'N/A'})`,
      `- **Category:** ${ctx.category || 'Not specified'}`,
      `- **Situation:** ${ctx.description || 'Not provided yet'}`,
      `- **Allergies:** ${ctx.allergies || 'None listed'}`,
      `- **Conditions:** ${ctx.conditions || 'None listed'}`,
      `- **Selected Hospital:** ${ctx.selected_hospital || 'Pending selection'}`,
      '',
      'For active emergencies, call **112** immediately.',
    ].join('\n');
  }
  if (/why|rank|match|nearest|score|recommend/.test(q)) {
    return 'PULSEROUTE ranks hospitals out of 100 by **Speciality (30)**, **Equipment (20)**, **Facilities (15)**, **Bed/ICU/ER Capacity (18)**, **Doctors On Duty (9)**, and **Travel Time (8)**. A nearby clinic lacking critical equipment (e.g., Cath Lab for cardiac) is capped so a suitable hospital ranks first.';
  }
  if (/ambulance|track|transport/.test(q)) {
    return 'Open **Ambulance & Tracking** to request a simulated ambulance, advance its demo tracking stages, view the map route, or switch to **Own Transportation**. All ambulance dispatch data here is simulated — call **112** for real emergencies.';
  }
  return 'I am the **PULSEROUTE Smart Assistant** (Demo Mode). Ask me to **explain hospital ranking**, **prepare an emergency handover summary**, **guide you to a dashboard section**, or **explain simulated vs. confirmed statuses**.';
}
