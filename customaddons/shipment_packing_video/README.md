# Shipment Packing Video

## Overview

`shipment_packing_video` stores packing evidence videos and links them to Odoo deliveries and sales orders.

The module adds a dedicated model named `shipment.packing.video`, a menu under Inventory, and quick access from both:

- `stock.picking`
- `sale.order`

Its current scope is record management and back-office visibility. The module does not expose a custom controller or custom public API by itself.

## Main Features

- Store a video record with:
  - tracking code
  - related sale order
  - related picking
  - video file name
  - video URL
  - MIME type
  - file size
  - start time and end time
  - computed duration in seconds
  - recorded by user
  - source
  - API reference
  - note
- Show a `Packing Videos` menu in Inventory.
- Show a smart button on Sale Orders when linked videos exist.
- Show a smart button on Pickings when linked videos exist.
- Show a `Packing Videos` tab on Sale Orders and Pickings when linked videos exist.

## Data Model

Model: `shipment.packing.video`

Key behaviors:

- `name` is computed automatically from:
  - picking name first
  - then sale order name
  - then tracking code
- `duration_seconds` is computed from `end_time - start_time`
- records are ordered by newest first using `create_date desc, id desc`

Main fields:

- `tracking_code`: required
- `sale_order_id`: optional link to `sale.order`
- `picking_id`: optional link to `stock.picking`
- `video_filename`: required
- `video_url`: required
- `mimetype`
- `file_size`
- `start_time`
- `end_time`
- `duration_seconds`: computed
- `recorded_by_id`
- `source`: currently supports `employee_app`
- `api_reference`
- `note`

## User Interface

### Inventory Menu

The module adds:

- `Inventory > Packing Videos`

This action opens the list and form views of `shipment.packing.video`.

### Sale Order Integration

On `sale.order`, the module adds:

- `packing_video_ids`
- `packing_video_count`
- a smart button to open related packing videos
- a read-only tab listing related packing videos

If the smart button is opened from a single sale order, the action pre-fills:

- `default_sale_order_id`

### Picking Integration

On `stock.picking`, the module adds:

- `packing_video_ids`
- `packing_video_count`
- a smart button to open related packing videos
- a read-only tab listing related packing videos

If the smart button is opened from a single picking, the action pre-fills:

- `default_picking_id`
- `default_sale_order_id`
- `default_tracking_code` from `carrier_tracking_ref`

## Search and Views

The built-in search view supports:

- tracking code
- sale order
- picking
- recorded by
- filter: records with sale order
- filter: records with picking

The list view shows:

- create date
- tracking code
- sale order
- picking
- video filename
- video URL
- MIME type
- file size
- duration
- recorded by

## Security

Current access rights:

- `base.group_user`: read, write, create
- `base.group_system`: read, write, create, delete

There is currently no custom record rule in this module.

## Dependencies

The module depends on:

- `sale_management`
- `sale_stock`
- `stock`
- `stock_delivery`

## Typical Usage

### Manual back-office usage

1. Open `Inventory > Packing Videos`
2. Create a new packing video record
3. Fill in tracking code, related order/picking, and video metadata
4. Save the record

### External integration usage

This module is suitable for integrations that create `shipment.packing.video` records from another backend or app.

Typical integration flow:

1. Upload or generate the video in an external system
2. Create a `shipment.packing.video` record in Odoo
3. Link it to the target `stock.picking` and/or `sale.order`
4. Let users review the evidence from Odoo forms

Note:

- the module stores a video URL and metadata
- the actual video hosting is expected to be handled outside this module

## Limitations

- No custom upload endpoint is provided by this module
- No custom authentication flow is provided by this module
- No duplicate-prevention constraint is currently defined for `api_reference`, `tracking_code`, or `video_url`
- No company-based segregation is defined in the model

## Files

- `__manifest__.py`: module metadata and dependencies
- `models/shipment_packing_video.py`: model definitions and Sale Order/Picking integration
- `views/shipment_packing_video_views.xml`: list, form, search, menu, and inherited form views
- `security/ir.model.access.csv`: access rights
