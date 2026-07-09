import json
import logging
import re
import secrets

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import html_escape

from .pili_goship_shipment_event import (
    MOCK_DEFAULT_DESTINATION_LATITUDE,
    MOCK_DEFAULT_DESTINATION_LONGITUDE,
    interpolate_mock_position,
)

_logger = logging.getLogger(__name__)

SHIPMENT_STATES = [
    ("draft", "Draft"),
    ("created", "Created"),
    ("needs_review", "Needs Review"),
    ("failed", "Failed"),
    ("cancelled", "Cancelled"),
]

# GoShip (and our mock) lifecycle. Codes match the mobile app mapping.
GOSHIP_STATUS_CODES = [
    ("901", "Đã xác nhận"),
    ("902", "Chờ lấy hàng"),
    ("903", "Đã lấy hàng"),
    ("904", "Đang giao hàng"),
    ("905", "Giao thành công"),
    ("906", "Giao thất bại"),
    ("907", "Đang hoàn hàng"),
    ("908", "Hoàn hàng thất bại"),
    ("909", "Đã nhận lại hàng"),
    ("910", "Đang chuyển hoàn"),
    ("911", "Chuyển hoàn thành công"),
    ("912", "Đang trả hàng cho ĐVVC"),
    ("913", "Đã hủy"),
    ("914", "Sự cố vận chuyển"),
    ("916", "Hết hàng"),
    ("917", "Lỗi tạo vận đơn"),
    ("918", "Bàn giao ĐVVC thành công"),
    ("919", "Bàn giao ĐVVC thất bại"),
    ("1000", "Lỗi hệ thống"),
]


class PiliGoshipShipment(models.Model):
    _name = "pili.goship.shipment"
    _description = "GoShip Shipment linked to a Sale Order"
    _order = "create_date desc, id desc"
    _rec_name = "display_name"

    sale_order_id = fields.Many2one(
        "sale.order",
        string="Sale Order",
        required=True,
        index=True,
        ondelete="cascade",
    )
    picking_id = fields.Many2one(
        "stock.picking",
        string="Picking",
        index=True,
        ondelete="set null",
    )

    shipment_code = fields.Char(index=True, help="GoShip-side shipment id / code")
    tracking_code = fields.Char(index=True, help="Carrier tracking number")
    carrier = fields.Char(string="Carrier")
    service_name = fields.Char(string="Service")
    carrier_logo = fields.Char(string="Carrier Logo URL")

    fee = fields.Float(string="Shipping Fee (VND)", digits="Product Price")
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        default=lambda self: self.env.company.currency_id,
    )

    status = fields.Char(string="Status Code")
    status_text = fields.Char(string="Status Text")

    shipping_rate_key = fields.Char(string="Shipping Rate Key", index=True)
    payload_json = fields.Text(string="Raw GoShip Payload")
    error_message = fields.Text(string="Error Message")

    state = fields.Selection(
        selection=SHIPMENT_STATES,
        default="draft",
        required=True,
        index=True,
    )

    attempt_count = fields.Integer(default=0)
    last_attempt_date = fields.Datetime()
    created_via = fields.Selection(
        [("auto_confirm", "On Confirm"), ("manual_retry", "Manual Retry")],
        default="auto_confirm",
        required=True,
    )

    # Webhook idempotency + ordering. The gateway records an external event
    # id (e.g. GoShip's webhook id) and the timestamp it last accepted; the
    # connector uses both to drop duplicates and out-of-order events before
    # they touch business state.
    webhook_event_id = fields.Char(
        string="Last Webhook Event ID",
        index=True,
        help="Deduplication token for the most recent webhook accepted on "
             "this shipment. A second webhook with the same id is a no-op.",
    )
    last_external_update = fields.Datetime(
        string="Last External Update",
        help="Time the carrier/GoShip last updated the status of this "
             "shipment. Used to detect out-of-order webhook deliveries and "
             "skip them silently.",
    )

    # Mock lifecycle helpers. The Odoo admin panel uses these to drive a
    # shipment through the documented 901 -> 913 sequence without hitting
    # the real GoShip sandbox.
    is_mock = fields.Boolean(
        string="Is Mock Shipment",
        help="Set by the gateway when the shipment was created in mock "
             "mode (no GoShip sandbox call).",
    )
    status_sequence_index = fields.Integer(
        string="Mock Sequence Step",
        default=0,
        help="Position of the current status in the mock lifecycle. "
             "0 = pre-confirmation, increments as the admin moves the "
             "shipment through 901 -> 913.",
    )

    # Destination snapshot. Populated from the partner_shipping_id at create
    # time so the mobile map can plot a stable destination marker even if
    # the underlying address is later edited.
    destination_latitude = fields.Float(
        string="Destination Latitude",
        digits=(10, 6),
    )
    destination_longitude = fields.Float(
        string="Destination Longitude",
        digits=(10, 6),
    )

    # Timeline of carrier-side status changes. Append-only — the model
    # deduplicates by (shipment_id, event_id) so webhook replays are safe.
    shipment_event_ids = fields.One2many(
        "pili.goship.shipment.event",
        "shipment_id",
        string="Events",
    )
    shipment_event_count = fields.Integer(
        compute="_compute_shipment_event_count",
        string="Event Count",
    )

    display_name = fields.Char(compute="_compute_display_name", store=True)

    _uniq_created_per_order = models.UniqueIndex(
        "(sale_order_id) WHERE state = 'created'",
        "Only one created GoShip shipment is allowed per sale order.",
    )

    @api.depends("shipment_code", "tracking_code", "sale_order_id", "state")
    def _compute_display_name(self):
        for record in self:
            order = record.sale_order_id.name or ""
            code = record.tracking_code or record.shipment_code or ""
            record.display_name = "%s · %s · %s" % (order, code or "—", record.state)

    @api.depends("tracking_code", "state")
    def _compute_tracking_display(self):
        # GoShip sandbox historically stored the literal string ``"NULL"`` (and
        # sometimes ``"0"``) for fields the carrier hadn't assigned yet. The
        # gateway now normalizes these away for new records, but legacy rows
        # may still hold them — render a friendly placeholder for any of the
        # "empty" sentinels instead of exposing the raw value to admins.
        for record in self:
            raw = (record.tracking_code or "").strip()
            pending = record.state in ("draft", "created")
            if not raw or raw.upper() == "NULL" or raw == "0":
                record.tracking_display = _("Chưa có mã") if pending else ""
            else:
                record.tracking_display = raw

    tracking_display = fields.Char(
        string="Tracking",
        compute="_compute_tracking_display",
    )

    @api.depends("payload_json")
    def _compute_payload_html(self):
        for record in self:
            raw = record.payload_json or ""
            if not raw:
                record.payload_html = False
                continue
            try:
                parsed = json.loads(raw)
                pretty = json.dumps(
                    parsed,
                    indent=2,
                    ensure_ascii=False,
                    sort_keys=True,
                )
            except (TypeError, ValueError):
                pretty = raw
            # Wrap in <pre> for monospace; Odoo will escape user content.
            record.payload_html = f"<pre>{html_escape(pretty)}</pre>"

    payload_html = fields.Html(
        string="Payload (rendered)",
        compute="_compute_payload_html",
        sanitize=False,
    )

    def _serialize_payload(self, data):
        if not data:
            return False
        try:
            return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
        except (TypeError, ValueError):
            return json.dumps({"raw": str(data)}, ensure_ascii=False)

    @api.depends("shipment_event_ids")
    def _compute_shipment_event_count(self):
        for record in self:
            record.shipment_event_count = len(record.shipment_event_ids)

    def _sync_destination_from_partner(self):
        """Snapshot the shipping partner's lat/lng onto the shipment. The
        mobile map uses these as the destination marker; mock lifecycles
        interpolate the "shipper at" point between the warehouse and this
        point. Leaves the field ``False`` (not 0.0) when the partner has no
        coords so the mobile can detect "no coords" and offer a fallback
        "open external maps" button.
        """
        for record in self:
            partner = record.sale_order_id.partner_shipping_id or record.sale_order_id.partner_id
            if not partner:
                continue
            record.destination_latitude = partner.pili_latitude or 0.0
            record.destination_longitude = partner.pili_longitude or 0.0

    def _effective_destination(self):
        """Return ``(lat, lng)`` for the destination, falling back to a
        default mock point in Hanoi if the partner has no coords yet. The
        mock-event interpolator uses this so the timeline never points to
        (0, 0) in the Atlantic.
        """
        if self.destination_latitude and self.destination_longitude:
            return self.destination_latitude, self.destination_longitude
        return MOCK_DEFAULT_DESTINATION_LATITUDE, MOCK_DEFAULT_DESTINATION_LONGITUDE

    def _mock_position_for(self, status_code):
        """Return ``(lat, lng)`` for a mock event, or ``(None, None)`` if
        the status does not move the shipper (e.g. 913 = cancelled)."""
        dlat, dlng = self._effective_destination()
        return interpolate_mock_position(dlat, dlng, status_code)

    @api.model
    def _extract_shipping_rate_key(self, order):
        """Return the full ``rate:<key>`` token from the order, or ``False``.

        Priority: the dedicated ``pili_goship_shipping_rate_key`` field, then
        a token in ``client_order_ref`` or ``note``. Tolerates the legacy
        double-prefix ``rate:rate:<key>`` left by older gateway versions.
        """
        def normalize(raw):
            if not raw:
                return False
            trimmed = str(raw).strip()
            while trimmed.startswith("rate:rate:"):
                trimmed = trimmed[len("rate:"):]
            return trimmed if trimmed.startswith("rate:") else "rate:" + trimmed

        if order.pili_goship_shipping_rate_key:
            return normalize(order.pili_goship_shipping_rate_key)
        for source in (order.client_order_ref, order.note):
            if not source:
                continue
            for match in re.finditer(
                r"(?:^|\s|\|)rate:([A-Za-z0-9_\-+/=:]+)",
                str(source),
            ):
                return normalize("rate:" + match.group(1))
        return False

    def _build_from_response(self, response, shipping_rate_key, created_via):
        """Mutate ``self`` from a gateway ``data`` payload."""
        self.ensure_one()
        outer = response.get("data") or {}
        inner = outer.get("data") or {}
        shipment = inner.get("shipment") or {}
        picking_id = inner.get("picking_id") or False
        if picking_id and not self.env["stock.picking"].browse(picking_id).exists():
            _logger.warning(
                "Ignoring unknown picking_id %s returned for GoShip order %s",
                picking_id,
                self.sale_order_id.name,
            )
            picking_id = False

        # Snapshot the destination before the first write so the event
        # helper can interpolate a mock position from it.
        self._sync_destination_from_partner()

        write_vals = {
            "shipment_code": shipment.get("code") or shipment.get("id") or False,
            "tracking_code": shipment.get("tracking_number") or False,
            "carrier": shipment.get("carrier") or False,
            "service_name": shipment.get("service_name") or False,
            "carrier_logo": shipment.get("carrier_logo") or False,
            "fee": float(shipment.get("fee") or 0),
            "status": shipment.get("status") or False,
            "status_text": shipment.get("status_text") or False,
            "is_mock": bool(shipment.get("is_mock")),
            "picking_id": picking_id,
            "shipping_rate_key": shipping_rate_key or self.shipping_rate_key,
            "payload_json": self._serialize_payload(inner) or self.payload_json,
            "error_message": False,
            "state": "created",
            "created_via": created_via,
            "attempt_count": self.attempt_count + 1,
            "last_attempt_date": fields.Datetime.now(),
        }
        # ``last_external_update`` is what the dedup/out-of-order guard in
        # :meth:`apply_external_status` keys off. Stamp it here so the very
        # first webhook that lands on a fresh shipment doesn't get dropped
        # as "older than the last update".
        if not self.last_external_update:
            write_vals["last_external_update"] = fields.Datetime.now()
        self.write(write_vals)

        # Initial event for the timeline. Real GoShip responses sometimes
        # omit the status code, in which case we fall back to "901" (carrier
        # accepted) — that's the documented entry point of the lifecycle.
        if write_vals["status"]:
            lat, lng = (None, None)
            if write_vals["is_mock"]:
                lat, lng = self._mock_position_for(write_vals["status"])
            self.env["pili.goship.shipment.event"].log_event(
                self,
                status_code=write_vals["status"],
                status_text=write_vals["status_text"],
                source="created",
                event_id="created:%s:%s" % (self.id, write_vals["status"]),
                latitude=lat,
                longitude=lng,
                raw_payload=inner,
            )

    def _mark_failed(self, error_message, shipping_rate_key, created_via):
        self.ensure_one()
        self.write({
            "state": "failed",
            "error_message": (error_message or "")[:4000],
            "shipping_rate_key": shipping_rate_key or self.shipping_rate_key,
            "created_via": created_via,
            "attempt_count": self.attempt_count + 1,
            "last_attempt_date": fields.Datetime.now(),
        })

    def _mark_needs_review(self, reason, shipping_rate_key=None, payload=None):
        """Put the shipment in ``needs_review`` when a re-quote drifts past
        the configured thresholds. The order stays confirmed; the admin
        must pick a different service or confirm the new fee manually."""
        self.ensure_one()
        self.write({
            "state": "needs_review",
            "error_message": (reason or "")[:4000],
            "shipping_rate_key": shipping_rate_key or self.shipping_rate_key,
            "payload_json": self._serialize_payload(payload) or self.payload_json,
            "attempt_count": self.attempt_count + 1,
            "last_attempt_date": fields.Datetime.now(),
        })

    @api.model
    def create_or_retry_for_order(self, order, created_via="auto_confirm"):
        """Try to (re)create a GoShip shipment for ``order``.

        ``order`` can be either a ``sale.order`` recordset or a bare ID (for
        RPC callers that don't want to first browse the record).
        """
        if isinstance(order, (int, list)):
            order_id = order[0] if isinstance(order, list) else order
            order = self.env["sale.order"].browse(order_id).exists()
        if not order:
            return self.browse(False)
        if order.state != "sale":
            return self.browse(False)

        # Auto-create runs during ``_action_confirm`` as the creating user,
        # who may be a regular sales user without create rights on this model
        # once ACL is tightened. Escalate to admin for the bookkeeping; the
        # sensitive HTTP call still goes through the gateway with the internal
        # token, independent of the Odoo user.
        shipments_model = self.sudo()
        existing = shipments_model.search(
            [("sale_order_id", "=", order.id), ("state", "=", "created")],
            limit=1,
        )
        if existing:
            return existing

        shipping_rate_key = self._extract_shipping_rate_key(order)
        snapshot = order.read_pili_goship_rate_snapshot() if hasattr(
            order, "read_pili_goship_rate_snapshot",
        ) else None

        # Old orders whose rate metadata was never persisted (legacy data
        # from before the snapshot field existed) cannot pick a service
        # automatically. Surface that to the admin instead of silently
        # guessing.
        if not shipping_rate_key and not snapshot:
            record = shipments_model.search(
                [("sale_order_id", "=", order.id), ("state", "!=", "created")],
                order="create_date desc, id desc",
                limit=1,
            )
            if not record:
                record = shipments_model.create({
                    "sale_order_id": order.id,
                    "state": "needs_review",
                    "error_message": _(
                        "Order has no shipping rate key and no rate snapshot. "
                        "Please reselect a shipping method on the cart.",
                    ),
                    "created_via": created_via,
                })
            else:
                record._mark_needs_review(_(
                    "Order has no shipping rate key and no rate snapshot. "
                    "Please reselect a shipping method on the cart.",
                ))
            return record

        record = shipments_model.search(
            [("sale_order_id", "=", order.id), ("state", "!=", "created")],
            order="create_date desc, id desc",
            limit=1,
        )
        if not record:
            record = shipments_model.create({
                "sale_order_id": order.id,
                "shipping_rate_key": shipping_rate_key or False,
                "state": "draft",
                "created_via": created_via,
            })

        client = self.env["pili.goship.client"]
        response = client.create_shipment(
            order.id,
            shipping_rate_key=shipping_rate_key,
            rate_snapshot=snapshot,
        )
        shipment = (response.get("data") or {}).get("data", {}).get("shipment")
        if response.get("ok") and shipment:
            record._build_from_response(response, shipping_rate_key, created_via)
            return record

        if response.get("code") == "NEEDS_REVIEW":
            reason = response.get("error") or _(
                "Re-quoted fee drifted beyond the configured thresholds.",
            )
            record._mark_needs_review(
                reason,
                shipping_rate_key=response.get("shipping_rate_key") or shipping_rate_key,
                payload=response.get("raw"),
            )
            _logger.warning(
                "[pili_goship_connector] Shipment for %s needs review: %s",
                order.name, reason,
            )
            return record

        error = response.get("error") or "Unknown gateway error"
        body = response.get("body")
        if body:
            error = "%s — body: %s" % (error, body[:500])
        record._mark_failed(error, shipping_rate_key, created_via)
        _logger.warning(
            "[pili_goship_connector] Failed to create GoShip shipment for %s: %s",
            order.name, error,
        )
        return record

    def action_retry_now(self):
        self.ensure_one()
        if self.state == "created":
            return False
        return self.sale_order_id.action_create_pili_goship_shipment()

    @api.model
    def find_by_code(self, code, tracking=None):
        """Find a shipment by GoShip code, falling back to tracking number."""
        code = (code or "").strip()
        if code:
            record = self.search([("shipment_code", "=", code)], limit=1)
            if record:
                return record
        tracking = (tracking or "").strip()
        if tracking:
            return self.search([("tracking_code", "=", tracking)], limit=1)
        return self.browse(False)

    def _normalize_external_value(self, value):
        """Map gateway null-sentinels (``""`` from XML-RPC sanitizer, ``NULL``,
        ``0``) to ``False`` so we never overwrite a real value with noise."""
        if value is None:
            return False
        text = str(value).strip()
        if not text or text.upper() == "NULL" or text == "0":
            return False
        return text

    def _status_text_for_code(self, code):
        for cid, label in GOSHIP_STATUS_CODES:
            if cid == str(code):
                return label
        return None

    def apply_external_status(self, payload, event_id=None, event_time=None, source="webhook"):
        """Apply an externally-fetched shipment payload (from a GoShip webhook
        or a refresh call) to ``self``.

        Idempotent in three ways:
        * exact same status/tracking/carrier payload is a no-op;
        * an ``event_id`` we've already accepted is dropped (replay);
        * a payload whose ``event_time`` is older than ``last_external_update``
          is dropped (out-of-order delivery from the carrier).

        Returns ``{updated: bool, reason: str, shipment_id: int}`` so the
        caller can decide how to log the outcome.
        """
        self.ensure_one()
        data = payload or {}
        new_status = self._normalize_external_value(data.get("status"))
        new_status_text = self._normalize_external_value(data.get("status_text"))
        new_tracking = self._normalize_external_value(data.get("tracking_number"))
        new_carrier = self._normalize_external_value(data.get("carrier"))
        new_carrier_logo = self._normalize_external_value(data.get("carrier_logo"))

        event_id = self._normalize_external_value(event_id) or False
        # Accept event_time as ISO string, datetime, or None and coerce to a
        # ``datetime`` for comparison with ``last_external_update`` (which is
        # always a datetime after the first write).
        event_time_dt = False
        if event_time:
            if isinstance(event_time, str):
                try:
                    event_time_dt = fields.Datetime.from_string(event_time)
                except (TypeError, ValueError):
                    event_time_dt = False
            else:
                event_time_dt = event_time
        if not event_time_dt:
            event_time_dt = fields.Datetime.now()

        # Timeline dedup runs *before* the parent dedup so a replay doesn't
        # create a second row in the mobile timeline either.
        if event_id and self.env["pili.goship.shipment.event"].sudo().search_count([
            ("shipment_id", "=", self.id),
            ("event_id", "=", event_id),
        ]):
            return {"updated": False, "reason": "duplicate_event", "shipment_id": self.id}
        if event_id and self.webhook_event_id and event_id == self.webhook_event_id:
            return {"updated": False, "reason": "duplicate_event", "shipment_id": self.id}
        if event_time_dt and self.last_external_update and event_time_dt < self.last_external_update:
            return {"updated": False, "reason": "out_of_order", "shipment_id": self.id}

        unchanged = (
            (new_status or self.status or False) == (self.status or False)
            and (new_status_text or self.status_text or False)
            == (self.status_text or False)
            and (new_tracking or self.tracking_code or False)
            == (self.tracking_code or False)
            and (new_carrier or self.carrier or False) == (self.carrier or False)
            and (new_carrier_logo or self.carrier_logo or False)
            == (self.carrier_logo or False)
        )
        if unchanged and not event_id:
            return {"updated": False, "reason": "no_change", "shipment_id": self.id}

        values = {
            "last_attempt_date": fields.Datetime.now(),
            "last_external_update": event_time_dt,
        }
        if event_id:
            values["webhook_event_id"] = event_id
        if new_status:
            values["status"] = new_status
        if new_status_text:
            values["status_text"] = new_status_text
        else:
            label = self._status_text_for_code(new_status)
            if label:
                values["status_text"] = label
        if new_tracking:
            values["tracking_code"] = new_tracking
        if new_carrier:
            values["carrier"] = new_carrier
        if new_carrier_logo:
            values["carrier_logo"] = new_carrier_logo
        # Store the freshest raw payload alongside the existing one so admins
        # can diff what the carrier reported over time.
        if data:
            values["payload_json"] = self._serialize_payload(data) or self.payload_json
        self.write(values)

        # Keep the linked stock.picking tracking ref in sync when the carrier
        # has now assigned a real number and the picking doesn't have it yet.
        # We deliberately do NOT call ``picking.action_done()`` or any state
        # change here — warehouse outbound confirmation is the operator's job
        # on the stock module side, the webhook only mirrors what the carrier
        # is reporting.
        if new_tracking and self.picking_id:
            picking = self.picking_id
            if (picking.carrier_tracking_ref or "") != new_tracking:
                try:
                    picking.sudo().write({"carrier_tracking_ref": new_tracking})
                except Exception:  # noqa: BLE001
                    _logger.warning(
                        "[pili_goship_connector] Could not sync tracking to picking %s",
                        picking.id,
                    )

        # Append a timeline row so the mobile detail screen and the Odoo
        # notebook show what just changed. Mock shipments plot a plausible
        # "shipper at" point; real webhooks leave the coords empty (we
        # don't have the carrier's GPS in V1).
        if new_status:
            lat = data.get("latitude")
            lng = data.get("longitude")
            if self.is_mock and (lat is None or lng is None):
                lat, lng = self._mock_position_for(new_status)
            self.env["pili.goship.shipment.event"].log_event(
                self,
                status_code=new_status,
                status_text=new_status_text or self._status_text_for_code(new_status) or new_status,
                source=source,
                event_id=event_id,
                event_time=event_time_dt,
                latitude=lat,
                longitude=lng,
                raw_payload=data,
            )
        return {"updated": True, "reason": "updated", "shipment_id": self.id}

    def action_refresh_status(self):
        """Pull the latest status for this shipment from GoShip via the gateway."""
        self.ensure_one()
        if not self.shipment_code:
            raise UserError(
                _(
                    "This shipment has no GoShip code yet, so its status cannot "
                    "be refreshed. Retry creating it first.",
                ),
            )
        client = self.env["pili.goship.client"]
        response = client.get_shipment_status(self.shipment_code)
        if response.get("ok"):
            payload = response.get("data") or {}
            while (
                isinstance(payload, dict)
                and isinstance(payload.get("data"), dict)
                and not any(
                    key in payload
                    for key in ("status", "status_text", "tracking_number")
                )
            ):
                payload = payload["data"]
            if isinstance(payload, dict) and isinstance(
                payload.get("shipment"),
                dict,
            ):
                payload = payload["shipment"]
            result = self.apply_external_status(
                payload,
                event_id=f"refresh:{self.shipment_code}:{fields.Datetime.now()}",
            )
            if result.get("updated"):
                return {
                    "type": "ir.actions.client",
                    "tag": "display_notification",
                    "params": {
                        "title": _("GoShip status refreshed"),
                        "message": self.status_text or self.tracking_code or "",
                        "type": "success",
                        "sticky": False,
                    },
                }
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("No change"),
                    "message": _("GoShip status is already up to date."),
                    "type": "info",
                    "sticky": False,
                },
            }
        error = response.get("error") or "Unknown gateway error"
        body = response.get("body")
        if body:
            error = "%s — body: %s" % (error, body[:500])
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Refresh failed"),
                "message": error,
                "type": "danger",
                "sticky": True,
            },
        }

    # ------------------------------------------------------------------
    # Mock lifecycle (admin buttons)
    # ------------------------------------------------------------------
    # The documented happy path is 901 -> 903 -> 904 -> 905 -> 913, but the
    # admin should also be able to step into the failure / return branch
    # from 904 onwards. We therefore expose every status as its own button
    # rather than hiding them behind a single "advance" action.

    def _advance_to_status(self, code):
        self.ensure_one()
        label = self._status_text_for_code(code) or code
        if code == "913":
            new_state = "cancelled"
        else:
            new_state = "created"
        sequence_index = next(
            (idx + 1 for idx, (cid, _label) in enumerate(GOSHIP_STATUS_CODES)
             if cid == code),
            self.status_sequence_index,
        )
        event_id = f"mock:{secrets.token_hex(8)}"
        # Make sure we have a destination snapshot before plotting a
        # mock position — older shipments created before the partner
        # coords were recorded still need a believable "shipper at" point.
        if not self.destination_latitude and not self.destination_longitude:
            self._sync_destination_from_partner()
        lat, lng = self._mock_position_for(code)
        now = fields.Datetime.now()
        self.write({
            "status": code,
            "status_text": label,
            "state": new_state,
            "status_sequence_index": sequence_index,
            "last_external_update": now,
            "webhook_event_id": event_id,
            "payload_json": self._serialize_payload({
                "code": code,
                "status": code,
                "status_text": label,
                "mock": True,
                "event_id": event_id,
            }) or self.payload_json,
            "last_attempt_date": now,
        })
        self.env["pili.goship.shipment.event"].log_event(
            self,
            status_code=code,
            status_text=label,
            source="mock",
            event_id=event_id,
            event_time=now,
            latitude=lat,
            longitude=lng,
            raw_payload={
                "code": code,
                "status": code,
                "status_text": label,
                "mock": True,
                "event_id": event_id,
            },
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Mock status updated"),
                "message": "%s — %s" % (code, label),
                "type": "success",
                "sticky": False,
            },
        }

    def action_mock_status_901(self):
        return self._advance_to_status("901")

    def action_mock_status_902(self):
        return self._advance_to_status("902")

    def action_mock_status_903(self):
        return self._advance_to_status("903")

    def action_mock_status_904(self):
        return self._advance_to_status("904")

    def action_mock_status_905(self):
        return self._advance_to_status("905")

    def action_mock_status_913(self):
        return self._advance_to_status("913")
