# Entity Mapping

This file documents the normalized mapping used by the Python MVP converter.

## Units

- input values in `mil` are converted to `mm`
- input values in `mm` are preserved
- rotations are normalized to integer degrees

## Library Mapping

| PCAD entity | IR entity | KiCad 9 output |
| --- | --- | --- |
| `symbol` | `SymbolDef` | `symbol` in `.kicad_sym` |
| `pin` | `PinDef` | `pin` |
| `rect` | `RectangleGraphic` | `rectangle` |
| `line` | `LineGraphic` | `polyline` |
| `text` | `TextGraphic` | `text` |
| `property` | `Field` | `property` |

## Schematic Mapping

| PCAD entity | IR entity | KiCad 9 output |
| --- | --- | --- |
| `symbol_instance` | `SymbolInstance` | `symbol` |
| `wire` | `Wire` | `wire` |
| `junction` | `Junction` | `junction` |
| `label kind=local` | `Label(kind=local)` | `label` |
| `label kind=global` | `Label(kind=global)` | `global_label` |
| `label kind=hierarchical` | `Label(kind=hierarchical)` | `hierarchical_label` |
| `sheet` | `Sheet` | `sheet` |
| `sheet.pin` | `SheetPin` | `pin` inside `sheet` |

## KiCad 9 Writer Rules

- symbol libraries are emitted as `.kicad_sym`
- schematics are emitted as `.kicad_sch`
- UUIDs are generated deterministically from symbol names and object identity
- unsupported nodes are preserved in the conversion report instead of being silently discarded

## Current Gaps

- no netlist reconstruction beyond explicit wires and labels present in input
- no advanced electrical rule inference
- no bus entry or harness translation yet
