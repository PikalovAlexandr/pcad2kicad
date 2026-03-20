from __future__ import annotations

from ..ir.model import Bus, BusEntry, Label, Schematic, Sheet, SymbolInstance, TextGraphic, Wire
from .common import fmt, indent, point, property_line, q
from .sym_writer import render_symbol


LABEL_TAGS = {
    "local": "label",
    "global": "global_label",
    "hierarchical": "hierarchical_label",
}


def _q_text_block(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace("\"", "\\\"")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\n", "\\n")
    )


def _wire(wire: Wire, level: int) -> str:
    pts = " ".join(f"(xy {point(pin)})" for pin in wire.points)
    return (
        f"{indent(level)}(wire (pts {pts}) "
        f"(stroke (width 0.1524) (type default)) "
        f"(uuid \"{wire.uuid}\"))"
    )


def _bus(bus: Bus, level: int) -> str:
    pts = " ".join(f"(xy {point(pin)})" for pin in bus.points)
    return (
        f"{indent(level)}(bus (pts {pts}) "
        f"(stroke (width 0.3048) (type default)) "
        f"(uuid \"{bus.uuid}\"))"
    )


def _bus_entry(bus_entry: BusEntry, level: int) -> str:
    return (
        f"{indent(level)}(bus_entry (at {fmt(bus_entry.at.x)} {fmt(bus_entry.at.y)}) "
        f"(size {fmt(bus_entry.size.x)} {fmt(bus_entry.size.y)}) "
        f"(stroke (width 0.1524) (type default)) "
        f"(uuid \"{bus_entry.uuid}\"))"
    )


def _label(label: Label, level: int) -> str:
    tag = LABEL_TAGS.get(label.kind, "label")
    shape = f" (shape {label.shape})" if tag != "label" else ""
    return (
        f"{indent(level)}({tag} \"{q(label.text)}\" (at {fmt(label.at.x)} {fmt(label.at.y)} {label.rotation})"
        f"{shape} (effects (font (size 1.27 1.27))) (uuid \"{label.uuid}\"))"
    )


def _text(text: TextGraphic, level: int) -> str:
    return (
        f"{indent(level)}(text \"{_q_text_block(text.text)}\" "
        f"(at {fmt(text.at.x)} {fmt(text.at.y)} {text.rotation}) "
        f"(effects (font (size 1.27 1.27))) "
        f"(uuid \"{text.uuid}\"))"
    )


def _symbol(instance: SymbolInstance, library_name: str, project_name: str, instance_path: str, level: int) -> list[str]:
    mirror = f" (mirror {instance.mirror})" if instance.mirror else ""
    lines = [
        f"{indent(level)}(symbol (lib_id \"{q(library_name)}:{q(instance.lib_symbol)}\") "
        f"(at {fmt(instance.at.x)} {fmt(instance.at.y)} {instance.rotation}){mirror} "
        f"(unit {instance.unit}) (in_bom yes) (on_board yes) (uuid \"{instance.uuid}\")"
    ]
    for index, field in enumerate(instance.fields):
        lines.append(property_line(field, index, level + 1))
    lines.append(
        f"{indent(level + 1)}(instances (project \"{q(project_name)}\" "
        f"(path \"{q(instance_path)}\" (reference \"{q(instance.reference)}\") (unit {instance.unit}))))"
    )
    lines.append(f"{indent(level)})")
    return lines


def _sheet(sheet: Sheet, level: int) -> list[str]:
    lines = [
        f"{indent(level)}(sheet (at {fmt(sheet.at.x)} {fmt(sheet.at.y)}) "
        f"(size {fmt(sheet.width)} {fmt(sheet.height)}) "
        f"(stroke (width 0.1524) (type default)) "
        f"(fill (color 0 0 0 0)) (uuid \"{sheet.uuid}\")"
    ]
    lines.append(
        f"{indent(level + 1)}(property \"Sheetname\" \"{q(sheet.name)}\" "
        f"(id 0) (at {fmt(sheet.at.x)} {fmt(sheet.at.y - 1.27)} 0) (effects (font (size 1.27 1.27))))"
    )
    lines.append(
        f"{indent(level + 1)}(property \"Sheetfile\" \"{q(sheet.file_name)}\" "
        f"(id 1) (at {fmt(sheet.at.x)} {fmt(sheet.at.y + sheet.height + 1.27)} 0) (effects (font (size 1.27 1.27))))"
    )
    for pin in sheet.pins:
        lines.append(
            f"{indent(level + 1)}(pin \"{q(pin.name)}\" {pin.electrical_type} "
            f"(at {fmt(pin.at.x)} {fmt(pin.at.y)} 0) (effects (font (size 1.27 1.27))))"
        )
    lines.append(f"{indent(level)})")
    return lines


def write_schematic(schematic: Schematic, library_name: str = "pcad_import", project_name: str = "pcad_import") -> str:
    root_instance_path = f"/{schematic.uuid}"
    lines = [
        "(kicad_sch (version 20231120) (generator pcad2kicad)",
        f"  (uuid \"{schematic.uuid}\")",
        "  (paper \"A4\")",
        f"  (title_block (title \"{q(schematic.title)}\"))",
        "  (lib_symbols",
    ]
    emitted: set[str] = set()
    for symbol in schematic.symbol_defs:
        if symbol.name in emitted:
            continue
        emitted.add(symbol.name)
        rendered = render_symbol(symbol, 2)
        rendered[0] = rendered[0].replace(f"\"{q(symbol.name)}\"", f"\"{q(library_name)}:{q(symbol.name)}\"", 1)
        lines.extend(rendered)
    lines.append("  )")

    for sheet in schematic.sheets:
        lines.extend(_sheet(sheet, 1))
    for junction in schematic.junctions:
        lines.append(
            f"  (junction (at {fmt(junction.at.x)} {fmt(junction.at.y)}) "
            f"(diameter 0) (color 0 0 0 0) (uuid \"{junction.uuid}\"))"
        )
    for wire in schematic.wires:
        lines.append(_wire(wire, 1))
    for bus in schematic.buses:
        lines.append(_bus(bus, 1))
    for bus_entry in schematic.bus_entries:
        lines.append(_bus_entry(bus_entry, 1))
    for label in schematic.labels:
        lines.append(_label(label, 1))
    for text in schematic.texts:
        lines.append(_text(text, 1))
    for instance in schematic.symbols:
        lines.extend(_symbol(instance, library_name, project_name, root_instance_path, 1))
    lines.append(")")
    return "\n".join(lines) + "\n"
