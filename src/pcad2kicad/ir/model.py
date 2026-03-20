from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class Point:
    x: float
    y: float


@dataclass(slots=True)
class Field:
    name: str
    value: str
    at: Point
    rotation: int = 0
    visible: bool = True


@dataclass(slots=True)
class PinDef:
    number: str
    name: str
    at: Point
    rotation: int
    length: float
    electrical_type: str = "passive"
    show_name: bool = True
    show_number: bool = True


@dataclass(slots=True)
class RectangleGraphic:
    start: Point
    end: Point
    stroke_width: float = 0.254


@dataclass(slots=True)
class LineGraphic:
    start: Point
    end: Point
    stroke_width: float = 0.254


@dataclass(slots=True)
class PolygonGraphic:
    points: list[Point]
    stroke_width: float = 0.254


@dataclass(slots=True)
class TextGraphic:
    text: str
    at: Point
    rotation: int = 0
    uuid: str = ""


@dataclass(slots=True)
class ArcGraphic:
    start: Point
    mid: Point
    end: Point
    stroke_width: float = 0.254


@dataclass(slots=True)
class SymbolDef:
    name: str
    reference: str
    value: str
    description: str = ""
    fields: list[Field] = field(default_factory=list)
    rectangles: list[RectangleGraphic] = field(default_factory=list)
    lines: list[LineGraphic] = field(default_factory=list)
    polygons: list[PolygonGraphic] = field(default_factory=list)
    arcs: list[ArcGraphic] = field(default_factory=list)
    texts: list[TextGraphic] = field(default_factory=list)
    pins: list[PinDef] = field(default_factory=list)


@dataclass(slots=True)
class SymbolInstance:
    lib_symbol: str
    reference: str
    value: str
    at: Point
    rotation: int = 0
    mirror: str = ""
    unit: int = 1
    fields: list[Field] = field(default_factory=list)
    uuid: str = ""


@dataclass(slots=True)
class Wire:
    points: list[Point]
    uuid: str = ""


@dataclass(slots=True)
class Bus:
    points: list[Point]
    uuid: str = ""


@dataclass(slots=True)
class BusEntry:
    at: Point
    size: Point
    uuid: str = ""


@dataclass(slots=True)
class Junction:
    at: Point
    uuid: str = ""


@dataclass(slots=True)
class Label:
    text: str
    at: Point
    rotation: int = 0
    kind: str = "local"
    shape: str = "input"
    uuid: str = ""


@dataclass(slots=True)
class SheetPin:
    name: str
    at: Point
    side: str = "left"
    electrical_type: str = "input"


@dataclass(slots=True)
class Sheet:
    name: str
    file_name: str
    at: Point
    width: float
    height: float
    pins: list[SheetPin] = field(default_factory=list)
    uuid: str = ""


@dataclass(slots=True)
class Schematic:
    title: str
    symbols: list[SymbolInstance]
    wires: list[Wire]
    buses: list[Bus]
    bus_entries: list[BusEntry]
    junctions: list[Junction]
    labels: list[Label]
    texts: list[TextGraphic]
    sheets: list[Sheet]
    symbol_defs: list[SymbolDef]
    uuid: str = ""


@dataclass(slots=True)
class ConversionReport:
    unsupported: list[str] = field(default_factory=list)
