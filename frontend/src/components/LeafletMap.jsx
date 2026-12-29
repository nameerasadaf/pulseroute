import React, { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import { ExternalLink, Navigation, Info } from 'lucide-react';
import { getLocationFreshness } from '../lib/locationFreshness';

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function createPin(html, size = [34, 34]) {
  return L.divIcon({
    html,
    className: 'pr-custom-pin',
    iconSize: size,
    iconAnchor: [size[0] / 2, size[1] / 2],
    popupAnchor: [0, -size[1] / 2],
  });
}

export default function LeafletMap({
  patientLocation,
  hospitals = [],
  selectedHospitalId = null,
  onSelectHospital,
  ambulance = null,
  height = '420px',
  showRoute = true,
}) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const layerGroupRef = useRef(null);
  const routeLayerRef = useRef(null);
  const lastFitKeyRef = useRef('');
  const [routeMeta, setRouteMeta] = useState(null);

  const selectedHospital = hospitals.find((h) => h.id === selectedHospitalId) || hospitals[0] || null;
  const ambFreshness = ambulance ? getLocationFreshness(ambulance.updated_at) : null;

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const center = patientLocation
      ? [patientLocation.lat, patientLocation.lng]
      : [17.4239, 78.4483];

    const map = L.map(containerRef.current, {
      center,
      zoom: 12,
      scrollWheelZoom: false,
      zoomControl: true,
    });

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 18,
    }).addTo(map);

    layerGroupRef.current = L.layerGroup().addTo(map);
    routeLayerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const group = layerGroupRef.current;
    if (!map || !group) return;
    group.clearLayers();

    const bounds = [];

    if (patientLocation) {
      const patientIcon = createPin(
        `<div style="position:relative;width:30px;height:30px;display:flex;align-items:center;justify-content:center;">
          <span class="pr-pulse-ring" style="position:absolute;inset:0;border-radius:9999px;background:#0F4C81;opacity:0.45;"></span>
          <span style="position:relative;width:16px;height:16px;border-radius:9999px;background:#0F4C81;border:3px solid #fff;box-shadow:0 2px 8px rgba(11,31,58,0.4);"></span>
        </div>`,
        [30, 30]
      );
      L.marker([patientLocation.lat, patientLocation.lng], { icon: patientIcon })
        .addTo(group)
        .bindPopup(
          `<div style="min-width:170px">
            <div style="font-size:10px;font-weight:700;text-transform:uppercase;color:#0F4C81;letter-spacing:0.05em">Patient Location</div>
            <div style="font-weight:700;color:#0B1F3A;margin-top:2px;font-size:13px">${escapeHtml(patientLocation.label || 'Pickup Point')}</div>
          </div>`
        );
      bounds.push([patientLocation.lat, patientLocation.lng]);
    }

    hospitals.forEach((h, idx) => {
      const isSelected = h.id === selectedHospitalId;
      const isMismatch = h.clinical_mismatch;
      const bg = isSelected ? '#0D9488' : isMismatch ? '#64748B' : '#0B1F3A';
      const ring = isSelected ? 'box-shadow:0 0 0 4px rgba(13,148,136,0.28),0 4px 12px rgba(11,31,58,0.3);' : 'box-shadow:0 3px 10px rgba(11,31,58,0.25);';
      const label = h.match_score != null ? `#${idx + 1}` : 'H';

      const hospIcon = createPin(
        `<div style="width:${isSelected ? 36 : 30}px;height:${isSelected ? 36 : 30}px;border-radius:9999px;background:${bg};color:#fff;border:2.5px solid #fff;display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:800;${ring}">${escapeHtml(label)}</div>`,
        [isSelected ? 36 : 30, isSelected ? 36 : 30]
      );

      const marker = L.marker([h.lat, h.lng], { icon: hospIcon }).addTo(group);
      marker.bindPopup(
        `<div style="min-width:210px">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
            <span style="font-size:10px;font-weight:700;text-transform:uppercase;color:#0D9488">${escapeHtml(h.district)}</span>
            ${h.match_score != null ? `<span style="font-size:11px;font-weight:800;color:#0B1F3A;background:#E6F7F5;padding:1px 7px;border-radius:999px">${escapeHtml(h.match_score)}/100</span>` : ''}
          </div>
          <div style="font-weight:700;color:#0B1F3A;margin-top:3px;font-size:13px">${escapeHtml(h.name)}</div>
          <div style="font-size:11px;color:#475569;margin-top:4px">
            Beds: <b>${escapeHtml(h.available_beds)}</b> · ICU: <b>${escapeHtml(h.icu_available)}</b> · ER: <b>${escapeHtml(h.er_available)}</b>
          </div>
          ${h.distance_km != null ? `<div style="font-size:11px;color:#0F4C81;font-weight:600;margin-top:3px">${escapeHtml(h.distance_km)} km · ~${escapeHtml(h.eta_mins)} min (simulated)</div>` : ''}
          <div style="font-size:10px;color:#92400E;margin-top:4px;font-weight:600">${escapeHtml(h.acceptance_status || 'Pending Confirmation')}</div>
        </div>`
      );
      marker.on('click', () => {
        if (onSelectHospital) onSelectHospital(h);
      });
      bounds.push([h.lat, h.lng]);
    });

    if (ambulance && ambulance.current_lat && ambulance.current_lng) {
      const f = getLocationFreshness(ambulance.updated_at);
      const pinBg = f.isStale ? '#64748B' : '#C77717';
      const ringHtml = f.isStale
        ? ''
        : '<span class="pr-pulse-ring" style="position:absolute;inset:2px;border-radius:12px;background:#C77717;opacity:0.4;"></span>';
      const ambIcon = createPin(
        `<div style="position:relative;width:42px;height:42px;display:flex;align-items:center;justify-content:center;">
          ${ringHtml}
          <span style="position:relative;width:36px;height:36px;border-radius:10px;background:${pinBg};color:#fff;border:2.5px solid #fff;display:flex;align-items:center;justify-content:center;font-size:10px;font-weight:800;box-shadow:0 4px 12px rgba(15,23,42,0.35);">${f.isStale ? 'OLD' : 'SIM'}</span>
        </div>`,
        [42, 42]
      );
      L.marker([ambulance.current_lat, ambulance.current_lng], { icon: ambIcon })
        .addTo(group)
        .bindPopup(
          `<div style="min-width:210px">
            <div style="font-size:10px;font-weight:800;text-transform:uppercase;color:${f.isStale ? '#B91C1C' : '#9A5A0F'}">${f.isStale ? 'Stale Simulated GPS · Not Live' : 'Simulated GPS · Not Live Dispatch'}</div>
            <div style="font-weight:700;color:#0B1F3A;font-size:13px">${escapeHtml(ambulance.unit_code || ambulance.id)}</div>
            <div style="font-size:11px;color:#475569;margin-top:3px">Status: <b>${escapeHtml(ambulance.status)}</b></div>
            <div style="font-size:11px;color:#475569">Est. ETA: <b>${escapeHtml(ambulance.eta_mins)} min</b> (Simulated)</div>
            <div style="font-size:10px;font-weight:700;color:${f.isStale ? '#B91C1C' : '#047857'};margin-top:2px">${escapeHtml(f.label)}</div>
            <div style="font-size:10px;color:#64748B;margin-top:1px">Coords: ${escapeHtml(Number(ambulance.current_lat).toFixed(4))}, ${escapeHtml(Number(ambulance.current_lng).toFixed(4))}</div>
          </div>`
        );
      bounds.push([ambulance.current_lat, ambulance.current_lng]);
    }

    // Only auto-fit bounds when entity IDs change so simulated GPS movement stays visually smooth
    const fitKey = [
      patientLocation ? `${patientLocation.lat},${patientLocation.lng}` : '',
      selectedHospitalId || '',
      hospitals.map((h) => h.id).join(','),
      ambulance?.id || '',
    ].join('|');
    if (fitKey !== lastFitKeyRef.current) {
      lastFitKeyRef.current = fitKey;
      if (bounds.length >= 2) {
        map.fitBounds(bounds, { padding: [42, 42], maxZoom: 13 });
      } else if (bounds.length === 1) {
        map.setView(bounds[0], 13);
      }
    }
  }, [patientLocation, hospitals, selectedHospitalId, ambulance, onSelectHospital]);

  useEffect(() => {
    const routeGroup = routeLayerRef.current;
    if (!routeGroup) return;
    routeGroup.clearLayers();
    if (!showRoute || !patientLocation || !selectedHospital) {
      setRouteMeta(null);
      return;
    }

    let cancelled = false;

    const drawSimulatedFallback = () => {
      const p = [patientLocation.lat, patientLocation.lng];
      const h = [selectedHospital.lat, selectedHospital.lng];
      const mid = [(p[0] + h[0]) / 2 + 0.004, (p[1] + h[1]) / 2 - 0.003];
      L.polyline([p, mid, h], {
        color: '#0D9488',
        weight: 4,
        dashArray: '8, 7',
        opacity: 0.9,
      }).addTo(routeGroup);

      if (ambulance && ambulance.current_lat && ambulance.current_lng) {
        L.polyline([[ambulance.current_lat, ambulance.current_lng], p], {
          color: '#C77717',
          weight: 3.5,
          dashArray: '6, 6',
          opacity: 0.9,
        }).addTo(routeGroup);
      }

      if (!cancelled) {
        setRouteMeta({
          source: 'Simulated Corridor',
          distanceKm: selectedHospital.distance_km ?? '—',
          etaMins: selectedHospital.eta_mins ?? '—',
        });
      }
    };

    const fetchOsrm = async () => {
      try {
        const controller = new AbortController();
        const t = setTimeout(() => controller.abort(), 3500);
        const url = `https://router.project-osrm.org/route/v1/driving/${patientLocation.lng},${patientLocation.lat};${selectedHospital.lng},${selectedHospital.lat}?overview=full&geometries=geojson`;
        const res = await fetch(url, { signal: controller.signal });
        clearTimeout(t);
        if (!res.ok) throw new Error('OSRM unavailable');
        const data = await res.json();
        const route = data?.routes?.[0];
        if (!route?.geometry?.coordinates?.length) throw new Error('No route');
        if (cancelled) return;
        const coords = route.geometry.coordinates.map(([lng, lat]) => [lat, lng]);
        L.polyline(coords, {
          color: '#0F4C81',
          weight: 5,
          opacity: 0.88,
        }).addTo(routeGroup);

        if (ambulance && ambulance.current_lat && ambulance.current_lng) {
          L.polyline([[ambulance.current_lat, ambulance.current_lng], [patientLocation.lat, patientLocation.lng]], {
            color: '#C77717',
            weight: 3.5,
            dashArray: '6, 6',
            opacity: 0.9,
          }).addTo(routeGroup);
        }

        setRouteMeta({
          source: 'OSRM Estimate (No Live Traffic)',
          distanceKm: Math.round((route.distance / 1000) * 10) / 10,
          etaMins: Math.max(2, Math.round(route.duration / 60)),
        });
      } catch {
        if (!cancelled) drawSimulatedFallback();
      }
    };

    fetchOsrm();
    return () => {
      cancelled = true;
    };
  }, [showRoute, patientLocation, selectedHospital, ambulance]);

  const navUrl = selectedHospital && patientLocation
    ? `https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route=${patientLocation.lat}%2C${patientLocation.lng}%3B${selectedHospital.lat}%2C${selectedHospital.lng}`
    : null;

  const googleNavUrl = selectedHospital && patientLocation
    ? `https://www.google.com/maps/dir/?api=1&origin=${patientLocation.lat},${patientLocation.lng}&destination=${selectedHospital.lat},${selectedHospital.lng}&travelmode=driving`
    : null;

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-card">
      {/* Dedicated non-overlapping map legend strip above the canvas (keeps + / - zoom controls clear at every width) */}
      <div
        aria-label="Map marker legend"
        className="flex flex-wrap items-center gap-2 border-b border-slate-100 bg-slate-50/90 px-3 py-2"
      >
        <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-2.5 py-0.5 text-[11px] font-semibold text-navy-800">
          <span aria-hidden="true" className="h-2.5 w-2.5 rounded-full bg-medical" /> Patient
        </span>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-2.5 py-0.5 text-[11px] font-semibold text-navy-800">
          <span aria-hidden="true" className="h-2.5 w-2.5 rounded-full bg-tealcare" /> Demo Hospital (Sim)
        </span>
        {ambulance && ambFreshness && (
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${
              ambFreshness.isStale
                ? 'border-red-300 bg-red-50 text-red-900'
                : 'border-amber-300 bg-amber-50 text-amber-900'
            }`}
          >
            <span
              aria-hidden="true"
              className={`h-2.5 w-2.5 rounded-sm ${ambFreshness.isStale ? 'bg-slate-500' : 'bg-domain-route'}`}
            />
            {ambFreshness.isStale ? `${ambFreshness.label} (Not Live)` : 'Simulated GPS (Not Live Dispatch)'}
          </span>
        )}
      </div>

      <div className="relative">
        <div ref={containerRef} style={{ height }} className="w-full bg-slate-100" />
      </div>

      {selectedHospital && (
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 bg-slate-50/70 px-4 py-3">
          <div className="flex items-center gap-2.5 text-xs text-slate-700">
            <Navigation className="h-4 w-4 text-tealcare shrink-0" />
            <div>
              <span className="font-semibold text-navy-800">{selectedHospital.name}</span>
              {routeMeta && (
                <span className="ml-2 text-slate-600">
                  {routeMeta.distanceKm} km · ~{routeMeta.etaMins} min
                  <span className="ml-1.5 inline-flex items-center gap-0.5 rounded bg-sky-100 px-1.5 py-0.5 text-[11px] font-semibold text-sky-800">
                    <Info className="h-2.5 w-2.5" />
                    {routeMeta.source}
                  </span>
                </span>
              )}
            </div>
          </div>
          <div className="flex items-center gap-2">
            {navUrl && (
              <a
                href={navUrl}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-navy-800 transition hover:bg-slate-50"
              >
                OSM Route <ExternalLink className="h-3 w-3" />
              </a>
            )}
            {googleNavUrl && (
              <a
                href={googleNavUrl}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 rounded-lg bg-medical px-2.5 py-1.5 text-xs font-semibold text-white transition hover:bg-medical-hover"
              >
                Google Maps <ExternalLink className="h-3 w-3" />
              </a>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
