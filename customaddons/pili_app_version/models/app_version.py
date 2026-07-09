# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

SEMVER_PART_COUNT = 3


def _parse_semver(value):
    """Parse a dotted version string into a tuple of ints.

    Returns ``None`` when the value is empty or not a valid ``X.Y.Z`` (or
    ``X.Y`` / single-integer) string so callers can decide how to react.
    """
    if not value:
        return None
    cleaned = str(value).strip().lstrip("v")
    if not cleaned:
        return None
    parts = cleaned.split(".")
    if not all(part.isdigit() for part in parts):
        return None
    ints = [int(part) for part in parts]
    while len(ints) < SEMVER_PART_COUNT:
        ints.append(0)
    return tuple(ints[:SEMVER_PART_COUNT])


class PiliAppVersion(models.Model):
    _name = "pili.app.version"
    _description = "Pili App Version Configuration"
    _order = "platform"
    _rec_name = "name"

    name = fields.Char(string="Display Name", required=True)
    platform = fields.Selection(
        [("ios", "iOS"), ("android", "Android")],
        string="Platform",
        required=True,
        index=True,
    )
    latest_version = fields.Char(
        string="Latest Version",
        required=True,
        help="Newest version published on the store (e.g. 1.2.0).",
    )
    min_supported_version = fields.Char(
        string="Minimum Supported Version",
        required=True,
        help="Versions older than this are blocked with a force-update prompt.",
    )
    recommended_version = fields.Char(
        string="Recommended Version",
        required=True,
        help="Versions older than this get a soft update prompt but can still be used.",
    )
    store_url = fields.Char(
        string="Store URL",
        required=True,
        help="App Store or Play Store URL the user is sent to.",
    )
    update_message = fields.Text(
        string="Update Message",
        help="Body of the soft-update prompt.",
    )
    force_update_message = fields.Text(
        string="Force Update Message",
        help="Body of the force-update prompt (blocking modal).",
    )
    release_notes = fields.Text(
        string="Release Notes",
        help="What's new — shown on the soft-update prompt (one item per line).",
    )
    active = fields.Boolean(string="Active", default=True)

    _sql_constraints = [
        (
            "pili_app_version_platform_unique",
            "UNIQUE(platform)",
            "Only one App Version record can exist per platform.",
        ),
    ]

    @api.constrains("latest_version", "min_supported_version", "recommended_version")
    def _check_version_format(self):
        invalid = []
        for record in self:
            for field_name in (
                "latest_version",
                "min_supported_version",
                "recommended_version",
            ):
                if not _parse_semver(record[field_name]):
                    invalid.append(
                        _(
                            "%(name)s: '%(value)s' is not a valid version (use digits separated by dots, e.g. 1.2.0).",
                            name=record.name,
                            value=record[field_name],
                        )
                    )
        if invalid:
            raise ValidationError("\n".join(invalid))

    def _resolve_payload(self, platform, current_version):
        """Build the version-check payload for a given platform + client version."""
        record = self.search(
            [("platform", "=", platform), ("active", "=", True)],
            limit=1,
        )
        if not record:
            return {
                "update_required": False,
                "force_update": False,
                "latest_version": "",
                "store_url": "",
                "message": "",
                "platform": platform,
                "current_version": current_version,
                "configured": False,
            }

        current = _parse_semver(current_version) or (0, 0, 0)
        min_supported = _parse_semver(record.min_supported_version) or (0, 0, 0)
        recommended = _parse_semver(record.recommended_version) or (0, 0, 0)

        force_update = current < min_supported
        update_required = force_update or current < recommended

        if force_update:
            message = record.force_update_message or record.update_message or ""
        else:
            message = record.update_message or ""

        return {
            "update_required": update_required,
            "force_update": force_update,
            "latest_version": record.latest_version or "",
            "store_url": record.store_url or "",
            "message": message,
            "release_notes": record.release_notes or "",
            "platform": record.platform,
            "current_version": current_version or "",
            "configured": True,
        }

    @api.model
    def check_version(self, platform, current_version):
        """Public entry point invoked by the mobile app / API gateway."""
        if platform not in {"ios", "android"}:
            raise ValidationError(
                _("Invalid platform '%s'. Expected 'ios' or 'android'.", platform)
            )
        return self.sudo()._resolve_payload(platform, current_version)
