import React, { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Search, MapPin, BedDouble, Stethoscope, Bookmark, BookmarkCheck, ChevronRight, SlidersHorizontal } from 'lucide-react';
import { useApp } from '../context/AppContext';
import { FreshnessBadge, SimulatedBadge } from '../components/StatusBadge';
import LeafletMap from '../components/LeafletMap';
import { DomainHero } from '../components/DomainVisuals';

export default function HospitalsPage() {
  const { store, patientLocation, toggleSavedHospital } = useApp();
  const [search, setSearch] = useState('');
  const [specialityFilter, setSpecialityFilter] = useState('All');
  const [icuOnly, setIcuOnly] = useState(false);
  const [showMap, setShowMap] = useState(false);
  const [selectedId, setSelectedId] = useState(store.hospitals[1]?.id || store.hospitals[0]?.id);

  const allSpecialities = useMemo(() => {
    const set = new Set();
    store.hospitals.forEach((h) => (h.specialities || []).forEach((s) => set.add(s)));
    return ['All', ...Array.from(set).sort()];
  }, [store.hospitals]);

  const filtered = useMemo(() => {
    return store.hospitals.filter((h) => {
      const q = search.trim().toLowerCase();
      const matchQ =
        !q ||
        h.name.toLowerCase().includes(q) ||
        h.district.toLowerCase().includes(q) ||
        (h.specialities || []).some((s) => s.toLowerCase().includes(q)) ||
        (h.equipment || []).some((e) => e.toLowerCase().includes(q));
      const matchSpec = specialityFilter === 'All' || (h.specialities || []).includes(specialityFilter);
      const matchIcu = !icuOnly || Number(h.icu_available) > 0;
      return matchQ && matchSpec && matchIcu;
    });
  }, [store.hospitals, search, specialityFilter, icuOnly]);

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
      <DomainHero
        domain="hospital"
        badge={`Hospital Network · ${store.hospitals.length} ${store.hospitals.length === 0 ? 'Facilities Published' : 'Listed Facilities'}`}
        title="Hospital Network Directory"
        subtitle="Explore Hyderabad demo hospitals by speciality, ICU availability, equipment, and estimated capacity."
        actions={
          <>
            <button onClick={() => setShowMap((v) => !v)} className="btn-secondary text-xs">
              <MapPin className="h-3.5 w-3.5" aria-hidden="true" /> {showMap ? 'Hide Map' : 'Show Map'}
            </button>
            <Link to="/emergency" className="btn-primary text-xs">
              <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" /> Smart Match Finder
            </Link>
          </>
        }
      />

      {/* Filters */}
      <div className="card pr-theme-surface-tint mt-6 grid gap-3 p-4 md:grid-cols-12">
        <div className="relative md:col-span-6">
          <label htmlFor="hospital-search" className="sr-only">
            Search hospitals by name, area, speciality, or equipment
          </label>
          <Search className="pointer-events-none absolute left-3 top-3.5 h-4 w-4 text-slate-400" aria-hidden="true" />
          <input
            id="hospital-search"
            type="search"
            className="input-field pl-9"
            placeholder="Search by hospital name, area, speciality, or equipment (e.g. Cath Lab)..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className="md:col-span-4">
          <label htmlFor="hospital-speciality-filter" className="sr-only">
            Filter hospitals by speciality
          </label>
          <select
            id="hospital-speciality-filter"
            className="input-field"
            value={specialityFilter}
            onChange={(e) => setSpecialityFilter(e.target.value)}
          >
            {allSpecialities.map((sp) => (
              <option key={sp} value={sp}>{sp === 'All' ? 'All Specialities' : sp}</option>
            ))}
          </select>
        </div>
        <label htmlFor="hospital-icu-only" className="flex min-h-[44px] cursor-pointer items-center justify-center gap-2 rounded-xl border border-domain-capacity-border bg-domain-capacity-soft/70 px-3 py-2 text-xs font-semibold text-domain-capacity-text sm:min-h-[40px] md:col-span-2">
          <input
            id="hospital-icu-only"
            type="checkbox"
            checked={icuOnly}
            onChange={(e) => setIcuOnly(e.target.checked)}
            className="rounded border-domain-capacity-border text-domain-capacity focus:ring-domain-capacity"
          />
          ICU Available
        </label>
      </div>

      {/* Map */}
      {showMap && (
        <div className="mt-6">
          <LeafletMap
            patientLocation={patientLocation}
            hospitals={filtered}
            selectedHospitalId={selectedId}
            onSelectHospital={(h) => setSelectedId(h.id)}
            height="340px"
            showRoute={false}
          />
        </div>
      )}

      {/* Directory Grid */}
      <div className="mt-6 grid gap-5 md:grid-cols-2 lg:grid-cols-3">
        {filtered.length === 0 ? (
          <div className="card p-10 text-center text-sm text-slate-500 md:col-span-2 lg:col-span-3">
            {store.hospitals.length === 0
              ? 'No verified hospitals have been published yet. Capacity and availability appear here only after a facility completes onboarding and administrator verification.'
              : 'No hospitals match your current filters. Try clearing your search.'}
          </div>
        ) : (
          filtered.map((h) => {
            const saved = (store.saved_hospitals || []).includes(h.id);
            return (
              <div
                key={h.id}
                onMouseEnter={() => setSelectedId(h.id)}
                className="card-hover flex flex-col justify-between p-5"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <span className="text-[11px] font-bold uppercase tracking-wide text-domain-hospital-text">{h.district}</span>
                      <h2 className="mt-0.5 text-base font-bold text-[var(--pr-theme-heading)]">{h.name}</h2>
                      <p className="text-xs text-[var(--pr-theme-muted)]">{h.tier}</p>
                    </div>
                    <button
                      onClick={() => toggleSavedHospital(h.id)}
                      className="touch-target rounded-lg border border-domain-hospital-border bg-[var(--pr-theme-surface-tint)] p-1.5 text-[var(--pr-theme-muted)] hover:bg-domain-hospital-soft"
                      aria-label={saved ? `Remove ${h.name} from saved hospitals` : `Save ${h.name}`}
                    >
                      {saved ? <BookmarkCheck className="h-4 w-4 text-domain-hospital" /> : <Bookmark className="h-4 w-4" />}
                    </button>
                  </div>

                  <div className="mt-4 grid grid-cols-3 gap-2 rounded-xl border border-domain-capacity-border/60 bg-domain-capacity-soft/45 p-3 text-center text-xs">
                    <div>
                      <div className="text-[11px] font-semibold uppercase text-[var(--pr-theme-muted)]">Beds</div>
                      <div className="mt-0.5 flex items-center justify-center gap-1 font-bold text-domain-capacity-text">
                        <BedDouble className="h-3 w-3 text-domain-capacity" /> {h.available_beds}
                      </div>
                    </div>
                    <div>
                      <div className="text-[11px] font-semibold uppercase text-[var(--pr-theme-muted)]">ICU</div>
                      <div className={`mt-0.5 font-bold ${h.icu_available > 0 ? 'text-domain-hospital-text' : 'text-slate-500'}`}>
                        {h.icu_available}
                      </div>
                    </div>
                    <div>
                      <div className="text-[11px] font-semibold uppercase text-[var(--pr-theme-muted)]">Doctors</div>
                      <div className="mt-0.5 flex items-center justify-center gap-1 font-bold text-domain-doctor-text">
                        <Stethoscope className="h-3 w-3 text-domain-doctor" /> {h.doctors_on_duty}
                      </div>
                    </div>
                  </div>

                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {(h.specialities || []).slice(0, 3).map((s) => (
                      <span key={s} className="rounded-md border border-domain-hospital-border bg-domain-hospital-soft px-2 py-0.5 text-[11px] font-semibold text-domain-hospital-text">
                        {s}
                      </span>
                    ))}
                    {(h.specialities || []).length > 3 && (
                      <span className="rounded-md border border-slate-200 bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-700">
                        +{h.specialities.length - 3} more
                      </span>
                    )}
                  </div>
                </div>

                <div className="mt-5 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--pr-theme-border)] pt-3">
                  <FreshnessBadge hospital={h} />
                  <Link to={`/hospitals/${h.id}`} className="inline-flex items-center gap-1 text-xs font-bold text-domain-hospital-text hover:underline">
                    View Details <ChevronRight className="h-3.5 w-3.5" />
                  </Link>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
