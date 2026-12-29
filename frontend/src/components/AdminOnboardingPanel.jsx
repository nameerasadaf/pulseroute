import React, { useCallback, useEffect, useState } from 'react';
import { Building2, UserPlus, ShieldCheck, RefreshCw } from 'lucide-react';
import { api } from '../lib/api';

const EMPTY_HOSP = {
  region_id: '',
  name: '',
  district: '',
  address: '',
  phone: '',
  tier: 'Secondary',
  lat: '17.3850',
  lng: '78.4867',
  hfr_facility_id: '',
};

const EMPTY_DOC = {
  hospital_id: '',
  full_name: '',
  speciality: '',
  qualification: '',
  registration_number: '',
  experience_years: '',
  consultation_fee_inr: '',
};

export default function AdminOnboardingPanel({ hospitals = [] }) {
  const [regions, setRegions] = useState([]);
  const [pending, setPending] = useState({ hospitals: [], doctors: [] });
  const [hospForm, setHospForm] = useState(EMPTY_HOSP);
  const [docForm, setDocForm] = useState(EMPTY_DOC);
  const [statusMsg, setStatusMsg] = useState('');
  const [errorMsg, setErrorMsg] = useState('');
  const [busy, setBusy] = useState(false);

  const loadData = useCallback(async () => {
    try {
      const [regRes, pendRes] = await Promise.all([
        api.onboardingRegions(),
        api.adminListPendingOnboarding(),
      ]);
      const rList = regRes.regions || [];
      setRegions(rList);
      if (rList.length > 0) {
        setHospForm((f) => (f.region_id ? f : { ...f, region_id: rList[0].id }));
      }
      setPending({ hospitals: pendRes.hospitals || [], doctors: pendRes.doctors || [] });
    } catch (e) {
      setErrorMsg(e.message || 'Unable to load onboarding queue.');
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleCreateHospital = async (e) => {
    e.preventDefault();
    setBusy(true);
    setErrorMsg('');
    setStatusMsg('');
    try {
      await api.onboardingCreateHospital({
        ...hospForm,
        lat: Number(hospForm.lat),
        lng: Number(hospForm.lng),
        hfr_facility_id: hospForm.hfr_facility_id.trim() || null,
      });
      setStatusMsg('Hospital registered as pending_review with 0 fabricated beds.');
      setHospForm((f) => ({ ...EMPTY_HOSP, region_id: f.region_id }));
      await loadData();
    } catch (err) {
      setErrorMsg(err.message || 'Hospital registration failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleCreateDoctor = async (e) => {
    e.preventDefault();
    setBusy(true);
    setErrorMsg('');
    setStatusMsg('');
    try {
      await api.onboardingCreateDoctor({
        ...docForm,
        experience_years: docForm.experience_years === '' ? null : Number(docForm.experience_years),
        consultation_fee_inr: docForm.consultation_fee_inr === '' ? null : Number(docForm.consultation_fee_inr),
      });
      setStatusMsg('Doctor added as unverified pending admin review.');
      setDocForm(EMPTY_DOC);
      await loadData();
    } catch (err) {
      setErrorMsg(err.message || 'Doctor onboarding failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyHospital = async (id, decision) => {
    setBusy(true);
    setErrorMsg('');
    setStatusMsg('');
    try {
      await api.adminVerifyHospital(id, decision);
      setStatusMsg(`Hospital status updated to ${decision}.`);
      await loadData();
    } catch (err) {
      setErrorMsg(err.message || 'Hospital verification failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyDoctor = async (id, decision) => {
    setBusy(true);
    setErrorMsg('');
    setStatusMsg('');
    try {
      await api.adminVerifyDoctor(id, decision);
      setStatusMsg(`Doctor status updated to ${decision}.`);
      await loadData();
    } catch (err) {
      setErrorMsg(err.message || 'Doctor verification failed.');
    } finally {
      setBusy(false);
    }
  };

  const allHospitalChoices = [
    ...hospitals,
    ...pending.hospitals.filter((ph) => !hospitals.some((h) => h.id === ph.id)),
  ];

  return (
    <div className="card mt-6 p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-base font-bold text-navy-800">
            <ShieldCheck className="h-4 w-4 text-teal-600" aria-hidden="true" />
            Onboarding &amp; Admin Verification Queue
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            New hospitals start inactive with 0 capacity; new doctors start unverified until approved.
          </p>
        </div>
        <button type="button" onClick={loadData} className="btn-secondary text-xs">
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" /> Refresh Queue
        </button>
      </div>

      {statusMsg && <div className="mt-3 rounded-lg bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800">{statusMsg}</div>}
      {errorMsg && <div className="mt-3 rounded-lg bg-rose-50 px-3 py-2 text-xs font-medium text-rose-800">{errorMsg}</div>}

      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <form onSubmit={handleCreateHospital} className="space-y-3 rounded-xl border border-slate-200 p-4">
          <h3 className="flex items-center gap-1.5 text-sm font-bold text-navy-800">
            <Building2 className="h-4 w-4 text-teal-600" aria-hidden="true" /> Register Hospital
          </h3>
          <div className="grid gap-2.5 sm:grid-cols-2">
            <select className="input-field text-xs" value={hospForm.region_id} onChange={(e) => setHospForm({ ...hospForm, region_id: e.target.value })} required>
              <option value="">Select Region</option>
              {regions.map((r) => (
                <option key={r.id} value={r.id}>{r.name} ({r.code})</option>
              ))}
            </select>
            <input className="input-field text-xs" placeholder="Hospital Name" value={hospForm.name} onChange={(e) => setHospForm({ ...hospForm, name: e.target.value })} required />
            <input className="input-field text-xs" placeholder="District / Area" value={hospForm.district} onChange={(e) => setHospForm({ ...hospForm, district: e.target.value })} required />
            <input className="input-field text-xs" placeholder="Contact Phone" value={hospForm.phone} onChange={(e) => setHospForm({ ...hospForm, phone: e.target.value })} required />
            <input className="input-field text-xs sm:col-span-2" placeholder="Street Address" value={hospForm.address} onChange={(e) => setHospForm({ ...hospForm, address: e.target.value })} required />
            <input className="input-field text-xs" placeholder="Tier (e.g. Tertiary)" value={hospForm.tier} onChange={(e) => setHospForm({ ...hospForm, tier: e.target.value })} required />
            <input className="input-field text-xs" placeholder="HFR Facility ID (optional)" value={hospForm.hfr_facility_id} onChange={(e) => setHospForm({ ...hospForm, hfr_facility_id: e.target.value })} />
            <input className="input-field text-xs" type="number" step="any" placeholder="Latitude" value={hospForm.lat} onChange={(e) => setHospForm({ ...hospForm, lat: e.target.value })} required />
            <input className="input-field text-xs" type="number" step="any" placeholder="Longitude" value={hospForm.lng} onChange={(e) => setHospForm({ ...hospForm, lng: e.target.value })} required />
          </div>
          <button type="submit" disabled={busy} className="btn-primary text-xs">Submit Hospital (Pending Review)</button>
        </form>

        <form onSubmit={handleCreateDoctor} className="space-y-3 rounded-xl border border-slate-200 p-4">
          <h3 className="flex items-center gap-1.5 text-sm font-bold text-navy-800">
            <UserPlus className="h-4 w-4 text-indigo-600" aria-hidden="true" /> Add Doctor
          </h3>
          <div className="grid gap-2.5 sm:grid-cols-2">
            <select className="input-field text-xs sm:col-span-2" value={docForm.hospital_id} onChange={(e) => setDocForm({ ...docForm, hospital_id: e.target.value })} required>
              <option value="">Select Hospital</option>
              {allHospitalChoices.map((h) => (
                <option key={h.id} value={h.id}>{h.name}</option>
              ))}
            </select>
            <input className="input-field text-xs" placeholder="Full Name (Dr. ...)" value={docForm.full_name} onChange={(e) => setDocForm({ ...docForm, full_name: e.target.value })} required />
            <input className="input-field text-xs" placeholder="Speciality" value={docForm.speciality} onChange={(e) => setDocForm({ ...docForm, speciality: e.target.value })} required />
            <input className="input-field text-xs" placeholder="Qualification (optional)" value={docForm.qualification} onChange={(e) => setDocForm({ ...docForm, qualification: e.target.value })} />
            <input className="input-field text-xs" placeholder="Registration No. (optional)" value={docForm.registration_number} onChange={(e) => setDocForm({ ...docForm, registration_number: e.target.value })} />
            <input className="input-field text-xs" type="number" min="0" placeholder="Experience (years)" value={docForm.experience_years} onChange={(e) => setDocForm({ ...docForm, experience_years: e.target.value })} />
            <input className="input-field text-xs" type="number" min="0" placeholder="Fee INR (optional)" value={docForm.consultation_fee_inr} onChange={(e) => setDocForm({ ...docForm, consultation_fee_inr: e.target.value })} />
          </div>
          <button type="submit" disabled={busy} className="btn-primary text-xs">Add Doctor (Unverified)</button>
        </form>
      </div>

      <div className="mt-6 grid gap-5 lg:grid-cols-2">
        <div>
          <h3 className="text-xs font-bold uppercase tracking-wide text-slate-500">
            Pending Hospitals ({pending.hospitals.length})
          </h3>
          {pending.hospitals.length === 0 ? (
            <div className="mt-2 rounded-xl border border-dashed border-slate-200 p-4 text-center text-xs text-slate-500">
              No hospitals awaiting verification.
            </div>
          ) : (
            <div className="mt-2 space-y-2">
              {pending.hospitals.map((h) => (
                <div key={h.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 p-3 text-xs">
                  <div>
                    <div className="font-bold text-navy-800">{h.name}</div>
                    <div className="text-slate-500">{h.district} · {h.verification_status}</div>
                  </div>
                  <div className="flex gap-1.5">
                    <button type="button" disabled={busy} onClick={() => handleVerifyHospital(h.id, 'verified')} className="btn-primary px-2.5 py-1 text-[11px]">Verify</button>
                    <button type="button" disabled={busy} onClick={() => handleVerifyHospital(h.id, 'suspended')} className="btn-secondary px-2.5 py-1 text-[11px]">Suspend</button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div>
          <h3 className="text-xs font-bold uppercase tracking-wide text-slate-500">
            Pending Doctors ({pending.doctors.length})
          </h3>
          {pending.doctors.length === 0 ? (
            <div className="mt-2 rounded-xl border border-dashed border-slate-200 p-4 text-center text-xs text-slate-500">
              No doctors awaiting verification.
            </div>
          ) : (
            <div className="mt-2 space-y-2">
              {pending.doctors.map((d) => (
                <div key={d.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 p-3 text-xs">
                  <div>
                    <div className="font-bold text-navy-800">{d.name || d.full_name}</div>
                    <div className="text-slate-500">{d.speciality} · {d.hospital_name || 'Hospital'}</div>
                  </div>
                  <div className="flex gap-1.5">
                    <button type="button" disabled={busy} onClick={() => handleVerifyDoctor(d.id, 'verified')} className="btn-primary px-2.5 py-1 text-[11px]">Verify</button>
                    <button type="button" disabled={busy} onClick={() => handleVerifyDoctor(d.id, 'unverified')} className="btn-secondary px-2.5 py-1 text-[11px]">Hold</button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
