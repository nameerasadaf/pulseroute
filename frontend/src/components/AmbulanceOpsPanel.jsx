import React, { useCallback, useEffect, useState } from 'react';
import {
  Ambulance,
  ArrowRight,
  History,
  MessageSquare,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react';
import { api } from '../lib/api';
import { useApp } from '../context/AppContext';
import { AcceptanceBadge, SimulatedBadge } from './StatusBadge';
import { getLocationFreshness } from '../lib/locationFreshness';

// Mirror of backend DISPATCH_TRANSITIONS in coordination.py
const DISPATCH_TRANSITIONS = {
  'Request submitted': ['Awaiting ambulance confirmation', 'Ambulance assigned', 'Cancelled'],
  'Awaiting ambulance confirmation': ['Ambulance assigned', 'Cancelled'],
  'Ambulance assigned': ['Ambulance on the way', 'Cancelled'],
  'Ambulance on the way': ['Arrived at pickup', 'Patient picked up', 'Cancelled'],
  'Arrived at pickup': ['Patient picked up', 'Cancelled'],
  'Patient picked up': ['Arrived at hospital'],
  'Arrived at hospital': ['Handover completed'],
  'Handover completed': [],
  Cancelled: [],
};

export default function AmbulanceOpsPanel({ hospitalId, requests = [] }) {
  const { currentUser, store, refreshFromBackend, showToast } = useApp();
  const canViewCapacityHistory = Boolean(
    currentUser && ['hospital_admin', 'platform_admin', 'doctor'].includes(currentUser.role)
  );
  const [units, setUnits] = useState([]);
  const [snapshots, setSnapshots] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busyId, setBusyId] = useState('');
  const [assignReqByUnit, setAssignReqByUnit] = useState({});
  const [clarifyReqId, setClarifyReqId] = useState('');
  const [clarifyMsg, setClarifyMsg] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [unitRes, histRes] = await Promise.all([
        api.coordAmbulanceUnits(),
        hospitalId && canViewCapacityHistory
          ? api.coordCapacityHistory(hospitalId)
          : Promise.resolve({ snapshots: [] }),
      ]);
      setUnits(unitRes.units || []);
      setSnapshots(histRes.snapshots || []);
    } catch (err) {
      setError(err.message || 'Unable to load ambulance operations.');
    } finally {
      setLoading(false);
    }
  }, [hospitalId, canViewCapacityHistory]);

  useEffect(() => {
    load();
  }, [load]);

  const activeRequests = requests.filter((r) => r.status !== 'Rejected' && r.status !== 'Cancelled');
  const hospitalDispatches = (store.ambulances || []).filter(
    (a) => !hospitalId || a.destination_hospital_id === hospitalId
  );

  const handleAssign = async (unitId) => {
    const reqId = assignReqByUnit[unitId];
    if (!reqId) return;
    setBusyId(unitId);
    setError('');
    try {
      await api.coordAssignUnit(unitId, {
        emergency_request_id: reqId,
        note: 'Assigned via Hospital Portal (Simulated — NOT real dispatch).',
      });
      if (showToast) showToast('Unit Assigned (Simulated)', 'Simulated ambulance unit assigned.', 'success');
      await Promise.all([load(), refreshFromBackend ? refreshFromBackend() : Promise.resolve()]);
    } catch (err) {
      setError(err.message || 'Failed to assign unit.');
    } finally {
      setBusyId('');
    }
  };

  const handleTransition = async (ambId, nextStatus) => {
    setBusyId(`${ambId}:${nextStatus}`);
    setError('');
    try {
      await api.coordTransitionDispatch(ambId, {
        status: nextStatus,
        note: `Simulated staff transition to ${nextStatus}.`,
      });
      if (showToast) showToast('Dispatch Updated', `Status set to ${nextStatus} (Simulated).`, 'success');
      await Promise.all([load(), refreshFromBackend ? refreshFromBackend() : Promise.resolve()]);
    } catch (err) {
      setError(err.message || 'Transition rejected.');
    } finally {
      setBusyId('');
    }
  };

  const handleSendClarification = async (e) => {
    e.preventDefault();
    if (!clarifyReqId || clarifyMsg.trim().length < 3) return;
    setBusyId('clarify');
    setError('');
    try {
      await api.coordRequestClarify(clarifyReqId, clarifyMsg.trim());
      setClarifyMsg('');
      setClarifyReqId('');
      if (showToast) showToast('Clarification Sent', 'Patient notified of your clarification request.', 'success');
      if (refreshFromBackend) await refreshFromBackend();
    } catch (err) {
      setError(err.message || 'Unable to send clarification.');
    } finally {
      setBusyId('');
    }
  };

  return (
    <section className="mt-6 space-y-5">
      <div className="card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-domain-route-border bg-domain-route-soft/45 px-6 py-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="flex items-center gap-2 text-base font-bold text-navy-800">
                <Ambulance className="h-4 w-4 text-domain-route-text" aria-hidden="true" />
                Ambulance Fleet &amp; Simulated Dispatch
              </h2>
              <SimulatedBadge label="Simulated" />
              <span className="badge border border-domain-route-border bg-white text-domain-route-text">
                <ShieldAlert className="h-3 w-3 shrink-0" aria-hidden="true" /> LIVE TRACKING NOT CONNECTED
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-600">
              Demo fleet assignment and explicit state transitions only. No real ambulance dispatch occurs.
            </p>
          </div>
          <button type="button" onClick={load} className="btn-secondary px-3 py-1.5 text-xs">
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" /> Refresh Ops
          </button>
        </div>

        {error && (
          <div className="mx-6 mt-4 rounded-xl border border-domain-emergency-border bg-domain-emergency-soft px-4 py-2.5 text-xs text-domain-emergency-text">
            {error}
          </div>
        )}

        <div className="p-6 space-y-6">
          {/* Fleet Units */}
          <div>
            <h3 className="text-xs font-bold uppercase tracking-wide text-slate-500">
              Fleet Units ({units.length})
            </h3>
            {loading ? (
              <p className="mt-2 text-xs text-slate-500">Loading simulated fleet…</p>
            ) : (
              <div className="mt-3 grid gap-3 md:grid-cols-3">
                {units.map((u) => {
                  const isAvailable = u.operational_status === 'available' && !u.assigned_request_id;
                  return (
                    <div key={u.unit_id} className="flex flex-col justify-between rounded-xl border border-slate-200 bg-slate-50/70 p-4 text-xs">
                      <div>
                        <div className="flex items-start justify-between gap-2">
                          <div className="font-bold text-navy-800">{u.unit_code}</div>
                          <span
                            className={`badge border text-[10px] capitalize ${
                              isAvailable
                                ? 'border-domain-hospital-border bg-domain-hospital-soft text-domain-hospital-text'
                                : 'border-domain-route-border bg-domain-route-soft text-domain-route-text'
                            }`}
                          >
                            {u.operational_status}
                          </span>
                        </div>
                        <div className="mt-1 text-[11px] text-slate-600">{u.vehicle_type}</div>
                        <div className="mt-0.5 text-[10px] text-slate-500">{u.crew_label}</div>
                        <div className="mt-2 flex flex-wrap gap-1">
                          {(u.equipment || []).slice(0, 4).map((eq) => (
                            <span key={eq} className="rounded bg-white px-1.5 py-0.5 text-[10px] text-slate-600 border border-slate-200">
                              {eq}
                            </span>
                          ))}
                        </div>
                        {u.assigned_request_id && (
                          <div className="mt-2 font-mono text-[10px] font-semibold text-domain-route-text">
                            Assigned: {u.assigned_request_id}
                          </div>
                        )}
                      </div>

                      {isAvailable && (
                        <div className="mt-3 space-y-2 border-t border-slate-200 pt-3">
                          <label htmlFor={`assign-${u.unit_id}`} className="sr-only">
                            Select emergency request for {u.unit_code}
                          </label>
                          <select
                            id={`assign-${u.unit_id}`}
                            className="input-field py-1.5 text-[11px]"
                            value={assignReqByUnit[u.unit_id] || ''}
                            onChange={(e) => setAssignReqByUnit((prev) => ({ ...prev, [u.unit_id]: e.target.value }))}
                          >
                            <option value="">Assign to request…</option>
                            {activeRequests.map((r) => (
                              <option key={r.id} value={r.id}>
                                {r.id} — {r.category} ({r.status})
                              </option>
                            ))}
                          </select>
                          <button
                            type="button"
                            disabled={!assignReqByUnit[u.unit_id] || busyId === u.unit_id}
                            onClick={() => handleAssign(u.unit_id)}
                            className="btn-route w-full py-1.5 text-[11px] disabled:opacity-50"
                          >
                            {busyId === u.unit_id ? 'Assigning…' : 'Assign Simulated Unit'}
                          </button>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Active & Recent Dispatches with Explicit Transitions */}
          <div>
            <h3 className="text-xs font-bold uppercase tracking-wide text-slate-500">
              Dispatches &amp; Explicit State Transitions ({hospitalDispatches.length})
            </h3>
            {hospitalDispatches.length === 0 ? (
              <p className="mt-2 text-xs text-slate-500">No simulated dispatches linked to this hospital yet.</p>
            ) : (
              <div className="mt-3 space-y-2.5">
                {hospitalDispatches.map((d) => {
                  const nextStates = DISPATCH_TRANSITIONS[d.status] || [];
                  return (
                    <div key={d.id} className="rounded-xl border border-slate-200 bg-white p-4 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono font-bold text-domain-route-text">{d.id}</span>
                          {d.emergency_request_id && (
                            <span className="font-mono text-[11px] text-slate-500">Req: {d.emergency_request_id}</span>
                          )}
                          <AcceptanceBadge status={d.status} />
                        </div>
                        <span className="flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                          <span>{d.unit_code || d.vehicle_type} · Est. ETA {d.eta_mins}m (Sim)</span>
                          {(() => {
                            const f = getLocationFreshness(d.updated_at);
                            return (
                              <span
                                className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${
                                  f.isStale
                                    ? 'border-red-300 bg-red-50 text-red-800'
                                    : 'border-emerald-300 bg-emerald-50 text-emerald-800'
                                }`}
                              >
                                {f.label}
                              </span>
                            );
                          })()}
                        </span>
                      </div>
                      {nextStates.length > 0 && (
                        <div className="mt-3 flex flex-wrap gap-2">
                          {nextStates.map((st) => (
                            <button
                              key={st}
                              type="button"
                              disabled={busyId === `${d.id}:${st}`}
                              onClick={() => handleTransition(d.id, st)}
                              className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-[11px] font-semibold transition disabled:opacity-50 ${
                                st === 'Cancelled'
                                  ? 'border-red-200 bg-red-50 text-emergency hover:bg-red-100'
                                  : 'border-domain-route-border bg-domain-route-soft text-domain-route-text hover:brightness-95'
                              }`}
                            >
                              <ArrowRight className="h-3 w-3" aria-hidden="true" />
                              {st}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Request Clarification + Append-Only Capacity History */}
          <div className="grid gap-5 lg:grid-cols-2">
            <form onSubmit={handleSendClarification} className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 text-xs space-y-3">
              <h3 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-slate-700">
                <MessageSquare className="h-3.5 w-3.5 text-medical" aria-hidden="true" /> Request Patient Clarification
              </h3>
              <div>
                <label htmlFor="clarify-req-select" className="sr-only">Select request</label>
                <select
                  id="clarify-req-select"
                  className="input-field py-2 text-xs"
                  value={clarifyReqId}
                  onChange={(e) => setClarifyReqId(e.target.value)}
                >
                  <option value="">Choose an emergency request…</option>
                  {activeRequests.map((r) => (
                    <option key={r.id} value={r.id}>{r.id} — {r.patient_name} ({r.status})</option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="clarify-message" className="sr-only">Clarification message</label>
                <textarea
                  id="clarify-message"
                  rows={2}
                  maxLength={500}
                  className="input-field text-xs"
                  placeholder="e.g., Please confirm whether oxygen support is currently in use during transit."
                  value={clarifyMsg}
                  onChange={(e) => setClarifyMsg(e.target.value)}
                />
              </div>
              <button
                type="submit"
                disabled={!clarifyReqId || clarifyMsg.trim().length < 3 || busyId === 'clarify'}
                className="btn-primary px-3 py-1.5 text-xs disabled:opacity-50"
              >
                {busyId === 'clarify' ? 'Sending…' : 'Send Clarification'}
              </button>
            </form>

            <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 text-xs">
              <h3 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-slate-700">
                <History className="h-3.5 w-3.5 text-tealcare" aria-hidden="true" /> Capacity Snapshot History (Append-Only)
              </h3>
              {snapshots.length === 0 ? (
                <p className="mt-2 text-[11px] text-slate-500">
                  No readiness snapshots recorded yet via `/api/coord/hospitals/{hospitalId}/readiness`.
                </p>
              ) : (
                <div className="mt-2 max-h-40 overflow-y-auto">
                  <table className="w-full text-left text-[11px]">
                    <thead className="text-[10px] font-bold uppercase text-slate-500">
                      <tr>
                        <th className="py-1 pr-2">Time</th>
                        <th className="py-1 pr-2">Beds</th>
                        <th className="py-1 pr-2">ICU</th>
                        <th className="py-1">ER</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200">
                      {snapshots.slice(0, 10).map((s) => (
                        <tr key={s.id}>
                          <td className="py-1 pr-2 text-slate-600">{new Date(s.recorded_at).toLocaleString()}</td>
                          <td className="py-1 pr-2 font-semibold">{s.available_beds}/{s.total_beds}</td>
                          <td className="py-1 pr-2 font-semibold">{s.icu_available}/{s.icu_total}</td>
                          <td className="py-1 font-semibold">{s.er_available}/{s.er_capacity}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
