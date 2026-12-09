from functools import lru_cache
import os
from pymongo import MongoClient

DEFAULT_URI = "mongodb+srv://abhinav8158s_db_user:Hyr0XrzI50ikRjwq@todo.naph0q1.mongodb.net/"


@lru_cache(maxsize=1)
def get_mongo_client() -> MongoClient:
    uri = os.getenv("MONGODB_URI", DEFAULT_URI)
    return MongoClient(uri)


def get_student_collection():
    """FastAPI dependency returning the MongoDB students collection."""
    db_name = os.getenv("MONGODB_DB", "student_management_db")
    db = get_mongo_client()[db_name]
    return db["students"]
