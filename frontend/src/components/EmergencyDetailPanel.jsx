import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  Ambulance,
  Building2,
  Clock,
  MessageSquare,
  Navigation,
  PhoneCall,
  RefreshCw,
  ShieldAlert,
  XCircle,
} from 'lucide-react';
import { api } from '../lib/api';
import { AcceptanceBadge, SimulatedBadge } from './StatusBadge';

const CANCELLABLE_STATES = new Set([
  'Request submitted',
  'Awaiting ambulance confirmation',
  'Ambulance assigned',
  'Ambulance on the way',
  'Arrived at pickup',
]);

function readinessBadgeClass(state) {
  if (state === 'available') return 'border-domain-hospital-border bg-domain-hospital-soft text-domain-hospital-text';
  if (state === 'limited') return 'border-domain-route-border bg-domain-route-soft text-domain-route-text';
  if (state === 'at_capacity') return 'border-domain-emergency-border bg-domain-emergency-soft text-domain-emergency-text';
  return 'border-slate-300 bg-slate-100 text-slate-700';
}

export default function EmergencyDetailPanel({ requestId, onUpdated }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [cancelling, setCancelling] = useState(false);

  const load = useCallback(async () => {
    if (!requestId) return;
    setLoading(true);
    setError('');
    try {
      const res = await api.coordRequestDetail(requestId);
      setData(res);
    } catch (err) {
      setError(err.message || 'Unable to load tracking details.');
    } finally {
      setLoading(false);
    }
  }, [requestId]);

  useEffect(() => {
    load();
  }, [load]);

  const handleCancelDispatch = async (ambId) => {
    setCancelling(true);
    setError('');
    try {
      await api.coordTransitionDispatch(ambId, {
        status: 'Cancelled',
        note: 'Cancelled by patient from tracking detail view (Simulated).',
      });
      await load();
      if (onUpdated) onUpdated();
    } catch (err) {
      setError(err.message || 'Unable to cancel simulated dispatch.');
    } finally {
      setCancelling(false);
    }
  };

  if (loading) {
    return (
      <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600">
        Loading 5-dimension tracking detail for <span className="font-mono font-semibold">{requestId}</span>…
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-xl border border-domain-emergency-border bg-domain-emergency-soft p-4 text-xs text-domain-emergency-text">
        <div className="flex items-center justify-between gap-2">
          <span>{error}</span>
          <button type="button" onClick={load} className="btn-secondary px-2.5 py-1 text-[11px]">
            Retry
          </button>
        </div>
      </div>
    );
  }

  if (!data) return null;

  const {
    status_dimensions: dims = {},
    hospital,
    hospital_readiness: readiness,
    dispatch,
    route_estimate: route,
    clarifications = [],
    alternatives = [],
  } = data;

  const dimRows = [
    { key: 'emergency_request', label: '1. Emergency Request', value: dims.emergency_request || 'Unknown' },
    { key: 'hospital_acceptance', label: '2. Hospital Acceptance', value: dims.hospital_acceptance || 'Pending' },
    { key: 'ambulance_dispatch', label: '3. Ambulance Dispatch', value: dims.ambulance_dispatch || 'Not Assigned' },
    { key: 'transport_progress', label: '4. Transport Progress', value: dims.transport_progress || 'Not Started' },
    { key: 'handover', label: '5. Handover', value: dims.handover || 'Pending' },
  ];

  const canCancel = dispatch && CANCELLABLE_STATES.has(dispatch.status);

  return (
    <div className="space-y-4 rounded-xl border border-domain-emergency-border bg-white p-4 text-xs shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-mono text-xs font-bold text-domain-emergency-text">{requestId}</span>
          <SimulatedBadge label="Simulated" />
          <span className="badge border border-domain-route-border bg-domain-route-soft text-domain-route-text">
            <ShieldAlert className="h-3 w-3 shrink-0" aria-hidden="true" /> LIVE TRACKING NOT CONNECTED
          </span>
        </div>
        <div className="flex items-center gap-2">
          <a href="tel:112" className="badge border border-domain-emergency-border bg-domain-emergency-soft text-domain-emergency-text hover:underline">
            <PhoneCall className="h-3 w-3 shrink-0" aria-hidden="true" /> Call 112 for real emergency
          </a>
          <button
            type="button"
            onClick={load}
            className="btn-secondary px-2.5 py-1 text-[11px]"
            aria-label={`Refresh tracking details for ${requestId}`}
          >
            <RefreshCw className="h-3 w-3" aria-hidden="true" /> Refresh
          </button>
        </div>
      </div>

      {/* 5 Separate Status Dimensions */}
      <div>
        <h4 className="text-[11px] font-bold uppercase tracking-wide text-slate-500">
          5-Dimension Coordination Status (Never Collapsed)
        </h4>
        <div className="mt-2 grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
          {dimRows.map((row) => (
            <div key={row.key} className="rounded-lg border border-slate-200 bg-slate-50/70 p-2.5">
              <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">{row.label}</div>
              <div className="mt-1.5">
                <AcceptanceBadge status={row.value} className="text-[10px]" />
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Hospital Readiness + Route Estimate */}
      <div className="grid gap-3 md:grid-cols-2">
        <div className="rounded-lg border border-domain-hospital-border bg-domain-hospital-soft/30 p-3">
          <div className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5 font-bold text-navy-800">
              <Building2 className="h-3.5 w-3.5 text-domain-hospital-text" aria-hidden="true" />
              {hospital?.name || 'No hospital selected'}
            </span>
            {readiness && (
              <span className={`badge border text-[10px] ${readinessBadgeClass(readiness.state)}`}>
                {readiness.label}
              </span>
            )}
          </div>
          {readiness && (
            <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px] text-slate-600">
              <span>
                <Clock className="mr-0.5 inline h-3 w-3" aria-hidden="true" />
                {readiness.age_mins !== null ? `Updated ${readiness.age_mins}m ago` : 'Freshness unknown'}
              </span>
              {readiness.is_stale && (
                <span className="badge border border-domain-route-border bg-domain-route-soft text-[10px] text-domain-route-text">
                  Stale Data
                </span>
              )}
            </div>
          )}
        </div>

        <div className="rounded-lg border border-domain-route-border bg-domain-route-soft/40 p-3">
          <div className="flex items-center gap-1.5 font-bold text-domain-route-text">
            <Navigation className="h-3.5 w-3.5" aria-hidden="true" /> Route Estimate
          </div>
          {route ? (
            <div className="mt-1 text-[11px] text-slate-700">
              <strong>{route.distance_km} km</strong> · approx. <strong>{route.duration_mins} min</strong>
              <div className="mt-0.5 text-[10px] font-medium text-domain-route-text">
                {route.disclaimer}
              </div>
            </div>
          ) : (
            <p className="mt-1 text-[11px] text-slate-600">Route estimate unavailable (coordinates missing).</p>
          )}
        </div>
      </div>

      {/* Clarifications */}
      {clarifications.length > 0 && (
        <div className="rounded-lg border border-domain-route-border bg-amber-50/60 p-3">
          <h4 className="flex items-center gap-1.5 text-[11px] font-bold uppercase text-domain-route-text">
            <MessageSquare className="h-3.5 w-3.5" aria-hidden="true" /> Hospital Clarification Requests ({clarifications.length})
          </h4>
          <ul className="mt-2 space-y-1.5">
            {clarifications.map((c) => (
              <li key={c.id} className="rounded border border-amber-200 bg-white px-3 py-2 text-[11px]">
                <div className="font-semibold text-navy-800">{c.message}</div>
                <div className="mt-0.5 text-[10px] text-slate-500">
                  From <span className="capitalize">{c.by_role?.replace('_', ' ')}</span> · {new Date(c.at).toLocaleString()}
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Alternative Hospitals (when rejected or at capacity) */}
      {alternatives.length > 0 && (
        <div className="rounded-lg border border-domain-emergency-border bg-domain-emergency-soft/40 p-3">
          <h4 className="flex items-center gap-1.5 text-[11px] font-bold uppercase text-domain-emergency-text">
            <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" /> Suggested Alternative Hospitals (NOT Auto-Admitted)
          </h4>
          <div className="mt-2 grid gap-2 sm:grid-cols-3">
            {alternatives.map((alt) => (
              <div key={alt.hospital.id} className="flex flex-col justify-between rounded-lg border border-slate-200 bg-white p-2.5">
                <div>
                  <div className="font-bold text-navy-800">{alt.hospital.name}</div>
                  <div className="text-[10px] text-slate-600">
                    {alt.hospital.district} · ~{alt.estimated_distance_km} km est.
                  </div>
                  <span className={`badge mt-1.5 border text-[10px] ${readinessBadgeClass(alt.readiness.state)}`}>
                    {alt.readiness.label}
                  </span>
                </div>
                <Link
                  to={`/hospitals/${alt.hospital.id}`}
                  className="mt-2 inline-block text-[11px] font-semibold text-domain-hospital-text hover:underline"
                >
                  View Hospital →
                </Link>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Simulated Dispatch Timeline & Cancel Action */}
      <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h4 className="flex items-center gap-1.5 text-[11px] font-bold uppercase text-slate-700">
            <Ambulance className="h-3.5 w-3.5 text-domain-route-text" aria-hidden="true" />
            Dispatch Timeline {dispatch ? `(${dispatch.id})` : ''}
          </h4>
          {canCancel && (
            <button
              type="button"
              disabled={cancelling}
              onClick={() => handleCancelDispatch(dispatch.id)}
              className="btn-secondary border-red-200 px-3 py-1 text-[11px] text-emergency hover:bg-red-50 disabled:opacity-50"
            >
              <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
              {cancelling ? 'Cancelling…' : 'Cancel Simulated Dispatch'}
            </button>
          )}
        </div>

        {dispatch ? (
          <div className="mt-2 space-y-1.5">
            <div className="text-[11px] text-slate-600">
              Unit: <strong>{dispatch.unit_code || dispatch.vehicle_type}</strong> · Est. ETA: <strong>{dispatch.eta_mins} min</strong> (Simulated — not live GPS)
            </div>
            <ol className="mt-2 space-y-1.5 border-l-2 border-domain-route-border pl-3">
              {(dispatch.status_history || []).map((ev, idx) => (
                <li key={`${ev.status}-${idx}`} className="text-[11px]">
                  <span className="font-bold text-navy-800">{ev.status}</span>
                  {ev.at && <span className="ml-2 text-[10px] text-slate-500">{new Date(ev.at).toLocaleString()}</span>}
                  {ev.note && <div className="text-[10px] text-slate-600">{ev.note}</div>}
                </li>
              ))}
            </ol>
          </div>
        ) : (
          <p className="mt-1.5 text-[11px] text-slate-500">
            No ambulance unit has been assigned to this request yet.
          </p>
        )}
      </div>
    </div>
  );
}
