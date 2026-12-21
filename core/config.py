"""
Configuration settings for 8MB Video Compressor.
"""

import os

# Change this to save compressed videos somewhere else
DEFAULT_OUTPUT_DIR = os.path.join(os.path.expanduser("~"), "Videos", "Lada")


def get_default_output_dir() -> str:
    """Returns the default output directory, creating it if it doesn't exist."""
    try:
        os.makedirs(DEFAULT_OUTPUT_DIR, exist_ok=True)
        return DEFAULT_OUTPUT_DIR
    except Exception:
        # Fallback to a local outputs folder if that one can't be created
        fallback = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "compressed_outputs"))
        os.makedirs(fallback, exist_ok=True)
        return fallback


def get_default_output_path(input_path: str, target_mb: float) -> str:
    """Generates the full output path inside the default output directory."""
    out_dir = get_default_output_dir()
    base_name = os.path.splitext(os.path.basename(input_path))[0]
    tag = f"_{int(target_mb)}mb" if target_mb == int(target_mb) else f"_{target_mb}mb"
    return os.path.join(out_dir, f"{base_name}{tag}.mp4")
