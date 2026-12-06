-- Furniture ingestion schema (SQLite dialect; notes say what changes in Postgres).
--
-- The story the tables tell:
--   a SOURCE (retailer) has LISTINGS of a product
--   listings point to one canonical PRODUCT / VARIANT (dedupe happens here)
--   every DIMENSION remembers the EVIDENCE it came from (provenance)
--   each variant has an ASSET with numbered VERSIONS, each with a validation report
--   INGESTION_JOBS track every pipeline run, so failures are inspectable

PRAGMA foreign_keys = ON;  -- SQLite needs this; Postgres always enforces FKs

-- Retailers / manufacturers we scrape from.
CREATE TABLE sources (
    id        INTEGER PRIMARY KEY,
    name      TEXT NOT NULL UNIQUE,
    base_url  TEXT NOT NULL
);

-- One real-world product, deduplicated across sources.
CREATE TABLE products (
    id               INTEGER PRIMARY KEY,
    canonical_title  TEXT NOT NULL,
    category         TEXT NOT NULL CHECK (category IN ('table', 'chair', 'sofa', 'bed', 'storage', 'other')),
    created_at       TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- A specific purchasable version: size, colour, material.
-- Dimensions belong HERE, not on products: a 2-seat and 3-seat sofa differ.
CREATE TABLE variants (
    id          INTEGER PRIMARY KEY,
    product_id  INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,            -- e.g. "3-seat, oak"
    material    TEXT,
    color       TEXT
);

-- What a source actually says about a variant. Same variant, many listings.
CREATE TABLE listings (
    id            INTEGER PRIMARY KEY,
    source_id     INTEGER NOT NULL REFERENCES sources(id),
    variant_id    INTEGER REFERENCES variants(id),   -- NULL until matched/deduped
    external_sku  TEXT NOT NULL,                     -- the retailer's own id
    url           TEXT NOT NULL,
    title         TEXT NOT NULL,
    raw           TEXT,                              -- raw scraped JSON (Postgres: JSONB)
    scraped_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    -- The natural key: one retailer never has two products with the same SKU.
    -- This is what makes re-scraping safe with an UPSERT.
    UNIQUE (source_id, external_sku)
);

-- Where a fact came from. "Source evidence" in the job description.
CREATE TABLE evidence (
    id          INTEGER PRIMARY KEY,
    listing_id  INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL CHECK (kind IN ('page_text', 'spec_sheet', 'image', 'llm_extraction', 'manual')),
    excerpt     TEXT,          -- the exact text, e.g. '72" W x 30" D x 29.5" H'
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Normalized dimensions, always in meters, each tied to its evidence.
-- Several rows per kind are allowed (sources can disagree); is_chosen marks
-- the value the pipeline actually uses.
CREATE TABLE dimensions (
    id           INTEGER PRIMARY KEY,
    variant_id   INTEGER NOT NULL REFERENCES variants(id) ON DELETE CASCADE,
    kind         TEXT NOT NULL CHECK (kind IN ('width', 'depth', 'height', 'seat_height', 'diameter')),
    value_m      REAL NOT NULL CHECK (value_m > 0),
    confidence   REAL NOT NULL DEFAULT 1.0 CHECK (confidence BETWEEN 0 AND 1),
    evidence_id  INTEGER REFERENCES evidence(id),
    is_chosen    INTEGER NOT NULL DEFAULT 0      -- boolean (Postgres: BOOLEAN)
);

-- One 3D asset per variant...
CREATE TABLE assets (
    id          INTEGER PRIMARY KEY,
    variant_id  INTEGER NOT NULL UNIQUE REFERENCES variants(id) ON DELETE CASCADE
);

-- ...with numbered versions. Never overwrite a version: create a new one.
-- That keeps history and lets you roll back.
CREATE TABLE asset_versions (
    id                 INTEGER PRIMARY KEY,
    asset_id           INTEGER NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    version            INTEGER NOT NULL,
    file_url           TEXT NOT NULL,
    generator          TEXT NOT NULL,            -- e.g. 'procedural/table@1.2', 'manufacturer_model'
    status             TEXT NOT NULL CHECK (status IN ('generated', 'needs_review', 'published', 'superseded', 'rejected')),
    validation_report  TEXT,                     -- JSON from validate_asset.py (Postgres: JSONB)
    created_at         TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (asset_id, version)
);

-- Every pipeline run. Makes failures and costs queryable.
CREATE TABLE ingestion_jobs (
    id           INTEGER PRIMARY KEY,
    listing_id   INTEGER REFERENCES listings(id),
    stage        TEXT NOT NULL,     -- scrape / extract / normalize / generate / validate / publish
    status       TEXT NOT NULL CHECK (status IN ('queued', 'running', 'succeeded', 'failed', 'dead')),
    attempts     INTEGER NOT NULL DEFAULT 0,
    error        TEXT,
    cost_usd     REAL,              -- e.g. LLM tokens + compute
    started_at   TEXT,
    finished_at  TEXT
);

-- Indexes: one for each common lookup. Foreign keys are NOT indexed
-- automatically in SQLite or Postgres, and joins on them get slow without one.
CREATE INDEX idx_variants_product    ON variants(product_id);
CREATE INDEX idx_listings_variant    ON listings(variant_id);
CREATE INDEX idx_dimensions_variant  ON dimensions(variant_id, kind);
CREATE INDEX idx_versions_asset      ON asset_versions(asset_id, version);
CREATE INDEX idx_jobs_status         ON ingestion_jobs(status, stage);
