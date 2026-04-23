from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from step2ifc.converter import convert


def main(argv: list[str] | None = None) -> int:
	p = argparse.ArgumentParser(
		prog="step2ifc",
		description="Convert a STEP file to IFC by 1:1 entity mapping (no unnecessary geometry conversions like triangulation).",
	)
	p.add_argument("input", type=Path, help="Input STEP file (.step, .stp)")
	p.add_argument("output", type=Path, help="Output IFC file (.ifc)")
	p.add_argument(
		"--schema",
		default="IFC4",
		choices=["IFC4", "IFC4X3"],
		help="Target IFC schema (default: IFC4)",
	)
	p.add_argument("-v", "--verbose", action="count", default=0)
	args = p.parse_args(argv)

	logging.basicConfig(
		level=logging.WARNING - 10 * min(args.verbose, 2),
		format="%(levelname)s %(name)s: %(message)s",
	)

	if not args.input.exists():
		p.error(f"input file not found: {args.input}")

	convert(args.input, args.output, schema=args.schema)
	return 0


if __name__ == "__main__":
	sys.exit(main())
