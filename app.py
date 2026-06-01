import os
from flask import Flask, send_from_directory, jsonify
from flask_cors import CORS
from dotenv import load_dotenv

from config.db import init_db
from routes.auth_routes import auth_bp
from routes.file_routes import file_bp
from routes.folder_routes import folder_bp

load_dotenv()

app = Flask(__name__)

# ── CORS ──────────────────────────────────────────
CORS(app, origins="*", supports_credentials=True)

# ── Init MongoDB ──────────────────────────────────
init_db(app)

# ── Serve Frontend Static Files ───────────────────
FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "frontend")

@app.route("/", defaults={"path": ""})
@app.route("/<path:path>")
def serve_frontend(path):
    full = os.path.join(FRONTEND_DIR, path)
    if path and os.path.isfile(full):
        return send_from_directory(FRONTEND_DIR, path)
    return send_from_directory(FRONTEND_DIR, "index.html")

# ── API Routes ────────────────────────────────────
app.register_blueprint(auth_bp,    url_prefix="/api/auth")
app.register_blueprint(file_bp,    url_prefix="/api/files")
app.register_blueprint(folder_bp,  url_prefix="/api/folders")

# ── Health check ─────────────────────────────────
@app.route("/api/health")
def health():
    return jsonify({"success": True, "message": "CloudVault running"})

# ── Global error handlers ─────────────────────────
@app.errorhandler(404)
def not_found(e):
    return jsonify({"success": False, "message": "Resource not found"}), 404

@app.errorhandler(413)
def too_large(e):
    max_mb = os.getenv("MAX_FILE_SIZE_MB", "500")
    return jsonify({"success": False, "message": f"File too large. Maximum allowed size is {max_mb} MB."}), 413

@app.errorhandler(500)
def server_error(e):
    return jsonify({"success": False, "message": "Internal server error"}), 500

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    debug = os.getenv("FLASK_ENV", "production") == "development"
    print(f"\n🚀 CloudVault running on http://0.0.0.0:{port}\n")
    app.run(host="0.0.0.0", port=port, debug=debug)
