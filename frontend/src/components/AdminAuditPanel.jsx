import React, { useCallback, useEffect, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Loader2,
  Lock,
  Search,
  ShieldAlert,
  XCircle,
} from 'lucide-react';
import { api } from '../lib/api';

const PAGE_SIZE = 20;

const OUTCOME_STYLES = {
  success: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  failure: 'bg-red-50 text-red-800 border-red-200',
  forbidden: 'bg-amber-50 text-amber-800 border-amber-200',
  conflict: 'bg-slate-100 text-slate-700 border-slate-300',
};

function formatTime(iso) {
  if (!iso) return '—';
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

export default function AdminAuditPanel() {
  const [filters, setFilters] = useState({ q: '', action: '', outcome: '', actor: '', date_from: '', date_to: '' });
  const [offset, setOffset] = useState(0);
  const [events, setEvents] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [expandedId, setExpandedId] = useState(null);

  const load = useCallback(async (nextOffset = 0, nextFilters = filters) => {
    setLoading(true);
    setError('');
    try {
      const res = await api.auditLogs({
        limit: PAGE_SIZE,
        offset: nextOffset,
        q: nextFilters.q,
        action: nextFilters.action,
        outcome: nextFilters.outcome,
        actor: nextFilters.actor,
        date_from: nextFilters.date_from,
        date_to: nextFilters.date_to,
      });
      setEvents(res.events || []);
      setTotal(typeof res.total === 'number' ? res.total : (res.events || []).length);
      setOffset(nextOffset);
    } catch (err) {
      setError(err.message || 'Unable to load sanitized audit logs.');
    } finally {
      setLoading(false);
    }
  }, [filters]);

  useEffect(() => {
    load(0, filters);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSearch = (e) => {
    e.preventDefault();
    load(0, filters);
  };

  const handleReset = () => {
    const empty = { q: '', action: '', outcome: '', actor: '', date_from: '', date_to: '' };
    setFilters(empty);
    load(0, empty);
  };

  const canPrev = offset > 0;
  const canNext = offset + PAGE_SIZE < total;

  return (
    <div className="card mt-6 overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-6 py-4">
        <div>
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-navy-800" aria-hidden="true" />
            <h2 className="text-base font-bold text-navy-800">Sanitized Security Audit Log</h2>
            <span className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-slate-100 px-2 py-0.5 text-[10px] font-bold text-slate-700">
              <Lock className="h-2.5 w-2.5" aria-hidden="true" /> Read-Only / Append-Only
            </span>
          </div>
          <p className="mt-0.5 text-xs text-slate-500">
            Showing {events.length} of {total} sanitized event{total === 1 ? '' : 's'}. No medical content, passwords, or tokens are logged.
          </p>
        </div>
      </div>

      <form onSubmit={handleSearch} className="grid gap-2.5 border-b border-slate-100 bg-slate-50/70 px-6 py-3.5 sm:grid-cols-2 lg:grid-cols-6">
        <div className="relative lg:col-span-2">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
          <input
            type="search"
            aria-label="Search audit events"
            placeholder="Search event, action, resource…"
            value={filters.q}
            onChange={(e) => setFilters((f) => ({ ...f, q: e.target.value }))}
            className="w-full rounded-lg border border-slate-200 bg-white py-1.5 pl-8 pr-3 text-xs text-navy-800 outline-none focus:border-tealcare focus:ring-2 focus:ring-tealcare/20"
          />
        </div>
        <select
          aria-label="Filter by outcome"
          value={filters.outcome}
          onChange={(e) => setFilters((f) => ({ ...f, outcome: e.target.value }))}
          className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-navy-800 outline-none focus:border-tealcare"
        >
          <option value="">All outcomes</option>
          <option value="success">Success</option>
          <option value="failure">Failure</option>
          <option value="forbidden">Forbidden</option>
          <option value="conflict">Conflict</option>
        </select>
        <input
          type="text"
          aria-label="Filter by action"
          placeholder="Action (e.g. login)"
          value={filters.action}
          onChange={(e) => setFilters((f) => ({ ...f, action: e.target.value }))}
          className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-navy-800 outline-none focus:border-tealcare"
        />
        <input
          type="text"
          aria-label="Filter by actor"
          placeholder="Actor / role"
          value={filters.actor}
          onChange={(e) => setFilters((f) => ({ ...f, actor: e.target.value }))}
          className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-navy-800 outline-none focus:border-tealcare"
        />
        <div className="flex gap-1.5">
          <button type="submit" disabled={loading} className="btn-primary flex-1 justify-center py-1.5 text-xs">
            Filter
          </button>
          <button type="button" onClick={handleReset} disabled={loading} className="btn-secondary py-1.5 text-xs">
            Clear
          </button>
        </div>
        <div className="flex items-center gap-2 sm:col-span-2 lg:col-span-6">
          <label className="text-[11px] font-medium text-slate-600">
            From{' '}
            <input
              type="date"
              value={filters.date_from}
              onChange={(e) => setFilters((f) => ({ ...f, date_from: e.target.value }))}
              className="ml-1 rounded-md border border-slate-200 bg-white px-2 py-1 text-[11px]"
            />
          </label>
          <label className="text-[11px] font-medium text-slate-600">
            To{' '}
            <input
              type="date"
              value={filters.date_to}
              onChange={(e) => setFilters((f) => ({ ...f, date_to: e.target.value }))}
              className="ml-1 rounded-md border border-slate-200 bg-white px-2 py-1 text-[11px]"
            />
          </label>
        </div>
      </form>

      {error && (
        <div role="alert" className="m-4 flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800">
          <XCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="flex items-center justify-center gap-2 px-6 py-10 text-xs text-slate-500">
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> Loading audit events…
        </div>
      ) : events.length === 0 ? (
        <div className="px-6 py-10 text-center text-xs text-slate-500">
          No audit events match the selected filters.
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-[11px] font-bold uppercase text-slate-500">
              <tr>
                <th className="px-5 py-3">Timestamp</th>
                <th className="px-5 py-3">Event / Action</th>
                <th className="px-5 py-3">Outcome</th>
                <th className="px-5 py-3">Actor</th>
                <th className="px-5 py-3">Resource</th>
                <th className="px-5 py-3">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {events.map((ev) => {
                const isOpen = expandedId === ev.event_id;
                const style = OUTCOME_STYLES[ev.outcome] || 'bg-slate-50 text-slate-700 border-slate-200';
                return (
                  <React.Fragment key={ev.event_id}>
                    <tr className="hover:bg-slate-50">
                      <td className="whitespace-nowrap px-5 py-2.5 text-[11px] text-slate-600">{formatTime(ev.timestamp)}</td>
                      <td className="px-5 py-2.5">
                        <span className="font-semibold text-navy-800">{ev.event_type}</span>
                        <span className="text-slate-400"> / </span>
                        <span className="font-mono text-[11px] text-slate-700">{ev.action}</span>
                      </td>
                      <td className="px-5 py-2.5">
                        <span className={`inline-block rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase ${style}`}>
                          {ev.outcome}
                        </span>
                      </td>
                      <td className="px-5 py-2.5 text-[11px] text-slate-600">
                        <div className="font-semibold text-navy-800">{ev.actor_role}</div>
                        <div className="font-mono text-[10px] text-slate-500">{ev.actor_id}</div>
                      </td>
                      <td className="px-5 py-2.5 font-mono text-[11px] text-slate-600">
                        {ev.resource_type ? `${ev.resource_type}${ev.resource_id ? `:${ev.resource_id}` : ''}` : '—'}
                      </td>
                      <td className="px-5 py-2.5">
                        <button
                          type="button"
                          onClick={() => setExpandedId(isOpen ? null : ev.event_id)}
                          className="text-[11px] font-semibold text-tealcare hover:underline"
                        >
                          {isOpen ? 'Hide' : 'Metadata'}
                        </button>
                      </td>
                    </tr>
                    {isOpen && (
                      <tr className="bg-slate-50/80">
                        <td colSpan={6} className="px-5 py-3">
                          <pre className="overflow-x-auto rounded-lg border border-slate-200 bg-white p-3 text-[11px] text-slate-700">
                            {JSON.stringify({ event_id: ev.event_id, ip_address: ev.ip_address, metadata: ev.metadata }, null, 2)}
                          </pre>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <div className="flex items-center justify-between border-t border-slate-100 px-6 py-3 text-xs text-slate-600">
        <span>
          Page {Math.floor(offset / PAGE_SIZE) + 1} of {Math.max(1, Math.ceil(total / PAGE_SIZE))}
        </span>
        <div className="flex gap-2">
          <button
            type="button"
            disabled={!canPrev || loading}
            onClick={() => load(Math.max(0, offset - PAGE_SIZE))}
            className="btn-secondary py-1 text-xs disabled:opacity-40"
          >
            <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" /> Prev
          </button>
          <button
            type="button"
            disabled={!canNext || loading}
            onClick={() => load(offset + PAGE_SIZE)}
            className="btn-secondary py-1 text-xs disabled:opacity-40"
          >
            Next <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        </div>
      </div>
    </div>
  );
}
