# TikTok Connector Flow

## Goal

Build `fsd_tiktokshop_connector` as a mock-first Odoo connector that can be developed before the team has a real TikTok Shop seller account.

## Integration strategy

The first milestone should prove connector architecture, not real connectivity.

That means:

- We model TikTok API domains and request contracts first.
- We implement a transport abstraction with `mock` and `live` modes.
- We store fixtures that resemble official TikTok request and response bodies.
- We wire Odoo business flow against those fixtures first.
- We defer real credential setup and payload tuning until the module structure is stable.

## High-level flow

1. User creates a TikTok app in Partner Center.
2. User configures scopes and redirect URI.
3. Odoo connector stores app credentials in system settings.
4. Seller authorizes the app.
5. Connector exchanges auth result for token material.
6. Connector calls `Get Authorized Shops`.
7. Connector stores shop linkage using `shop_cipher` and related metadata.
8. Scheduler or manual action pulls products.
9. Scheduler or manual action pulls orders.
10. Warehouse action pushes shipment updates back to TikTok.
11. Webhook listener receives order or fulfillment events.
12. Connector updates Odoo records and schedules reconciliation if needed.

## Mock-first phases

## Phase 1: contracts only

Deliverables:

- API client interfaces
- signer service interface
- mock transport
- fixture files for auth, shops, products, orders, packages, webhooks
- mapping layer from TikTok payloads to Odoo-friendly DTOs

Success criteria:

- No real HTTP calls required
- Unit tests can exercise the full flow from shop onboarding to order import

## Phase 2: Odoo integration skeleton

Deliverables:

- connector configuration model
- shop binding model
- sync job model or cron hooks
- log model for request and response traces
- manual actions for `Test connection`, `Sync products`, `Sync orders`, `Push shipment`

Success criteria:

- Users can click through connector flows in Odoo using mock data
- Error handling and state transitions are visible in UI

## Phase 3: limited live mode

Deliverables:

- live HTTP transport
- real signing implementation
- real authorization callback handling
- real shop discovery

Success criteria:

- Can connect one sandbox or development shop
- Can validate signature and token handling

## Phase 4: production-hardening

Deliverables:

- webhook registration
- webhook verification and replay handling
- pagination and delta-sync
- idempotency protection
- retry policy and backoff

Success criteria:

- Safe repeated syncs
- Recoverable transient failures
- No duplicate orders or shipments

## Proposed module shape

Suggested folder plan:

```text
customaddons/fsd_tiktokshop_connector/
├── __init__.py
├── __manifest__.py
├── docs/
│   ├── tiktok_api_matrix.md
│   └── tiktok_connector_flow.md
├── models/
│   ├── __init__.py
│   ├── tiktok_connector.py
│   ├── tiktok_shop.py
│   ├── sale_order.py
│   └── product_template.py
├── services/
│   ├── __init__.py
│   ├── tiktok_client.py
│   ├── signer.py
│   ├── mock_transport.py
│   └── live_transport.py
├── data/
│   └── ir_cron_data.xml
├── security/
│   └── ir.model.access.csv
├── views/
│   ├── tiktok_connector_views.xml
│   ├── tiktok_shop_views.xml
│   └── sale_order_views.xml
└── tests/
    ├── __init__.py
    ├── test_signer.py
    ├── test_order_mapping.py
    └── test_mock_sync.py
```

## Core business flows

## 1. App setup flow

- Admin enters `app_key`, `app_secret`, base URL mode, and webhook endpoint.
- Connector validates that required scopes are configured.
- In mock mode, the validation is local-only and uses fixture-backed responses.

## 2. Shop authorization flow

- Admin clicks `Authorize shop`.
- Odoo builds the TikTok authorization URL.
- Seller completes consent in TikTok.
- Odoo callback stores token data.
- Odoo then calls `Get Authorized Shops`.
- Connector stores shop linkage records and current authorization state.

## 3. Product sync flow

- Job calls Search Products with pagination filters.
- For each product ID, connector optionally calls Get Product detail.
- Connector maps TikTok products into Odoo product templates and variants.
- Raw payload is stored for audit.

## 4. Order sync flow

- Job calls Get Order List using a moving time window.
- For each order ID, connector calls Get Order Detail.
- Connector creates or updates sale orders.
- Package references are persisted for later fulfillment writeback.

## 5. Fulfillment push flow

- Warehouse validates picking or shipping action in Odoo.
- Connector resolves package context from stored TikTok references.
- Connector calls Ship Package or Update Package Shipping Info depending on flow.
- Response is logged and reflected on the order or delivery record.

## 6. Webhook flow

- Connector registers shop webhook subscriptions.
- TikTok sends HTTPS events to Odoo controller endpoint.
- Endpoint validates source and signature rules once implemented.
- Event is persisted before processing.
- Background job applies idempotent business updates.

## Design decisions

- Use polling first, webhook second.
- Keep every API call idempotent from the Odoo side.
- Save TikTok identifiers separately from Odoo record ids.
- Track sync checkpoints per shop and per domain.
- Never mix signing logic with business mapping code.
- Keep mock fixtures versioned alongside tests.

## Risks to isolate early

- Signature mismatches
- Scope approval gaps
- Differences between shop types or markets
- Pagination and time-window edge cases
- Split shipments and package-level updates
- Webhook duplication and out-of-order events

## Immediate next step after these docs

Create the initial module skeleton with:

1. `__manifest__.py`
2. `services/` with signer and mock transport
3. connector settings model
4. shop binding model
5. tests for authorized shops, order list, and ship package mock flows
