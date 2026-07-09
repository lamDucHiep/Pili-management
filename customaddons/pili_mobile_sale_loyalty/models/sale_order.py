# -*- coding: utf-8 -*-
from odoo import models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def _pili_mobile_apply_automatic_rewards(self):
        claimed_reward_count = 0
        claimable_rewards = self._get_claimable_rewards()
        for coupon, rewards in claimable_rewards.items():
            program = coupon.program_id
            if program.trigger != "auto":
                continue
            if (
                len(program.reward_ids) != 1
                or program.is_nominative
                or rewards in self.disabled_auto_rewards
                or rewards in self.order_line.reward_id
            ):
                continue

            reward = rewards[:1]
            if not reward or (reward.reward_type == "product" and reward.multi_product):
                continue

            try:
                reward_status = self._apply_program_reward(reward, coupon)
                if "error" not in reward_status:
                    claimed_reward_count += 1
            except UserError:
                pass

        return bool(claimed_reward_count)

    def pili_mobile_apply_automatic_rewards(self):
        self.ensure_one()

        try:
            self._update_programs_and_rewards()
            claimed = self._pili_mobile_apply_automatic_rewards()
            return {
                "success": True,
                "claimed": bool(claimed),
            }
        except UserError as error:
            return {
                "success": False,
                "error": str(error),
            }

    def pili_mobile_apply_promotion_code(self, code):
        self.ensure_one()
        promo_code = (code or "").strip()
        if not promo_code:
            return {
                "success": False,
                "error": "Promotion code is required.",
            }

        try:
            status = self._try_apply_code(promo_code)
            if isinstance(status, dict) and status.get("error"):
                return {
                    "success": False,
                    "error": status["error"],
                    "not_found": bool(status.get("not_found")),
                }

            applied_rewards = []
            if isinstance(status, dict) and status:
                for coupon, rewards in status.items():
                    reward = rewards[:1]
                    if reward and not reward.multi_product:
                        reward_status = self._apply_program_reward(reward, coupon)
                        if isinstance(reward_status, dict) and reward_status.get("error"):
                            return {
                                "success": False,
                                "error": reward_status["error"],
                            }
                        applied_rewards.append(reward.id)

            self._update_programs_and_rewards()
            self._pili_mobile_apply_automatic_rewards()

            return {
                "success": True,
                "code": promo_code,
                "applied_reward_ids": applied_rewards,
            }
        except UserError as error:
            return {
                "success": False,
                "error": str(error),
            }
