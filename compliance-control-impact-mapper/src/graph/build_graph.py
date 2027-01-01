
"""Build the NIST SP 800-53 Rev. 5 Knowledge Graph."""

import json
from collections import Counter
from pathlib import Path

import networkx as nx


ROOT = Path(__file__).resolve().parents[2]
INPUT_PATH = ROOT / "data" / "processed" / "controls.json"
OUTPUT_PATH = ROOT / "data" / "processed" / "control_graph.graphml"

SOURCE = "NIST OSCAL"


def normalize_id(value):
    return value.strip().lstrip("#").lower()


def load_controls():
    data = json.loads(INPUT_PATH.read_text(encoding="utf-8"))
    controls = data["controls"] if isinstance(data, dict) else data

    if not controls:
        raise ValueError("No controls found in the input file.")

    return controls


def graphml_attributes(control):
    """Convert attributes into GraphML-compatible values."""
    attrs = {}

    for key, value in control.items():
        if key == "id" or value is None:
            continue

        if isinstance(value, (list, dict)):
            value = json.dumps(value, ensure_ascii=False)

        attrs[key] = value

    return attrs


def add_relationship(graph, source_node, target_node, relationship):
    """Add a directed relationship without duplicating the same edge."""
    graph.add_edge(
        source_node,
        target_node,
        key=relationship,
        relationship=relationship,
        source=SOURCE,
    )


def build_graph(controls):
    graph = nx.MultiDiGraph()
    stats = Counter()

    by_id = {
        normalize_id(control["id"]): control
        for control in controls
    }

    if len(by_id) != len(controls):
        raise ValueError("Duplicate control IDs found.")

    active = {
        cid: control
        for cid, control in by_id.items()
        if not control["withdrawn"]
    }

    # 1. Add the NIST family nodes.
    families = {}

    for control in controls:
        family_id = control["family_id"].upper()
        family_node = f"family:{family_id}"

        families[family_node] = control["family_title"]

    for family_node, family_title in families.items():
        graph.add_node(
            family_node,
            node_type="family",
            family_id=family_node.split(":", 1)[1],
            title=family_title,
        )

    # 2. Add active control nodes.
    for cid, control in active.items():
        graph.add_node(
            cid,
            **graphml_attributes(control),
            node_type="control",
            control_id=cid,
        )

    # 3. Add relationships.
    for cid, control in active.items():

        # Control -> Family
        family_node = f"family:{control['family_id'].upper()}"

        add_relationship(
            graph,
            cid,
            family_node,
            "BELONGS_TO",
        )

        # Parent Control -> Enhancement
        parent = control.get("parent_id")

        if parent:
            parent = normalize_id(parent)

            if parent in active:
                add_relationship(
                    graph,
                    parent,
                    cid,
                    "HAS_ENHANCEMENT",
                )
            else:
                stats["enhancements_without_active_parent"] += 1

        # Control -> Related Control
        for reference in control.get("related", []):
            target = normalize_id(reference)

            if target not in by_id:
                stats["unknown_references"] += 1

            elif target not in active:
                stats["withdrawn_references"] += 1

            else:
                add_relationship(
                    graph,
                    cid,
                    target,
                    "RELATED_TO",
                )

    return graph, stats


def validate_graph(graph, controls):
    nodes = Counter(
        data["node_type"]
        for _, data in graph.nodes(data=True)
    )

    edges = Counter(
        data["relationship"]
        for _, _, data in graph.edges(data=True)
    )

    expected_active = sum(
        not control["withdrawn"]
        for control in controls
    )

    checks = {
        "20 family nodes": nodes["family"] == 20,
        "all active controls included": nodes["control"] == expected_active,
        "one BELONGS_TO edge per active control":
            edges["BELONGS_TO"] == expected_active,
        "enhancement edges exist": edges["HAS_ENHANCEMENT"] > 0,
        "related edges exist": edges["RELATED_TO"] > 0,
        "all edges have a source": all(
            data.get("source") == SOURCE
            for _, _, data in graph.edges(data=True)
        ),
        "no withdrawn controls included": not any(
            data.get("withdrawn", False)
            for _, data in graph.nodes(data=True)
        ),
    }

    failed = [
        name for name, passed in checks.items()
        if not passed
    ]

    if failed:
        raise ValueError(f"Graph validation failed: {failed}")

    return nodes, edges


def main():
    controls = load_controls()

    graph, stats = build_graph(controls)

    nodes, edges = validate_graph(graph, controls)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    nx.write_graphml(graph, OUTPUT_PATH)

    # Verify that the saved GraphML can be loaded again.
    reloaded = nx.read_graphml(
        OUTPUT_PATH,
        force_multigraph=True,
    )

    if (
        reloaded.number_of_nodes() != graph.number_of_nodes()
        or reloaded.number_of_edges() != graph.number_of_edges()
    ):
        raise ValueError("GraphML verification failed.")

    print("Knowledge Graph built successfully!")
    print(f"Nodes: {graph.number_of_nodes()}")
    print(f"  Families: {nodes['family']}")
    print(f"  Active controls: {nodes['control']}")

    print(f"\nEdges: {graph.number_of_edges()}")
    print(f"  BELONGS_TO: {edges['BELONGS_TO']}")
    print(f"  HAS_ENHANCEMENT: {edges['HAS_ENHANCEMENT']}")
    print(f"  RELATED_TO: {edges['RELATED_TO']}")

    print(f"\nSkipped references: {dict(stats)}")
    print(f"Saved to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
