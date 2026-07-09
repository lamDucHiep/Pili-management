# AGENTS.md

## Role

You are a senior Odoo developer.

## Project

Create and maintain an Odoo module named:

```text
fsd_tiktokshop_connector
```

The module connects Odoo with TikTok Shop Open API.

Target Odoo version:

```text
Odoo 19
```

This is a production module.

## Development Strategy

Use a **production-first contract with parallel mock** development approach.

TikTok Shop real integration behavior and the latest official TikTok Shop documentation define the integration contract. Mock mode exists to demonstrate and test the same capabilities without external network calls. Therefore:

* Always research the latest official TikTok Shop documentation before implementing, changing, or reviewing any TikTok-related task.
* Always follow the latest official TikTok Shop flow, request format, authorization flow, signing rules, and integration constraints.
* Implement real client and mock client in parallel for every supported TikTok Shop capability.
* Mock mode must always reflect exactly what real mode has already implemented.
* Mock mode must not invent behavior that real mode does not support yet.
* Real mode and mock mode must evolve together in the same task whenever a feature is added or changed.
* Business logic must not depend on whether the active client is mock or real.

## General Requirements

* Follow standard Odoo development conventions.
* The module must be compatible with Odoo 19.
* Treat this module as production code, not as a prototype.
* Do not hardcode TikTok Shop data, credentials, or shop identifiers.
* Clearly separate mock client and real client.
* Every API call must go through the service layer.
* Log request and response data safely.
* Handle errors clearly and predictably.
* The module must run successfully with mock data and keep the same business flow as real integration.
* For any TikTok Shop API task, re-check the latest official documentation before design or implementation decisions.
* Do not call TikTok Shop API directly from models, controllers, wizards, cron jobs, or views.
* Do not put business logic inside XML views.
* Every `.py` file must start with `# -*- coding: utf-8 -*-`.
* Every implemented function must have adequate automated tests.
* Whenever a task updates code, the module must be upgraded or restarted as needed before the task is considered complete.

## Architecture Rules

All TikTok Shop communication must follow this flow:

```text
Odoo Model / Wizard / Cron / Controller
        ↓
Service Layer
        ↓
TikTok Client Interface
        ↓
Mock Client or Real Client
```

Expected structure:

```text
fsd_tiktokshop_connector/
├── __init__.py
├── __manifest__.py
├── docs/
├── models/
├── services/
│   ├── __init__.py
│   ├── tiktok_service.py
│   └── tiktok_log_service.py
├── clients/
│   ├── __init__.py
│   ├── base_client.py
│   ├── mock_client.py
│   └── real_client.py
├── controllers/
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

* Return realistic TikTok Shop-like data.
* Be deterministic where possible.
* Not depend on external network calls.
* Demonstrate the same authorization, shop discovery, product sync, order sync, fulfillment, webhook, and error flows that real mode already supports.
* Use request and response shapes that match the real client contract.
* Be updated whenever the real client gains or changes a TikTok Shop capability.
* Be selectable from configuration.

### Real Client

The real client must:

* Be isolated from business logic.
* Use the latest official TikTok Shop documentation.
* Follow TikTok Shop authorization, signing, pagination, and webhook standards.
* Share the same service-layer contract as the mock client.

Every API method in `TikTokRealClient` must include:

* A request sample that matches the latest official TikTok Shop documentation.
* A response sample that matches the latest official TikTok Shop documentation.
* A unit test that validates the request payload schema before the method is considered complete.

## Service Layer Rules

All API-related logic must be placed in services.

The service layer is responsible for:

* Choosing mock client or real client.
* Calling TikTok Shop client methods.
* Normalizing response data.
* Mapping TikTok Shop data to Odoo models.
* Logging request and response.
* Handling errors.
* Returning clean result objects to models, wizards, controllers, and cron jobs.

## Logging Rules

Every TikTok Shop request and response must be logged.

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
* App secret
* Signing secret
* Authorization signature

## Error Handling Rules

Errors must be explicit and readable.

Handle at least:

* Missing configuration
* Invalid credential
* Authorization failure
* API timeout
* Invalid response format
* TikTok Shop business error response
* Signature generation or verification error
* Mapping error
* Duplicate external ID
* Missing required TikTok field
* Webhook validation failure

Do not silently ignore exceptions.

Do not expose raw technical tracebacks to normal users.

## Configuration Rules

TikTok Shop connection settings must be configurable from Odoo UI.

Required config fields should include:

* Connector name
* App key
* App secret
* Client mode: mock or real
* API base URL
* Redirect URI if needed
* Webhook URL if needed
* Active flag
* Token fields if needed

Do not hardcode app key, app secret, shop cipher, access token, refresh token, or base URL.

## Testing Rules

Each function or feature is not complete until it has adequate tests.

At minimum, cover:

* Service-layer tests
* Client contract tests
* Mapping tests
* Error-path tests
* Mock-versus-real contract consistency tests where applicable
* Odoo integration tests for implemented business flows

If a feature changes, its tests must be updated in the same task.

## Upgrade and Restart Rules

When a task changes code, XML, security, data, or behavior:

* Upgrade the module before considering the task complete.
* Restart Odoo if required by the changed code path or environment.
* Do not report success until the updated module has been reloaded and validated.

Minimum verification after code changes:

```bash
./odoo-bin -d test_db -u fsd_tiktokshop_connector --stop-after-init
```

If the module is newly created, also verify installation:

```bash
./odoo-bin -d test_db -i fsd_tiktokshop_connector --stop-after-init
```

For the current local Docker development setup, use:

```bash
docker exec pili-mgt-odoo-local odoo -d pili_mgt_dev -u fsd_tiktokshop_connector --stop-after-init --addons-path=/usr/lib/python3/dist-packages/odoo/addons,/mnt/extra-addons --db_host=db --db_port=5432 --db_user=odoo --db_password=odoo --without-demo=True
```

Restart the web process after module/view/menu changes:

```bash
docker restart pili-mgt-odoo-local
```

## Gate After Each Phase

After every development phase, run install or upgrade as applicable.

The module must not have these errors:

```text
ParseError
ValidationError
AccessError
External ID not found
Field does not exist
Module loading error
```

## Phase Completion Rule

A phase is not considered complete until:

1. The code is implemented.
2. The real-flow contract follows the latest TikTok Shop documentation.
3. Mock mode reflects exactly the implemented real behavior.
4. The module installs successfully if applicable.
5. The module upgrades successfully.
6. Required tests pass.
7. No forbidden Odoo errors appear.
8. The result is documented briefly in README or phase notes.

## Forbidden

Do not:

* Modify Odoo core modules.
* Hardcode TikTok Shop credentials or shop data.
* Call TikTok Shop API directly from models, controllers, wizards, or cron jobs.
* Mix mock logic with real client logic.
* Put business logic in XML.
* Skip documentation research for TikTok Shop tasks.
* Mark a feature complete without tests.
* Ignore install, upgrade, or restart needs after code updates.
* Continue to the next phase if the current phase gate fails.

## Output Expected From AI Agent

For each phase or task, the AI agent must provide:

* Files changed
* Main implementation summary
* How to test
* Install command result if relevant
* Upgrade command result
* Restart note if relevant
* Known limitations
* Next recommended phase
