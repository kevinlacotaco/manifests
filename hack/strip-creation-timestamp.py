#!/usr/bin/env python3
"""Strip server-managed metadata.creationTimestamp fields from manifests.

`kubectl create ... --dry-run=client -o yaml` and `kubeseal` can copy
`metadata.creationTimestamp: null` into a Secret template. The SealedSecret CRD
schema does not allow that field inside `spec.template.metadata`, so strict
schema validation rejects the rendered manifest even though the API server
ignores the field.

This helper writes sanitized copies for schema validation. It never modifies the
source manifests; committed manifests should not contain the field either.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import yaml


def strip_creation_timestamps(node) -> int:
    """Remove creationTimestamp from every metadata mapping, recursively."""
    removed = 0

    if isinstance(node, dict):
        metadata = node.get("metadata")
        if isinstance(metadata, dict) and "creationTimestamp" in metadata:
            del metadata["creationTimestamp"]
            removed += 1

        for value in node.values():
            removed += strip_creation_timestamps(value)
    elif isinstance(node, list):
        for value in node:
            removed += strip_creation_timestamps(value)

    return removed


def sanitize_file(source: Path, destination: Path) -> int:
    original = source.read_text()
    try:
        documents = list(yaml.safe_load_all(original))
    except yaml.YAMLError as exc:
        raise SystemExit(f"{source}: invalid YAML: {exc}") from exc

    removed = sum(strip_creation_timestamps(document) for document in documents)

    destination.parent.mkdir(parents=True, exist_ok=True)
    if removed == 0:
        # Leave files without the generated field byte-for-byte unchanged.
        destination.write_text(original)
    else:
        with destination.open("w") as handle:
            for document in documents:
                if document is None:
                    continue
                yaml.safe_dump(document, handle, sort_keys=False, explicit_start=True)

    return removed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args()

    output = args.output.resolve()
    root = args.root.resolve()
    removed = 0

    for source in args.files:
        source = source.resolve()
        try:
            relative = source.relative_to(root)
        except ValueError:
            relative = Path(source.name)
        removed += sanitize_file(source, output / relative)

    print(f"removed {removed} generated creationTimestamp field(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
