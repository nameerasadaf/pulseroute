import React, { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, FileText, Share2 } from 'lucide-react';
import { api } from '../lib/api';
import { useApp } from '../context/AppContext';
import { SimulatedBadge } from './StatusBadge';

export default function ProviderServicesPanel({ hospitalId }) {
  const { currentUser, showToast } = useApp();
  const [packets, setPackets] = useState([]);
  const [bloodReqs, setBloodReqs] = useState([]);
  const [preauths, setPreauths] = useState([]);
  const [dischargeForm, setDischargeForm] = useState({ patient_id: '', instructions: '' });

  const load = useCallback(async () => {
    try {
      const [pktRes, bldRes, praRes] = await Promise.all([
        api.careListBridgePackets(),
        api.svcListBloodRequests(),
        api.affordListPreauth(),
      ]);
      setPackets(pktRes.packets || []);
      setBloodReqs(bldRes.requests || []);
      setPreauths(praRes.preauth_requests || []);
    } catch {}
  }, []);

  useEffect(() => { load(); }, [load]);

  if (!currentUser || !['hospital_admin', 'doctor', 'platform_admin'].includes(currentUser.role)) {
    return null;
  }

  return (
    <section className="card mt-6 p-6 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="flex items-center gap-2 text-base font-bold text-navy-800">
              <Share2 className="h-4 w-4 text-tealcare" aria-hidden="true" />
              PULSE BRIDGE, Discharge &amp; Provider Service Queues
            </h2>
            <SimulatedBadge label="Simulated" />
          </div>
          <p className="text-xs text-slate-500">Hospital-scoped operational queues for handover packets, blood requests, and insurance inquiries.</p>
        </div>
      </div>

      <div className="grid gap-5 lg:grid-cols-3 text-xs">
        <div className="space-y-2">
          <h3 className="font-bold uppercase text-slate-500">ER Handover Packets ({packets.length})</h3>
          {packets.length === 0 ? <p className="text-slate-500">No handover packets queued.</p> : packets.map((p) => (
            <div key={p.id} className="rounded-xl border bg-slate-50 p-3 space-y-1.5">
              <div className="font-bold text-navy-800">{p.id} ({p.emergency_request_id})</div>
              <div className="text-[11px] text-slate-600">{p.status}</div>
              {!p.acknowledged_at && (
                <button
                  type="button"
                  onClick={() => api.careAckBridgePacket(p.id).then(() => { showToast('Handover Acknowledged (Sim)', '', 'success'); load(); })}
                  className="btn-teal px-2.5 py-1 text-[11px]"
                >
                  <CheckCircle2 className="h-3 w-3" aria-hidden="true" /> Acknowledge
                </button>
              )}
            </div>
          ))}
        </div>

        <div className="space-y-2">
          <h3 className="font-bold uppercase text-slate-500">Blood Requests ({bloodReqs.length})</h3>
          {bloodReqs.length === 0 ? <p className="text-slate-500">No blood requests pending.</p> : bloodReqs.map((r) => (
            <div key={r.id} className="rounded-xl border bg-slate-50 p-3 space-y-1.5">
              <div className="font-bold text-navy-800">{r.id} — {r.blood_group} {r.component_type} ({r.units_needed})</div>
              <div className="text-[11px] text-slate-600">{r.status}</div>
              {r.status === 'provider_confirmation_pending' && (
                <div className="flex gap-1.5">
                  <button
                    type="button"
                    onClick={() => api.svcUpdateBloodRequest(r.id, { status: 'confirmed_demo', response_note: 'Demo confirmation only' }).then(load)}
                    className="btn-teal px-2 py-1 text-[10px]"
                  >
                    Confirm (Demo)
                  </button>
                  <button
                    type="button"
                    onClick={() => api.svcUpdateBloodRequest(r.id, { status: 'unavailable', response_note: 'Not available in demo stock' }).then(load)}
                    className="btn-secondary px-2 py-1 text-[10px]"
                  >
                    Unavailable
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>

        <div className="space-y-2">
          <h3 className="font-bold uppercase text-slate-500">Preauth Inquiries ({preauths.length})</h3>
          {preauths.length === 0 ? <p className="text-slate-500">No preauth inquiries for {hospitalId}.</p> : preauths.map((pr) => (
            <div key={pr.id} className="rounded-xl border bg-slate-50 p-3 space-y-1.5">
              <div className="font-bold text-navy-800">{pr.id} — ₹{pr.requested_amount_inr}</div>
              <div className="text-[11px] text-slate-600">{pr.payer_name} · {pr.status}</div>
              {pr.status === 'submitted' && (
                <button
                  type="button"
                  onClick={() => api.affordUpdatePreauth(pr.id, { status: 'approved_demo', note: 'Simulated demo approval' }).then(load)}
                  className="btn-secondary px-2 py-1 text-[10px]"
                >
                  Mark Approved (Demo)
                </button>
              )}
            </div>
          ))}
        </div>
      </div>

      <form
        onSubmit={async (e) => {
          e.preventDefault();
          try {
            await api.svcCreateDischargePlan(dischargeForm);
            setDischargeForm({ patient_id: '', instructions: '' });
            showToast('Discharge Plan Published', 'Visible in patient Recovery Hub.', 'success');
          } catch {}
        }}
        className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs space-y-2"
      >
        <h3 className="flex items-center gap-1.5 font-bold text-navy-800">
          <FileText className="h-3.5 w-3.5 text-medical" aria-hidden="true" /> Publish Discharge Recovery Plan (Simulated)
        </h3>
        <div className="grid gap-2 md:grid-cols-3">
          <input required className="input-field py-1.5 text-xs" placeholder="Patient ID *" value={dischargeForm.patient_id} onChange={(e) => setDischargeForm({ ...dischargeForm, patient_id: e.target.value })} />
          <input required className="input-field md:col-span-2 py-1.5 text-xs" placeholder="Clinician recovery instructions *" value={dischargeForm.instructions} onChange={(e) => setDischargeForm({ ...dischargeForm, instructions: e.target.value })} />
        </div>
        <button type="submit" className="btn-primary px-4 py-1.5 text-xs">Publish Discharge Plan</button>
      </form>
    </section>
  );
}
