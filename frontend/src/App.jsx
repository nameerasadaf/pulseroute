import React, { useEffect } from 'react';
import { BrowserRouter, Route, Routes, useLocation } from 'react-router-dom';
import { AppProvider } from './context/AppContext';
import { I18nProvider } from './lib/i18n';
import { ThemeProvider, useTheme } from './lib/theme';
import EmergencyDisclaimerBar from './components/EmergencyDisclaimerBar';
import OfflineStatusBanner from './components/OfflineStatusBanner';
import Navbar from './components/Navbar';
import Footer from './components/Footer';
import AssistantDrawer from './components/AssistantDrawer';
import FloatingQuickAccess from './components/FloatingQuickAccess';
import Toast from './components/Toast';

import LandingPage from './pages/LandingPage';
import LoginPage from './pages/LoginPage';
import PatientDashboard from './pages/PatientDashboard';
import EmergencyMatchPage from './pages/EmergencyMatchPage';
import OfflineEmergencyPage from './pages/OfflineEmergencyPage';
import HospitalsPage from './pages/HospitalsPage';
import HospitalDetailPage from './pages/HospitalDetailPage';
import HospitalPortalPage from './pages/HospitalPortalPage';
import AmbulancePage from './pages/AmbulancePage';
import DoctorsRecordsPage from './pages/DoctorsRecordsPage';
import AdminDashboardPage from './pages/AdminDashboardPage';
import PlanAndBookPage from './pages/PlanAndBookPage';
import FamilyCarePage from './pages/FamilyCarePage';
import CareHubPage from './pages/CareHubPage';
import PublicEmergencyPassPage from './pages/PublicEmergencyPassPage';
import ServicesAffordPage from './pages/ServicesAffordPage';
import SupportHubPage from './pages/SupportHubPage';

function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  return null;
}

function ThemedShell() {
  const { pathname } = useLocation();
  const { theme, setThemeOverride } = useTheme();
  const isPublicEmergencyPass = pathname.startsWith('/emergency-pass/');

  // Clear any temporary tab-level theme override when navigating between routes
  useEffect(() => {
    setThemeOverride(null);
  }, [pathname, setThemeOverride]);

  return (
    <div
      data-pr-theme={theme}
      className="pr-theme-shell flex min-h-screen flex-col transition-colors duration-200 motion-reduce:transition-none"
    >
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>
      <EmergencyDisclaimerBar />
      <OfflineStatusBanner />
      <Navbar />
      <main id="main-content" tabIndex={-1} className="flex-1 outline-none">
        <div key={pathname} className="pr-page-enter">
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/patient" element={<PatientDashboard />} />
          <Route path="/emergency" element={<EmergencyMatchPage />} />
          <Route path="/emergency-offline" element={<OfflineEmergencyPage />} />
          <Route path="/hospitals" element={<HospitalsPage />} />
          <Route path="/hospitals/:id" element={<HospitalDetailPage />} />
          <Route path="/hospital-portal" element={<HospitalPortalPage />} />
          <Route path="/ambulance" element={<AmbulancePage />} />
          <Route path="/plan-book" element={<PlanAndBookPage />} />
          <Route path="/family" element={<FamilyCarePage />} />
          <Route path="/care" element={<CareHubPage />} />
          <Route path="/emergency-pass/:token" element={<PublicEmergencyPassPage />} />
          <Route path="/services" element={<ServicesAffordPage />} />
          <Route path="/support" element={<SupportHubPage />} />
          <Route path="/doctors" element={<DoctorsRecordsPage />} />
          <Route path="/admin" element={<AdminDashboardPage />} />
          <Route path="*" element={<LandingPage />} />
        </Routes>
        </div>
      </main>
      <Footer />
      {!isPublicEmergencyPass && <FloatingQuickAccess />}
      {!isPublicEmergencyPass && <AssistantDrawer />}
      <Toast />
    </div>
  );
}

function RoutedApp() {
  const { pathname } = useLocation();
  return (
    <ThemeProvider pathname={pathname}>
      <ScrollToTop />
      <ThemedShell />
    </ThemeProvider>
  );
}

export default function App() {
  return (
    <I18nProvider>
      <AppProvider>
        <BrowserRouter>
          <RoutedApp />
        </BrowserRouter>
      </AppProvider>
    </I18nProvider>
  );
}
