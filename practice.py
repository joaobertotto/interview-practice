"""
Sunday Block 1 - Python practice (1 hour).

Run:  pip install pytest   (once)
      pytest practice.py -q

Fill in the three functions until every test passes.
Talk out loud while you solve, as if an interviewer were watching:
restate the problem, name edge cases, say the Big-O at the end.
"""

from __future__ import annotations

import pytest


# ---------------------------------------------------------------------------
# Problem 1 (~15 min): parse product dimension strings into meters
# ---------------------------------------------------------------------------
# Input examples:
#   '72" W x 30" D x 29.5" H'
#   '72 in W x 30 in D x 29.5 in H'
#   '183 x 76 cm'                 (two values -> width and depth only)
#   '1.2m x 0.6m x 0.75m'
#   '1800 x 900 x 750 mm'
# Rules:
#   - Values without W/D/H labels are in order: width, depth, height.
#   - A unit may follow each value, or appear once at the end for all values.
#   - Supported units: " / in, cm, mm, m, ft.
#   - Return {"w": ..., "d": ..., "h": ...} in meters (omit "h" if absent).
#   - Raise ValueError for anything you can't parse (no unit, garbage, empty).

def parse_dimensions(text: str) -> dict[str, float]:
    raise NotImplementedError


# ---------------------------------------------------------------------------
# Problem 2 (~15 min): order pipeline steps by their dependencies
# ---------------------------------------------------------------------------
# steps maps a step name to the list of steps it depends on.
# Return a list where every step comes after all of its dependencies.
# Raise ValueError if there is a cycle or a dependency that isn't a step.
# (This is topological sort. Know its Big-O: O(V + E).)

def execution_order(steps: dict[str, list[str]]) -> list[str]:
    raise NotImplementedError


# ---------------------------------------------------------------------------
# Problem 3 (~15 min): deduplicate products scraped from several retailers
# ---------------------------------------------------------------------------
# Each product: {"title": str, "w": float, "d": float, "h": float, "source": str}
# (dimensions already in meters).
# Two products are the same if:
#   - their titles match after normalizing (lowercase, punctuation removed,
#     repeated spaces collapsed), AND
#   - every dimension differs by at most 0.01 m.
# Return one product per group, keeping the FIRST one seen, with an added
# "sources" list of every source in that group, in order seen.
# Bonus question for the interview: why can't you just put the dimensions
# in the dict key? What would you do with 1 million products?

def dedupe_products(products: list[dict]) -> list[dict]:
    raise NotImplementedError


# ===========================================================================
# Tests - don't edit below
# ===========================================================================

IN = 0.0254


class TestParseDimensions:
    def test_inches_with_labels(self):
        r = parse_dimensions('72" W x 30" D x 29.5" H')
        assert r == pytest.approx({"w": 72 * IN, "d": 30 * IN, "h": 29.5 * IN})

    def test_in_word(self):
        r = parse_dimensions("72 in W x 30 in D x 29.5 in H")
        assert r == pytest.approx({"w": 72 * IN, "d": 30 * IN, "h": 29.5 * IN})

    def test_two_values_unit_at_end(self):
        assert parse_dimensions("183 x 76 cm") == pytest.approx({"w": 1.83, "d": 0.76})

    def test_meters_attached(self):
        r = parse_dimensions("1.2m x 0.6m x 0.75m")
        assert r == pytest.approx({"w": 1.2, "d": 0.6, "h": 0.75})

    def test_mm(self):
        r = parse_dimensions("1800 x 900 x 750 mm")
        assert r == pytest.approx({"w": 1.8, "d": 0.9, "h": 0.75})

    def test_labels_out_of_order(self):
        r = parse_dimensions("30 in D x 72 in W x 29.5 in H")
        assert r == pytest.approx({"w": 72 * IN, "d": 30 * IN, "h": 29.5 * IN})

    @pytest.mark.parametrize("bad", ["", "big table", "72 x 30", "72 parsecs x 30 parsecs"])
    def test_bad_input(self, bad):
        with pytest.raises(ValueError):
            parse_dimensions(bad)


class TestExecutionOrder:
    def check(self, steps, order):
        assert sorted(order) == sorted(steps)
        pos = {s: i for i, s in enumerate(order)}
        for step, deps in steps.items():
            for dep in deps:
                assert pos[dep] < pos[step], f"{dep} must run before {step}"

    def test_pipeline(self):
        steps = {
            "publish": ["validate"],
            "validate": ["generate"],
            "generate": ["normalize"],
            "normalize": ["ingest"],
            "ingest": [],
            "thumbnail": ["generate"],
        }
        self.check(steps, execution_order(steps))

    def test_diamond(self):
        steps = {"a": [], "b": ["a"], "c": ["a"], "d": ["b", "c"]}
        self.check(steps, execution_order(steps))

    def test_empty(self):
        assert execution_order({}) == []

    def test_cycle(self):
        with pytest.raises(ValueError):
            execution_order({"a": ["b"], "b": ["c"], "c": ["a"]})

    def test_unknown_dependency(self):
        with pytest.raises(ValueError):
            execution_order({"a": ["ghost"]})


class TestDedupe:
    def test_merges_same_product(self):
        products = [
            {"title": "Oslo Sofa, 3-Seat", "w": 2.10, "d": 0.90, "h": 0.80, "source": "storeA"},
            {"title": "oslo sofa 3 seat", "w": 2.105, "d": 0.90, "h": 0.795, "source": "storeB"},
            {"title": "Oslo  Sofa - 3 Seat!", "w": 2.10, "d": 0.91, "h": 0.80, "source": "storeC"},
        ]
        out = dedupe_products(products)
        assert len(out) == 1
        assert out[0]["sources"] == ["storeA", "storeB", "storeC"]
        assert out[0]["title"] == "Oslo Sofa, 3-Seat"

    def test_same_title_different_size(self):
        products = [
            {"title": "Oslo Sofa", "w": 2.10, "d": 0.90, "h": 0.80, "source": "storeA"},
            {"title": "Oslo Sofa", "w": 1.60, "d": 0.90, "h": 0.80, "source": "storeB"},
        ]
        assert len(dedupe_products(products)) == 2

    def test_different_titles(self):
        products = [
            {"title": "Oslo Sofa", "w": 2.10, "d": 0.90, "h": 0.80, "source": "storeA"},
            {"title": "Bergen Sofa", "w": 2.10, "d": 0.90, "h": 0.80, "source": "storeB"},
        ]
        assert len(dedupe_products(products)) == 2

    def test_empty(self):
        assert dedupe_products([]) == []
