# PCAD to KiCad

Python-based converter for PCAD ASCII schematics to KiCad schematic format.

## Requirements

- Python 3.11+

## Binary vs ASCII `.sch`

The converter reads **P-CAD ASCII** (S-expressions). Exports may begin with an `ACCEL_ASCII "…"` header line before the first `(`; that is normal. Proprietary **binary** P-CAD schematics are not parsed; open the design in P-CAD and **save or export as ASCII** (many projects use `*_ASCII.sch` or similar in the filename), then convert that file.

If the file is text but not S-expression (wrong encoding), try exporting ASCII from P-CAD. UTF-8 / UTF-16 **with BOM** is accepted when the content is valid ASCII PCAD text.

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

## GUI (Tkinter)

After `pip install -e .`, run the graphical converter (pick PCAD `.sch`, output folder, base filename; multi-sheet names are previewed):

```sh
pcad2kicad-gui
```

On Linux, install Tk bindings if needed (e.g. Debian/Ubuntu: `sudo apt install python3-tk`).

If `python3-tk` is already installed but the GUI still fails, your `python3` may point to a different interpreter (venv, pyenv, etc.) that was built without Tk. Check:

```sh
python3 -c "import tkinter"
which python3
```

Run the GUI with the same Python that can import `tkinter`, for example:

```sh
/usr/bin/python3 -m pip install -e .
/usr/bin/python3 -m pcad2kicad.gui
```