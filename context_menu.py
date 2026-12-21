"""
Windows Context Menu and 'Open With' Installer/Uninstaller.
Registers 8MBCompressor in HKCU without requiring administrator rights.
"""

import os
import sys
import winreg

VIDEO_EXTENSIONS = [".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".wmv", ".m4v"]


def get_target_exe() -> str:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    exe_path = os.path.join(base_dir, "8MBCompressor.exe")
    if os.path.exists(exe_path):
        return exe_path
    # Fallback to python app.py if exe not present
    return f'"{sys.executable}" "{os.path.join(base_dir, "app.py")}"'


def set_reg_value(root, subkey, name, value, reg_type=winreg.REG_SZ):
    try:
        with winreg.CreateKey(root, subkey) as key:
            winreg.SetValueEx(key, name, 0, reg_type, value)
    except Exception as e:
        print(f"    [!] Failed to set {subkey}\\{name}: {e}")


def delete_reg_key(root, subkey):
    try:
        # Recursively delete subkeys first
        with winreg.OpenKey(root, subkey, 0, winreg.KEY_ALL_ACCESS) as key:
            info = winreg.QueryInfoKey(key)
            subkeys = []
            for i in range(info[0]):
                subkeys.append(winreg.EnumKey(key, i))
            for s in subkeys:
                delete_reg_key(root, f"{subkey}\\{s}")
        winreg.DeleteKey(root, subkey)
    except FileNotFoundError:
        pass
    except Exception as e:
        pass


def install_context_menu():
    target = get_target_exe()
    if target.endswith(".exe"):
        command_str = f'"{target}" "%1"'
    else:
        command_str = f'{target} "%1"'

    print("\n  [+] Registering '8MB Video Compressor' in Windows Explorer...")

    # 1. Register Application for 'Open With' dialog
    app_key = r"Software\Classes\Applications\8MBCompressor.exe"
    set_reg_value(winreg.HKEY_CURRENT_USER, app_key, "FriendlyAppName", "8MB Video Compressor")
    set_reg_value(winreg.HKEY_CURRENT_USER, f"{app_key}\\shell\\open", "FriendlyAppName", "Compress with 8MB Compressor")
    set_reg_value(winreg.HKEY_CURRENT_USER, f"{app_key}\\shell\\open\\command", "", command_str)

    # Register Supported Types
    for ext in VIDEO_EXTENSIONS:
        set_reg_value(winreg.HKEY_CURRENT_USER, f"{app_key}\\SupportedTypes", ext, "")

    # 2. Register under SystemFileAssociations\video
    # Primary right-click menu item: "Compress to 8MB (Discord)"
    video_shell = r"Software\Classes\SystemFileAssociations\video\shell\8MBCompressor"
    set_reg_value(winreg.HKEY_CURRENT_USER, video_shell, "", "Compress to 8MB (Discord)")
    set_reg_value(winreg.HKEY_CURRENT_USER, video_shell, "Icon", "shell32.dll,40")
    set_reg_value(winreg.HKEY_CURRENT_USER, f"{video_shell}\\command", "", command_str)

    # Also register in OpenWithList for video
    set_reg_value(winreg.HKEY_CURRENT_USER, r"Software\Classes\SystemFileAssociations\video\OpenWithList\8MBCompressor.exe", "", "")

    # 3. Add to Explorer FileExts OpenWithList for all video extensions
    for ext in VIDEO_EXTENSIONS:
        ext_open_with = f"Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\FileExts\\{ext}\\OpenWithList"
        try:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, ext_open_with) as key:
                # Find available slot (a, b, c...)
                info = winreg.QueryInfoKey(key)
                mru = ""
                try:
                    mru, _ = winreg.QueryValueEx(key, "MRUList")
                except FileNotFoundError:
                    mru = ""

                # Check if already present
                already_has = False
                for i in range(info[1]):
                    name, val, _ = winreg.EnumValue(key, i)
                    if val == "8MBCompressor.exe":
                        already_has = True
                        break

                if not already_has:
                    # Choose a letter not in mru
                    letters = "abcdefghijklmnopqrstuvwxyz"
                    chosen = next((ch for ch in letters if ch not in mru), "z")
                    winreg.SetValueEx(key, chosen, 0, winreg.REG_SZ, "8MBCompressor.exe")
                    winreg.SetValueEx(key, "MRUList", 0, winreg.REG_SZ, chosen + mru)
        except Exception:
            pass

    # Notify Windows Shell of association change
    try:
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, 0, 0) # SHCNE_ASSOCCHANGED
    except Exception:
        pass

    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

    print("  [OK] Successfully installed context menu & 'Open With' association!")
    print("    - Right-click ANY video file -> click 'Compress to 8MB (Discord)'")
    print("    - Or Right-click ANY video file -> 'Open with' -> '8MB Video Compressor'\n")


def remove_context_menu():
    print("\n  [-] Removing '8MB Video Compressor' from Windows Explorer...")

    delete_reg_key(winreg.HKEY_CURRENT_USER, r"Software\Classes\Applications\8MBCompressor.exe")
    delete_reg_key(winreg.HKEY_CURRENT_USER, r"Software\Classes\SystemFileAssociations\video\shell\8MBCompressor")
    delete_reg_key(winreg.HKEY_CURRENT_USER, r"Software\Classes\SystemFileAssociations\video\OpenWithList\8MBCompressor.exe")

    # Clean up FileExts
    for ext in VIDEO_EXTENSIONS:
        ext_open_with = f"Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\FileExts\\{ext}\\OpenWithList"
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, ext_open_with, 0, winreg.KEY_ALL_ACCESS) as key:
                info = winreg.QueryInfoKey(key)
                to_delete = []
                for i in range(info[1]):
                    name, val, _ = winreg.EnumValue(key, i)
                    if val == "8MBCompressor.exe":
                        to_delete.append(name)
                for name in to_delete:
                    winreg.DeleteValue(key, name)
        except Exception:
            pass

    try:
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, 0, 0)
    except Exception:
        pass

    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

    print("  [OK] Successfully removed context menu & 'Open With' entries.\n")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--remove":
        remove_context_menu()
    else:
        install_context_menu()
