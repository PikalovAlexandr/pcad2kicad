from __future__ import annotations

from ..ir.model import ArcGraphic, LineGraphic, PolygonGraphic, RectangleGraphic, SymbolDef, TextGraphic
from .common import fmt, indent, point, property_line, q


PIN_TYPES = {
    "input": "input",
    "output": "output",
    "bidirectional": "bidirectional",
    "passive": "passive",
    "power_in": "power_in",
    "power_out": "power_out",
}


def _line(graphic: LineGraphic, level: int) -> str:
    return (
        f"{indent(level)}(polyline "
        f"(pts (xy {point(graphic.start)}) (xy {point(graphic.end)})) "
        f"(stroke (width {fmt(graphic.stroke_width)}) (type default)) "
        f"(fill (type none)))"
    )


def _rectangle(graphic: RectangleGraphic, level: int) -> str:
    return (
        f"{indent(level)}(rectangle (start {point(graphic.start)}) (end {point(graphic.end)}) "
        f"(stroke (width {fmt(graphic.stroke_width)}) (type default)) "
        f"(fill (type none)))"
    )


def _arc(graphic: ArcGraphic, level: int) -> str:
    return (
        f"{indent(level)}(arc "
        f"(start {point(graphic.start)}) "
        f"(mid {point(graphic.mid)}) "
        f"(end {point(graphic.end)}) "
        f"(stroke (width {fmt(graphic.stroke_width)}) (type default)) "
        f"(fill (type none)))"
    )


def _polygon(graphic: PolygonGraphic, level: int) -> str:
    points = list(graphic.points)
    if points and points[0] != points[-1]:
        points.append(points[0])
    pts = " ".join(f"(xy {point(poly_point)})" for poly_point in points)
    return (
        f"{indent(level)}(polyline "
        f"(pts {pts}) "
        f"(stroke (width {fmt(graphic.stroke_width)}) (type default)) "
        f"(fill (type none)))"
    )


def _text(graphic: TextGraphic, level: int) -> str:
    return (
        f"{indent(level)}(text \"{q(graphic.text)}\" (at {fmt(graphic.at.x)} {fmt(graphic.at.y)} {graphic.rotation}) "
        f"(effects (font (size 1.27 1.27))))"
    )


def _pin(pin, level: int) -> str:
    pin_type = PIN_TYPES.get(pin.electrical_type, "passive")
    name_hide = " hide" if not pin.show_name else ""
    number_hide = " hide" if not pin.show_number else ""
    return (
        f"{indent(level)}(pin {pin_type} line (at {fmt(pin.at.x)} {fmt(pin.at.y)} {pin.rotation}) "
        f"(length {fmt(pin.length)}) "
        f"(name \"{q(pin.name)}\" (effects (font (size 1.27 1.27)){name_hide})) "
        f"(number \"{q(pin.number)}\" (effects (font (size 1.27 1.27)){number_hide})))"
    )


def render_symbol(symbol: SymbolDef, level: int = 1) -> list[str]:
    all_names_hidden = bool(symbol.pins) and all(not pin.show_name for pin in symbol.pins)
    all_numbers_hidden = bool(symbol.pins) and all(not pin.show_number for pin in symbol.pins)
    pin_names_line = f"{indent(level + 1)}(pin_names (offset 0){' hide' if all_names_hidden else ''})"
    lines = [
        f"{indent(level)}(symbol \"{q(symbol.name)}\"",
        pin_names_line,
        f"{indent(level + 1)}(pin_numbers{' hide' if all_numbers_hidden else ''})",
        f"{indent(level + 1)}(in_bom yes)",
        f"{indent(level + 1)}(on_board yes)",
    ]
    for index, field in enumerate(symbol.fields):
        lines.append(property_line(field, index, level + 1))

    lines.append(f"{indent(level + 1)}(symbol \"{q(symbol.name)}_0_1\"")
    for rectangle in symbol.rectangles:
        lines.append(_rectangle(rectangle, level + 2))
    for line in symbol.lines:
        lines.append(_line(line, level + 2))
    for polygon in symbol.polygons:
        lines.append(_polygon(polygon, level + 2))
    for arc in symbol.arcs:
        lines.append(_arc(arc, level + 2))
    for text in symbol.texts:
        lines.append(_text(text, level + 2))
    for pin in symbol.pins:
        lines.append(_pin(pin, level + 2))
    lines.append(f"{indent(level + 1)})")
    lines.append(f"{indent(level)})")
    return lines


def write_symbol_library(symbols: list[SymbolDef]) -> str:
    lines = [
        "(kicad_symbol_lib (version 20211014) (generator pcad2kicad))",
    ]
    if symbols:
        lines = ["(kicad_symbol_lib (version 20211014) (generator pcad2kicad)"]
        for symbol in symbols:
            lines.extend(render_symbol(symbol, 1))
        lines.append(")")
    return "\n".join(lines) + "\n"
