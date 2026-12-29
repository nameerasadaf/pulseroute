/**
 * Opt-in local Emergency Card & bundled static offline emergency instructions.
 *
 * PRIVACY & SAFETY GUARANTEES:
 * - Opt-in ONLY (empty by default; never auto-populates or caches private medical records).
 * - Never stores lab reports, discharge summaries, prescriptions lists, passwords, or QR tokens.
 * - Bundled instructions require zero network requests and never claim to diagnose or dispatch help.
 */

export const OPTIN_CARD_KEY = 'pulseroute_optin_emergency_card_v1';

export function loadOptInEmergencyCard() {
  try {
    const raw = localStorage.getItem(OPTIN_CARD_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || parsed.user_opted_in !== true) return null;
    return parsed;
  } catch {
    return null;
  }
}

export function saveOptInEmergencyCard({
  display_name,
  blood_group,
  allergies,
  emergency_contact_name,
  emergency_contact_phone,
}) {
  const card = {
    user_opted_in: true,
    display_name: String(display_name || '').trim().slice(0, 100),
    blood_group: String(blood_group || '').trim().slice(0, 12),
    allergies: String(allergies || '').trim().slice(0, 200),
    emergency_contact_name: String(emergency_contact_name || '').trim().slice(0, 100),
    emergency_contact_phone: String(emergency_contact_phone || '').trim().slice(0, 24),
    saved_at: new Date().toISOString(),
  };
  localStorage.setItem(OPTIN_CARD_KEY, JSON.stringify(card));
  return card;
}

export function clearOptInEmergencyCard() {
  try {
    localStorage.removeItem(OPTIN_CARD_KEY);
  } catch {}
}

export const OFFLINE_INSTRUCTIONS = {
  en: {
    heading: 'Essential Offline Emergency Steps',
    note: 'General safety guidance only — not a medical diagnosis. Your phone dialer works without internet.',
    steps: [
      { title: 'Call 112 first', body: 'For chest pain, trouble breathing, stroke signs, severe bleeding, unconsciousness, or major injury, dial 112 immediately.' },
      { title: 'Share exact location & landmark', body: 'State your building, floor, street, or nearest landmark clearly to the dispatcher.' },
      { title: 'Keep the scene safe', body: 'Move away from traffic, fire, or electrical hazards. Do not move someone with suspected neck/spine injury unless in immediate danger.' },
      { title: 'Basic immediate safety', body: 'Apply firm direct pressure to visible bleeding with a clean cloth. If breathing normally but drowsy, gently place on their side.' },
      { title: 'Have key info ready', body: 'If available, tell responders known allergies, emergency contact, and symptom start time.' },
    ],
  },
  hi: {
    heading: 'आवश्यक ऑफ़लाइन आपातकालीन कदम',
    note: 'यह केवल सामान्य सुरक्षा जानकारी है — चिकित्सा निदान नहीं। फ़ोन डायलर बिना इंटरनेट के काम करता है।',
    steps: [
      { title: 'पहले 112 पर कॉल करें', body: 'सीने में दर्द, सांस लेने में तकलीफ, स्ट्रोक के लक्षण, भारी रक्तस्राव या बेहोशी होने पर तुरंत 112 डायल करें।' },
      { title: 'सटीक स्थान और लैंडमार्क बताएं', body: 'डिस्पैचर को अपनी इमारत, सड़क या नज़दीकी पहचान स्पष्ट रूप से बताएं।' },
      { title: 'स्थल को सुरक्षित रखें', body: 'ट्रैफिक, आग या बिजली के खतरे से दूर रहें। रीढ़ की चोट की आशंका हो तो तुरंत खतरे के बिना न हिलाएं।' },
      { title: 'बुनियादी सुरक्षा', body: 'दिख रहे रक्तस्राव पर साफ कपड़े से सीधा दबाव डालें। सांस सामान्य हो पर बेहोशी हो तो करवट दिलाएं।' },
      { title: 'ज़रूरी जानकारी तैयार रखें', body: 'एलर्जी, आपातकालीन संपर्क और लक्षण शुरू होने का समय तैयार रखें।' },
    ],
  },
  te: {
    heading: 'అవసరమైన ఆఫ్‌లైన్ అత్యవసర చర్యలు',
    note: 'ఇది సాధారణ భద్రతా మార్గదర్శకం మాత్రమే — వైద్య నిర్ధారణ కాదు. ఫోన్ డయలర్ ఇంటర్నెట్ లేకుండా పని చేస్తుంది.',
    steps: [
      { title: 'ముందుగా 112 కు కాల్ చేయండి', body: 'ఛాతీ నొప్పి, శ్వాస ఇబ్బంది, స్ట్రోక్ లక్షణాలు, తీవ్ర రక్తస్రావం లేదా అపస్మారక స్థితిలో వెంటనే 112 డయల్ చేయండి.' },
      { title: 'ఖచ్చితమైన ప్రదేశం చెప్పండి', body: 'భవనం, వీధి లేదా దగ్గరలోని గుర్తును స్పష్టంగా తెలియజేయండి.' },
      { title: 'ప్రదేశాన్ని సురక్షితంగా ఉంచండి', body: 'ట్రాఫిక్, అగ్ని లేదా విద్యుత్ ప్రమాదాల నుండి దూరంగా ఉండండి. వెన్నెముక గాయం అనుమానం ఉంటే అత్యవసర ప్రమాదం లేకుండా కదపకండి.' },
      { title: 'ప్రాథమిక భద్రత', body: 'రక్తస్రావం ఉన్న చోట శుభ్రమైన గుడ్డతో నొక్కి పట్టుకోండి. శ్వాస సరిగా ఉండి అపస్మారక స్థితిలో ఉంటే పక్కకు తిప్పండి.' },
      { title: 'ముఖ్య వివరాలు సిద్ధంగా ఉంచండి', body: 'అలెర్జీలు, అత్యవసర కాంటాక్ట్ నంబర్ మరియు లక్షణాలు మొదలైన సమయాన్ని సిద్ధంగా ఉంచండి.' },
    ],
  },
};
