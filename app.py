import os
import time
import subprocess
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from werkzeug.utils import secure_filename

# ---------- CONFIG ----------
UPLOAD_FOLDER = "uploads"
ALLOWED_EXT = {"jpg", "jpeg", "png"}
DETECT_CMD_BASE = ["python", "detect.py"]  # If detect.py needs more args, edit below
# ----------------------------

app = Flask(__name__)
CORS(app)  # Allow calls from your frontend dev server (http://localhost:8082)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs("runs", exist_ok=True)

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXT

@app.route("/")
def index():
    return "Detection API. POST an image to /api/detect"

@app.route("/api/detect", methods=["POST"])
def api_detect():
    # 1) validate
    if "file" not in request.files:
        return jsonify({"status": "error", "message": "No file part in request"}), 400
    f = request.files["file"]
    if f.filename == "":
        return jsonify({"status": "error", "message": "No selected file"}), 400
    if not allowed_file(f.filename):
        return jsonify({"status": "error", "message": "File type not allowed"}), 400

    # 2) save file
    filename = secure_filename(f.filename)
    timestamp = str(int(time.time()))
    saved_name = f"{timestamp}_{filename}"
    save_path = os.path.join(app.config["UPLOAD_FOLDER"], saved_name)
    f.save(save_path)

    # 3) run detect.py on the saved file
    # By default we run: python detect.py --source <file>
    # If your detect.py requires --weights or other flags, add them to DETECT_CMD below.
    run_name = f"run_{timestamp}"
    DETECT_CMD = DETECT_CMD_BASE + ["--source", save_path, "--project", "runs", "--name", run_name, "--exist-ok"]

    try:
        # run detect.py and wait for it to finish
        subprocess.run(DETECT_CMD, check=True)
    except subprocess.CalledProcessError as e:
        return jsonify({"status": "error", "message": "Detection failed", "details": str(e)}), 500
    except FileNotFoundError:
        return jsonify({"status": "error", "message": "detect.py not found or python not available"}), 500

    # 4) find the output image in runs/<detect>/run_name/ that matches the original filename
    result_rel = None
    results_root = os.path.join("runs")
    for root, dirs, files in os.walk(results_root):
        if saved_name in files:
            # create URL relative to project root so frontend can request it
            rel_path = os.path.relpath(os.path.join(root, saved_name))
            result_rel = rel_path.replace("\\", "/")  # windows fix
            break

    if not result_rel:
        # fallback: return latest image from the run directory
        candidate = None
        run_dir = os.path.join(results_root, "detect", run_name) if os.path.isdir(os.path.join(results_root, "detect", run_name)) else None
        if run_dir:
            # pick first image file in run_dir
            for fn in os.listdir(run_dir):
                if fn.lower().endswith(tuple(ALLOWED_EXT)):
                    candidate = os.path.join("runs", os.path.relpath(run_dir), fn)
                    result_rel = candidate.replace("\\", "/")
                    break

    if not result_rel:
        return jsonify({"status": "error", "message": "Could not find output image"}), 500

    result_url = f"/{result_rel}"
    return jsonify({"status": "ok", "result_url": result_url}), 200

# serve any file under runs/ by using the same path; example: /runs/detect/exp/image.jpg
@app.route("/runs/<path:filename>")
def serve_runs(filename):
    # filename is path inside the "runs" folder
    return send_from_directory("runs", filename, as_attachment=False)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)