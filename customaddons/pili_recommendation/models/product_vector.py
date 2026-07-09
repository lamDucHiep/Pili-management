# -*- coding: utf-8 -*-

from odoo import models, fields, api
import logging

_logger = logging.getLogger(__name__)


class PiliProductEmbedding(models.Model):
    _name = "pili.product.embedding"
    _description = "Pili Product Vector Embeddings"
    _table = "pili_product_embedding"
    _auto = False  # Custom table creation since ORM does not support vector types

    product_tmpl_id = fields.Many2one("product.template", string="Product Template", required=True)
    embedding_source = fields.Char(string="Embedding Source")
    content_hash = fields.Char(string="Content Hash")
    updated_at = fields.Datetime(string="Updated At")

    def init(self):
        """
        Manually create table for pgvector if extension is available
        """
        # Check extension
        self.env.cr.execute("SELECT 1 FROM pg_extension WHERE extname = 'vector';")
        extension_exists = self.env.cr.fetchone()
        
        if not extension_exists:
            try:
                # Use SQL Savepoint to prevent aborting the main installation transaction on failure
                self.env.cr.execute("SAVEPOINT pgvector_init;")
                self.env.cr.execute("CREATE EXTENSION IF NOT EXISTS vector;")
                self.env.cr.execute("RELEASE SAVEPOINT pgvector_init;")
                extension_exists = True
                _logger.info("Successfully enabled pgvector extension on the database.")
            except Exception as e:
                try:
                    self.env.cr.execute("ROLLBACK TO SAVEPOINT pgvector_init;")
                except Exception:
                    pass
                _logger.warning(
                    "pgvector extension not installed and could not be created automatically. "
                    "Vector search features will fall back to rule-based: %s", e
                )
                return

        # Create table with vector type (dim=384 compatible with All-MiniLM-L6-v2)
        self.env.cr.execute("""
            CREATE TABLE IF NOT EXISTS pili_product_embedding (
                id serial PRIMARY KEY,
                product_tmpl_id integer NOT NULL UNIQUE,
                embedding vector(384),
                embedding_source varchar(100),
                content_hash varchar(100),
                updated_at timestamp DEFAULT CURRENT_TIMESTAMP
            );
        """)
        
        # Create cosine distance index for faster nearest neighbor search
        try:
            self.env.cr.execute("""
                CREATE INDEX IF NOT EXISTS pili_product_embedding_cos_idx 
                ON pili_product_embedding USING hnsw (embedding vector_cosine_ops);
            """)
            _logger.info("Created HNSW index on pili_product_embedding.")
        except Exception:
            self.env.cr.rollback()
            try:
                # Fallback to ivfflat if HNSW is not supported on this pgvector version
                self.env.cr.execute("""
                    CREATE INDEX IF NOT EXISTS pili_product_embedding_cos_idx 
                    ON pili_product_embedding USING ivfflat (embedding vector_cosine_ops);
                """)
                _logger.info("Created IVFFlat index on pili_product_embedding.")
            except Exception as e:
                self.env.cr.rollback()
                _logger.warning("Could not create vector index (pgvector version issue?): %s", e)
