import json
from collections import deque


def load_maze(filepath="maze.json"):
    try:
        with open(filepath, "r") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}, {}, 0

    rooms, finish = data["rooms"], data["finish_node"]
    rev_graph = {n: [] for n in rooms}
    for rid, r in rooms.items():
        for d in r.get("doors", []):
            if d["to"] not in rev_graph:
                rev_graph[d["to"]] = []
            rev_graph[d["to"]].append(rid)

    dists, q = {n: float("inf") for n in rooms}, deque([finish])
    dists[finish] = 0
    while q:
        curr = q.popleft()
        for n in rev_graph.get(curr, []):
            if dists[n] == float("inf"):
                dists[n] = dists[curr] + 1
                q.append(n)

    valid = [d for d in dists.values() if d != float("inf")]
    return data, dists, max(valid) if valid else 0
