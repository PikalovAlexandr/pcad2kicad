from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"

import sys

if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from pcad2kicad.ir.model import PinDef, Point, SymbolDef
from pcad2kicad.mapper import _instance_mirror, _instance_rotation, map_library, map_schematic
from pcad2kicad.pcad.model import (
    PCADLibrary,
    PCADLine,
    PCADPin,
    PCADPoint,
    PCADPolygon,
    PCADSchematic,
    PCADSymbol,
    PCADSymbolInstance,
)
from pcad2kicad.pcad.reader import (
    ParseError,
    _extract_actual_mm_values,
    _find_roots,
    _validate_pcad_ascii_shape,
    parse_all_sexpr,
    parse_sexpr,
    read_pcad_file_text,
)
from pcad2kicad.service import _multi_sheet_result, convert_library, convert_library_file, convert_schematic, convert_schematic_file


class ConversionTests(unittest.TestCase):
    def test_mixed_point_units_are_parsed_per_coordinate(self) -> None:
        self.assertEqual(_extract_actual_mm_values(["31250.0", "102.5", "mm"]), [793.75, 102.5])

    def test_parser_unescapes_newlines_in_strings(self) -> None:
        parsed = parse_sexpr('(root (text "A\\r\\nB"))')
        self.assertEqual(parsed[1][1], "A\r\nB")

    def test_arrow_power_symbols_keep_source_rotation(self) -> None:
        self.assertEqual(_instance_rotation("СТРЕЛКА(1)_1", "PWR6", 270, True), 270)
        self.assertEqual(_instance_rotation("СТРЕЛКА_1", "PWR10", 90, True), 90)
        self.assertEqual(_instance_rotation("GND_1", "PWR44", 90, True), 270)
        self.assertEqual(_instance_rotation("R_1", "R1", 90, True), 90)
        self.assertEqual(_instance_rotation("CP_1", "C1", 270, True), 270)
        self.assertEqual(_instance_rotation("DISCRETE_132_N_1", "D1", 270, True), 270)

    def test_flipped_instances_map_to_kicad_mirror_axis(self) -> None:
        self.assertEqual(_instance_mirror(0, True), "y")
        self.assertEqual(_instance_mirror(90, True), "x")
        self.assertEqual(_instance_mirror(0, False), "")

    def test_pin_overrides_create_unit_specific_symbols(self) -> None:
        schematic = PCADSchematic(
            units="mm",
            title="demo",
            symbol_instances=[
                PCADSymbolInstance(
                    lib_symbol="БЛОКHC_1",
                    reference="X1",
                    value="HC-TYPE-C-16P-01A",
                    at=PCADPoint(10.0, 20.0),
                    unit=3,
                    pin_overrides={"1": ("A5", "CC1")},
                )
            ],
            y_axis_up=False,
        )
        symbol_defs = [
            SymbolDef(
                name="БЛОКHC_1",
                reference="X",
                value="БЛОКHC",
                pins=[PinDef(number="1", name="VBUS", at=Point(-30.0, 0.0), rotation=0, length=5.0)],
            )
        ]

        mapped, report = map_schematic(schematic, symbol_defs)

        self.assertEqual(report.unsupported, [])
        self.assertEqual(mapped.symbols[0].lib_symbol, "БЛОКHC_1__X1_3")
        derived = next(symbol for symbol in mapped.symbol_defs if symbol.name == "БЛОКHC_1__X1_3")
        self.assertEqual(derived.pins[0].number, "A5")
        self.assertEqual(derived.pins[0].name, "CC1")

    def test_multi_sheet_result_creates_root_and_child_outputs(self) -> None:
        multi = PCADSchematic(
            units="mm",
            title="demo",
            pages=[
                PCADSchematic(units="mm", title="Sheet1", y_axis_up=False),
                PCADSchematic(units="mm", title="Sheet2", y_axis_up=False),
            ],
            y_axis_up=False,
        )

        result = _multi_sheet_result(
            multi,
            symbols=[],
            library_name="demo_lib",
            project_name="demo_project",
            output_name="demo.kicad_sch",
        )

        self.assertIn('(property "Sheetname" "Sheet1"', result.text)
        self.assertIn('(property "Sheetname" "Sheet2"', result.text)
        self.assertEqual(len(result.extra_outputs), 2)
        self.assertIn("demo__sheet_1_Sheet1.kicad_sch", result.extra_outputs)
        self.assertIn("demo__sheet_2_Sheet2.kicad_sch", result.extra_outputs)

    def test_missing_pin_length_uses_longer_passive_default(self) -> None:
        library = PCADLibrary(
            units="mm",
            symbols=[
                PCADSymbol(
                    name="R_1",
                    reference="R",
                    value="R",
                    lines=[PCADLine(start=PCADPoint(10.0, 0.0), end=PCADPoint(9.0, 0.0))],
                    pins=[
                        PCADPin(
                            number="1",
                            name="1",
                            at=PCADPoint(10.0, 0.0),
                            rotation=0,
                            length=0.0,
                            length_explicit=False,
                        )
                    ],
                )
            ],
            y_axis_up=False,
        )

        symbols, report = map_library(library)

        self.assertEqual(report.unsupported, [])
        self.assertEqual(symbols[0].pins[0].at, Point(17.62, 0.0))
        self.assertEqual(symbols[0].pins[0].length, 7.62)

    def test_missing_pin_length_uses_longer_connector_quartz_and_inverter_defaults(self) -> None:
        library = PCADLibrary(
            units="mm",
            symbols=[
                PCADSymbol(
                    name="QUARTZ_1",
                    reference="Z",
                    value="QUARTZ",
                    pins=[
                        PCADPin(
                            number="1",
                            name="1",
                            at=PCADPoint(10.0, 0.0),
                            rotation=0,
                            length=0.0,
                            length_explicit=False,
                        )
                    ],
                ),
                PCADSymbol(
                    name="IDC10_1",
                    reference="P",
                    value="IDC10",
                    pins=[
                        PCADPin(
                            number="1",
                            name="1",
                            at=PCADPoint(10.0, 0.0),
                            rotation=0,
                            length=0.0,
                            length_explicit=False,
                        )
                    ],
                ),
                PCADSymbol(
                    name="ANY_IC_1",
                    reference="U",
                    value="IC",
                    pins=[
                        PCADPin(
                            number="1",
                            name="IN",
                            at=PCADPoint(10.0, 0.0),
                            rotation=0,
                            length=0.0,
                            length_explicit=False,
                        )
                    ],
                ),
                PCADSymbol(
                    name="CY7C1024D_1",
                    reference="U",
                    value="CY7C1024D",
                    pins=[
                        PCADPin(
                            number="1",
                            name="A0",
                            at=PCADPoint(10.0, 0.0),
                            rotation=0,
                            length=0.0,
                            length_explicit=False,
                        )
                    ],
                ),
                PCADSymbol(
                    name="AMD_MEM_75_N_1",
                    reference="U",
                    value="AMD_MEM_75_N",
                    pins=[
                        PCADPin(
                            number="1",
                            name="A0",
                            at=PCADPoint(10.0, 0.0),
                            rotation=0,
                            length=0.0,
                            length_explicit=False,
                        )
                    ],
                ),
            ],
            y_axis_up=False,
        )

        symbols, report = map_library(library)

        self.assertEqual(report.unsupported, [])
        self.assertEqual([symbol.pins[0].length for symbol in symbols], [7.62, 7.62, 7.62, 7.62, 7.62])

    def test_polygons_are_mapped_into_symbol_graphics(self) -> None:
        library = PCADLibrary(
            units="mm",
            symbols=[
                PCADSymbol(
                    name="LED_1",
                    reference="D",
                    value="LED",
                    polygons=[
                        PCADPolygon(
                            points=[
                                PCADPoint(1.0, 2.0),
                                PCADPoint(3.0, 4.0),
                                PCADPoint(5.0, 6.0),
                            ]
                        )
                    ],
                )
            ],
            y_axis_up=False,
        )

        symbols, report = map_library(library)

        self.assertEqual(report.unsupported, [])
        self.assertEqual(len(symbols[0].polygons), 1)
        self.assertEqual(symbols[0].polygons[0].points[0], Point(1.0, 2.0))
        self.assertEqual(symbols[0].polygons[0].points[2], Point(5.0, 6.0))

    def test_preview_sheet_file_names(self) -> None:
        from pcad2kicad.service import preview_sheet_file_names

        names = preview_sheet_file_names("Проект.kicad_sch", ["CPU_WiFi", "ETH/SW"])
        self.assertEqual(
            names,
            ["Проект__sheet_1_CPU_WiFi.kicad_sch", "Проект__sheet_2_ETH_SW.kicad_sch"],
        )

    def test_pcad_utf8_bom_reads_and_parses(self) -> None:
        with tempfile.NamedTemporaryFile(mode="wb", suffix=".sch", delete=False) as f:
            f.write("\ufeff(pcad_schematic (units \"mil\") (title \"t\"))\n".encode("utf-8"))
            path = f.name
        try:
            text = read_pcad_file_text(path)
            self.assertTrue(text.lstrip().startswith("("))
            _validate_pcad_ascii_shape(text)
            roots = parse_all_sexpr(text)
            self.assertEqual(len(roots), 1)
        finally:
            Path(path).unlink()

    def test_pcad_rejects_non_sexp_start(self) -> None:
        with tempfile.NamedTemporaryFile(mode="wb", suffix=".sch", delete=False) as f:
            f.write(b"not an s-expression")
            path = f.name
        try:
            with self.assertRaises(ParseError) as ctx:
                _find_roots(path)
            self.assertIn("ASCII", str(ctx.exception))
        finally:
            Path(path).unlink()

    def test_pcad_rejects_binary_like_high_nulls(self) -> None:
        with tempfile.NamedTemporaryFile(mode="wb", suffix=".sch", delete=False) as f:
            f.write(b"\x00" * 200 + b"\xff")
            path = f.name
        try:
            with self.assertRaises(ParseError) as ctx:
                _find_roots(path)
            msg = str(ctx.exception).lower()
            self.assertTrue(
                "бинарн" in msg or "не похож" in msg or "unexpected" in msg,
                msg,
            )
        finally:
            Path(path).unlink()

    def test_accel_ascii_header_before_sexp(self) -> None:
        with tempfile.NamedTemporaryFile(mode="wb", suffix=".sch", delete=False) as f:
            f.write(
                'ACCEL_ASCII "C:\\\\test.sch"\r\n\r\n(pcad_schematic (units "mil") (title "t"))\n'.encode("utf-8")
            )
            path = f.name
        try:
            roots = _find_roots(path)
            self.assertEqual(len(roots), 1)
        finally:
            Path(path).unlink()

    def test_symbol_library_matches_golden(self) -> None:
        fixture = ROOT / "tests/fixtures/pcad_symbol/simple_symbol.pcad"
        golden = ROOT / "tests/golden/simple_symbol.kicad_sym"
        result = convert_library(fixture)
        self.assertEqual(result.text, golden.read_text(encoding="utf-8"))
        self.assertEqual(result.unsupported, [])

    def test_simple_schematic_matches_golden(self) -> None:
        fixture = ROOT / "tests/fixtures/pcad_schematic/simple_schematic.pcad"
        library = ROOT / "tests/fixtures/pcad_symbol/simple_symbol.pcad"
        golden = ROOT / "tests/golden/simple_schematic.kicad_sch"
        result = convert_schematic(fixture, library)
        self.assertEqual(result.text, golden.read_text(encoding="utf-8"))
        self.assertEqual(result.unsupported, [])

    def test_hierarchical_schematic_matches_golden(self) -> None:
        fixture = ROOT / "tests/fixtures/pcad_schematic/hierarchical_schematic.pcad"
        library = ROOT / "tests/fixtures/pcad_symbol/simple_symbol.pcad"
        golden = ROOT / "tests/golden/hierarchical_schematic.kicad_sch"
        result = convert_schematic(fixture, library)
        self.assertEqual(result.text, golden.read_text(encoding="utf-8"))
        self.assertEqual(result.unsupported, [])

    def test_cli_helpers_write_outputs_and_reports(self) -> None:
        library = ROOT / "tests/fixtures/pcad_symbol/simple_symbol.pcad"
        schematic = ROOT / "tests/fixtures/pcad_schematic/simple_schematic.pcad"

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            symbol_out = tmp / "demo.kicad_sym"
            symbol_report = tmp / "demo_symbols.json"
            schematic_out = tmp / "demo.kicad_sch"
            schematic_report = tmp / "demo_schematic.json"

            convert_library_file(library, symbol_out, symbol_report)
            convert_schematic_file(schematic, library, schematic_out, report_path=schematic_report)

            self.assertTrue(symbol_out.read_text(encoding="utf-8").startswith("(kicad_symbol_lib"))
            self.assertTrue(schematic_out.read_text(encoding="utf-8").startswith("(kicad_sch"))
            self.assertEqual(json.loads(symbol_report.read_text(encoding="utf-8")), {"unsupported": []})
            self.assertEqual(json.loads(schematic_report.read_text(encoding="utf-8")), {"unsupported": []})


if __name__ == "__main__":
    unittest.main()
