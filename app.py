"""
Unified Application Entry Point for 8MB Video Compressor.
Handles CLI compression, Web Studio, and Windows Context Menu setup.
"""

import os
import sys

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

# Ensure root workspace is in sys.path
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from cli import main as cli_main
from web.server import launch_web_server
from ui import (BOLD, CLEAR_SCREEN, GREY, RED, RESET, WHITE, YELLOW,
                enable_ansi, print_logo)


MENU_OPTIONS = (
    ("1", "Compress a video", "CMD: drag & drop or path"),
    ("2", "Launch Lada Web Studio", "browser UI (default)"),
    ("3", "Install right-click menu", "+ 'Open With' support"),
    ("4", "Remove right-click menu", "undo option 3"),
    ("5", "Exit", ""),
)


def print_menu():
    print(CLEAR_SCREEN, end="")
    print_logo(("Offline Discord &", "Web Video Studio"))

    width = 62
    title = "MAIN MENU"
    empty = f"  {GREY}│{' ' * width}│"
    print(f"  {GREY}┌─[ {YELLOW}{title}{GREY} ]{'─' * (width - len(title) - 5)}┐")
    print(empty)
    for key, label, hint in MENU_OPTIONS:
        print(f"  {GREY}│  {YELLOW}{BOLD}[{key}]{RESET}  {WHITE}{label:<28}{GREY}{hint:<27}│")
    print(empty)
    print(f"  {GREY}└{'─' * width}┘{RESET}")


def interactive_root_menu():
    enable_ansi()
    print_menu()

    print(f"\n  {GREY}┌──({YELLOW}lada{GREY}@{WHITE}8mb{GREY})")
    choice = input(f"  {GREY}└─{YELLOW}» {WHITE}Select option (1-5) [Default: 2]: {RESET}").strip()
    if not choice:
        choice = "2"

    if choice == "1":
        path = input(f"\n  {YELLOW}» {WHITE}Enter or Drag & Drop video file here: {RESET}").strip().strip('"').strip("'")
        if path:
            from cli import run_interactive_flow
            print(CLEAR_SCREEN, end="")  # so the logo does not show twice
            run_interactive_flow(path)
    elif choice == "2":
        print(f"\n  {YELLOW}[+] {WHITE}Starting Lada Web Studio on {YELLOW}http://localhost:8008{WHITE}...{RESET}")
        launch_web_server(port=8008, open_browser=True)
    elif choice == "3":
        from context_menu import install_context_menu
        install_context_menu()
        input(f"\n  {GREY}Press Enter to return...{RESET}")
        interactive_root_menu()
    elif choice == "4":
        from context_menu import remove_context_menu
        remove_context_menu()
        input(f"\n  {GREY}Press Enter to return...{RESET}")
        interactive_root_menu()
    elif choice == "5":
        sys.exit(0)
    else:
        print(f"  {RED}[!] Invalid selection.{RESET}")


def main():
    if len(sys.argv) == 1:
        interactive_root_menu()
    elif sys.argv[1] in ("--web", "-w"):
        port = 8008
        if len(sys.argv) > 2 and sys.argv[2].isdigit():
            port = int(sys.argv[2])
        launch_web_server(port=port, open_browser=True)
    elif sys.argv[1] in ("--install-context", "-i"):
        from context_menu import install_context_menu
        install_context_menu()
    elif sys.argv[1] in ("--uninstall-context", "-u"):
        from context_menu import remove_context_menu
        remove_context_menu()
    else:
        cli_main()


if __name__ == "__main__":
    main()
