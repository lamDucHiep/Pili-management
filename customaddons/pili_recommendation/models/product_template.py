# -*- coding: utf-8 -*-

from odoo import models, fields, api
import json
import logging
import hashlib
import re
import unicodedata

_logger = logging.getLogger(__name__)


class ProductTemplate(models.Model):
    _inherit = "product.template"

    pili_style_tag_ids = fields.Many2many(
        "pili.product.style",
        "pili_product_style_rel",
        "product_tmpl_id",
        "style_id",
        string="Pili Style Tags"
    )
    pili_color_family = fields.Selection(
        [
            ("red", "Red / Đỏ"),
            ("blue", "Blue / Xanh dương"),
            ("green", "Green / Xanh lá"),
            ("yellow", "Yellow / Vàng"),
            ("black", "Black / Đen"),
            ("white", "White / Trắng"),
            ("grey", "Grey / Xám"),
            ("brown", "Brown / Nâu"),
            ("pink", "Pink / Hồng"),
            ("orange", "Orange / Cam"),
            ("purple", "Purple / Tím"),
            ("beige", "Beige / Be"),
            ("multicolor", "Multicolor / Đa sắc"),
        ],
        string="Pili Color Family",
    )
    pili_material_tag = fields.Char(string="Pili Material Tag", help="e.g. Cotton, Silk, Leather")
    pili_fit_type = fields.Char(string="Pili Fit Type", help="e.g. Slim, Regular, Oversize")
    pili_season_tag = fields.Char(string="Pili Season Tag", help="e.g. Summer, Winter, Autumn, Spring")
    pili_recommendation_priority = fields.Integer(string="Recommendation Priority", default=0, help="Higher numbers promote product in recommendations")
    pili_exclude_from_recommendation = fields.Boolean(string="Exclude from Recommendation", default=False)
    pili_embedding_dirty = fields.Boolean(
        string="Recommendation Embedding Needs Sync",
        default=True,
        copy=False,
        help="Set automatically when recommendation attributes change. Cron jobs refresh the embedding.",
    )
    pili_embedding_json = fields.Text(
        string="Recommendation Embedding JSON",
        copy=False,
        help="Fallback semantic embedding storage used when pgvector is unavailable.",
    )
    pili_embedding_content_hash = fields.Char(string="Recommendation Embedding Content Hash", copy=False, index=True)
    pili_embedding_source = fields.Char(string="Recommendation Embedding Source", copy=False)

    @api.model
    def _recommendation_product_domain(self, extra_domain=None):
        domain = [
            ("pili_exclude_from_recommendation", "=", False),
            ("sale_ok", "=", True),
            ("list_price", ">", 0),
            ("image_1920", "!=", False),
        ]
        if extra_domain:
            domain.extend(extra_domain)
        return domain

    @api.model
    def _normalize_recommendation_text(self, value):
        text = unicodedata.normalize("NFD", str(value or ""))
        text = "".join(char for char in text if unicodedata.category(char) != "Mn")
        text = re.sub(r"[^a-zA-Z0-9]+", " ", text)
        return " ".join(text.lower().split())

    @api.model
    def _recommendation_text_has_keyword(self, text, keyword):
        normalized_text = f" {self._normalize_recommendation_text(text)} "
        normalized_keyword = self._normalize_recommendation_text(keyword)
        if not normalized_keyword:
            return False
        return f" {normalized_keyword} " in normalized_text

    @api.model
    def _recommendation_bucket_keywords(self):
        return {
            "accessory": [
                "binh", "bình", "nuoc", "nước", "bottle", "cup",
                "phu kien", "phụ kiện", "mu", "mũ", "non", "nón",
                "tui", "túi", "tat", "tất", "vo", "vớ",
            ],
            "top": [
                "ao", "áo", "shirt", "t-shirt", "polo", "croptop",
                "crop top", "bra", "top",
            ],
            "bottom": [
                "quan", "quần", "legging", "short", "pants", "bottom",
            ],
            "skirt_dress": [
                "chan vay", "chân váy", "vay", "váy", "dam", "đầm",
                "skirt", "dress",
            ],
        }

    @api.model
    def _recommendation_gender_keywords(self):
        return {
            "male": ["nam"],
            "female": ["nu"],
        }

    def _recommendation_gender(self):
        """Detect gender from name + category hierarchy: male / female / unisex.

        Walks up the categ_id.parent_id chain so a child category like
        "ÁO NAM" inherits the gender from its parent "Nam". Also inspects
        product name (e.g. "Áo Polo Nam") because the category may be a
        thematic collection (e.g. "The Essential") that doesn't carry gender.
        """
        self.ensure_one()
        gender_keywords = self._recommendation_gender_keywords()
        sources = []
        if self.name:
            sources.append(self._normalize_recommendation_text(self.name))
        categ = self.categ_id
        while categ:
            normalized = self._normalize_recommendation_text(categ.name or "")
            if normalized:
                sources.append(normalized)
            categ = categ.parent_id

        for text in sources:
            for gender, keywords in gender_keywords.items():
                for keyword in keywords:
                    normalized_keyword = self._normalize_recommendation_text(keyword)
                    if normalized_keyword and (
                        text == normalized_keyword
                        or f" {normalized_keyword} " in f" {text} "
                    ):
                        return gender
        return "unisex"

    def _is_same_gender(self, other):
        """Check if two products target the same gender.

        `other` may be a single record or an empty recordset.
        Unisex matches everything.
        """
        self.ensure_one()
        if not other or not other.exists():
            return True
        source_gender = self._recommendation_gender()
        target_gender = other._recommendation_gender()
        if source_gender == "unisex" or target_gender == "unisex":
            return True
        return source_gender == target_gender

    def _recommendation_bucket(self):
        self.ensure_one()
        searchable_text = self._normalize_recommendation_text(" ".join([
            self.name or "",
            self.categ_id.name if self.categ_id else "",
            " ".join(self.pili_style_tag_ids.mapped("name")),
            self.pili_material_tag or "",
            self.pili_fit_type or "",
        ]))

        for bucket, keywords in self._recommendation_bucket_keywords().items():
            if any(self._recommendation_text_has_keyword(searchable_text, keyword) for keyword in keywords):
                return bucket
        return "unknown"

    @api.model
    def _keyword_or_domain(self, keywords):
        leaves = []
        for keyword in keywords:
            if self._normalize_recommendation_text(keyword) == "ao":
                continue
            leaves.append(("name", "ilike", keyword))
            leaves.append(("categ_id.name", "ilike", keyword))
        if not leaves:
            return []
        return ["|"] * (len(leaves) - 1) + leaves

    def _candidate_domain_for_bucket(self, bucket, extra_domain=None):
        domain = self._recommendation_product_domain(extra_domain or [])
        keywords = self._recommendation_bucket_keywords().get(bucket, [])
        if keywords:
            domain += self._keyword_or_domain(keywords)
        return domain

    def _is_same_recommendation_bucket(self, other):
        self.ensure_one()
        other.ensure_one()
        source_bucket = self._recommendation_bucket()
        if source_bucket == "unknown":
            return bool(self.categ_id and other.categ_id == self.categ_id)
        return source_bucket == other._recommendation_bucket()

    def _filter_similar_candidates(self, candidates):
        self.ensure_one()
        return candidates.filtered(
            lambda product: (
                self._is_same_recommendation_bucket(product)
                and self._is_same_gender(product)
            )
        )

    def _outfit_fallback_buckets(self):
        self.ensure_one()
        bucket = self._recommendation_bucket()
        if bucket == "top":
            return ["bottom", "skirt_dress"]
        if bucket in ("bottom", "skirt_dress"):
            return ["top"]
        return []

    @api.model
    def record_recommendation_event(self, payload):
        """
        Record user interaction event.
        Called from api-gateway.
        """
        event_vals = {
            "partner_id": payload.get("partner_id"),
            "session_key": payload.get("session_key"),
            "product_tmpl_id": payload.get("product_tmpl_id"),
            "event_type": payload.get("event_type"),
            "source_screen": payload.get("source_screen"),
            "metadata_json": json.dumps(payload.get("metadata_json") or {}),
        }
        event = self.env["pili.recommendation.event"].create(event_vals)
        return {"success": True, "event_id": event.id}

    @api.model
    def record_recommendation_feedback(self, payload):
        """
        Record user recommendation feedback.
        Called from api-gateway.
        """
        feedback_vals = {
            "partner_id": payload.get("partner_id"),
            "session_key": payload.get("session_key"),
            "product_tmpl_id": payload.get("product_tmpl_id"),
            "feedback_type": payload.get("feedback_type"),
            "context": payload.get("context"),
        }
        feedback = self.env["pili.recommendation.feedback"].create(feedback_vals)
        return {"success": True, "feedback_id": feedback.id}

    def _get_embedding_text(self):
        self.ensure_one()
        parts = []
        if self.name:
            parts.append(self.name)
        if self.categ_id:
            parts.append(self.categ_id.name)
        if self.pili_color_family:
            parts.append(self.pili_color_family)
        if self.pili_material_tag:
            parts.append(self.pili_material_tag)
        if self.pili_fit_type:
            parts.append(self.pili_fit_type)
        if self.pili_season_tag:
            parts.append(self.pili_season_tag)
        styles = ", ".join(self.pili_style_tag_ids.mapped("name"))
        if styles:
            parts.append(styles)
        return " ".join(parts)

    def _get_embedding_content_hash(self):
        self.ensure_one()
        normalized_text = self._normalize_recommendation_text(self._get_embedding_text())
        return hashlib.md5(normalized_text.encode("utf-8")).hexdigest()

    @api.model
    def _normalize_embedding_payload(self, embedding):
        if not isinstance(embedding, list) or len(embedding) != 384:
            return None
        try:
            vector = [float(value) for value in embedding]
        except (TypeError, ValueError):
            return None
        sq_sum = sum(value * value for value in vector)
        if sq_sum <= 0:
            return None
        return vector

    @api.model
    def _cosine_similarity(self, left, right):
        left_vector = self._normalize_embedding_payload(left)
        right_vector = self._normalize_embedding_payload(right)
        if not left_vector or not right_vector:
            return 0.0
        left_norm = sum(value * value for value in left_vector) ** 0.5
        right_norm = sum(value * value for value in right_vector) ** 0.5
        if left_norm <= 0 or right_norm <= 0:
            return 0.0
        return sum(a * b for a, b in zip(left_vector, right_vector)) / (left_norm * right_norm)

    def _get_json_embedding(self):
        self.ensure_one()
        if self.pili_embedding_dirty or not self.pili_embedding_json:
            return None
        try:
            return self._normalize_embedding_payload(json.loads(self.pili_embedding_json))
        except Exception:
            return None

    def _write_json_embedding_fallback(self, embedding, content_hash, source="semantic_json"):
        self.ensure_one()
        vector = self._normalize_embedding_payload(embedding)
        if not vector:
            return False
        self.with_context(skip_pili_embedding_dirty=True).write({
            "pili_embedding_json": json.dumps([round(value, 8) for value in vector]),
            "pili_embedding_content_hash": content_hash,
            "pili_embedding_source": source,
            "pili_embedding_dirty": False,
        })
        return True

    def _generate_embedding(self, text, dimensions=384):
        import hashlib
        import math
        tokens = text.lower().split()
        vector = [0.0] * dimensions
        for token in tokens:
            h = hashlib.md5(token.encode('utf-8')).hexdigest()
            h_int = int(h, 16)
            idx = h_int % dimensions
            val = 1.0 if (h_int // dimensions) % 2 == 0 else -1.0
            vector[idx] += val
        
        sq_sum = sum(x*x for x in vector)
        if sq_sum > 0:
            norm = math.sqrt(sq_sum)
            vector = [x / norm for x in vector]
        else:
            vector[0] = 1.0
        return vector

    def _generate_image_embedding(self):
        self.ensure_one()
        if not self.image_1920:
            return None
        import base64
        import io
        from PIL import Image
        import math

        try:
            image_data = base64.b64decode(self.image_1920)
            img = Image.open(io.BytesIO(image_data))
            # Resize to 8x16 (128 pixels) * 3 channels (RGB) = 384 dimensions
            img = img.resize((8, 16)).convert('RGB')
            pixels = list(img.getdata())
            
            vector = []
            for p in pixels:
                vector.extend([p[0] / 255.0, p[1] / 255.0, p[2] / 255.0])
                
            sq_sum = sum(x*x for x in vector)
            if sq_sum > 0:
                norm = math.sqrt(sq_sum)
                vector = [x / norm for x in vector]
            else:
                vector = [0.0] * 384
                vector[0] = 1.0
            return vector
        except Exception as e:
            _logger.warning("Failed to generate image embedding for product %s: %s", self.id, e)
            return None

    def update_product_embedding(self):
        import hashlib
        import math
        for prod in self:
            text = prod._get_embedding_text()
            # Combine text content and image representation check for hash
            has_image = bool(prod.image_1920)
            hash_input = f"{text}|image:{has_image}"
            content_hash = hashlib.md5(hash_input.encode('utf-8')).hexdigest()
            
            try:
                with self.env.cr.savepoint():
                    self.env.cr.execute("SELECT 1 FROM information_schema.tables WHERE table_name = 'pili_product_embedding';")
                    if not self.env.cr.fetchone():
                        continue

                    self.env.cr.execute(
                        "SELECT content_hash FROM pili_product_embedding WHERE product_tmpl_id = %s;",
                        (prod.id,)
                    )
                    res = self.env.cr.fetchone()

                    if res and res[0] == content_hash:
                        prod.with_context(skip_pili_embedding_dirty=True).write({"pili_embedding_dirty": False})
                        continue

                    text_emb = prod._generate_embedding(text)
                    img_emb = prod._generate_image_embedding()

                    source = 'text'
                    if img_emb:
                        # Hybrid average. This remains a lightweight prototype until
                        # a dedicated image embedding model is introduced.
                        hybrid_emb = [0.5 * t + 0.5 * i for t, i in zip(text_emb, img_emb)]
                        sq_sum = sum(x*x for x in hybrid_emb)
                        if sq_sum > 0:
                            norm = math.sqrt(sq_sum)
                            emb = [x / norm for x in hybrid_emb]
                        else:
                            emb = text_emb
                        source = 'hybrid'
                    else:
                        emb = text_emb

                    if res:
                        self.env.cr.execute("""
                            UPDATE pili_product_embedding
                            SET embedding = %s::vector, content_hash = %s, embedding_source = %s, updated_at = NOW()
                            WHERE product_tmpl_id = %s;
                        """, (str(emb), content_hash, source, prod.id))
                    else:
                        self.env.cr.execute("""
                            INSERT INTO pili_product_embedding (product_tmpl_id, embedding, embedding_source, content_hash)
                            VALUES (%s, %s::vector, %s, %s);
                        """, (prod.id, str(emb), source, content_hash))
                    prod.with_context(skip_pili_embedding_dirty=True).write({"pili_embedding_dirty": False})
            except Exception as e:
                _logger.warning("Failed to update product embedding for product %s: %s", prod.id, e)

    @api.model_create_multi
    def create(self, vals_list):
        records = super(ProductTemplate, self).create(vals_list)
        return records

    def write(self, vals):
        fields_to_check = [
            'name', 'categ_id', 'pili_color_family', 'pili_material_tag',
            'pili_fit_type', 'pili_season_tag', 'pili_style_tag_ids', 'image_1920'
        ]
        if (
            not self.env.context.get("skip_pili_embedding_dirty")
            and any(f in vals for f in fields_to_check)
        ):
            vals = dict(vals, pili_embedding_dirty=True)
        return super(ProductTemplate, self).write(vals)

    @api.model
    def cron_generate_missing_embeddings(self):
        products = self.search(self._recommendation_product_domain([
            ("pili_embedding_dirty", "=", True),
        ]), limit=200)
        if not products:
            products = self.search(self._recommendation_product_domain(), limit=200)
        products.update_product_embedding()
        return True

    @api.model
    def get_products_for_embedding_sync(self, limit=200, include_all=False):
        limit = max(1, min(int(limit or 200), 1000))
        domain = self._recommendation_product_domain()
        if not include_all:
            domain.append(("pili_embedding_dirty", "=", True))
        else:
            try:
                with self.env.cr.savepoint():
                    self.env.cr.execute("SELECT product_tmpl_id FROM pili_product_embedding WHERE embedding_source = 'semantic_text';")
                    existing_ids = [r[0] for r in self.env.cr.fetchall()]
                if existing_ids:
                    domain.append(("id", "not in", existing_ids))
            except Exception as e:
                _logger.warning("Failed to check existing semantic embeddings: %s", e)
        products = self.search(domain, order="write_date desc", limit=limit)

        result = []
        for product in products:
            result.append({
                "id": product.id,
                "embedding_text": product._get_embedding_text(),
                "content_hash": product._get_embedding_content_hash(),
            })
        return result

    @api.model
    def write_product_embeddings(self, payloads):
        if not isinstance(payloads, list):
            return {"success": False, "updated": 0, "errors": ["payloads must be a list"]}

        updated = 0
        errors = []
        for payload in payloads:
            product_id = payload.get("id")
            embedding = payload.get("embedding")
            content_hash = payload.get("content_hash")

            if not product_id or not isinstance(embedding, list) or len(embedding) != 384 or not content_hash:
                errors.append(f"Invalid embedding payload for product {product_id or 'unknown'}")
                continue

            product = self.browse(int(product_id)).exists()
            if not product:
                errors.append(f"Product {product_id} not found")
                continue

            try:
                with self.env.cr.savepoint():
                    self.env.cr.execute("SELECT 1 FROM information_schema.tables WHERE table_name = 'pili_product_embedding';")
                    if not self.env.cr.fetchone():
                        if product._write_json_embedding_fallback(embedding, content_hash):
                            updated += 1
                        else:
                            errors.append(f"Product {product_id}: invalid embedding payload")
                        continue

                    self.env.cr.execute("""
                        INSERT INTO pili_product_embedding (product_tmpl_id, embedding, embedding_source, content_hash, updated_at)
                        VALUES (%s, %s::vector, %s, %s, NOW())
                        ON CONFLICT (product_tmpl_id)
                        DO UPDATE SET
                            embedding = EXCLUDED.embedding,
                            embedding_source = EXCLUDED.embedding_source,
                            content_hash = EXCLUDED.content_hash,
                            updated_at = NOW();
                    """, (product.id, str(embedding), "semantic_text", content_hash))
                    product.with_context(skip_pili_embedding_dirty=True).write({"pili_embedding_dirty": False})
                    updated += 1
            except Exception as e:
                if product._write_json_embedding_fallback(embedding, content_hash):
                    updated += 1
                    _logger.warning(
                        "pgvector write failed for product %s; stored JSON fallback embedding instead: %s",
                        product_id, e
                    )
                else:
                    errors.append(f"Product {product_id}: {e}")
                    _logger.warning("Failed to write semantic embedding for product %s: %s", product_id, e)

        return {"success": not errors, "updated": updated, "errors": errors}

    @api.model
    def get_embedding_sync_stats(self):
        stats = {
            "total_recommendable": self.search_count(self._recommendation_product_domain()),
            "dirty": self.search_count(self._recommendation_product_domain([
                ("pili_embedding_dirty", "=", True),
            ])),
            "semantic_text": 0,
            "semantic_json": self.search_count(self._recommendation_product_domain([
                ("pili_embedding_source", "=", "semantic_json"),
                ("pili_embedding_json", "!=", False),
            ])),
            "embedded": 0,
        }
        try:
            with self.env.cr.savepoint():
                self.env.cr.execute("SELECT 1 FROM information_schema.tables WHERE table_name = 'pili_product_embedding';")
                if not self.env.cr.fetchone():
                    return stats

                self.env.cr.execute("""
                    SELECT
                        COUNT(*) FILTER (WHERE embedding IS NOT NULL),
                        COUNT(*) FILTER (WHERE embedding_source = 'semantic_text' AND embedding IS NOT NULL)
                    FROM pili_product_embedding;
                """)
                embedded, semantic_text = self.env.cr.fetchone()
                stats["embedded"] = int(embedded or 0)
                stats["semantic_text"] = int(semantic_text or 0)
        except Exception as e:
            _logger.warning("Failed to read embedding sync stats: %s", e)
        return stats

    def get_similar_products(self, limit=10):
        """
        Phase 1: Rule-based similarity score.
        Phase 2: Hybrid vector similarity.
        """
        self.ensure_one()
        limit = int(limit)
        bucket = self._recommendation_bucket()

        # First, try to fetch vector-based similar products if table exists (Phase 2)
        try:
            with self.env.cr.savepoint():
                self.env.cr.execute("""
                    SELECT EXISTS (
                        SELECT FROM information_schema.tables
                        WHERE table_name = 'pili_product_embedding'
                    );
                """)
                table_exists = self.env.cr.fetchone()[0]
                if table_exists:
                    self.env.cr.execute(
                        "SELECT EXISTS (SELECT 1 FROM pili_product_embedding WHERE product_tmpl_id = %s AND embedding IS NOT NULL);",
                        (self.id,)
                    )
                    has_emb = self.env.cr.fetchone()[0]
                    if has_emb:
                        self.env.cr.execute("""
                            SELECT product_tmpl_id,
                                   GREATEST(0, 1 - (embedding <=> (
                                       SELECT embedding FROM pili_product_embedding WHERE product_tmpl_id = %s LIMIT 1
                                   ))) AS similarity_score
                            FROM pili_product_embedding
                            WHERE product_tmpl_id != %s
                              AND embedding IS NOT NULL
                            ORDER BY embedding <=> (
                                SELECT embedding FROM pili_product_embedding WHERE product_tmpl_id = %s LIMIT 1
                            ) ASC
                            LIMIT %s;
                        """, (self.id, self.id, self.id, limit * 12))
                        vector_results = self.env.cr.fetchall()
                        if vector_results:
                            vector_ids = [row[0] for row in vector_results]
                            products = self.search(self._recommendation_product_domain([
                                ("id", "in", vector_ids),
                            ]))
                            ordered_products = self._filter_similar_candidates(
                                products._ordered_by_ids(vector_ids)
                            )[:limit]
                            if ordered_products:
                                meta_by_id = {
                                    row[0]: {
                                        "score": round(float(row[1] or 0), 6),
                                        "recommendation_source": "vector",
                                        "reason": "Similar style and product embedding",
                                    }
                                    for row in vector_results
                                }
                                return ordered_products._read_format_recommendation(meta_by_id)
        except Exception as e:
            _logger.warning("Vector search query failed, fallback to rule-based: %s", e)

        json_source_embedding = self._get_json_embedding()
        if json_source_embedding:
            json_candidates = self.search(self._recommendation_product_domain([
                ("id", "!=", self.id),
                ("pili_embedding_json", "!=", False),
            ]), limit=limit * 20)
            json_candidates = self._filter_similar_candidates(json_candidates)
            json_scored = self._sort_by_json_similarity(json_candidates, limit, json_source_embedding)
            if json_scored:
                products = self.env["product.template"]
                meta_by_id = {}
                for product, score in json_scored:
                    products |= product
                    meta_by_id[product.id] = {
                        "score": round(float(score or 0), 6),
                        "recommendation_source": "semantic_json",
                        "reason": "Similar semantic product embedding",
                    }
                return products._read_format_recommendation(meta_by_id)

        # Fallback / Phase 1: Pure Rule-based scoring
        if bucket == "unknown":
            domain = self._recommendation_product_domain([
                ("id", "!=", self.id),
            ])
            if self.categ_id:
                domain.append(("categ_id", "=", self.categ_id.id))
        else:
            domain = self._candidate_domain_for_bucket(bucket, [("id", "!=", self.id)])

        candidates = self.search(domain, limit=limit * 3)
        candidates = self._filter_similar_candidates(candidates)

        # If no candidates in the exact same category, look wider
        if bucket == "unknown" and not candidates and self.categ_id and self.categ_id.parent_id:
            candidates = self.search(self._recommendation_product_domain([
                ("id", "!=", self.id),
                ("categ_id", "child_of", self.categ_id.parent_id.id)
            ]), limit=limit * 3)
            candidates = self._filter_similar_candidates(candidates)

        if not candidates:
            return []

        scored_candidates = []
        for prod in candidates:
            score = 0
            
            # Category match (35 pts)
            if prod.categ_id == self.categ_id:
                score += 35
                
            # Style match (25 pts)
            common_styles = set(prod.pili_style_tag_ids.ids) & set(self.pili_style_tag_ids.ids)
            if common_styles:
                score += 25
                
            # Color family match (15 pts)
            if prod.pili_color_family and prod.pili_color_family == self.pili_color_family:
                score += 15
                
            # Price similarity (10 pts)
            if self.list_price > 0:
                price_diff = abs(prod.list_price - self.list_price) / self.list_price
                if price_diff <= 0.1:
                    score += 10
                elif price_diff <= 0.25:
                    score += 5
                    
            # Stock availability (5 pts)
            if prod.qty_available > 0:
                score += 5
                
            # Recommendation priority (5 pts)
            score += min(prod.pili_recommendation_priority, 5)

            scored_candidates.append((prod, score))

        # Sort by score descending and return the top `limit` results
        scored_candidates.sort(key=lambda x: x[1], reverse=True)
        top_candidates = self.env["product.template"]
        score_meta = {}
        for prod, score in scored_candidates[:limit]:
            top_candidates |= prod
            score_meta[prod.id] = {
                "score": score,
                "recommendation_source": "rule",
                "reason": "Matches category, style, color, price or stock signals",
            }

        return top_candidates._read_format_recommendation(score_meta)

    @api.model
    def get_trending_products(self, limit=10):
        """
        Phase 1: Retrieve trending products based on recommendation priority and sale status.
        """
        limit = int(limit)
        domain = self._recommendation_product_domain()
        
        # Sort by recommendation priority desc, then list_price or date
        products = self.search(domain, order="pili_recommendation_priority desc, write_date desc", limit=limit)
        meta_by_id = {
            product.id: {
                "score": max(product.pili_recommendation_priority, 0),
                "recommendation_source": "trending",
                "reason": "Prioritized or recently updated product",
            }
            for product in products
        }
        return products._read_format_recommendation(meta_by_id)

    def get_outfit_products(self, limit=10):
        """
        Find outfits matching this product.
        Uses manual rules in pili.outfit.rule, falls back to category-based matching.
        """
        self.ensure_one()
        limit = int(limit)

        # 1. Search manual rules using prefix notation domain securely
        domain_rules = [("active", "=", True)]
        if self.categ_id:
            domain_rules += ["|", ("base_category_ids", "in", self.categ_id.ids), ("base_category_ids", "=", False)]
        else:
            domain_rules.append(("base_category_ids", "=", False))

        if self.pili_color_family:
            domain_rules += ["|", ("base_color_family", "=", self.pili_color_family), ("base_color_family", "=", False)]
        else:
            domain_rules.append(("base_color_family", "=", False))

        matching_rules = self.env["pili.outfit.rule"].search(domain_rules)

        # Filter rules by styles manually to mimic many2many check
        if matching_rules and self.pili_style_tag_ids:
            matching_rules = matching_rules.filtered(
                lambda r: not r.base_style_ids or (set(r.base_style_ids.ids) & set(self.pili_style_tag_ids.ids))
            )

        candidates = self.env["product.template"]

        if matching_rules:
            # Gather criteria from matching rules
            recommended_categs = matching_rules.mapped("recommended_category_ids")
            recommended_styles = matching_rules.mapped("recommended_style_ids")
            recommended_colors = [r.recommended_color_family for r in matching_rules if r.recommended_color_family]

            domain = self._recommendation_product_domain([
                ("id", "!=", self.id),
            ])
            
            subdomain = []
            if recommended_categs:
                subdomain.append(("categ_id", "in", recommended_categs.ids))
            if recommended_styles:
                subdomain.append(("pili_style_tag_ids", "in", recommended_styles.ids))
            if recommended_colors:
                subdomain.append(("pili_color_family", "in", recommended_colors))

            if subdomain:
                # Build OR structure
                if len(subdomain) > 1:
                    or_domain = ["|"] * (len(subdomain) - 1)
                    for item in subdomain:
                        or_domain.append(item)
                    domain += or_domain
                else:
                    domain.append(subdomain[0])

                candidates = self.search(domain)
                candidates = candidates.filtered(
                    lambda p: self._is_same_gender(p)
                )

        # Sort candidates using vector similarity if available
        if candidates:
            sorted_candidates = self._sort_by_vector_similarity(candidates, limit)
            if sorted_candidates:
                return sorted_candidates._read_format_recommendation(
                    default_source="outfit_rule",
                    default_reason="Matches configured outfit rule"
                )

        # 2. Safe product-family fallback if no rule match.
        outfit_candidates = self.env["product.template"]
        for target_bucket in self._outfit_fallback_buckets():
            bucket_candidates = self.search(
                self._candidate_domain_for_bucket(target_bucket, [("id", "!=", self.id)]),
                limit=limit * 4
            )
            bucket_candidates = bucket_candidates.filtered(
                lambda p: self._is_same_gender(p)
            )
            outfit_candidates |= bucket_candidates
        if outfit_candidates:
            sorted_candidates = self._sort_by_vector_similarity(outfit_candidates, limit)
            return sorted_candidates._read_format_recommendation(
                default_source="outfit_category",
                default_reason="Matches compatible outfit product family"
            )

        # Do not guess outfits outside configured rules or compatible category
        # mappings; returning empty is safer than recommending the wrong item type.
        return []

    def _sort_by_vector_similarity(self, candidates, limit):
        """
        Helper to sort a recordset of candidates by cosine similarity to self via raw SQL.
        """
        self.ensure_one()
        if not candidates:
            return candidates
        
        try:
            with self.env.cr.savepoint():
                self.env.cr.execute("""
                    SELECT EXISTS (
                        SELECT FROM information_schema.tables
                        WHERE table_name = 'pili_product_embedding'
                    );
                """)
                table_exists = self.env.cr.fetchone()[0]
                if table_exists:
                    self.env.cr.execute(
                        "SELECT EXISTS (SELECT 1 FROM pili_product_embedding WHERE product_tmpl_id = %s AND embedding IS NOT NULL);",
                        (self.id,)
                    )
                    if not self.env.cr.fetchone()[0]:
                        return candidates[:limit]

                    candidate_ids = candidates.ids
                    self.env.cr.execute("""
                        SELECT product_tmpl_id
                        FROM pili_product_embedding
                        WHERE product_tmpl_id IN %s
                          AND embedding IS NOT NULL
                        ORDER BY embedding <=> (
                            SELECT embedding FROM pili_product_embedding WHERE product_tmpl_id = %s LIMIT 1
                        ) ASC
                        LIMIT %s;
                    """, (tuple(candidate_ids), self.id, limit))
                    vector_results = self.env.cr.fetchall()
                    if vector_results:
                        sorted_ids = [r[0] for r in vector_results]
                        sorted_records = candidates._ordered_by_ids(sorted_ids)
                        remaining = candidates - sorted_records
                        return sorted_records | remaining[:limit - len(sorted_records)]
        except Exception as e:
            _logger.warning("Sorting by vector similarity failed: %s", e)

        json_scored = self._sort_by_json_similarity(candidates, limit)
        if json_scored:
            sorted_records = self.env["product.template"]
            for product, _score in json_scored:
                sorted_records |= product
            return sorted_records

        return candidates[:limit]

    def _sort_by_json_similarity(self, candidates, limit, source_embedding=None):
        self.ensure_one()
        if not candidates:
            return []

        source_embedding = source_embedding or self._get_json_embedding()
        if not source_embedding:
            return []

        scored = []
        for candidate in candidates:
            candidate_embedding = candidate._get_json_embedding()
            if not candidate_embedding:
                continue
            score = self._cosine_similarity(source_embedding, candidate_embedding)
            scored.append((candidate, score))

        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:limit]

    def _ordered_by_ids(self, ordered_ids):
        """Return this recordset in the exact order supplied by ordered_ids."""
        ordered_records = self.env["product.template"]
        by_id = {record.id: record for record in self}
        for record_id in ordered_ids:
            record = by_id.get(record_id)
            if record:
                ordered_records |= record
        return ordered_records

    def get_co_purchased_products(self, limit=10):
        self.ensure_one()
        limit = int(limit)

        try:
            with self.env.cr.savepoint():
                # SQL query to find other products bought together in confirmed sales orders
                self.env.cr.execute("""
                    SELECT sol_other.product_template_id, COUNT(sol_other.id) as freq
                    FROM sale_order_line sol_this
                    JOIN sale_order_line sol_other ON sol_this.order_id = sol_other.order_id
                    WHERE sol_this.product_template_id = %s
                      AND sol_other.product_template_id != %s
                      AND sol_this.state = 'sale'
                      AND sol_other.state = 'sale'
                    GROUP BY sol_other.product_template_id
                    ORDER BY freq DESC
                    LIMIT %s;
                """, (self.id, self.id, limit))

                results = self.env.cr.fetchall()
        except Exception as e:
            _logger.warning("Co-purchase query failed, fallback to similar products: %s", e)
            return self.get_similar_products(limit)

        if not results:
            # Fallback to similar products
            return self.get_similar_products(limit)
            
        prod_ids = [r[0] for r in results]
        products = self.search(self._recommendation_product_domain([
            ("id", "in", prod_ids),
        ]))
        
        sorted_products = products._ordered_by_ids(prod_ids)
        max_count = max([row[1] for row in results] or [1])
        meta_by_id = {
            row[0]: {
                "score": round(float(row[1]) / float(max_count), 6),
                "recommendation_source": "co_purchase",
                "reason": "Frequently purchased together",
                "co_purchase_count": row[1],
            }
            for row in results
        }
        return sorted_products._read_format_recommendation(meta_by_id)

    def _read_format_recommendation(self, meta_by_id=None, default_source="rule", default_reason="Recommended product"):
        """
        Helper method to format product templates into clean dictionaries for JSON output
        """
        meta_by_id = meta_by_id or {}
        result = []
        for prod in self:
            meta = meta_by_id.get(prod.id, {})
            image_data = prod.image_256 or prod.image_128 or prod.image_1920 or False
            if image_data:
                image_b64 = image_data if isinstance(image_data, str) else image_data.decode("utf-8")
                image_uri = f"data:image/png;base64,{image_b64}"
            else:
                image_uri = ""
            result.append({
                "id": prod.id,
                "name": prod.name,
                "price": prod.list_price,
                "list_price": prod.list_price,
                "image_1920": image_uri,
                "category_id": prod.categ_id.id if prod.categ_id else None,
                "category_name": prod.categ_id.name if prod.categ_id else "",
                "color_family": prod.pili_color_family or "",
                "style_tags": [style.name for style in prod.pili_style_tag_ids],
                "style_ids": prod.pili_style_tag_ids.ids,
                "image_url": image_uri,
                "qty_available": prod.qty_available,
                "stock_qty": prod.qty_available,
                "score": meta.get("score", 0),
                "recommendation_source": meta.get("recommendation_source", default_source),
                "reason": meta.get("reason", default_reason),
                "co_purchase_count": meta.get("co_purchase_count", 0),
                "recommendation_priority": prod.pili_recommendation_priority,
            })
        return result
