"""
run.py — Start CloudVault locally in development mode.
Usage: python run.py
"""
import os
from dotenv import load_dotenv

# Load .env.local first, fall back to .env
load_dotenv(".env.local")
load_dotenv(".env")

# Set dev mode before importing the app
os.environ.setdefault("FLASK_ENV", "development")
os.environ.setdefault("PORT", "5000")

from app import app

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    print("\n" + "="*50)
    print("  🚀 CloudVault  —  Local Development Server")
    print(f"  http://localhost:{port}")
    print("="*50 + "\n")
    app.run(host="0.0.0.0", port=port, debug=True, use_reloader=True)
