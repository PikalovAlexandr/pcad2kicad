from __future__ import annotations

import math
import uuid

from .ir.model import (
    ArcGraphic,
    Bus,
    BusEntry,
    ConversionReport,
    Field,
    Junction,
    Label,
    LineGraphic,
    PinDef,
    Point,
    PolygonGraphic,
    RectangleGraphic,
    Schematic,
    Sheet,
    SheetPin,
    SymbolDef,
    SymbolInstance,
    TextGraphic,
    Wire,
)
from .pcad.model import PCADLibrary, PCADSchematic


UUID_NAMESPACE = uuid.UUID("c808556f-81fe-4214-bf5f-b9f0264cb3af")
REF_FIELD_OFFSET_MM = 250.0 * 0.0254
VALUE_FIELD_OFFSET_MM = 120.0 * 0.0254
EXTRA_FIELD_OFFSET_MM = 240.0 * 0.0254


def _to_mm(value: float, units: str) -> float:
    if units.lower() == "mm":
        return value
    return value * 0.0254


def _point_to_mm(point, units: str) -> Point:
    return Point(x=_to_mm(point.x, units), y=_to_mm(point.y, units))


def _flip_angle(angle: int) -> int:
    return int((360 - angle) % 360)


def _pin_rotation(angle: int, y_axis_up: bool) -> int:
    mapped = _flip_angle(angle) if y_axis_up else angle
    return int((mapped + 180) % 360)


def _pin_anchor(point: Point, rotation: int, length: float) -> Point:
    if length <= 0:
        return point
    if rotation == 0:
        return Point(point.x - length, point.y)
    if rotation == 90:
        return Point(point.x, point.y - length)
    if rotation == 180:
        return Point(point.x + length, point.y)
    if rotation == 270:
        return Point(point.x, point.y + length)
    return point


def _is_passive_two_pin_symbol(lib_symbol: str, reference: str) -> bool:
    if lib_symbol in {"R_1", "C_1", "L_1", "L2_1"}:
        return True
    return reference in {"R", "C", "L"}


def _default_pin_length_mm(lib_symbol: str, reference: str) -> float:
    if _is_passive_two_pin_symbol(lib_symbol, reference):
        return 7.62
    if reference in {"P", "Z"}:
        return 7.62
    if reference == "U":
        return 7.62
    return 5.0


def _instance_rotation(lib_symbol: str, reference: str, rotation: int, y_axis_up: bool) -> int:
    if not y_axis_up:
        return rotation
    # Arrow-style power symbols in these P-CAD schematics already carry the
    # visual sheet orientation directly; flipping them mirrors the arrowhead.
    if reference.startswith("PWR") and lib_symbol.startswith("СТРЕЛКА"):
        return rotation
    if lib_symbol == "CP_1" and reference.startswith("C"):
        return rotation
    if lib_symbol == "DISCRETE_132_N_1" and reference.startswith("D"):
        return rotation
    if _is_passive_two_pin_symbol(lib_symbol, reference):
        return rotation
    return _flip_angle(rotation)


def _instance_mirror(rotation: int, is_flipped: bool) -> str:
    if not is_flipped:
        return ""
    return "y" if rotation in {0, 180} else "x"


def _library_point(point, units: str, y_axis_up: bool) -> Point:
    mapped = _point_to_mm(point, units)
    if y_axis_up:
        mapped.y = -mapped.y
    return mapped


def _arc_point(center, radius: float, angle: float, units: str, y_axis_up: bool) -> Point:
    radians = math.radians(angle)
    mapped = Point(
        x=_to_mm(center.x, units) + _to_mm(radius, units) * math.cos(radians),
        y=_to_mm(center.y, units) + _to_mm(radius, units) * math.sin(radians),
    )
    if y_axis_up:
        mapped.y = -mapped.y
    return mapped


def _override_symbol_pins(symbol: SymbolDef, name: str, overrides: dict[str, tuple[str, str]]) -> SymbolDef:
    pins: list[PinDef] = []
    for pin in symbol.pins:
        number, pin_name = overrides.get(pin.number, (pin.number, pin.name))
        pins.append(
            PinDef(
                number=number,
                name=pin_name,
                at=pin.at,
                rotation=pin.rotation,
                length=pin.length,
                electrical_type=pin.electrical_type,
                show_name=pin.show_name,
                show_number=pin.show_number,
            )
        )
    return SymbolDef(
        name=name,
        reference=symbol.reference,
        value=symbol.value,
        description=symbol.description,
        fields=symbol.fields,
        rectangles=symbol.rectangles,
        lines=symbol.lines,
        polygons=symbol.polygons,
        arcs=symbol.arcs,
        texts=symbol.texts,
        pins=pins,
    )


def _hide_symbol_pin_labels(reference: str, name: str, value: str) -> bool:
    if reference in {"R", "C", "L", "PWR"}:
        return True
    if name.startswith(("GND", "СТРЕЛКА")):
        return True
    if value.startswith(("GND", "СТРЕЛКА")):
        return True
    return False


def _schematic_bounds(schematic: PCADSchematic) -> tuple[float, float]:
    ys: list[float] = []
    for instance in schematic.symbol_instances:
        ys.append(_to_mm(instance.at.y, schematic.units))
    for wire in schematic.wires:
        ys.extend(_to_mm(point.y, schematic.units) for point in wire.points)
    for bus in schematic.buses:
        ys.extend(_to_mm(point.y, schematic.units) for point in bus.points)
    for bus_entry in schematic.bus_entries:
        ys.append(_to_mm(bus_entry.at.y, schematic.units))
    for junction in schematic.junctions:
        ys.append(_to_mm(junction.at.y, schematic.units))
    for label in schematic.labels:
        ys.append(_to_mm(label.at.y, schematic.units))
    for sheet in schematic.sheets:
        ys.append(_to_mm(sheet.at.y, schematic.units))
        ys.append(_to_mm(sheet.at.y + sheet.height, schematic.units))
    for text in schematic.texts:
        ys.append(_to_mm(text.at.y, schematic.units))
    if not ys:
        return 0.0, 0.0
    return min(ys), max(ys)


def _schematic_point(point, schematic: PCADSchematic, bounds: tuple[float, float]) -> Point:
    mapped = _point_to_mm(point, schematic.units)
    if schematic.y_axis_up:
        min_y, max_y = bounds
        mapped.y = min_y + max_y - mapped.y
    return mapped


def _stable_uuid(*parts: object) -> str:
    return str(uuid.uuid5(UUID_NAMESPACE, "|".join(str(part) for part in parts)))


def _map_bus_entry(point: Point, orient: str) -> tuple[Point, Point]:
    step = 2.54
    normalized = orient.lower()
    if normalized == "left":
        return Point(point.x - step, point.y), Point(step, -step)
    elif normalized == "up":
        return point, Point(step, step)
    return Point(point.x + step, point.y), Point(-step, -step)


def _label_anchor(point: Point, rotation: int, kind: str, bus_entries: list[BusEntry] | None = None) -> Point:
    if kind != "local":
        return point
    if bus_entries:
        nearest: BusEntry | None = None
        best_distance = float("inf")
        for bus_entry in bus_entries:
            dx = bus_entry.at.x - point.x
            dy = bus_entry.at.y - point.y
            if abs(dx) > 12.0 or abs(dy) > 6.0:
                continue
            distance = dx * dx + dy * dy
            if distance < best_distance:
                best_distance = distance
                nearest = bus_entry
        if nearest is not None:
            step = 2.54
            if nearest.size.x > 0 and nearest.size.y < 0:
                return Point(nearest.at.x - 3 * step, nearest.at.y)
            if nearest.size.x < 0 and nearest.size.y < 0:
                return Point(nearest.at.x + 2 * step, nearest.at.y)
    dx = 1.3
    dy = 0.38
    if rotation == 90:
        return Point(point.x - dy, point.y + dx)
    if rotation == 180:
        return Point(point.x - dx, point.y - dy)
    if rotation == 270:
        return Point(point.x + dy, point.y - dx)
    return Point(point.x + dx, point.y + dy)


def _symbol_fields(reference: str, value: str, description: str, properties, units: str) -> list[Field]:
    property_map = {prop.name: prop.value for prop in properties}
    fields = [
        Field("Reference", reference, Point(0.0, REF_FIELD_OFFSET_MM), 0, True),
        Field("Value", value, Point(0.0, -REF_FIELD_OFFSET_MM), 0, True),
        Field("Footprint", property_map.get("Footprint", ""), Point(0.0, 0.0), 0, False),
        Field("Datasheet", property_map.get("Datasheet", ""), Point(0.0, 0.0), 0, False),
    ]
    if description:
        fields.append(Field("Description", description, Point(0.0, 0.0), 0, False))
    for prop in properties:
        if prop.name in {"Reference", "Value", "Footprint", "Datasheet", "Description"}:
            continue
        fields.append(Field(prop.name, prop.value, Point(0.0, 0.0), 0, True))
    return fields


def map_library(library: PCADLibrary) -> tuple[list[SymbolDef], ConversionReport]:
    report = ConversionReport()
    symbols: list[SymbolDef] = []

    for symbol in library.symbols:
        fields = _symbol_fields(
            reference=symbol.reference,
            value=symbol.value,
            description=symbol.description,
            properties=symbol.properties,
            units=library.units,
        )

        texts = [
            TextGraphic(
                text=text.text,
                at=_library_point(text.at, library.units, library.y_axis_up),
                rotation=_flip_angle(text.rotation) if library.y_axis_up else text.rotation,
            )
            for text in symbol.texts
        ]
        pins = [
            PinDef(
                number=pin.number,
                name=pin.name,
                at=_pin_anchor(
                    _library_point(pin.at, library.units, library.y_axis_up),
                    _pin_rotation(pin.rotation, library.y_axis_up),
                    (
                        _to_mm(pin.length, library.units)
                        if pin.length_explicit
                        else _default_pin_length_mm(symbol.name, symbol.reference)
                    ),
                ),
                rotation=_pin_rotation(pin.rotation, library.y_axis_up),
                length=(
                    _to_mm(pin.length, library.units)
                    if pin.length_explicit
                    else _default_pin_length_mm(symbol.name, symbol.reference)
                ),
                electrical_type=pin.electrical_type,
                show_name=False
                if _hide_symbol_pin_labels(symbol.reference, symbol.name, symbol.value)
                else pin.show_name,
                show_number=False
                if _hide_symbol_pin_labels(symbol.reference, symbol.name, symbol.value)
                else pin.show_number,
            )
            for pin in symbol.pins
        ]

        symbols.append(
            SymbolDef(
                name=symbol.name,
                reference=symbol.reference,
                value=symbol.value,
                description=symbol.description,
                fields=fields,
                rectangles=[
                    RectangleGraphic(
                        start=_library_point(rect.start, library.units, library.y_axis_up),
                        end=_library_point(rect.end, library.units, library.y_axis_up),
                        stroke_width=_to_mm(rect.stroke_width, library.units),
                    )
                    for rect in symbol.rectangles
                ],
                lines=[
                    LineGraphic(
                        start=_library_point(line.start, library.units, library.y_axis_up),
                        end=_library_point(line.end, library.units, library.y_axis_up),
                        stroke_width=_to_mm(line.stroke_width, library.units),
                    )
                    for line in symbol.lines
                ],
                polygons=[
                    PolygonGraphic(
                        points=[_library_point(point, library.units, library.y_axis_up) for point in polygon.points],
                        stroke_width=_to_mm(polygon.stroke_width, library.units),
                    )
                    for polygon in symbol.polygons
                ],
                arcs=[
                    ArcGraphic(
                        start=_arc_point(
                            symbol_arc.center,
                            symbol_arc.radius,
                            symbol_arc.start_angle,
                            library.units,
                            library.y_axis_up,
                        ),
                        mid=_arc_point(
                            symbol_arc.center,
                            symbol_arc.radius,
                            symbol_arc.start_angle + symbol_arc.sweep_angle / 2.0,
                            library.units,
                            library.y_axis_up,
                        ),
                        end=_arc_point(
                            symbol_arc.center,
                            symbol_arc.radius,
                            symbol_arc.start_angle + symbol_arc.sweep_angle,
                            library.units,
                            library.y_axis_up,
                        ),
                        stroke_width=_to_mm(symbol_arc.stroke_width, library.units),
                    )
                    for symbol_arc in symbol.arcs
                ],
                texts=texts,
                pins=pins,
            )
        )
    return symbols, report


def map_schematic(schematic: PCADSchematic, symbol_defs: list[SymbolDef]) -> tuple[Schematic, ConversionReport]:
    report = ConversionReport()
    symbol_index = {symbol.name: symbol for symbol in symbol_defs}
    instances: list[SymbolInstance] = []
    effective_symbol_defs: dict[str, SymbolDef] = {}
    bounds = _schematic_bounds(schematic)

    for instance in schematic.symbol_instances:
        if instance.lib_symbol not in symbol_index:
            report.unsupported.append(f"Missing symbol definition: {instance.lib_symbol}")
            continue

        lib_symbol = instance.lib_symbol
        if instance.pin_overrides:
            lib_symbol = f"{instance.lib_symbol}__{instance.reference}_{instance.unit}"
            if lib_symbol not in effective_symbol_defs:
                effective_symbol_defs[lib_symbol] = _override_symbol_pins(
                    symbol_index[instance.lib_symbol],
                    lib_symbol,
                    instance.pin_overrides,
                )

        base_at = _schematic_point(instance.at, schematic, bounds)
        rotation = _instance_rotation(instance.lib_symbol, instance.reference, instance.rotation, schematic.y_axis_up)
        fields = [
            Field("Reference", instance.reference, base_at, rotation, True),
            Field("Value", instance.value, Point(base_at.x, base_at.y - VALUE_FIELD_OFFSET_MM), rotation, True),
        ]
        for prop in instance.properties:
            fields.append(
                Field(
                    prop.name,
                    prop.value,
                    Point(base_at.x, base_at.y - EXTRA_FIELD_OFFSET_MM),
                    rotation,
                    False,
                )
            )

        instances.append(
            SymbolInstance(
                lib_symbol=lib_symbol,
                reference=instance.reference,
                value=instance.value,
                at=base_at,
                rotation=rotation,
                mirror=_instance_mirror(instance.rotation, instance.is_flipped),
                unit=instance.unit,
                fields=fields,
                uuid=_stable_uuid("symbol", instance.reference, instance.lib_symbol, instance.at.x, instance.at.y),
            )
        )

    mapped_bus_entries = [
        BusEntry(
            at=_map_bus_entry(_schematic_point(bus_entry.at, schematic, bounds), bus_entry.orient)[0],
            size=_map_bus_entry(_schematic_point(bus_entry.at, schematic, bounds), bus_entry.orient)[1],
            uuid=_stable_uuid("bus_entry", bus_entry.at.x, bus_entry.at.y, bus_entry.orient),
        )
        for bus_entry in schematic.bus_entries
    ]

    mapped = Schematic(
        title=schematic.title,
        symbols=instances,
        wires=[
            Wire(
                points=[_schematic_point(point, schematic, bounds) for point in wire.points],
                uuid=_stable_uuid("wire", *[(point.x, point.y) for point in wire.points]),
            )
            for wire in schematic.wires
        ],
        buses=[
            Bus(
                points=[_schematic_point(point, schematic, bounds) for point in bus.points],
                uuid=_stable_uuid("bus", *[(point.x, point.y) for point in bus.points]),
            )
            for bus in schematic.buses
        ],
        bus_entries=mapped_bus_entries,
        junctions=[
            Junction(at=_schematic_point(junction.at, schematic, bounds), uuid=_stable_uuid("junction", junction.at.x, junction.at.y))
            for junction in schematic.junctions
        ],
        labels=[
            Label(
                text=label.text,
                at=_label_anchor(
                    _schematic_point(label.at, schematic, bounds),
                    _flip_angle(label.rotation) if schematic.y_axis_up else label.rotation,
                    label.kind,
                    mapped_bus_entries,
                ),
                rotation=_flip_angle(label.rotation) if schematic.y_axis_up else label.rotation,
                kind=label.kind,
                shape=label.shape,
                uuid=_stable_uuid("label", label.text, label.at.x, label.at.y, label.kind),
            )
            for label in schematic.labels
        ],
        texts=[
            TextGraphic(
                text=text.text,
                at=_schematic_point(text.at, schematic, bounds),
                rotation=_flip_angle(text.rotation) if schematic.y_axis_up else text.rotation,
                uuid=_stable_uuid("text", text.text, text.at.x, text.at.y, text.rotation),
            )
            for text in schematic.texts
        ],
        sheets=[
            Sheet(
                name=sheet.name,
                file_name=sheet.file_name,
                at=_schematic_point(sheet.at, schematic, bounds),
                width=_to_mm(sheet.width, schematic.units),
                height=_to_mm(sheet.height, schematic.units),
                pins=[
                    SheetPin(
                        name=pin.name,
                        at=_schematic_point(pin.at, schematic, bounds),
                        side=pin.side,
                        electrical_type=pin.electrical_type,
                    )
                    for pin in sheet.pins
                ],
                uuid=_stable_uuid("sheet", sheet.name, sheet.at.x, sheet.at.y),
            )
            for sheet in schematic.sheets
        ],
        symbol_defs=[
            *(symbol_index[instance.lib_symbol] for instance in schematic.symbol_instances if instance.lib_symbol in symbol_index),
            *effective_symbol_defs.values(),
        ],
        uuid=_stable_uuid("schematic", schematic.title, len(schematic.symbol_instances), len(schematic.wires)),
    )
    return mapped, report
