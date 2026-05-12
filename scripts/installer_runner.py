from __future__ import annotations

from pathlib import Path
import os
import shutil
import subprocess
import sys
import tkinter as tk
from tkinter import messagebox
import winreg

from winddrescue_metadata import APP_DESCRIPTION, APP_DISPLAY_NAME, APP_PUBLISHER, APP_VERSION


def resource_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parents[1]


def create_shortcuts(appdir: Path) -> None:
    target = appdir / "winddrescue-ui.exe"
    command = (
        "$app='{0}';"
        "$target=Join-Path $app 'winddrescue-ui.exe';"
        "$ws=New-Object -ComObject WScript.Shell;"
        "$desktop=[Environment]::GetFolderPath('Desktop');"
        "$desktopShortcut=$ws.CreateShortcut((Join-Path $desktop 'winddrescue.lnk'));"
        "$desktopShortcut.TargetPath=$target;"
        "$desktopShortcut.WorkingDirectory=$app;"
        "$desktopShortcut.Description='winddrescue';"
        "$desktopShortcut.Save();"
        "$start=[Environment]::GetFolderPath('StartMenu');"
        "$startShortcut=$ws.CreateShortcut((Join-Path $start 'Programs\\winddrescue.lnk'));"
        "$startShortcut.TargetPath=$target;"
        "$startShortcut.WorkingDirectory=$app;"
        "$startShortcut.Description='winddrescue';"
        "$startShortcut.Save()"
    ).format(str(appdir))
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
        check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def write_uninstall_bat(appdir: Path) -> Path:
    uninstall = appdir / "uninstall.bat"
    uninstall.write_text(
        "@echo off\n"
        "del \"%USERPROFILE%\\Desktop\\winddrescue.lnk\" 2>nul\n"
        "del \"%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\winddrescue.lnk\" 2>nul\n"
        "reg delete \"HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\winddrescue\" /f >nul 2>&1\n"
        "cd /d \"%TEMP%\"\n"
        "rmdir /S /Q \"%LOCALAPPDATA%\\Programs\\winddrescue\"\n",
        encoding="utf-8",
    )
    return uninstall


def write_uninstall_registry(appdir: Path, uninstall_bat: Path) -> None:
    key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall\winddrescue")
    values = {
        "DisplayName": APP_DISPLAY_NAME,
        "DisplayVersion": APP_VERSION,
        "Publisher": APP_PUBLISHER,
        "InstallLocation": str(appdir),
        "DisplayIcon": str(appdir / "winddrescue-ui.exe"),
        "UninstallString": str(uninstall_bat),
    }
    for name, value in values.items():
        winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
    winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
    winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)
    winreg.CloseKey(key)


def install() -> Path:
    root = resource_root()
    appdir = Path(os.environ["LOCALAPPDATA"]) / "Programs" / APP_DISPLAY_NAME
    appdir.mkdir(parents=True, exist_ok=True)

    for name in ["winddrescue-ui.exe", "winddrescue.exe", "README.md", "LICENSE", "CHANGELOG.md"]:
        source = root / name
        if source.exists():
            shutil.copy2(source, appdir / name)

    uninstall_bat = write_uninstall_bat(appdir)
    write_uninstall_registry(appdir, uninstall_bat)
    create_shortcuts(appdir)
    return appdir


def main() -> int:
    try:
        appdir = install()
    except Exception as exc:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("winddrescue installer", f"Installation failed.\n\n{exc}")
        root.destroy()
        return 1

    root = tk.Tk()
    root.withdraw()
    messagebox.showinfo(
        "winddrescue installer",
        f"winddrescue {APP_VERSION} installed successfully.\n\nInstalled to:\n{appdir}",
    )
    root.destroy()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
