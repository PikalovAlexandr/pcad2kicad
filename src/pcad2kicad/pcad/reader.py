from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .model import (
    PCADArc,
    PCADBus,
    PCADBusEntry,
    PCADJunction,
    PCADLabel,
    PCADLibrary,
    PCADLine,
    PCADPin,
    PCADPoint,
    PCADPolygon,
    PCADProperty,
    PCADRectangle,
    PCADSchematic,
    PCADSheet,
    PCADSheetPin,
    PCADSymbol,
    PCADSymbolInstance,
    PCADText,
    PCADWire,
)

_actual_default_units = "mil"


class ParseError(ValueError):
    """Raised when a supported PCAD ASCII grammar is invalid."""


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    current: list[str] = []
    in_string = False
    escape = False

    for char in text:
        if in_string:
            if escape:
                escapes = {
                    "\\": "\\",
                    '"': '"',
                    "n": "\n",
                    "r": "\r",
                    "t": "\t",
                }
                current.append(escapes.get(char, char))
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                tokens.append("".join(current))
                current = []
                in_string = False
            else:
                current.append(char)
            continue

        if char in ("(", ")"):
            if current:
                tokens.append("".join(current))
                current = []
            tokens.append(char)
        elif char.isspace():
            if current:
                tokens.append("".join(current))
                current = []
        elif char == '"':
            if current:
                tokens.append("".join(current))
                current = []
            in_string = True
        else:
            current.append(char)

    if in_string:
        raise ParseError("unterminated string literal")
    if current:
        tokens.append("".join(current))
    return tokens


def parse_sexpr(text: str) -> list[object]:
    roots = parse_all_sexpr(text)
    if len(roots) != 1:
        raise ParseError("expected a single root s-expression")
    return roots[0]


def parse_all_sexpr(text: str) -> list[list[object]]:
    tokens = tokenize(text)
    stack: list[list[object]] = [[]]

    for token in tokens:
        if token == "(":
            node: list[object] = []
            stack[-1].append(node)
            stack.append(node)
        elif token == ")":
            if len(stack) == 1:
                raise ParseError("unexpected closing parenthesis")
            stack.pop()
        else:
            stack[-1].append(token)

    if len(stack) != 1:
        raise ParseError("missing closing parenthesis")
    return [node for node in stack[0] if isinstance(node, list)]


def _decode_bytes_with_fallback(raw: bytes) -> str:
    for encoding in ("utf-8", "cp1251", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def _try_decode_utf16_no_bom(raw: bytes) -> str | None:
    """Decode UTF-16 without BOM; tolerate odd-length buffers (drop last byte)."""
    for decoder in ("utf-16-le", "utf-16-be"):
        for candidate in (raw, raw[:-1] if len(raw) % 2 == 1 else raw):
            if len(candidate) < 2:
                continue
            try:
                return candidate.decode(decoder)
            except UnicodeDecodeError:
                continue
    return None


def read_pcad_file_text(path: str | Path) -> str:
    """Read a PCAD file as text: BOM (UTF-8/UTF-16), optional UTF-16 without BOM, then legacy encodings."""
    raw = Path(path).read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8")
    if raw.startswith(b"\xff\xfe"):
        return raw.decode("utf-16-le")
    if raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16-be")

    sample = raw[: min(4096, len(raw))]
    if sample and (sample.count(0) / len(sample)) > 0.15:
        decoded = _try_decode_utf16_no_bom(raw)
        if decoded is not None:
            return decoded
        raise ParseError(
            "Файл похож на бинарный (много нулевых байт). "
            "Конвертер принимает только P-CAD ASCII. Сохраните схему в ASCII в P-CAD и повторите."
        )

    return _decode_bytes_with_fallback(raw)


def _validate_pcad_ascii_shape(text: str) -> None:
    stripped = text.lstrip("\ufeff \t\r\n")
    if not stripped:
        raise ParseError("Пустой файл.")
    if stripped[0] == "(":
        return
    # ACCEL_ASCII export: first line is "ACCEL_ASCII \"path\"", then S-expressions (see real .sch files).
    probe = stripped[:16384]
    if "(" in probe:
        return
    raise ParseError(
        "Файл не похож на P-CAD ASCII (нет S-expression с «(» в начале данных). "
        "Сохраните схему в формате ASCII в P-CAD (или экспорт с суффиксом ASCII в имени файла) и повторите конвертацию."
    )


def _find_roots(path: str | Path) -> list[list[object]]:
    text = read_pcad_file_text(path)
    _validate_pcad_ascii_shape(text)
    return parse_all_sexpr(text)


def _clean(text: object) -> str:
    return str(text).replace("\x00", "").strip()


def _child_map(items: Iterable[object]) -> dict[str, list[list[object]]]:
    result: dict[str, list[list[object]]] = {}
    for item in items:
        if isinstance(item, list) and item:
            result.setdefault(str(item[0]), []).append(item)
    return result


def _find_root(roots: list[list[object]], name: str) -> list[object] | None:
    for root in roots:
        if root and root[0] == name:
            return root
    return None


def _child(node: list[object], name: str) -> list[object] | None:
    mapping = _child_map(node[1:])
    values = mapping.get(name)
    return values[0] if values else None


def _child_scalar(node: list[object], name: str, default: str = "") -> str:
    mapping = _child_map(node[1:])
    values = mapping.get(name)
    if not values:
        return default
    child = values[0]
    if len(child) < 2 or isinstance(child[1], list):
        raise ParseError(f"child {name!r} must be scalar")
    return _clean(child[1])


def _pcad_scalar(node: list[object], name: str, default: str = "") -> str:
    child = _child(node, name)
    if child is None or len(child) < 2:
        return default
    return _clean(child[1])


def _float(value: str) -> float:
    return float(str(value))


def _unit_token(value: str) -> str | None:
    unit = value.lower()
    if unit in {"mm", "mil"}:
        return unit
    return None


def _to_mm_value(value: float, unit: str) -> float:
    if unit == "mm":
        return value
    return value * 0.0254


def _extract_actual_mm_values(tokens: list[object]) -> list[float]:
    values = [_clean(token) for token in tokens]
    result: list[float] = []
    i = 0
    while i < len(values):
        value = values[i]
        try:
            numeric = _float(value)
        except ValueError:
            i += 1
            continue

        unit = _actual_default_units
        if i + 1 < len(values):
            next_unit = _unit_token(values[i + 1])
            if next_unit:
                unit = next_unit
                i += 1
        result.append(_to_mm_value(numeric, unit))
        i += 1
    return result


def _int(node: list[object], name: str, default: int = 0) -> int:
    value = _child_scalar(node, name, str(default))
    return int(float(value))


def _point_from_list(node: list[object], name: str) -> PCADPoint:
    mapping = _child_map(node[1:])
    values = mapping.get(name)
    if not values:
        raise ParseError(f"child {name!r} is required")
    child = values[0]
    if len(child) != 3:
        raise ParseError(f"child {name!r} must contain x y")
    return PCADPoint(_float(_clean(child[1])), _float(_clean(child[2])))


def _pcad_point(node: list[object], name: str = "pt") -> PCADPoint:
    child = _child(node, name)
    if child is None:
        raise ParseError(f"child {name!r} is required")
    numeric_values = _extract_actual_mm_values(child[1:])
    if len(numeric_values) >= 2:
        return PCADPoint(numeric_values[0], numeric_values[1])
    raise ParseError(f"child {name!r} must contain a point")


def _point_from_pcad_tokens(point_node: list[object]) -> PCADPoint:
    numeric_values = _extract_actual_mm_values(point_node[1:])
    if len(numeric_values) >= 2:
        return PCADPoint(numeric_values[0], numeric_values[1])
    raise ParseError("pt must contain a point")


def _pcad_length(node: list[object], name: str, default: float = 0.0) -> float:
    child = _child(node, name)
    if child is None or len(child) < 2:
        return default
    values = _extract_actual_mm_values(child[1:])
    return values[0] if values else default


def _pcad_bool(node: list[object], name: str, default: bool = False) -> bool:
    child = _child(node, name)
    if child is None or len(child) < 2:
        return default
    return _clean(child[1]).lower() == "true"


def _units_from_roots(roots: list[list[object]]) -> str:
    header = _find_root(roots, "asciiHeader")
    if header is None:
        return "mil"
    return _pcad_scalar(header, "fileUnits", "Mil").lower()


def _points_from_pts(node: list[object]) -> list[PCADPoint]:
    mapping = _child_map(node[1:])
    pts_nodes = mapping.get("pts")
    if not pts_nodes:
        raise ParseError("wire must contain pts")
    points: list[PCADPoint] = []
    for child in pts_nodes[0][1:]:
        if isinstance(child, list) and child and child[0] == "xy" and len(child) == 3:
            points.append(PCADPoint(_float(_clean(child[1])), _float(_clean(child[2]))))
    if len(points) < 2:
        raise ParseError("wire must contain at least two points")
    return points


def _read_property(node: list[object]) -> PCADProperty:
    if len(node) != 3:
        raise ParseError("property must be (property name value)")
    return PCADProperty(name=_clean(node[1]), value=_clean(node[2]))


def _read_pin(node: list[object]) -> PCADPin:
    return PCADPin(
        number=_child_scalar(node, "number"),
        name=_child_scalar(node, "name"),
        at=_point_from_list(node, "at"),
        rotation=_int(node, "rotation", 0),
        length=float(_child_scalar(node, "length", "100")),
        electrical_type=_child_scalar(node, "type", "passive"),
        show_name=True,
        show_number=True,
    )


def _read_symbol(node: list[object]) -> PCADSymbol:
    symbol = PCADSymbol(
        name=_child_scalar(node, "name"),
        reference=_child_scalar(node, "reference", "U"),
        value=_child_scalar(node, "value", _child_scalar(node, "name")),
        description=_child_scalar(node, "description", ""),
    )

    for child in node[1:]:
        if not isinstance(child, list) or not child:
            continue
        tag = str(child[0])
        if tag == "property":
            symbol.properties.append(_read_property(child))
        elif tag == "rect":
            symbol.rectangles.append(
                PCADRectangle(
                    start=_point_from_list(child, "start"),
                    end=_point_from_list(child, "end"),
                    stroke_width=float(_child_scalar(child, "stroke_width", "10")),
                )
            )
        elif tag == "line":
            symbol.lines.append(
                PCADLine(
                    start=_point_from_list(child, "start"),
                    end=_point_from_list(child, "end"),
                    stroke_width=float(_child_scalar(child, "stroke_width", "10")),
                )
            )
        elif tag == "text":
            symbol.texts.append(
                PCADText(
                    text=_child_scalar(child, "value"),
                    at=_point_from_list(child, "at"),
                    rotation=_int(child, "rotation", 0),
                )
            )
        elif tag == "pin":
            symbol.pins.append(_read_pin(child))
    return symbol


def _read_symbol_instance(node: list[object]) -> PCADSymbolInstance:
    instance = PCADSymbolInstance(
        lib_symbol=_child_scalar(node, "lib_symbol"),
        reference=_child_scalar(node, "reference"),
        value=_child_scalar(node, "value"),
        at=_point_from_list(node, "at"),
        rotation=_int(node, "rotation", 0),
        unit=int(float(_child_scalar(node, "unit", "1"))),
    )
    for child in node[1:]:
        if isinstance(child, list) and child and child[0] == "property":
            instance.properties.append(_read_property(child))
    return instance


def _read_label(node: list[object]) -> PCADLabel:
    return PCADLabel(
        text=_child_scalar(node, "text"),
        at=_point_from_list(node, "at"),
        rotation=_int(node, "rotation", 0),
        kind=_child_scalar(node, "kind", "local"),
        shape=_child_scalar(node, "shape", "input"),
    )


def _read_sheet_pin(node: list[object]) -> PCADSheetPin:
    return PCADSheetPin(
        name=_child_scalar(node, "name"),
        at=_point_from_list(node, "at"),
        side=_child_scalar(node, "side", "left"),
        electrical_type=_child_scalar(node, "type", "input"),
    )


def _read_sheet(node: list[object]) -> PCADSheet:
    sheet = PCADSheet(
        name=_child_scalar(node, "name"),
        file_name=_child_scalar(node, "file"),
        at=_point_from_list(node, "at"),
        width=float(_child_scalar(node, "width")),
        height=float(_child_scalar(node, "height")),
    )
    for child in node[1:]:
        if isinstance(child, list) and child and child[0] == "pin":
            sheet.pins.append(_read_sheet_pin(child))
    return sheet


def _pcad_text_value(node: list[object]) -> str:
    scalars = [item for item in node[1:] if not isinstance(item, list)]
    if not scalars:
        return ""
    if len(scalars) >= 5:
        return _clean(scalars[4])
    return _clean(scalars[-1])


def _read_actual_pin(node: list[object]) -> PCADPin:
    pin_name = ""
    pin_name_node = _child(node, "pinName")
    if pin_name_node:
        text_node = _child(pin_name_node, "text")
        if text_node:
            pin_name = _pcad_text_value(text_node)
    pin_display = _child(node, "pinDisplay")
    show_name = True
    show_number = True
    if pin_display is not None:
        disp_name = _child(pin_display, "dispPinName")
        disp_num = _child(pin_display, "dispPinDes")
        if disp_name is not None and len(disp_name) > 1:
            show_name = _clean(disp_name[1]).lower() == "true"
        if disp_num is not None and len(disp_num) > 1:
            show_number = _clean(disp_num[1]).lower() == "true"
    pin_number = _pcad_scalar(node, "defaultPinDes", _pcad_scalar(node, "pinNum", "1"))
    length_node = _child(node, "pinLength")
    return PCADPin(
        number=pin_number,
        name=pin_name or pin_number,
        at=_pcad_point(node, "pt"),
        rotation=int(float(_pcad_scalar(node, "rotation", "0"))),
        length=_pcad_length(node, "pinLength", 0.0),
        length_explicit=length_node is not None,
        electrical_type="passive",
        show_name=show_name,
        show_number=show_number,
    )


def _read_actual_text(node: list[object]) -> PCADText:
    return PCADText(
        text=_pcad_text_value(node),
        at=_pcad_point(node, "pt"),
        rotation=int(float(_pcad_scalar(node, "rotation", "0"))),
    )


def _read_actual_arc(node: list[object]) -> PCADArc:
    return PCADArc(
        center=_pcad_point(node, "pt"),
        radius=_pcad_length(node, "radius"),
        start_angle=float(_pcad_scalar(node, "startAngle", "0")),
        sweep_angle=float(_pcad_scalar(node, "sweepAngle", "0")),
        stroke_width=_pcad_length(node, "width", 0.35),
    )


def _read_actual_line(node: list[object]) -> PCADLine:
    points = [item for item in node[1:] if isinstance(item, list) and item and item[0] == "pt"]
    if len(points) < 2:
        raise ParseError("line must contain two points")
    return PCADLine(
        start=_point_from_pcad_tokens(points[0]),
        end=_point_from_pcad_tokens(points[1]),
        stroke_width=_pcad_length(node, "width", 0.35),
    )


def _read_actual_poly(node: list[object]) -> PCADPolygon:
    points = [_point_from_pcad_tokens(item) for item in node[1:] if isinstance(item, list) and item and item[0] == "pt"]
    if len(points) < 3:
        raise ParseError("poly must contain at least three points")
    return PCADPolygon(
        points=points,
        stroke_width=_pcad_length(node, "width", 0.35),
    )


def _read_actual_symbol(node: list[object]) -> PCADSymbol:
    symbol = PCADSymbol(
        name=_clean(node[1]),
        reference="U",
        value=_pcad_scalar(node, "originalName", _clean(node[1])),
        description=_pcad_scalar(node, "originalName", _clean(node[1])),
    )
    for child in node[1:]:
        if not isinstance(child, list) or not child:
            continue
        tag = str(child[0])
        if tag == "pin":
            symbol.pins.append(_read_actual_pin(child))
        elif tag == "line":
            symbol.lines.append(_read_actual_line(child))
        elif tag == "poly":
            symbol.polygons.append(_read_actual_poly(child))
        elif tag == "arc":
            symbol.arcs.append(_read_actual_arc(child))
        elif tag == "text":
            symbol.texts.append(_read_actual_text(child))
    return symbol


def _extract_symbol_prefixes(library_node: list[object]) -> dict[str, str]:
    prefixes: dict[str, str] = {}
    for child in library_node[2:]:
        if not isinstance(child, list) or not child or child[0] != "compDef":
            continue
        comp_header = _child(child, "compHeader")
        if comp_header is None:
            continue
        prefix = _pcad_scalar(comp_header, "refDesPrefix", "")
        for attached in child[1:]:
            if not isinstance(attached, list) or not attached or attached[0] != "attachedSymbol":
                continue
            symbol_name = _pcad_scalar(attached, "symbolName", "")
            if not symbol_name:
                continue
            prefixes.setdefault(symbol_name, prefix)
            prefixes.setdefault(f"{symbol_name}_1", prefix)
    return prefixes


def _extract_comp_pin_overrides(
    library_node: list[object],
) -> dict[str, dict[int, dict[str, tuple[str, str]]]]:
    overrides: dict[str, dict[int, dict[str, tuple[str, str]]]] = {}
    for child in library_node[2:]:
        if not isinstance(child, list) or not child or child[0] != "compDef":
            continue
        comp_name = _clean(child[1]) if len(child) > 1 else ""
        if not comp_name:
            continue
        part_map: dict[int, dict[str, tuple[str, str]]] = {}
        for item in child[1:]:
            if not isinstance(item, list) or not item or item[0] != "compPin":
                continue
            pin_number = _clean(item[1]) if len(item) > 1 else ""
            sym_pin_num = _pcad_scalar(item, "symPinNum", "")
            part_num = int(float(_pcad_scalar(item, "partNum", "0")))
            if not pin_number or not sym_pin_num or part_num <= 0:
                continue
            pin_name = _pcad_scalar(item, "pinName", pin_number) or pin_number
            part_map.setdefault(part_num, {})[sym_pin_num] = (pin_number, pin_name)
        if part_map:
            overrides[comp_name] = part_map
    return overrides


def _read_actual_comp_inst(node: list[object]) -> dict[str, object]:
    data = {
        "reference": _clean(node[1]),
        "comp_ref": _pcad_scalar(node, "compRef", ""),
        "original_name": _pcad_scalar(node, "originalName", ""),
        "value": _pcad_scalar(node, "compValue", _pcad_scalar(node, "originalName", "")),
        "pattern": _pcad_scalar(node, "patternName", ""),
        "properties": [],
    }
    for child in node[1:]:
        if isinstance(child, list) and child and child[0] == "attr" and len(child) >= 3:
            data["properties"].append(PCADProperty(_clean(child[1]), _clean(child[2])))
    return data


def _read_actual_symbol_instance(
    node: list[object],
    comp_index: dict[str, dict[str, object]],
    comp_pin_overrides: dict[str, dict[int, dict[str, tuple[str, str]]]],
) -> PCADSymbolInstance:
    reference = _pcad_scalar(node, "refDesRef", "")
    comp = comp_index.get(reference, {})
    unit = int(float(_pcad_scalar(node, "partNum", "1")))
    comp_ref = str(comp.get("comp_ref", ""))
    instance = PCADSymbolInstance(
        lib_symbol=_pcad_scalar(node, "symbolRef", ""),
        reference=reference,
        value=str(comp.get("value", reference)),
        at=_pcad_point(node, "pt"),
        rotation=int(float(_pcad_scalar(node, "rotation", "0"))),
        is_flipped=_pcad_bool(node, "isFlipped", False),
        unit=unit,
        pin_overrides=comp_pin_overrides.get(comp_ref, {}).get(unit, {}).copy(),
    )
    pattern = str(comp.get("pattern", ""))
    if pattern:
        instance.properties.append(PCADProperty("Footprint", pattern))
    original_name = str(comp.get("original_name", ""))
    if original_name:
        instance.properties.append(PCADProperty("OriginalName", original_name))
    for prop in comp.get("properties", []):
        if isinstance(prop, PCADProperty):
            instance.properties.append(prop)
    for child in node[1:]:
        if isinstance(child, list) and child and child[0] == "attr" and len(child) >= 3:
            instance.properties.append(PCADProperty(_clean(child[1]), _clean(child[2])))
    return instance


def _read_actual_wire(node: list[object]) -> PCADWire:
    line = _child(node, "line")
    if line is None:
        raise ParseError("wire must contain line")
    points = [item for item in line[1:] if isinstance(item, list) and item and item[0] == "pt"]
    if len(points) < 2:
        raise ParseError("wire line must contain two points")
    return PCADWire(
        points=[
            _point_from_pcad_tokens(points[0]),
            _point_from_pcad_tokens(points[1]),
        ]
    )


def _read_actual_bus(node: list[object]) -> PCADBus:
    points = [item for item in node[1:] if isinstance(item, list) and item and item[0] == "pt"]
    if len(points) < 2:
        raise ParseError("bus must contain two points")
    return PCADBus(
        points=[
            _point_from_pcad_tokens(points[0]),
            _point_from_pcad_tokens(points[1]),
        ]
    )


def _read_actual_bus_entry(node: list[object]) -> PCADBusEntry:
    return PCADBusEntry(
        at=_pcad_point(node, "pt"),
        orient=_pcad_scalar(node, "orient", "Right"),
    )


def _read_actual_junction(node: list[object]) -> PCADJunction:
    return PCADJunction(at=_pcad_point(node, "pt"))


def _read_actual_port(node: list[object]) -> PCADLabel:
    return PCADLabel(
        text=_pcad_scalar(node, "netNameRef", ""),
        at=_pcad_point(node, "pt"),
        rotation=int(float(_pcad_scalar(node, "rotation", "0"))),
        kind="local",
        shape="input",
    )


def _read_actual_sheet(
    node: list[object],
    comp_index: dict[str, dict[str, object]],
    comp_pin_overrides: dict[str, dict[int, dict[str, tuple[str, str]]]],
    units: str,
    y_axis_up: bool,
) -> PCADSchematic:
    schematic = PCADSchematic(
        units=units,
        title=_clean(node[1]) or "Sheet",
        y_axis_up=y_axis_up,
    )
    for child in node[2:]:
        if not isinstance(child, list) or not child:
            continue
        tag = str(child[0])
        if tag == "symbol":
            schematic.symbol_instances.append(_read_actual_symbol_instance(child, comp_index, comp_pin_overrides))
        elif tag == "wire":
            schematic.wires.append(_read_actual_wire(child))
        elif tag == "bus":
            schematic.buses.append(_read_actual_bus(child))
        elif tag == "busEntry":
            schematic.bus_entries.append(_read_actual_bus_entry(child))
        elif tag == "junction":
            schematic.junctions.append(_read_actual_junction(child))
        elif tag == "port":
            label = _read_actual_port(child)
            if label.text:
                schematic.labels.append(label)
        elif tag == "text":
            text = _read_actual_text(child)
            if text.text:
                schematic.texts.append(text)
    return schematic


def read_library(path: str | Path) -> PCADLibrary:
    global _actual_default_units
    roots = _find_roots(path)
    if len(roots) == 1 and roots[0] and roots[0][0] == "pcad_library":
        root = roots[0]
        units = _child_scalar(root, "units", "mil")
        symbols = [_read_symbol(child) for child in root[1:] if isinstance(child, list) and child and child[0] == "symbol"]
        return PCADLibrary(units=units, symbols=symbols, y_axis_up=False)
    library = _find_root(roots, "library")
    if library is None:
        raise ParseError("expected either fixture pcad_library or real P-CAD library block")
    _actual_default_units = _units_from_roots(roots)
    prefix_map = _extract_symbol_prefixes(library)
    symbols = [_read_actual_symbol(child) for child in library[2:] if isinstance(child, list) and child and child[0] == "symbolDef"]
    for symbol in symbols:
        if symbol.name in prefix_map:
            symbol.reference = prefix_map[symbol.name] or symbol.reference
    return PCADLibrary(units="mm", symbols=symbols, y_axis_up=False)


def read_schematic(path: str | Path) -> PCADSchematic:
    global _actual_default_units
    roots = _find_roots(path)
    if len(roots) == 1 and roots[0] and roots[0][0] == "pcad_schematic":
        root = roots[0]
        schematic = PCADSchematic(
            units=_child_scalar(root, "units", "mil"),
            title=_child_scalar(root, "title", ""),
            y_axis_up=False,
        )
        for child in root[1:]:
            if not isinstance(child, list) or not child:
                continue
            tag = str(child[0])
            if tag == "symbol_instance":
                schematic.symbol_instances.append(_read_symbol_instance(child))
            elif tag == "wire":
                schematic.wires.append(PCADWire(points=_points_from_pts(child)))
            elif tag == "junction":
                schematic.junctions.append(PCADJunction(at=_point_from_list(child, "at")))
            elif tag == "label":
                schematic.labels.append(_read_label(child))
            elif tag == "text":
                schematic.texts.append(
                    PCADText(
                        text=_child_scalar(child, "text"),
                        at=_point_from_list(child, "at"),
                        rotation=_int(child, "rotation", 0),
                    )
                )
            elif tag == "sheet":
                schematic.sheets.append(_read_sheet(child))
        return schematic
    schematic_root = _find_root(roots, "schematicDesign")
    netlist_root = _find_root(roots, "netlist")
    library_root = _find_root(roots, "library")
    if schematic_root is None:
        raise ParseError("expected either fixture pcad_schematic or real P-CAD schematicDesign block")
    _actual_default_units = _units_from_roots(roots)
    schematic = PCADSchematic(
        units="mm",
        title=Path(path).stem,
        y_axis_up=True,
    )
    comp_index: dict[str, dict[str, object]] = {}
    comp_pin_overrides: dict[str, dict[int, dict[str, tuple[str, str]]]] = {}
    if netlist_root is not None:
        for child in netlist_root[1:]:
            if isinstance(child, list) and child and child[0] == "compInst":
                data = _read_actual_comp_inst(child)
                comp_index[str(data["reference"])] = data
    if library_root is not None:
        comp_pin_overrides = _extract_comp_pin_overrides(library_root)
    pages: list[PCADSchematic] = []
    for child in schematic_root[1:]:
        if isinstance(child, list) and child and child[0] == "sheet":
            pages.append(
                _read_actual_sheet(
                    child,
                    comp_index,
                    comp_pin_overrides,
                    schematic.units,
                    schematic.y_axis_up,
                )
            )
    if len(pages) == 1:
        return pages[0]
    schematic.pages = pages
    return schematic
