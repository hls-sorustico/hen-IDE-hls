---
name: Official translator data source
description: Keep the official translator API and legacy data tables compatible without maintaining duplicate dictionaries.
---

`_MOTORES_/TRADUTOR` is the authoritative home for translation data and runtime behavior. Keep `COMPARTILHADO_/TRADUZIR` as compatibility adapters that re-export the official tables and API without maintaining duplicate data.

**Why:** The translator was consolidated into its official motor; duplicate tables can drift, while moving application imports to the legacy package would reverse that boundary.

**How to apply:** When extending translation layers, add data to the official motor and test its API plus object identity and behavior through legacy imports.
