#!/usr/bin/env python3
from __future__ import annotations

import subprocess
import sys
import threading
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "winddrescue.py"
sys.path.insert(0, str(ROOT))

from winddrescue_ui import (
    UiRescueCopier,
    clean_copy_verified,
    delete_source_file,
    iter_job_files,
    list_pickable_children,
    parse_drop_paths,
)


def run_tool(*args: str) -> int:
    completed = subprocess.run(
        [sys.executable, str(TOOL), *args],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if completed.returncode not in (0, 2):
        print(completed.stdout)
        print(completed.stderr, file=sys.stderr)
        raise AssertionError(f"winddrescue exited with {completed.returncode}")
    return completed.returncode


def main() -> int:
    src = ROOT / "_selftest_source.bin"
    dst = ROOT / "_selftest_rescued.bin"
    mapfile = ROOT / "_selftest_rescued.map"
    ui_src = ROOT / "_selftest_ui_source.bin"
    ui_dst = ROOT / "_selftest_ui_dest.bin"
    ui_map = ROOT / "_selftest_ui_dest.map"
    multi_file = ROOT / "_selftest_multi_file.bin"
    multi_folder = ROOT / "_selftest_multi_folder"
    cleanup = [
        src,
        dst,
        mapfile,
        Path(str(mapfile) + ".bak"),
        ui_src,
        ui_dst,
        ui_map,
        Path(str(ui_map) + ".bak"),
        multi_file,
    ]
    try:
        data = bytes([i % 251 for i in range(512 * 1024)])
        src.write_bytes(data)

        code = run_tool(
            "--block-size",
            "64K",
            "--sector-size",
            "4K",
            "--retries",
            "0",
            "--simulate-bad-ranges",
            "0x10000:4K",
            "--force",
            str(src),
            str(dst),
            str(mapfile),
        )
        assert code == 2
        recovered = dst.read_bytes()
        bad_start = 0x10000
        bad_end = bad_start + 4096
        expected = data[:bad_start] + (b"\0" * 4096) + data[bad_end:]
        assert recovered == expected

        code = run_tool(
            "--block-size",
            "64K",
            "--sector-size",
            "4K",
            "--retries",
            "1",
            str(src),
            str(dst),
            str(mapfile),
        )
        assert code == 0
        assert dst.read_bytes() == data

        ui_src.write_bytes(b"move me safely")
        copier = UiRescueCopier(
            source_path=str(ui_src),
            dest_path=str(ui_dst),
            map_path=str(ui_map),
            size=ui_src.stat().st_size,
            block_size=64 * 1024,
            sector_size=4096,
            retries=1,
            force=True,
            no_trim=False,
            no_scrape=False,
            reopen_on_error=True,
            bad_ranges=[],
            file_label=ui_src.name,
            progress_callback=lambda file_label, percent, text: None,
            cancel_event=threading.Event(),
        )
        copier.run()
        assert clean_copy_verified(copier.map.stats(), ui_dst, ui_src.stat().st_size)
        ui_src.chmod(0o444)
        delete_source_file(ui_src)
        assert not ui_src.exists()
        assert ui_dst.read_bytes() == b"move me safely"

        multi_file.write_bytes(b"standalone")
        nested = multi_folder / "nested"
        nested.mkdir(parents=True, exist_ok=True)
        (nested / "inside.bin").write_bytes(b"inside")
        job_files = list(iter_job_files([multi_file, multi_folder]))
        rels = sorted(str(item.relative) for item in job_files)
        assert rels == ["_selftest_multi_file.bin", "_selftest_multi_folder\\nested\\inside.bin"]
        children = list_pickable_children(ROOT)
        assert multi_file in children
        assert multi_folder in children
        dropped = parse_drop_paths(r"{C:\A Folder\file one.mp4} C:\Temp\two.mp4")
        assert dropped == [Path(r"C:\A Folder\file one.mp4"), Path(r"C:\Temp\two.mp4")]
    finally:
        for path in cleanup:
            try:
                path.chmod(0o666)
                path.unlink()
            except FileNotFoundError:
                pass
            except OSError:
                pass
        if multi_folder.exists():
            for child in sorted(multi_folder.rglob("*"), key=lambda item: len(item.parts), reverse=True):
                if child.is_file():
                    child.unlink()
                elif child.is_dir():
                    child.rmdir()
            multi_folder.rmdir()

    print("selftest passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
