const API_BASE = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '');

async function request(path, options = {}) {
  const url = `${API_BASE}${path}`;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 25000);
  try {
    let res;
    try {
      res = await fetch(url, {
        ...options,
        credentials: 'include', // Send/receive HttpOnly session cookie (never stored in JS!)
        signal: controller.signal,
        headers: {
          'Content-Type': 'application/json',
          ...(options.headers || {}),
        },
      });
    } catch (networkErr) {
      const msg =
        networkErr?.name === 'AbortError'
          ? 'Request timed out. Confirm the FastAPI backend is running on port 8000 and try again.'
          : 'Unable to reach the PULSEROUTE backend server. Confirm the FastAPI backend is running on port 8000 and try again.';
      const err = new Error(msg);
      err.status = 0;
      throw err;
    }
    if (!res.ok) {
      let detail = '';
      try {
        const data = await res.json();
        if (typeof data.detail === 'string') {
          detail = data.detail;
        } else if (Array.isArray(data.detail) && data.detail[0]?.msg) {
          detail = data.detail[0].msg;
        }
      } catch {}
      if (!detail) {
        if ([500, 502, 503, 504].includes(res.status)) {
          detail =
            'Backend service is unavailable (could not reach FastAPI on port 8000). Please start the backend server and try again.';
        } else if (res.status === 403) {
          detail = 'Request blocked by security policy (origin or permission check).';
        } else if (res.status === 429) {
          detail = 'Too many attempts. Please wait a moment and try again.';
        } else {
          detail = `Request failed (HTTP ${res.status}).`;
        }
      }
      const err = new Error(detail);
      err.status = res.status;
      throw err;
    }
    return await res.json();
  } finally {
    clearTimeout(timeout);
  }
}

export const api = {
  health: () => request('/api/health'),
  catalog: () => request('/api/catalog'),
  bootstrap: () => request('/api/bootstrap'),
  register: (payload) => request('/api/auth/register', { method: 'POST', body: JSON.stringify(payload) }),
  login: (payload) => request('/api/auth/login', { method: 'POST', body: JSON.stringify(payload) }),
  logout: () => request('/api/auth/logout', { method: 'POST' }),
  me: () => request('/api/auth/me'),
  updateProfile: (payload) => request('/api/auth/me', { method: 'PATCH', body: JSON.stringify(payload) }),
  matchHospitals: (payload) => request('/api/match', { method: 'POST', body: JSON.stringify(payload) }),
  updateHospital: (id, payload) => request(`/api/hospitals/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  createEmergencyRequest: (payload) => request('/api/emergency-requests', { method: 'POST', body: JSON.stringify(payload) }),
  decideEmergencyRequest: (id, payload) => request(`/api/emergency-requests/${id}/decision`, { method: 'POST', body: JSON.stringify(payload) }),
  createAmbulance: (payload) => request('/api/ambulances', { method: 'POST', body: JSON.stringify(payload) }),
  updateAmbulanceStatus: (id, payload) => request(`/api/ambulances/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  createConsultation: (payload) => request('/api/consultations', { method: 'POST', body: JSON.stringify(payload) }),
  toggleSavedHospital: (hospital_id) => request('/api/saved-hospitals/toggle', { method: 'POST', body: JSON.stringify({ hospital_id }) }),
  markNotificationsRead: () => request('/api/notifications/mark-read', { method: 'POST' }),
  changePassword: (payload) => request('/api/auth/change-password', { method: 'POST', body: JSON.stringify(payload) }),
  listConsents: () => request('/api/consents'),
  recordConsent: (payload) => request('/api/consents', { method: 'POST', body: JSON.stringify(payload) }),
  withdrawConsent: (id) => request(`/api/consents/${id}/withdraw`, { method: 'POST' }),
  auditLogs: (params = {}) => {
    const opts = typeof params === 'number' ? { limit: params } : params;
    const qs = new URLSearchParams();
    Object.entries(opts).forEach(([k, v]) => {
      if (v !== undefined && v !== null && String(v).trim() !== '') qs.set(k, String(v).trim());
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request(`/api/audit-logs${suffix}`);
  },
  askAssistant: (payload) => request('/api/assistant', { method: 'POST', body: JSON.stringify(payload) }),
  resetDemo: () => request('/api/demo/reset', { method: 'POST' }),
  // Plan & Book (non-emergency scheduled ambulance & doctor appointments)
  planBookAmbulanceOptions: () => request('/api/plan-book/ambulance/operators'),
  planBookAmbulanceEstimate: (payload) => request('/api/plan-book/ambulance/estimate', { method: 'POST', body: JSON.stringify(payload) }),
  planBookCreateAmbulance: (payload) => request('/api/plan-book/ambulance/bookings', { method: 'POST', body: JSON.stringify(payload) }),
  planBookCancelAmbulance: (id, payload = {}) => request(`/api/plan-book/ambulance/bookings/${id}/cancel`, { method: 'POST', body: JSON.stringify(payload) }),
  planBookRescheduleAmbulance: (id, payload) => request(`/api/plan-book/ambulance/bookings/${id}/reschedule`, { method: 'POST', body: JSON.stringify(payload) }),
  planBookSearchDoctors: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && String(v).trim() !== '' && v !== false) qs.set(k, String(v).trim());
    });
    return request(`/api/plan-book/doctors${qs.toString() ? `?${qs}` : ''}`);
  },
  planBookDoctorSlots: (doctorId, date, mode = 'in_person') =>
    request(`/api/plan-book/doctors/${doctorId}/slots?date=${encodeURIComponent(date)}&mode=${encodeURIComponent(mode)}`),
  planBookCreateAppointment: (payload) => request('/api/plan-book/appointments', { method: 'POST', body: JSON.stringify(payload) }),
  planBookCancelAppointment: (id, payload = {}) => request(`/api/plan-book/appointments/${id}/cancel`, { method: 'POST', body: JSON.stringify(payload) }),
  planBookRescheduleAppointment: (id, payload) => request(`/api/plan-book/appointments/${id}/reschedule`, { method: 'POST', body: JSON.stringify(payload) }),
  planBookUpdateAppointmentStatus: (id, payload) => request(`/api/plan-book/appointments/${id}/status`, { method: 'PATCH', body: JSON.stringify(payload) }),
  planBookUpdateAvailability: (payload) => request('/api/plan-book/doctor-availability', { method: 'POST', body: JSON.stringify(payload) }),
  planBookMyBookings: () => request('/api/plan-book/my-bookings'),
  // Batch 03: Coordination, Readiness, Ambulance Ops & Control Centre
  coordHospitalReadiness: (id) => request(`/api/coord/hospitals/${id}/readiness`),
  coordCapacityHistory: (id) => request(`/api/coord/hospitals/${id}/capacity-history`),
  coordUpdateReadiness: (id, payload) => request(`/api/coord/hospitals/${id}/readiness`, { method: 'POST', body: JSON.stringify(payload) }),
  coordAmbulanceUnits: () => request('/api/coord/ambulance-units'),
  coordAssignUnit: (unitId, payload) => request(`/api/coord/ambulance-units/${unitId}/assign`, { method: 'POST', body: JSON.stringify(payload) }),
  coordTransitionDispatch: (ambId, payload) => request(`/api/coord/dispatches/${ambId}/transition`, { method: 'POST', body: JSON.stringify(payload) }),
  coordSimulateGps: (ambId, payload = { step: 0.18 }) => request(`/api/coord/dispatches/${ambId}/simulate-gps`, { method: 'POST', body: JSON.stringify(payload) }),
  coordRequestDetail: (reqId) => request(`/api/coord/emergency-requests/${reqId}/detail`),
  coordRequestClarify: (reqId, message) => request(`/api/coord/emergency-requests/${reqId}/clarify`, { method: 'POST', body: JSON.stringify({ message }) }),
  coordControlCentre: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && String(v).trim() !== '') qs.set(k, String(v).trim());
    });
    return request(`/api/coord/control-centre${qs.toString() ? `?${qs}` : ''}`);
  },
  // Batch 04: Family Circle, Medical Records, PULSE PASS & PULSE BRIDGE
  familyDashboard: () => request('/api/family/dashboard'),
  familyCreateCircle: () => request('/api/family/circles', { method: 'POST' }),
  familyInvite: (payload) => request('/api/family/invitations', { method: 'POST', body: JSON.stringify(payload) }),
  familyRespondInvite: (id, decision) => request(`/api/family/invitations/${id}/respond`, { method: 'POST', body: JSON.stringify({ decision }) }),
  familyUpdatePermissions: (memId, updates) => request(`/api/family/members/${memId}/permissions`, { method: 'PATCH', body: JSON.stringify({ updates }) }),
  familyRemoveMember: (memId) => request(`/api/family/members/${memId}`, { method: 'DELETE' }),
  familyLeaveCircle: (circleId) => request(`/api/family/circles/${circleId}/leave`, { method: 'POST' }),
  careListDocuments: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && String(v).trim() !== '') qs.set(k, String(v));
    });
    return request(`/api/care/documents${qs.toString() ? `?${qs}` : ''}`);
  },
  careCreateDocumentMeta: (payload) => request('/api/care/documents', { method: 'POST', body: JSON.stringify(payload) }),
  careUploadDocument: (payload) => request('/api/care/documents/upload', { method: 'POST', body: JSON.stringify(payload) }),
  careDocumentDownloadUrl: (docId) => `${API_BASE}/api/care/documents/${docId}/download`,
  carePatchDocument: (docId, payload) => request(`/api/care/documents/${docId}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  careGetHealthProfile: () => request('/api/care/health-profile'),
  careUpdateHealthProfile: (payload) => request('/api/care/health-profile', { method: 'PATCH', body: JSON.stringify(payload) }),
  careConsultations: () => request('/api/care/consultations'),
  careListPasses: () => request('/api/care/pulse-pass'),
  careCreatePass: (payload) => request('/api/care/pulse-pass', { method: 'POST', body: JSON.stringify(payload) }),
  careRevokePass: (id) => request(`/api/care/pulse-pass/${id}/revoke`, { method: 'POST' }),
  careResolvePass: (token) => request('/api/care/pulse-pass/resolve', { method: 'POST', body: JSON.stringify({ token }) }),
  careGetPublicPass: (token) =>
    request(`/api/care/pulse-pass/public/${encodeURIComponent(token)}`, { credentials: 'omit' }),
  careListBridgePackets: () => request('/api/care/bridge/packets'),
  careCreateBridgePacket: (payload) => request('/api/care/bridge/packets', { method: 'POST', body: JSON.stringify(payload) }),
  careAckBridgePacket: (id, note = '') => request(`/api/care/bridge/packets/${id}/acknowledge`, { method: 'POST', body: JSON.stringify({ note }) }),
  // Batch 05: Prescriptions, Meds, Recovery, Pharmacy, Labs, Blood & Affordability
  svcListPrescriptions: () => request('/api/services/prescriptions'),
  svcCreatePrescription: (payload) => request('/api/services/prescriptions', { method: 'POST', body: JSON.stringify(payload) }),
  svcListMedReminders: () => request('/api/services/medication-reminders'),
  svcCreateMedReminder: (payload) => request('/api/services/medication-reminders', { method: 'POST', body: JSON.stringify(payload) }),
  svcLogMedAdherence: (id, payload) => request(`/api/services/medication-reminders/${id}/log`, { method: 'POST', body: JSON.stringify(payload) }),
  svcGetRecovery: () => request('/api/services/recovery'),
  svcCreateDischargePlan: (payload) => request('/api/services/recovery/discharge-plans', { method: 'POST', body: JSON.stringify(payload) }),
  svcCreateRecoveryCheckin: (payload) => request('/api/services/recovery/check-ins', { method: 'POST', body: JSON.stringify(payload) }),
  svcListPharmacies: (q = '') => request(`/api/services/pharmacies${q ? `?q=${encodeURIComponent(q)}` : ''}`),
  svcListPharmacyOrders: () => request('/api/services/pharmacy-orders'),
  svcCreatePharmacyOrder: (payload) => request('/api/services/pharmacy-orders', { method: 'POST', body: JSON.stringify(payload) }),
  svcUpdatePharmacyOrderStatus: (id, payload) => request(`/api/services/pharmacy-orders/${id}/status`, { method: 'PATCH', body: JSON.stringify(payload) }),
  svcListLabs: (q = '') => request(`/api/services/labs${q ? `?q=${encodeURIComponent(q)}` : ''}`),
  svcListLabOrders: () => request('/api/services/lab-orders'),
  svcCreateLabOrder: (payload) => request('/api/services/lab-orders', { method: 'POST', body: JSON.stringify(payload) }),
  svcUpdateLabOrder: (id, payload) => request(`/api/services/lab-orders/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  svcListLabReports: () => request('/api/services/lab-reports'),
  svcListBloodBanks: (bloodGroup = '', component = 'PRBC') => {
    const qs = new URLSearchParams();
    if (bloodGroup) qs.set('blood_group', bloodGroup);
    if (component) qs.set('component', component);
    return request(`/api/services/blood-banks${qs.toString() ? `?${qs}` : ''}`);
  },
  svcListBloodRequests: () => request('/api/services/blood-requests'),
  svcCreateBloodRequest: (payload) => request('/api/services/blood-requests', { method: 'POST', body: JSON.stringify(payload) }),
  svcUpdateBloodRequest: (id, payload) => request(`/api/services/blood-requests/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  affordCostEstimates: (category = '') => request(`/api/afford/cost-estimates${category ? `?category=${encodeURIComponent(category)}` : ''}`),
  affordSchemes: () => request('/api/afford/schemes'),
  affordListPolicies: () => request('/api/afford/insurance-policies'),
  affordAddPolicy: (payload) => request('/api/afford/insurance-policies', { method: 'POST', body: JSON.stringify(payload) }),
  affordListPreauth: () => request('/api/afford/preauth-requests'),
  affordCreatePreauth: (payload) => request('/api/afford/preauth-requests', { method: 'POST', body: JSON.stringify(payload) }),
  affordUpdatePreauth: (id, payload) => request(`/api/afford/preauth-requests/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  affordCostCheck: (category = '') => request(`/api/afford/cost-check${category ? `?category=${encodeURIComponent(category)}` : ''}`),
  // Batch 06: Assistant, Language/A11y Prefs, WhatsApp Readiness, Reminders, Offline Sync & Help
  platformAssistant: (payload) => request('/api/platform/assistant', { method: 'POST', body: JSON.stringify(payload) }),
  platformGetPrefs: () => request('/api/platform/preferences'),
  platformUpdatePrefs: (payload) => request('/api/platform/preferences', { method: 'PATCH', body: JSON.stringify(payload) }),
  platformWhatsappReadiness: () => request('/api/platform/whatsapp/readiness'),
  platformSaveWhatsappPrefs: (payload) => request('/api/platform/whatsapp/preferences', { method: 'POST', body: JSON.stringify(payload) }),
  platformSendWhatsappTest: (category) => request('/api/platform/whatsapp/send', { method: 'POST', body: JSON.stringify({ category }) }),
  platformReminders: () => request('/api/platform/reminders'),
  platformListOfflineSync: () => request('/api/platform/offline-sync'),
  platformSyncOffline: (payload) => request('/api/platform/offline-sync', { method: 'POST', body: JSON.stringify(payload) }),
  platformHelp: (language = 'en', q = '') =>
    request(`/api/platform/help?language=${encodeURIComponent(language)}${q ? `&q=${encodeURIComponent(q)}` : ''}`),
  platformListFeedback: () => request('/api/platform/feedback'),
  platformSubmitFeedback: (payload) => request('/api/platform/feedback', { method: 'POST', body: JSON.stringify(payload) }),
  // Batch 07A: Hospital-published documents & Diet/Nutrition
  careHospitalPublishDoc: (payload) => request('/api/care/documents/hospital-publish', { method: 'POST', body: JSON.stringify(payload) }),
  svcGetDiet: () => request('/api/services/diet'),
  svcCreateDietPlan: (payload) => request('/api/services/diet/plans', { method: 'POST', body: JSON.stringify(payload) }),
  svcLogDietMeal: (payload) => request('/api/services/diet/logs', { method: 'POST', body: JSON.stringify(payload) }),
  // Production onboarding / admin verification
  onboardingRegions: () => request('/api/onboarding/regions'),
  onboardingCreateHospital: (payload) => request('/api/onboarding/hospitals', { method: 'POST', body: JSON.stringify(payload) }),
  onboardingCreateDoctor: (payload) => request('/api/onboarding/doctors', { method: 'POST', body: JSON.stringify(payload) }),
  adminListPendingOnboarding: () => request('/api/admin/onboarding/pending'),
  adminVerifyHospital: (id, decision) => request(`/api/admin/hospitals/${encodeURIComponent(id)}/verify`, { method: 'POST', body: JSON.stringify({ decision }) }),
  adminVerifyDoctor: (id, decision) => request(`/api/admin/doctors/${encodeURIComponent(id)}/verify`, { method: 'POST', body: JSON.stringify({ decision }) }),
};
