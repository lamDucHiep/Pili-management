# TikTok Shop Connector

Target Odoo version: `Odoo 19`

## Overview

`fsd_tiktokshop_connector` is a production-oriented Odoo 19 connector for TikTok Shop Open API.

The module currently covers:

* OAuth authorization and shop discovery
* TikTok shop/account sync
* Category sync
* Category attribute sync
* Category rule sync
* Warehouse sync
* Product binding preparation in Odoo
* Product export as draft
* Product publish to TikTok
* Product update on TikTok
* Product status sync from TikTok to Odoo
* Separate inventory sync
* Separate price sync
* Product import from TikTok into the Odoo binding layer
* Order sync from TikTok into Odoo sales orders by polling
* Mock client flow for local development and testing

The module does not currently overwrite Odoo product master data during import.

## Implemented Models

Core connector models:

* `tiktok.shop.config`
* `tiktok.shop`
* `tiktok.api.log`

Catalog metadata models:

* `tiktok.category`
* `tiktok.attribute`
* `tiktok.attribute.value`
* `tiktok.category.rule`
* `tiktok.warehouse`

Odoo to TikTok listing models:

* `tiktok.product.binding`
* `tiktok.sku.binding`
* `tiktok.product.attribute.line`
* `tiktok.sales.attribute.mapping`
* `tiktok.product.image`

TikTok to Odoo import models:

* `tiktok.product.import.batch`
* `tiktok.product.import.line`
* `tiktok.order.binding`
* `tiktok.order.line.binding`

## Current Functional Scope

### 1. Authorization and shop sync

Implemented:

* OAuth callback handling
* Token exchange
* Token refresh
* Authorized shop discovery
* Idempotent upsert of TikTok shops into Odoo
* Safe request and response logging

Notes:

* Sensitive values such as access tokens, refresh tokens, secrets, and signatures are masked from logs.
* Mock mode and real mode share the same service-layer contract.

### 2. Catalog metadata sync

Implemented:

* Category sync via TikTok `product/202309`
* Category attribute sync
* Category rule sync
* Warehouse sync
* Raw payload storage for debugging
* Soft deactivation of stale synced metadata instead of hard delete

Notes:

* Warehouse linkage to Odoo warehouse or Odoo stock location remains manual by design.
* Synced TikTok metadata is treated as the source of truth for listing validation inside the addon.

### 3. Odoo to TikTok product binding lifecycle

Implemented:

* One `tiktok.product.binding` per `shop + product.template`
* One `tiktok.sku.binding` per active Odoo variant inside the binding
* Sales attribute mapping between Odoo variant attributes and TikTok sales attributes
* Product attribute mapping for required non-sales TikTok attributes
* Listing validation before export or publish
* Image preparation from Odoo product images
* Image upload to TikTok
* Create payload preview for debugging
* Draft export using `save_mode = AS_DRAFT`
* Publish flow for new live product creation
* Publish flow for existing draft activation
* Update flow for existing TikTok products using partial edit
* Product status sync from TikTok back into Odoo
* Persistence of returned `tiktok_product_id` and `tiktok_sku_id`
* Debug storage of last payload and last response

Binding fields now track:

* `state`
* `sync_status`
* `tiktok_raw_status`
* `tiktok_audit_status`
* `tiktok_reject_reason`
* `last_sync_at`
* `last_export_at`
* `last_update_at`
* `last_status_sync_at`
* `last_error_message`
* `last_error_code`
* `last_payload_json`
* `last_response_json`

Normalized product binding states:

* `draft`
* `pending_review`
* `active`
* `seller_deactivated`
* `platform_deactivated`
* `rejected`
* `deleted`
* `sync_error`

Normalized binding sync statuses:

* `not_synced`
* `synced`
* `need_update`
* `error`

Notes:

* Existing draft export flow is preserved.
* `Publish to TikTok` does not create duplicates when the binding already has a TikTok product.
* If the binding already points to a draft product, the module attempts draft activation instead of creating a new product.
* Update intentionally does not sync inventory or price because TikTok handles those with separate APIs in this module.

### 4. Product publish flow

Supported actions:

* `Export as Draft`
* `Publish to TikTok`
* `Update TikTok Product`
* `Sync Status`

Current publish behavior:

1. Validate the Odoo listing data.
2. Ensure listing images are prepared and uploaded.
3. Build the TikTok payload from binding data.
4. If no `tiktok_product_id` exists:
   * create a live product on TikTok
   * save returned `tiktok_product_id`
   * map returned SKU identifiers
5. If a binding already points to a TikTok draft:
   * fetch product status
   * activate the existing draft when supported by the API flow
6. Save response payload, timestamps, and normalized state in Odoo.

Expected results after publish:

* `pending_review` when TikTok accepts the product but still audits it
* `active` when TikTok marks it live immediately
* `draft` when the flow intentionally saves draft only

### 5. Product update flow

Implemented behavior:

* Update is only allowed when the binding already has `tiktok_product_id`.
* The module reads the current TikTok status before updating.
* Update is blocked for states such as:
  * rejected
  * deleted
  * platform deactivated
  * under review
* The module rebuilds the payload from Odoo and compares it with `last_payload_json`.
* If there are no changes, the update call is skipped.
* If there are changes, the module uses partial edit and then syncs status again.

Important update rules:

* Price and inventory are excluded from this product update flow.
* If seller SKU structure changes after the product is already bound, the module asks for manual intervention instead of sending an unsafe update.
* A successful update can move the binding back to `pending_review` if TikTok re-audits the product.

### 6. Product status sync

Implemented:

* Manual action `Sync Status`
* Service-level product status parsing
* Mapping from TikTok response to normalized Odoo binding state
* Storage of:
  * raw status
  * audit status
  * reject reason
  * last response
  * status sync timestamp
* SKU identifier refresh when TikTok returns SKU data

Implemented optional cron:

* model method: `cron_sync_tiktok_product_statuses()`
* sync targets:
  * `pending_review`
  * `draft`
  * `sync_error`
* config fields on `tiktok.shop.config`:
  * `enable_product_status_sync`
  * `product_status_sync_batch_size`

Notes:

* Cron is created inactive by default.
* Polling is supported and does not require webhook usage for product status in the current module flow.

### 7. Separate inventory and price sync

Implemented:

* Button-based inventory sync from Odoo to TikTok
* Button-based price sync from Odoo to TikTok
* Sync state tracking per SKU binding
* Last synced quantity and last synced price storage
* Pending override support for manual quantity and price before sync
* Auto-fill of initial quantity from current Odoo stock
* Auto-fill of initial price from current Odoo sale price
* Auto-fill of default TikTok warehouse on SKU binding generation

Notes:

* Inventory and price sync are intentionally separate actions.
* Sync is skipped when the value is unchanged unless forced.
* Currency currently follows the Odoo company or binding currency used by the product binding.
* Automatic currency conversion is not enabled.

### 8. TikTok to Odoo product import

Implemented:

* Shop action `Import Products`
* Product import batch summary tracking
* Product import line tracking for debug and manual mapping
* Search Products API usage
* Get Product API usage
* Binding lookup by `shop_id + tiktok_product_id`
* SKU lookup priority:
  * existing `shop_id + tiktok_sku_id`
  * `seller_sku -> product.product.default_code`
  * fallback `barcode -> product.product.barcode`
* Automatic binding creation when all imported SKUs match one Odoo template with confidence
* Manual mapping flow for unmatched or ambiguous SKUs
* Idempotent re-import without duplicate product binding or SKU binding creation
* Raw product and raw SKU data storage on import lines

Notes:

* Import does not auto-create missing Odoo products or variants.
* Import does not overwrite Odoo product name, description, price, stock, image, or category.
* TikTok `product_id` and `sku_id` become the source of truth after successful binding.

### 9. TikTok to Odoo order sync

Implemented:

* Manual action `Sync Orders Now` on TikTok shop
* Polling order list from TikTok Order API
* Order detail fetch before processing
* `tiktok.order.binding` per `shop + tiktok_order_id`
* `tiktok.order.line.binding` per imported TikTok order line
* Idempotent create or update of `sale.order`
* Order line mapping through `tiktok.sku.binding`
* Fallback seller SKU lookup only inside the same shop binding layer
* Customer resolution from TikTok shipping data or default customer config
* Optional auto-confirm of draft sale orders for `AWAITING_SHIPMENT`
* Automatic confirmation for progressed TikTok states such as `PARTIALLY_SHIPPING`, `IN_TRANSIT`, `DELIVERED`, and `COMPLETED`
* Draft-order cancellation when TikTok order is cancelled
* Raw payment, price, package, address, and full order JSON storage for debugging
* Per-order error capture without killing the whole polling batch
* Cron-based polling support

Binding states currently used for orders:

* `unpaid`
* `on_hold`
* `awaiting_shipment`
* `partially_shipping`
* `in_transit`
* `delivered`
* `completed`
* `cancelled`
* `error`

Order sync statuses:

* `draft`
* `synced`
* `updated`
* `error`
* `ignored`

Notes:

* The current task does not push fulfillment, shipping label, mark-shipped, refund, or return data back to TikTok.
* Polling is implemented first; webhook is not required for the current order flow.
* Product matching is intentionally strict at order-import time to avoid mapping a TikTok order line to the wrong Odoo variant from unrelated master data.

## Matching Rules

### Product-level import matching

Priority:

1. Existing product binding by `shop_id + tiktok_product_id`
2. SKU-based match through imported TikTok SKUs

Auto-bind happens only when:

* every TikTok SKU matches one Odoo variant safely
* all matched variants belong to the same Odoo `product.template`

The module does not auto-match by title.

### SKU-level import matching

Priority:

1. Existing SKU binding by `shop_id + tiktok_sku_id`
2. `seller_sku == product.product.default_code`
3. `barcode == product.product.barcode`
4. Manual mapping

The module refuses automatic match when:

* `seller_sku` is empty and no safe barcode fallback exists
* one seller SKU matches multiple Odoo variants
* one barcode matches multiple Odoo variants
* imported SKUs point to multiple different Odoo templates

## TikTok API Coverage

Product-related service coverage currently includes:

* `create_product`
* `edit_product`
* `partial_edit_product`
* `get_product`
* `activate_product`
* `deactivate_product`
* `delete_product`
* `recover_product`
* `parse_product_status`

Order-related service coverage currently includes:

* `search_orders`
* `get_order_detail`
* `parse_order_list_response`
* `parse_order_detail_response`
* `map_tiktok_order_status`
* `build_order_search_params`
* `sync_orders_for_shop`
* `sync_existing_order_binding`
* `reprocess_order_binding`
* `create_sale_order_for_binding`

The service layer normalizes:

* TikTok API error
* validation error
* network error
* auth error
* rate limit error

## Current UI

### TikTok shop form

Available actions:

* `Sync Categories`
* `Sync Category Attributes`
* `Sync Category Rules`
* `Sync Warehouses`
* `Import Products`
* `Sync Orders Now`

Smart buttons:

* `Product Bindings`
* `Import Batches`
* `Need Mapping`
* `Orders`

Shop config fields for product status polling:

* `Enable Product Status Sync`
* `Product Status Sync Batch Size`

Shop order sync fields:

* `order_sync_enabled`
* `order_sync_from_date`
* `last_order_sync_at`
* `order_sync_batch_size`
* `order_sync_status_filter`
* `default_order_warehouse_id`
* `default_customer_id`
* `create_customer_from_tiktok_order`
* `auto_confirm_sale_order`
* `auto_create_invoice`
* `auto_create_delivery`

### TikTok product binding

Available actions:

* `Generate SKU Bindings`
* `Generate Attribute Lines`
* `Validate Mapping`
* `Validate for Export`
* `Prepare Images`
* `Upload Images`
* `Preview Create Payload`
* `Export as Draft`
* `Publish to TikTok`
* `Update TikTok Product`
* `Sync Status`
* `Sync Inventory`
* `Sync Price`
* `Reset Mapping`

Visible lifecycle and debug fields:

* `tiktok_product_id`
* `tiktok_title`
* `state`
* `sync_status`
* `tiktok_status`
* `audit_status`
* `tiktok_raw_status`
* `tiktok_audit_status`
* `tiktok_reject_reason`
* `last_sync_at`
* `last_export_at`
* `last_update_at`
* `last_status_sync_at`
* `last_error_message`
* `last_error_code`
* `last_payload_json`
* `last_response_json`
* `import_state`
* `last_import_at`

### TikTok SKU binding

Visible sync and import fields:

* `tiktok_sku_id`
* `seller_sku`
* `barcode`
* `tiktok_warehouse_id`
* `initial_quantity`
* `initial_price`
* `current_odoo_qty`
* `current_odoo_price`
* `inventory_sync_state`
* `price_sync_state`
* `last_sync_at`
* `last_error_message`
* `import_state`

### Product import UI

Available menus:

* `TikTok Shop / Products / Product Bindings`
* `TikTok Shop / Products / SKU Bindings`
* `TikTok Shop / Products / Import Batches`
* `TikTok Shop / Products / Import Lines`
* `TikTok Shop / Orders / TikTok Orders`

Manual mapping is done from `Import Lines` by:

1. opening a line in state `need_mapping`
2. selecting `matched_product_tmpl_id`
3. selecting `matched_product_id`
4. clicking `Apply Mapping`

## Mock Mode

Mock mode is available through the shop configuration client mode.

Current mock coverage includes:

* authorization
* token refresh
* authorized shops
* categories
* category attributes
* category rules
* warehouses
* product search
* product detail
* create product draft
* create live product
* activate product draft
* partial edit product
* inventory update
* price update
* order search
* order detail

Current mock product import fixture:

* `prod_001`
* title: `Chan vay xe ta, 2 lop - Mock Import`
* 12 SKUs using seller SKUs and barcodes aligned with the Odoo variants of `Chan vay xe ta, 2 lop` for automatic mapping tests

## Testing

Automated coverage currently includes:

* model smoke tests
* API client tests
* OAuth tests
* shop binding tests
* category listing tests
* catalog metadata sync tests
* product binding tests
* product publish and update tests
* TikTok service tests
* product import tests
* order sync tests

Important product lifecycle test coverage includes:

* publish product without existing TikTok product
* publish existing draft without creating duplicate
* update product when payload changes
* skip update when payload is unchanged
* persist error state after API failure
* status mapping for:
  * draft
  * pending review
  * active
  * rejected
  * seller deactivated
  * platform deactivated
  * deleted

Important import test coverage includes:

* match by `seller_sku`
* fallback match by `barcode`
* duplicate SKU ambiguity detection
* multi-template ambiguity detection
* idempotent re-import
* manual mapping
* continue batch after one product error

Important order sync test coverage includes:

* import new order into `sale.order`
* idempotent re-sync without duplicate order creation
* cancellation mapping from TikTok to Odoo draft sale order
* confirmed sale order protection against line overwrite
* pagination over multiple order pages
* strict SKU-binding mapping failures without crashing the batch

## Local Upgrade Command

For the current Docker development setup:

```bash
docker exec pili-mgt-odoo-local odoo -d pili_mgt_dev -u fsd_tiktokshop_connector --stop-after-init --addons-path=/usr/lib/python3/dist-packages/odoo/addons,/mnt/extra-addons --db_host=db --db_port=5432 --db_user=odoo --db_password=odoo --without-demo=True
```

## Local Test Command

For the current Docker development setup:

```bash
docker exec pili-mgt-odoo-local odoo -d pili_mgt_dev -u fsd_tiktokshop_connector --test-enable --test-tags /fsd_tiktokshop_connector --stop-after-init --http-port=8079 --addons-path=/usr/lib/python3/dist-packages/odoo/addons,/mnt/extra-addons --db_host=db --db_port=5432 --db_user=odoo --db_password=odoo --without-demo=True
```

## Local Restart Command

Restart the web process after Python, XML, menu, or view changes:

```bash
docker restart pili-mgt-odoo-local
```

## Current Limitations

Not implemented yet:

* Product status webhook
* Auto-create Odoo product from unmatched TikTok product
* Promotion handling
* Automatic currency conversion
* Automatic warehouse mapping
* Fulfillment outbound to TikTok
* Order webhook intake
* Return or refund sync
* Shipping label flow
* Full region-specific branching for product lifecycle edge cases

TikTok API notes that may still depend on region or account capability:

* draft activation behavior
* audit timing and review transitions
* whether a given product can be updated in a specific moderation state
* exact behavior of deactivate, delete, and recover flows in all regions

## Recommended Manual Test Flow

### Export draft

1. Open an Odoo product template.
2. Create or open a TikTok product binding.
3. Select TikTok shop and TikTok category.
4. Complete required product attribute mapping and sales attribute mapping.
5. Generate SKU bindings.
6. Validate mapping.
7. Prepare images and upload images.
8. Export as draft.
9. Confirm `tiktok_product_id` and `tiktok_sku_id` are stored.
10. Confirm binding state becomes `draft`.

### Publish product

1. Open a validated TikTok product binding.
2. Confirm images are uploaded.
3. Click `Publish to TikTok`.
4. If the binding has no `tiktok_product_id`, confirm a live product is created.
5. If the binding already points to a draft, confirm the connector activates that draft instead of creating a duplicate.
6. Confirm `state`, `sync_status`, `last_export_at`, and `last_response_json` update.

### Update product

1. Open an existing TikTok product binding with `tiktok_product_id`.
2. Change a supported field in the binding, such as title, description, mapping, or package data.
3. Click `Update TikTok Product`.
4. Confirm the connector skips the API call when there are no real payload changes.
5. Confirm a real change updates `last_update_at`, `last_payload_json`, and `last_response_json`.
6. Confirm products sent back for review move to `pending_review`.

### Sync status

1. Open an existing TikTok product binding with `tiktok_product_id`.
2. Click `Sync Status`.
3. Confirm `state`, `tiktok_raw_status`, `tiktok_audit_status`, `tiktok_reject_reason`, and `last_status_sync_at` refresh.
4. Optionally enable cron on the shop config and confirm only target states are polled.

### Inventory and price sync

1. Open an existing synced TikTok product binding.
2. Confirm each active SKU binding has `tiktok_sku_id`.
3. Adjust pending quantity or pending price if needed.
4. Run `Sync Inventory` or `Sync Price`.
5. Confirm sync state and last synced values update.

### Import products

1. Open a TikTok shop in mock mode or with a real authorized shop.
2. Click `Import Products`.
3. Open the generated import batch or import lines.
4. Confirm safe matches create or update:
   * one `tiktok.product.binding`
   * matching `tiktok.sku.binding` rows
5. Confirm unmatched rows stay in `need_mapping`.
6. Apply manual mapping where needed.
7. Re-run import and confirm no duplicate bindings are created.

### Sync orders

1. Open a TikTok shop and confirm it is authorized.
2. Configure `Order Sync` fields:
   * enable order sync
   * choose order sync start date
   * choose default warehouse
   * choose either default customer or customer creation from TikTok data
3. Confirm TikTok product and SKU bindings already exist for the products expected in incoming orders.
4. Click `Sync Orders Now`.
5. In the wizard, choose date range, status filter, limit, and whether to force update existing orders.
6. Run the wizard and confirm the summary reports created, updated, skipped, and errors.
7. Open `TikTok Shop / Orders / TikTok Orders`.
8. Confirm one `tiktok.order.binding` is created per TikTok order.
9. Confirm one linked `sale.order` is created when SKU mapping succeeds.
10. Confirm line bindings point to the expected Odoo variants through `tiktok.sku.binding`.
11. Re-run sync and confirm the same TikTok order does not create duplicate `sale.order`.
12. Cancel a TikTok draft order in mock or real test data, sync again, and confirm a draft Odoo sale order is cancelled.
