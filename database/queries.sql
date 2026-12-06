-- Example data + the queries an interviewer is likely to ask about.
-- Run:  sqlite3 :memory: < schema.sql < queries.sql   (or: python run_sql.py)

INSERT INTO sources (id, name, base_url) VALUES
  (1, 'StoreA', 'https://storea.example'),
  (2, 'StoreB', 'https://storeb.example');

INSERT INTO products (id, canonical_title, category) VALUES
  (1, 'Oslo Sofa', 'sofa'),
  (2, 'Bergen Dining Table', 'table');

INSERT INTO variants (id, product_id, name) VALUES
  (1, 1, '3-seat, grey'),
  (2, 1, '2-seat, grey'),
  (3, 2, '180 cm, oak');

INSERT INTO listings (id, source_id, variant_id, external_sku, url, title) VALUES
  (1, 1, 1, 'A-100', 'https://storea.example/oslo-3', 'Oslo Sofa, 3-Seat'),
  (2, 2, 1, 'B-555', 'https://storeb.example/oslo',   'oslo sofa 3 seat'),
  (3, 1, 3, 'A-200', 'https://storea.example/bergen', 'Bergen Table 180');

INSERT INTO evidence (id, listing_id, kind, excerpt) VALUES
  (1, 1, 'page_text', '83" W x 35" D x 31" H'),
  (2, 2, 'llm_extraction', 'Width 211 cm');

INSERT INTO dimensions (variant_id, kind, value_m, confidence, evidence_id, is_chosen) VALUES
  (1, 'width', 2.108, 1.0, 1, 1),
  (1, 'width', 2.11,  0.8, 2, 0),   -- second source disagrees by 2 mm
  (1, 'depth', 0.889, 1.0, 1, 1),
  (1, 'height', 0.787, 1.0, 1, 1);

INSERT INTO assets (id, variant_id) VALUES (1, 1), (2, 3);
INSERT INTO asset_versions (asset_id, version, file_url, generator, status) VALUES
  (1, 1, 's3://assets/oslo-3/v1.glb', 'manufacturer_model', 'needs_review'),
  (1, 2, 's3://assets/oslo-3/v2.glb', 'manufacturer_model', 'published'),
  (2, 1, 's3://assets/bergen/v1.glb', 'procedural/table@1.0', 'rejected');


-- Q1. LEFT JOIN: which variants have NO published asset yet? (the work queue)
--     Inner join would drop variants with no asset at all, which are exactly
--     the ones we want. LEFT JOIN keeps them, with NULLs on the right side.
.print '\nQ1 variants without a published asset'
SELECT p.canonical_title, v.name
FROM variants v
JOIN products p        ON p.id = v.product_id
LEFT JOIN assets a     ON a.variant_id = v.id
LEFT JOIN asset_versions av ON av.asset_id = a.id AND av.status = 'published'
WHERE av.id IS NULL;


-- Q2. UPSERT: re-scraping the same listing must not create a duplicate.
--     ON CONFLICT uses the UNIQUE (source_id, external_sku) constraint.
--     (Postgres syntax is the same; MySQL uses ON DUPLICATE KEY UPDATE.)
.print '\nQ2 upsert: listing count before and after re-scraping A-100'
SELECT COUNT(*) AS listings FROM listings;
INSERT INTO listings (source_id, external_sku, url, title)
VALUES (1, 'A-100', 'https://storea.example/oslo-3', 'Oslo Sofa 3-Seat (new title)')
ON CONFLICT (source_id, external_sku)
DO UPDATE SET title = excluded.title, scraped_at = CURRENT_TIMESTAMP;
SELECT COUNT(*) AS listings, (SELECT title FROM listings WHERE external_sku = 'A-100') AS title FROM listings;


-- Q3. Provenance: show each chosen dimension with WHERE it came from.
.print '\nQ3 chosen dimensions with their evidence'
SELECT d.kind, d.value_m, e.kind AS evidence_kind, e.excerpt, s.name AS source
FROM dimensions d
JOIN evidence e ON e.id = d.evidence_id
JOIN listings l ON l.id = e.listing_id
JOIN sources s  ON s.id = l.source_id
WHERE d.variant_id = 1 AND d.is_chosen = 1;


-- Q4. GROUP BY + HAVING: sources that disagree on a dimension by > 1 mm.
--     Good candidates for human review.
.print '\nQ4 conflicting dimensions'
SELECT variant_id, kind, MIN(value_m) AS lo, MAX(value_m) AS hi, COUNT(*) AS values_seen
FROM dimensions
GROUP BY variant_id, kind
HAVING MAX(value_m) - MIN(value_m) > 0.001;


-- Q5. Latest version per asset (a classic): window function.
.print '\nQ5 latest version of each asset'
SELECT asset_id, version, status
FROM (
  SELECT av.*, ROW_NUMBER() OVER (PARTITION BY asset_id ORDER BY version DESC) AS rn
  FROM asset_versions av
)
WHERE rn = 1;


-- Q6. TRANSACTION: publishing a new version is several writes that must
--     happen together. If any fails, ROLLBACK undoes all of them (Atomicity).
.print '\nQ6 transaction: publish v3 atomically'
BEGIN;
  UPDATE asset_versions SET status = 'superseded' WHERE asset_id = 1 AND status = 'published';
  INSERT INTO asset_versions (asset_id, version, file_url, generator, status)
  VALUES (1, 3, 's3://assets/oslo-3/v3.glb', 'manufacturer_model', 'published');
COMMIT;
SELECT version, status FROM asset_versions WHERE asset_id = 1 ORDER BY version;


-- Q7. INDEX: ask the database how it will run a query.
--     "SEARCH ... USING INDEX" = uses the index (O(log n)).
--     "SCAN" = reads every row (O(n)).
.print '\nQ7 query plans'
EXPLAIN QUERY PLAN SELECT * FROM dimensions WHERE variant_id = 1 AND kind = 'width';
EXPLAIN QUERY PLAN SELECT * FROM dimensions WHERE value_m > 2;


-- N+1, in words (it's an application problem, not a SQL one):
--   BAD:  products = SELECT * FROM products;        -- 1 query
--         for p in products: SELECT ... WHERE product_id = p.id   -- N queries
--   GOOD: one JOIN, or SELECT ... WHERE product_id IN (1, 2, 3)   -- 1 query
