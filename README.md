# Lada 8MB Compressor

Shrink videos so they fit on Discord. Everything runs on your PC, nothing gets uploaded.

For Windows 10 and 11.

## Setup

1. Install [Python 3.10+](https://www.python.org/downloads/) and tick **Add Python to PATH**.
2. Install FFmpeg:
   ```powershell
   winget install Gyan.FFmpeg
   ```
3. Install Flask:
   ```powershell
   pip install flask
   ```
4. Download this project (**Code → Download ZIP**) and unzip it.

## How to use

### Right-click

1. Double-click `install_context_menu.bat` (once).
2. Right-click a video → **Compress to 8MB (Discord)**.
   On Windows 11 it's under **Show more options**.
3. Wait 5 seconds for 8 MB, or type another choice and press Enter.

### Drag and drop

Drag a video onto `8mb.bat`.

### Browser

1. Double-click `start_web.bat`.
2. Drop your video on the page.
3. Pick a size and hit **Compress**.

### Menu

Run `python app.py` and pick a number.

## Command line

```powershell
python cli.py "C:\Videos\clip.mp4" 25
```

| Option | What it does |
|---|---|
| `-s 25` | Target size in MB |
| `-o out.mp4` | Output file |
| `-r 720p` | Resolution: `1080p`, `720p`, `480p`, `360p`, `original` |
| `-m` | Remove audio |
| `--ss 10 --to 45` | Trim, in seconds |
| `-y` | Don't ask, just compress to 8 MB |

Use `-r`, `-m` and trimming together with `-s` or `-y`.

## Good to know

- Compressed videos are saved to `Videos\Lada`. To change that, edit `DEFAULT_OUTPUT_DIR` in `core/config.py`.
- Videos already under the target size are skipped.
- Moved the project folder? Run `install_context_menu.bat` again.
- To remove the right-click entry, run `uninstall_context_menu.bat`.
