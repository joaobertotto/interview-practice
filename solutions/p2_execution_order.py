"""
Problem 2: order pipeline steps so every step runs after its dependencies.

    {"publish": ["validate"], "validate": ["generate"], "generate": [],
     "thumbnail": ["generate"]}
    -> ["generate", "validate", "thumbnail", "publish"]  (one valid order)

This is TOPOLOGICAL SORT on a directed graph:
  - each step is a node
  - "B depends on A" is an edge A -> B (A must come first)
A valid order exists only if the graph has no cycle (it's a DAG).

Approach: Kahn's algorithm
  1. For each step, count how many dependencies it still waits on
     ("in-degree").
  2. Put every step with zero dependencies in a queue. They can run now.
  3. Repeatedly take a step from the queue, add it to the output, and
     "unlock" the steps that depended on it (decrease their count).
     When a count hits 0, that step joins the queue.
  4. If the output is shorter than the number of steps, some steps never
     reached 0: they're waiting on each other, which means a cycle.

Complexity: O(V + E). Every step (V) enters the queue once, and every
dependency edge (E) is looked at once.

Engineering analogy: it's like sequencing a PLC or an assembly line. You
can't start a station until every station feeding it has finished.
"""

from collections import deque


def execution_order(steps: dict[str, list[str]]) -> list[str]:
    # in_degree[s] = how many unfinished dependencies step s is waiting on.
    in_degree = {step: 0 for step in steps}

    # dependents[a] = steps that depend on a (the reverse of the input).
    # We need this direction to know who to "unlock" when a finishes.
    dependents = {step: [] for step in steps}

    # Step 1: build the graph and count dependencies.
    for step, deps in steps.items():
        for dep in deps:
            # A dependency that isn't a step is a config error; fail early
            # with a clear message instead of a KeyError later.
            if dep not in steps:
                raise ValueError(f"{step!r} depends on unknown step {dep!r}")
            in_degree[step] += 1
            dependents[dep].append(step)

    # Step 2: steps with no dependencies can start right away.
    # deque gives O(1) popleft; list.pop(0) would be O(n).
    ready = deque(step for step, count in in_degree.items() if count == 0)

    order = []

    # Step 3: process steps in a valid order.
    while ready:
        step = ready.popleft()
        order.append(step)

        # This step is done, so everything waiting on it has one less
        # dependency to wait for.
        for nxt in dependents[step]:
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                ready.append(nxt)

    # Step 4: if some steps were never placed, they're stuck in a cycle.
    if len(order) != len(steps):
        stuck = sorted(s for s, count in in_degree.items() if count > 0)
        raise ValueError(f"cycle detected among steps: {stuck}")

    return order


if __name__ == "__main__":
    pipeline = {
        "publish": ["validate"],
        "validate": ["generate"],
        "generate": ["normalize"],
        "normalize": ["ingest"],
        "ingest": [],
        "thumbnail": ["generate"],
    }
    print("pipeline order:", execution_order(pipeline))

    diamond = {"a": [], "b": ["a"], "c": ["a"], "d": ["b", "c"]}
    print("diamond order: ", execution_order(diamond))

    for bad in [{"a": ["b"], "b": ["c"], "c": ["a"]}, {"a": ["ghost"]}]:
        try:
            execution_order(bad)
        except ValueError as e:
            print("error:", e)
