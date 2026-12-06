"""
Tests for validate_asset.py: build deliberately broken models and check that
the right check fails (and that a good model passes everything).

    pytest test_validator.py -q

Why test a validator with broken inputs? A check that never fails is
useless; these tests prove each check catches the problem it's meant to.
The models are built with trimesh (no Blender needed), so the tests are fast.
"""

import json

import pytest
import trimesh

# Spec: a 1.0 x 0.5 x 0.75 m table (w x d x h), 4 cm top, 5 cm legs.
SPEC = {"id": "t", "type": "table", "unit": "m",
        "width": 1.0, "depth": 0.5, "height": 0.75,
        "top_thickness": 0.04, "leg_size": 0.05, "leg_inset": 0.0}

W, D, H, T, LEG = 1.0, 0.5, 0.75, 0.04, 0.05


def box(lo, hi):
    """Axis-aligned box from two corners, in glTF axes (Y = up)."""
    lo, hi = list(lo), list(hi)
    extents = [h - l for l, h in zip(lo, hi)]
    centre = [(l + h) / 2 for l, h in zip(lo, hi)]
    return trimesh.creation.box(extents=extents,
                                transform=trimesh.transformations.translation_matrix(centre))


def table(leg_height=H - T, leg_bottom=0.0, flip_one_leg=False):
    """A table in glTF axes: X = width, Y = height, Z = depth."""
    parts = [box((-W / 2, H - T, -D / 2), (W / 2, H, D / 2))]          # top
    for sx in (-1, 1):
        for sz in (-1, 1):
            cx, cz = sx * (W / 2 - LEG / 2), sz * (D / 2 - LEG / 2)
            parts.append(box((cx - LEG / 2, leg_bottom, cz - LEG / 2),
                             (cx + LEG / 2, leg_bottom + leg_height, cz + LEG / 2)))
    if flip_one_leg:
        parts[1].invert()               # reverse face winding = inside-out
    mesh = trimesh.util.concatenate(parts)
    # Give it UVs so the "uvs" check passes (we're testing other checks).
    uv = mesh.vertices[:, [0, 2]]
    mesh.visual = trimesh.visual.TextureVisuals(uv=uv)
    return mesh


@pytest.fixture
def run(tmp_path):
    """Write spec + mesh to temp files, run the validator, return {check: passed}."""
    from validate_asset import validate

    def _run(mesh, spec=SPEC):
        spec_path = tmp_path / "spec.json"
        glb_path = tmp_path / "asset.glb"
        spec_path.write_text(json.dumps(spec))
        mesh.export(glb_path)
        report = validate(str(spec_path), str(glb_path))
        return {c["check"]: c["passed"] for c in report["checks"]}

    return _run


def test_good_table_passes_everything(run):
    results = run(table())
    assert all(results.values()), results


def test_wrong_size_fails_dimensions(run):
    # Spec says the table is in cm: 1.0 cm wide -> the model is 100x too big.
    results = run(table(), spec={**SPEC, "unit": "cm"})
    assert results["dimensions"] is False


def test_floating_model_fails_origin(run):
    mesh = table()
    mesh.apply_translation([0, 0.10, 0])      # lift 10 cm off the floor
    assert run(mesh)["origin"] is False


def test_short_legs_fail_leg_contact(run):
    # Legs 5 cm too short, starting at the floor: they don't reach the top.
    results = run(table(leg_height=H - T - 0.05))
    assert results["leg_contact"] is False
    assert results["dimensions"] is True       # overall size is still right!


def test_inside_out_leg_fails_winding(run):
    assert run(table(flip_one_leg=True))["winding"] is False


def test_too_many_triangles_fails_polycount(run, monkeypatch):
    import validate_asset
    monkeypatch.setattr(validate_asset, "TRIANGLE_BUDGET", 10)
    assert run(table())["polycount"] is False
