
"""1-hop, 2-hop and shortest-path retrieval over the control graph."""

import argparse
import re
from pathlib import Path

import networkx as nx

GRAPH_PATH = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "processed"
    / "control_graph.graphml"
)


def load_graph(path: Path = GRAPH_PATH) -> nx.MultiDiGraph:
    return nx.read_graphml(path, force_multigraph=True)


def resolve_id(graph: nx.MultiDiGraph, control_id: str) -> str:
    """Accept forms such as 'AC-2', 'ac-2.1' or 'AC-2(1)'."""
    node = (
        re.sub(r"\((\d+)\)", r".\1", control_id.strip().lower())
        .replace(" ", "")
    )

    if node not in graph or graph.nodes[node]["node_type"] != "control":
        raise ValueError(
            f"Control '{control_id}' not found (invalid or withdrawn)"
        )

    return node


def control_view(graph: nx.MultiDiGraph) -> nx.MultiGraph:
    """Undirected, read-only view containing control nodes only."""
    controls = nx.subgraph_view(
        graph,
        filter_node=lambda n: graph.nodes[n]["node_type"] == "control",
    )
    return controls.to_undirected(as_view=True)


def describe_step(graph: nx.MultiDiGraph, a: str, b: str) -> str:
    """List every relationship between two adjacent nodes, with direction."""
    forward = graph.get_edge_data(a, b) or {}
    backward = graph.get_edge_data(b, a) or {}

    steps = [
        f"{a} -{d['relationship']}-> {b}"
        for d in forward.values()
    ]

    steps += [
        f"{a} <-{d['relationship']}- {b}"
        for d in backward.values()
    ]

    return "; ".join(steps)


def build_result(graph: nx.MultiDiGraph, path: list[str]) -> dict:
    target = path[-1]

    return {
        "id": target,
        "title": graph.nodes[target].get("title", ""),
        "distance": len(path) - 1,
        "path": path,
        "evidence": [
            describe_step(graph, a, b)
            for a, b in zip(path, path[1:])
        ],
        "source": "NIST OSCAL",
    }


def neighbors(
    graph: nx.MultiDiGraph,
    control_id: str,
    hops: int = 1,
    limit: int | None = None,
) -> list[dict]:
    """Return controls within 1 or 2 hops, nearest first."""

    if hops not in (1, 2):
        raise ValueError("hops must be 1 or 2")

    if limit is not None and limit <= 0:
        raise ValueError("limit must be a positive integer")

    start = resolve_id(graph, control_id)

    paths = nx.single_source_shortest_path(
        control_view(graph),
        start,
        cutoff=hops,
    )

    results = [
        build_result(graph, path)
        for node, path in paths.items()
        if node != start
    ]

    results = sorted(
        results,
        key=lambda result: (result["distance"], result["id"]),
    )

    if limit is not None:
        results = results[:limit]

    return results


def shortest_path(
    graph: nx.MultiDiGraph,
    source_id: str,
    target_id: str,
) -> dict | None:
    """Return one shortest path between two controls, or None if unconnected."""

    source = resolve_id(graph, source_id)
    target = resolve_id(graph, target_id)

    try:
        path = nx.shortest_path(
            control_view(graph),
            source,
            target,
        )
    except nx.NetworkXNoPath:
        return None

    return build_result(graph, path)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Query the control graph"
    )

    parser.add_argument(
        "control",
        help="control ID, e.g. AC-2",
    )

    mode = parser.add_mutually_exclusive_group()

    mode.add_argument(
        "--hops",
        type=int,
        choices=(1, 2),
        default=1,
        help="number of relationship hops (1 or 2)",
    )

    mode.add_argument(
        "--to",
        help="find the shortest path to this control",
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="maximum number of neighbor results",
    )

    args = parser.parse_args()

    graph = load_graph()

    try:
        if args.to:
            result = shortest_path(
                graph,
                args.control,
                args.to,
            )
            results = [result] if result else []

        else:
            results = neighbors(
                graph,
                args.control,
                args.hops,
                args.limit,
            )

    except ValueError as error:
        parser.error(str(error))

    print(f"Results: {len(results)}")

    for result in results:
        print(
            f"\n[{result['distance']} hop] "
            f"{result['id']} - {result['title']}"
        )

        for step in result["evidence"]:
            print(f"  {step}")


if __name__ == "__main__":
    main()
