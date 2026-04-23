from __future__ import annotations

from pathlib import Path

from step2ifc import parser, writer


def convert(step_path: Path, ifc_path: Path, schema: str = "IFC4") -> None:
    model = parser.load(step_path)
    writer.write(model, ifc_path, schema=schema)
