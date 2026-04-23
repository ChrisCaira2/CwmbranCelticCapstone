import os
import re
import zipfile
import subprocess
import tempfile
import shutil
import traceback
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS

from veo_importer import VeoImportError, import_match_archives_from_veo

app = Flask(__name__)
CORS(app, origins=os.environ.get("CORS_ORIGINS", "*").split(","))

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "output")
os.makedirs(OUTPUT_DIR, exist_ok=True)

VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"}

CATEGORY_ICONS = {
    "Shot on Goal": "🎯",
    "Corner": "🚩",
    "Attack": "⚔️",
    "Defence": "🛡️",
    "Goal": "⚽",
    "Transition A-D": "🔄",
    "Transition D-A": "🔁",
    "Press": "💨",
    "Yellow Card": "🟡",
    "Throw In": "🤾",
    "Free Kick": "🥅",
}

CATEGORY_DISPLAY = {
    "shot_on_goal": "Shot on Goal",
    "corner": "Corner",
    "attack": "Attack",
    "defence": "Defence",
    "goal": "Goal",
    "transition_-_a-d": "Transition A-D",
    "transition_-_d_-a": "Transition D-A",
    "press": "Press",
    "yellow_card": "Yellow Card",
    "throw_in": "Throw In",
    "freekick": "Free Kick",
    "free_kick": "Free Kick",
}


def extract_category(filename):
    name = os.path.splitext(filename)[0]
    match = re.search(r'_-_(.+)$', name)
    if match:
        raw = match.group(1).strip()
    else:
        raw = name

    key = raw.lower()
    if key in CATEGORY_DISPLAY:
        return CATEGORY_DISPLAY[key]

    display = raw.replace('_', ' ').strip()
    display = re.sub(r'\s+', ' ', display)
    return display.title() if display else None


def sort_clips(extracted_dir):
    groups = {}
    for root, _, files in os.walk(extracted_dir):
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if ext not in VIDEO_EXTENSIONS:
                continue
            category = extract_category(f)
            if category is None:
                continue
            groups.setdefault(category, []).append(os.path.join(root, f))

    for clips in groups.values():
        clips.sort()
    return groups


def concatenate_clips(clips, output_path):
    if len(clips) == 1:
        shutil.copy2(clips[0], output_path)
        return

    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        for clip in clips:
            f.write(f"file '{clip}'\n")
        list_path = f.name

    try:
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-f", "concat",
                "-safe", "0",
                "-i", list_path,
                "-c", "copy",
                output_path,
            ],
            check=True,
            capture_output=True,
        )
    finally:
        os.unlink(list_path)


def build_game_payload(game_id, categories):
    categories.sort(key=lambda c: c["type"])
    return {
        "id": game_id,
        "name": game_id.replace("_", " ").replace("-", " "),
        "date": None,
        "categories": categories,
    }


def process_zip_file(zip_path, original_filename):
    zip_name = os.path.splitext(original_filename)[0]
    game_dir = os.path.join(OUTPUT_DIR, zip_name)
    if os.path.exists(game_dir):
        shutil.rmtree(game_dir)
    os.makedirs(game_dir)

    with tempfile.TemporaryDirectory() as tmp:
        extract_root = os.path.join(tmp, "extracted")
        os.makedirs(extract_root, exist_ok=True)

        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(extract_root)

        groups = sort_clips(extract_root)

        if not groups:
            shutil.rmtree(game_dir, ignore_errors=True)
            raise ValueError("No categorizable video clips found in zip")

        categories = []
        for category, clips in groups.items():
            safe_name = re.sub(r'[^a-z0-9]+', '_', category.lower()).strip('_')
            out_file = os.path.join(game_dir, f"{safe_name}.mp4")
            concatenate_clips(clips, out_file)
            categories.append({
                "type": category,
                "icon": CATEGORY_ICONS.get(category, "🎬"),
                "videoUrl": f"/output/{zip_name}/{safe_name}.mp4",
            })

    return build_game_payload(zip_name, categories)


@app.route("/api/upload", methods=["POST"])
def upload():
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    zip_file = request.files["file"]
    if not zip_file.filename.endswith(".zip"):
        return jsonify({"error": "File must be a .zip"}), 400

    with tempfile.TemporaryDirectory() as tmp:
        zip_path = os.path.join(tmp, zip_file.filename)
        zip_file.save(zip_path)
        try:
            game = process_zip_file(zip_path, zip_file.filename)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    return jsonify({
        "game": game
    })


@app.route("/api/import/veo", methods=["POST"])
def import_veo():
    veo_result = None
    try:
        veo_result = import_match_archives_from_veo()
    except VeoImportError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        traceback.print_exc()
        return jsonify({"error": f"Unexpected Veo import failure: {exc}"}), 500

    archives = veo_result["archives"]
    downloads_dir = veo_result["downloads_dir"]
    imported_games = []
    skipped = []

    try:
        for archive in archives:
            try:
                print(f"[veo-import] Processing downloaded zip {archive['filename']}", flush=True)
                imported_games.append(process_zip_file(archive["path"], archive["filename"]))
            except ValueError as exc:
                skipped.append({
                    "filename": archive["filename"],
                    "reason": str(exc),
                })
    finally:
        shutil.rmtree(downloads_dir, ignore_errors=True)

    if not imported_games:
        return jsonify({
            "error": "No Veo downloads could be processed into categorized clips",
            "skipped": skipped,
        }), 400

    return jsonify({
        "games": imported_games,
        "skipped": skipped,
    })


@app.route("/output/<path:filepath>")
def serve_video(filepath):
    return send_from_directory(OUTPUT_DIR, filepath)


if __name__ == "__main__":
    app.run(debug=True, port=5001)
