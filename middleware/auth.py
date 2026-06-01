"""
JWT authentication middleware — mirrors the Express protect / adminOnly middleware.
"""
import os
from functools import wraps
from flask import request, jsonify, g
import jwt
from models.user import find_by_id


def protect(f):
    """Decorator: require a valid Bearer JWT token."""
    @wraps(f)
    def decorated(*args, **kwargs):
        token = None
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header.split(" ", 1)[1]

        if not token:
            return jsonify({"success": False, "message": "Not authenticated. Please log in."}), 401

        try:
            secret  = os.getenv("JWT_SECRET", "changeme")
            payload = jwt.decode(token, secret, algorithms=["HS256"])
        except jwt.ExpiredSignatureError:
            return jsonify({"success": False, "message": "Session expired. Please log in again."}), 401
        except jwt.InvalidTokenError:
            return jsonify({"success": False, "message": "Invalid token."}), 401

        user = find_by_id(payload["id"])
        if not user or not user.get("isActive", True):
            return jsonify({"success": False, "message": "User no longer exists or is deactivated."}), 401

        g.user = user
        return f(*args, **kwargs)
    return decorated


def admin_only(f):
    """Decorator: require the authenticated user to be an admin."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if g.user.get("role") != "admin":
            return jsonify({"success": False, "message": "Admin access required."}), 403
        return f(*args, **kwargs)
    return decorated


def sign_token(user_id: str) -> str:
    import datetime
    secret  = os.getenv("JWT_SECRET", "changeme")
    expires = os.getenv("JWT_EXPIRES_IN", "7d")
    # Parse simple duration strings like "7d", "24h"
    if expires.endswith("d"):
        delta = datetime.timedelta(days=int(expires[:-1]))
    elif expires.endswith("h"):
        delta = datetime.timedelta(hours=int(expires[:-1]))
    else:
        delta = datetime.timedelta(days=7)

    payload = {
        "id":  user_id,
        "exp": datetime.datetime.utcnow() + delta,
    }
    return jwt.encode(payload, secret, algorithm="HS256")
