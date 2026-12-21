"""
Shared console styling for the main menu (app.py) and the CLI (cli.py).
"""

import os

RESET, BOLD = "\033[0m", "\033[1m"
GREY, WHITE = "\033[90m", "\033[97m"
YELLOW = "\033[93m"
RED = "\033[91m"  # errors only
CLEAR_SCREEN = "\033[2J\033[H"
PANEL_WIDTH = 66

LOGO = (
    "██╗      █████╗ ██████╗  █████╗ ",
    "██║     ██╔══██╗██╔══██╗██╔══██╗",
    "██║     ███████║██║  ██║███████║",
    "██║     ██╔══██║██║  ██║██╔══██║",
    "███████╗██║  ██║██████╔╝██║  ██║",
    "╚══════╝╚═╝  ╚═╝╚═════╝ ╚═╝  ╚═╝",
)


def enable_ansi():
    """Turn on ANSI colour support in the classic Windows console."""
    if os.name != "nt":
        return
    import ctypes
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.GetStdHandle(-11)  # stdout
    mode = ctypes.c_ulong()
    if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
        kernel32.SetConsoleMode(handle, mode.value | 0x0004)


def field(label, value):
    """One 'label  value' line for print_panel."""
    return f"{GREY}{label:<17}{WHITE}{value}"


def print_panel(title, lines, color=GREY):
    """Titled block with a left edge only, so long file paths cannot break it."""
    fill = "─" * (PANEL_WIDTH - len(title) - 5)
    print(f"  {color}┌─[ {YELLOW}{title}{color} ]{fill}{RESET}")
    for line in lines:
        print(f"  {color}│  {RESET}{line}{RESET}")
    print(f"  {color}└{'─' * PANEL_WIDTH}{RESET}")


def print_logo(subtitle):
    """Print the LADA logo. `subtitle` is two short lines shown beside it."""
    enable_ansi()
    side_text = (
        "",
        f"{BOLD}{WHITE}8 M B   V I D E O",
        f"{BOLD}{YELLOW}C O M P R E S S O R",
        f"{GREY}─────────────────────",
        f"{GREY}{subtitle[0]}",
        f"{GREY}{subtitle[1]}",
    )
    print()
    for i, (art, text) in enumerate(zip(LOGO, side_text)):
        color = f"\033[38;2;255;{255 - i * 11};{255 - i * 51}m"  # white -> yellow
        print(f"  {color}{art}{RESET}    {text}{RESET}")
    print()
