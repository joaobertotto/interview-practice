"""
Problem 3: deduplicate products scraped from several retailers.

Two products are the same if:
  - their titles match after normalizing ("Oslo Sofa, 3-Seat" == "oslo sofa 3 seat")
  - every dimension (w, d, h, in meters) differs by at most 1 cm

Keep the first product seen in each group, plus a "sources" list of
every retailer that listed it.

Approach:
  1. Normalize each title into a "key": lowercase, punctuation -> space,
     collapse repeated spaces.
  2. Bucket products by that key in a dict. Titles are an exact match
     after normalizing, so a dict lookup (O(1)) finds candidates fast.
  3. Inside a bucket, compare dimensions with a tolerance. This can't be a
     dict lookup, because "close enough" isn't the same as "equal".
  4. If a match is found, add the source to it; otherwise start a new group.

Why not put the dimensions in the dict key?
  Hashing needs EXACT equality. 2.10 and 2.105 are "the same sofa" but hash
  differently. Rounding to the nearest cm doesn't fix it either: 2.104
  rounds to 2.10 and 2.106 rounds to 2.11, so two products 2 mm apart can
  land in different buckets. Hence: exact key for the title, tolerance check
  for the dimensions.

Complexity: O(n * k), where k is the average number of groups that share a
normalized title. Usually k is tiny, so this is close to O(n).
Worst case (every product has the same title) is O(n^2).

At 1 million products you'd do this in the database or a batch job: index
on the normalized title, and maybe use fuzzy matching (trigram similarity,
embeddings) because real titles differ more than punctuation.
"""

import re

TOLERANCE_M = 0.01   # 1 cm
EPSILON = 1e-9       # slack for floating-point rounding (see below)


def normalize_title(title: str) -> str:
    # "Oslo  Sofa - 3 Seat!" -> "oslo sofa 3 seat"
    lowered = title.lower()
    # Replace every run of non-alphanumeric characters with a single space.
    spaced = re.sub(r"[^a-z0-9]+", " ", lowered)
    # split() + join collapses repeated spaces and trims the ends.
    return " ".join(spaced.split())


def same_size(a: dict, b: dict) -> bool:
    # FLOATING-POINT TRAP: in Python, 0.91 - 0.90 == 0.010000000000000009,
    # which is slightly MORE than 0.01. A plain "<= 0.01" would wrongly say
    # these differ. Adding a tiny epsilon makes the comparison behave the way
    # a human means it. (Same reason you never compare floats with ==.)
    return all(abs(a[k] - b[k]) <= TOLERANCE_M + EPSILON for k in ("w", "d", "h"))


def dedupe_products(products: list[dict]) -> list[dict]:
    # buckets: normalized title -> list of groups with that title.
    # Several groups can share a title (same name, different size),
    # e.g. a 2-seat and a 3-seat "Oslo Sofa".
    buckets: dict[str, list[dict]] = {}

    # result keeps groups in the order they were first seen.
    result: list[dict] = []

    for product in products:
        key = normalize_title(product["title"])

        # Only compare against products with the same normalized title.
        candidates = buckets.setdefault(key, [])

        for group in candidates:
            if same_size(group, product):
                # Duplicate: record where else it was listed, keep the first.
                group["sources"].append(product["source"])
                break
        else:
            # for/else: this "else" runs only if the loop did NOT break,
            # i.e. no matching group was found -> start a new one.
            # {**product, ...} makes a copy so we don't mutate the input.
            group = {**product, "sources": [product["source"]]}
            candidates.append(group)
            result.append(group)

    return result


if __name__ == "__main__":
    scraped = [
        {"title": "Oslo Sofa, 3-Seat", "w": 2.10, "d": 0.90, "h": 0.80, "source": "storeA"},
        {"title": "oslo sofa 3 seat", "w": 2.105, "d": 0.90, "h": 0.795, "source": "storeB"},
        {"title": "Oslo  Sofa - 3 Seat!", "w": 2.10, "d": 0.91, "h": 0.80, "source": "storeC"},
        {"title": "Oslo Sofa, 3-Seat", "w": 1.60, "d": 0.90, "h": 0.80, "source": "storeD"},
        {"title": "Bergen Sofa", "w": 2.10, "d": 0.90, "h": 0.80, "source": "storeA"},
    ]
    for p in dedupe_products(scraped):
        print(f"{p['title']:20} {p['w']:.3f} x {p['d']:.3f} x {p['h']:.3f}  sources={p['sources']}")

    print("\nfloat trap: 0.91 - 0.90 =", 0.91 - 0.90)
