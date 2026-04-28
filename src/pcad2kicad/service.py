from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from .ir.model import Point, Schematic, Sheet
from .kicad.sch_writer import write_schematic
from .kicad.sym_writer import write_symbol_library
from .mapper import map_library, map_schematic
from .pcad.reader import read_library, read_schematic

UUID_NAMESPACE = uuid.UUID("f6f0f130-7c98-4e47-9cc7-a0c51c7c7ec9")


@dataclass(slots=True)
class ConversionResult:
    text: str
    unsupported: list[str]
    extra_outputs: dict[str, str] = field(default_factory=dict)

    def write_report(self, output_path: str | Path) -> None:
        Path(output_path).write_text(json.dumps({"unsupported": self.unsupported}, indent=2), encoding="utf-8")


def _sheet_file_name(base_name: str, index: int, title: str) -> str:
    safe_title = re.sub(r"[^\w.-]+", "_", title, flags=re.UNICODE).strip("_") or f"sheet_{index + 1}"
    stem = Path(base_name).stem
    return f"{stem}__sheet_{index + 1}_{safe_title}.kicad_sch"


def preview_sheet_file_names(output_name: str, page_titles: list[str]) -> list[str]:
    """Basenames of child ``.kicad_sch`` files for multi-sheet export.

    ``output_name`` must match what ``convert_schematic_file`` passes as the output
    file name (e.g. ``MyDesign.kicad_sch``), same as ``_sheet_file_name`` expects.
    """
    return [_sheet_file_name(output_name, index, title) for index, title in enumerate(page_titles)]


def _sheet_uuid(*parts: object) -> str:
    return str(uuid.uuid5(UUID_NAMESPACE, "|".join(str(part) for part in parts)))


def _root_sheet(index: int, title: str, file_name: str) -> Sheet:
    width = 90.0
    height = 60.0
    columns = 2
    x = 30.0 + (index % columns) * 110.0
    y = 30.0 + (index // columns) * 80.0
    return Sheet(
        name=title,
        file_name=file_name,
        at=Point(x, y),
        width=width,
        height=height,
        uuid=_sheet_uuid("root_sheet", index, title, file_name),
    )


def _multi_sheet_result(
    schematic,
    symbols,
    library_name: str,
    project_name: str,
    output_name: str,
) -> ConversionResult:
    unsupported: list[str] = []
    child_outputs: dict[str, str] = {}
    root_sheets: list[Sheet] = []

    for index, page in enumerate(schematic.pages):
        mapped_page, page_report = map_schematic(page, symbols)
        unsupported.extend(page_report.unsupported)
        child_name = _sheet_file_name(output_name, index, page.title)
        child_outputs[child_name] = write_schematic(
            mapped_page,
            library_name=library_name,
            project_name=project_name,
        )
        root_sheets.append(_root_sheet(index, page.title, child_name))

    root = Schematic(
        title=project_name,
        symbols=[],
        wires=[],
        buses=[],
        bus_entries=[],
        junctions=[],
        labels=[],
        texts=[],
        sheets=root_sheets,
        symbol_defs=[],
        uuid=_sheet_uuid("root", project_name, len(root_sheets)),
    )
    return ConversionResult(
        text=write_schematic(root, library_name=library_name, project_name=project_name),
        unsupported=unsupported,
        extra_outputs=child_outputs,
    )


def convert_library(input_path: str | Path) -> ConversionResult:
    library = read_library(input_path)
    symbols, report = map_library(library)
    return ConversionResult(text=write_symbol_library(symbols), unsupported=report.unsupported)


def convert_library_file(
    input_path: str | Path,
    output_path: str | Path | None = None,
    report_path: str | Path | None = None,
) -> str:
    result = convert_library(input_path)
    if output_path is not None:
        Path(output_path).write_text(result.text, encoding="utf-8")
    if report_path is not None:
        result.write_report(report_path)
    return result.text


def convert_schematic(
    input_path: str | Path,
    library_path: str | Path,
    library_name: str = "pcad_import",
    output_name: str | None = None,
) -> ConversionResult:
    project_name = Path(input_path).stem
    library = read_library(library_path)
    symbols, lib_report = map_library(library)
    schematic = read_schematic(input_path)
    if schematic.pages:
        result = _multi_sheet_result(
            schematic,
            symbols,
            library_name=library_name,
            project_name=project_name,
            output_name=output_name or f"{project_name}.kicad_sch",
        )
        result.unsupported = [*lib_report.unsupported, *result.unsupported]
        return result
    mapped, sch_report = map_schematic(schematic, symbols)
    return ConversionResult(
        text=write_schematic(mapped, library_name=library_name, project_name=project_name),
        unsupported=[*lib_report.unsupported, *sch_report.unsupported],
    )


def convert_schematic_file(
    input_path: str | Path,
    library_path: str | Path,
    output_path: str | Path | None = None,
    library_name: str = "pcad_import",
    report_path: str | Path | None = None,
) -> str:
    result = convert_schematic(
        input_path,
        library_path,
        library_name=library_name,
        output_name=Path(output_path).name if output_path is not None else None,
    )
    if output_path is not None:
        Path(output_path).write_text(result.text, encoding="utf-8")
        output_dir = Path(output_path).parent
        for extra_name, extra_text in result.extra_outputs.items():
            (output_dir / extra_name).write_text(extra_text, encoding="utf-8")
    if report_path is not None:
        result.write_report(report_path)
    return result.text
