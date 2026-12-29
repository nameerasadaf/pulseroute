import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api } from '../lib/api';
import {
  DEFAULT_PATIENT_LOCATION,
  EMERGENCY_CATEGORIES,
} from '../data/demoSeed';
import { localAssistantReply, rankHospitalsClient } from '../lib/matching';

const LEGACY_STORAGE_KEYS = ['pulseroute_demo_store_v1', 'pulseroute_active_user_v1'];

const EMPTY_PRIVATE_STATE = {
  users: [],
  emergency_requests: [],
  ambulances: [],
  notifications: [],
  consultations: [],
  prescriptions: [],
  appointments: [],
  medical_documents: [],
  saved_hospitals: [],
};

const INITIAL_STORE = {
  categories: EMERGENCY_CATEGORIES,
  default_location: DEFAULT_PATIENT_LOCATION,
  hospitals: [],
  doctors: [],
  ...EMPTY_PRIVATE_STATE,
  meta: { demo_mode: false, helpline: '112', storage_backend: 'unknown' },
};

const AppContext = createContext(null);

function purgeLegacyLocalStorage() {
  try {
    LEGACY_STORAGE_KEYS.forEach((key) => localStorage.removeItem(key));
  } catch {}
}

export function AppProvider({ children }) {
  const [store, setStore] = useState(INITIAL_STORE);
  const [currentUser, setCurrentUser] = useState(null);
  const [apiOnline, setApiOnline] = useState(false);
  const [loading, setLoading] = useState(true);
  const [toast, setToast] = useState(null);
  const [assistantOpen, setAssistantOpen] = useState(false);

  const [activeMatch, setActiveMatch] = useState(null);
  const [patientLocation, setPatientLocation] = useState(DEFAULT_PATIENT_LOCATION);
  const [latestRequestDraft, setLatestRequestDraft] = useState(null);

  const dismissToast = useCallback(() => {
    setToast(null);
  }, []);

  const showToast = useCallback((title, message = '', tone = 'info') => {
    const id = Date.now();
    setToast({ id, title, message, tone });
    setTimeout(() => {
      setToast((prev) => (prev && prev.id === id ? null : prev));
    }, 4500);
  }, []);

  const loadPublicCatalog = useCallback(async () => {
    try {
      const data = await api.catalog();
      setApiOnline(true);
      setStore((prev) => ({
        ...prev,
        categories: data.categories || prev.categories,
        default_location: data.default_location || prev.default_location,
        hospitals: Array.isArray(data.hospitals) ? data.hospitals : [],
        doctors: Array.isArray(data.doctors) ? data.doctors : [],
        meta: data.meta || { demo_mode: false, helpline: '112', storage_backend: 'unknown' },
        ...EMPTY_PRIVATE_STATE,
      }));
      return true;
    } catch {
      setApiOnline(false);
      // Never silently fall back to demo hospitals or demo doctors on backend error
      setStore((prev) => ({
        ...prev,
        hospitals: [],
        doctors: [],
        ...EMPTY_PRIVATE_STATE,
      }));
      return false;
    }
  }, []);

  const refreshFromBackend = useCallback(async () => {
    try {
      const data = await api.bootstrap();
      setApiOnline(true);
      setCurrentUser(data.user || null);
      setStore({
        categories: data.categories || EMERGENCY_CATEGORIES,
        default_location: data.default_location || DEFAULT_PATIENT_LOCATION,
        hospitals: data.hospitals || [],
        doctors: data.doctors || [],
        users: data.users || [],
        emergency_requests: data.emergency_requests || [],
        ambulances: data.ambulances || [],
        notifications: data.notifications || [],
        consultations: data.consultations || [],
        prescriptions: data.prescriptions || [],
        appointments: data.appointments || [],
        medical_documents: data.medical_documents || [],
        saved_hospitals: data.saved_hospitals || [],
        meta: data.meta || { demo_mode: false, helpline: '112', storage_backend: 'unknown' },
      });
      return data;
    } catch (err) {
      if (err.status === 401) {
        setCurrentUser(null);
        await loadPublicCatalog();
      } else {
        setApiOnline(false);
      }
      return null;
    }
  }, [loadPublicCatalog]);

  // On startup: remove legacy unencrypted PHI from localStorage, load public catalog,
  // and restore HttpOnly cookie session safely via GET /api/auth/me.
  useEffect(() => {
    purgeLegacyLocalStorage();
    let active = true;
    (async () => {
      try {
        const meResp = await api.me();
        if (!active) return;
        setApiOnline(true);
        setCurrentUser(meResp.user);
        await refreshFromBackend();
      } catch (err) {
        if (!active) return;
        setCurrentUser(null);
        if (err.status === 401) {
          await loadPublicCatalog();
        } else {
          setApiOnline(false);
        }
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [loadPublicCatalog, refreshFromBackend]);

  const loginWithEmail = useCallback(
    async (email, password) => {
      const res = await api.login({ email, password });
      setApiOnline(true);
      setCurrentUser(res.user);
      await refreshFromBackend();
      showToast(`Signed in as ${res.user.name}`, `Role: ${res.user.role.replace('_', ' ')}`, 'success');
      return res.user;
    },
    [refreshFromBackend, showToast]
  );

  const registerPatient = useCallback(
    async ({ name, email, password, phone = '', age = null }) => {
      const res = await api.register({
        name,
        email,
        password,
        phone,
        age: age ? Number(age) : null,
      });
      setApiOnline(true);
      setCurrentUser(res.user);
      await refreshFromBackend();
      showToast(`Account created for ${res.user.name}`, 'Signed in securely as Patient.', 'success');
      return res.user;
    },
    [refreshFromBackend, showToast]
  );

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } catch {}
    purgeLegacyLocalStorage();
    setCurrentUser(null);
    setActiveMatch(null);
    setLatestRequestDraft(null);
    setStore((prev) => ({ ...prev, ...EMPTY_PRIVATE_STATE }));
    await loadPublicCatalog();
    showToast('Signed out', 'Your server session has been revoked.', 'info');
  }, [loadPublicCatalog, showToast]);

  const runHospitalMatch = useCallback(
    async ({ category, lat, lng, required_speciality = '' }) => {
      const targetLat = lat ?? patientLocation.lat;
      const targetLng = lng ?? patientLocation.lng;
      try {
        const result = await api.matchHospitals({
          category,
          lat: targetLat,
          lng: targetLng,
          required_speciality,
        });
        setApiOnline(true);
        setActiveMatch(result);
        return result;
      } catch {
        // Public non-PHI catalog matching fallback only when backend is unreachable
        const result = rankHospitalsClient({
          hospitals: store.hospitals,
          category,
          lat: targetLat,
          lng: targetLng,
          requiredSpeciality: required_speciality,
          acceptedHospitalIds: [],
        });
        setActiveMatch(result);
        return result;
      }
    },
    [patientLocation, store.hospitals]
  );

  const submitEmergencyRequest = useCallback(
    async (payload) => {
      if (!currentUser) {
        const err = new Error('Please sign in before submitting an emergency request.');
        err.status = 401;
        showToast('Sign-in required', 'Please sign in as a Patient to submit requests. Call 112 immediately in emergencies.', 'warning');
        throw err;
      }
      setLatestRequestDraft(payload);
      const { patient_id: _ignored, ...cleanPayload } = payload;
      const res = await api.createEmergencyRequest(cleanPayload);
      await refreshFromBackend();
      showToast(
        `Request ${res.request.id} submitted`,
        'Status: Pending Hospital Confirmation. Call 112 for immediate dispatch.',
        'warning'
      );
      return res.request;
    },
    [currentUser, refreshFromBackend, showToast]
  );

  const decideRequest = useCallback(
    async (requestId, decision, reason = '') => {
      const res = await api.decideEmergencyRequest(requestId, { decision, reason });
      await refreshFromBackend();
      showToast(
        decision === 'accept' ? 'Request Accepted' : 'Request Rejected',
        decision === 'accept'
          ? 'Patient dashboard updated with confirmation.'
          : 'Rejection reason recorded and patient notified.',
        decision === 'accept' ? 'success' : 'warning'
      );
      return res.request;
    },
    [refreshFromBackend, showToast]
  );

  const updateHospitalData = useCallback(
    async (hospitalId, updates) => {
      const res = await api.updateHospital(hospitalId, updates);
      await refreshFromBackend();
      showToast('Hospital capacity updated', `${res.hospital.name} changes are reflected in matching.`, 'success');
      return res.hospital;
    },
    [refreshFromBackend, showToast]
  );

  const requestAmbulance = useCallback(
    async (payload) => {
      const { patient_id: _ignored, ...cleanPayload } = payload;
      const res = await api.createAmbulance(cleanPayload);
      await refreshFromBackend();
      showToast('Simulated ambulance requested', `${res.ambulance.unit_code} queued (Demo Only).`, 'info');
      return res.ambulance;
    },
    [refreshFromBackend, showToast]
  );

  const advanceAmbulanceStatus = useCallback(
    async (ambId, status) => {
      const res = await api.updateAmbulanceStatus(ambId, { status });
      await refreshFromBackend();
      showToast('Ambulance status updated', `${status} (Simulated)`, 'info');
      return res.ambulance;
    },
    [refreshFromBackend, showToast]
  );

  const toggleSavedHospital = useCallback(
    async (hospitalId) => {
      if (!currentUser) {
        showToast('Sign-in required', 'Sign in to save hospitals to your account.', 'info');
        return;
      }
      const res = await api.toggleSavedHospital(hospitalId);
      setStore((prev) => ({ ...prev, saved_hospitals: res.saved_hospitals }));
      showToast(res.action === 'saved' ? 'Hospital saved' : 'Removed from saved hospitals', '', 'info');
    },
    [currentUser, showToast]
  );

  const requestConsultation = useCallback(
    async (payload) => {
      if (!currentUser) {
        showToast('Sign-in required', 'Please sign in as a Patient to request consultations.', 'warning');
        throw new Error('Authentication required.');
      }
      const { patient_id: _p, patient_name: _n, ...cleanPayload } = payload;
      const res = await api.createConsultation(cleanPayload);
      await refreshFromBackend();
      showToast('Consultation requested', `With ${res.consultation.doctor_name} (Demo)`, 'success');
      return res.consultation;
    },
    [currentUser, refreshFromBackend, showToast]
  );

  const markAllRead = useCallback(async () => {
    if (!currentUser) return;
    await api.markNotificationsRead();
    setStore((prev) => ({
      ...prev,
      notifications: (prev.notifications || []).map((n) => ({ ...n, is_read: true })),
    }));
  }, [currentUser]);

  const updatePatientProfile = useCallback(
    async (updates) => {
      if (!currentUser) {
        showToast('Sign-in required', 'Please sign in to update your profile.', 'warning');
        return null;
      }
      const res = await api.updateProfile(updates);
      setCurrentUser(res.user);
      showToast('Profile saved', 'Updated securely on the server.', 'success');
      return res.user;
    },
    [currentUser, showToast]
  );

  const askAssistant = useCallback(async (message, context = {}) => {
    try {
      return await api.askAssistant({ message, context });
    } catch {
      return {
        reply: localAssistantReply(message, context),
        mode: 'demo',
        disclaimer:
          'Informational only: PULSEROUTE Smart Assistant does not diagnose, prescribe, or replace professional medical judgment. Call 112 for emergencies.',
      };
    }
  }, []);

  const resetDemo = useCallback(async () => {
    try {
      await api.resetDemo();
      await refreshFromBackend();
      setActiveMatch(null);
      showToast('Demo data reset', 'Development store restored.', 'info');
    } catch (err) {
      showToast('Reset blocked', err.message || 'Requires development mode and ALLOW_DEMO_RESET=true.', 'warning');
    }
  }, [refreshFromBackend, showToast]);

  const unreadCount = useMemo(() => {
    if (!currentUser) return 0;
    return (store.notifications || []).filter((n) => !n.is_read).length;
  }, [store.notifications, currentUser]);

  const value = {
    store,
    apiOnline,
    loading,
    currentUser,
    activeMatch,
    setActiveMatch,
    patientLocation,
    setPatientLocation,
    latestRequestDraft,
    setLatestRequestDraft,
    assistantOpen,
    setAssistantOpen,
    unreadCount,
    toast,
    showToast,
    dismissToast,
    refreshFromBackend,
    loginWithEmail,
    registerPatient,
    logout,
    runHospitalMatch,
    submitEmergencyRequest,
    decideRequest,
    updateHospitalData,
    requestAmbulance,
    advanceAmbulanceStatus,
    toggleSavedHospital,
    requestConsultation,
    markAllRead,
    updatePatientProfile,
    askAssistant,
    resetDemo,
  };

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useApp must be used inside AppProvider');
  return ctx;
}
