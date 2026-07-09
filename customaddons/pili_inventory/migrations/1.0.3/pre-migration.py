"""Pre-migration: clean up dangling ir.model.data entries.

When product.template.attribute.line or product.template.attribute.value
records are deleted (e.g. manually or by a failed import) but their
ir.model.data entries remain, Odoo's module upgrade tries to "update"
the missing record, falls back to creating it, and hits a unique
constraint violation because the attribute line's create/write
auto-creates PTAVs that collide with the explicit data-file records.

This script deletes ir.model.data entries for this module whose
target record no longer exists, so the upgrade can recreate them
from scratch without conflicts.
"""
import logging

from odoo.tools.sql import table_exists

_logger = logging.getLogger(__name__)


def _cleanup_dangling_xmlids(cr):
    """Delete ir_model_data rows for pili_inventory whose res_id points
    to a row that no longer exists in the target table."""
    cr.execute(
        """
        SELECT imd.id, imd.model, imd.res_id, imd.name
        FROM ir_model_data imd
        WHERE imd.module = %s
        """,
        ("pili_inventory",),
    )
    rows = cr.fetchall()
    if not rows:
        return

    # Group by model so we can batch-check existence per table.
    by_model = {}
    for imd_id, model, res_id, name in rows:
        by_model.setdefault(model, []).append((imd_id, res_id, name))

    to_delete = []
    for model, entries in by_model.items():
        # Determine the table name for this model.
        table = model.replace(".", "_")
        if not table_exists(cr, table):
            # Entire model table is gone — all entries are dangling.
            to_delete.extend(imd_id for imd_id, _, _ in entries)
            continue

        res_ids = tuple(res_id for _, res_id, _ in entries if res_id)
        if not res_ids:
            to_delete.extend(imd_id for imd_id, _, _ in entries)
            continue

        cr.execute(
            "SELECT id FROM {} WHERE id IN %s".format(table),
            (res_ids,),
        )
        existing_ids = {r[0] for r in cr.fetchall()}

        for imd_id, res_id, name in entries:
            if res_id not in existing_ids:
                to_delete.append(imd_id)

    if to_delete:
        _logger.info(
            "pili_inventory pre-migration: cleaning %d dangling ir.model.data entries",
            len(to_delete),
        )
        cr.execute(
            "DELETE FROM ir_model_data WHERE id IN %s",
            (tuple(to_delete),),
        )


def migrate(cr, version):
    _cleanup_dangling_xmlids(cr)
