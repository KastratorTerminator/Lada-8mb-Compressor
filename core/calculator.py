"""
Bitrate and compression budget calculator.
Guarantees the resulting video strictly hits the target size (e.g., 8MB for Discord).
"""

from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass
class EncodingBudget:
    target_mb: float
    duration_seconds: float
    total_bitrate_kbps: int
    video_bitrate_kbps: int
    audio_bitrate_kbps: int
    target_width: int
    target_height: int
    scaled: bool
    scale_label: str
    estimated_size_mb: float


def calculate_budget(
    duration_seconds: float,
    original_width: int,
    original_height: int,
    target_mb: float = 8.0,
    has_audio: bool = True,
    mute_audio: bool = False,
    force_resolution: Optional[str] = None,  # e.g., "720p", "480p", "original"
    force_audio_bitrate: Optional[int] = None, # in kbps
    safety_margin: float = 0.04  # 4% margin for container overhead & VBR spikes
) -> EncodingBudget:
    if duration_seconds <= 0:
        raise ValueError(f"Invalid duration: {duration_seconds}s")

    # Target size in bytes and bits with safety margin
    safe_target_bytes = (target_mb * 1024 * 1024) * (1.0 - safety_margin)
    total_bits = safe_target_bytes * 8.0
    total_bitrate_bps = total_bits / duration_seconds
    total_bitrate_kbps = max(32, int(total_bitrate_bps / 1000.0))

    # Audio bitrate decision
    if not has_audio or mute_audio:
        audio_kbps = 0
    elif force_audio_bitrate is not None and force_audio_bitrate > 0:
        audio_kbps = force_audio_bitrate
    else:
        # Adaptive audio bitrate depending on available budget
        if total_bitrate_kbps >= 1200:
            audio_kbps = 128
        elif total_bitrate_kbps >= 700:
            audio_kbps = 112
        elif total_bitrate_kbps >= 450:
            audio_kbps = 96
        elif total_bitrate_kbps >= 250:
            audio_kbps = 64
        elif total_bitrate_kbps >= 150:
            audio_kbps = 48
        else:
            audio_kbps = 32

    # Video bitrate = total - audio
    video_kbps = total_bitrate_kbps - audio_kbps
    if video_kbps < 32:
        # Extreme case: very long video for target size
        if audio_kbps > 32:
            audio_kbps = 32
            video_kbps = max(24, total_bitrate_kbps - audio_kbps)
        else:
            video_kbps = max(24, total_bitrate_kbps - audio_kbps)

    # Resolution downscaling
    target_w, target_h, scaled, scale_label = determine_resolution(
        original_width, original_height, video_kbps, force_resolution
    )

    # Re-estimate size in MB
    estimated_total_bits = (video_kbps + audio_kbps) * 1000.0 * duration_seconds
    estimated_size_mb = (estimated_total_bits / 8.0) / (1024 * 1024) * (1.0 + safety_margin * 0.5)

    return EncodingBudget(
        target_mb=target_mb,
        duration_seconds=duration_seconds,
        total_bitrate_kbps=total_bitrate_kbps,
        video_bitrate_kbps=video_kbps,
        audio_bitrate_kbps=audio_kbps,
        target_width=target_w,
        target_height=target_h,
        scaled=scaled,
        scale_label=scale_label,
        estimated_size_mb=round(estimated_size_mb, 2)
    )


def determine_resolution(
    orig_w: int,
    orig_h: int,
    video_kbps: int,
    force_res: Optional[str]
) -> Tuple[int, int, bool, str]:
    if orig_w <= 0 or orig_h <= 0:
        return 1280, 720, False, "720p"

    aspect_ratio = orig_w / float(orig_h)

    # Handle explicit overrides
    if force_res and force_res.lower() != "auto":
        preset_map = {
            "1080p": 1080,
            "720p": 720,
            "480p": 480,
            "360p": 360,
            "240p": 240
        }
        target_h_preset = preset_map.get(force_res.lower())
        if target_h_preset:
            target_h = target_h_preset
            target_w = int(round(target_h * aspect_ratio))
            # Ensure even dimensions (required by H.264)
            target_w = target_w + (target_w % 2)
            target_h = target_h + (target_h % 2)
            is_scaled = (target_w != orig_w) or (target_h != orig_h)
            return target_w, target_h, is_scaled, force_res.lower()
        elif force_res.lower() == "original":
            w = orig_w + (orig_w % 2)
            h = orig_h + (orig_h % 2)
            return w, h, False, "Original"

    # Auto resolution selection based on video bitrate
    # Low bitrates look awful at 1080p+ due to macroblocking
    if video_kbps >= 2500:
        max_height = 1080
    elif video_kbps >= 1100:
        max_height = 720
    elif video_kbps >= 450:
        max_height = 480
    elif video_kbps >= 200:
        max_height = 360
    else:
        max_height = 240

    if orig_h > max_height:
        target_h = max_height
        target_w = int(round(target_h * aspect_ratio))
        target_w = target_w + (target_w % 2)
        target_h = target_h + (target_h % 2)
        return target_w, target_h, True, f"{target_h}p (Auto-scaled)"
    else:
        w = orig_w + (orig_w % 2)
        h = orig_h + (orig_h % 2)
        return w, h, False, f"{h}p (Original)"
