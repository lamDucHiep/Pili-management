# -*- coding: utf-8 -*-
"""Stock Picking Model Extensions."""
import logging
import time
from collections import Counter, defaultdict
from typing import Any

from odoo import api, fields, models, _, Command
from . import constants

_logger = logging.getLogger(__name__)


class StockPicking(models.Model):
    """Inherit stock.picking to add barcode scanner handlers."""

    _inherit = 'stock.picking'

    barcode = fields.Char(
        string='Barcode',
        help="Barcode for Scanning Product"
    )

    @api.model
    def default_get(self, fields_list: list[str]) -> dict[str, Any]:
        """Set default picking_type_id based on default_picking_type_code in context."""
        res = super(StockPicking, self).default_get(fields_list)
        if 'picking_type_id' in fields_list and not res.get('picking_type_id'):
            picking_type_code = self.env.context.get('default_picking_type_code')
            if picking_type_code:
                picking_type = self.env['stock.picking.type'].search([
                    ('code', '=', picking_type_code),
                    ('company_id', '=', self.env.company.id)
                ], limit=1)
                if picking_type:
                    res['picking_type_id'] = picking_type.id
        return res


    def _pili_apply_scan_batch(
        self,
        product_counts: dict[int, float],
        product_by_id: dict[int, dict[str, Any]]
    ) -> None:
        """Apply scanned quantities to moves, creating new moves for extra items."""
        if self.state == 'draft':
            try:
                self.action_confirm()
            except Exception as e:
                _logger.warning("Confirming draft picking failed: %s", str(e))

        matched_product_ids = set()
        if self.move_ids:
            # Pre-fetch product ids to avoid N+1 queries during filter
            self.move_ids.mapped('product_id')
            
            # Group active moves that match scanned products (exclude done/cancelled moves)
            matching_moves = self.move_ids.filtered(
                lambda m: (
                    m.product_id.id in product_counts
                    and m.state not in ('cancel', 'done')
                )
            )
            
            # Distribute quantities for each matched product ID using priority-based sequential allocation
            for p_id in product_counts:
                product_moves = matching_moves.filtered(lambda m: m.product_id.id == p_id)
                if not product_moves:
                    continue
                
                # Optimize: sort the entire recordset in a single pass using a compound key:
                # 1. Unfilled demand (m.quantity < m.product_uom_qty -> False/0) comes first.
                # 2. Satisfied demand (m.quantity >= m.product_uom_qty -> True/1) comes second.
                # 3. Sort by move ID ascending.
                sorted_moves = product_moves.sorted(
                    key=lambda m: (m.quantity >= m.product_uom_qty, m.id)
                )
                
                to_distribute = product_counts[p_id]
                last_move = sorted_moves[-1]
                for move in sorted_moves:
                    if to_distribute <= 0.0:
                        break
                    
                    allocated = 0.0
                    if move.quantity < move.product_uom_qty:
                        allocated = min(to_distribute, move.product_uom_qty - move.quantity)
                    
                    # If this is the last move, allocate any remaining overflow quantity
                    if move == last_move and to_distribute > 0.0:
                        allocated = to_distribute
                    
                    if allocated > 0.0:
                        move.write({
                            'quantity': move.quantity + allocated,
                            'picked': True,
                        })
                        to_distribute -= allocated
                
                matched_product_ids.add(p_id)


        new_moves_vals = []
        location_id = self.location_id.id
        location_dest_id = self.location_dest_id.id
        picking_type_id = self.picking_type_id.id

        for p_id, qty in product_counts.items():
            if p_id not in matched_product_ids:
                p = product_by_id[p_id]
                uom_val = p['uom_id']
                uom_id = uom_val[0] if uom_val else False

                new_move_vals = {
                    'product_id': p_id,
                    'product_uom_qty': 0.0,
                    'product_uom': uom_id,
                    'location_id': location_id,
                    'location_dest_id': location_dest_id,
                    'picking_type_id': picking_type_id,
                    'barcode': p['barcode'],
                }
                new_moves_vals.append(Command.create(new_move_vals))

        if new_moves_vals:
            self.write({
                'move_ids': new_moves_vals
            })
            new_moves = self.move_ids.filtered(
                lambda m: (
                    m.product_id.id in product_counts
                    and m.product_id.id not in matched_product_ids
                )
            )
            if new_moves:
                try:
                    new_moves._action_confirm()
                except Exception as e:
                    _logger.warning("Confirming extra batch moves failed: %s", str(e))

                for move in new_moves:
                    p_id = move.product_id.id
                    try:
                        move.write({
                            'quantity': product_counts[p_id],
                            'picked': True,
                        })
                    except Exception as e:
                        _logger.warning(
                            "Writing extra batch move qty failed for move %s: %s",
                            move.id,
                            str(e)
                        )

    @api.model
    def pili_process_barcode_batch_rpc(
        self,
        picking_id: int,
        barcodes: list[str]
    ) -> dict[str, Any]:
        """Process scanned barcodes in batch via RPC."""
        t_start = time.perf_counter()
        try:
            self = self.with_context(
                mail_create_nolog=True,
                mail_notrack=True,
                tracking_disable=True,
                clean_context=True
            )
            picking = self.browse(picking_id)
            if not picking.exists():
                return {
                    'status': constants.RPC_STATUS_ERROR,
                    'message': _('Picking record not found.')
                }

            if not barcodes:
                return {
                    'status': constants.RPC_STATUS_SUCCESS,
                    'message': _('No barcodes to process.')
                }

            t_init = time.perf_counter()
            counts = Counter(barcodes)

            products = self.env['product.product'].with_context(
                prefetch_fields=False
            ).search_read(
                [('barcode', 'in', list(counts))],
                ['id', 'barcode', 'uom_id', 'display_name']
            )
            product_by_barcode = {p['barcode']: p for p in products}
            product_by_id = {p['id']: p for p in products}

            invalid_barcodes = [b for b in counts if b not in product_by_barcode]
            if invalid_barcodes:
                return {
                    'status': constants.RPC_STATUS_ERROR,
                    'message': _('No products match these barcodes: %s') % ', '.join(invalid_barcodes)
                }

            product_counts = defaultdict(float)
            for barcode, qty in counts.items():
                p_id = product_by_barcode[barcode]['id']
                product_counts[p_id] += float(qty)

            t_products = time.perf_counter()
            _logger.debug(
                "%s Product resolution took %.2f ms",
                constants.PERF_LOG_PREFIX,
                (t_products - t_init) * 1000
            )

            picking._pili_apply_scan_batch(product_counts, product_by_id)

            t_apply = time.perf_counter()
            _logger.debug(
                "%s Scan batch processing and writes took %.2f ms",
                constants.PERF_LOG_PREFIX,
                (t_apply - t_products) * 1000
            )

            moves_qty = self.env['stock.move'].search_read(
                [('picking_id', '=', picking_id)],
                ['id', 'barcode', 'quantity']
            )
            lines_data = [
                {
                    'move_id': m['id'],
                    'barcode': m['barcode'] or '',
                    'quantity': m['quantity'] or 0.0,
                }
                for m in moves_qty
            ]

            _logger.debug(
                "%s Total RPC processing took %.2f ms",
                constants.PERF_LOG_PREFIX,
                (time.perf_counter() - t_start) * 1000
            )

            return {
                'status': constants.RPC_STATUS_SUCCESS,
                'message': _('Successfully processed %d scans.') % len(barcodes),
                'lines': lines_data
            }
        except Exception as e:
            _logger.exception("Error in pili_process_barcode_batch_rpc: %s", str(e))
            return {
                'status': constants.RPC_STATUS_ERROR,
                'message': _('Internal Server Error: %s') % str(e)
            }

    @api.model
    def pili_commit_scan_batch_rpc(
        self,
        picking_id: int,
        scan_data: dict[str, float]
    ) -> dict[str, Any]:
        """Commit client-side scan data to database via RPC."""
        t_start = time.perf_counter()
        try:
            self = self.with_context(
                mail_create_nolog=True,
                mail_notrack=True,
                tracking_disable=True,
                clean_context=True
            )
            picking = self.browse(picking_id)
            if not picking.exists():
                return {
                    'status': constants.RPC_STATUS_ERROR,
                    'message': _('Picking record not found.')
                }

            if not scan_data:
                return {
                    'status': constants.RPC_STATUS_SUCCESS,
                    'message': _('No scan data to commit.')
                }

            products = self.env['product.product'].with_context(
                prefetch_fields=False
            ).search_read(
                [('barcode', 'in', list(scan_data))],
                ['id', 'barcode', 'uom_id', 'display_name']
            )
            product_by_barcode = {p['barcode']: p for p in products}
            product_by_id = {p['id']: p for p in products}

            invalid_barcodes = [b for b in scan_data if b not in product_by_barcode]
            if invalid_barcodes:
                return {
                    'status': constants.RPC_STATUS_ERROR,
                    'message': _('No products match these barcodes: %s') % ', '.join(invalid_barcodes)
                }

            product_counts = defaultdict(float)
            for barcode, qty in scan_data.items():
                p_id = product_by_barcode[barcode]['id']
                product_counts[p_id] += float(qty)

            picking._pili_apply_scan_batch(product_counts, product_by_id)

            _logger.debug(
                "%s Commit scan batch took %.2f ms",
                constants.PERF_LOG_PREFIX,
                (time.perf_counter() - t_start) * 1000
            )

            return {
                'status': constants.RPC_STATUS_SUCCESS,
                'message': _('Scanned quantities saved successfully.')
            }
        except Exception as e:
            _logger.exception("Error in pili_commit_scan_batch_rpc: %s", str(e))
            return {
                'status': constants.RPC_STATUS_ERROR,
                'message': _('Internal Server Error: %s') % str(e)
            }

    @api.model
    def pili_get_picking_products_cache_rpc(
        self,
        picking_id: int
    ) -> list[dict[str, Any]]:
        """Get product details (barcodes, IDs, UoMs) for local caching."""
        try:
            moves = self.env['stock.move'].search_read(
                [('picking_id', '=', picking_id)],
                ['product_id']
            )
            product_ids = list({m['product_id'][0] for m in moves if m['product_id']})
            if not product_ids:
                return []

            products = self.env['product.product'].with_context(
                prefetch_fields=False
            ).search_read(
                [('id', 'in', product_ids), ('barcode', '!=', False)],
                ['barcode', 'uom_id', 'display_name']
            )

            return [
                {
                    'barcode': p['barcode'],
                    'product_id': p['id'],
                    'product_name': p['display_name'],
                    'uom_id': p['uom_id'][0] if p['uom_id'] else False,
                    'uom_name': p['uom_id'][1] if p['uom_id'] else '',
                }
                for p in products
            ]
        except Exception as e:
            _logger.exception("Error in pili_get_picking_products_cache_rpc: %s", str(e))
            return []

    @api.model
    def pili_get_picking_lines_lightweight_rpc(
        self,
        picking_id: int
    ) -> list[dict[str, Any]]:
        """Get lightweight stock move line quantities."""
        try:
            moves = self.env['stock.move'].search_read(
                [('picking_id', '=', picking_id)],
                ['id', 'product_id', 'barcode', 'quantity', 'state']
            )

            return [
                {
                    'move_id': m['id'],
                    'product_id': m['product_id'][0] if m['product_id'] else False,
                    'barcode': m['barcode'] or '',
                    'quantity': m['quantity'] or 0.0,
                    'state': m['state'] or constants.MOVE_STATE_DRAFT,
                }
                for m in moves
            ]
        except Exception as e:
            _logger.exception("Error in pili_get_picking_lines_lightweight_rpc: %s", str(e))
            return []

    @api.onchange('barcode')
    def _onchange_barcode(self) -> dict[str, Any] | None:
        """Override to bypass Cybrosys warning when barcode is a JSON batch scan payload."""
        if self.barcode:
            import json
            try:
                # Attempt to parse as JSON. If successful, bypass warning check.
                json.loads(self.barcode)
                return {}
            except (ValueError, TypeError):
                pass
        return super()._onchange_barcode()

    def action_pili_save_confirmation(self) -> bool:
        """Process batch scans in barcode field and clear it."""
        import json
        self = self.with_context(
            mail_create_nolog=True,
            mail_notrack=True,
            tracking_disable=True,
            clean_context=True
        )
        for picking in self:
            if picking.barcode:
                try:
                    scan_data = json.loads(picking.barcode)
                    if isinstance(scan_data, dict):
                        products = self.env['product.product'].with_context(
                            prefetch_fields=False
                        ).search_read(
                            [('barcode', 'in', list(scan_data))],
                            ['id', 'barcode', 'uom_id', 'display_name']
                        )
                        product_by_barcode = {p['barcode']: p for p in products}
                        product_by_id = {p['id']: p for p in products}

                        product_counts = defaultdict(float)
                        for barcode, qty in scan_data.items():
                            if barcode in product_by_barcode:
                                p_id = product_by_barcode[barcode]['id']
                                product_counts[p_id] += float(qty)

                        if product_counts:
                            picking._pili_apply_scan_batch(product_counts, product_by_id)
                except Exception as e:
                    _logger.exception("Error parsing batch scan JSON: %s", str(e))
                finally:
                    picking.barcode = False
        return True

    def button_validate(self):
        """Ensure all moves with completed done quantity are marked as picked before validation."""
        for picking in self:
            for move in picking.move_ids:
                if move.state not in ('done', 'cancel') and move.quantity > 0.0:
                    move.picked = True
        return super(StockPicking, self).button_validate()

    def write(self, vals: dict[str, Any]) -> bool:
        """Process barcode JSON batch payload if present in write vals."""
        res = super(StockPicking, self).write(vals)
        if 'barcode' in vals and vals.get('barcode'):
            self.action_pili_save_confirmation()
        return res

    @api.model
    def pili_add_extra_product_rpc(
        self,
        picking_id: int,
        barcode: str
    ) -> dict[str, Any]:
        """Add an extra product to a picking immediately in a single database transaction."""
        try:
            self = self.with_context(
                mail_create_nolog=True,
                mail_notrack=True,
                tracking_disable=True,
                clean_context=True
            )
            picking = self.browse(picking_id)
            if not picking.exists():
                return {
                    'status': constants.RPC_STATUS_ERROR,
                    'message': _('Picking record not found.')
                }

            product = self.env['product.product'].with_context(
                prefetch_fields=False
            ).search([('barcode', '=', barcode)], limit=1)

            if not product:
                return {
                    'status': constants.RPC_STATUS_ERROR,
                    'message': _('Product barcode not found in system.')
                }

            product_by_id = {
                product.id: {
                    'id': product.id,
                    'barcode': product.barcode,
                    'uom_id': (product.uom_id.id, product.uom_id.name) if product.uom_id else False,
                    'display_name': product.display_name,
                }
            }

            product_counts = {product.id: 1.0}
            picking._pili_apply_scan_batch(product_counts, product_by_id)

            return {
                'status': constants.RPC_STATUS_SUCCESS,
                'message': _('Product added successfully.')
            }
        except Exception as e:
            _logger.exception("Error in pili_add_extra_product_rpc: %s", str(e))
            return {
                'status': constants.RPC_STATUS_ERROR,
                'message': _('Internal Server Error: %s') % str(e)
            }


