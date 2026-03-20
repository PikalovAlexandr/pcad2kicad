# PCAD to KiCad

Python-based converter for PCAD ASCII schematics to KiCad schematic format.

## Requirements

- Python 3.11+

## Install

```sh
pip install -e .
```

## Usage

Convert a schematic:

```sh
pcad2kicad-py schematic <input.sch> <library.sch> <output.kicad_sch> --library-name <kicad_lib_name>
```

Write an optional conversion report:

```sh
pcad2kicad-py schematic <input.sch> <library.sch> <output.kicad_sch> --library-name <kicad_lib_name> --report <report.json>
```

Convert a symbol library:

```sh
pcad2kicad-py symbols <input.lib_or_sch> <output.kicad_sym>
```