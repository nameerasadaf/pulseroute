import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  Ambulance,
  Building2,
  RefreshCw,
  Search,
  ShieldAlert,
} from 'lucide-react';
import { api } from '../lib/api';
import { AcceptanceBadge, SimulatedBadge } from './StatusBadge';

function stateBadge(state) {
  if (state === 'available') return 'border-domain-hospital-border bg-domain-hospital-soft text-domain-hospital-text';
  if (state === 'limited') return 'border-domain-route-border bg-domain-route-soft text-domain-route-text';
  if (state === 'at_capacity') return 'border-domain-emergency-border bg-domain-emergency-soft text-domain-emergency-text';
  return 'border-slate-300 bg-slate-100 text-slate-700';
}

export default function ControlCentrePanel() {
  const [data, setData] = useState(null);
  const [q, setQ] = useState('');
  const [status, setStatus] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async (query = q, st = status) => {
    setLoading(true);
    setError('');
    try {
      const res = await api.coordControlCentre({ q: query, status: st });
      setData(res);
    } catch (err) {
      setError(err.message || 'Unable to load Control Centre overview.');
    } finally {
      setLoading(false);
    }
  }, [q, status]);

  useEffect(() => {
    load('', '');
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleFilter = (e) => {
    e.preventDefault();
    load(q, status);
  };

  const summary = data?.summary || {};
  const requests = data?.requests || [];
  const readiness = data?.readiness || [];
  const units = data?.units || [];

  return (
    <section className="card mt-6 overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-slate-50 px-6 py-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="flex items-center gap-2 text-base font-bold text-navy-800">
              <Activity className="h-4 w-4 text-tealcare" aria-hidden="true" />
              Operational Control Centre
            </h2>
            <SimulatedBadge label="Simulated" />
            <span className="badge border border-domain-route-border bg-domain-route-soft text-domain-route-text">
              <ShieldAlert className="h-3 w-3 shrink-0" aria-hidden="true" /> LIVE TRACKING NOT CONNECTED
            </span>
          </div>
          <p className="mt-0.5 text-xs text-slate-600">
            Operational coordination view only — private clinical PHI (allergies, medical history, phone, descriptions) is excluded.
          </p>
        </div>
        <button type="button" onClick={() => load(q, status)} className="btn-secondary px-3 py-1.5 text-xs">
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" /> Refresh
        </button>
      </div>

      {error && (
        <div className="mx-6 mt-4 rounded-xl border border-domain-emergency-border bg-domain-emergency-soft px-4 py-2.5 text-xs text-domain-emergency-text">
          {error}
        </div>
      )}

      <div className="p-6 space-y-6">
        {/* Operational KPIs */}
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {[
            { label: 'Active Requests', value: summary.active_requests ?? '—', tone: 'text-navy-800' },
            { label: 'Pending Decisions', value: summary.pending_hospital_decisions ?? '—', tone: 'text-domain-route-text' },
            { label: 'Available Units', value: summary.available_units ?? '—', tone: 'text-domain-hospital-text' },
            { label: 'Assigned Units', value: summary.assigned_units ?? '—', tone: 'text-domain-route-text' },
            { label: 'Hospitals Attention', value: summary.hospitals_requiring_attention ?? '—', tone: 'text-domain-emergency-text' },
          ].map((k) => (
            <div key={k.label} className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5">
              <div className="text-[10px] font-bold uppercase tracking-wide text-slate-500">{k.label}</div>
              <div className={`mt-1 font-display text-2xl font-extrabold ${k.tone}`}>{k.value}</div>
            </div>
          ))}
        </div>

        {/* Search & Filter */}
        <form onSubmit={handleFilter} className="flex flex-wrap items-center gap-2">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
            <label htmlFor="cc-search" className="sr-only">Search requests</label>
            <input
              id="cc-search"
              className="input-field py-2 pl-8 text-xs"
              placeholder="Search request ID, category, or hospital…"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>
          <label htmlFor="cc-status" className="sr-only">Filter by status</label>
          <select
            id="cc-status"
            className="input-field w-auto py-2 text-xs"
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              load(q, e.target.value);
            }}
          >
            <option value="">All Statuses</option>
            <option value="Pending Confirmation">Pending Confirmation</option>
            <option value="Accepted">Accepted</option>
            <option value="Rejected">Rejected</option>
            <option value="Cancelled">Cancelled</option>
          </select>
          <button type="submit" className="btn-primary px-4 py-2 text-xs">Apply</button>
        </form>

        {/* Operational Request Queue (No PHI) */}
        <div className="overflow-x-auto rounded-xl border border-slate-200">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-[11px] font-bold uppercase text-slate-500">
              <tr>
                <th className="px-4 py-2.5">Request ID</th>
                <th className="px-4 py-2.5">Category</th>
                <th className="px-4 py-2.5">Hospital</th>
                <th className="px-4 py-2.5">Transport</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5">Updated</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={6} className="px-4 py-5 text-center text-slate-500">Loading operational queue…</td>
                </tr>
              ) : requests.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-5 text-center text-slate-500">No requests match the current filter.</td>
                </tr>
              ) : (
                requests.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5 font-mono font-semibold text-medical">{r.id}</td>
                    <td className="px-4 py-2.5 capitalize">{r.category}</td>
                    <td className="px-4 py-2.5">{r.selected_hospital_name || '—'}</td>
                    <td className="px-4 py-2.5 capitalize">{r.transport_mode || '—'}</td>
                    <td className="px-4 py-2.5"><AcceptanceBadge status={r.status} /></td>
                    <td className="px-4 py-2.5 text-[11px] text-slate-500">
                      {r.updated_at ? new Date(r.updated_at).toLocaleString() : '—'}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Readiness Grid & Fleet Strip */}
        <div className="grid gap-5 lg:grid-cols-12">
          <div className="lg:col-span-8">
            <h3 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-slate-500">
              <Building2 className="h-3.5 w-3.5 text-domain-hospital-text" aria-hidden="true" />
              Hospital Readiness Grid ({readiness.length})
            </h3>
            <div className="mt-2 grid gap-2.5 sm:grid-cols-2">
              {readiness.map((h) => (
                <div key={h.id} className="rounded-xl border border-slate-200 bg-white p-3 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <div className="font-bold text-navy-800">{h.name}</div>
                    <span className={`badge border text-[10px] ${stateBadge(h.readiness?.state)}`}>
                      {h.readiness?.label || 'Unknown'}
                    </span>
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-600">
                    <span>{h.district}</span>
                    <span>· Beds {h.available_beds}/{h.total_beds}</span>
                    <span>· ER {h.er_available}</span>
                    <span>· ICU {h.icu_available}</span>
                    {h.readiness?.is_stale && (
                      <span className="badge border border-domain-route-border bg-domain-route-soft text-[10px] text-domain-route-text">
                        Stale
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="lg:col-span-4">
            <h3 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-slate-500">
              <Ambulance className="h-3.5 w-3.5 text-domain-route-text" aria-hidden="true" />
              Fleet Utilization ({units.length})
            </h3>
            <div className="mt-2 space-y-2">
              {units.map((u) => (
                <div key={u.unit_id} className="rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-navy-800">{u.unit_code}</span>
                    <span
                      className={`badge border text-[10px] capitalize ${
                        u.operational_status === 'available'
                          ? 'border-domain-hospital-border bg-domain-hospital-soft text-domain-hospital-text'
                          : 'border-domain-route-border bg-domain-route-soft text-domain-route-text'
                      }`}
                    >
                      {u.operational_status}
                    </span>
                  </div>
                  <div className="mt-0.5 text-[10px] text-slate-500">
                    {u.assigned_request_id ? `Assigned: ${u.assigned_request_id}` : 'Ready (Simulated)'}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
