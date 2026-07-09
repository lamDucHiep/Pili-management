# AGENTS.md

## Role

You are a senior Odoo developer.

## Project

Create an Odoo module named:

```text
fsd_shopee_connector
```

The module connects Odoo with Shopee Open Platform.

Target Odoo version:

```text
Odoo 19
```

## Development Strategy

Use a **production/sandbox contract with parallel mock** development approach.

Shopee sandbox/production behavior and the latest Shopee Open Platform documentation define the integration contract. Mock mode exists to demonstrate and test the same capabilities without external network calls. Therefore:

* Design API payloads, response parsing, validation, and workflows from Shopee sandbox/production documentation first.
* Implement the real client and mock client in parallel for every supported Shopee capability.
* Mock mode must mirror what sandbox/production can already do; it must not invent behavior that the real integration does not support.
* Business logic must not depend on whether the active client is mock or real.
* Adding or improving a Shopee feature is not complete until the real client contract and the mock demo behavior are both updated.

## General Requirements

* Follow standard Odoo development conventions.
* Do not hardcode Shopee data.
* Clearly separate mock client and real client.
* Every API call must go through the service layer.
* Log request and response data.
* Handle errors clearly.
* The module must run successfully with mock data and keep the same business flow as sandbox/production.
* Prefer the latest Shopee Open Platform documentation and latest integration style.
* For any task related to Shopee APIs or Shopee integration behavior, check the latest Shopee Open Platform documentation before designing or changing the implementation.
* Do not call Shopee API directly from models, controllers, wizards, cron jobs, or views.
* Do not put business logic inside XML views.
* Every `.py` file must start with `# -*- coding: utf-8 -*-`.

## Architecture Rules

All Shopee communication must follow this flow:

```text
Odoo Model / Wizard / Cron / Controller
        ↓
Service Layer
        ↓
Shopee Client Interface
        ↓
Mock Client or Real Client
```

Expected structure:

```text
fsd_shopee_connector/
├── __init__.py
├── __manifest__.py
├── models/
├── services/
│   ├── __init__.py
│   ├── shopee_service.py
│   └── shopee_log_service.py
├── clients/
│   ├── __init__.py
│   ├── base_client.py
│   ├── mock_client.py
│   └── real_client.py
├── security/
├── views/
├── data/
├── tests/
└── README.md
```

## Client Rules

### Mock Client

The mock client is required.

It must:

* Return realistic Shopee-like data.
* Be deterministic where possible.
* Not depend on external network calls.
* Demo the same product sync, order sync, shop info, token flow, and error cases that sandbox/production client methods support.
* Use request and response shapes that match the real client contract.
* Be updated whenever the real client gains or changes a Shopee capability.
* Be selectable from configuration.

### Real Client

The real client must:

* Be isolated from business logic.
* Use the latest Shopee Open Platform documentation.
* Support sandbox and production environments through configuration.
* Share the same service-layer contract as the mock client.

Every API method in `ShopeeRealClient` must include:

* A request sample that matches the latest Shopee Open Platform documentation.
* A response sample that matches the latest Shopee Open Platform documentation.
* A unit test that validates the request payload schema before the method is considered complete.

## Service Layer Rules

All API-related logic must be placed in services.

The service layer is responsible for:

* Choosing mock client or real client.
* Calling Shopee client methods.
* Normalizing response data.
* Mapping Shopee data to Odoo models.
* Logging request and response.
* Handling errors.
* Returning clean result objects to models/wizards/controllers.

## Logging Rules

Every Shopee request and response must be logged.

Each log should include:

* Operation name
* Client type: mock or real
* Request payload
* Response payload
* Status: success or failed
* Error message, if any
* Related Odoo record, if applicable
* Execution datetime

Sensitive values must not be logged in plain text.

Do not log:

* Access token
* Refresh token
* Secret key
* Partner key
* Authorization signature

## Error Handling Rules

Errors must be explicit and readable.

Handle at least:

* Missing configuration
* Invalid credential
* API timeout
* Invalid response format
* Shopee business error response
* Mapping error
* Duplicate external ID
* Missing required Shopee field

Do not silently ignore exceptions.

Do not expose raw technical tracebacks to normal users.

## Configuration Rules

Shopee connection settings must be configurable from Odoo UI.

Required config fields should include:

* Shop name
* Shop ID
* Partner ID
* Partner key
* Client mode: mock or real
* API base URL
* Active flag
* Token fields if needed

Do not hardcode shop ID, partner ID, base URL, access token, or refresh token.

## Gate After Each Phase

After every development phase, run:

```bash
./odoo-bin -d test_db -i fsd_shopee_connector --stop-after-init
```

The module must not have these errors:

```text
ParseError
ValidationError
AccessError
External ID not found
Field does not exist
```

Then run module upgrade:

```bash
./odoo-bin -d test_db -u fsd_shopee_connector --stop-after-init
```

The upgrade must also pass without the same errors.

## Phase Completion Rule

A phase is not considered complete until:

1. The code is implemented.
2. The module installs successfully.
3. The module upgrades successfully.
4. No forbidden Odoo errors appear.
5. Mock mode can run without external Shopee environment and mirrors the implemented sandbox/production behavior.
6. The result is documented briefly in README or phase notes.

## Forbidden

Do not:

* Modify Odoo core modules.
* Hardcode Shopee credentials or shop data.
* Call Shopee API directly from models/controllers/wizards.
* Mix mock logic with real client logic.
* Put business logic in XML.
* Ignore install or upgrade errors.
* Continue to the next phase if the current phase gate fails.

## Output Expected From AI Agent

For each phase, the AI agent must provide:

* Files changed
* Main implementation summary
* How to test
* Install command result
* Upgrade command result
* Known limitations
* Next recommended phase
