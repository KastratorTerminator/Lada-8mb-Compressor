"""
Two-pass video compression engine utilizing FFmpeg.
Includes real-time stdout progress parsing, adaptive downscaling, and pass log cleanup.
"""

import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from typing import Callable, Optional

from .calculator import EncodingBudget, calculate_budget
from .probe import VideoInfo, probe_video


@dataclass
class CompressionResult:
    input_path: str
    output_path: str
    original_size_bytes: int
    compressed_size_bytes: int
    duration_seconds: float
    elapsed_time_seconds: float
    budget: Optional[EncodingBudget]  # None when skipped
    skipped: bool = False  # already under target: output_path is the original

    @property
    def original_mb(self) -> float:
        return self.original_size_bytes / (1024 * 1024)

    @property
    def compressed_mb(self) -> float:
        return self.compressed_size_bytes / (1024 * 1024)

    @property
    def savings_percent(self) -> float:
        if self.original_size_bytes <= 0:
            return 0.0
        diff = self.original_size_bytes - self.compressed_size_bytes
        return (diff / self.original_size_bytes) * 100.0


def get_ffmpeg_path() -> str:
    path = shutil.which("ffmpeg")
    if not path:
        potential = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages")
        if os.path.exists(potential):
            for root, _, files in os.walk(potential):
                if "ffmpeg.exe" in files:
                    return os.path.join(root, "ffmpeg.exe")
        raise FileNotFoundError("ffmpeg not found in system PATH.")
    return path


def parse_time_str(time_str: str) -> float:
    # Handles HH:MM:SS.micro or MM:SS or S
    parts = time_str.strip().split(":")
    if len(parts) == 3:
        return float(parts[0]) * 3600 + float(parts[1]) * 60 + float(parts[2])
    elif len(parts) == 2:
        return float(parts[0]) * 60 + float(parts[1])
    return float(parts[0])


def fits_target(
    info: VideoInfo,
    target_mb: float,
    start_time: Optional[float] = None,
    end_time: Optional[float] = None,
    mute_audio: bool = False,
    force_resolution: Optional[str] = None
) -> bool:
    """True when the file is already small enough and no trim, mute or resize was asked for."""
    # The web UI sends the duration rounded to 2 decimals, which is not a trim
    tolerance = 0.05
    trimmed = (start_time or 0.0) > tolerance or (
        end_time is not None and 0 < end_time < info.duration_seconds - tolerance)
    muted = mute_audio and info.has_audio
    resized = (force_resolution or "auto").lower() not in ("auto", "original")
    fits = info.file_size_bytes <= target_mb * 1024 * 1024
    return fits and not (trimmed or muted or resized)


def compress_video(
    input_path: str,
    output_path: Optional[str] = None,
    target_mb: float = 8.0,
    start_time: Optional[float] = None,
    end_time: Optional[float] = None,
    mute_audio: bool = False,
    force_resolution: Optional[str] = None,
    preset: str = "fast",
    progress_callback: Optional[Callable[[int, int, float, str, str], None]] = None
) -> CompressionResult:
    """
    Compresses input video to target_mb using a strict 2-pass libx264 process.
    progress_callback signature:
        callback(current_pass, total_passes, percent, speed, eta_str)
    """
    ffmpeg_bin = get_ffmpeg_path()
    info = probe_video(input_path)

    if fits_target(info, target_mb, start_time, end_time, mute_audio, force_resolution):
        return CompressionResult(
            input_path=input_path,
            output_path=os.path.abspath(input_path),
            original_size_bytes=info.file_size_bytes,
            compressed_size_bytes=info.file_size_bytes,
            duration_seconds=info.duration_seconds,
            elapsed_time_seconds=0.0,
            budget=None,
            skipped=True
        )

    # Calculate effective duration with trim
    effective_start = max(0.0, start_time if start_time is not None else 0.0)
    effective_end = min(info.duration_seconds, end_time if end_time is not None else info.duration_seconds)
    if effective_end <= effective_start:
        effective_end = info.duration_seconds

    duration = effective_end - effective_start
    if duration <= 0:
        duration = info.duration_seconds

    # Calculate budget
    budget = calculate_budget(
        duration_seconds=duration,
        original_width=info.width,
        original_height=info.height,
        target_mb=target_mb,
        has_audio=info.has_audio,
        mute_audio=mute_audio,
        force_resolution=force_resolution
    )

    # Determine default output path if not specified
    if not output_path:
        from .config import get_default_output_path
        output_path = get_default_output_path(input_path, target_mb)

    output_path = os.path.abspath(output_path)
    output_dir = os.path.dirname(output_path)
    if output_dir and not os.path.exists(output_dir):
        os.makedirs(output_dir, exist_ok=True)

    # Prepare temporary directory for pass logs
    temp_dir = tempfile.mkdtemp(prefix="8mb_pass_")
    pass_logfile = os.path.join(temp_dir, "passlog")

    start_wall_clock = time.time()

    # Video filters (scaling)
    vf_filters = []
    if budget.scaled or (budget.target_width != info.width or budget.target_height != info.height):
        # scale=w:h, ensuring divisibility by 2
        vf_filters.append(f"scale={budget.target_width}:{budget.target_height}:flags=lanczos")
    vf_filters.append("format=yuv420p")
    vf_arg = ["-vf", ",".join(vf_filters)]

    # Trim arguments
    trim_args = []
    if effective_start > 0:
        trim_args.extend(["-ss", str(round(effective_start, 3))])
    if effective_end < info.duration_seconds:
        trim_args.extend(["-to", str(round(effective_end, 3))])

    try:
        # ==========================================
        # PASS 1: Analysis Pass (Video Only)
        # ==========================================
        cmd_pass1 = [
            ffmpeg_bin,
            "-y",
            *trim_args,
            "-i", input_path,
            *vf_arg,
            "-c:v", "libx264",
            "-b:v", f"{budget.video_bitrate_kbps}k",
            "-pass", "1",
            "-passlogfile", pass_logfile,
            "-preset", preset,
            "-an",
            "-f", "null",
            "-progress", "pipe:1",
            "NUL"
        ]

        _run_ffmpeg_with_progress(
            cmd=cmd_pass1,
            pass_num=1,
            total_passes=2,
            duration=duration,
            callback=progress_callback
        )

        # ==========================================
        # PASS 2: Final Encoding Pass (Video + Audio)
        # ==========================================
        audio_args = []
        if budget.audio_bitrate_kbps > 0 and not mute_audio and info.has_audio:
            audio_args = ["-c:a", "aac", "-b:a", f"{budget.audio_bitrate_kbps}k"]
        else:
            audio_args = ["-an"]

        cmd_pass2 = [
            ffmpeg_bin,
            "-y",
            *trim_args,
            "-i", input_path,
            *vf_arg,
            "-c:v", "libx264",
            "-b:v", f"{budget.video_bitrate_kbps}k",
            "-pass", "2",
            "-passlogfile", pass_logfile,
            "-preset", preset,
            *audio_args,
            "-movflags", "+faststart",
            "-progress", "pipe:1",
            output_path
        ]

        _run_ffmpeg_with_progress(
            cmd=cmd_pass2,
            pass_num=2,
            total_passes=2,
            duration=duration,
            callback=progress_callback
        )

    finally:
        # Clean up pass log files
        shutil.rmtree(temp_dir, ignore_errors=True)

    elapsed = time.time() - start_wall_clock
    compressed_bytes = os.path.getsize(output_path) if os.path.exists(output_path) else 0

    return CompressionResult(
        input_path=input_path,
        output_path=output_path,
        original_size_bytes=info.file_size_bytes,
        compressed_size_bytes=compressed_bytes,
        duration_seconds=duration,
        elapsed_time_seconds=elapsed,
        budget=budget
    )


def _run_ffmpeg_with_progress(
    cmd: list,
    pass_num: int,
    total_passes: int,
    duration: float,
    callback: Optional[Callable[[int, int, float, str, str], None]]
) -> None:
    import threading

    full_cmd = list(cmd)
    # Ensure -nostats and -loglevel error so stderr is minimal and clean
    if "-loglevel" not in full_cmd:
        full_cmd.insert(1, "-loglevel")
        full_cmd.insert(2, "error")

    process = subprocess.Popen(
        full_cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        universal_newlines=True
    )

    stderr_output = []

    def drain_stderr():
        try:
            for l in process.stderr:
                stderr_output.append(l)
        except Exception:
            pass

    t_err = threading.Thread(target=drain_stderr, daemon=True)
    t_err.start()

    out_time_sec = 0.0
    speed_str = "1.0x"

    while True:
        line = process.stdout.readline()
        if not line and process.poll() is not None:
            break
        if not line:
            continue

        line = line.strip()
        if "=" in line:
            parts = line.split("=", 1)
            key = parts[0].strip()
            val = parts[1].strip()

            if key == "out_time_ms":
                try:
                    out_time_sec = float(val) / 1_000_000.0
                except ValueError:
                    pass
            elif key == "out_time" and out_time_sec == 0.0:
                try:
                    out_time_sec = parse_time_str(val)
                except Exception:
                    pass
            elif key == "speed":
                speed_str = val
            elif key == "progress" and callback:
                percent = min(100.0, max(0.0, (out_time_sec / duration) * 100.0))
                # Calculate ETA
                speed_match = re.search(r"([\d\.]+)x", speed_str)
                eta_str = "--:--"
                if speed_match:
                    try:
                        speed_val = float(speed_match.group(1))
                        if speed_val > 0.05:
                            remaining_video_sec = max(0.0, duration - out_time_sec)
                            remaining_real_sec = remaining_video_sec / speed_val
                            eta_mins = int(remaining_real_sec // 60)
                            eta_secs = int(remaining_real_sec % 60)
                            eta_str = f"{eta_mins:02d}:{eta_secs:02d}"
                    except Exception:
                        pass
                callback(pass_num, total_passes, percent, speed_str, eta_str)

    process.wait()
    t_err.join(timeout=1.0)
    if process.returncode != 0:
        err_msg = "".join(stderr_output).strip()
        raise RuntimeError(f"FFmpeg failed with code {process.returncode}:\n{err_msg}")
    if callback:
        callback(pass_num, total_passes, 100.0, speed_str, "00:00")

