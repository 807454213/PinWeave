"""Minimum movements of cable terminals on side B.

A missing edge is forbidden, not an expensive but still usable connection.
The 1-based internal indices below follow the shortest augmenting path
formulation of the Hungarian algorithm. Returned indices are zero-based.
"""

from __future__ import annotations


def _cycle(graph):
    """Return the vertices of one directed cycle in the tight-edge graph."""
    done = set()
    path, index = [], {}

    def search(v):
        if v in index:
            return path[index[v]:]
        if v in done:
            return None
        index[v] = len(path)
        path.append(v)
        for w in graph[v]:
            found = search(w)
            if found:
                return found
        path.pop()
        del index[v]
        done.add(v)
        return None

    for vertex in range(len(graph)):
        cycle = search(vertex)
        if cycle:
            return cycle
    return None


def minimum_move(allowed: list[list[bool]], current: list[int]):
    """Find an optimal permutation, or a verifiable shortage of eligible pins.

    eligible[i][j] means wire i can end at terminal j, locks already applied.
    The objective counts the number of actual wires moved, not swap operations.
    At most 128 rows are accepted by the caller.
    """
    n = len(current)
    if (not 0 < n <= 128 or sorted(current) != list(range(n))
            or len(allowed) != n or any(len(row) != n for row in allowed)):
        raise ValueError("需要 1–128 针的一一映射与同阶方阵")

    # owner[j] is the matched row of column j. Column 0 is a temporary root.
    owner, u, v = ([0] * (n + 1) for _ in range(3))
    for row in range(1, n + 1):
        owner[0] = row
        prev = [-1] * (n + 1)
        seen = [False] * (n + 1)
        slack = [float("inf")] * (n + 1)
        j = 0
        while owner[j]:
            seen[j] = True
            i = owner[j]
            step, best = float("inf"), -1
            for k in range(1, n + 1):
                if seen[k]:
                    continue
                if allowed[i - 1][k - 1]:
                    cost = int(current[i - 1] != k - 1)
                    reduced = cost - u[i] - v[k]
                    if reduced < slack[k]:
                        slack[k], prev[k] = reduced, j
                if slack[k] < step:
                    step, best = slack[k], k
            if best < 0:
                # No edge crosses from this set of rows to any unseen column.
                # |rows| = |columns| + 1 (the unmatched root is also a row).
                return {"kind": "impossible",
                        "rows": sorted(owner[k] - 1 for k in range(n + 1) if seen[k]),
                        "columns": [k - 1 for k in range(1, n + 1) if seen[k]]}
            for k in range(n + 1):
                if seen[k]:
                    u[owner[k]] += step
                    v[k] -= step
                else:
                    slack[k] -= step
            j = best
        while j:
            owner[j] = owner[prev[j]]
            j = prev[j]

    choice = [-1] * n
    for column in range(1, n + 1):
        choice[owner[column] - 1] = column - 1
    count = sum(a != b for a, b in zip(choice, current))
    # All optimal assignments use tight edges (zero reduced cost). A cycle
    # alternating between matched and other tight edges is another optimum.
    graph = [[] for _ in range(n)]
    for i, row in enumerate(allowed):
        for j, ok in enumerate(row):
            if ok and j != choice[i] and int(current[i] != j) == u[i + 1] + v[j + 1]:
                graph[i].append(owner[j + 1] - 1)
    cycle = _cycle(graph)
    result = {"kind": "unique", "choice": choice, "moves": count}
    if cycle:
        other = choice[:]
        for src, dst in zip(cycle, cycle[1:] + cycle[:1]):
            other[src] = choice[dst]
        result.update(kind="ambiguous", alternative=other)
    return result
