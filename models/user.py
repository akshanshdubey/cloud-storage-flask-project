"""
User model helpers — all DB operations go through config.db.mongo.
Mirrors the Mongoose User schema.
"""
import os
import bcrypt
from datetime import datetime
from bson import ObjectId
from config.db import mongo

STORAGE_LIMIT_DEFAULT = 5 * 1024 * 1024 * 1024  # 5 GB in bytes


# ── Helpers ───────────────────────────────────────────────────────────────────

def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode(), bcrypt.gensalt(12)).decode()


def check_password(plain: str, hashed: str) -> bool:
    if not hashed:
        return False
    return bcrypt.checkpw(plain.encode(), hashed.encode())


def serialize_user(doc: dict, include_storage_pct: bool = False) -> dict:
    """Convert a MongoDB user document to a JSON-safe dict."""
    if doc is None:
        return None
    out = {
        "_id":             str(doc["_id"]),
        "name":            doc.get("name"),
        "email":           doc.get("email"),
        "avatar":          doc.get("avatar"),
        "role":            doc.get("role", "user"),
        "isGoogleUser":    doc.get("isGoogleUser", False),
        "storageLimit":    doc.get("storageLimit", STORAGE_LIMIT_DEFAULT),
        "storageUsed":     doc.get("storageUsed", 0),
        "isActive":        doc.get("isActive", True),
        "isEmailVerified": doc.get("isEmailVerified", True),
        "lastLogin":       doc.get("lastLogin", None),
        "createdAt":       doc.get("createdAt", None),
    }
    if include_storage_pct:
        limit = out["storageLimit"] or 1
        out["storagePct"] = min(100, round((out["storageUsed"] / limit) * 100))
    # Convert datetimes to ISO strings
    for k in ("lastLogin", "createdAt"):
        if isinstance(out[k], datetime):
            out[k] = out[k].isoformat()
    return out


# ── CRUD wrappers ─────────────────────────────────────────────────────────────

def find_by_email(email: str, include_sensitive: bool = False) -> dict | None:
    projection = None if include_sensitive else {"password": 0, "otp": 0, "otpExpiry": 0}
    return mongo.db.users.find_one({"email": email.lower()}, projection)


def find_by_id(user_id: str, include_sensitive: bool = False) -> dict | None:
    projection = None if include_sensitive else {"password": 0, "otp": 0, "otpExpiry": 0}
    return mongo.db.users.find_one({"_id": ObjectId(user_id)}, projection)


def create_user(data: dict) -> dict:
    now = datetime.utcnow()
    doc = {
        "name":            data["name"].strip(),
        "email":           data["email"].lower().strip(),
        "password":        hash_password(data["password"]) if data.get("password") else None,
        "avatar":          data.get("avatar"),
        "role":            "user",
        "googleId":        data.get("googleId"),
        "isGoogleUser":    data.get("isGoogleUser", False),
        "storageLimit":    STORAGE_LIMIT_DEFAULT,
        "storageUsed":     0,
        "isActive":        True,
        "isEmailVerified": data.get("isEmailVerified", False),
        "otp":             data.get("otp"),
        "otpExpiry":       data.get("otpExpiry"),
        "lastLogin":       None,
        "createdAt":       now,
        "updatedAt":       now,
    }
    result = mongo.db.users.insert_one(doc)
    doc["_id"] = result.inserted_id
    return doc


def update_user(user_id: str, fields: dict) -> None:
    fields["updatedAt"] = datetime.utcnow()
    mongo.db.users.update_one({"_id": ObjectId(user_id)}, {"$set": fields})


def has_storage_for(user: dict, size_bytes: int) -> bool:
    used  = user.get("storageUsed", 0)
    limit = user.get("storageLimit", STORAGE_LIMIT_DEFAULT)
    return used + size_bytes <= limit


def storage_pct(user: dict) -> int:
    used  = user.get("storageUsed", 0)
    limit = user.get("storageLimit", STORAGE_LIMIT_DEFAULT) or 1
    return min(100, round((used / limit) * 100))
