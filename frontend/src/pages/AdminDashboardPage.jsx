import React from 'react';
import { Link } from 'react-router-dom';
import { Shield, Lock, RotateCcw, Building2, BedDouble, Activity, Ambulance, Users } from 'lucide-react';
import { useApp } from '../context/AppContext';
import { AcceptanceBadge, SimulatedBadge } from '../components/StatusBadge';
import AdminAuditPanel from '../components/AdminAuditPanel';
import AdminOnboardingPanel from '../components/AdminOnboardingPanel';
import ControlCentrePanel from '../components/ControlCentrePanel';
import { DomainHero, OccupancyRing } from '../components/DomainVisuals';

export default function AdminDashboardPage() {
  const { store, currentUser, resetDemo, apiOnline } = useApp();

  if (!currentUser || currentUser.role !== 'platform_admin') {
    return (
      <div className="mx-auto max-w-xl px-4 py-16 text-center">
        <div className="card p-8">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-slate-100 text-navy-800">
            <Lock className="h-6 w-6" />
          </div>
          <h1 className="mt-4 font-display text-2xl font-bold text-navy-800">Platform Administrator Access Only</h1>
          <p className="mt-2 text-sm text-slate-600">
            Ordinary patient accounts cannot view network-wide operational metrics or reset platform state.
          </p>
          <Link to="/login" className="btn-primary mt-6">
            Sign In as Platform Administrator
          </Link>
        </div>
      </div>
    );
  }

  const totalBeds = store.hospitals.reduce((a, h) => a + Number(h.total_beds || 0), 0);
  const availBeds = store.hospitals.reduce((a, h) => a + Number(h.available_beds || 0), 0);
  const totalIcu = store.hospitals.reduce((a, h) => a + Number(h.icu_total || 0), 0);
  const availIcu = store.hospitals.reduce((a, h) => a + Number(h.icu_available || 0), 0);
  const pendingReqs = store.emergency_requests.filter((r) => r.status.includes('Pending')).length;
  const acceptedReqs = store.emergency_requests.filter((r) => r.status === 'Accepted').length;

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
      <DomainHero
        domain="afford"
        badge={`Platform Operations · ${apiOnline ? 'FastAPI Online' : 'Local Demo'} · Simulated`}
        title="Network Control Centre"
        subtitle="System-wide operational readiness, fleet status, and append-only security audit overview (zero clinical PHI)."
        actions={
          <button onClick={resetDemo} className="btn-secondary text-xs">
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" /> Reset Demo Data
          </button>
        }
      />

      <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="card p-4">
          <div className="text-[11px] font-bold uppercase tracking-wide text-slate-500">Simulated Facilities</div>
          <div className="mt-1 font-display text-3xl font-extrabold text-navy-800">{store.hospitals.length}</div>
          <div className="text-[11px] text-slate-500">Hyderabad demo network</div>
        </div>
        <div className="card p-4">
          <OccupancyRing label="Network Beds Used" used={Math.max(0, totalBeds - availBeds)} total={totalBeds} colorClass="text-amber-600" />
        </div>
        <div className="card p-4">
          <OccupancyRing label="Network ICU Used" used={Math.max(0, totalIcu - availIcu)} total={totalIcu} colorClass="text-teal-600" />
        </div>
        <div className="card p-4">
          <div className="text-[11px] font-bold uppercase tracking-wide text-slate-500">Requests &amp; Fleet</div>
          <div className="mt-1 font-display text-2xl font-extrabold text-navy-800">{store.emergency_requests.length} <span className="text-sm font-medium text-slate-500">reqs</span></div>
          <div className="text-[11px] text-slate-500">{pendingReqs} pending · {acceptedReqs} accepted · {store.ambulances.length} units</div>
        </div>
      </div>

      {/* Hospital Capacity Table */}
      <div className="card mt-6 overflow-hidden">
        <div className="flex items-center justify-between border-b border-slate-100 px-6 py-4">
          <h2 className="text-base font-bold text-navy-800">Hospital Capacity Registry (Simulated)</h2>
          <Users className="h-4 w-4 text-slate-400" />
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-[11px] font-bold uppercase text-slate-500">
              <tr>
                <th className="px-5 py-3">Hospital</th>
                <th className="px-5 py-3">District</th>
                <th className="px-5 py-3">Beds</th>
                <th className="px-5 py-3">ICU</th>
                <th className="px-5 py-3">ER</th>
                <th className="px-5 py-3">Doctors</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {store.hospitals.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-8 text-center text-slate-500">
                    No verified hospitals published yet. Use the Onboarding &amp; Verification Queue below to add facilities.
                  </td>
                </tr>
              ) : (
                store.hospitals.map((h) => (
                  <tr key={h.id} className="hover:bg-slate-50">
                    <td className="px-5 py-3 font-bold text-navy-800">{h.name}</td>
                    <td className="px-5 py-3 text-slate-600">{h.district}</td>
                    <td className="px-5 py-3 font-semibold">{h.available_beds}/{h.total_beds}</td>
                    <td className="px-5 py-3 font-semibold text-tealcare">{h.icu_available}/{h.icu_total}</td>
                    <td className="px-5 py-3 font-semibold">{h.er_available}/{h.er_capacity}</td>
                    <td className="px-5 py-3">{h.doctors_on_duty}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* All Requests Audit */}
      <div className="card mt-6 overflow-hidden">
        <div className="border-b border-slate-100 px-6 py-4">
          <h2 className="text-base font-bold text-navy-800">All Emergency Coordination Requests</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-[11px] font-bold uppercase text-slate-500">
              <tr>
                <th className="px-5 py-3">ID</th>
                <th className="px-5 py-3">Patient</th>
                <th className="px-5 py-3">Category</th>
                <th className="px-5 py-3">Hospital</th>
                <th className="px-5 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {store.emergency_requests.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-5 py-8 text-center text-slate-500">
                    No emergency coordination requests yet.
                  </td>
                </tr>
              ) : (
                store.emergency_requests.map((r) => (
                  <tr key={r.id}>
                    <td className="px-5 py-3 font-mono font-semibold text-medical">{r.id}</td>
                    <td className="px-5 py-3 font-medium text-navy-800">{r.patient_name}</td>
                    <td className="px-5 py-3 capitalize">{r.category}</td>
                    <td className="px-5 py-3">{r.selected_hospital_name}</td>
                    <td className="px-5 py-3"><AcceptanceBadge status={r.status} /></td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Production Onboarding & Admin Verification Queue */}
      <AdminOnboardingPanel hospitals={store.hospitals} />

      {/* Operational Emergency Control Centre (No Broad Clinical PHI) */}
      <ControlCentrePanel />

      {/* Live Filterable Security Audit Log (Read-Only / Append-Only) */}
      <AdminAuditPanel />
    </div>
  );
}
