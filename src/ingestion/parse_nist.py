
import json
import re
from pathlib import Path

RAW_PATH = Path("data/raw/nist_sp800-53_rev5_catalog.json")
OUT_PATH = Path("data/processed/controls.json")

PLACEHOLDER = re.compile(
    r"\{\{\s*insert:\s*param,\s*([\w.\-]+)\s*\}\}"
)


def walk(control, parent_id=None):
    yield control, parent_id

    for sub in control.get("controls", []):
        yield from walk(sub, control["id"])


def param_text(param):
    if "label" in param:
        return f"[Assignment: {param['label']}]"

    if "select" in param:
        choices = param["select"].get("choice", [])
        return "[Selection: " + "; ".join(choices) + "]"

    return ""


def fill(text, params):
    for _ in range(3):
        text = PLACEHOLDER.sub(
            lambda m: params.get(m.group(1), m.group(0)),
            text,
        )
    return text


def part_text(part, depth=0):
    lines = []

    label = next(
        (p["value"] for p in part.get("props", [])
         if p["name"] == "label"),
        "",
    )

    if "prose" in part:
        lines.append("  " * depth + (label + " " if label else "") + part["prose"])

    for sub in part.get("parts", []):
        lines.extend(part_text(sub, depth + 1))

    return lines


def parse_catalog():
    catalog = json.loads(RAW_PATH.read_text(encoding="utf-8"))["catalog"]

    entries = [
        (control, parent_id, group)
        for group in catalog["groups"]
        for top in group["controls"]
        for control, parent_id in walk(top)
    ]

    params = {}
    for control, _, _ in entries:
        for param in control.get("params", []):
            params[param["id"]] = param_text(param)

    controls = []

    for control, parent_id, group in entries:
        parts = {p["name"]: p for p in control.get("parts", [])}

        def get_text(name):
            if name not in parts:
                return ""

            lines = part_text(parts[name])
            text = "\n".join(lines)
            return fill(text, params)

        props = control.get("props", [])

        controls.append({
            "id": control["id"],
            "label": next(
                (p["value"] for p in props
                 if p["name"] == "label" and "class" not in p),
                control["id"].upper(),
            ),
            "title": control["title"],
            "family_id": group["id"],
            "family_title": group["title"],
            "parent_id": parent_id,
            "enhancements": [
                sub["id"] for sub in control.get("controls", [])
            ],
            "withdrawn": any(
                p["name"] == "status" and p["value"] == "withdrawn"
                for p in props
            ),
            "statement": get_text("statement"),
            "guidance": get_text("guidance"),
            "related": [
                link["href"].lstrip("#")
                for link in control.get("links", [])
                if link.get("rel") == "related"
            ],
        })

    return controls


def main():
    controls = parse_catalog()

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(
        json.dumps(controls, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    base = sum(c["parent_id"] is None for c in controls)
    withdrawn = sum(c["withdrawn"] for c in controls)

    print(
        f"Wrote {len(controls)} controls "
        f"({base} base, {len(controls) - base} enhancements, "
        f"{withdrawn} withdrawn) to {OUT_PATH}"
    )


if __name__ == "__main__":
    main()
