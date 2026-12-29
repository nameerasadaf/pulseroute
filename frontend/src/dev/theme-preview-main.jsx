import React from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import '../index.css';
import { ThemeProvider } from '../lib/theme';
import ExperiencePreview from './ExperiencePreview';

// TEMPORARY DEV-ONLY ENTRY POINT — Excluded from production builds.
createRoot(document.getElementById('theme-preview-root')).render(
  <React.StrictMode>
    <BrowserRouter>
      <ThemeProvider pathname="/">
        <ExperiencePreview />
      </ThemeProvider>
    </BrowserRouter>
  </React.StrictMode>
);
