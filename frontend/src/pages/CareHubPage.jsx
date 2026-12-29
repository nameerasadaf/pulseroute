import React, { useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  Activity,
  Apple,
  Archive,
  Download,
  ExternalLink,
  FileHeart,
  FileUp,
  Lock,
  Pill,
  QrCode,
  Share2,
  ShieldAlert,
  Stethoscope,
} from 'lucide-react';
import { api } from '../lib/api';
import { useApp } from '../context/AppContext';
import AccessibleTabs from '../components/AccessibleTabs';
import { SimulatedBadge } from '../components/StatusBadge';
import { DomainHero } from '../components/DomainVisuals';
import EmergencyQrCard from '../components/EmergencyQrCard';

const DOC_CATS = [
  'Prescriptions',
  'Laboratory reports',
  'Discharge summaries',
  'Consultation notes',
  'Vaccination records',
  'Other medical documents',
];

const PASS_SCOPES = [
  'blood_group',
  'allergies',
  'current_medications',
  'conditions',
  'emergency_contacts',
  'accessibility_requirements',
];

const VALID_CARE_TABS = ['records', 'profile', 'meds', 'diet', 'recovery', 'pass', 'bridge'];

const OFFICIAL_PHARMACIES = [
  { name: 'Apollo Pharmacy', url: 'https://www.apollopharmacy.in/' },
  { name: 'Tata 1mg', url: 'https://www.1mg.com/' },
  { name: 'PharmEasy', url: 'https://pharmeasy.in/' },
  { name: 'Netmeds', url: 'https://www.netmeds.com/' },
];

export default function CareHubPage() {
  const { currentUser, store, showToast } = useApp();
  const [searchParams, setSearchParams] = useSearchParams();
  const rawTab = searchParams.get('tab') || 'records';
  const tab = VALID_CARE_TABS.includes(rawTab) ? rawTab : 'records';
  const setTab = (next) => setSearchParams({ tab: next });
  const [docs, setDocs] = useState([]);
  const [sourceFilter, setSourceFilter] = useState('');
  const [diet, setDiet] = useState({ diet_plans: [], meal_logs: [], hydration_glasses_recent: 0 });
  const [mealForm, setMealForm] = useState({ meal_note: '', water_glasses: 1, restrictions_followed: true });
  const [catFilter, setCatFilter] = useState('');
  const [docSearch, setDocSearch] = useState('');
  const [uploadForm, setUploadForm] = useState({ title: '', category: DOC_CATS[0], document_date: new Date().toISOString().slice(0, 10), provider_name: '', shared_with_family: false });
  const [uploadFile, setUploadFile] = useState(null);

  const [profile, setProfile] = useState({ blood_group: '', allergies: '', conditions: '', medications: '', accessibility_requirements: '' });
  const [consults, setConsults] = useState({ consultations: [], appointments: [], related_prescriptions: [] });
  const [reminders, setReminders] = useState([]);
  const [newRem, setNewRem] = useState({ medication_name: '', schedule_time: '08:00', dosage_label: '' });
  const [recovery, setRecovery] = useState({ discharge_plans: [], check_ins: [], safety_guidance: '' });
  const [checkin, setCheckin] = useState({ symptoms_note: '', shared_with_caregivers: false });
  const [passes, setPasses] = useState([]);
  const [passForm, setPassForm] = useState({ purpose: 'Emergency ER Intake', allowed_scopes: ['blood_group', 'allergies', 'emergency_contacts'], expires_minutes: 60 });
  const [rawTokenOnce, setRawTokenOnce] = useState('');
  const [createdPassMeta, setCreatedPassMeta] = useState(null);
  const [resolveToken, setResolveToken] = useState('');
  const [resolvedPass, setResolvedPass] = useState(null);
  const [packets, setPackets] = useState([]);
  const [bridgeReqId, setBridgeReqId] = useState('');
  const [error, setError] = useState('');

  const loadAll = useCallback(async () => {
    if (!currentUser) return;
    setError('');
    try {
      const [dRes, pRes, cRes, rRes, recRes, passRes, brRes, dietRes] = await Promise.all([
        api.careListDocuments({ category: catFilter, q: docSearch }),
        api.careGetHealthProfile(),
        api.careConsultations(),
        api.svcListMedReminders(),
        api.svcGetRecovery(),
        api.careListPasses(),
        api.careListBridgePackets(),
        api.svcGetDiet(),
      ]);
      setDiet(dietRes || { diet_plans: [], meal_logs: [], hydration_glasses_recent: 0 });
      setDocs(dRes.documents || []);
      const pf = pRes.profile || {};
      setProfile({
        blood_group: pf.blood_group || '',
        allergies: (pf.allergies || []).join(', '),
        conditions: (pf.conditions || []).join(', '),
        medications: (pf.medications || []).join(', '),
        accessibility_requirements: (pf.accessibility_requirements || []).join(', '),
      });
      setConsults(cRes);
      setReminders(rRes.reminders || []);
      setRecovery(recRes);
      setPasses(passRes.passes || []);
      setPackets(brRes.packets || []);
    } catch (err) {
      setError(err.message || 'Unable to load care hub.');
    }
  }, [currentUser, catFilter, docSearch]);

  useEffect(() => { loadAll(); }, [loadAll]);

  if (!currentUser) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16 text-center">
        <div className="card p-8">
          <Lock className="mx-auto h-8 w-8 text-domain-records" />
          <h1 className="mt-4 font-display text-2xl font-bold text-navy-800">Sign In for Your Personal Care Hub</h1>
          <p className="mt-2 text-sm text-slate-600">Medical records, prescriptions, recovery check-ins, PULSE PASS, and PULSE BRIDGE are protected.</p>
          <Link to="/login" className="btn-primary mt-6">Sign In / Register</Link>
        </div>
      </div>
    );
  }

  const handleUploadDoc = async (e) => {
    e.preventDefault();
    setError('');
    try {
      if (uploadFile) {
        const b64 = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result || ''));
          reader.onerror = () => reject(new Error('Could not read selected file.'));
          reader.readAsDataURL(uploadFile);
        });
        await api.careUploadDocument({
          ...uploadForm,
          filename: uploadFile.name,
          content_base64: b64,
        });
      } else {
        await api.careCreateDocumentMeta(uploadForm);
      }
      setUploadFile(null);
      setUploadForm({ ...uploadForm, title: '', provider_name: '' });
      showToast('Document Saved', 'Stored securely in private dev storage.', 'success');
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    try {
      const splitCsv = (s) => s.split(',').map((x) => x.trim()).filter(Boolean);
      await api.careUpdateHealthProfile({
        blood_group: profile.blood_group,
        allergies: splitCsv(profile.allergies),
        conditions: splitCsv(profile.conditions),
        medications: splitCsv(profile.medications),
        accessibility_requirements: splitCsv(profile.accessibility_requirements),
      });
      showToast('Health Profile Saved', 'Marked as patient-entered self-reported data.', 'success');
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleAddReminder = async (e) => {
    e.preventDefault();
    try {
      await api.svcCreateMedReminder(newRem);
      setNewRem({ medication_name: '', schedule_time: '08:00', dosage_label: '' });
      showToast('Reminder Added', 'Labelled as patient-reported.', 'success');
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleCheckin = async (e) => {
    e.preventDefault();
    try {
      await api.svcCreateRecoveryCheckin(checkin);
      setCheckin({ symptoms_note: '', shared_with_caregivers: false });
      showToast('Check-in Recorded', 'No automated diagnosis generated.', 'info');
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleCreatePass = async (e) => {
    e.preventDefault();
    setRawTokenOnce('');
    setCreatedPassMeta(null);
    try {
      const res = await api.careCreatePass(passForm);
      setRawTokenOnce(res.opaque_token_once);
      setCreatedPassMeta(res.pass || null);
      showToast('Emergency QR Pass Ready', 'Scan, download PNG/SVG, or copy link. Token shown once.', 'success');
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleResolvePass = async (e) => {
    e.preventDefault();
    setResolvedPass(null);
    try {
      const res = await api.careResolvePass(resolveToken.trim());
      setResolvedPass(res);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleCreatePacket = async (e) => {
    e.preventDefault();
    if (!bridgeReqId) return;
    try {
      await api.careCreateBridgePacket({ emergency_request_id: bridgeReqId, include_medications: true });
      showToast('Handover Packet Prepared', 'Simulated SBAR packet ready for ER review.', 'success');
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  };

  const tabs = [
    { id: 'records', label: 'Medical Records', icon: FileHeart, domain: 'records' },
    { id: 'profile', label: 'Health Profile', icon: Stethoscope, domain: 'doctor' },
    { id: 'meds', label: 'Medicines & Rx', icon: Pill, domain: 'pharmacy' },
    { id: 'diet', label: 'Diet & Nutrition', icon: Apple, domain: 'pharmacy' },
    { id: 'recovery', label: 'Recovery', icon: Activity, domain: 'hospital' },
    { id: 'pass', label: 'QR Pass', icon: QrCode, domain: 'records' },
    { id: 'bridge', label: 'ER Handover', icon: Share2, domain: 'emergency' },
  ];

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 space-y-5">
      <DomainHero
        domain={tab === 'meds' || tab === 'diet' ? 'pharmacy' : tab === 'recovery' ? 'hospital' : tab === 'bridge' ? 'emergency' : tab === 'profile' ? 'doctor' : 'records'}
        badge="PULSE CARE · Simulated"
        title="Medical Records, Diet, Recovery & QR Pass"
        subtitle="Hospital-published and patient-uploaded reports, clinician prescriptions, nutrition tracking, and zero-PHI QR sharing."
      />

      {error && (
        <div className="rounded-xl border border-domain-emergency-border bg-domain-emergency-soft px-4 py-3 text-xs text-domain-emergency-text">
          {error}
        </div>
      )}

      <AccessibleTabs tabs={tabs} activeId={tab} onChange={setTab} ariaLabel="Personal care hub sections" idPrefix="care" />

      {tab === 'records' && (
        <div className="grid gap-5 lg:grid-cols-12">
          <form onSubmit={handleUploadDoc} className="card p-5 lg:col-span-4 space-y-3 h-fit">
            <h2 className="flex items-center gap-2 text-sm font-bold text-navy-800">
              <FileUp className="h-4 w-4 text-domain-records" aria-hidden="true" /> Add Medical Document
            </h2>
            <p className="text-[11px] text-slate-500">Private storage only (PDF/PNG/JPG/TXT ≤ 5 MB). Executables blocked.</p>
            <input required className="input-field text-xs" placeholder="Document title *" value={uploadForm.title} onChange={(e) => setUploadForm({ ...uploadForm, title: e.target.value })} />
            <select className="input-field text-xs" value={uploadForm.category} onChange={(e) => setUploadForm({ ...uploadForm, category: e.target.value })}>
              {DOC_CATS.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <input type="date" required className="input-field text-xs" value={uploadForm.document_date} onChange={(e) => setUploadForm({ ...uploadForm, document_date: e.target.value })} />
            <input className="input-field text-xs" placeholder="Provider / Hospital" value={uploadForm.provider_name} onChange={(e) => setUploadForm({ ...uploadForm, provider_name: e.target.value })} />
            <input type="file" accept=".pdf,.png,.jpg,.jpeg,.txt" className="block w-full text-[11px]" onChange={(e) => setUploadFile(e.target.files?.[0] || null)} />
            <label className="flex items-center gap-2 text-xs text-slate-700">
              <input type="checkbox" checked={uploadForm.shared_with_family} onChange={(e) => setUploadForm({ ...uploadForm, shared_with_family: e.target.checked })} />
              Allow sharing with consented Family Circle
            </label>
            <button type="submit" className="btn-primary w-full text-xs">Save Document</button>
          </form>

          <section className="card p-5 lg:col-span-8 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap gap-1.5 text-xs">
                {[['', 'All Sources'], ['hospital_published', 'Hospital-Published (Sim)'], ['patient_uploaded', 'Patient-Uploaded']].map(([val, lbl]) => (
                  <button
                    key={val || 'all'}
                    type="button"
                    onClick={() => setSourceFilter(val)}
                    className={`rounded-lg border px-2.5 py-1 text-[11px] font-semibold ${sourceFilter === val ? 'border-domain-records bg-domain-records-soft text-domain-records-text' : 'border-slate-200 bg-white text-slate-600'}`}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
              <button type="button" onClick={() => setTab('pass')} className="btn-secondary px-3 py-1 text-[11px]">
                <QrCode className="h-3.5 w-3.5" aria-hidden="true" /> Share QR Pass
              </button>
            </div>
            <div className="flex flex-wrap gap-2">
              <input className="input-field flex-1 min-w-[160px] py-1.5 text-xs" placeholder="Search title or provider…" value={docSearch} onChange={(e) => setDocSearch(e.target.value)} />
              <select className="input-field w-auto py-1.5 text-xs" value={catFilter} onChange={(e) => setCatFilter(e.target.value)}>
                <option value="">All Categories</option>
                {DOC_CATS.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
            <div className="space-y-2">
              {docs.filter((d) => !sourceFilter || (d.source_type || 'patient_uploaded') === sourceFilter).length === 0 ? (
                <p className="text-xs text-slate-500">No medical documents match.</p>
              ) : docs.filter((d) => !sourceFilter || (d.source_type || 'patient_uploaded') === sourceFilter).map((d) => (
                <div key={d.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50/70 p-3 text-xs">
                  <div>
                    <div className="font-bold text-navy-800">{d.title}</div>
                    <div className="text-[11px] text-slate-600">{d.category} · {d.document_date} · {d.provider_name}</div>
                    <div className="mt-1 flex flex-wrap gap-1.5">
                      <span className={`badge border text-[10px] ${d.source_type === 'hospital_published' ? 'border-domain-hospital-border bg-domain-hospital-soft text-domain-hospital-text' : 'border-slate-300 bg-white text-slate-700'}`}>
                        {d.source_type === 'hospital_published' ? 'Hospital-Published (Simulated)' : 'Patient-Uploaded'}
                      </span>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    {d.has_file && (
                      <a href={api.careDocumentDownloadUrl(d.id)} className="btn-secondary px-2.5 py-1 text-[11px]">
                        <Download className="h-3 w-3" aria-hidden="true" /> Download
                      </a>
                    )}
                    <button type="button" onClick={() => api.carePatchDocument(d.id, { shared_with_family: !d.shared_with_family }).then(loadAll)} className="btn-secondary px-2.5 py-1 text-[11px]">
                      {d.shared_with_family ? 'Unshare' : 'Share'}
                    </button>
                    <button type="button" onClick={() => api.carePatchDocument(d.id, { archived: true }).then(loadAll)} className="btn-secondary px-2.5 py-1 text-[11px]" title="Archive">
                      <Archive className="h-3 w-3" aria-hidden="true" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      {tab === 'profile' && (
        <form onSubmit={handleSaveProfile} className="card max-w-3xl p-6 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-base font-bold text-navy-800">Personal Health Profile</h2>
            <span className="badge border border-domain-route-border bg-domain-route-soft text-domain-route-text text-[10px]">Patient-Entered (Unverified)</span>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 text-xs">
            <div>
              <label className="label-text">Blood Group</label>
              <input className="input-field" value={profile.blood_group} onChange={(e) => setProfile({ ...profile, blood_group: e.target.value })} />
            </div>
            <div>
              <label className="label-text">Known Allergies (comma-separated)</label>
              <input className="input-field" value={profile.allergies} onChange={(e) => setProfile({ ...profile, allergies: e.target.value })} />
            </div>
            <div className="sm:col-span-2">
              <label className="label-text">Existing Conditions</label>
              <input className="input-field" value={profile.conditions} onChange={(e) => setProfile({ ...profile, conditions: e.target.value })} />
            </div>
            <div className="sm:col-span-2">
              <label className="label-text">Current Medications</label>
              <input className="input-field" value={profile.medications} onChange={(e) => setProfile({ ...profile, medications: e.target.value })} />
            </div>
            <div className="sm:col-span-2">
              <label className="label-text">Accessibility Requirements</label>
              <input className="input-field" placeholder="Wheelchair ramp, sign language, large text…" value={profile.accessibility_requirements} onChange={(e) => setProfile({ ...profile, accessibility_requirements: e.target.value })} />
            </div>
          </div>
          <button type="submit" className="btn-primary text-xs">Save Health Profile</button>
        </form>
      )}

      {tab === 'meds' && (
        <div className="space-y-5">
        <div className="grid gap-5 lg:grid-cols-12">
          <section className="card p-5 lg:col-span-7 space-y-3">
            <h2 className="text-base font-bold text-navy-800">Clinician-Authored Prescriptions ({consults.related_prescriptions?.length || 0})</h2>
            {(consults.related_prescriptions || []).length === 0 ? (
              <p className="text-xs text-slate-500">No prescriptions recorded yet. Only authorized clinicians can author prescriptions.</p>
            ) : consults.related_prescriptions.map((rx) => (
              <div key={rx.id} className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <div className="flex justify-between font-bold text-navy-800">
                  <span>{rx.id} — {rx.doctor_name || 'Clinician'}</span>
                  <span className="text-slate-500">{rx.date}</span>
                </div>
                <div className="mt-1 space-y-0.5 text-[11px] text-slate-700">
                  {(rx.items || rx.medicines || []).map((it, idx) => (
                    <div key={idx}>{typeof it === 'string' ? it : `${it.medicine_name} — ${it.dosage} (${it.instructions})`}</div>
                  ))}
                </div>
              </div>
            ))}
          </section>

          <section className="card p-5 lg:col-span-5 space-y-3">
            <h2 className="text-base font-bold text-navy-800">Medication Reminders (Patient-Reported)</h2>
            <form onSubmit={handleAddReminder} className="space-y-2">
              <input required className="input-field text-xs" placeholder="Medication name *" value={newRem.medication_name} onChange={(e) => setNewRem({ ...newRem, medication_name: e.target.value })} />
              <div className="flex gap-2">
                <input required type="time" className="input-field text-xs" value={newRem.schedule_time} onChange={(e) => setNewRem({ ...newRem, schedule_time: e.target.value })} />
                <input className="input-field text-xs" placeholder="Label (e.g. after food)" value={newRem.dosage_label} onChange={(e) => setNewRem({ ...newRem, dosage_label: e.target.value })} />
              </div>
              <button type="submit" className="btn-primary w-full text-xs">Add Reminder</button>
            </form>
            <div className="space-y-2 pt-2">
              {reminders.map((r) => (
                <div key={r.id} className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 p-2.5 text-xs">
                  <div>
                    <div className="font-bold text-navy-800">{r.medication_name}</div>
                    <div className="text-[11px] text-slate-500">{r.schedule_time} · Logged: {r.adherence_log?.length || 0}</div>
                  </div>
                  <button type="button" onClick={() => api.svcLogMedAdherence(r.id, { taken: true }).then(loadAll)} className="btn-teal px-2.5 py-1 text-[11px]">
                    Mark Taken
                  </button>
                </div>
              ))}
            </div>
          </section>
        </div>

        <section className="card p-5 text-xs space-y-2">
          <h3 className="font-bold text-navy-800">Official Medicine Delivery Websites (External)</h3>
          <p className="text-[11px] text-slate-600">Opens official external pharmacy sites. PULSEROUTE <strong>never</strong> automatically shares your prescription or personal data.</p>
          <div className="flex flex-wrap gap-2 pt-1">
            {OFFICIAL_PHARMACIES.map((ph) => (
              <a key={ph.name} href={ph.url} target="_blank" rel="noreferrer noopener" className="btn-secondary px-3 py-1.5 text-xs">
                {ph.name} <ExternalLink className="h-3 w-3" aria-hidden="true" />
              </a>
            ))}
          </div>
        </section>
        </div>
      )}

      {tab === 'diet' && (
        <div className="grid gap-5 lg:grid-cols-12 text-xs">
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              try {
                await api.svcLogDietMeal(mealForm);
                setMealForm({ meal_note: '', water_glasses: 1, restrictions_followed: true });
                showToast('Meal & Hydration Logged', 'Saved as patient-reported entry.', 'success');
                await loadAll();
              } catch (err) { setError(err.message); }
            }}
            className="card p-5 lg:col-span-5 space-y-3 h-fit"
          >
            <h2 className="flex items-center gap-2 text-base font-bold text-navy-800">
              <Apple className="h-4 w-4 text-domain-pharmacy" aria-hidden="true" /> Meal &amp; Hydration Tracker
            </h2>
            <p className="text-[11px] text-slate-500">Recent water intake logged: <strong>{diet.hydration_glasses_recent || 0} glasses</strong> (patient-reported).</p>
            <input required className="input-field text-xs" placeholder="Meal note (e.g., low-sodium lunch)" value={mealForm.meal_note} onChange={(e) => setMealForm({ ...mealForm, meal_note: e.target.value })} />
            <div>
              <label htmlFor="water-glasses" className="label-text">Water Glasses</label>
              <input id="water-glasses" type="number" min={0} max={20} className="input-field text-xs" value={mealForm.water_glasses} onChange={(e) => setMealForm({ ...mealForm, water_glasses: Number(e.target.value) })} />
            </div>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={mealForm.restrictions_followed} onChange={(e) => setMealForm({ ...mealForm, restrictions_followed: e.target.checked })} />
              <span>Dietary restrictions followed</span>
            </label>
            <button type="submit" className="btn-primary w-full text-xs">Log Meal &amp; Water</button>
          </form>
          <section className="card p-5 lg:col-span-7 space-y-3">
            <h2 className="text-base font-bold text-navy-800">Clinician Diet Plans &amp; Logs</h2>
            {(diet.diet_plans || []).length === 0 ? (
              <p className="text-slate-500">No clinician diet plan published yet. Follow your doctor&apos;s dietary guidance.</p>
            ) : diet.diet_plans.map((p) => (
              <div key={p.id} className="rounded-xl border border-domain-pharmacy-border bg-domain-pharmacy-soft/30 p-3 space-y-1">
                <div className="font-bold text-navy-800">{p.title} ({p.authored_by})</div>
                <p className="text-slate-700">{p.guidelines}</p>
                {p.restrictions?.length > 0 && <div className="text-[11px] text-domain-route-text">Restrictions: {p.restrictions.join(', ')}</div>}
                <div className="text-[10px] text-slate-500">Hydration target: {p.hydration_target_glasses} glasses/day (Simulated)</div>
              </div>
            ))}
            <div className="space-y-2 pt-2">
              {(diet.meal_logs || []).map((l) => (
                <div key={l.id} className="rounded-lg border bg-slate-50 p-2.5 flex justify-between gap-2">
                  <span>{l.meal_note} · {l.water_glasses} water</span>
                  <span className="text-[10px] text-slate-500">{l.restrictions_followed ? 'Followed' : 'Off-plan'}</span>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      {tab === 'recovery' && (
        <div className="grid gap-5 lg:grid-cols-12">
          <form onSubmit={handleCheckin} className="card p-5 lg:col-span-5 space-y-3 h-fit">
            <h2 className="text-base font-bold text-navy-800">Daily Recovery Check-In</h2>
            <p className="text-[11px] text-slate-600">{recovery.safety_guidance || 'Contact a doctor for worsening symptoms or call 112 in emergencies.'}</p>
            <textarea required rows={3} className="input-field text-xs" placeholder="Record how you are feeling (no automated diagnosis)…" value={checkin.symptoms_note} onChange={(e) => setCheckin({ ...checkin, symptoms_note: e.target.value })} />
            <label className="flex items-center gap-2 text-xs text-slate-700">
              <input type="checkbox" checked={checkin.shared_with_caregivers} onChange={(e) => setCheckin({ ...checkin, shared_with_caregivers: e.target.checked })} />
              Share with consented Family Circle caregivers
            </label>
            <button type="submit" className="btn-primary w-full text-xs">Log Recovery Check-In</button>
          </form>
          <section className="card p-5 lg:col-span-7 space-y-3">
            <h2 className="text-base font-bold text-navy-800">Discharge Plans &amp; History</h2>
            {(recovery.discharge_plans || []).map((p) => (
              <div key={p.id} className="rounded-xl border border-domain-hospital-border bg-domain-hospital-soft/30 p-3 text-xs">
                <div className="font-bold text-navy-800">{p.id} — {p.authored_by}</div>
                <p className="mt-1 text-slate-700">{p.instructions}</p>
              </div>
            ))}
            {(recovery.check_ins || []).map((c) => (
              <div key={c.id} className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <div className="font-medium text-navy-800">{c.symptoms_note}</div>
                <div className="mt-0.5 text-[10px] text-slate-500">Patient-reported · {new Date(c.created_at).toLocaleString()}</div>
              </div>
            ))}
          </section>
        </div>
      )}

      {tab === 'pass' && (
        <div className="grid gap-5 lg:grid-cols-12">
          <form onSubmit={handleCreatePass} className="card p-5 lg:col-span-5 space-y-3 h-fit">
            <h2 className="flex items-center gap-2 text-base font-bold text-navy-800">
              <QrCode className="h-4 w-4 text-domain-records" aria-hidden="true" /> Create Emergency Health QR Pass
            </h2>
            <p className="text-[11px] text-slate-600 dark:text-slate-300">
              Scanning opens a consent-based emergency summary without requiring login. Zero medical data is stored inside the QR code itself.
            </p>
            <input required className="input-field text-xs" placeholder="Purpose (e.g., ER triage intake)" value={passForm.purpose} onChange={(e) => setPassForm({ ...passForm, purpose: e.target.value })} />
            <select className="input-field text-xs" value={passForm.expires_minutes} onChange={(e) => setPassForm({ ...passForm, expires_minutes: Number(e.target.value) })}>
              <option value={15}>Expires in 15 minutes</option>
              <option value={30}>Expires in 30 minutes</option>
              <option value={60}>Expires in 1 hour</option>
              <option value={360}>Expires in 6 hours</option>
              <option value={1440}>Expires in 24 hours</option>
            </select>
            <fieldset className="space-y-1.5">
              <legend className="text-[11px] font-semibold text-navy-800">Select details to share when scanned:</legend>
              {PASS_SCOPES.map((sc) => (
                <label key={sc} className="flex items-center gap-2 text-[11px] text-slate-700 dark:text-slate-200">
                  <input
                    type="checkbox"
                    checked={passForm.allowed_scopes.includes(sc)}
                    onChange={(e) => {
                      const next = e.target.checked
                        ? [...passForm.allowed_scopes, sc]
                        : passForm.allowed_scopes.filter((x) => x !== sc);
                      setPassForm({ ...passForm, allowed_scopes: next });
                    }}
                  />
                  <span className="capitalize">{sc.replace(/_/g, ' ')}</span>
                </label>
              ))}
            </fieldset>
            <button type="submit" disabled={passForm.allowed_scopes.length === 0} className="btn-primary w-full text-xs">
              Generate Scannable QR Pass
            </button>
          </form>

          <section className="space-y-4 lg:col-span-7">
            {rawTokenOnce && (
              <EmergencyQrCard
                token={rawTokenOnce}
                passMeta={createdPassMeta}
                patientName={currentUser?.name}
              />
            )}

            <div className="card p-5 space-y-4">
              <h2 className="text-base font-bold text-navy-800">My Issued Passes</h2>
              {passes.length === 0 ? (
                <p className="text-xs text-slate-500">No Emergency Health QR Passes issued yet.</p>
              ) : (
                <div className="space-y-2.5">
                  {passes.map((p) => {
                    const isExpired = !p.revoked_at && p.expires_at && new Date(p.expires_at) <= new Date();
                    return (
                      <div key={p.id} className="flex flex-wrap items-start justify-between gap-2 rounded-lg border border-slate-200 p-3 text-xs dark:border-slate-700">
                        <div className="space-y-1">
                          <div className="font-bold text-navy-800">{p.id} — {p.purpose}</div>
                          <div className="text-[11px] text-slate-500 dark:text-slate-400">
                            Scans: {p.scan_count} · Expires: {new Date(p.expires_at).toLocaleString()}
                          </div>
                          {Array.isArray(p.allowed_scopes) && p.allowed_scopes.length > 0 && (
                            <div className="flex flex-wrap gap-1 pt-0.5">
                              {p.allowed_scopes.map((sc) => (
                                <span key={sc} className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] capitalize text-slate-700 dark:bg-slate-800 dark:text-slate-200">
                                  {sc.replace(/_/g, ' ')}
                                </span>
                              ))}
                            </div>
                          )}
                        </div>
                        {p.revoked_at ? (
                          <span className="badge bg-slate-200 text-slate-600 text-[10px] dark:bg-slate-700 dark:text-slate-200">Revoked</span>
                        ) : isExpired ? (
                          <span className="badge bg-amber-100 text-amber-800 text-[10px] dark:bg-amber-900/50 dark:text-amber-200">Expired</span>
                        ) : (
                          <button type="button" onClick={() => api.careRevokePass(p.id).then(loadAll)} className="btn-secondary border-red-200 px-2.5 py-1 text-[11px] text-emergency">
                            Revoke
                          </button>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}

              <details className="border-t border-slate-200 pt-3 dark:border-slate-700">
                <summary className="cursor-pointer text-[11px] font-semibold text-slate-600 dark:text-slate-300">
                  Authenticated token resolver (hospital/clinical check)
                </summary>
                <form onSubmit={handleResolvePass} className="mt-2 flex gap-2">
                  <input className="input-field flex-1 text-xs font-mono" placeholder="Paste opaque token…" value={resolveToken} onChange={(e) => setResolveToken(e.target.value)} />
                  <button type="submit" className="btn-secondary text-xs">Resolve</button>
                </form>
                {resolvedPass && (
                  <div className="mt-2 rounded-xl border border-domain-hospital-border bg-domain-hospital-soft/40 p-3 text-xs">
                    <div className="font-bold text-domain-hospital-text">Authorized Scope Resolved ({resolvedPass.purpose})</div>
                    <pre className="mt-1 overflow-x-auto text-[11px] text-navy-800">{JSON.stringify(resolvedPass.shared_data, null, 2)}</pre>
                  </div>
                )}
              </details>
            </div>
          </section>
        </div>
      )}

      {tab === 'bridge' && (
        <div className="space-y-4">
          <div className="card p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="flex items-center gap-2 text-base font-bold text-navy-800">
                <ShieldAlert className="h-4 w-4 text-domain-emergency" aria-hidden="true" /> PULSE BRIDGE — SBAR Handover Packet
              </h2>
              <button type="button" onClick={() => setTab('pass')} className="btn-secondary px-3 py-1 text-[11px]">
                <QrCode className="h-3.5 w-3.5" aria-hidden="true" /> Open QR Pass
              </button>
            </div>
            <p className="text-xs text-slate-600">Prepares permitted patient-reported allergies/medications &amp; transport info for the receiving hospital. Zero fabricated vitals.</p>
            <form onSubmit={handleCreatePacket} className="flex flex-wrap gap-2">
              <select required className="input-field flex-1 min-w-[220px] text-xs" value={bridgeReqId} onChange={(e) => setBridgeReqId(e.target.value)}>
                <option value="">Select emergency request…</option>
                {(store.emergency_requests || []).map((r) => (
                  <option key={r.id} value={r.id}>{r.id} — {r.selected_hospital_name} ({r.status})</option>
                ))}
              </select>
              <button type="submit" className="btn-emergency text-xs">Prepare Handover Packet</button>
            </form>
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            {packets.map((pkt) => (
              <div key={pkt.id} className="card p-4 text-xs space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-bold text-domain-emergency-text">{pkt.id}</span>
                  <span className="badge border border-slate-300 bg-slate-100 text-[10px]">{pkt.status}</span>
                </div>
                <div className="text-slate-600">Request: {pkt.emergency_request_id} → {pkt.destination_hospital_name}</div>
                <div className="rounded bg-slate-50 p-2 text-[11px]">
                  <div><strong>Situation:</strong> {pkt.sbar?.situation}</div>
                  <div><strong>Allergies (self-reported):</strong> {(pkt.sbar?.background?.allergies_self_reported || []).join(', ') || 'None'}</div>
                  <div><strong>Assessment:</strong> {pkt.sbar?.assessment}</div>
                </div>
                {['hospital_admin', 'doctor', 'platform_admin'].includes(currentUser.role) && !pkt.acknowledged_at && (
                  <button type="button" onClick={() => api.careAckBridgePacket(pkt.id).then(loadAll)} className="btn-teal px-3 py-1 text-[11px]">
                    Acknowledge Handover (Simulated)
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
