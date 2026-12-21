# Extensions (design draft, not yet implemented)

Beanlens does not have an extension runtime yet. This document records the
seams the MVP deliberately keeps open so extensions can be added without a
rewrite, and the tiered model they will follow.

## Seams present today

- **Versioned JSON API** (`/api/v1/…`) with an OpenAPI contract. The
  built-in UI consumes the same API future extensions will.
- **Snapshot IDs** on every response: an extension panel and the report
  next to it always describe the same ledger snapshot.
- **Design tokens** (CSS variables in `frontend/src/index.css`): extension
  UI inherits the Calm theme instead of hard-coding colors.
- **Settings schema**: `beanlens.toml` validation is centralized in
  `beanlens.config`; extension settings will live under
  `[extensions.<name>]` tables validated the same way.
- **Nav registry**: the shell's navigation is a data list, ready for
  extension-registered pages.

## Planned tiers

0. **Config** — settings, ledger metadata, custom directives. No code.
1. **Declarative dashboards** — panels defined by queries + built-in
   charts/tables/cards. No code.
2. **Python backend extensions** — manifest, lifecycle, read-only
   snapshot API, namespaced endpoints, settings schema.
3. **Custom frontend extensions** — pages/panels as ES modules or web
   components against a versioned host SDK (routing, theme tokens, API
   client, filter context, UI primitives), framework-agnostic at the
   boundary, with an iframe isolation option for untrusted code.

## Trust model

Locally installed extensions are trusted code, exactly like Beancount and
Fava plugins today. Beanlens will not claim sandboxing it does not
provide; each tier will state explicitly which isolation it gets.

## Draft manifest (tier 2/3, illustrative)

```toml
[extension]
name = "budget"
version = "0.1.0"
beanlens_api = ">=1,<2"
capabilities = ["read-snapshot", "page", "panel"]

[extension.settings]
monthly_limit = { type = "decimal", default = "1000" }
```
