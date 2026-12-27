# Architecture

```
Ledger files ──▶ Python core ──▶ versioned JSON API ──▶ React SPA
                 Beancount 3 as    snapshot ID on        URL state,
                 a library behind  API responses         preset themes
                 an adapter
```

- **Backend:** Python, FastAPI + Pydantic. Beancount itself does parsing,
  booking, balancing, plugins, and validation — FiBoard never
  reimplements Beancount semantics. Money crosses the API as decimal
  strings, never floats.
- **Frontend:** React + TypeScript + Vite, TanStack Router/Query/Virtual,
  Tailwind design tokens. The TypeScript API client types are generated
  from the backend's OpenAPI schema; a check script fails on drift.
- **Snapshot consistency:** every successful `/api/v1/…` response
  carries the ID of the ledger snapshot it was computed from, so a
  report and its drill-down always agree.
- **Conversion semantics** (cost vs. market vs. units, price lookup,
  missing-price handling, period boundaries) are specified in
  [adr/0001-conversion-semantics.md](adr/0001-conversion-semantics.md).
- **Extension seams** (versioned API, design tokens, settings schema,
  nav registry) and the planned extension tiers are described in
  [extensions.md](extensions.md).
