from __future__ import annotations

from ..ir.model import Field, Point


def fmt(value: float) -> str:
    text = f"{value:.3f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text == "-0":
        return "0"
    return text


def indent(level: int) -> str:
    return "  " * level


def point(point: Point) -> str:
    return f"{fmt(point.x)} {fmt(point.y)}"


def q(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace("\"", "\\\"")
        .replace("\r", " ")
        .replace("\n", " ")
    )


def effects(field: Field | None = None) -> str:
    hidden = " hide" if field is not None and not field.visible else ""
    return f"(effects (font (size 1.27 1.27)){hidden})"


def property_line(field: Field, index: int, level: int) -> str:
    return (
        f"{indent(level)}(property \"{q(field.name)}\" \"{q(field.value)}\" "
        f"(id {index}) (at {fmt(field.at.x)} {fmt(field.at.y)} {field.rotation}) {effects(field)})"
    )
