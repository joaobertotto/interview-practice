# Interview practice: data-pipeline problems in Python

Three small problems from a furniture/3D asset ingestion pipeline, with tests and commented solutions.

| Problem | Topic | Solution |
| --- | --- | --- |
| Parse dimension strings (`72" W x 30" D`, `183 x 76 cm`) into meters | Regex, unit normalization, input validation | `solutions/p1_parse_dimensions.py` |
| Order pipeline steps by their dependencies | Topological sort (Kahn's algorithm), cycle detection, O(V + E) | `solutions/p2_execution_order.py` |
| Deduplicate products scraped from several retailers | Hash-map bucketing, tolerance comparison, floating-point precision | `solutions/p3_dedupe_products.py` |

## Run

```bash
pip install pytest
pytest practice.py -q              # practice stubs (fail until solved)
python3 solutions/p1_parse_dimensions.py
python3 solutions/p2_execution_order.py
python3 solutions/p3_dedupe_products.py
```

## Procedural furniture

`procedural-furniture/` holds a JSON spec → headless Blender → GLB → validation pipeline. See its [README](procedural-furniture/README.md).

## Database

`database/` holds a schema for products, variants, listings, dimensions with source evidence, versioned assets and ingestion jobs, plus example queries (LEFT JOIN, upsert, provenance, GROUP BY/HAVING, window function, transaction, index plans). Run `python database/run_sql.py`.
