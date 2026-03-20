from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class PCADPoint:
    x: float
    y: float


@dataclass(slots=True)
class PCADProperty:
    name: str
    value: str


@dataclass(slots=True)
class PCADPin:
    number: str
    name: str
    at: PCADPoint
    rotation: int = 0
    length: float = 100.0
    length_explicit: bool = True
    electrical_type: str = "passive"
    show_name: bool = True
    show_number: bool = True


@dataclass(slots=True)
class PCADRectangle:
    start: PCADPoint
    end: PCADPoint
    stroke_width: float = 10.0


@dataclass(slots=True)
class PCADLine:
    start: PCADPoint
    end: PCADPoint
    stroke_width: float = 10.0


@dataclass(slots=True)
class PCADPolygon:
    points: list[PCADPoint]
    stroke_width: float = 10.0


@dataclass(slots=True)
class PCADText:
    text: str
    at: PCADPoint
    rotation: int = 0


@dataclass(slots=True)
class PCADArc:
    center: PCADPoint
    radius: float
    start_angle: float
    sweep_angle: float
    stroke_width: float = 10.0


@dataclass(slots=True)
class PCADSymbol:
    name: str
    reference: str
    value: str
    description: str = ""
    properties: list[PCADProperty] = field(default_factory=list)
    rectangles: list[PCADRectangle] = field(default_factory=list)
    lines: list[PCADLine] = field(default_factory=list)
    polygons: list[PCADPolygon] = field(default_factory=list)
    arcs: list[PCADArc] = field(default_factory=list)
    texts: list[PCADText] = field(default_factory=list)
    pins: list[PCADPin] = field(default_factory=list)


@dataclass(slots=True)
class PCADLibrary:
    units: str
    symbols: list[PCADSymbol]
    y_axis_up: bool = False


@dataclass(slots=True)
class PCADSymbolInstance:
    lib_symbol: str
    reference: str
    value: str
    at: PCADPoint
    rotation: int = 0
    is_flipped: bool = False
    unit: int = 1
    pin_overrides: dict[str, tuple[str, str]] = field(default_factory=dict)
    properties: list[PCADProperty] = field(default_factory=list)


@dataclass(slots=True)
class PCADWire:
    points: list[PCADPoint]


@dataclass(slots=True)
class PCADBus:
    points: list[PCADPoint]


@dataclass(slots=True)
class PCADBusEntry:
    at: PCADPoint
    orient: str = "Right"


@dataclass(slots=True)
class PCADJunction:
    at: PCADPoint


@dataclass(slots=True)
class PCADLabel:
    text: str
    at: PCADPoint
    rotation: int = 0
    kind: str = "local"
    shape: str = "input"


@dataclass(slots=True)
class PCADSheetPin:
    name: str
    at: PCADPoint
    side: str = "left"
    electrical_type: str = "input"


@dataclass(slots=True)
class PCADSheet:
    name: str
    file_name: str
    at: PCADPoint
    width: float
    height: float
    pins: list[PCADSheetPin] = field(default_factory=list)


@dataclass(slots=True)
class PCADSchematic:
    units: str
    title: str
    symbol_instances: list[PCADSymbolInstance] = field(default_factory=list)
    wires: list[PCADWire] = field(default_factory=list)
    buses: list[PCADBus] = field(default_factory=list)
    bus_entries: list[PCADBusEntry] = field(default_factory=list)
    junctions: list[PCADJunction] = field(default_factory=list)
    labels: list[PCADLabel] = field(default_factory=list)
    texts: list[PCADText] = field(default_factory=list)
    sheets: list[PCADSheet] = field(default_factory=list)
    pages: list[PCADSchematic] = field(default_factory=list)
    y_axis_up: bool = False
