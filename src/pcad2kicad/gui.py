"""Tkinter GUI for PCAD → KiCad schematic conversion."""

from __future__ import annotations

import queue
import sys
import threading
from pathlib import Path

from .pcad.reader import read_schematic
from .service import convert_schematic_file, preview_sheet_file_names


def _page_titles(schematic) -> list[str]:
    if schematic.pages:
        return [page.title for page in schematic.pages]
    return []


def _build_preview_text(output_dir: Path, base_stem: str, page_titles: list[str]) -> str:
    out_name = f"{base_stem}.kicad_sch"
    root_line = str(output_dir / out_name)
    lines = [f"Корень: {root_line}"]
    if page_titles:
        lines.append("")
        lines.append("Листы (дочерние файлы):")
        for child in preview_sheet_file_names(out_name, page_titles):
            lines.append(str(output_dir / child))
    else:
        lines.append("")
        lines.append("Один лист — создаётся только корневой файл.")
    return "\n".join(lines)


def main() -> None:
    try:
        import tkinter as tk
        import tkinter.scrolledtext as scrolledtext
        from tkinter import filedialog, messagebox, simpledialog, ttk
    except ImportError as exc:
        raise SystemExit(
            "\n".join(
                [
                    "Не удалось загрузить Tkinter (нужен модуль _tkinter).",
                    f"Интерпретатор: {sys.executable}",
                    f"Ошибка: {exc!s}",
                    "",
                    "Часто это не тот Python, для которого установлен пакет python3-tk:",
                    "  проверьте:  python3 -c \"import tkinter\"",
                    "Если ошибка только в venv — установите пакет в это окружение или",
                    "запустите системным интерпретатором, у которого есть Tk, например:",
                    "  /usr/bin/python3 -m pcad2kicad.gui",
                    "",
                    "В Debian/Ubuntu при отсутствии пакета: sudo apt install python3-tk",
                ]
            )
        ) from exc

    class ConverterApp:
        def __init__(self, root: tk.Tk) -> None:
            self.root = root
            root.title("PCAD → KiCad")
            root.minsize(560, 420)

            self._input_path = tk.StringVar()
            self._output_dir = tk.StringVar()
            self._base_stem = tk.StringVar()
            self._library_name = tk.StringVar(value="pcad_import")
            self._save_report = tk.BooleanVar(value=True)
            self._status = tk.StringVar(value="Выберите файл схемы PCAD.")

            self._page_titles: list[str] = []
            self._result_queue: queue.Queue[tuple[str, object]] = queue.Queue()
            self._poll_after_id: str | None = None
            self._shutting_down = False

            pad = {"padx": 8, "pady": 4}
            browse_w = 12
            row = 0

            ttk.Label(root, text="Файл PCAD (.sch):").grid(row=row, column=0, sticky="w", **pad)
            ttk.Entry(root, textvariable=self._input_path, width=52).grid(row=row, column=1, sticky="ew", **pad)
            in_btns = ttk.Frame(root)
            in_btns.grid(row=row, column=2, columnspan=2, sticky="e", **pad)
            ttk.Button(in_btns, text="Обзор…", width=browse_w, command=self._browse_input).grid(row=0, column=0, sticky="e")
            _sp_in = ttk.Frame(in_btns, width=34, height=28)
            _sp_in.grid(row=0, column=1, sticky="e")
            _sp_in.grid_propagate(False)
            row += 1

            ttk.Label(root, text="Папка сохранения:").grid(row=row, column=0, sticky="w", **pad)
            ttk.Entry(root, textvariable=self._output_dir, width=52).grid(row=row, column=1, sticky="ew", **pad)
            out_btns = ttk.Frame(root)
            out_btns.grid(row=row, column=2, columnspan=2, sticky="e", **pad)
            ttk.Button(out_btns, text="Обзор…", width=browse_w, command=self._browse_output_dir).grid(row=0, column=0, sticky="e")
            self._btn_new_folder = ttk.Button(
                out_btns,
                text="📁+",
                width=3,
                command=self._create_output_folder,
            )
            self._btn_new_folder.grid(row=0, column=1, sticky="e", padx=(6, 0))
            self._attach_tooltip(self._btn_new_folder, "Создать новую папку")
            row += 1

            ttk.Label(root, text="Базовое имя (без пути):").grid(row=row, column=0, sticky="w", **pad)
            ttk.Entry(root, textvariable=self._base_stem, width=52).grid(row=row, column=1, columnspan=3, sticky="ew", **pad)
            row += 1

            ttk.Label(root, text="Имя библиотеки KiCad:").grid(row=row, column=0, sticky="w", **pad)
            ttk.Entry(root, textvariable=self._library_name, width=52).grid(row=row, column=1, columnspan=3, sticky="ew", **pad)
            row += 1

            ttk.Checkbutton(root, text="Сохранить отчёт JSON рядом с результатом", variable=self._save_report).grid(
                row=row, column=1, columnspan=3, sticky="w", **pad
            )
            row += 1

            ttk.Label(root, text="Превью имён файлов:").grid(row=row, column=0, sticky="nw", **pad)
            self._preview = tk.Text(root, height=12, width=64, wrap="word", state="disabled")
            self._preview.grid(row=row, column=1, columnspan=3, sticky="nsew", **pad)
            row += 1

            ttk.Button(root, text="Обновить превью", command=self._refresh_preview).grid(row=row, column=1, sticky="w", **pad)
            row += 1

            self._convert_btn = ttk.Button(root, text="Конвертировать", command=self._start_convert)
            self._convert_btn.grid(row=row, column=1, sticky="w", **pad)
            row += 1

            ttk.Label(root, textvariable=self._status).grid(row=row, column=0, columnspan=4, sticky="w", **pad)

            root.columnconfigure(1, weight=1)
            root.rowconfigure(5, weight=1)

            self._base_stem.trace_add("write", lambda *_: self._refresh_preview())
            self._output_dir.trace_add("write", lambda *_: self._refresh_preview())

            self._poll_queue()

        def _attach_tooltip(self, widget: tk.Misc, text: str) -> None:
            tip_window: tk.Toplevel | None = None
            after_id: str | None = None

            def cancel_scheduled() -> None:
                nonlocal after_id
                if after_id is not None:
                    self.root.after_cancel(after_id)
                    after_id = None

            def hide_tip(_event: object | None = None) -> None:
                cancel_scheduled()
                nonlocal tip_window
                if tip_window is not None:
                    tip_window.destroy()
                    tip_window = None

            def show_tip() -> None:
                nonlocal tip_window, after_id
                after_id = None
                if tip_window is not None:
                    return
                tip_window = tk.Toplevel(self.root)
                tip_window.wm_overrideredirect(True)
                tip_window.wm_attributes("-topmost", True)
                x = widget.winfo_rootx() + max(0, widget.winfo_width() // 2 - 70)
                y = widget.winfo_rooty() + widget.winfo_height() + 4
                tip_window.wm_geometry(f"+{x}+{y}")
                lbl = ttk.Label(tip_window, text=text, padding=(6, 4), relief="solid", borderwidth=1)
                lbl.pack()

            def schedule_show(_event: object | None = None) -> None:
                cancel_scheduled()
                nonlocal after_id
                after_id = self.root.after(350, show_tip)

            widget.bind("<Enter>", schedule_show)
            widget.bind("<Leave>", hide_tip)

        def _show_error(self, title: str, message: str) -> None:
            msg = str(message)
            if len(msg) <= 700 and msg.count("\n") < 12:
                messagebox.showerror(title, msg)
                return
            win = tk.Toplevel(self.root)
            win.title(title)
            win.minsize(420, 220)
            text_w = scrolledtext.ScrolledText(win, height=14, width=78, wrap="word")
            text_w.pack(fill="both", expand=True, padx=8, pady=8)
            text_w.insert("1.0", msg)
            text_w.configure(state="disabled")
            ttk.Button(win, text="OK", command=win.destroy).pack(pady=(0, 8))

        def _browse_input(self) -> None:
            path = filedialog.askopenfilename(
                title="Файл схемы PCAD",
                filetypes=[("PCAD schematic", "*.sch"), ("Все файлы", "*.*")],
            )
            if not path:
                return
            self._input_path.set(path)
            p = Path(path)
            if not self._output_dir.get().strip():
                self._output_dir.set(str(p.parent))
            self._base_stem.set(p.stem)
            self._library_name.set(p.stem)
            self._load_schematic_async(path)

        def _browse_output_dir(self) -> None:
            d = filedialog.askdirectory(title="Папка для сохранения KiCad")
            if d:
                self._output_dir.set(d)

        def _create_output_folder(self) -> None:
            parent_str = self._output_dir.get().strip()
            if not parent_str:
                parent_str = filedialog.askdirectory(title="Выберите родительскую папку")
                if not parent_str:
                    return
            parent = Path(parent_str)
            if not parent.is_dir():
                messagebox.showerror("Новая папка", "Сначала укажите существующую родительскую папку или выберите её через «Обзор…».")
                return
            name = simpledialog.askstring("Новая папка", "Имя новой папки:", parent=self.root)
            if not name:
                return
            name = name.strip()
            if not name or name in {".", ".."}:
                messagebox.showerror("Новая папка", "Укажите непустое имя папки.")
                return
            if "/" in name or "\\" in name or Path(name).parts != (name,):
                messagebox.showerror("Новая папка", "Имя не должно содержать путь — только одно имя каталога.")
                return
            new_path = (parent / name).resolve()
            try:
                new_path.mkdir(parents=False, exist_ok=False)
            except FileExistsError:
                if messagebox.askyesno("Новая папка", f"Папка уже существует:\n{new_path}\n\nИспользовать её как папку сохранения?"):
                    self._output_dir.set(str(new_path))
                    self._refresh_preview()
                return
            except OSError as exc:
                self._show_error("Новая папка", f"Не удалось создать папку:\n{exc}")
                return
            self._output_dir.set(str(new_path))
            self._refresh_preview()
            self._status.set(f"Создана папка: {new_path}")

        def _set_preview_text(self, text: str) -> None:
            self._preview.configure(state="normal")
            self._preview.delete("1.0", "end")
            self._preview.insert("1.0", text)
            self._preview.configure(state="disabled")

        def _load_schematic_async(self, path: str) -> None:
            self._status.set("Чтение схемы…")
            self._convert_btn.configure(state="disabled")

            def work() -> None:
                try:
                    sch = read_schematic(path)
                    self._result_queue.put(("titles", _page_titles(sch)))
                except Exception as exc:  # noqa: BLE001 — show in UI
                    self._result_queue.put(("titles_err", exc))

            threading.Thread(target=work, daemon=True).start()

        def _refresh_preview(self) -> None:
            self._update_preview_from_state()

        def _update_preview_from_state(self) -> None:
            out_dir = self._output_dir.get().strip()
            stem = self._base_stem.get().strip()
            if not out_dir or not stem:
                self._set_preview_text("Укажите папку сохранения и базовое имя.")
                return
            try:
                od = Path(out_dir)
                text = _build_preview_text(od, stem, self._page_titles)
                self._set_preview_text(text)
            except OSError:
                self._set_preview_text("Некорректный путь к папке.")

        def _poll_queue(self) -> None:
            try:
                while True:
                    kind, payload = self._result_queue.get_nowait()
                    if kind == "titles":
                        self._page_titles = payload  # type: ignore[assignment]
                        self._status.set("Схема загружена.")
                        self._convert_btn.configure(state="normal")
                        self._update_preview_from_state()
                    elif kind == "titles_err":
                        self._page_titles = []
                        self._status.set("Ошибка чтения схемы.")
                        self._convert_btn.configure(state="normal")
                        self._show_error("Ошибка чтения", str(payload))
                        self._update_preview_from_state()
                    elif kind == "done":
                        self._status.set("Готово.")
                        self._convert_btn.configure(state="normal")
                        messagebox.showinfo("Конвертация", "Файлы сохранены.")
                    elif kind == "convert_err":
                        self._status.set("Ошибка конвертации.")
                        self._convert_btn.configure(state="normal")
                        self._show_error("Ошибка конвертации", str(payload))
            except queue.Empty:
                pass
            if not self._shutting_down:
                self._poll_after_id = self.root.after(150, self._poll_queue)

        def _validate(self) -> Path | None:
            inp = self._input_path.get().strip()
            if not inp or not Path(inp).is_file():
                messagebox.showerror("Проверка", "Укажите существующий файл .sch.")
                return None
            out_dir = self._output_dir.get().strip()
            if not out_dir:
                messagebox.showerror("Проверка", "Укажите папку сохранения.")
                return None
            od = Path(out_dir)
            if not od.is_dir():
                messagebox.showerror("Проверка", "Папка сохранения не существует или недоступна.")
                return None
            stem = self._base_stem.get().strip()
            if not stem:
                messagebox.showerror("Проверка", "Укажите базовое имя.")
                return None
            if Path(stem).name != stem or "/" in stem or "\\" in stem:
                messagebox.showerror("Проверка", "Базовое имя не должно содержать путь или разделители.")
                return None
            lib = self._library_name.get().strip()
            if not lib:
                messagebox.showerror("Проверка", "Укажите имя библиотеки KiCad.")
                return None
            return od / f"{stem}.kicad_sch"

        def _start_convert(self) -> None:
            output_path = self._validate()
            if output_path is None:
                return
            inp = self._input_path.get().strip()
            lib = self._library_name.get().strip()
            report_path = None
            if self._save_report.get():
                report_path = output_path.parent / f"{output_path.stem}.report.json"

            self._status.set("Конвертация…")
            self._convert_btn.configure(state="disabled")

            def work() -> None:
                try:
                    convert_schematic_file(
                        inp,
                        inp,
                        output_path,
                        library_name=lib,
                        report_path=report_path,
                    )
                    self._result_queue.put(("done", None))
                except Exception as exc:  # noqa: BLE001
                    self._result_queue.put(("convert_err", exc))

            threading.Thread(target=work, daemon=True).start()

    root = tk.Tk()
    app = ConverterApp(root)

    def on_close() -> None:
        app._shutting_down = True
        if app._poll_after_id is not None:
            root.after_cancel(app._poll_after_id)
            app._poll_after_id = None
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()


if __name__ == "__main__":
    main()
