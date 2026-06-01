"""
Folder model helpers — mirrors the Mongoose Folder schema.
"""
from datetime import datetime
from bson import ObjectId
from config.db import mongo


def serialize_folder(doc: dict) -> dict:
    if doc is None:
        return None
    out = dict(doc)
    out["_id"]    = str(doc["_id"])
    out["owner"]  = str(doc.get("owner", ""))
    out["parent"] = str(doc["parent"]) if doc.get("parent") else None
    for k in ("createdAt", "updatedAt", "trashedAt"):
        if isinstance(out.get(k), datetime):
            out[k] = out[k].isoformat()
    return out


def create_folder(data: dict) -> dict:
    now = datetime.utcnow()
    doc = {
        "name":      data["name"].strip(),
        "owner":     ObjectId(data["owner"]),
        "parent":    ObjectId(data["parent"]) if data.get("parent") else None,
        "path":      data.get("path", "/"),
        "color":     data.get("color", "#5F6DF0"),
        "isStarred": False,
        "isTrashed": False,
        "trashedAt": None,
        "createdAt": now,
        "updatedAt": now,
    }
    result = mongo.db.folders.insert_one(doc)
    doc["_id"] = result.inserted_id
    return doc


def find_folder(query: dict) -> dict | None:
    return mongo.db.folders.find_one(query)


def find_folders(query: dict) -> list:
    return list(mongo.db.folders.find(query).sort("name", 1))


def update_folder(folder_id, fields: dict) -> None:
    fields["updatedAt"] = datetime.utcnow()
    mongo.db.folders.update_one({"_id": ObjectId(str(folder_id))}, {"$set": fields})
