import os
from flask_pymongo import PyMongo

mongo = PyMongo()

def init_db(app):
    """Initialise PyMongo with the Flask app."""
    mongo_uri = os.getenv("MONGO_URI")
    if not mongo_uri:
        raise RuntimeError("MONGO_URI environment variable is not set.")

    app.config["MONGO_URI"] = mongo_uri
    mongo.init_app(app)
    print("✅ MongoDB connected")
    return mongo
