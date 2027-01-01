
"""Format graph retrieval results as an Edge Table and natural language."""

import argparse

import networkx as nx

if __package__:
    from .retrieve import load_graph, neighbors, resolve_id, shortest_path
else:
    from retrieve import load_graph, neighbors, resolve_id, shortest_path


PHRASES = {
    "BELONGS_TO": "belongs to",
    "HAS_ENHANCEMENT": "has the enhancement",
    "RELATED_TO": "lists as a related control",
}


def step_edges(graph: nx.MultiDiGraph, a: str, b: str) -> list[dict]:
    """Return every edge between two adjacent nodes in its stored direction."""
    rows = []

    for source, target in ((a, b), (b, a)):
        for data in (graph.get_edge_data(source, target) or {}).values():
            rows.append({
                "source_id": source,
                "relationship": data["relationship"],
                "target_id": target,
                "source_title": graph.nodes[source].get("title", ""),
                "target_title": graph.nodes[target].get("title", ""),
            })

    return rows


def edge_table(graph: nx.MultiDiGraph, results: list[dict]) -> list[dict]:
    """Collect the unique edges along all retrieved paths."""
    rows = {}

    for result in results:
        for a, b in zip(result["path"], result["path"][1:]):
            for row in step_edges(graph, a, b):
                key = (
                    row["source_id"],
                    row["relationship"],
                    row["target_id"],
                )
                rows[key] = row

    return list(rows.values())


def to_markdown(rows: list[dict]) -> str:
    """Convert edge rows into a Markdown table."""
    columns = {
        "source_id": "Source Control ID",
        "source_title": "Source Title",
        "relationship": "Relationship",
        "target_id": "Target Control ID",
        "target_title": "Target Title",
    }

    lines = [
        "| " + " | ".join(columns.values()) + " |",
        "|" + "---|" * len(columns),
    ]

    for row in rows:
        cells = (
            str(row[column]).replace("|", "\\|")
            for column in columns
        )
        lines.append("| " + " | ".join(cells) + " |")

    return "\n".join(lines)


def label(control_id: str, title: str) -> str:
    """Format a control ID with its title."""
    return f"{control_id} ({title})" if title else control_id


def sentence(row: dict) -> str:
    """Describe one graph relationship in natural language."""
    source = label(row["source_id"], row["source_title"])
    target = label(row["target_id"], row["target_title"])

    phrase = PHRASES.get(
        row["relationship"],
        row["relationship"],
    )

    return f"{source} {phrase} {target}."


def describe(
    graph: nx.MultiDiGraph,
    start: str,
    results: list[dict],
) -> str:
    """Describe each retrieved path, one paragraph per reached control."""

    if not results:
        return f"No graph relationships or path were found from {start}."

    paragraphs = []

    for result in results:
        path = result["path"]

        if len(path) == 1:
            paragraphs.append(
                f"{start} is both the source and the target."
            )
            continue

        hops = result["distance"]

        lines = [
            f"{label(result['id'], result['title'])} is {hops} "
            f"{'hop' if hops == 1 else 'hops'} from {start} "
            f"(path: {' - '.join(path)})."
        ]

        for a, b in zip(path, path[1:]):
            lines.extend(
                sentence(row)
                for row in step_edges(graph, a, b)
            )

        lines.append(f"Source: {result['source']}.")

        paragraphs.append(" ".join(lines))

    return "\n\n".join(paragraphs)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Format graph retrieval results"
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
    )

    mode.add_argument(
        "--to",
        help="find the shortest path to this control",
    )

    parser.add_argument(
        "--limit",
        type=int,
        help="maximum number of neighbor results",
    )

    parser.add_argument(
        "--format",
        choices=("table", "text", "both"),
        default="both",
    )

    args = parser.parse_args()

    graph = load_graph()

    try:
        start = resolve_id(graph, args.control)

        if args.to:
            result = shortest_path(graph, start, args.to)
            results = [result] if result else []

        else:
            results = neighbors(
                graph,
                start,
                args.hops,
                args.limit,
            )

    except ValueError as error:
        parser.error(str(error))

    if args.format in ("table", "both"):
        print(
            to_markdown(edge_table(graph, results)),
            end="\n\n",
        )

    if args.format in ("text", "both"):
        print(describe(graph, start, results))


if __name__ == "__main__":
    main()