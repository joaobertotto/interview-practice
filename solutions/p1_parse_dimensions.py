"""
Problem 1: parse product dimension strings into meters.

    '72" W x 30" D x 29.5" H'   -> {"w": 1.8288, "d": 0.762, "h": 0.7493}
    '183 x 76 cm'               -> {"w": 1.83, "d": 0.76}

Approach (say this out loud first):
  1. Split the string on "x" into one piece per dimension.
  2. Parse each piece with a regex: number, optional unit, optional W/D/H label.
  3. If a piece has no unit, borrow the unit from the last piece ("183 x 76 cm").
  4. If there are labels, use them; otherwise assume the order is W, D, H.
  5. Convert everything to meters. Anything that doesn't fit -> ValueError.

Complexity: O(n) in the length of the string. Each piece is parsed once.
"""

import re

# Conversion factors to meters. Keeping this in one dict means adding a unit
# is a one-line change, and the regex below is built from the same keys.
UNIT_TO_METERS = {
    '"': 0.0254,   # inches written with the quote symbol
    "in": 0.0254,
    "ft": 0.3048,
    "mm": 0.001,
    "cm": 0.01,
    "m": 1.0,
}

# Regex alternation for units. Longest first, so "mm" is tried before "m"
# (otherwise "1800mm" could match "m" and leave a stray "m").
UNIT_PATTERN = "|".join(
    re.escape(u) for u in sorted(UNIT_TO_METERS, key=len, reverse=True)
)

# One piece looks like:  <number> [unit] [label] [unit]
#   - number: 72, 29.5
#   - unit may come before the label ('72" W') or after it ('72 W in')
#   - label: W, D or H (case-insensitive)
PIECE_RE = re.compile(
    rf"""
    (?P<value>\d+(?:\.\d+)?)      # the number, integer or decimal
    \s*(?P<unit1>{UNIT_PATTERN})? # optional unit right after the number
    \s*(?P<label>[WDH])?          # optional W / D / H label
    \s*(?P<unit2>{UNIT_PATTERN})? # optional unit after the label
    """,
    re.IGNORECASE | re.VERBOSE,
)

DEFAULT_ORDER = ["w", "d", "h"]


def parse_dimensions(text: str) -> dict[str, float]:
    # Guard clause: empty or whitespace-only input is invalid.
    if not text or not text.strip():
        raise ValueError("empty dimension string")

    # Step 1: split on "x" (or the "×" symbol), allowing spaces around it.
    # "1.2m x 0.6m"  -> ["1.2m", "0.6m"]
    pieces = [p.strip() for p in re.split(r"\s*[x×]\s*", text.strip(), flags=re.I)]

    # A furniture dimension string has 2 (W x D) or 3 (W x D x H) values.
    if not 2 <= len(pieces) <= 3:
        raise ValueError(f"expected 2 or 3 dimensions, got {len(pieces)}: {text!r}")

    values, units, labels = [], [], []

    # Step 2: parse each piece.
    for piece in pieces:
        # fullmatch (not match/search) so trailing garbage like "parsecs" fails.
        m = PIECE_RE.fullmatch(piece)
        if not m:
            raise ValueError(f"can't parse {piece!r}")

        values.append(float(m["value"]))
        # The unit can be in either slot; take whichever one is there.
        unit = m["unit1"] or m["unit2"]
        units.append(unit.lower() if unit else None)
        labels.append(m["label"].lower() if m["label"] else None)

    # Step 3: fill missing units. A unit at the end applies to all values:
    # "183 x 76 cm" -> units [None, "cm"] -> ["cm", "cm"].
    if units[-1] is None:
        # No unit anywhere at the end: "72 x 30" is ambiguous (inches? cm?).
        # Refusing is safer than guessing. A wrong unit is the classic bug
        # that makes a sofa 2.5x too big.
        raise ValueError(f"no unit found in {text!r}")
    units = [u or units[-1] for u in units]

    # Step 4: decide which value is W, D, H.
    if all(labels):
        keys = labels                      # explicit labels win, in any order
    elif any(labels):
        # Half-labelled input is ambiguous; better to fail loudly.
        raise ValueError(f"some values labelled, some not: {text!r}")
    else:
        keys = DEFAULT_ORDER[: len(values)]  # no labels: assume W, D, H

    if len(set(keys)) != len(keys):
        raise ValueError(f"duplicate label in {text!r}")

    # Step 5: convert to meters and build the result.
    return {key: value * UNIT_TO_METERS[unit] for key, value, unit in zip(keys, values, units)}


if __name__ == "__main__":
    examples = [
        '72" W x 30" D x 29.5" H',
        "72 in W x 30 in D x 29.5 in H",
        "30 in D x 72 in W x 29.5 in H",
        "183 x 76 cm",
        "1.2m x 0.6m x 0.75m",
        "1800 x 900 x 750 mm",
    ]
    for s in examples:
        print(f"{s!r:35} -> {parse_dimensions(s)}")

    for bad in ["", "big table", "72 x 30", "72 parsecs x 30 parsecs"]:
        try:
            parse_dimensions(bad)
        except ValueError as e:
            print(f"{bad!r:35} -> ValueError: {e}")
