"""
Folder routes — mirrors folderRoutes.js
All routes require JWT.
"""
from bson import ObjectId
from flask import Blueprint, request, jsonify, g
from middleware.auth import protect
from models.folder import (
    create_folder, find_folder, find_folders,
    update_folder, serialize_folder,
)
from datetime import datetime

folder_bp = Blueprint("folders", __name__)


# ── GET / ─ list folders ───────────────────────────────────────────────────

@folder_bp.route("/", methods=["GET"])
@protect
def list_folders():
    parent = request.args.get("parent")
    query  = {
        "owner":     g.user["_id"],
        "isTrashed": False,
        "parent":    ObjectId(parent) if parent else None,
    }
    folders = find_folders(query)
    return jsonify({"success": True, "folders": [serialize_folder(f) for f in folders]})


# ── POST / ─ create folder ─────────────────────────────────────────────────

@folder_bp.route("/", methods=["POST"])
@protect
def create():
    data   = request.get_json(silent=True) or {}
    name   = (data.get("name") or "").strip()
    parent = data.get("parent")
    color  = data.get("color", "#5F6DF0")

    if not name:
        return jsonify({"success": False, "message": "Folder name is required."}), 400

    # Build path string
    path = "/"
    if parent:
        parent_doc = find_folder({"_id": ObjectId(parent), "owner": g.user["_id"]})
        if not parent_doc:
            return jsonify({"success": False, "message": "Parent folder not found."}), 404
        path = parent_doc.get("path", "/") + parent_doc["name"] + "/"

    try:
        folder = create_folder({
            "name":   name,
            "owner":  str(g.user["_id"]),
            "parent": parent,
            "path":   path,
            "color":  color,
        })
    except Exception as e:
        if "duplicate" in str(e).lower() or "11000" in str(e):
            return jsonify({"success": False, "message": "A folder with that name already exists here."}), 400
        raise

    return jsonify({"success": True, "folder": serialize_folder(folder)}), 201


# ── PATCH /:id ─ rename / recolor ─────────────────────────────────────────

@folder_bp.route("/<folder_id>", methods=["PATCH"])
@protect
def update(folder_id):
    data = request.get_json(silent=True) or {}
    doc  = find_folder({"_id": ObjectId(folder_id), "owner": g.user["_id"]})
    if not doc:
        return jsonify({"success": False, "message": "Folder not found."}), 404

    fields = {}
    if "name" in data and data["name"]:
        fields["name"] = data["name"].strip()
    if "color" in data:
        fields["color"] = data["color"]
    if "isStarred" in data and isinstance(data["isStarred"], bool):
        fields["isStarred"] = data["isStarred"]

    if fields:
        update_folder(folder_id, fields)

    doc = find_folder({"_id": ObjectId(folder_id)})
    return jsonify({"success": True, "folder": serialize_folder(doc)})


# ── DELETE /:id ─ move to trash ────────────────────────────────────────────

@folder_bp.route("/<folder_id>", methods=["DELETE"])
@protect
def delete(folder_id):
    doc = find_folder({"_id": ObjectId(folder_id), "owner": g.user["_id"]})
    if not doc:
        return jsonify({"success": False, "message": "Folder not found."}), 404

    update_folder(folder_id, {"isTrashed": True, "trashedAt": datetime.utcnow()})
    return jsonify({"success": True, "message": "Folder moved to trash."})
