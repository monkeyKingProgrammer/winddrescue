#!/usr/bin/env python3
"""
Simple Windows UI for winddrescue.

The UI copies or moves one file or a whole folder tree. Each file is copied
through the same resumable rescue engine used by winddrescue.py.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import queue
import shutil
import stat
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Iterable, Optional, Tuple

from winddrescue import RescueCopier, determine_source_size, human_size
from winddrescue_metadata import APP_DISPLAY_NAME, APP_VERSION

VENDOR_DIR = Path(__file__).resolve().parent / ".vendor"
if VENDOR_DIR.exists():
    sys.path.insert(0, str(VENDOR_DIR))

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
except ImportError:
    DND_FILES = None
    TkinterDnD = None


DEFAULT_BLOCK_SIZE = 1024 * 1024
DEFAULT_SECTOR_SIZE = 4096


@dataclass(frozen=True)
class JobFile:
    source_file: Path
    relative: Path
    source_root: Path
    source_item: Path


class Cancelled(Exception):
    pass


class UiRescueCopier(RescueCopier):
    def __init__(
        self,
        *args,
        file_label: str,
        progress_callback: Callable[[str, float, str], None],
        cancel_event: threading.Event,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.file_label = file_label
        self.progress_callback = progress_callback
        self.cancel_event = cancel_event
        self.last_ui_report = 0.0

    def try_copy(self, pos: int, size: int, failure_status: str, operation: str) -> bool:
        if self.cancel_event.is_set():
            raise Cancelled()
        return super().try_copy(pos, size, failure_status, operation)

    def report(self, operation: str, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self.last_ui_report < 0.2:
            return
        stats = self.map.stats()
        rescued = stats["+"]
        pending = stats["?"] + stats["*"] + stats["/"]
        bad = stats["-"]
        percent = (rescued / self.size * 100.0) if self.size else 100.0
        text = (
            f"{self.file_label}: {operation}; "
            f"rescued {percent:.2f}% ({human_size(rescued)}), "
            f"bad {human_size(bad)}, pending {human_size(pending)}, "
            f"errors {self.read_errors}"
        )
        self.progress_callback(self.file_label, percent, text)
        self.last_ui_report = now

    def finish_line(self) -> None:
        pass


def safe_map_path(map_root: Path, relative_file: Path) -> Path:
    path = map_root / relative_file
    return Path(str(path) + ".map")


def iter_source_files(source: Path) -> Iterable[Tuple[Path, Path]]:
    if source.is_file():
        yield source, Path(source.name)
        return
    for root, dirs, files in os.walk(source):
        dirs[:] = [name for name in dirs if name not in {"System Volume Information", "$RECYCLE.BIN"}]
        root_path = Path(root)
        for name in files:
            file_path = root_path / name
            try:
                relative = file_path.relative_to(source.parent)
            except ValueError:
                relative = Path(source.name) / file_path.name
            yield file_path, relative


def iter_job_files(sources: Iterable[Path]) -> Iterable[JobFile]:
    for source in sources:
        if source.is_file():
            yield JobFile(source, Path(source.name), source.parent, source)
            continue
        for source_file, relative in iter_source_files(source):
            yield JobFile(source_file, relative, source, source)


def count_job_files(sources: Iterable[Path]) -> int:
    return sum(1 for _ in iter_job_files(sources))


def path_contains(parent: Path, child: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def copy_metadata(source: Path, destination: Path) -> None:
    try:
        shutil.copystat(source, destination, follow_symlinks=False)
    except OSError:
        pass


def clean_copy_verified(stats: dict, destination: Path, expected_size: int) -> bool:
    if stats["-"] or stats["/"] or stats["*"] or stats["?"]:
        return False
    try:
        return destination.exists() and destination.stat().st_size == expected_size
    except OSError:
        return False


def delete_source_file(path: Path) -> None:
    try:
        os.chmod(path, stat.S_IWRITE)
    except OSError:
        pass
    path.unlink()


def remove_empty_dirs(root: Path, log: Callable[[str], None]) -> None:
    if not root.is_dir():
        return
    for current, dirs, files in os.walk(root, topdown=False):
        path = Path(current)
        try:
            if not any(path.iterdir()):
                path.rmdir()
        except OSError as exc:
            log(f"Could not remove folder {path}: {exc}")


def list_pickable_children(folder: Path) -> list[Path]:
    children = []
    try:
        for child in folder.iterdir():
            children.append(child)
    except OSError:
        return []
    return sorted(children, key=lambda item: (not item.is_dir(), item.name.casefold()))


def format_file_size(path: Path) -> str:
    if path.is_dir():
        return ""
    try:
        return human_size(path.stat().st_size)
    except OSError:
        return ""


def format_modified_time(path: Path) -> str:
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(path.stat().st_mtime))
    except OSError:
        return ""


def display_type(path: Path) -> str:
    if path.is_dir():
        return "File folder"
    suffix = path.suffix.lower().lstrip(".")
    return f"{suffix.upper()} file" if suffix else "File"


def drive_roots() -> list[Path]:
    roots: list[Path] = []
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        root = Path(f"{letter}:\\")
        if root.exists():
            roots.append(root)
    return roots


def picker_places() -> list[Tuple[str, Path]]:
    home = Path.home()
    places = [
        ("Home", home),
        ("Desktop", home / "Desktop"),
        ("Documents", home / "Documents"),
        ("Downloads", home / "Downloads"),
    ]
    for root in drive_roots():
        places.append((str(root), root))
    return [(name, path) for name, path in places if path.exists()]


def parse_drop_paths(data: str) -> list[Path]:
    paths: list[str] = []
    buffer: list[str] = []
    in_braces = False
    for char in data:
        if in_braces:
            if char == "}":
                if buffer:
                    paths.append("".join(buffer))
                    buffer = []
                in_braces = False
            else:
                buffer.append(char)
            continue
        if char == "{":
            if buffer:
                paths.append("".join(buffer))
                buffer = []
            in_braces = True
            continue
        if char.isspace():
            if buffer:
                paths.append("".join(buffer))
                buffer = []
            continue
        buffer.append(char)
    if buffer:
        paths.append("".join(buffer))
    return [Path(path) for path in paths if path]


class MultiSourcePicker(tk.Toplevel):
    def __init__(self, parent: tk.Tk, on_add: Callable[[Iterable[Path]], None]) -> None:
        super().__init__(parent)
        self.title("Add Files/Folders")
        self.geometry("880x560")
        self.minsize(760, 480)
        self.transient(parent)
        self.grab_set()

        self.on_add = on_add
        self.current_dir = Path.home()
        self.items: list[Path] = []
        self.places: list[Tuple[str, Path]] = picker_places()
        self.path_var = tk.StringVar(value=str(self.current_dir))
        self.selection_var = tk.StringVar(value="")

        self._build()
        self.populate()

    def _build(self) -> None:
        outer = ttk.Frame(self, padding=12)
        outer.pack(fill=tk.BOTH, expand=True)

        nav = ttk.Frame(outer)
        nav.pack(fill=tk.X)
        ttk.Button(nav, text="Up", command=self.go_up, width=8).pack(side=tk.LEFT)
        ttk.Entry(nav, textvariable=self.path_var).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(nav, text="Go", command=self.go_to_typed_path, width=8).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(nav, text="Browse", command=self.browse_folder).pack(side=tk.LEFT, padx=(8, 0))

        hint = ttk.Label(
            outer,
            text="Ctrl+click or Shift+click to select multiple files and folders. Double-click a folder to open it.",
        )
        hint.pack(anchor=tk.W, pady=(8, 6))

        body = ttk.PanedWindow(outer, orient=tk.HORIZONTAL)
        body.pack(fill=tk.BOTH, expand=True)

        places_frame = ttk.Frame(body, width=160)
        self.places_list = tk.Listbox(places_frame, activestyle="none", exportselection=False)
        self.places_list.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        for name, _path in self.places:
            self.places_list.insert(tk.END, name)
        self.places_list.bind("<<ListboxSelect>>", self.open_place)
        body.add(places_frame, weight=0)

        file_frame = ttk.Frame(body)
        self.tree = ttk.Treeview(file_frame, columns=("type", "size", "modified"), selectmode="extended")
        self.tree.heading("#0", text="Name", anchor=tk.W)
        self.tree.heading("type", text="Type", anchor=tk.W)
        self.tree.heading("size", text="Size", anchor=tk.E)
        self.tree.heading("modified", text="Date modified", anchor=tk.W)
        self.tree.column("#0", width=320, minwidth=180, stretch=True)
        self.tree.column("type", width=120, minwidth=90, stretch=False)
        self.tree.column("size", width=90, minwidth=70, anchor=tk.E, stretch=False)
        self.tree.column("modified", width=140, minwidth=120, stretch=False)
        yscroll = ttk.Scrollbar(file_frame, orient=tk.VERTICAL, command=self.tree.yview)
        xscroll = ttk.Scrollbar(file_frame, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        file_frame.columnconfigure(0, weight=1)
        file_frame.rowconfigure(0, weight=1)
        self.tree.bind("<Double-Button-1>", self.open_selected_folder)
        self.tree.bind("<Return>", self.open_selected_folder)
        self.tree.bind("<<TreeviewSelect>>", self.update_selection_summary)
        body.add(file_frame, weight=1)

        ttk.Label(outer, textvariable=self.selection_var).pack(anchor=tk.W, pady=(8, 0))

        buttons = ttk.Frame(outer)
        buttons.pack(fill=tk.X, pady=(10, 0))
        ttk.Button(buttons, text="Add Selected", command=self.add_selected).pack(side=tk.LEFT)
        ttk.Button(buttons, text="Open Folder", command=self.open_selected_folder).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side=tk.RIGHT)

    def populate(self) -> None:
        self.items = list_pickable_children(self.current_dir)
        self.path_var.set(str(self.current_dir))
        self.tree.delete(*self.tree.get_children())
        for index, item in enumerate(self.items):
            name = item.name or str(item)
            if item.is_dir():
                name = f"{name}\\"
            self.tree.insert(
                "",
                tk.END,
                iid=str(index),
                text=name,
                values=(display_type(item), format_file_size(item), format_modified_time(item)),
            )
        self.update_selection_summary()

    def go_to_typed_path(self) -> None:
        path = Path(self.path_var.get().strip())
        if path.is_dir():
            self.current_dir = path
            self.populate()
        else:
            messagebox.showerror("Folder missing", "Enter an existing folder path.", parent=self)

    def browse_folder(self) -> None:
        path = filedialog.askdirectory(title="Choose folder to browse", parent=self, initialdir=str(self.current_dir))
        if path:
            self.current_dir = Path(path)
            self.populate()

    def go_up(self) -> None:
        parent = self.current_dir.parent
        if parent != self.current_dir:
            self.current_dir = parent
            self.populate()

    def selected_paths(self) -> list[Path]:
        selected: list[Path] = []
        for item_id in self.tree.selection():
            try:
                selected.append(self.items[int(item_id)])
            except (ValueError, IndexError):
                continue
        return selected

    def open_place(self, event=None) -> None:
        selection = self.places_list.curselection()
        if not selection:
            return
        _name, path = self.places[selection[0]]
        self.current_dir = path
        self.populate()

    def update_selection_summary(self, event=None) -> None:
        count = len(self.tree.selection())
        if count == 0:
            self.selection_var.set("No items selected.")
        elif count == 1:
            self.selection_var.set("1 item selected.")
        else:
            self.selection_var.set(f"{count} items selected.")

    def open_selected_folder(self, event=None) -> None:
        selected = self.selected_paths()
        if len(selected) != 1 or not selected[0].is_dir():
            return
        self.current_dir = selected[0]
        self.populate()

    def add_selected(self) -> None:
        selected = self.selected_paths()
        if not selected:
            messagebox.showinfo("Nothing selected", "Select one or more files or folders.", parent=self)
            return
        self.on_add(selected)
        self.destroy()


BaseTk = TkinterDnD.Tk if TkinterDnD is not None else tk.Tk


class RescueUi(BaseTk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"{APP_DISPLAY_NAME} {APP_VERSION}")
        self.geometry("900x620")
        self.minsize(760, 540)

        self.dest_var = tk.StringVar()
        self.operation_var = tk.StringVar(value="copy")
        self.overwrite_var = tk.BooleanVar(value=True)
        self.retry_var = tk.IntVar(value=1)
        self.status_var = tk.StringVar(value=f"{APP_DISPLAY_NAME} {APP_VERSION}. Choose a source and destination.")

        self.messages: queue.Queue[Tuple[str, object]] = queue.Queue()
        self.worker: Optional[threading.Thread] = None
        self.cancel_event = threading.Event()
        self.sources: list[Path] = []
        self.drag_drop_enabled = TkinterDnD is not None

        self._build()
        self.enable_drag_drop()
        self.after(100, self._poll_messages)

    def _build(self) -> None:
        outer = ttk.Frame(self, padding=14)
        outer.pack(fill=tk.BOTH, expand=True)

        source_frame = ttk.LabelFrame(outer, text="Sources")
        source_frame.pack(fill=tk.BOTH)
        source_buttons = ttk.Frame(source_frame)
        source_buttons.pack(fill=tk.X, padx=8, pady=(8, 4))
        ttk.Button(source_buttons, text="Add Files/Folders", command=self.add_files_and_folders).pack(side=tk.LEFT)
        ttk.Button(source_buttons, text="Add Files", command=self.add_files).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(source_buttons, text="Add Folder", command=self.add_folder).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(source_buttons, text="Remove Selected", command=self.remove_selected_sources).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(source_buttons, text="Clear", command=self.clear_sources).pack(side=tk.LEFT, padx=(8, 0))

        source_list_frame = ttk.Frame(source_frame)
        source_list_frame.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))
        self.source_list = ttk.Treeview(source_list_frame, columns=("kind", "path"), selectmode="extended", height=6)
        self.source_list.heading("#0", text="Name", anchor=tk.W)
        self.source_list.heading("kind", text="Kind", anchor=tk.W)
        self.source_list.heading("path", text="Path", anchor=tk.W)
        self.source_list.column("#0", width=220, minwidth=140, stretch=False)
        self.source_list.column("kind", width=90, minwidth=70, stretch=False)
        self.source_list.column("path", width=520, minwidth=220, stretch=True)
        self.source_list.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        source_scroll = ttk.Scrollbar(source_list_frame, orient=tk.VERTICAL, command=self.source_list.yview)
        source_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.source_list.configure(yscrollcommand=source_scroll.set)
        drop_text = "Drag files/folders here from Explorer." if self.drag_drop_enabled else "Drag-and-drop needs tkinterdnd2. Use Add Files/Folders."
        ttk.Label(source_frame, text=drop_text).pack(anchor=tk.W, padx=8, pady=(0, 8))

        dest_frame = ttk.LabelFrame(outer, text="Destination Folder")
        dest_frame.pack(fill=tk.X, pady=(10, 0))
        ttk.Entry(dest_frame, textvariable=self.dest_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=8, pady=8)
        ttk.Button(dest_frame, text="Browse", command=self.choose_destination).pack(side=tk.LEFT, padx=(0, 8), pady=8)

        options = ttk.Frame(outer)
        options.pack(fill=tk.X, pady=(12, 0))
        ttk.Radiobutton(options, text="Copy", value="copy", variable=self.operation_var).pack(side=tk.LEFT)
        ttk.Radiobutton(options, text="Move", value="move", variable=self.operation_var).pack(side=tk.LEFT, padx=(16, 0))
        ttk.Checkbutton(options, text="Overwrite existing files", variable=self.overwrite_var).pack(side=tk.LEFT, padx=(24, 0))
        ttk.Label(options, text="Retries:").pack(side=tk.LEFT, padx=(24, 4))
        ttk.Spinbox(options, from_=0, to=99, width=5, textvariable=self.retry_var).pack(side=tk.LEFT)

        actions = ttk.Frame(outer)
        actions.pack(fill=tk.X, pady=(12, 0))
        self.start_button = ttk.Button(actions, text="Start", command=self.start)
        self.start_button.pack(side=tk.LEFT)
        self.cancel_button = ttk.Button(actions, text="Cancel", command=self.cancel, state=tk.DISABLED)
        self.cancel_button.pack(side=tk.LEFT, padx=(8, 0))
        ttk.Label(actions, textvariable=self.status_var).pack(side=tk.LEFT, padx=(14, 0))

        progress_frame = ttk.Frame(outer)
        progress_frame.pack(fill=tk.X, pady=(14, 0))
        self.total_progress = ttk.Progressbar(progress_frame, mode="determinate", maximum=100)
        self.total_progress.pack(fill=tk.X)
        self.file_progress = ttk.Progressbar(progress_frame, mode="determinate", maximum=100)
        self.file_progress.pack(fill=tk.X, pady=(8, 0))

        log_frame = ttk.LabelFrame(outer, text="Log")
        log_frame.pack(fill=tk.BOTH, expand=True, pady=(12, 0))
        self.log_text = tk.Text(log_frame, height=14, wrap=tk.WORD)
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll = ttk.Scrollbar(log_frame, orient=tk.VERTICAL, command=self.log_text.yview)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.log_text.configure(yscrollcommand=scroll.set)

    def enable_drag_drop(self) -> None:
        if not self.drag_drop_enabled or DND_FILES is None:
            return
        for widget in (self, self.source_list):
            widget.drop_target_register(DND_FILES)
            widget.dnd_bind("<<Drop>>", self.handle_drop)

    def handle_drop(self, event) -> None:
        self.add_sources(parse_drop_paths(event.data))

    def add_files_and_folders(self) -> None:
        MultiSourcePicker(self, self.add_sources)

    def add_files(self) -> None:
        paths = filedialog.askopenfilenames(title="Choose source files")
        self.add_sources(Path(path) for path in paths)

    def add_folder(self) -> None:
        path = filedialog.askdirectory(title="Choose source folder")
        if path:
            self.add_sources([Path(path)])

    def add_sources(self, paths: Iterable[Path]) -> None:
        existing = {str(path.resolve()).casefold() for path in self.sources if path.exists()}
        changed = False
        for path in paths:
            if not path.exists():
                continue
            key = str(path.resolve()).casefold()
            if key in existing:
                continue
            self.sources.append(path)
            existing.add(key)
            changed = True
        if changed:
            self.refresh_source_list()

    def refresh_source_list(self) -> None:
        self.source_list.delete(*self.source_list.get_children())
        for index, path in enumerate(self.sources):
            kind = "Folder" if path.is_dir() else "File"
            name = path.name or str(path)
            self.source_list.insert("", tk.END, iid=str(index), text=name, values=(kind, str(path)))
        count = len(self.sources)
        self.status_var.set(f"{count} source item(s) selected.")

    def remove_selected_sources(self) -> None:
        selected = set()
        for item_id in self.source_list.selection():
            try:
                selected.add(int(item_id))
            except ValueError:
                continue
        if not selected:
            return
        self.sources = [path for index, path in enumerate(self.sources) if index not in selected]
        self.refresh_source_list()

    def clear_sources(self) -> None:
        self.sources.clear()
        self.refresh_source_list()

    def choose_destination(self) -> None:
        path = filedialog.askdirectory(title="Choose destination folder")
        if path:
            self.dest_var.set(path)

    def start(self) -> None:
        sources = list(self.sources)
        destination = Path(self.dest_var.get().strip())
        if not sources:
            messagebox.showerror("Source missing", "Add one or more source files or folders.")
            return
        for source in sources:
            if not source.exists():
                messagebox.showerror("Source missing", f"Source no longer exists:\n{source}")
                return
        if not destination.exists() or not destination.is_dir():
            messagebox.showerror("Destination missing", "Choose an existing destination folder.")
            return
        destination_resolved = destination.resolve()
        for source in sources:
            source_resolved = source.resolve()
            planned_target = (destination / source.name).resolve()
            if planned_target == source_resolved or path_contains(source_resolved, destination_resolved):
                messagebox.showerror(
                    "Invalid destination",
                    "Choose a destination outside every source. For example, copy from D: to E:, not into the same folder.",
                )
                return
        try:
            retries = int(self.retry_var.get())
        except (TypeError, ValueError):
            messagebox.showerror("Invalid retries", "Retries must be a number.")
            return
        if retries < 0:
            messagebox.showerror("Invalid retries", "Retries must be zero or greater.")
            return

        self.cancel_event.clear()
        self.log_text.delete("1.0", tk.END)
        self.total_progress["value"] = 0
        self.file_progress["value"] = 0
        self.start_button.configure(state=tk.DISABLED)
        self.cancel_button.configure(state=tk.NORMAL)
        self.status_var.set("Working...")

        self.worker = threading.Thread(
            target=self._run_job,
            args=(sources, destination, self.operation_var.get(), self.overwrite_var.get(), retries),
            daemon=True,
        )
        self.worker.start()

    def cancel(self) -> None:
        self.cancel_event.set()
        self.status_var.set("Cancelling after current read...")

    def _run_job(self, sources: list[Path], destination: Path, operation: str, overwrite: bool, retries: int) -> None:
        try:
            total_files = count_job_files(sources)
            if total_files == 0:
                self.messages.put(("done", "No files found."))
                return
            self.messages.put(("log", f"Found {total_files} file(s)."))
            map_root = destination / "_winddrescue_maps"
            completed_files = 0
            folder_sources: set[Path] = {source for source in sources if source.is_dir()}

            for job_file in iter_job_files(sources):
                if self.cancel_event.is_set():
                    raise Cancelled()
                source_file = job_file.source_file
                relative = job_file.relative
                dest_file = destination / relative
                map_file = safe_map_path(map_root, relative)
                dest_file.parent.mkdir(parents=True, exist_ok=True)
                map_file.parent.mkdir(parents=True, exist_ok=True)

                if dest_file.exists() and not overwrite and not map_file.exists():
                    self.messages.put(("log", f"Skipped existing file: {dest_file}"))
                    completed_files += 1
                    self.messages.put(("total", completed_files / total_files * 100.0))
                    continue

                self.messages.put(("log", f"Copying {source_file} -> {dest_file}"))
                result = self._copy_one(source_file, dest_file, map_file, relative, overwrite, retries)
                if result:
                    copy_metadata(source_file, dest_file)
                    self.messages.put(("log", f"Finished cleanly: {relative}"))
                    if operation == "move":
                        self._delete_one_source(source_file)
                else:
                    self.messages.put(("log", f"Finished with unreadable ranges kept as zero bytes: {relative}"))
                completed_files += 1
                self.messages.put(("total", completed_files / total_files * 100.0))

            if operation == "move":
                self.messages.put(("log", "Move selected: removing empty source folders."))
                for folder in sorted(folder_sources, key=lambda item: len(item.parts), reverse=True):
                    remove_empty_dirs(folder, lambda text: self.messages.put(("log", text)))

            self.messages.put(("done", "Completed."))
        except Cancelled:
            self.messages.put(("done", "Cancelled. Progress maps were kept for resume."))
        except Exception as exc:
            self.messages.put(("error", str(exc)))

    def _copy_one(
        self,
        source_file: Path,
        dest_file: Path,
        map_file: Path,
        relative: Path,
        overwrite: bool,
        retries: int,
    ) -> bool:
        size = determine_source_size(str(source_file), None)

        def progress_callback(file_label: str, percent: float, text: str) -> None:
            self.messages.put(("file", percent))
            self.messages.put(("status", text))

        copier = UiRescueCopier(
            source_path=str(source_file),
            dest_path=str(dest_file),
            map_path=str(map_file),
            size=size,
            block_size=DEFAULT_BLOCK_SIZE,
            sector_size=DEFAULT_SECTOR_SIZE,
            retries=retries,
            force=overwrite,
            no_trim=False,
            no_scrape=False,
            reopen_on_error=True,
            bad_ranges=[],
            file_label=str(relative),
            progress_callback=progress_callback,
            cancel_event=self.cancel_event,
        )
        copier.run()
        stats = copier.map.stats()
        return clean_copy_verified(stats, dest_file, size)

    def _delete_one_source(self, source_file: Path) -> None:
        try:
            delete_source_file(source_file)
            self.messages.put(("log", f"Deleted source file after verified copy: {source_file}"))
        except OSError as exc:
            self.messages.put(("log", f"Could not delete source file {source_file}: {exc}"))

    def _poll_messages(self) -> None:
        try:
            while True:
                kind, payload = self.messages.get_nowait()
                if kind == "log":
                    self._log(str(payload))
                elif kind == "status":
                    self.status_var.set(str(payload))
                elif kind == "file":
                    self.file_progress["value"] = float(payload)
                elif kind == "total":
                    self.total_progress["value"] = float(payload)
                elif kind == "done":
                    self._log(str(payload))
                    self.status_var.set(str(payload))
                    self.start_button.configure(state=tk.NORMAL)
                    self.cancel_button.configure(state=tk.DISABLED)
                elif kind == "error":
                    message = str(payload)
                    self._log("Error: " + message)
                    self.status_var.set("Error.")
                    self.start_button.configure(state=tk.NORMAL)
                    self.cancel_button.configure(state=tk.DISABLED)
                    messagebox.showerror("winddrescue", message)
        except queue.Empty:
            pass
        self.after(100, self._poll_messages)

    def _log(self, text: str) -> None:
        self.log_text.insert(tk.END, text + "\n")
        self.log_text.see(tk.END)


def main() -> int:
    app = RescueUi()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
