---
trigger: glob
globs: "frontend/**/*.{ts,tsx,css}"
description: "Minimalist institutional design system and frontend conventions for AgroScore MRM."
---

# Frontend Design System & Conventions

- **Aesthetic:** Minimalist institutional risk workstation (no neon, no glassmorphism, no chatbot UI).
- **Theme:** Warm ivory `#F7F6F2` default + matte dark `#0E1013` toggle; 1px hairline borders.
- **Semantic Colors ONLY:**
  - PASS: `#3D7A5A`
  - WATCH: `#B8862D`
  - BREACH: `#B24C3D`
- **Typography:** `Inter` / `Geist` + `JetBrains Mono` with `tabular-nums`.
- **Stack:** Apache ECharts + TanStack Query.
- **Provenance:** Always render `ProvenanceBadge`.
- **Data Mode:** Support Live API + Replay JSON (`/replay/*.json`) toggle.
