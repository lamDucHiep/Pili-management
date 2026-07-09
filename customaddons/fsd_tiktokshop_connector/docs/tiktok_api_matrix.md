# TikTok Shop API Matrix

## Scope and status

- Module target: `customaddons/fsd_tiktokshop_connector`
- Integration style: mock-first
- Real TikTok Shop seller account dependency: not required for the first development phase
- Primary doc set reviewed: TikTok Shop Partner Center official docs and TikTok Shop public Postman workspace

## Checklist

- [x] Read TikTok Shop API Concepts / Overview
- [x] Read Authorization Overview
- [x] Read Sign your API request
- [x] Read Get Authorized Shops
- [x] Read Products API Overview
- [x] Read Orders API Overview
- [x] Read Fulfillment / Package APIs
- [x] Read Webhook docs
- [x] Reviewed TikTok Shop Open API public Postman workspace and sample requests
- [x] Wrote required API notes into this file
- [x] Confirmed connector can be developed mock-first before a real TikTok account is available

## Official sources

- API Concepts Overview: https://partner.tiktokshop.com/docv2/page/tts-api-concepts-overview
- Developer Guide: https://partner.tiktokshop.com/docv2/page/tts-developer-guide
- Authorization Overview: https://partner.tiktokshop.com/docv2/page/authorization-overview-202407
- Sign your API request: https://partner.tiktokshop.com/docv2/page/sign-your-api-request
- Methods and endpoints: https://partner.tiktokshop.com/docv2/page/methods-and-endpoints
- Access scope: https://partner.tiktokshop.com/docv2/page/access-scope
- Get Authorized Shops: https://partner.tiktokshop.com/docv2/page/get-authorized-shops
- Products API Overview: https://partner.tiktokshop.com/docv2/page/products-api-overview
- Orders API Overview: https://partner.tiktokshop.com/docv2/page/650b1b4bbace3e02b76d1011
- Fulfillment API Overview: https://partner.tiktokshop.com/docv2/page/650b2044f1fd3102b93c9178
- Logistics API Overview: https://partner.tiktokshop.com/docv2/page/logistic-api-overview
- Webhooks Overview: https://partner.tiktokshop.com/docv2/page/tts-webhooks-overview
- Webhook Configuration Guide: https://partner.tiktokshop.com/docv2/page/configuration-guide
- Update Shop Webhook: https://partner.tiktokshop.com/docv2/page/update-shop-webhook
- Delete Shop Webhook: https://partner.tiktokshop.com/docv2/page/delete-shop-webhook
- Public Postman workspace overview: https://www.postman.com/tiktok-shop-open/tiktok-shop-public-workspace/overview
- Public Postman collection: https://www.postman.com/tiktok-shop-open/tiktok-shop-public-workspace/collection/zy4oj7h/tiktok-shop-open-api
- Public Postman docs: https://www.postman.com/tiktok-shop-open/tiktok-shop-public-workspace/documentation/zy4oj7h/tiktok-shop-open-api

## Confirmed platform concepts

- TikTok Shop Open API is organized by domains such as authorization, product, order, fulfillment, logistics, shop, finance, and webhooks.
- Official endpoint host shown in TikTok docs is `https://open-api.tiktokglobalshop.com`.
- TikTok docs show versioned endpoints, with `202309` appearing across the seller-facing APIs reviewed.
- Authorization is scope-based. Access scope approval must be enabled on the app before seller authorization can succeed.
- Seller-facing calls require an access token and shop context after authorization.
- TikTok requires request signing. The signature process uses sorted parameters and the request path, and the docs explicitly note that some body parameters may also be part of the signature flow for certain endpoints.

## What we should build first

The connector should prioritize stable seller workflows:

1. App authorization and shop linking
2. Product pull from TikTok Shop into Odoo
3. Order pull from TikTok Shop into Odoo
4. Fulfillment push from Odoo back to TikTok Shop
5. Webhook ingestion for order and fulfillment status changes

## API matrix

| Domain | API / doc | Endpoint or operation | Required for v1 | Why we need it | Notes |
|---|---|---|---|---|---|
| Core | Methods and endpoints | Base host + versioning rules | Yes | Centralize URL builder | Docs show `https://open-api.tiktokglobalshop.com/.../202309/...` |
| Core | Sign your API request | Signature generation | Yes | Every signed request depends on this | Implement as isolated signer service with test vectors |
| Auth | Authorization Overview | Seller auth flow | Yes | App-to-shop linking | Needs app scopes and approved redirect flow |
| Auth | Get Authorized Shops | `GET /authorization/202309/shops` | Yes | Discover connected shops and obtain `shop_cipher` | Explicitly called out by docs |
| Auth | Access scope | Scope review | Yes | Ensure requested APIs are actually usable | Map each connector feature to scopes |
| Product | Products API Overview | Domain overview | Yes | Product sync design | Supports create, edit, delete, retrieve |
| Product | Search Products | `POST /product/202309/products/search` | Yes | Initial catalog import and delta scan | Official page found |
| Product | Get Product | `GET /product/202309/products/{product_id}` | Yes | Detailed product mapping | Official page found |
| Product | Create Product | `POST /product/202309/products` | Later | Push Odoo products to TikTok | Defer until pull path is stable |
| Product | Edit Product | `PUT /product/202309/products/{product_id}` | Later | Product updates from Odoo | Defer |
| Product | Update Price | Product price update | Later | Odoo-led pricing sync | Defer |
| Product | Update Inventory | Product stock update | Later | Odoo-led stock sync | Defer |
| Order | Orders API Overview | Domain overview | Yes | Order sync design | Orders API provides list and detail retrieval |
| Order | Get Order List | `POST /order/202309/orders/search` | Yes | Poll new/updated orders | Official page found |
| Order | Get Order Detail | Order detail API | Yes | Full order import into Odoo | Includes status, address, payment, tax according to docs |
| Fulfillment | Fulfillment API Overview | Domain overview | Yes | Shipping feedback from Odoo | Covers seller fulfillment paths |
| Fulfillment | Get Package Detail | Package detail API | Yes | Resolve package state before updates | Official page found |
| Fulfillment | Ship Package | `POST /fulfillment/202309/packages/{package_id}/ship` | Yes | Main shipping action from Odoo | Official page found |
| Fulfillment | Batch Ship Packages | Batch ship API | Later | Throughput optimization | Defer until single package flow is solid |
| Fulfillment | Update Package Shipping Info | Package shipping update API | Yes | Tracking correction and carrier updates | Docs mention 72-hour update window |
| Fulfillment | Get Package Shipping Document | Package label / packing slip URL | Later | Optional warehouse workflows | Useful but not day-1 critical |
| Fulfillment | Update Package Delivery Status | Delivery status API | Later | Advanced fulfillment sync | Defer |
| Fulfillment | Mark Package As Shipped | Shipping confirmation API | Maybe | Alternative fulfillment path depending on shop mode | Validate against chosen fulfillment model |
| Logistics | Logistics API Overview | Warehouses, delivery options, providers | Maybe | Needed if shipping provider mapping is required | Pull in after package flow validation |
| Webhook | Webhooks Overview | Event delivery model | Yes | Reduce polling and improve timeliness | HTTPS listener required |
| Webhook | Configuration Guide | Webhook setup flow | Yes | App and shop webhook activation | Docs mention webhook log tooling |
| Webhook | Update Shop Webhook | Create or update topic subscription | Yes | Register shop-level webhook target | Official page found |
| Webhook | Get Shop Webhooks | Read active subscriptions | Yes | Audit and repair subscriptions | Mentioned in webhook docs navigation |
| Webhook | Delete Shop Webhook | Remove subscription | Later | Cleanup and reinstall scenarios | Not needed for first build |

## Minimum scopes to request

These should be validated in Partner Console before coding against real shops.

| Feature | Likely scope |
|---|---|
| Authorized shop listing | authorization-related app access |
| Read products | `seller.product.basic` |
| Read orders | seller order scope |
| Fulfillment writeback | `seller.fulfillment` |
| Webhook setup | shop webhook management scope |

Notes:

- `seller.product.basic` is explicitly shown on the Search Products page snippet.
- `seller.fulfillment` is explicitly shown on the Update Package Shipping Info page snippet.
- The exact scope names for orders and webhook management should be rechecked inside Partner Console because the public search snippets do not expose every scope label.

## Mock-first implementation decision

We can and should start without a real TikTok account.

Reasons:

- Official docs and public Postman collection already define the high-level request shapes and endpoint inventory.
- Auth, signing, shop discovery, order pull, product pull, and fulfillment writeback can all be designed behind interfaces.
- The risky parts are mostly payload fidelity and signature correctness, both of which are good candidates for fixture-driven tests.
- TikTok provides a documented test-token flow and development shop guidance, which suggests a staged integration model rather than requiring production credentials from day 1.

## Mock data plan

Create connector code against these mocked contracts first:

| Capability | Mock contract |
|---|---|
| Auth callback | Fake authorization response with code, shop identifiers, token metadata |
| Authorized shops | Fixture list with 1 to 3 shops and `shop_cipher` values |
| Product search | Paginated fixture with active and inactive products |
| Product detail | One fixture per product type or variant pattern |
| Order search | Paginated fixture with multiple order statuses |
| Order detail | Full payload fixture with lines, addresses, taxes, payment, package references |
| Package detail | Fixture showing carrier, tracking, package status |
| Ship package | Success and validation-error responses |
| Webhook | Signed sample events for order change and package change |

## Recommended v1 endpoint set

Implement these first in the connector client:

1. Signature helper
2. Authorized shops
3. Search products
4. Get product detail
5. Get order list
6. Get order detail
7. Get package detail
8. Ship package
9. Update package shipping info
10. Update shop webhook
11. Get shop webhooks

## Postman notes

- TikTok Shop maintains a public Postman workspace named `TikTok Shop Public Workspace`.
- The public collection named `TikTok Shop Open API` exposes sample requests grouped by domains including `Auth`, `Product`, `Order`, `Logistics`, `Shop`, and `Finance`.
- Public Postman pages confirm there are ready-to-use sample requests for `Get Order Detail` and other APIs, which is enough for us to mirror request composition into mock fixtures before we have working credentials.
- If the team wants a local artifact later, export the collection JSON manually from Postman UI after signing in, then store a sanitized copy outside production secrets.

## Known unknowns

- Exact OAuth callback payload fields were not fully visible from search snippets.
- Exact signature algorithm details should be revalidated directly against the official signing page when implementing the signer.
- Exact order and webhook scope names should be confirmed in Partner Console.
- Some webhook pages and API pages are JS-rendered, so this matrix intentionally separates confirmed items from implementation assumptions.

## Implementation guidance for the upcoming module

- Keep HTTP client, signer, DTO mapping, and Odoo models separate.
- Build a `mock` transport first, then swap to `requests` or Odoo HTTP transport later.
- Store raw inbound and outbound payloads for debugging.
- Add golden tests for signature generation and payload mapping.
- Start with import and fulfillment flows before attempting full product push.
