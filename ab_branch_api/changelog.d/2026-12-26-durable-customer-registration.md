# Current changes before commit:

- Save customer registration requests and the delivery flag on Branch before contacting Central.
- Keep requests when Central cannot confirm; expose read-only status by the original token.
- Import only the confirmed customer ID through the installed replication service. Replication retries do not register a second customer.

Files changed:
- `README.md`
- `models/native_v2.py`
- `models/routing.py`
- `changelog.d/2026-12-26-durable-customer-registration.md`
