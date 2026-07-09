# -*- coding: utf-8 -*-
from datetime import timedelta
import logging

from odoo import api, fields, models
from odoo.exceptions import ValidationError


_logger = logging.getLogger(__name__)


class CareCustomerProfile(models.Model):
    _name = "care.customer.profile"
    _description = "Care Customer Profile"
    _order = "points desc, id desc"

    partner_id = fields.Many2one("res.partner", required=True, ondelete="restrict")
    currency_id = fields.Many2one(
        "res.currency",
        default=lambda self: self.env.company.currency_id.id,
        readonly=True,
    )
    points = fields.Integer(default=0)
    tier_id = fields.Many2one("care.customer.tier")
    lifetime_spent = fields.Monetary(related="partner_id.care_total_spent", readonly=True)
    next_tier_id = fields.Many2one("care.customer.tier", compute="_compute_next_tier", store=False)
    amount_to_next_tier = fields.Monetary(compute="_compute_next_tier", store=False)
    points_to_next_tier = fields.Integer(compute="_compute_next_tier", store=False)
    auto_upgrade = fields.Boolean(default=True)
    last_upgrade_date = fields.Datetime(readonly=True)
    coin_balance = fields.Integer(default=0)
    coin_tx_ids = fields.One2many("care.customer.coin.tx", "profile_id", string="Coin Transactions")
    point_tx_ids = fields.One2many("loyalty.point", "profile_id", string="Loyalty Transactions")
    event_ids = fields.One2many("care.customer.event", "profile_id", string="Tracking Events")
    loyalty_snapshot_ids = fields.One2many(
        "care.customer.loyalty.snapshot",
        "profile_id",
        string="Loyalty History",
        readonly=True,
    )
    last_purchase_date = fields.Datetime(readonly=True)

    @api.depends("lifetime_spent", "points", "tier_id")
    def _compute_next_tier(self):
        tiers = self._get_active_tiers()
        for record in self:
            next_tier = False
            for tier in tiers:
                if not record._is_tier_qualified(record.points, record.lifetime_spent, tier):
                    next_tier = tier
                    break
            record.next_tier_id = next_tier
            record.amount_to_next_tier = max((next_tier.min_spend - record.lifetime_spent), 0) if next_tier else 0
            record.points_to_next_tier = max((next_tier.min_points - record.points), 0) if next_tier else 0

    def _get_active_tiers(self):
        return self.env["care.customer.tier"].search(
            [("active", "=", True)],
            order="sequence asc, min_spend asc, min_points asc, id asc",
        )

    def _is_tier_qualified(self, points, lifetime_spent, tier):
        return points >= (tier.min_points or 0) and lifetime_spent >= (tier.min_spend or 0.0)

    def _get_best_tier(self, points, lifetime_spent, tiers=None):
        tiers = tiers or self._get_active_tiers()
        best_tier = False
        for tier in tiers:
            if self._is_tier_qualified(points, lifetime_spent, tier):
                best_tier = tier
        return best_tier

    def _auto_upgrade_if_needed(self, tiers=None):
        if self.env.context.get("skip_auto_upgrade"):
            return
        tiers = tiers or self._get_active_tiers()
        if not tiers:
            return
        for record in self:
            if not record.auto_upgrade:
                continue
            best_tier = record._get_best_tier(record.points, record.lifetime_spent, tiers=tiers)
            if best_tier and record.tier_id != best_tier:
                record.with_context(skip_auto_upgrade=True).write({
                    "tier_id": best_tier.id,
                    "last_upgrade_date": fields.Datetime.now(),
                })

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for record in records:
            if record.partner_id and record.partner_id.care_profile_id != record:
                record.partner_id.care_profile_id = record.id
        records._auto_upgrade_if_needed()
        return records

    def write(self, vals):
        # Capture tier changes before update for notification
        old_tiers = {record.id: record.tier_id for record in self}
        
        res = super().write(vals)
        
        if "points" in vals or "auto_upgrade" in vals:
            self._auto_upgrade_if_needed()
        
        # Send notification if tier_id changed
        if "tier_id" in vals:
            for record in self:
                old_tier = old_tiers.get(record.id)
                new_tier = record.tier_id
                if old_tier != new_tier:
                    record._notify_tier_change(old_tier, new_tier)
        
        return res

    def _notify_tier_change(self, old_tier, new_tier):
        """Send notification and email when customer tier changes."""
        self.ensure_one()
        
        if not self.partner_id:
            return
        
        # Build notification message
        old_tier_name = old_tier.name if old_tier else "None"
        new_tier_name = new_tier.name if new_tier else "None"
        
        if new_tier and old_tier:
            # Tier upgraded
            message = f"Congratulations! Your tier has been upgraded from {old_tier_name} to {new_tier_name}."
            action_type = "upgrade"
        elif new_tier:
            # Tier assigned
            message = f"Your tier has been set to {new_tier_name}."
            action_type = "assigned"
        else:
            # Tier removed
            message = f"Your tier has been changed from {old_tier_name}."
            action_type = "downgrade"
        
        try:
            # Create internal note on partner
            self.partner_id.message_post(
                body=message,
                subject=f"Tier Change Notification",
                message_type="notification",
                subtype_xmlid="mail.mt_comment",
            )
            
            # Send customer email notification
            if self.partner_id.email:
                self._send_tier_change_email(self.partner_id, old_tier_name, new_tier_name, action_type)
        except Exception as e:
            # Log error but don't fail the operation
            _logger.warning(f"Failed to send tier notification for partner {self.partner_id.id}: {str(e)}")

    def _send_tier_change_email(self, partner, old_tier, new_tier, action_type):
        """Send tier change notification email to customer."""
        if action_type == "upgrade":
            subject = f"🎉 You've been upgraded to {new_tier} tier!"
            body_html = f"""
            <p>Dear {partner.name},</p>
            <p>Great news! Your loyalty tier has been upgraded from <strong>{old_tier}</strong> to <strong>{new_tier}</strong>.</p>
            <p>This means you now have access to exclusive benefits and rewards. Thank you for your continued loyalty!</p>
            <p>Best regards,<br/>Our Team</p>
            """
        elif action_type == "downgrade":
            subject = f"Tier Status Update"
            body_html = f"""
            <p>Dear {partner.name},</p>
            <p>Your loyalty tier has been adjusted from <strong>{old_tier}</strong> to <strong>{new_tier}</strong>. You can always earn more rewards to upgrade again!</p>
            <p>Best regards,<br/>Our Team</p>
            """
        else:
            subject = f"Your Loyalty Tier: {new_tier}"
            body_html = f"""
            <p>Dear {partner.name},</p>
            <p>Your loyalty tier is now <strong>{new_tier}</strong>. Start enjoying exclusive benefits today!</p>
            <p>Best regards,<br/>Our Team</p>
            """
        
        try:
            # Try to send using mail.mail model
            self.env["mail.mail"].create({
                "subject": subject,
                "body_html": body_html,
                "email_from": self.env.company.email,
                "email_to": partner.email,
                "auto_delete": True,
            }).send()
        except Exception as e:
            # If sending fails, just log it
            _logger.warning(f"Failed to send email to {partner.email}: {str(e)}")

    @api.constrains("partner_id")
    def _check_unique_partner(self):
        for record in self:
            if not record.partner_id:
                continue
            duplicate = self.search([
                ("partner_id", "=", record.partner_id.id),
                ("id", "!=", record.id),
            ], limit=1)
            if duplicate:
                raise ValidationError("Each customer can have only one profile.")

    def action_apply_tier(self):
        tiers = self._get_active_tiers()
        for record in self:
            best_tier = record._get_best_tier(record.points, record.lifetime_spent, tiers=tiers)
            if best_tier:
                record.write({
                    "tier_id": best_tier.id,
                    "last_upgrade_date": fields.Datetime.now(),
                })
        return True

    @api.model
    def action_apply_tier_all(self):
        profiles = self.search([])
        profiles.action_apply_tier()
        return True

    def apply_coin_transaction(self, amount, tx_type, note=None, force=False):
        if amount <= 0:
            raise ValidationError("Amount must be greater than zero.")

        for record in self:
            self.env.cr.execute(
                "SELECT coin_balance FROM care_customer_profile WHERE id = %s FOR UPDATE",
                [record.id],
            )
            row = self.env.cr.fetchone()
            current_balance = int((row or [0])[0] or 0)
            new_balance = current_balance
            if tx_type == "spend":
                if not force and current_balance < amount:
                    raise ValidationError("Not enough coin balance.")
                new_balance -= amount
            else:
                new_balance += amount

            self.env.cr.execute(
                """
                UPDATE care_customer_profile
                   SET coin_balance = %s,
                       write_uid = %s,
                       write_date = NOW()
                 WHERE id = %s
                """,
                [new_balance, self.env.uid, record.id],
            )
            record.invalidate_recordset(["coin_balance"])
            self.env["care.customer.coin.tx"].sudo().create({
                "profile_id": record.id,
                "amount": amount,
                "tx_type": tx_type,
                "note": note or "",
            })
        return True

    def apply_point_transaction(self, amount, tx_type, note=None, order=None, pos_order=None, force=False):
        if amount <= 0:
            raise ValidationError("Amount must be greater than zero.")

        for record in self:
            self.env.cr.execute(
                "SELECT points FROM care_customer_profile WHERE id = %s FOR UPDATE",
                [record.id],
            )
            row = self.env.cr.fetchone()
            current_points = int((row or [0])[0] or 0)
            signed_amount = amount
            if tx_type in ["redeem", "expire"]:
                if not force and current_points < amount:
                    raise ValidationError("Not enough loyalty points.")
                signed_amount = -amount

            new_balance = current_points + signed_amount
            self.env.cr.execute(
                """
                UPDATE care_customer_profile
                   SET points = %s,
                       write_uid = %s,
                       write_date = NOW()
                 WHERE id = %s
                """,
                [new_balance, self.env.uid, record.id],
            )
            record.invalidate_recordset(["points"])
            self.env["loyalty.point"].sudo().create({
                "profile_id": record.id,
                "amount": signed_amount,
                "point_type": tx_type,
                "note": note or "",
                "order_id": order.id if order else False,
                "pos_order_id": pos_order.id if pos_order else False,
                "balance_after": new_balance,
            })
        self._auto_upgrade_if_needed()
        return True

    def action_open_coin_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "Update coins",
            "res_model": "care.customer.coin.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_profile_id": self.id,
            },
        }

    def action_open_tracking_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "Tracking Customer",
            "res_model": "care.customer.event.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_profile_id": self.id,
            },
        }

    def action_open_care_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "Care Action",
            "res_model": "care.customer.care.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_profile_id": self.id,
                "default_award_points_amount": self.tier_id.birthday_reward_points if self.tier_id else 0,
            },
        }

    @api.model
    def action_reset_points_all(self):
        profiles = self.search([])
        if not profiles:
            return True
        profiles.write({"points": 0})
        profiles._auto_upgrade_if_needed()
        return True

    @api.model
    def action_create_inactive_activities(self):
        inactive_days = self._get_config_int("care_customer_dashboard.inactive_days", 90)
        cutoff = fields.Datetime.now() - timedelta(days=inactive_days)
        partners = self._get_inactive_partners(cutoff)
        if not partners:
            return True

        activity_type = self._get_default_activity_type()
        if not activity_type:
            return True

        for partner in partners:
            token = "[care_customer_dashboard][inactive_followup]"
            self._create_partner_activity_once(
                partner=partner,
                summary="Inactive customer follow-up",
                note=f"Customer has no purchase in last {inactive_days} days. Consider sending discount offers.\n{token}",
                activity_type=activity_type,
                token=token,
            )
        return True

    @api.model
    def action_create_birthday_activities(self):
        today = fields.Date.context_today(self)
        partners = self.env["res.partner"].search([
            ("care_birthdate", "!=", False),
        ])
        if not partners:
            return True

        activity_type = self._get_default_activity_type()
        if not activity_type:
            return True

        reward_points = self._get_config_int(
            "care_customer_dashboard.birthday_reward_points", 200
        )

        for partner in partners:
            birthdate = partner.care_birthdate
            if not birthdate:
                continue
            if birthdate.month != today.month or birthdate.day != today.day:
                continue
            profile = partner.ensure_care_profile()
            tier_reward = profile.tier_id.birthday_reward_points if profile.tier_id else 0
            points_to_award = tier_reward or reward_points
            existing_reward = self.env["loyalty.point"].search([
                ("profile_id", "=", profile.id),
                ("point_type", "=", "earn"),
                ("note", "ilike", "Birthday reward"),
                ("create_date", ">=", fields.Datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)),
            ], limit=1)
            if points_to_award > 0 and not existing_reward:
                profile.apply_point_transaction(
                    amount=points_to_award,
                    tx_type="earn",
                    note="Birthday reward",
                )
            token = f"[care_customer_dashboard][birthday:{today.year}]"
            self._create_partner_activity_once(
                partner=partner,
                summary="Birthday promotion",
                note="Birthday promotion: reward {} points.\n{}".format(points_to_award, token),
                activity_type=activity_type,
                token=token,
            )
        return True

    @api.model
    def action_create_post_purchase_followups(self):
        followup_days = self._get_config_int(
            "care_customer_dashboard.post_purchase_days", 3
        )
        if followup_days <= 0:
            return True
        cutoff_start = fields.Datetime.now() - timedelta(days=followup_days + 1)
        cutoff_end = fields.Datetime.now() - timedelta(days=followup_days)
        partners = self.env["res.partner"].search([
            ("customer_rank", ">", 0),
            ("care_last_purchase_date", ">=", cutoff_start),
            ("care_last_purchase_date", "<", cutoff_end),
        ])
        if not partners:
            return True

        activity_type = self._get_default_activity_type()
        if not activity_type:
            return True

        for partner in partners:
            purchase_date = partner.care_last_purchase_date.date() if partner.care_last_purchase_date else fields.Date.context_today(self)
            token = f"[care_customer_dashboard][post_purchase:{purchase_date}]"
            self._create_partner_activity_once(
                partner=partner,
                summary="Post-purchase follow-up",
                note=f"Check satisfaction and propose new arrivals.\n{token}",
                activity_type=activity_type,
                token=token,
            )
        return True

    @api.model
    def action_create_first_purchase_activities(self):
        window_days = self._get_config_int("care_customer_dashboard.first_purchase_followup_days", 2)
        if window_days <= 0:
            return True
        cutoff = fields.Datetime.now() - timedelta(days=window_days)
        partners = self.env["res.partner"].search([
            ("customer_rank", ">", 0),
            ("care_total_orders", "=", 1),
            ("care_last_purchase_date", ">=", cutoff),
        ])
        if not partners:
            return True
        activity_type = self._get_default_activity_type()
        if not activity_type:
            return True
        for partner in partners:
            token = "[care_customer_dashboard][first_purchase_followup]"
            self._create_partner_activity_once(
                partner=partner,
                summary="First purchase follow-up",
                note=f"Thank customer for first order and suggest matching outfit add-ons.\n{token}",
                activity_type=activity_type,
                token=token,
            )
        return True

    @api.model
    def action_create_winback_activities(self):
        winback_days = self._get_config_int("care_customer_dashboard.winback_days", 30)
        if winback_days <= 0:
            return True
        cutoff = fields.Datetime.now() - timedelta(days=winback_days)
        partners = self.env["res.partner"].search([
            ("customer_rank", ">", 0),
            ("care_last_purchase_date", "<=", cutoff),
            ("care_last_purchase_date", "!=", False),
        ])
        if not partners:
            return True
        activity_type = self._get_default_activity_type()
        if not activity_type:
            return True
        for partner in partners:
            token = "[care_customer_dashboard][winback_30d]"
            self._create_partner_activity_once(
                partner=partner,
                summary="Win-back campaign",
                note=f"Customer inactive {winback_days}+ days. Send personalized comeback offer by preferred style/size.\n{token}",
                activity_type=activity_type,
                token=token,
            )
        return True

    @api.model
    def action_create_return_followup_activities(self):
        if not self._model_exists("account.move"):
            return True
        lookback_days = self._get_config_int("care_customer_dashboard.return_followup_days", 7)
        if lookback_days <= 0:
            return True
        from_date = fields.Date.context_today(self) - timedelta(days=lookback_days)
        refunds = self.env["account.move"].search([
            ("move_type", "=", "out_refund"),
            ("state", "=", "posted"),
            ("invoice_date", ">=", from_date),
            ("partner_id", "!=", False),
        ])
        if not refunds:
            return True
        activity_type = self._get_default_activity_type()
        if not activity_type:
            return True
        for refund in refunds:
            token = f"[care_customer_dashboard][return_followup:{refund.id}]"
            self._create_partner_activity_once(
                partner=refund.partner_id,
                summary="Return/Exchange follow-up",
                note=f"Refund {refund.name} posted. Check fit/size issue and suggest suitable alternatives.\n{token}",
                activity_type=activity_type,
                token=token,
            )
        return True

    def _get_inactive_partners(self, cutoff_date):
        sale_orders = self.env["sale.order"].read_group(
            [
                ("state", "in", ["sale", "done"]),
            ],
            ["partner_id", "date_order:max"],
            ["partner_id"],
        )
        pos_orders = self.env["pos.order"].read_group(
            [
                ("state", "in", ["paid", "done", "invoiced"]),
            ],
            ["partner_id", "date_order:max"],
            ["partner_id"],
        )
        last_order_by_partner = {
            item["partner_id"][0]: item["date_order"]
            for item in sale_orders
            if item.get("partner_id") and item.get("date_order")
        }
        for item in pos_orders:
            if not item.get("partner_id") or not item.get("date_order"):
                continue
            partner_id = item["partner_id"][0]
            last_date = item["date_order"]
            existing = last_order_by_partner.get(partner_id)
            if not existing or last_date > existing:
                last_order_by_partner[partner_id] = last_date

        partners = self.env["res.partner"].search([("customer_rank", ">", 0)])
        inactive = []
        for partner in partners:
            last_order = last_order_by_partner.get(partner.id)
            if not last_order or last_order <= cutoff_date:
                inactive.append(partner)
        return inactive

    def _get_config_int(self, key, default):
        param = self.env["ir.config_parameter"].sudo().get_param(key)
        try:
            return int(param) if param else default
        except (TypeError, ValueError):
            return default

    def _get_default_activity_type(self):
        activity_type = self.env.ref("mail.mail_activity_data_todo", raise_if_not_found=False)
        if activity_type:
            return activity_type
        return self.env["mail.activity.type"].search([], limit=1)

    def _create_partner_activity_once(self, partner, summary, note, activity_type, token):
        model_id = self.env["ir.model"]._get_id("res.partner")
        existing = self.env["mail.activity"].search_count([
            ("res_model_id", "=", model_id),
            ("res_id", "=", partner.id),
            ("summary", "=", summary),
            ("note", "ilike", token),
        ])
        if existing:
            return False
        self.env["mail.activity"].create({
            "res_model_id": model_id,
            "res_id": partner.id,
            "activity_type_id": activity_type.id,
            "summary": summary,
            "note": note,
            "user_id": partner.user_id.id or self.env.user.id,
        })
        return True

    def _model_exists(self, model_name):
        return self.env["ir.model"].sudo().search_count([("model", "=", model_name)]) > 0
