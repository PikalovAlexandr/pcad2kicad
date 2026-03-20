from __future__ import annotations

import argparse

from .service import convert_library_file, convert_schematic_file


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Convert simplified PCAD ASCII fixtures to KiCad 9 format.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    symbols = subparsers.add_parser("symbols", help="convert a PCAD library to .kicad_sym")
    symbols.add_argument("input", help="path to pcad library file")
    symbols.add_argument("output", help="path to output .kicad_sym")
    symbols.add_argument("--report", help="optional path to JSON conversion report")

    schematic = subparsers.add_parser("schematic", help="convert a PCAD schematic to .kicad_sch")
    schematic.add_argument("input", help="path to pcad schematic file")
    schematic.add_argument("library", help="path to pcad symbol library fixture")
    schematic.add_argument("output", help="path to output .kicad_sch")
    schematic.add_argument("--library-name", default="pcad_import", help="KiCad library namespace")
    schematic.add_argument("--report", help="optional path to JSON conversion report")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "symbols":
        convert_library_file(args.input, args.output, report_path=args.report)
        return 0

    convert_schematic_file(
        args.input,
        args.library,
        args.output,
        library_name=args.library_name,
        report_path=args.report,
    )
    return 0
