"""
Auth routes — mirrors authRoutes.js
POST /api/auth/register
POST /api/auth/verify-otp
POST /api/auth/resend-otp
POST /api/auth/login
POST /api/auth/google
GET  /api/auth/me
PATCH /api/auth/update-profile
PATCH /api/auth/change-password
"""
import os
import random
import secrets
import urllib.request
import json
from datetime import datetime, timedelta

from flask import Blueprint, request, jsonify, g
from middleware.auth import protect, sign_token
from models.user import (
    find_by_email, find_by_id,
    create_user, update_user,
    check_password, hash_password,
    serialize_user, storage_pct,
)
from utils.email_service import send_otp_email

auth_bp = Blueprint("auth", __name__)


# ── Helpers ────────────────────────────────────────────────────────────────

def _generate_otp() -> str:
    return str(random.randint(100_000, 999_999))


def _send_token(user: dict, status: int):
    token = sign_token(str(user["_id"]))
    user_data = serialize_user(user, include_storage_pct=True)
    return jsonify({"success": True, "token": token, "user": user_data}), status


def _verify_google_token(id_token: str) -> dict:
    """Hit Google's tokeninfo endpoint — mirrors the Node verifyGoogleToken."""
    url = f"https://oauth2.googleapis.com/tokeninfo?id_token={id_token}"
    with urllib.request.urlopen(url, timeout=10) as resp:
        payload = json.loads(resp.read())
    if "error" in payload:
        raise ValueError(payload.get("error_description", "Invalid token"))
    client_id = os.getenv("GOOGLE_CLIENT_ID")
    if client_id and payload.get("aud") != client_id:
        raise ValueError("Token audience mismatch")
    return payload


# ── POST /register — Step 1: send OTP ─────────────────────────────────────

@auth_bp.route("/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}
    name     = (data.get("name") or "").strip()
    email    = (data.get("email") or "").strip().lower()
    password = data.get("password", "")

    if not name:
        return jsonify({"success": False, "message": "Name is required"}), 400
    if "@" not in email:
        return jsonify({"success": False, "message": "Valid email required"}), 400
    if len(password) < 6:
        return jsonify({"success": False, "message": "Password must be at least 6 characters"}), 400

    existing = find_by_email(email, include_sensitive=True)

    if existing:
        if existing.get("isEmailVerified"):
            return jsonify({"success": False, "message": "Email already registered."}), 400

        # Unverified — refresh OTP
        otp = _generate_otp()
        update_user(str(existing["_id"]), {
            "name":        name,
            "password":    hash_password(password),
            "otp":         otp,
            "otpExpiry":   datetime.utcnow() + timedelta(minutes=10),
        })
        try:
            send_otp_email(email, name, otp)
        except Exception as e:
            print("OTP email error:", e)
            return jsonify({"success": False, "message": "Could not send verification email. Check SMTP settings."}), 500
        return jsonify({"success": True, "pendingVerification": True, "email": email, "message": "New verification code sent."}), 200

    otp = _generate_otp()
    try:
        user = create_user({
            "name":            name,
            "email":           email,
            "password":        password,
            "isEmailVerified": False,
            "otp":             otp,
            "otpExpiry":       datetime.utcnow() + timedelta(minutes=10),
        })
    except Exception as e:
        if "duplicate" in str(e).lower() or "11000" in str(e):
            return jsonify({"success": False, "message": "Email already registered."}), 400
        raise

    try:
        send_otp_email(email, name, otp)
    except Exception as e:
        # Roll back
        from config.db import mongo
        from bson import ObjectId
        mongo.db.users.delete_one({"_id": user["_id"]})
        print("OTP email error:", e)
        return jsonify({"success": False, "message": "Could not send verification email. Check SMTP settings."}), 500

    return jsonify({"success": True, "pendingVerification": True, "email": email, "message": "Verification code sent to your email."}), 201


# ── POST /verify-otp — Step 2: activate account ───────────────────────────

@auth_bp.route("/verify-otp", methods=["POST"])
def verify_otp():
    data  = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    otp   = str(data.get("otp") or "")

    if "@" not in email or len(otp) != 6 or not otp.isdigit():
        return jsonify({"success": False, "message": "Invalid request."}), 400

    user = find_by_email(email, include_sensitive=True)
    if not user:
        return jsonify({"success": False, "message": "Account not found."}), 404
    if user.get("isEmailVerified"):
        return jsonify({"success": False, "message": "Email already verified. Please sign in."}), 400
    if not user.get("otp") or not user.get("otpExpiry"):
        return jsonify({"success": False, "message": "No pending verification. Please register again."}), 400
    if datetime.utcnow() > user["otpExpiry"]:
        return jsonify({"success": False, "message": "Code expired. Please request a new one."}), 400
    if user["otp"] != otp:
        return jsonify({"success": False, "message": "Incorrect code. Please try again."}), 400

    update_user(str(user["_id"]), {
        "isEmailVerified": True,
        "otp":             None,
        "otpExpiry":       None,
        "lastLogin":       datetime.utcnow(),
    })
    user = find_by_id(str(user["_id"]))
    return _send_token(user, 200)


# ── POST /resend-otp ───────────────────────────────────────────────────────

@auth_bp.route("/resend-otp", methods=["POST"])
def resend_otp():
    data  = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()

    user = find_by_email(email, include_sensitive=True)
    if not user:
        return jsonify({"success": False, "message": "Account not found."}), 404
    if user.get("isEmailVerified"):
        return jsonify({"success": False, "message": "Already verified."}), 400

    otp = _generate_otp()
    update_user(str(user["_id"]), {
        "otp":       otp,
        "otpExpiry": datetime.utcnow() + timedelta(minutes=10),
    })
    try:
        send_otp_email(email, user.get("name", ""), otp)
    except Exception as e:
        print("OTP resend error:", e)
        return jsonify({"success": False, "message": "Failed to send email. Try again later."}), 500

    return jsonify({"success": True, "message": "New verification code sent."})


# ── POST /login ────────────────────────────────────────────────────────────

@auth_bp.route("/login", methods=["POST"])
def login():
    data     = request.get_json(silent=True) or {}
    email    = (data.get("email") or "").strip().lower()
    password = data.get("password", "")

    if "@" not in email or not password:
        return jsonify({"success": False, "message": "Email and password are required."}), 400

    user = find_by_email(email, include_sensitive=True)
    if not user or not check_password(password, user.get("password") or ""):
        return jsonify({"success": False, "message": "Invalid email or password."}), 401
    if not user.get("isActive", True):
        return jsonify({"success": False, "message": "Account deactivated."}), 403
    if not user.get("isEmailVerified") and not user.get("isGoogleUser"):
        return jsonify({"success": False, "message": "Email not verified.",
                        "pendingVerification": True, "email": user["email"]}), 403

    update_user(str(user["_id"]), {"lastLogin": datetime.utcnow()})
    user = find_by_id(str(user["_id"]))
    return _send_token(user, 200)


# ── POST /google ───────────────────────────────────────────────────────────

@auth_bp.route("/google", methods=["POST"])
def google_auth():
    data     = request.get_json(silent=True) or {}
    id_token = data.get("idToken")
    if not id_token:
        return jsonify({"success": False, "message": "Google ID token is required."}), 400

    try:
        payload = _verify_google_token(id_token)
    except Exception as e:
        return jsonify({"success": False, "message": f"Invalid Google token: {e}"}), 401

    email     = payload.get("email")
    name      = payload.get("name") or (email.split("@")[0] if email else "User")
    picture   = payload.get("picture")
    google_id = payload.get("sub")

    if not email:
        return jsonify({"success": False, "message": "Could not get email from Google."}), 400

    user = find_by_email(email, include_sensitive=True)
    if user:
        updates = {}
        if not user.get("googleId"):
            updates["googleId"] = google_id
        if picture and not user.get("avatar"):
            updates["avatar"] = picture
        if updates:
            update_user(str(user["_id"]), updates)
    else:
        user = create_user({
            "name":            name,
            "email":           email,
            "password":        secrets.token_hex(32),
            "googleId":        google_id,
            "avatar":          picture,
            "isGoogleUser":    True,
            "isEmailVerified": True,
        })

    if not user.get("isActive", True):
        return jsonify({"success": False, "message": "Account deactivated."}), 403

    update_user(str(user["_id"]), {"lastLogin": datetime.utcnow()})
    user = find_by_id(str(user["_id"]))
    return _send_token(user, 200)


# ── GET /me ────────────────────────────────────────────────────────────────

@auth_bp.route("/me", methods=["GET"])
@protect
def me():
    user = find_by_id(str(g.user["_id"]))
    return jsonify({"success": True, "user": serialize_user(user, include_storage_pct=True)})


# ── PATCH /update-profile ─────────────────────────────────────────────────

@auth_bp.route("/update-profile", methods=["PATCH"])
@protect
def update_profile():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"success": False, "message": "Name cannot be empty."}), 400

    update_user(str(g.user["_id"]), {"name": name})
    user = find_by_id(str(g.user["_id"]))
    return jsonify({"success": True, "user": serialize_user(user)})


# ── PATCH /change-password ─────────────────────────────────────────────────

@auth_bp.route("/change-password", methods=["PATCH"])
@protect
def change_password():
    data            = request.get_json(silent=True) or {}
    current_pw      = data.get("currentPassword", "")
    new_pw          = data.get("newPassword", "")

    if not current_pw:
        return jsonify({"success": False, "message": "Current password is required."}), 400
    if len(new_pw) < 6:
        return jsonify({"success": False, "message": "New password must be at least 6 characters."}), 400

    user = find_by_id(str(g.user["_id"]), include_sensitive=True)
    if not check_password(current_pw, user.get("password") or ""):
        return jsonify({"success": False, "message": "Current password is incorrect."}), 401

    update_user(str(user["_id"]), {"password": hash_password(new_pw)})
    user = find_by_id(str(user["_id"]))
    return _send_token(user, 200)
