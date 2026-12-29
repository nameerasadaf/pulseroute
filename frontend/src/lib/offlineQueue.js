// Local Offline Queue helper (Batch 06 + Offline-First Emergency Mode).
// HONEST STATUS RULE: Queued offline entries MUST NEVER be displayed as dispatched or hospital-confirmed.
// PRIVACY RULE: Never store private medical records, lab reports, prescriptions, or auth tokens here.
const QUEUE_KEY = 'pulseroute_offline_queue_v1';
const DEVICE_KEY = 'pulseroute_device_id_v1';

function getDeviceId() {
  try {
    let id = localStorage.getItem(DEVICE_KEY);
    if (!id) {
      id = `dev-${Math.random().toString(36).slice(2, 10)}`;
      localStorage.setItem(DEVICE_KEY, id);
    }
    return id;
  } catch {
    return 'dev-unknown';
  }
}

export function loadOfflineQueue() {
  try {
    const parsed = JSON.parse(localStorage.getItem(QUEUE_KEY) || '[]');
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function saveOfflineQueue(items) {
  try {
    localStorage.setItem(QUEUE_KEY, JSON.stringify(items.slice(0, 50)));
  } catch {}
}

function sanitizeDraftDetails(details) {
  if (!details || typeof details !== 'object') return null;
  const allowed = [
    'patient_name',
    'age',
    'contact_number',
    'location_label',
    'category',
    'description',
    'transport_mode',
    'emergency_contact',
    'allergies',
    'selected_hospital_name',
  ];
  const clean = {};
  for (const key of allowed) {
    if (details[key] !== undefined && details[key] !== null && String(details[key]).trim() !== '') {
      clean[key] = String(details[key]).trim().slice(0, 240);
    }
  }
  return Object.keys(clean).length > 0 ? clean : null;
}

export function enqueueOfflineItem({ entity_type, summary, details = null }) {
  const safeDetails = sanitizeDraftDetails(details);
  const item = {
    idempotency_key: `off-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    client_device_id: getDeviceId(),
    entity_type: entity_type || 'note',
    summary: String(summary || '').slice(0, 200),
    ...(safeDetails ? { details: safeDetails } : {}),
    sync_status: 'queued_offline',
    dispatched: false,
    created_at: new Date().toISOString(),
    note: 'Saved offline locally — UNSENT. NOT dispatched or hospital-confirmed.',
  };
  const next = [item, ...loadOfflineQueue()];
  saveOfflineQueue(next);
  return item;
}

export function removeOfflineItem(idempotencyKey) {
  const next = loadOfflineQueue().filter((x) => x.idempotency_key !== idempotencyKey);
  saveOfflineQueue(next);
  return next;
}

export async function flushOfflineQueue(syncFn) {
  const queue = loadOfflineQueue();
  const updated = [];
  for (const item of queue) {
    if (item.sync_status === 'sent' || item.sync_status === 'synced_ledger_not_dispatched') {
      updated.push(item);
      continue;
    }
    try {
      const res = await syncFn({
        client_device_id: item.client_device_id,
        idempotency_key: item.idempotency_key,
        entity_type: item.entity_type,
        summary: item.summary,
      });
      updated.push({
        ...item,
        sync_status: res?.event?.sync_status || 'sent',
        dispatched: false,
        note:
          res?.event?.note ||
          'Synced to server draft ledger ONLY — NOT dispatched or hospital-confirmed.',
      });
    } catch {
      updated.push({
        ...item,
        sync_status: 'queued_offline',
        dispatched: false,
        note: 'Still offline or unreachable — UNSENT. Call 112 for emergencies.',
      });
    }
  }
  saveOfflineQueue(updated);
  return updated;
}
