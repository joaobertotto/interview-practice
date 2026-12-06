# Procedural furniture pipeline

A small version of a furniture-ingestion pipeline: **JSON spec → headless Blender → GLB → validation report**.

```
specs/*.json ──► generate_table.py ──► out/<id>.glb ──► validate_asset.py ──► out/<id>.report.json
                 (Blender, bmesh)                       (trimesh)
                        ▲
                 run_pipeline.py: job ids, structured logs, retries with backoff
```

| File | What it does |
| --- | --- |
| `generate_table.py` | Builds a parametric table (top + 4 legs) with `bmesh`, adds UVs and a PBR material, exports GLB. Rejects impossible specs (exit code 2). |
| `validate_asset.py` | Checks the GLB: dimensions vs. spec (±5 mm), origin on the floor, polycount, UVs, degenerate faces, inside-out parts. Writes a JSON report with expected / actual / fix for each check. |
| `run_pipeline.py` | Runs every spec as a job. Retries transient failures with exponential backoff, never retries bad specs, logs one JSON line per stage. |

## Run

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python run_pipeline.py
```

If Blender is installed and on your PATH, the pipeline uses it (`blender -b -P ...`) instead of the `bpy` module.

Expected result: the two tables are `published`; `broken_legs` is `rejected_spec` because its legs would overlap.

## Conventions

- Specs can be in cm, mm, m, in or ft; everything is converted to meters first.
- Blender is Z-up; glTF is Y-up. The exporter converts, so in the GLB: width = X, height = Y, depth = Z.
- The origin is at floor level, centred under the object, so placing it in a room needs no offsets.

## Try next

- Validate one table against another table's spec to see a failing `dimensions` check:
  `python validate_asset.py specs/coffee_table.json out/dining_table.glb`
- Add a `leg_style` option (round legs via a cylinder) or a `chair` type.
- Add a check that the legs actually touch the floor and the top.
