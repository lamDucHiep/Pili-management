import json
import logging

from odoo import SUPERUSER_ID, _, api, fields, models, modules
from odoo.exceptions import UserError, ValidationError
from odoo.modules.registry import Registry

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = "sale.order"

    pili_goship_shipment_ids = fields.One2many(
        "pili.goship.shipment",
        "sale_order_id",
        string="GoShip Shipments",
    )
    pili_goship_shipment_count = fields.Integer(
        compute="_compute_pili_goship_shipment_count",
    )
    pili_goship_last_status = fields.Char(
        compute="_compute_pili_goship_shipment_count",
        string="Last GoShip Status",
    )
    pili_goship_tracking_code = fields.Char(
        compute="_compute_pili_goship_shipment_count",
        string="Tracking Code",
    )
    pili_goship_last_error = fields.Text(
        compute="_compute_pili_goship_shipment_count",
        string="Last GoShip Error",
    )
    pili_goship_shipping_rate_key = fields.Char(
        string="GoShip Shipping Rate Key",
        help="Stored shipping rate key (e.g. rate:MTJfMTdfMTU2Mw==) used to "
             "create the GoShip shipment after confirm.",
        index=True,
    )
    pili_goship_rate_snapshot = fields.Text(
        string="GoShip Rate Snapshot",
        help="JSON snapshot of the GoShip rate the customer picked at "
             "checkout (carrier/service/fee/address hash/key/timestamp). "
             "Persisted on the order so a later create-shipment call can "
             "rebuild the parcel and re-quote from the carrier when the "
             "in-memory rate cache in the gateway has expired.",
    )
    pili_goship_rate_snapshot_at = fields.Datetime(
        string="Rate Snapshot Time",
        help="When ``pili_goship_rate_snapshot`` was written. Used to decide "
             "if the stored rate is still trustworthy on its own.",
    )

    @api.depends("pili_goship_shipment_ids", "pili_goship_shipment_ids.state",
                 "pili_goship_shipment_ids.status_text",
                 "pili_goship_shipment_ids.tracking_code",
                 "pili_goship_shipment_ids.error_message")
    def _compute_pili_goship_shipment_count(self):
        for order in self:
            shipments = order.pili_goship_shipment_ids
            order.pili_goship_shipment_count = len(shipments)
            created = shipments.filtered(lambda s: s.state == "created")
            if created:
                latest = created.sorted("create_date", reverse=True)[:1]
                order.pili_goship_last_status = (
                    latest.status_text or latest.status or ""
                )
                order.pili_goship_tracking_code = latest.tracking_code or ""
            else:
                latest = shipments.sorted("create_date", reverse=True)[:1]
                if latest:
                    order.pili_goship_last_status = latest.state or ""
                    order.pili_goship_tracking_code = latest.tracking_code or ""
                else:
                    order.pili_goship_last_status = False
                    order.pili_goship_tracking_code = False
            # Surface the most recent failure's error inline on the order so
            # admins can see why a shipment didn't go through without drilling
            # into the shipment record.
            failed = shipments.filtered(lambda s: s.state == "failed")
            order.pili_goship_last_error = (
                failed.sorted("create_date", reverse=True)[:1].error_message
                if failed else False
            )

    @api.model
    def _pili_goship_auto_create_enabled(self):
        """Auto-create-on-confirm toggle (default on). Read from system
        parameters so it can be flipped from the Settings UI without code."""
        Param = self.env["ir.config_parameter"].sudo()
        value = (
            Param.get_param("pili_goship_connector.auto_create_on_confirm")
            or ""
        ).strip().lower()
        return value not in ("0", "false", "no", "off")

    @api.model
    def _pili_goship_fee_diff_thresholds(self):
        """Return ``(abs_vnd, percent)`` thresholds for promoting a shipment
        to ``needs_review`` when the re-quoted fee drifts too far from the
        rate the customer picked. Defaults: 20.000 VND or 20%."""
        Param = self.env["ir.config_parameter"].sudo()
        try:
            abs_vnd = int(float(Param.get_param(
                "pili_goship_connector.fee_diff_abs_vnd", "20000",
            ) or 20000))
        except (TypeError, ValueError):
            abs_vnd = 20000
        try:
            percent = float(Param.get_param(
                "pili_goship_connector.fee_diff_percent", "20",
            ) or 20)
        except (TypeError, ValueError):
            percent = 20.0
        return abs_vnd, percent

    def write_pili_goship_rate_snapshot(self, snapshot):
        """Persist the rate snapshot the gateway captured at quote time so
        a later ``create_shipment`` call (e.g. after cache expiry) can
        re-construct the parcel/address and re-quote. ``snapshot`` is a
        dict; the field is stored as JSON for portability across schema
        changes."""
        self.ensure_one()
        if not isinstance(snapshot, dict):
            return
        self.write({
            "pili_goship_rate_snapshot": json.dumps(snapshot, ensure_ascii=False,
                                                    sort_keys=True, default=str),
            "pili_goship_rate_snapshot_at": fields.Datetime.now(),
        })

    def read_pili_goship_rate_snapshot(self):
        self.ensure_one()
        raw = self.pili_goship_rate_snapshot
        if not raw:
            return None
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            _logger.warning(
                "[pili_goship_connector] Order %s has a malformed rate snapshot",
                self.name,
            )
            return None
        return data if isinstance(data, dict) else None

    def _check_cart_is_ready_to_be_paid(self):
        """Allow payment when GoShip shipping is selected without an Odoo carrier."""
        self.ensure_one()
        if (
            not self.only_services
            and self.pili_goship_shipping_rate_key
            and self.order_line.filtered('is_delivery')
        ):
            if not self._is_cart_ready():
                raise ValidationError(_(
                    "Your cart is not ready to be paid, please verify previous steps.",
                ))
            return None
        return super()._check_cart_is_ready_to_be_paid()

    def _action_confirm(self):
        result = super()._action_confirm()
        if not self._pili_goship_auto_create_enabled():
            return result

        order_ids = self.ids

        def create_shipments(env):
            for order in env["sale.order"].browse(order_ids).exists():
                try:
                    env["pili.goship.shipment"].sudo().create_or_retry_for_order(
                        order, created_via="auto_confirm",
                    )
                except Exception:  # noqa: BLE001
                    _logger.exception(
                        "[pili_goship_connector] Unexpected error while creating "
                        "GoShip shipment for order %s", order.name,
                    )

        if modules.module.current_test:
            create_shipments(self.env)
            return result

        dbname = self.env.cr.dbname
        context = dict(self.env.context)

        @self.env.cr.postcommit.add
        def create_shipments_after_commit():
            registry = Registry(dbname)
            with registry.cursor() as cr:
                create_shipments(api.Environment(cr, SUPERUSER_ID, context))

        return result

    def action_create_pili_goship_shipment(self):
        self.ensure_one()
        if self.state != "sale":
            raise UserError(
                _("Only confirmed sale orders can create a GoShip shipment."),
            )
        record = self.env["pili.goship.shipment"].sudo().create_or_retry_for_order(
            self, created_via="manual_retry",
        )
        if record.state == "created":
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("GoShip shipment created"),
                    "message": record.tracking_code or record.shipment_code or "",
                    "type": "success",
                    "sticky": False,
                },
            }
        if record.state == "needs_review":
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("Shipment needs review"),
                    "message": record.error_message
                        or _("Re-quoted fee drifted beyond the configured "
                             "thresholds. Pick a different service or confirm "
                             "the new fee manually."),
                    "type": "warning",
                    "sticky": True,
                },
            }
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("GoShip shipment failed"),
                "message": record.error_message or "",
                "type": "danger",
                "sticky": True,
            },
        }

    def action_view_pili_goship_shipments(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id(
            "pili_goship_connector.action_pili_goship_shipment",
        )
        action["domain"] = [("sale_order_id", "in", self.ids)]
        action["context"] = {
            "default_sale_order_id": self.id,
            "search_default_sale_order_id": self.id,
        }
        return action

    def action_refresh_pili_goship_status(self):
        """Refresh the status of the most recent created GoShip shipment."""
        self.ensure_one()
        created = self.pili_goship_shipment_ids.filtered(lambda s: s.state == "created")
        if not created:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("No GoShip shipment"),
                    "message": _("There is no created GoShip shipment to refresh."),
                    "type": "warning",
                    "sticky": False,
                },
            }
        latest = created.sorted("create_date", reverse=True)[:1]
        return latest.action_refresh_status()
