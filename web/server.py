"""
Local Web Studio Server for 8MB Video Compressor (Flask-based).
Provides local 8mb.com UI, drag-and-drop file upload, SSE progress streaming, and Explorer integration.
"""

import json
import os
import queue
import sys
import threading
import time
import uuid
import webbrowser
from dataclasses import asdict
from typing import Dict

from flask import (
    Flask,
    Response,
    jsonify,
    render_template,
    request,
    send_file,
)
from werkzeug.utils import secure_filename

# Ensure root workspace is in sys.path
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from core.calculator import calculate_budget
from core.compressor import compress_video
from core.config import get_default_output_dir
from core.probe import probe_video

app = Flask(
    __name__,
    template_folder=os.path.join(os.path.dirname(__file__), "templates"),
    static_folder=os.path.join(os.path.dirname(__file__), "static")
)

UPLOAD_DIR = os.path.join(BASE_DIR, "temp_uploads")
OUTPUT_DIR = get_default_output_dir()
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

# In-memory task tracker
tasks: Dict[str, dict] = {}
# Default preloaded file if launched with a file argument
default_preloaded_file = None


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/config")
def get_config():
    return jsonify({
        "default_file": default_preloaded_file,
        "upload_dir": UPLOAD_DIR,
        "output_dir": OUTPUT_DIR
    })


@app.route("/api/probe-local", methods=["POST"])
def probe_local():
    data = request.json or {}
    path = data.get("filepath", "").strip().strip('"').strip("'")
    if not path or not os.path.isfile(path):
        return jsonify({"error": f"File not found: {path}"}), 400

    try:
        info = probe_video(path)
        return jsonify({
            "filepath": info.filepath,
            "filename": info.filename,
            "size_bytes": info.file_size_bytes,
            "size_mb": round(info.file_size_mb, 2),
            "duration": round(info.duration_seconds, 2),
            "duration_str": info.duration_str,
            "width": info.width,
            "height": info.height,
            "fps": round(info.fps, 2),
            "video_codec": info.video_codec,
            "has_audio": info.has_audio,
            "audio_codec": info.audio_codec
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/upload", methods=["POST"])
def upload_file():
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "Empty filename"}), 400

    filename = secure_filename(file.filename) or "video.mp4"
    save_id = uuid.uuid4().hex[:8]
    save_path = os.path.join(UPLOAD_DIR, f"{save_id}_{filename}")
    file.save(save_path)

    try:
        info = probe_video(save_path)
        return jsonify({
            "filepath": save_path,
            "filename": filename,
            "size_bytes": info.file_size_bytes,
            "size_mb": round(info.file_size_mb, 2),
            "duration": round(info.duration_seconds, 2),
            "duration_str": info.duration_str,
            "width": info.width,
            "height": info.height,
            "fps": round(info.fps, 2),
            "video_codec": info.video_codec,
            "has_audio": info.has_audio,
            "audio_codec": info.audio_codec
        })
    except Exception as e:
        return jsonify({"error": f"Uploaded file is not a valid video: {str(e)}"}), 400


@app.route("/api/preview-budget", methods=["POST"])
def preview_budget():
    data = request.json or {}
    duration = float(data.get("duration", 10.0))
    width = int(data.get("width", 1920))
    height = int(data.get("height", 1080))
    target_mb = float(data.get("target_mb", 8.0))
    mute_audio = bool(data.get("mute_audio", False))
    force_res = data.get("resolution", "auto")

    try:
        budget = calculate_budget(
            duration_seconds=duration,
            original_width=width,
            original_height=height,
            target_mb=target_mb,
            has_audio=not mute_audio,
            mute_audio=mute_audio,
            force_resolution=force_res
        )
        return jsonify({
            "target_mb": budget.target_mb,
            "video_bitrate_kbps": budget.video_bitrate_kbps,
            "audio_bitrate_kbps": budget.audio_bitrate_kbps,
            "total_bitrate_kbps": budget.total_bitrate_kbps,
            "target_width": budget.target_width,
            "target_height": budget.target_height,
            "scaled": budget.scaled,
            "scale_label": budget.scale_label,
            "estimated_size_mb": budget.estimated_size_mb
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/compress", methods=["POST"])
def start_compression():
    data = request.json or {}
    input_path = data.get("filepath")
    if not input_path or not os.path.isfile(input_path):
        return jsonify({"error": f"Input video not found: {input_path}"}), 400

    target_mb = float(data.get("target_mb", 8.0))
    mute_audio = bool(data.get("mute_audio", False))
    resolution = data.get("resolution", "auto")
    start_time = data.get("start_time")
    end_time = data.get("end_time")

    if start_time is not None:
        try:
            start_time = float(start_time)
        except ValueError:
            start_time = None
    if end_time is not None:
        try:
            end_time = float(end_time)
        except ValueError:
            end_time = None

    task_id = uuid.uuid4().hex

    # Determine output path inside default output directory
    output_dir = get_default_output_dir()
    base_name = os.path.splitext(os.path.basename(input_path))[0]
    out_filename = f"{base_name}_{int(target_mb) if target_mb == int(target_mb) else target_mb}mb_{task_id[:6]}.mp4"
    output_path = os.path.join(output_dir, out_filename)

    task_state = {
        "id": task_id,
        "status": "queued",
        "pass_num": 1,
        "total_passes": 2,
        "percent": 0.0,
        "speed": "0.0x",
        "eta": "--:--",
        "error": None,
        "input_path": input_path,
        "output_path": output_path,
        "original_mb": 0.0,
        "compressed_mb": 0.0,
        "savings_percent": 0.0,
        "elapsed_seconds": 0.0,
        "q": queue.Queue()
    }
    tasks[task_id] = task_state

    def worker():
        try:
            task_state["status"] = "processing"

            def on_progress(p_num, t_passes, pct, spd, eta):
                task_state["pass_num"] = p_num
                task_state["total_passes"] = t_passes
                task_state["percent"] = round(pct, 1)
                task_state["speed"] = spd
                task_state["eta"] = eta
                task_state["q"].put({
                    "event": "progress",
                    "pass_num": p_num,
                    "total_passes": t_passes,
                    "percent": round(pct, 1),
                    "speed": spd,
                    "eta": eta
                })

            result = compress_video(
                input_path=input_path,
                output_path=output_path,
                target_mb=target_mb,
                start_time=start_time,
                end_time=end_time,
                mute_audio=mute_audio,
                force_resolution=resolution,
                progress_callback=on_progress
            )

            task_state["status"] = "completed"
            # A skipped job writes nothing, so download and reveal use the original
            task_state["output_path"] = result.output_path
            task_state["original_mb"] = round(result.original_mb, 2)
            task_state["compressed_mb"] = round(result.compressed_mb, 2)
            task_state["savings_percent"] = round(result.savings_percent, 1)
            task_state["elapsed_seconds"] = round(result.elapsed_time_seconds, 1)

            task_state["q"].put({
                "event": "completed",
                "skipped": result.skipped,
                "output_path": result.output_path,
                "original_mb": task_state["original_mb"],
                "compressed_mb": task_state["compressed_mb"],
                "savings_percent": task_state["savings_percent"],
                "elapsed_seconds": task_state["elapsed_seconds"]
            })

        except Exception as e:
            task_state["status"] = "failed"
            task_state["error"] = str(e)
            task_state["q"].put({
                "event": "error",
                "error": str(e)
            })

    t = threading.Thread(target=worker, daemon=True)
    t.start()

    return jsonify({"task_id": task_id, "output_filename": out_filename})


@app.route("/api/progress/<task_id>")
def stream_progress(task_id: str):
    if task_id not in tasks:
        return jsonify({"error": "Task not found"}), 404

    task = tasks[task_id]

    def event_stream():
        # First send current state
        yield f"data: {json.dumps({'event': 'state', 'status': task['status'], 'pass_num': task['pass_num'], 'total_passes': task['total_passes'], 'percent': task['percent'], 'speed': task['speed'], 'eta': task['eta']})}\n\n"

        while True:
            try:
                msg = task["q"].get(timeout=20)
                yield f"data: {json.dumps(msg)}\n\n"
                if msg.get("event") in ("completed", "error"):
                    break
            except queue.Empty:
                # Keep-alive heartbeat
                yield f"data: {json.dumps({'event': 'ping'})}\n\n"

    return Response(event_stream(), mimetype="text/event-stream")


@app.route("/api/download/<task_id>")
def download_output(task_id: str):
    if task_id not in tasks:
        return "Task not found", 404

    task = tasks[task_id]
    out_path = task.get("output_path")
    if not out_path or not os.path.isfile(out_path):
        return "File not found", 404

    return send_file(out_path, as_attachment=True, download_name=os.path.basename(out_path))


@app.route("/api/reveal/<task_id>", methods=["POST"])
def reveal_in_explorer(task_id: str):
    if task_id not in tasks:
        return jsonify({"error": "Task not found"}), 404

    task = tasks[task_id]
    out_path = task.get("output_path")
    if not out_path or not os.path.isfile(out_path):
        return jsonify({"error": "File does not exist on disk"}), 404

    try:
        norm_path = os.path.normpath(out_path)
        subprocess.Popen(f'explorer /select,"{norm_path}"')
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def launch_web_server(port: int = 8008, open_browser: bool = True, default_file: str = None):
    global default_preloaded_file
    if default_file and os.path.isfile(default_file):
        default_preloaded_file = os.path.abspath(default_file)

    url = f"http://localhost:{port}"

    if open_browser:
        def open_delayed():
            time.sleep(1.2)
            webbrowser.open(url)
        threading.Thread(target=open_delayed, daemon=True).start()

    print(f"  ★ 8MB Local Web Studio running at: {url}")
    print("  ★ Press Ctrl+C in CMD to terminate the server.\n")
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)


if __name__ == "__main__":
    launch_web_server(port=8008, open_browser=True)
