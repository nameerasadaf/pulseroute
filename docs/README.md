# PULSEROUTE Documentation Index

All project specification, architecture, database, and milestone documents are preserved at the repository root to keep Git history and existing links intact.

## Product, UX & Roadmap
- [Master Product Blueprint](../PULSEROUTE_MASTER_PRODUCT_BLUEPRINT.md) — End-to-end product vision, user roles, and healthcare safety principles
- [Feature Gap Matrix](../PULSEROUTE_FEATURE_GAP_MATRIX.md) — Module coverage and phased capability tracking
- [Implementation Roadmap](../PULSEROUTE_IMPLEMENTATION_ROADMAP.md) — Controlled rollout plan from prototype to production pilot
- [Design Review Package](../PULSEROUTE_DESIGN_REVIEW_PACKAGE.md) — Visual language, nine-domain theme system, and UX decisions

## Database Architecture & Migrations
- [Database Design](../PULSEROUTE_DATABASE_DESIGN.md) — Supabase PostgreSQL 17, PostGIS, privacy, and multi-region schema design
- [Schema Reference](../PULSEROUTE_SCHEMA_REFERENCE.md) — Complete 55+ table inventory, constraints, indexes, and role policies
- [Migration Plan](../PULSEROUTE_MIGRATION_PLAN.md) — Controlled Alembic migration strategy (`0001`–`0017`), RLS activation, and rollback safety

## Historical Verification & Phase Reports
- [Project Audit](../PULSEROUTE_PROJECT_AUDIT.md)
- [Stage 0.4 Report](../PULSEROUTE_STAGE_0_4_REPORT.md) · [Stage 0.5 Report](../PULSEROUTE_STAGE_0_5_REPORT.md) · [Phase 0 Final Report](../PULSEROUTE_PHASE_0_FINAL_REPORT.md)
- [Phase 1.0 UI Audit](../PULSEROUTE_PHASE_1_0_UI_AUDIT.md) · [Phase 1.1 Report](../PULSEROUTE_PHASE_1_1_REPORT.md) · [Phase 1.2 Report](../PULSEROUTE_PHASE_1_2_REPORT.md)
- [Phase 1.3A Emergency UI Plan](../PULSEROUTE_PHASE_1_3A_EMERGENCY_UI_PLAN.md) · [Phase 1.3C Visual Redesign Plan](../PULSEROUTE_PHASE_1_3C_VISUAL_REDESIGN_PLAN.md) · [Phase 1.3C Final Report](../PULSEROUTE_PHASE_1_3C_FINAL_REPORT.md)

## Showcase Screenshots
Curated multi-viewport screenshots from the Phase 1.3C verified synthetic demo milestone live in [`docs/screenshots/`](screenshots/):
- `desktop-landing.png` — Landing page & clinical suitability preview
- `desktop-emergency.png` — Emergency Match Finder & Leaflet corridor map
- `desktop-ambulance-loggedin.png` — Ambulance stage tracker & simulated map
- `desktop-patient-overview.png` — Patient Hub overview & critical medical snapshot
- `desktop-doctors-records.png` — Medical Records & document summary
- `mobile-emergency-matches-view.png` — Mobile (`390×844`) ranked hospital cards
