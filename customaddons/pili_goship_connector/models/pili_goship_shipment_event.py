import json
import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

EVENT_SOURCES = [
    ("created", "On Create"),
    ("mock", "Mock"),
    ("webhook", "Webhook"),
    ("refresh", "Refresh"),
    ("system", "System"),
]

# Mock warehouse in Hanoi — used as the origin when a mock shipment is
# generated so the mobile map can plot a believable "shipper at warehouse"
# point and a route towards the customer address.
MOCK_WAREHOUSE_LATITUDE = 21.0285
MOCK_WAREHOUSE_LONGITUDE = 105.8542

# Default destination used when the customer address has no coords yet.
# Keeps the map renderable in V1 without geocoding the address.
MOCK_DEFAULT_DESTINATION_LATITUDE = 21.0050
MOCK_DEFAULT_DESTINATION_LONGITUDE = 105.8410


class PiliGoshipShipmentEvent(models.Model):
    """Append-only history of every carrier-side status change on a shipment.

    The mobile detail screen renders this as a timeline; admins see it as a
    notebook page on the GoShip Shipment form. Created on:

    * initial shipment create (source = ``created``)
    * admin mock lifecycle buttons (source = ``mock``)
    * GoShip webhook deliveries (source = ``webhook``)
    * manual refresh from the gateway (source = ``refresh``)

    Dedup: ``event_id`` is unique per shipment — re-delivered webhooks with
    the same id are dropped (we still update the parent shipment's status
    in :meth:`PiliGoshipShipment.apply_external_status`).
    """

    _name = "pili.goship.shipment.event"
    _description = "GoShip Shipment Event (status timeline)"
    _order = "event_time desc, id desc"
    _rec_name = "display_name"

    shipment_id = fields.Many2one(
        "pili.goship.shipment",
        string="Shipment",
        required=True,
        index=True,
        ondelete="cascade",
    )
    sale_order_id = fields.Many2one(
        "sale.order",
        string="Sale Order",
        related="shipment_id.sale_order_id",
        store=True,
        index=True,
    )
    status_code = fields.Char(
        string="Status Code",
        required=True,
        index=True,
    )
    status_text = fields.Char(string="Status Text")
    event_time = fields.Datetime(
        string="Event Time",
        required=True,
        default=fields.Datetime.now,
        index=True,
    )
    source = fields.Selection(
        selection=EVENT_SOURCES,
        string="Source",
        default="system",
        required=True,
        index=True,
    )
    event_id = fields.Char(
        string="Event ID",
        index=True,
        help="Deduplication token. Two events with the same (shipment, "
             "event_id) are treated as the same delivery.",
    )
    latitude = fields.Float(
        string="Latitude",
        digits=(10, 6),
        help="Where the shipment was reported to be at the time of this "
             "event. Populated for mock lifecycles; left empty for real "
             "webhook deliveries until the carrier includes coordinates.",
    )
    longitude = fields.Float(
        string="Longitude",
        digits=(10, 6),
    )
    raw_payload_json = fields.Text(string="Raw Event Payload")

    display_name = fields.Char(compute="_compute_display_name", store=True)

    _uniq_event_per_shipment = models.Constraint(
        "unique(shipment_id, event_id)",
        "Each GoShip shipment event id must be unique within its shipment.",
    )

    @api.depends("status_code", "status_text", "event_time", "source")
    def _compute_display_name(self):
        for record in self:
            code = record.status_code or "-"
            label = record.status_text or code
            time = record.event_time or ""
            record.display_name = "%s · %s · %s" % (time, code, label)

    def _serialize_payload(self, data):
        if not data:
            return False
        try:
            return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
        except (TypeError, ValueError):
            return json.dumps({"raw": str(data)}, ensure_ascii=False)

    @api.model
    def log_event(
        self,
        shipment,
        status_code,
        status_text=None,
        source="system",
        event_id=None,
        event_time=None,
        latitude=None,
        longitude=None,
        raw_payload=None,
    ):
        """Create one timeline row. Returns the new record (or ``False`` if
        deduped). Caller is responsible for ``commit`` if running async.
        """
        if not shipment or not status_code:
            return False

        event_id = (event_id or "").strip() or False
        if event_id:
            existing = self.sudo().search([
                ("shipment_id", "=", shipment.id),
                ("event_id", "=", event_id),
            ], limit=1)
            if existing:
                return existing

        vals = {
            "shipment_id": shipment.id,
            "status_code": str(status_code),
            "status_text": status_text or shipment._status_text_for_code(status_code) or str(status_code),
            "source": source,
            "event_id": event_id or False,
            "event_time": event_time or fields.Datetime.now(),
        }
        if latitude is not None:
            vals["latitude"] = float(latitude)
        if longitude is not None:
            vals["longitude"] = float(longitude)
        if raw_payload:
            vals["raw_payload_json"] = self._serialize_payload(raw_payload)

        return self.sudo().create(vals)


def interpolate_mock_position(destination_lat, destination_lng, step):
    """Pick a believable "shipper current location" for a mock lifecycle
    step. ``step`` follows :data:`pili_goship_connector.models.pili_goship_shipment.GOSHIP_STATUS_CODES`
    order. Statuses 901/903 stay at the warehouse; 904 is 30% along the
    route; 905 is at the destination; 913 cancels without a new point.
    """
    if destination_lat is None or destination_lng is None:
        return MOCK_WAREHOUSE_LATITUDE, MOCK_WAREHOUSE_LONGITUDE

    dlat = float(destination_lat)
    dlng = float(destination_lng)
    wlat = MOCK_WAREHOUSE_LATITUDE
    wlng = MOCK_WAREHOUSE_LONGITUDE

    if step in ("901", "902", "903"):
        return wlat, wlng
    if step == "904":
        return (
            wlat + (dlat - wlat) * 0.30,
            wlng + (dlng - wlng) * 0.30,
        )
    if step in ("905", "909", "910", "911", "912"):
        return dlat, dlng
    return None, None
