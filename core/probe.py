"""
Video probing module using ffprobe to extract stream information.
"""

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from typing import Optional


@dataclass
class VideoInfo:
    filepath: str
    filename: str
    file_size_bytes: int
    duration_seconds: float
    width: int
    height: int
    fps: float
    video_codec: str
    video_bitrate: int
    has_audio: bool
    audio_codec: Optional[str] = None
    audio_bitrate: Optional[int] = None
    audio_channels: Optional[int] = None

    @property
    def file_size_mb(self) -> float:
        return self.file_size_bytes / (1024 * 1024)

    @property
    def resolution_str(self) -> str:
        return f"{self.width}x{self.height}"

    @property
    def duration_str(self) -> str:
        total_sec = int(self.duration_seconds)
        mins = total_sec // 60
        secs = total_sec % 60
        hours = mins // 60
        mins = mins % 60
        if hours > 0:
            return f"{hours:02d}:{mins:02d}:{secs:02d}"
        return f"{mins:02d}:{secs:02d}"


def get_ffprobe_path() -> str:
    path = shutil.which("ffprobe")
    if not path:
        # Check standard winget/gyan location if not in PATH
        potential = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages")
        if os.path.exists(potential):
            for root, _, files in os.walk(potential):
                if "ffprobe.exe" in files:
                    return os.path.join(root, "ffprobe.exe")
        raise FileNotFoundError("ffprobe not found in system PATH or standard directories.")
    return path


def probe_video(filepath: str) -> VideoInfo:
    if not os.path.isfile(filepath):
        raise FileNotFoundError(f"Input file not found: {filepath}")

    ffprobe = get_ffprobe_path()
    cmd = [
        ffprobe,
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        filepath
    ]

    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True
        )
    except subprocess.CalledProcessError as e:
        err_msg = e.stderr.decode("utf-8", errors="replace") if e.stderr else str(e)
        raise RuntimeError(f"ffprobe failed: {err_msg}") from e

    stdout_str = result.stdout.decode("utf-8", errors="replace")
    try:
        data = json.loads(stdout_str)
    except json.JSONDecodeError as e:
        raise ValueError(f"Failed to parse ffprobe JSON output: {e}\nOutput was: {stdout_str[:500]}") from e

    format_data = data.get("format", {})
    streams = data.get("streams", [])

    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not video_stream:
        raise ValueError(f"No video stream found in {filepath}")

    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    # Duration parsing
    duration = 0.0
    if "duration" in video_stream:
        try:
            duration = float(video_stream["duration"])
        except (ValueError, TypeError):
            pass
    if duration <= 0 and "duration" in format_data:
        try:
            duration = float(format_data["duration"])
        except (ValueError, TypeError):
            pass

    # FPS parsing
    fps = 30.0
    r_frame_rate = video_stream.get("r_frame_rate", "30/1")
    if "/" in r_frame_rate:
        num, den = r_frame_rate.split("/")
        try:
            if float(den) > 0:
                fps = float(num) / float(den)
        except (ValueError, ZeroDivisionError):
            fps = 30.0

    width = int(video_stream.get("width", 0))
    height = int(video_stream.get("height", 0))
    video_codec = video_stream.get("codec_name", "unknown")

    # Bitrate
    v_bitrate = 0
    if "bit_rate" in video_stream:
        try:
            v_bitrate = int(video_stream["bit_rate"])
        except (ValueError, TypeError):
            pass
    if v_bitrate == 0 and "bit_rate" in format_data:
        try:
            v_bitrate = int(format_data["bit_rate"])
        except (ValueError, TypeError):
            pass

    has_audio = audio_stream is not None
    audio_codec = None
    audio_bitrate = None
    audio_channels = None

    if has_audio:
        audio_codec = audio_stream.get("codec_name")
        if "bit_rate" in audio_stream:
            try:
                audio_bitrate = int(audio_stream["bit_rate"])
            except (ValueError, TypeError):
                pass
        audio_channels = audio_stream.get("channels")

    file_size_bytes = os.path.getsize(filepath)

    return VideoInfo(
        filepath=os.path.abspath(filepath),
        filename=os.path.basename(filepath),
        file_size_bytes=file_size_bytes,
        duration_seconds=duration,
        width=width,
        height=height,
        fps=fps,
        video_codec=video_codec,
        video_bitrate=v_bitrate,
        has_audio=has_audio,
        audio_codec=audio_codec,
        audio_bitrate=audio_bitrate,
        audio_channels=audio_channels
    )
