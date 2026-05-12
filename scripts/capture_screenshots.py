from __future__ import annotations

from pathlib import Path
import sys
import time as pytime

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageGrab

from winddrescue_ui import RescueUi

SCREENSHOTS = ROOT / "docs" / "screenshots"
SCREENSHOTS.mkdir(parents=True, exist_ok=True)

stale_picker = SCREENSHOTS / "picker-ui.png"
if stale_picker.exists():
    stale_picker.unlink()


def capture_widget(widget, target: Path) -> None:
    widget.update_idletasks()
    widget.update()
    x = widget.winfo_rootx()
    y = widget.winfo_rooty()
    width = widget.winfo_width()
    height = widget.winfo_height()
    image = ImageGrab.grab(bbox=(x, y, x + width, y + height))
    image.save(target)


def main() -> int:
    demo_root = ROOT / "docs" / "_capture_demo"
    if demo_root.exists():
        for child in sorted(demo_root.rglob("*"), key=lambda item: len(item.parts), reverse=True):
            if child.is_file():
                child.unlink()
            elif child.is_dir():
                child.rmdir()
    demo_root.mkdir(parents=True, exist_ok=True)
    try:
        sample_dir = demo_root / "DamagedVideos"
        sample_dir.mkdir()
        (sample_dir / "wedding-part1.mp4").write_bytes(b"demo")
        (sample_dir / "family-trip.mkv").write_bytes(b"demo")
        (sample_dir / "camera-audio").mkdir()

        app = RescueUi()
        app.geometry("1180x760+60+60")
        app.add_sources(
            [
                sample_dir / "wedding-part1.mp4",
                sample_dir / "family-trip.mkv",
                sample_dir / "camera-audio",
            ]
        )
        app.dest_var.set(r"E:\RecoveredMedia")
        app.update()
        app.source_list.item("0", values=("File", r"D:\DamagedVideos\wedding-part1.mp4"))
        app.source_list.item("1", values=("File", r"D:\DamagedVideos\family-trip.mkv"))
        app.source_list.item("2", values=("Folder", r"D:\DamagedVideos\camera-audio"))
        pytime.sleep(0.2)
        capture_widget(app, SCREENSHOTS / "main-ui.png")

        main_image = Image.open(SCREENSHOTS / "main-ui.png")
        cropped = main_image.crop((24, 40, 1120, 360))
        cropped.save(SCREENSHOTS / "sources-ui.png")
        app.destroy()
    finally:
        if demo_root.exists():
            for child in sorted(demo_root.rglob("*"), key=lambda item: len(item.parts), reverse=True):
                if child.is_file():
                    child.unlink()
                elif child.is_dir():
                    child.rmdir()
            demo_root.rmdir()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
