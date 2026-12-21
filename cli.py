"""
Command-Line Interface for 8MB Video Compressor.
Supports non-interactive CLI arguments, interactive menu, and 5-second countdown for 'Open With'.
"""

import argparse
import msvcrt
import os
import sys
import time
from typing import Optional

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

from core.calculator import calculate_budget
from core.config import get_default_output_dir
from core.compressor import CompressionResult, compress_video, fits_target
from core.probe import VideoInfo, probe_video
from ui import (BOLD, GREY, RED, RESET, WHITE, YELLOW, field, print_logo,
                print_panel)

PRESETS = (
    ("1", "8 MB", "Free Discord file upload limit"),
    ("2", "25 MB", "Discord Nitro Classic / Standard Web"),
    ("3", "50 MB", "Discord Nitro"),
    ("4", "100 MB", "Large upload / Custom limit"),
    ("5", "Custom", "Enter your own target in MB"),
    ("6", "Web Studio", "Open in Lada Web Studio"),
)


def print_banner():
    print_logo(("High-Efficiency Discord &", "Web Target Size Compressor"))


def render_progress_bar(pass_num: int, total_passes: int, percent: float, speed: str, eta: str):
    bar_length = 30
    filled = int(round(bar_length * (percent / 100.0)))
    bar = f"{YELLOW}{'█' * filled}{GREY}{'░' * (bar_length - filled)}{RESET}"
    label = f"Pass {pass_num}/{total_passes}"
    pct_color = YELLOW if percent >= 100 else WHITE
    sys.stdout.write(f"\r  {WHITE}[{label}]{RESET} {bar} {pct_color}{percent:5.1f}%"
                     f"{GREY} | Speed: {WHITE}{speed:5}{GREY} | ETA: {WHITE}{eta}{RESET}  ")
    sys.stdout.flush()


def format_bytes(num_bytes: int) -> str:
    mb = num_bytes / (1024 * 1024)
    if mb >= 1024:
        return f"{mb / 1024:.2f} GB"
    return f"{mb:.2f} MB"


def countdown_prompt(prompt_msg: str, default_choice: str, timeout_sec: int = 5) -> str:
    def prompt_text(seconds):
        return (f"  {YELLOW}» {WHITE}{prompt_msg} "
                f"{GREY}[Default: '{default_choice}' in {seconds}s]: {RESET}")

    print(f"\n{prompt_text(timeout_sec)}", end="", flush=True)
    start_time = time.time()
    user_input = []

    last_sec_left = timeout_sec

    while True:
        elapsed = time.time() - start_time
        sec_left = max(0, timeout_sec - int(elapsed))

        if sec_left != last_sec_left and not user_input:
            last_sec_left = sec_left
            sys.stdout.write(f"\r{prompt_text(sec_left)}")
            sys.stdout.flush()

        if elapsed >= timeout_sec and not user_input:
            print(f"{YELLOW}{default_choice} (Auto-selected){RESET}")
            return default_choice

        if msvcrt.kbhit():
            ch = msvcrt.getwch()
            if ch in ("\r", "\n"):
                res = "".join(user_input).strip()
                print()
                return res if res else default_choice
            elif ch == "\b":  # Backspace
                if user_input:
                    user_input.pop()
                    sys.stdout.write("\b \b")
                    sys.stdout.flush()
            elif ch == "\x03":  # Ctrl+C
                print(f"\n{YELLOW}Operation cancelled.{RESET}")
                sys.exit(0)
            else:
                user_input.append(ch)
                sys.stdout.write(ch)
                sys.stdout.flush()

        time.sleep(0.05)


def offer_actions(path: str):
    """After a finished or skipped job: open the folder, play the video, or exit."""
    print(f"\n  {YELLOW}[O]{WHITE} Open Output Folder   {YELLOW}[P]{WHITE} Play Video"
          f"   {YELLOW}[Enter]{WHITE} Exit{RESET}")
    action = input(f"  {YELLOW}» {WHITE}Select action (default: Exit): {RESET}").strip().lower()
    if action == "o":
        os.system(f'explorer /select,"{path}"')
    elif action == "p":
        os.startfile(path)


def run_interactive_flow(filepath: str, auto_confirm: bool = False):
    print_banner()

    if not os.path.exists(filepath):
        print(f"  {RED}[ERROR] File not found: {filepath}{RESET}")
        input(f"\n  {GREY}Press Enter to exit...{RESET}")
        return

    try:
        info = probe_video(filepath)
    except Exception as e:
        print(f"  {RED}[ERROR] Failed to inspect video: {e}{RESET}")
        input(f"\n  {GREY}Press Enter to exit...{RESET}")
        return

    print_panel("FILE DETAILS", [
        field("Name", info.filename),
        field("Path", info.filepath),
        field("Size", format_bytes(info.file_size_bytes)),
        field("Duration", f"{info.duration_str} ({info.duration_seconds:.1f}s)"),
        field("Resolution", f"{info.resolution_str} @ {info.fps:.2f} fps"),
        field("Audio", info.audio_codec or "None"),
    ])

    target_mb = 8.0
    resolution = "auto"
    mute = False

    if not auto_confirm:
        print()
        print_panel("TARGET PRESET", [
            f"{YELLOW}{BOLD}[{key}]{RESET}  {WHITE}{name:<12}{GREY}{note}"
            for key, name, note in PRESETS
        ])

        choice = countdown_prompt("Enter choice (1-6)", default_choice="1", timeout_sec=5)

        if choice == "1":
            target_mb = 8.0
        elif choice == "2":
            target_mb = 25.0
        elif choice == "3":
            target_mb = 50.0
        elif choice == "4":
            target_mb = 100.0
        elif choice == "5":
            custom_val = input(f"  {YELLOW}» {WHITE}Enter target size in MB (e.g. 15): {RESET}").strip()
            try:
                target_mb = float(custom_val)
            except ValueError:
                print(f"  {RED}[!] Invalid number. Defaulting to 8 MB.{RESET}")
                target_mb = 8.0
        elif choice == "6":
            from web.server import launch_web_server
            print(f"\n  {YELLOW}[+] {WHITE}Launching Lada Web Studio...{RESET}")
            launch_web_server(open_browser=True, default_file=filepath)
            return

    if fits_target(info, target_mb):
        print()
        print_panel("SKIPPED - ALREADY SMALL ENOUGH", [
            field("File", os.path.abspath(filepath)),
            field("Size", f"{format_bytes(info.file_size_bytes)} (target {target_mb} MB)"),
        ], color=YELLOW)
        offer_actions(os.path.abspath(filepath))
        return

    # Calculate budget preview
    budget = calculate_budget(
        duration_seconds=info.duration_seconds,
        original_width=info.width,
        original_height=info.height,
        target_mb=target_mb,
        has_audio=info.has_audio,
        mute_audio=mute,
        force_resolution=resolution
    )

    print()
    print_panel("ENCODING STRATEGY", [
        field("Target Size", f"{budget.target_mb} MB"),
        field("Output Res", f"{budget.target_width}x{budget.target_height} ({budget.scale_label})"),
        field("Video Bitrate", f"{budget.video_bitrate_kbps} kbps (2-Pass libx264)"),
        field("Audio Bitrate", f"{budget.audio_bitrate_kbps} kbps (AAC)"),
        field("Output Folder", get_default_output_dir()),
    ])
    print(f"  {YELLOW}[*] {WHITE}Compressing video... Please wait.{RESET}\n")

    def cb(pass_num, total_passes, pct, spd, eta):
        render_progress_bar(pass_num, total_passes, pct, spd, eta)

    try:
        result = compress_video(
            input_path=filepath,
            target_mb=target_mb,
            mute_audio=mute,
            force_resolution=resolution,
            progress_callback=cb
        )
        print("\n")
        print_panel("COMPRESSION FINISHED SUCCESSFULLY", [
            field("Output File", result.output_path),
            field("Original Size", f"{result.original_mb:.2f} MB"),
            field("Compressed Size", f"{YELLOW}{BOLD}{result.compressed_mb:.2f} MB{RESET}"
                                     f"{YELLOW} ({result.savings_percent:.1f}% reduced)"),
            field("Encoding Time", f"{result.elapsed_time_seconds:.1f}s"),
        ], color=YELLOW)

        # Notify via Windows sound
        try:
            import winsound
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except Exception:
            pass

        offer_actions(result.output_path)

    except Exception as e:
        print(f"\n\n  {RED}[ERROR] Compression failed: {e}{RESET}")
        input(f"\n  {GREY}Press Enter to exit...{RESET}")


def main():
    parser = argparse.ArgumentParser(
        description="Lada 8MB Compressor - Command Line & Interactive Tool"
    )
    parser.add_argument("input", nargs="?", help="Path to input video file")
    parser.add_argument("size", nargs="?", type=float, default=None, help="Target size in MB (default: 8.0)")
    parser.add_argument("-s", "--target-mb", type=float, default=None, help="Target size in MB")
    parser.add_argument("-o", "--output", help="Path for output video file")
    parser.add_argument("-r", "--resolution", default="auto", choices=["auto", "original", "1080p", "720p", "480p", "360p"], help="Output resolution")
    parser.add_argument("-m", "--mute", action="store_true", help="Remove/mute audio")
    parser.add_argument("--ss", type=float, help="Start time in seconds for trimming")
    parser.add_argument("--to", type=float, help="End time in seconds for trimming")
    parser.add_argument("-y", "--yes", action="store_true", help="Non-interactive auto-confirm mode")
    parser.add_argument("--web", action="store_true", help="Launch the local 8mb.com Web Studio interface")
    parser.add_argument("--port", type=int, default=8008, help="Web studio port (default: 8008)")

    args = parser.parse_args()

    if args.web:
        from web.server import launch_web_server
        print(f"Starting Lada Web Studio on http://localhost:{args.port}...")
        launch_web_server(port=args.port, open_browser=True, default_file=args.input)
        return

    # If no file provided, prompt user or ask to drag and drop
    if not args.input:
        print_banner()
        print(f"  {WHITE}Drag and drop a video file here, or enter the full path.")
        print(f"  {GREY}(Or type 'web' to launch the local web app){RESET}\n")
        user_in = input(f"  {YELLOW}» {WHITE}Video Path: {RESET}").strip().strip('"').strip("'")
        if not user_in:
            print(f"  {YELLOW}No file provided. Exiting.{RESET}")
            return
        if user_in.lower() == "web":
            from web.server import launch_web_server
            launch_web_server(port=args.port, open_browser=True)
            return
        args.input = user_in

    # Target MB priority: --target-mb > positional size > default 8.0
    effective_target_mb = 8.0
    if args.target_mb is not None:
        effective_target_mb = args.target_mb
    elif args.size is not None:
        effective_target_mb = args.size

    # If explicit CLI flags provided, run direct non-interactive compression
    if args.yes or args.target_mb is not None or args.size is not None or args.output is not None:
        print_banner()
        print_panel("JOB", [
            field("Compressing", os.path.basename(args.input)),
            field("Target Size", f"{effective_target_mb} MB"),
        ])

        def cb(pass_num, total_passes, pct, spd, eta):
            render_progress_bar(pass_num, total_passes, pct, spd, eta)

        res = compress_video(
            input_path=args.input,
            output_path=args.output,
            target_mb=effective_target_mb,
            start_time=args.ss,
            end_time=args.to,
            mute_audio=args.mute,
            force_resolution=args.resolution,
            progress_callback=cb
        )
        if res.skipped:
            print(f"  {YELLOW}{BOLD}[SKIP]{RESET} {WHITE}Already under {effective_target_mb} MB "
                  f"({res.original_mb:.2f} MB). Nothing written.{RESET}")
            return
        print(f"\n\n  {YELLOW}{BOLD}[OK] Compression Complete!{RESET}")
        print(f"  {GREY}Result: {WHITE}{res.output_path} "
              f"{YELLOW}({res.compressed_mb:.2f} MB, {res.savings_percent:.1f}% savings){RESET}")
        return

    # Otherwise, run interactive flow with 5-second countdown (perfect for Open With)
    run_interactive_flow(args.input, auto_confirm=False)


if __name__ == "__main__":
    main()
