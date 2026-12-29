import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Droplet,
  ExternalLink,
  FlaskConical,
  IndianRupee,
  Pill,
  ShieldCheck,
} from 'lucide-react';
import { api } from '../lib/api';
import { useApp } from '../context/AppContext';
import AccessibleTabs from '../components/AccessibleTabs';
import { SimulatedBadge } from '../components/StatusBadge';
import { DomainHero } from '../components/DomainVisuals';

export default function ServicesAffordPage() {
  const { currentUser, store, showToast } = useApp();
  const [tab, setTab] = useState('pharmacy');
  const [pharmacies, setPharmacies] = useState([]);
  const [pharmOrders, setPharmOrders] = useState([]);
  const [rxs, setRxs] = useState([]);
  const [pharmForm, setPharmForm] = useState({ pharmacy_id: 'PHARM-HYD-01', prescription_id: '', fulfillment_mode: 'pickup' });

  const [labs, setLabs] = useState([]);
  const [tests, setTests] = useState([]);
  const [labOrders, setLabOrders] = useState([]);
  const [labReports, setLabReports] = useState([]);
  const [labForm, setLabForm] = useState({ laboratory_id: 'LAB-HYD-01', test_code: 'CBC', collection_mode: 'walk_in', scheduled_date: new Date(Date.now() + 86400000).toISOString().slice(0, 10) });

  const [bloodGroup, setBloodGroup] = useState('O+');
  const [bloodBanks, setBloodBanks] = useState([]);
  const [bloodReqs, setBloodReqs] = useState([]);
  const [bloodForm, setBloodForm] = useState({ blood_bank_id: 'BB-HYD-01', blood_group: 'O+', component_type: 'PRBC', units_needed: 1 });

  const [schemes, setSchemes] = useState([]);
  const [costCheck, setCostCheck] = useState([]);
  const [policies, setPolicies] = useState([]);
  const [preauths, setPreauths] = useState([]);
  const [polForm, setPolForm] = useState({ payer_name: '', policy_type: 'private', policy_number: '', valid_until: '' });
  const [preForm, setPreForm] = useState({ policy_id: '', hospital_id: store.hospitals?.[0]?.id || '', requested_amount_inr: 25000 });
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setError('');
    try {
      const [pDir, lDir, bbDir, schRes, ccRes] = await Promise.all([
        api.svcListPharmacies(),
        api.svcListLabs(),
        api.svcListBloodBanks(bloodGroup, 'PRBC'),
        api.affordSchemes(),
        api.affordCostCheck(),
      ]);
      setPharmacies(pDir.pharmacies || []);
      setLabs(lDir.labs || []);
      setTests(lDir.tests || []);
      setBloodBanks(bbDir.blood_banks || []);
      setSchemes(schRes.schemes || []);
      setCostCheck(ccRes.comparisons || []);

      if (currentUser) {
        const [po, rx, lo, lr, br, pol, pa] = await Promise.all([
          api.svcListPharmacyOrders(),
          api.svcListPrescriptions(),
          api.svcListLabOrders(),
          api.svcListLabReports(),
          api.svcListBloodRequests(),
          api.affordListPolicies(),
          api.affordListPreauth(),
        ]);
        setPharmOrders(po.orders || []);
        setRxs(rx.prescriptions || []);
        setLabOrders(lo.orders || []);
        setLabReports(lr.reports || []);
        setBloodReqs(br.requests || []);
        setPolicies(pol.policies || []);
        setPreauths(pa.preauth_requests || []);
      }
    } catch (err) {
      setError(err.message || 'Unable to load services.');
    }
  }, [currentUser, bloodGroup]);

  useEffect(() => { load(); }, [load]);

  const tabs = [
    { id: 'pharmacy', label: 'PULSE PHARMACY', icon: Pill, domain: 'pharmacy' },
    { id: 'labs', label: 'PULSE LABS', icon: FlaskConical, domain: 'records' },
    { id: 'blood', label: 'PULSE BLOOD', icon: Droplet, domain: 'emergency' },
    { id: 'afford', label: 'PULSE AFFORD', icon: IndianRupee, domain: 'afford' },
  ];

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 space-y-5">
      <DomainHero
        domain={tab === 'labs' ? 'records' : tab === 'blood' ? 'emergency' : tab === 'afford' ? 'afford' : 'pharmacy'}
        badge="Simulated Healthcare Services"
        title={
          tab === 'labs'
            ? 'PULSE LABS — Diagnostics & Reports'
            : tab === 'blood'
            ? 'PULSE BLOOD — Group & Component Lookup'
            : tab === 'afford'
            ? 'PULSE AFFORD — Estimates, Schemes & Insurance'
            : 'PULSE PHARMACY — Availability Requests'
        }
        subtitle={
          tab === 'afford'
            ? 'Indicative INR cost checks, official scheme portals (PM-JAY / Aarogyasri), and masked policy inquiries.'
            : 'Clearly labelled demo services. Live partner dispensing, lab, and blood-bank APIs are not connected.'
        }
      />

      {error && (
        <div className="rounded-xl border border-domain-emergency-border bg-domain-emergency-soft px-4 py-3 text-xs text-domain-emergency-text">{error}</div>
      )}

      <AccessibleTabs tabs={tabs} activeId={tab} onChange={setTab} ariaLabel="Healthcare services and affordability" idPrefix="svc" />

      {tab === 'pharmacy' && (
        <div className="grid gap-5 lg:grid-cols-12">
          <section className="card p-5 lg:col-span-7 space-y-3">
            <h2 className="text-base font-bold text-navy-800">Simulated Pharmacy Directory</h2>
            <p className="text-[11px] text-slate-500">No real medication dispensing or automatic substitution is performed.</p>
            <div className="space-y-2">
              {pharmacies.map((p) => (
                <div key={p.id} className="rounded-xl border border-domain-pharmacy-border bg-domain-pharmacy-soft/25 p-3 text-xs">
                  <div className="font-bold text-navy-800">{p.name}</div>
                  <div className="text-[11px] text-slate-600">{p.district} · {p.operating_hours} · Delivery: {p.supports_delivery ? 'Yes (Demo)' : 'Pickup only'}</div>
                  <div className="mt-1 text-[10px] text-slate-500">{p.inventory_status}</div>
                </div>
              ))}
            </div>
          </section>
          <section className="card p-5 lg:col-span-5 space-y-3">
            <h2 className="text-base font-bold text-navy-800">Prescription Availability Request</h2>
            {!currentUser ? (
              <Link to="/login" className="btn-primary text-xs">Sign In to Submit Requests</Link>
            ) : (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  try {
                    await api.svcCreatePharmacyOrder(pharmForm);
                    showToast('Request Logged', 'Awaiting simulated pharmacy review.', 'success');
                    load();
                  } catch (err) { setError(err.message); }
                }}
                className="space-y-2 text-xs"
              >
                <select className="input-field" value={pharmForm.pharmacy_id} onChange={(e) => setPharmForm({ ...pharmForm, pharmacy_id: e.target.value })}>
                  {pharmacies.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                </select>
                <select required className="input-field" value={pharmForm.prescription_id} onChange={(e) => setPharmForm({ ...pharmForm, prescription_id: e.target.value })}>
                  <option value="">Select authorized prescription…</option>
                  {rxs.map((r) => <option key={r.id} value={r.id}>{r.id} — {r.doctor_name || 'Clinician'}</option>)}
                </select>
                <select className="input-field" value={pharmForm.fulfillment_mode} onChange={(e) => setPharmForm({ ...pharmForm, fulfillment_mode: e.target.value })}>
                  <option value="pickup">Pickup</option>
                  <option value="delivery">Delivery (Demo)</option>
                </select>
                <button type="submit" className="btn-primary w-full text-xs">Request Availability</button>
              </form>
            )}
            <div className="space-y-2 pt-2">
              {pharmOrders.map((o) => (
                <div key={o.id} className="rounded-lg border border-slate-200 p-2.5 text-xs">
                  <div className="flex justify-between font-bold"><span>{o.id}</span><span className="text-domain-route-text">{o.status}</span></div>
                  <div className="text-[11px] text-slate-600">{o.pharmacy_name} · Rx: {o.prescription_id}</div>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      {tab === 'labs' && (
        <div className="grid gap-5 lg:grid-cols-12">
          <section className="card p-5 lg:col-span-7 space-y-3">
            <h2 className="text-base font-bold text-navy-800">Test Catalogue &amp; Simulated Labs</h2>
            <div className="grid gap-2 sm:grid-cols-2">
              {tests.map((t) => (
                <div key={t.code} className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                  <div className="font-bold text-navy-800">{t.name}</div>
                  <div className="text-[11px] text-slate-600">Est. ₹{t.estimated_price_inr} · {t.requires_clinician_order ? 'Requires clinician order' : 'Self-request allowed'}</div>
                </div>
              ))}
            </div>
            {labReports.length > 0 && (
              <div className="pt-2">
                <h3 className="text-xs font-bold uppercase text-slate-500">Reports (Synthetic — No Auto Interpretation)</h3>
                {labReports.map((r) => <div key={r.id} className="mt-1 rounded border p-2 text-xs">{r.id}</div>)}
              </div>
            )}
          </section>
          <section className="card p-5 lg:col-span-5 space-y-3">
            <h2 className="text-base font-bold text-navy-800">Request Lab Booking</h2>
            {!currentUser ? (
              <Link to="/login" className="btn-primary text-xs">Sign In to Book Labs</Link>
            ) : (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  try {
                    await api.svcCreateLabOrder({
                      laboratory_id: labForm.laboratory_id,
                      test_codes: [labForm.test_code],
                      collection_mode: labForm.collection_mode,
                      scheduled_date: labForm.scheduled_date,
                    });
                    showToast('Lab Booking Requested', 'Simulated booking recorded.', 'success');
                    load();
                  } catch (err) { setError(err.message); }
                }}
                className="space-y-2 text-xs"
              >
                <select className="input-field" value={labForm.laboratory_id} onChange={(e) => setLabForm({ ...labForm, laboratory_id: e.target.value })}>
                  {labs.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
                </select>
                <select className="input-field" value={labForm.test_code} onChange={(e) => setLabForm({ ...labForm, test_code: e.target.value })}>
                  {tests.map((t) => <option key={t.code} value={t.code}>{t.name} (₹{t.estimated_price_inr})</option>)}
                </select>
                <select className="input-field" value={labForm.collection_mode} onChange={(e) => setLabForm({ ...labForm, collection_mode: e.target.value })}>
                  <option value="walk_in">Walk-In</option>
                  <option value="home_collection">Home Sample Collection (+₹150 Sim)</option>
                </select>
                <input type="date" required className="input-field" value={labForm.scheduled_date} onChange={(e) => setLabForm({ ...labForm, scheduled_date: e.target.value })} />
                <button type="submit" className="btn-primary w-full text-xs">Submit Lab Request</button>
              </form>
            )}
            <div className="space-y-2 pt-2">
              {labOrders.map((o) => (
                <div key={o.id} className="rounded-lg border border-slate-200 p-2.5 text-xs">
                  <div className="flex justify-between font-bold"><span>{o.id}</span><span>{o.status}</span></div>
                  <div className="text-[11px] text-slate-600">{(o.test_names || []).join(', ')} · {o.order_origin}</div>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      {tab === 'blood' && (
        <div className="grid gap-5 lg:grid-cols-12">
          <section className="card p-5 lg:col-span-7 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-bold text-navy-800">Blood Bank Directory (Simulated)</h2>
              <select className="input-field w-auto py-1 text-xs" value={bloodGroup} onChange={(e) => setBloodGroup(e.target.value)}>
                {['O+', 'O-', 'A+', 'A-', 'B+', 'B-', 'AB+', 'AB-'].map((bg) => <option key={bg} value={bg}>{bg}</option>)}
              </select>
            </div>
            <p className="text-[11px] text-slate-500">Availability is never guaranteed. Zero donor personal contact details are exposed.</p>
            <div className="space-y-2">
              {bloodBanks.map((bb) => (
                <div key={bb.id} className="rounded-xl border border-domain-emergency-border bg-domain-emergency-soft/25 p-3 text-xs">
                  <div className="flex justify-between gap-2">
                    <span className="font-bold text-navy-800">{bb.name}</span>
                    <span className="badge border border-slate-300 bg-white text-[10px]">{bb.availability_status}</span>
                  </div>
                  <div className="text-[11px] text-slate-600">{bb.district} · {bb.contact_phone}</div>
                </div>
              ))}
            </div>
          </section>
          <section className="card p-5 lg:col-span-5 space-y-3">
            <h2 className="text-base font-bold text-navy-800">Log Blood Requirement Request</h2>
            {!currentUser ? (
              <Link to="/login" className="btn-primary text-xs">Sign In to Request Blood</Link>
            ) : (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  try {
                    await api.svcCreateBloodRequest(bloodForm);
                    showToast('Blood Request Logged', 'Provider confirmation pending (Simulated).', 'warning');
                    load();
                  } catch (err) { setError(err.message); }
                }}
                className="space-y-2 text-xs"
              >
                <select className="input-field" value={bloodForm.blood_bank_id} onChange={(e) => setBloodForm({ ...bloodForm, blood_bank_id: e.target.value })}>
                  {bloodBanks.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
                </select>
                <div className="grid grid-cols-3 gap-2">
                  <select className="input-field" value={bloodForm.blood_group} onChange={(e) => setBloodForm({ ...bloodForm, blood_group: e.target.value })}>
                    {['O+', 'O-', 'A+', 'A-', 'B+', 'B-', 'AB+', 'AB-'].map((bg) => <option key={bg} value={bg}>{bg}</option>)}
                  </select>
                  <select className="input-field" value={bloodForm.component_type} onChange={(e) => setBloodForm({ ...bloodForm, component_type: e.target.value })}>
                    {['PRBC', 'Platelets', 'Plasma', 'Whole Blood'].map((c) => <option key={c} value={c}>{c}</option>)}
                  </select>
                  <input type="number" min={1} max={20} className="input-field" value={bloodForm.units_needed} onChange={(e) => setBloodForm({ ...bloodForm, units_needed: Number(e.target.value) })} />
                </div>
                <button type="submit" className="btn-emergency w-full text-xs">Submit Request</button>
              </form>
            )}
            <div className="space-y-2 pt-2">
              {bloodReqs.map((r) => (
                <div key={r.id} className="rounded-lg border border-slate-200 p-2.5 text-xs">
                  <div className="font-bold">{r.id} — {r.blood_group} {r.component_type} ({r.units_needed})</div>
                  <div className="text-[11px] text-domain-route-text">{r.status}</div>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      {tab === 'afford' && (
        <div className="space-y-5">
          <section className="card p-5 space-y-3">
            <h2 className="text-base font-bold text-navy-800">PULSE COST CHECK — Indicative INR Estimates</h2>
            <p className="text-[11px] text-slate-600">Sorted by indicative estimate only — NEVER a clinical quality ranking. Never delay emergency care for cost checks.</p>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-[11px] font-bold uppercase text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Service</th>
                    <th className="px-3 py-2">Provider</th>
                    <th className="px-3 py-2">Base</th>
                    <th className="px-3 py-2">Additional</th>
                    <th className="px-3 py-2">Est. Total</th>
                    <th className="px-3 py-2">Excluded</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {costCheck.map((e) => (
                    <tr key={e.id}>
                      <td className="px-3 py-2 font-semibold text-navy-800">{e.service_name}</td>
                      <td className="px-3 py-2">{e.provider_name}</td>
                      <td className="px-3 py-2">₹{e.base_inr}</td>
                      <td className="px-3 py-2">₹{e.additional_charges_inr}</td>
                      <td className="px-3 py-2 font-bold text-domain-afford-text">₹{e.estimated_total_inr}</td>
                      <td className="px-3 py-2 text-[11px] text-slate-500">{e.excluded_charges}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="grid gap-4 md:grid-cols-2">
            {schemes.map((s) => (
              <div key={s.id} className="card border-l-4 border-l-domain-afford p-5 text-xs space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="font-bold text-navy-800 text-sm">{s.name}</h3>
                  <span className="badge border border-slate-300 bg-slate-100 text-[10px]">Unverified Reference</span>
                </div>
                <p className="text-slate-600">{s.description}</p>
                <a href={s.official_source_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-semibold text-domain-hospital-text hover:underline">
                  Visit Official Portal <ExternalLink className="h-3 w-3" aria-hidden="true" />
                </a>
                <p className="text-[10px] text-slate-500">{s.note}</p>
              </div>
            ))}
          </section>

          {currentUser && (
            <div className="grid gap-5 lg:grid-cols-2">
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  try {
                    await api.affordAddPolicy({ ...polForm, valid_until: polForm.valid_until || null });
                    setPolForm({ payer_name: '', policy_type: 'private', policy_number: '', valid_until: '' });
                    showToast('Policy Saved (Masked)', 'No automatic eligibility confirmation.', 'success');
                    load();
                  } catch (err) { setError(err.message); }
                }}
                className="card p-5 space-y-2.5 text-xs"
              >
                <h3 className="flex items-center gap-1.5 text-sm font-bold text-navy-800">
                  <ShieldCheck className="h-4 w-4 text-tealcare" aria-hidden="true" /> Insurance Policies (Masked)
                </h3>
                <input required className="input-field" placeholder="Insurer / Payer name *" value={polForm.payer_name} onChange={(e) => setPolForm({ ...polForm, payer_name: e.target.value })} />
                <div className="grid grid-cols-2 gap-2">
                  <select className="input-field" value={polForm.policy_type} onChange={(e) => setPolForm({ ...polForm, policy_type: e.target.value })}>
                    <option value="private">Private</option>
                    <option value="employer">Employer</option>
                    <option value="pmjay">PM-JAY</option>
                    <option value="aarogyasri">Aarogyasri</option>
                  </select>
                  <input required minLength={4} className="input-field" placeholder="Policy number *" value={polForm.policy_number} onChange={(e) => setPolForm({ ...polForm, policy_number: e.target.value })} />
                </div>
                <button type="submit" className="btn-primary text-xs">Save Policy Reference</button>
                <div className="space-y-1.5 pt-2">
                  {policies.map((p) => (
                    <div key={p.id} className="rounded border bg-slate-50 px-3 py-2 flex justify-between">
                      <span className="font-semibold">{p.payer_name} ({p.policy_type})</span>
                      <span className="font-mono text-slate-600">{p.policy_number_masked}</span>
                    </div>
                  ))}
                </div>
              </form>

              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  try {
                    await api.affordCreatePreauth(preForm);
                    showToast('Preauth Inquiry Submitted', 'Simulated — never blocks emergency care.', 'info');
                    load();
                  } catch (err) { setError(err.message); }
                }}
                className="card p-5 space-y-2.5 text-xs"
              >
                <h3 className="text-sm font-bold text-navy-800">Cashless Preauthorization Inquiry (Simulated)</h3>
                <select required className="input-field" value={preForm.policy_id} onChange={(e) => setPreForm({ ...preForm, policy_id: e.target.value })}>
                  <option value="">Select saved policy…</option>
                  {policies.map((p) => <option key={p.id} value={p.id}>{p.payer_name} ({p.policy_number_masked})</option>)}
                </select>
                <input type="number" min={1} className="input-field" value={preForm.requested_amount_inr} onChange={(e) => setPreForm({ ...preForm, requested_amount_inr: Number(e.target.value) })} />
                <button type="submit" className="btn-secondary text-xs">Submit Preauth Inquiry</button>
                <div className="space-y-1.5 pt-2">
                  {preauths.map((pr) => (
                    <div key={pr.id} className="rounded border bg-slate-50 px-3 py-2 flex justify-between">
                      <span>{pr.id} — ₹{pr.requested_amount_inr}</span>
                      <span className="font-semibold text-domain-route-text">{pr.status}</span>
                    </div>
                  ))}
                </div>
              </form>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
