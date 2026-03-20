# MVP Coverage

This repository now contains a Python MVP pipeline for `PCAD ASCII -> KiCad 9`.

## Fixture Corpus

The original repository did not contain real schematic inputs or regression data. To unblock implementation, the MVP ships with a representative fixture corpus under `tests/fixtures/`:

- `pcad_symbol/simple_symbol.pcad`
  - single symbol
  - rectangle body
  - two pins
  - one custom property
- `pcad_schematic/simple_schematic.pcad`
  - one sheet
  - one symbol instance
  - wires
  - local label
  - junction
- `pcad_schematic/hierarchical_schematic.pcad`
  - root sheet metadata
  - hierarchical sheet block
  - sheet pin
  - hierarchical label

## Supported MVP Scope

The new Python converter supports the following input subset:

- `pcad_library`
- `symbol`
- `pin`
- `rect`
- `line`
- `text`
- `property`
- `pcad_schematic`
- `symbol_instance`
- `wire`
- `junction`
- `label`
- `sheet`
- `sheet.pin`

## Explicit Non-Goals Of This MVP

The following PCAD features are still reported as unsupported or are not modeled yet:

- buses with bus entries
- arbitrary arcs and bezier primitives
- multi-unit gate packing rules
- page templates and title block import fidelity
- embedded footprint conversion from schematic inputs
- full compatibility with every historic PCAD ASCII dialect

## Next Input Upgrade

When real customer data is available, the fixture corpus should be extended with:

- at least one multi-page PCAD project
- at least one file with non-ASCII field values
- at least one design using buses
- at least one design with power symbols and hidden pins
