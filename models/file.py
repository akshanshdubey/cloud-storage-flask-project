"""
File model helpers — mirrors the Mongoose File schema.
"""
from datetime import datetime
from bson import ObjectId
from config.db import mongo


def serialize_file(doc: dict) -> dict:
    if doc is None:
        return None
    out = dict(doc)
    out["_id"]    = str(doc["_id"])
    out["owner"]  = str(doc.get("owner", ""))
    out["folder"] = str(doc["folder"]) if doc.get("folder") else None

    # sharedWith
    shared = []
    for s in doc.get("sharedWith", []):
        shared.append({
            "user":       str(s["user"]),
            "permission": s.get("permission", "view"),
            "sharedAt":   s["sharedAt"].isoformat() if isinstance(s.get("sharedAt"), datetime) else s.get("sharedAt"),
        })
    out["sharedWith"] = shared

    for k in ("createdAt", "updatedAt", "lastAccessedAt", "trashedAt", "shareTokenExpiry"):
        if isinstance(out.get(k), datetime):
            out[k] = out[k].isoformat()
    return out


def create_file(data: dict) -> dict:
    now = datetime.utcnow()
    doc = {
        "originalName":     data["originalName"],
        "displayName":      data.get("displayName", data["originalName"]),
        "mimeType":         data.get("mimeType", "application/octet-stream"),
        "extension":        data.get("extension", ""),
        "fileSize":         data.get("fileSize", 0),
        "s3Key":            data["s3Key"],
        "fileUrl":          data["fileUrl"],
        "owner":            ObjectId(data["owner"]),
        "folder":           ObjectId(data["folder"]) if data.get("folder") else None,
        "sharedWith":       [],
        "shareToken":       None,
        "shareTokenExpiry": None,
        "isPublic":         False,
        "isStarred":        False,
        "tags":             [],
        "isTrashed":        False,
        "trashedAt":        None,
        "downloadCount":    0,
        "lastAccessedAt":   now,
        "createdAt":        now,
        "updatedAt":        now,
    }
    result = mongo.db.files.insert_one(doc)
    doc["_id"] = result.inserted_id
    return doc


def find_file(query: dict) -> dict | None:
    return mongo.db.files.find_one(query)


def find_files(query: dict, sort_field: str = "createdAt", sort_order: int = -1) -> list:
    cursor = mongo.db.files.find(query).sort(sort_field, sort_order)
    return list(cursor)


def update_file(file_id, fields: dict) -> None:
    fields["updatedAt"] = datetime.utcnow()
    mongo.db.files.update_one({"_id": ObjectId(str(file_id))}, {"$set": fields})


def delete_file(file_id) -> None:
    mongo.db.files.delete_one({"_id": ObjectId(str(file_id))})


def count_files(query: dict) -> int:
    return mongo.db.files.count_documents(query)


def storage_breakdown(owner_id) -> list:
    pipeline = [
        {"$match": {"owner": ObjectId(str(owner_id)), "isTrashed": False}},
        {
            "$group": {
                "_id": {
                    "$switch": {
                        "branches": [
                            {"case": {"$regexMatch": {"input": "$mimeType", "regex": "^image/"}},  "then": "Images"},
                            {"case": {"$regexMatch": {"input": "$mimeType", "regex": "^video/"}},  "then": "Videos"},
                            {"case": {"$regexMatch": {"input": "$mimeType", "regex": "^audio/"}},  "then": "Audio"},
                            {"case": {"$regexMatch": {"input": "$mimeType", "regex": "pdf"}},       "then": "PDFs"},
                            {"case": {"$regexMatch": {"input": "$mimeType", "regex": "zip|rar|7z|tar|gz"}}, "then": "Archives"},
                        ],
                        "default": "Other",
                    }
                },
                "size":  {"$sum": "$fileSize"},
                "count": {"$sum": 1},
            }
        },
    ]
    result = list(mongo.db.files.aggregate(pipeline))
    # Rename _id → category
    return [{"category": r["_id"], "size": r["size"], "count": r["count"]} for r in result]
