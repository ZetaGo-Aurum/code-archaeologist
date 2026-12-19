# Demo Shop

A small sample application used to exercise Code Archaeologist's analyzers.
It is intentionally imperfect: it contains one circular import, an unused
module, an unused import and a few high-complexity functions.

## Layout

- `shopapp/api/` — HTTP endpoints (presentation layer)
- `shopapp/services/` — business logic (application layer; `billing.py` and `order_service.py` import each other)
- `shopapp/repositories/` — storage adapters (data layer)
- `shopapp/models.py` — domain entities
- `shopapp/utils.py` — legacy helpers that are not imported anywhere
- `tests/` — pytest tests

## Run tests

```bash
pytest
```
