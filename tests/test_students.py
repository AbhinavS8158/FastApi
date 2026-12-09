import asyncio
import copy
import json
import re
import unittest
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

from bson.objectid import ObjectId

from configuration import get_student_collection
from main import app


class _InsertResult:
    def __init__(self, inserted_id: ObjectId):
        self.inserted_id = inserted_id


class _FakeCursor:
    def __init__(self, docs: List[Dict[str, Any]]):
        self._docs = docs

    def sort(self, field: str, direction: int) -> "_FakeCursor":
        reverse = direction == -1
        self._docs.sort(key=lambda d: (d.get(field) is None, d.get(field, "")), reverse=reverse)
        return self

    def skip(self, n: int) -> "_FakeCursor":
        self._docs = self._docs[n:]
        return self

    def limit(self, n: int) -> "_FakeCursor":
        self._docs = self._docs[:n]
        return self

    def __iter__(self):
        return iter(self._docs)


class FakeStudentCollection:
    """Minimal in-memory MongoDB collection double for testing."""

    def __init__(self):
        self.docs: List[Dict[str, Any]] = []

    @staticmethod
    def _matches(doc: Dict[str, Any], query: Dict[str, Any]) -> bool:
        for key, cond in query.items():
            if key == "$or":
                if not any(FakeStudentCollection._matches(doc, sub) for sub in cond):
                    return False
                continue

            val = doc.get(key)
            if isinstance(cond, dict):
                if "$regex" in cond:
                    flags = re.IGNORECASE if "i" in cond.get("$options", "") else 0
                    if val is None or not re.search(cond["$regex"], str(val), flags):
                        return False
                if "$ne" in cond and val == cond["$ne"]:
                    return False
                if "$gte" in cond and (val is None or val < cond["$gte"]):
                    return False
                if "$lte" in cond and (val is None or val > cond["$lte"]):
                    return False
            else:
                if val != cond:
                    return False
        return True

    def find_one(self, query: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        for doc in self.docs:
            if self._matches(doc, query):
                return copy.deepcopy(doc)
        return None

    def find(self, query: Optional[Dict[str, Any]] = None) -> _FakeCursor:
        q = query or {}
        matched = [copy.deepcopy(d) for d in self.docs if self._matches(d, q)]
        return _FakeCursor(matched)

    def count_documents(self, query: Dict[str, Any]) -> int:
        return sum(1 for d in self.docs if self._matches(d, query))

    def insert_one(self, doc: Dict[str, Any]) -> _InsertResult:
        stored = copy.deepcopy(doc)
        stored["_id"] = ObjectId()
        self.docs.append(stored)
        return _InsertResult(stored["_id"])

    def update_one(self, query: Dict[str, Any], update: Dict[str, Any]) -> None:
        for doc in self.docs:
            if self._matches(doc, query):
                if "$set" in update:
                    for k, v in update["$set"].items():
                        doc[k] = copy.deepcopy(v)
                return

    def delete_one(self, query: Dict[str, Any]) -> None:
        for i, doc in enumerate(self.docs):
            if self._matches(doc, query):
                self.docs.pop(i)
                return


async def _asgi_request(
    method: str,
    path: str,
    body: Optional[Dict[str, Any]] = None,
    params: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    raw_body = json.dumps(body).encode("utf-8") if body is not None else b""
    query_string = urlencode(params or {}).encode("utf-8")
    headers = [(b"host", b"testserver")]
    if body is not None:
        headers.append((b"content-type", b"application/json"))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("utf-8"),
        "query_string": query_string,
        "headers": headers,
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }

    sent = False

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": raw_body, "more_body": False}
        return {"type": "http.disconnect"}

    status_code = 500
    response_headers = []
    chunks = []

    async def send(message):
        nonlocal status_code, response_headers
        if message["type"] == "http.response.start":
            status_code = message["status"]
            response_headers = message.get("headers", [])
        elif message["type"] == "http.response.body":
            chunks.append(message.get("body", b""))

    await app(scope, receive, send)
    raw_resp = b"".join(chunks)
    content_type = dict(response_headers).get(b"content-type", b"").decode("utf-8")
    parsed = json.loads(raw_resp.decode("utf-8")) if "application/json" in content_type else raw_resp.decode("utf-8")
    return {"status": status_code, "data": parsed}


def request(
    method: str,
    path: str,
    body: Optional[Dict[str, Any]] = None,
    params: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    return asyncio.run(_asgi_request(method, path, body=body, params=params))


class TestStudentManagementApp(unittest.TestCase):
    def setUp(self):
        self.fake_collection = FakeStudentCollection()
        app.dependency_overrides[get_student_collection] = lambda: self.fake_collection

    def tearDown(self):
        app.dependency_overrides.clear()

    def _sample_student(self, **overrides) -> Dict[str, Any]:
        data = {
            "roll_number": "CS2026-001",
            "first_name": "Aarav",
            "last_name": "Sharma",
            "email": "aarav.sharma@university.edu",
            "age": 20,
            "department": "Computer Science",
            "year": 2,
            "gpa": 3.8,
            "phone": "+91-9876543210",
            "address": "12 Campus Road",
            "courses": ["Data Structures", "Databases"],
            "status": "active",
        }
        data.update(overrides)
        return data

    def test_health_and_root(self):
        res = request("GET", "/health")
        self.assertEqual(res["status"], 200)
        self.assertEqual(res["data"]["status"], "ok")

        root = request("GET", "/")
        self.assertEqual(root["status"], 200)
        self.assertEqual(root["data"]["message"], "Student Management API is running")

    def test_create_get_update_delete_restore_student(self):
        # Create
        created = request("POST", "/students", body=self._sample_student())
        self.assertEqual(created["status"], 201)
        student = created["data"]["student"]
        student_id = student["id"]
        self.assertEqual(student["full_name"], "Aarav Sharma")

        # Duplicate roll number rejected
        dup = request("POST", "/students", body=self._sample_student(email="other@university.edu"))
        self.assertEqual(dup["status"], 409)

        # Get by ID and roll number
        by_id = request("GET", f"/students/{student_id}")
        self.assertEqual(by_id["status"], 200)
        self.assertEqual(by_id["data"]["roll_number"], "CS2026-001")

        by_roll = request("GET", "/students/roll/cs2026-001")
        self.assertEqual(by_roll["status"], 200)
        self.assertEqual(by_roll["data"]["id"], student_id)

        # Patch update
        patched = request("PATCH", f"/students/{student_id}", body={"gpa": 3.95, "year": 3})
        self.assertEqual(patched["status"], 200)
        self.assertEqual(patched["data"]["student"]["gpa"], 3.95)
        self.assertEqual(patched["data"]["student"]["year"], 3)

        # Soft delete
        deleted = request("DELETE", f"/students/{student_id}")
        self.assertEqual(deleted["status"], 200)

        missing = request("GET", f"/students/{student_id}")
        self.assertEqual(missing["status"], 404)

        # Restore
        restored = request("POST", f"/students/{student_id}/restore")
        self.assertEqual(restored["status"], 200)
        self.assertFalse(restored["data"]["student"]["is_deleted"])

        # Hard delete
        hard_deleted = request("DELETE", f"/students/{student_id}", params={"hard": "true"})
        self.assertEqual(hard_deleted["status"], 200)
        self.assertEqual(len(self.fake_collection.docs), 0)

    def test_search_filter_stats_and_courses(self):
        s1 = request("POST", "/students", body=self._sample_student())["data"]["student"]
        request(
            "POST",
            "/students",
            body=self._sample_student(
                roll_number="EE2026-002",
                first_name="Priya",
                last_name="Nair",
                email="priya.nair@university.edu",
                department="Electrical",
                year=4,
                gpa=3.4,
                status="graduated",
                courses=["Signals"],
            ),
        )

        # Filter by search and department
        filtered = request("GET", "/students", params={"search": "priya", "department": "Electrical"})
        self.assertEqual(filtered["status"], 200)
        self.assertEqual(filtered["data"]["total"], 1)
        self.assertEqual(filtered["data"]["students"][0]["roll_number"], "EE2026-002")

        # Stats
        stats = request("GET", "/students/stats")
        self.assertEqual(stats["status"], 200)
        self.assertEqual(stats["data"]["total_students"], 2)
        self.assertEqual(stats["data"]["average_gpa"], 3.6)
        self.assertEqual(stats["data"]["by_department"]["Computer Science"], 1)

        # Enroll and drop course
        enrolled = request("POST", f"/students/{s1['id']}/courses", body={"course": "Algorithms"})
        self.assertEqual(enrolled["status"], 200)
        self.assertIn("Algorithms", enrolled["data"]["student"]["courses"])

        dropped = request("DELETE", f"/students/{s1['id']}/courses/Algorithms")
        self.assertEqual(dropped["status"], 200)
        self.assertNotIn("Algorithms", dropped["data"]["student"]["courses"])

    def test_validation_errors(self):
        bad_email = request("POST", "/students", body=self._sample_student(email="not-an-email"))
        self.assertEqual(bad_email["status"], 422)

        bad_gpa = request("POST", "/students", body=self._sample_student(gpa=4.5))
        self.assertEqual(bad_gpa["status"], 422)

        bad_id = request("GET", "/students/invalid-id")
        self.assertEqual(bad_id["status"], 400)


if __name__ == "__main__":
    unittest.main()
