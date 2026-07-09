
import json
import logging
import re
import unicodedata
import urllib.request

from odoo import api, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

DVHCVN_URL = (
    "https://raw.githubusercontent.com/daohoangson/dvhcvn/"
    "master/data/dvhcvn.json"
)
VN_COUNTRY_CODE = "VN"
VN_PROVINCE_GROUP_ALIASES = {
    "thua thien hue": "hue",
    "thanh pho hue": "hue",
    "ho chi minh city": "ho chi minh",
    "thanh pho ho chi minh": "ho chi minh",
    "ha noi city": "ha noi",
    "thanh pho ha noi": "ha noi",
    "ba ria-vung tau": "ba ria vung tau",
    "tinh ba ria vung tau": "ba ria vung tau",
    "can tho city": "can tho",
    "thanh pho can tho": "can tho",
    "da nang city": "da nang",
    "thanh pho da nang": "da nang",
    "hai phong city": "hai phong",
    "thanh pho hai phong": "hai phong",
}


class MobileAddressAPI(models.AbstractModel):
    _name = "mobile.address.api"
    _description = "Mobile Address API"
    _inherit = "mobile.base.api"


    @api.model
    def _vn_country(self):
        return self.env["res.country"].search(
            [("code", "=", VN_COUNTRY_CODE)], limit=1,
        )

    @api.model
    def _vn_province_group_key(self, name):
        normalized = self._normalize_vn_place_name(name)
        return VN_PROVINCE_GROUP_ALIASES.get(normalized, normalized)

    @api.model
    def _display_vn_state_name(self, name):
        value = (name or "").strip()
        for prefix in ("Tỉnh ", "Thành phố ", "TP. "):
            if value.startswith(prefix):
                return value[len(prefix):]
        return value

    @api.model
    def _district_count_for_state(self, state):
        return self.env["res.district"].sudo().search_count(
            [("province_id", "=", state.id)],
        )

    @api.model
    def _canonical_vn_state(self, state):
        state_model = self.env["res.country.state"].sudo()
        if not state:
            return state_model.browse()
        if isinstance(state, int):
            state = state_model.browse(state)
        if not state.exists():
            return state_model.browse()

        country = self._vn_country()
        if not country or state.country_id.id != country.id:
            return state

        group_key = self._vn_province_group_key(state.name)
        siblings = state_model.search([("country_id", "=", country.id)])
        candidates = [
            candidate
            for candidate in siblings
            if self._vn_province_group_key(candidate.name) == group_key
        ]
        if not candidates:
            return state

        return max(
            candidates,
            key=lambda candidate: (
                self._district_count_for_state(candidate),
                str(candidate.code or "").isdigit(),
                candidate.id,
            ),
        )

    @api.model
    def get_provinces(self):
        country = self._vn_country()
        if not country:
            return {"success": True, "data": []}
        states = self.env["res.country.state"].sudo().search(
            [("country_id", "=", country.id)], order="name",
        )
        grouped = {}
        for state in states:
            group_key = self._vn_province_group_key(state.name)
            current = grouped.get(group_key)
            if not current or (
                self._district_count_for_state(state),
                str(state.code or "").isdigit(),
                state.id,
            ) > (
                self._district_count_for_state(current),
                str(current.code or "").isdigit(),
                current.id,
            ):
                grouped[group_key] = state

        data = []
        for state in sorted(grouped.values(), key=lambda item: item.name):
            if not self._district_count_for_state(state):
                continue
            data.append(
                {
                    "id": state.id,
                    "name": self._display_vn_state_name(state.name),
                    "code": state.code or "",
                },
            )
        return {"success": True, "data": data}

    @api.model
    def get_districts(self, province_id=None):
        if not province_id:
            return {"success": False, "error": "province_id_required"}
        state = self._canonical_vn_state(int(province_id))
        if not state or not state.exists():
            return {"success": False, "error": "invalid_province_id"}
        districts = self.env["res.district"].sudo().search(
            [("province_id", "=", state.id)], order="name",
        )
        data = [
            {
                "id": d.id,
                "name": d.name,
                "code": d.code or "",
                "province_id": state.id,
            }
            for d in districts
        ]
        return {"success": True, "data": data}

    @api.model
    def get_wards(self, district_id=None):
        if not district_id:
            return {"success": False, "error": "district_id_required"}
        wards = self.env["res.ward"].sudo().search(
            [("district_id", "=", int(district_id))], order="name",
        )
        data = [
            {
                "id": w.id,
                "name": w.name,
                "code": w.code or "",
                "district_id": w.district_id.id,
                "province_id": w.province_id.id if w.province_id else False,
            }
            for w in wards
        ]
        return {"success": True, "data": data}

    @api.model
    def _normalize_vn_place_name(self, name):
        value = unicodedata.normalize("NFKD", name or "")
        value = "".join(ch for ch in value if not unicodedata.combining(ch))
        value = value.lower()
        value = re.sub(
            r"^(thanh pho|tp\.?|tinh|quan|huyen|thi xa|tx\.?|phuong|xa|thi tran)\s+",
            "",
            value,
        )
        value = re.sub(r"[^a-z0-9]+", " ", value)
        return re.sub(r"\s+", " ", value).strip()

    @api.model
    def _resolve_location_ids(self, province_id, district_name="", ward_name=""):
        district_id = False
        ward_id = False
        if province_id and district_name:
            state = self._canonical_vn_state(int(province_id))
            if not state or not state.exists():
                return district_id, ward_id
            district = self.env["res.district"].sudo().search(
                [
                    ("province_id", "=", state.id),
                    ("name", "=ilike", district_name.strip()),
                ],
                limit=1,
            )
            if district:
                district_id = district.id
                if ward_name:
                    ward = self.env["res.ward"].sudo().search(
                        [
                            ("district_id", "=", district.id),
                            ("name", "=ilike", ward_name.strip()),
                        ],
                        limit=1,
                    )
                    if ward:
                        ward_id = ward.id
        return district_id, ward_id

    @api.model
    def _serialize_address(self, partner):
        state = self._canonical_vn_state(partner.state_id) if partner.state_id else partner.state_id
        ward_name = ""
        district_name = ""
        province_name = self._display_vn_state_name(state.name) if state else ""
        if partner.street2:
            parts = [part.strip() for part in partner.street2.split(",") if part.strip()]
            if len(parts) >= 3:
                ward_name, district_name, province_name = parts[0], parts[1], parts[2]
            elif len(parts) == 2:
                ward_name, district_name = parts[0], parts[1]
            elif len(parts) == 1 and not province_name:
                province_name = parts[0]
        district_id, ward_id = self._resolve_location_ids(
            state.id if state else False,
            district_name,
            ward_name,
        )
        full_address = ""
        if hasattr(partner, "full_address") and partner.full_address:
            full_address = partner.full_address
        else:
            full_address = self._build_full_address(
                partner.street or "",
                ward_name,
                district_name,
                province_name,
            )
        return {
            "id": partner.id,
            "partner_id": partner.parent_id.id if partner.parent_id else False,
            "name": partner.name or "",
            "phone": partner.phone or "",
            "street": partner.street or "",
            "street2": partner.street2 or "",
            "province_id": state.id if state else False,
            "province_name": province_name,
            "district_id": district_id,
            "district_name": district_name,
            "ward_id": ward_id,
            "ward_name": ward_name,
            "full_address": full_address,
            "address_label": "home",
            "is_default_shipping": False,
            "is_default_billing": False,
            "delivery_note": "",
            "latitude": partner.pili_latitude if hasattr(partner, "pili_latitude") else None,
            "longitude": partner.pili_longitude if hasattr(partner, "pili_longitude") else None,
            "source": "delivery",
        }

    @api.model
    def list(self, partner_id=None):
        owner = self._current_partner()
        if not owner or not owner.exists():
            return {"success": False, "error": "no_partner"}
        if partner_id and int(partner_id) != owner.id:
            return {"success": False, "error": "forbidden"}
        addresses = self.env["res.partner"].sudo().search(
            [
                ("parent_id", "=", owner.id),
                ("type", "=", "delivery"),
            ],
            order="id desc",
            limit=200,
        )
        if not addresses:
            if owner.street or (hasattr(owner, "full_address") and owner.full_address):
                data = [self._serialize_address(owner)]
                data[0]["source"] = "profile"
                data[0]["name"] = owner.name or ""
                return {"success": True, "data": data}
            return {"success": True, "data": []}
        data = [self._serialize_address(a) for a in addresses]
        return {"success": True, "data": data}

    @api.model
    def _validate_hierarchy(self, province_id, district_id, ward_id):
        if not province_id:
            raise ValidationError("province_id is required")
        state = self._canonical_vn_state(int(province_id))
        if not state or not state.exists():
            raise ValidationError("Invalid province_id")
        district = False
        if district_id:
            district = self.env["res.district"].sudo().browse(int(district_id))
            if not district.exists():
                raise ValidationError("Invalid district_id")
            district_state = self._canonical_vn_state(district.province_id)
            if district_state.id != state.id:
                raise ValidationError("District does not belong to province")
        ward = False
        if ward_id:
            ward = self.env["res.ward"].sudo().browse(int(ward_id))
            if not ward.exists() or ward.district_id.id != district.id:
                raise ValidationError("Ward does not belong to district")
        return state, district, ward

    @api.model
    def _build_full_address(self, street, ward_name, district_name, province_name):
        parts = [p for p in [street, ward_name, district_name, province_name] if p]
        return ", ".join(parts)

    @api.model
    def create_address(
        self,
        phone=None,
        street=None,
        province_id=None,
        district_id=None,
        ward_id=None,
        name=None,
        street2=None,
        latitude=None,
        longitude=None,
    ):
        owner = self._current_partner()
        if not owner or not owner.exists():
            return {"success": False, "error": "no_partner"}
        if not phone or not street:
            return {"success": False, "error": "phone_and_street_required"}
        try:
            state, district, ward = self._validate_hierarchy(
                province_id,
                district_id,
                ward_id,
            )
        except ValidationError as exc:
            return {"success": False, "error": "invalid_hierarchy", "message": str(exc)}
        vals = {
            "name": name or owner.name,
            "phone": phone,
            "street": street,
            "street2": street2 or "",
            "type": "delivery",
            "parent_id": owner.id,
            "state_id": state.id if state else False,
        }
        if "district_id" in self.env["res.partner"]._fields:
            vals["district_id"] = district.id if district else False
        if "ward_id" in self.env["res.partner"]._fields:
            vals["ward_id"] = ward.id if ward else False
        district_name = district.name if district else ""
        ward_name = ward.name if ward else ""
        province_name = state.name if state else ""
        full_addr = self._build_full_address(
            vals["street"], ward_name, district_name, province_name,
        )
        if full_addr and hasattr(self.env["res.partner"], "full_address"):
            vals["full_address"] = full_addr
        elif full_addr:
            vals["street2"] = ", ".join(
                part for part in (ward_name, district_name, province_name) if part
            )
        partner = self.env["res.partner"].sudo().create(vals)
        if hasattr(partner, "pili_latitude") and latitude is not None:
            partner.sudo().write({
                "pili_latitude": float(latitude),
                "pili_longitude": float(longitude or 0),
            })
        return {"success": True, "data": self._serialize_address(partner)}

    @api.model
    def update_address(
        self,
        id=None,
        phone=None,
        street=None,
        province_id=None,
        district_id=None,
        ward_id=None,
        name=None,
        street2=None,
        latitude=None,
        longitude=None,
    ):
        if not id:
            return {"success": False, "error": "id_required"}
        owner = self._current_partner()
        if not owner or not owner.exists():
            return {"success": False, "error": "no_partner"}
        partner = self.env["res.partner"].sudo().search(
            [
                ("id", "=", int(id)),
                ("parent_id", "=", owner.id),
                ("type", "=", "delivery"),
            ],
            limit=1,
        )
        if not partner:
            return {"success": False, "error": "not_found"}
        vals = {}
        for field_name, value in (
            ("name", name),
            ("phone", phone),
            ("street", street),
            ("street2", street2),
        ):
            if value is not None:
                vals[field_name] = value
        if province_id:
            try:
                state, district, ward = self._validate_hierarchy(
                    province_id,
                    district_id,
                    ward_id,
                )
                vals["state_id"] = state.id if state else False
                if "district_id" in partner._fields:
                    vals["district_id"] = district.id if district else False
                if "ward_id" in partner._fields:
                    vals["ward_id"] = ward.id if ward else False
                street_value = vals.get("street", partner.street)
                ward_name = ward.name if ward else ""
                district_name = district.name if district else ""
                province_name = state.name if state else ""
                full_addr = self._build_full_address(
                    street_value, ward_name, district_name, province_name,
                )
                if full_addr and hasattr(partner, "full_address"):
                    vals["full_address"] = full_addr
                elif full_addr:
                    vals["street2"] = ", ".join(
                        part for part in (ward_name, district_name, province_name) if part
                    )
            except ValidationError as exc:
                return {"success": False, "error": "invalid_hierarchy", "message": str(exc)}
        if hasattr(partner, "pili_latitude") and latitude is not None:
            vals["pili_latitude"] = float(latitude)
            vals["pili_longitude"] = float(longitude or 0)
        if vals:
            partner.sudo().write(vals)
        return {"success": True, "data": self._serialize_address(partner)}

    @api.model
    def delete_address(self, id=None):
        if not id:
            return {"success": False, "error": "id_required"}
        owner = self._current_partner()
        if not owner or not owner.exists():
            return {"success": False, "error": "no_partner"}
        partner = self.env["res.partner"].sudo().search(
            [
                ("id", "=", int(id)),
                ("parent_id", "=", owner.id),
                ("type", "=", "delivery"),
            ],
            limit=1,
        )
        if not partner:
            return {"success": False, "error": "not_found"}
        partner.sudo().unlink()
        return {"success": True}

    @api.model
    def _cron_sync_dvhcvn(self):
        self._load_dvhcvn_data()

    @api.model
    def sync_dvhcvn(self):
        """Public wrapper to sync DVHCVN data from GitHub (districts/wards)."""
        result = self._load_dvhcvn_data()
        districts = self.env["res.district"].sudo().search_count([])
        wards = self.env["res.ward"].sudo().search_count([])
        return {
            "success": result,
            "districts_loaded": districts,
            "wards_loaded": wards,
        }

    @api.model
    def _load_dvhcvn_data(self):
        try:
            req = urllib.request.Request(
                DVHCVN_URL, headers={"User-Agent": "Odoo/Pili"},
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            _logger.warning("Failed to fetch DVHCVN data: %s", exc)
            return False
        country = self._vn_country()
        if not country:
            country = self.env["res.country"].create(
                {"name": "Vietnam", "code": VN_COUNTRY_CODE},
            )
        state_model = self.env["res.country.state"].sudo()
        district_model = self.env["res.district"].sudo()
        ward_model = self.env["res.ward"].sudo()
        existing_states = state_model.search([("country_id", "=", country.id)])
        states_by_normalized_name = {
            self._normalize_vn_place_name(state.name): state
            for state in existing_states
        }
        for province in data.get("data", []):
            province_name = province.get("name", "")
            province_code = province.get("level1_id", "")
            normalized_province_name = self._normalize_vn_place_name(province_name)
            state = state_model.search(
                [
                    ("country_id", "=", country.id),
                    ("code", "=", province_code),
                ],
                limit=1,
            )
            if not state:
                state = states_by_normalized_name.get(normalized_province_name)
            if not state:
                state = state_model.search(
                    [
                        ("country_id", "=", country.id),
                        ("name", "=ilike", province_name),
                    ],
                    limit=1,
                )
            if not state:
                state = state_model.create(
                    {
                        "name": province_name,
                        "code": province_code,
                        "country_id": country.id,
                    },
                )
            states_by_normalized_name[normalized_province_name] = state
            for dist in province.get("level2s", []):
                district = district_model.search(
                    [("code", "=", dist.get("level2_id", ""))], limit=1,
                )
                if not district:
                    district = district_model.create(
                        {
                            "name": dist.get("name", ""),
                            "code": dist.get("level2_id", ""),
                            "province_id": state.id,
                        },
                    )
                elif district.province_id != state:
                    district.write({"province_id": state.id})
                for w in dist.get("level3s", []):
                    ward = ward_model.search(
                        [("code", "=", w.get("level3_id", ""))], limit=1,
                    )
                    if not ward:
                        ward_model.create(
                            {
                                "name": w.get("name", ""),
                                "code": w.get("level3_id", ""),
                                "district_id": district.id,
                            },
                        )
        return True
