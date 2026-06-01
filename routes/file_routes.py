"""
File routes — mirrors fileRoutes.js
All routes require JWT except public share-link routes.
"""
import os
import secrets
from datetime import datetime
from bson import ObjectId

from flask import Blueprint, request, jsonify, redirect, g
from middleware.auth import protect
from models.file import (
    create_file, find_file, find_files,
    update_file, delete_file, count_files,
    storage_breakdown, serialize_file,
)
from models.user import find_by_id, update_user, has_storage_for
from config.s3 import get_s3_client, get_signed_url
from config.db import mongo

file_bp = Blueprint("files", __name__)

MAX_FILE_SIZE_MB = int(os.getenv("MAX_FILE_SIZE_MB", "500"))
BLOCKED_EXTS = {".exe", ".bat", ".sh", ".cmd", ".msi", ".dmg", ".apk"}


# ── Helpers ────────────────────────────────────────────────────────────────

def _s3_key(user_id: str, original_name: str) -> str:
    uid = secrets.token_hex(12)
    ext = os.path.splitext(original_name)[1]
    return f"uploads/{user_id}/{uid}{ext}"


# ── All protected routes ───────────────────────────────────────────────────
# (individual routes apply @protect; public routes at bottom are exempt)

# ── POST /upload ───────────────────────────────────────────────────────────

@file_bp.route("/upload", methods=["POST"])
@protect
def upload():
    files = request.files.getlist("files")
    if not files:
        return jsonify({"success": False, "message": "No files provided."}), 400

    folder = request.form.get("folder") or None
    user   = find_by_id(str(g.user["_id"]))
    s3     = get_s3_client()
    bucket = os.getenv("AWS_BUCKET_NAME")
    uploaded = []

    for f in files:
        ext = os.path.splitext(f.filename or "")[1].lower()
        if ext in BLOCKED_EXTS:
            return jsonify({"success": False, "message": f"File type {ext} is not allowed."}), 400

        content = f.read()
        size    = len(content)

        if size > MAX_FILE_SIZE_MB * 1024 * 1024:
            return jsonify({"success": False, "message": f"File too large. Max {MAX_FILE_SIZE_MB} MB."}), 413

        if not has_storage_for(user, size):
            return jsonify({"success": False, "message": "Storage quota exceeded. Please free up some space."}), 413

        key = _s3_key(str(user["_id"]), f.filename)
        s3.put_object(Bucket=bucket, Key=key, Body=content, ContentType=f.mimetype or "application/octet-stream")
        file_url = f"https://{bucket}.s3.amazonaws.com/{key}"

        new_file = create_file({
            "originalName": f.filename,
            "displayName":  f.filename,
            "mimeType":     f.mimetype or "application/octet-stream",
            "extension":    ext.lstrip("."),
            "fileSize":     size,
            "s3Key":        key,
            "fileUrl":      file_url,
            "owner":        str(user["_id"]),
            "folder":       folder,
        })

        # Update user storage
        new_used = user.get("storageUsed", 0) + size
        update_user(str(user["_id"]), {"storageUsed": new_used})
        user["storageUsed"] = new_used

        uploaded.append(serialize_file(new_file))

    return jsonify({"success": True, "files": uploaded}), 201


# ── GET / ─ list files ─────────────────────────────────────────────────────

@file_bp.route("/", methods=["GET"])
@protect
def list_files():
    args    = request.args
    folder  = args.get("folder") or None
    sort    = args.get("sort", "createdAt")
    order   = -1 if args.get("order", "desc") == "desc" else 1
    search  = args.get("search")
    starred = args.get("starred")
    trashed = args.get("trashed")

    query = {"owner": g.user["_id"]}

    if trashed == "true":
        query["isTrashed"] = True
    else:
        query["isTrashed"] = False
        query["folder"] = ObjectId(folder) if folder else None

    if starred == "true":
        query["isStarred"] = True

    if search:
        query["$or"] = [
            {"displayName":  {"$regex": search, "$options": "i"}},
            {"originalName": {"$regex": search, "$options": "i"}},
            {"tags":         {"$regex": search, "$options": "i"}},
        ]

    files = find_files(query, sort_field=sort, sort_order=order)
    return jsonify({"success": True, "files": [serialize_file(f) for f in files]})


# ── GET /shared-with-me ────────────────────────────────────────────────────

@file_bp.route("/shared-with-me", methods=["GET"])
@protect
def shared_with_me():
    files = list(mongo.db.files.find({
        "sharedWith.user": g.user["_id"],
        "isTrashed": False,
    }))
    return jsonify({"success": True, "files": [serialize_file(f) for f in files]})


# ── GET /recent ────────────────────────────────────────────────────────────

@file_bp.route("/recent", methods=["GET"])
@protect
def recent_files():
    files = list(mongo.db.files.find(
        {"owner": g.user["_id"], "isTrashed": False}
    ).sort("lastAccessedAt", -1).limit(20))
    return jsonify({"success": True, "files": [serialize_file(f) for f in files]})


# ── GET /storage-stats ─────────────────────────────────────────────────────

@file_bp.route("/storage-stats", methods=["GET"])
@protect
def storage_stats():
    user       = find_by_id(str(g.user["_id"]))
    file_count = count_files({"owner": user["_id"], "isTrashed": False})
    breakdown  = storage_breakdown(user["_id"])
    limit      = user.get("storageLimit", 5 * 1024 ** 3) or 1
    used       = user.get("storageUsed", 0)
    pct        = min(100, round((used / limit) * 100))

    return jsonify({"success": True, "stats": {
        "storageUsed":  used,
        "storageLimit": limit,
        "storagePct":   pct,
        "fileCount":    file_count,
        "breakdown":    breakdown,
    }})


# ── PATCH /:id/rename ──────────────────────────────────────────────────────

@file_bp.route("/<file_id>/rename", methods=["PATCH"])
@protect
def rename_file(file_id):
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"success": False, "message": "Name cannot be empty."}), 400

    f = find_file({"_id": ObjectId(file_id), "owner": g.user["_id"]})
    if not f:
        return jsonify({"success": False, "message": "File not found."}), 404

    update_file(file_id, {"displayName": name})
    return jsonify({"success": True, "file": serialize_file(find_file({"_id": ObjectId(file_id)}))})


# ── PATCH /:id/move ────────────────────────────────────────────────────────

@file_bp.route("/<file_id>/move", methods=["PATCH"])
@protect
def move_file(file_id):
    data   = request.get_json(silent=True) or {}
    folder = data.get("folder")

    f = find_file({"_id": ObjectId(file_id), "owner": g.user["_id"]})
    if not f:
        return jsonify({"success": False, "message": "File not found."}), 404

    update_file(file_id, {"folder": ObjectId(folder) if folder else None})
    return jsonify({"success": True, "file": serialize_file(find_file({"_id": ObjectId(file_id)}))})


# ── PATCH /:id/star ────────────────────────────────────────────────────────

@file_bp.route("/<file_id>/star", methods=["PATCH"])
@protect
def star_file(file_id):
    f = find_file({"_id": ObjectId(file_id), "owner": g.user["_id"]})
    if not f:
        return jsonify({"success": False, "message": "File not found."}), 404

    new_starred = not f.get("isStarred", False)
    update_file(file_id, {"isStarred": new_starred})
    return jsonify({"success": True, "isStarred": new_starred})


# ── PATCH /:id/tags ────────────────────────────────────────────────────────

@file_bp.route("/<file_id>/tags", methods=["PATCH"])
@protect
def update_tags(file_id):
    data = request.get_json(silent=True) or {}
    tags = data.get("tags", [])
    if not isinstance(tags, list):
        tags = []
    tags = tags[:10]

    f = find_file({"_id": ObjectId(file_id), "owner": g.user["_id"]})
    if not f:
        return jsonify({"success": False, "message": "File not found."}), 404

    update_file(file_id, {"tags": tags})
    return jsonify({"success": True, "file": serialize_file(find_file({"_id": ObjectId(file_id)}))})


# ── POST /:id/share-user ───────────────────────────────────────────────────

@file_bp.route("/<file_id>/share-user", methods=["POST"])
@protect
def share_with_user(file_id):
    data       = request.get_json(silent=True) or {}
    email      = (data.get("email") or "").strip().lower()
    permission = data.get("permission", "view")

    if not email:
        return jsonify({"success": False, "message": "Email is required."}), 400

    target = mongo.db.users.find_one({"email": email}, {"_id": 1})
    if not target:
        return jsonify({"success": False, "message": "No user with that email."}), 404
    if target["_id"] == g.user["_id"]:
        return jsonify({"success": False, "message": "You cannot share a file with yourself."}), 400

    f = find_file({"_id": ObjectId(file_id), "owner": g.user["_id"]})
    if not f:
        return jsonify({"success": False, "message": "File not found."}), 404

    # Remove existing share then add fresh
    shared = [s for s in f.get("sharedWith", []) if s["user"] != target["_id"]]
    shared.append({"user": target["_id"], "permission": permission, "sharedAt": datetime.utcnow()})
    update_file(file_id, {"sharedWith": shared})

    return jsonify({"success": True, "message": f"File shared with {email}."})


# ── DELETE /:id/share-user/:uid ────────────────────────────────────────────

@file_bp.route("/<file_id>/share-user/<uid>", methods=["DELETE"])
@protect
def revoke_user_share(file_id, uid):
    f = find_file({"_id": ObjectId(file_id), "owner": g.user["_id"]})
    if not f:
        return jsonify({"success": False, "message": "File not found."}), 404

    shared = [s for s in f.get("sharedWith", []) if str(s["user"]) != uid]
    update_file(file_id, {"sharedWith": shared})
    return jsonify({"success": True, "message": "Access revoked."})


# ── POST /:id/share-link ───────────────────────────────────────────────────

@file_bp.route("/<file_id>/share-link", methods=["POST"])
@protect
def create_share_link(file_id):
    data = request.get_json(silent=True) or {}
    expiry_hours = data.get("expiryHours")

    f = find_file({"_id": ObjectId(file_id), "owner": g.user["_id"]})
    if not f:
        return jsonify({"success": False, "message": "File not found."}), 404

    token  = secrets.token_hex(20)
    expiry = None
    if expiry_hours:
        from datetime import timedelta
        expiry = datetime.utcnow() + timedelta(hours=int(expiry_hours))

    update_file(file_id, {"shareToken": token, "isPublic": True, "shareTokenExpiry": expiry})

    host = request.host
    link = f"{request.scheme}://{host}/api/files/public/{token}"
    return jsonify({"success": True, "link": link, "token": token})


# ── DELETE /:id/share-link ─────────────────────────────────────────────────

@file_bp.route("/<file_id>/share-link", methods=["DELETE"])
@protect
def revoke_share_link(file_id):
    f = find_file({"_id": ObjectId(file_id), "owner": g.user["_id"]})
    if not f:
        return jsonify({"success": False, "message": "File not found."}), 404

    update_file(file_id, {"shareToken": None, "isPublic": False, "shareTokenExpiry": None})
    return jsonify({"success": True, "message": "Share link revoked."})


# ── GET /:id/download ──────────────────────────────────────────────────────

@file_bp.route("/<file_id>/download", methods=["GET"])
@protect
def download_file(file_id):
    f = find_file({"_id": ObjectId(file_id), "owner": g.user["_id"]})
    if not f:
        return jsonify({"success": False, "message": "File not found."}), 404

    update_file(file_id, {
        "downloadCount":  f.get("downloadCount", 0) + 1,
        "lastAccessedAt": datetime.utcnow(),
    })
    url = get_signed_url(f["s3Key"], "attachment", f.get("displayName") or f["originalName"])
    return jsonify({"success": True, "url": url})


# ── GET /:id/preview ───────────────────────────────────────────────────────

@file_bp.route("/<file_id>/preview", methods=["GET"])
@protect
def preview_file(file_id):
    uid = g.user["_id"]
    f = find_file({
        "_id": ObjectId(file_id),
        "$or": [{"owner": uid}, {"sharedWith.user": uid}],
    })
    if not f:
        return jsonify({"success": False, "message": "File not found."}), 404

    update_file(file_id, {"lastAccessedAt": datetime.utcnow()})
    url = get_signed_url(f["s3Key"], "inline", f.get("displayName") or f["originalName"])
    return jsonify({"success": True, "url": url, "file": serialize_file(f)})


# ── DELETE /:id ─ move to trash / permanent delete ─────────────────────────

@file_bp.route("/<file_id>", methods=["DELETE"])
@protect
def delete(file_id):
    f = find_file({"_id": ObjectId(file_id), "owner": g.user["_id"]})
    if not f:
        return jsonify({"success": False, "message": "File not found."}), 404

    if f.get("isTrashed"):
        # Permanent delete
        s3     = get_s3_client()
        bucket = os.getenv("AWS_BUCKET_NAME")
        s3.delete_object(Bucket=bucket, Key=f["s3Key"])
        user = find_by_id(str(g.user["_id"]))
        new_used = max(0, user.get("storageUsed", 0) - f.get("fileSize", 0))
        update_user(str(g.user["_id"]), {"storageUsed": new_used})
        delete_file(file_id)
        return jsonify({"success": True, "message": "File permanently deleted."})

    update_file(file_id, {"isTrashed": True, "trashedAt": datetime.utcnow()})
    return jsonify({"success": True, "message": "File moved to trash."})


# ── POST /:id/restore ──────────────────────────────────────────────────────

@file_bp.route("/<file_id>/restore", methods=["POST"])
@protect
def restore_file(file_id):
    f = find_file({"_id": ObjectId(file_id), "owner": g.user["_id"], "isTrashed": True})
    if not f:
        return jsonify({"success": False, "message": "File not found in trash."}), 404

    update_file(file_id, {"isTrashed": False, "trashedAt": None, "folder": None})
    return jsonify({"success": True, "message": "File restored.",
                    "file": serialize_file(find_file({"_id": ObjectId(file_id)}))})


# ─────────────────────────────────────────────────────────────────────────────
# PUBLIC ROUTES — no auth required
# ─────────────────────────────────────────────────────────────────────────────

@file_bp.route("/public/<token>", methods=["GET"])
def public_download(token):
    f = find_file({"shareToken": token, "isPublic": True})
    if not f:
        return jsonify({"success": False, "message": "Invalid or expired link."}), 404

    if f.get("shareTokenExpiry") and datetime.utcnow() > f["shareTokenExpiry"]:
        return jsonify({"success": False, "message": "This share link has expired."}), 410

    update_file(str(f["_id"]), {"downloadCount": f.get("downloadCount", 0) + 1})
    url = get_signed_url(f["s3Key"], "attachment", f.get("displayName") or f["originalName"])
    return redirect(url)


@file_bp.route("/public/<token>/info", methods=["GET"])
def public_file_info(token):
    f = mongo.db.files.find_one(
        {"shareToken": token, "isPublic": True},
        {"originalName": 1, "displayName": 1, "fileSize": 1, "mimeType": 1,
         "owner": 1, "downloadCount": 1, "shareTokenExpiry": 1}
    )
    if not f:
        return jsonify({"success": False, "message": "Invalid link."}), 404

    if f.get("shareTokenExpiry") and datetime.utcnow() > f["shareTokenExpiry"]:
        return jsonify({"success": False, "message": "Link expired."}), 410

    owner = mongo.db.users.find_one({"_id": f["owner"]}, {"name": 1})
    expiry = f["shareTokenExpiry"].isoformat() if f.get("shareTokenExpiry") else None

    return jsonify({"success": True, "file": {
        "name":          f.get("displayName") or f["originalName"],
        "size":          f.get("fileSize", 0),
        "mimeType":      f.get("mimeType"),
        "owner":         {"_id": str(owner["_id"]), "name": owner.get("name")} if owner else None,
        "downloadCount": f.get("downloadCount", 0),
        "expiry":        expiry,
    }})
