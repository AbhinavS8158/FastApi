from typing import Any, Dict, Iterable, List


def serialize_student(student: Dict[str, Any]) -> Dict[str, Any]:
    """Serialize a MongoDB student document into an API-friendly dictionary."""
    first_name = student.get("first_name", "")
    last_name = student.get("last_name", "")
    return {
        "id": str(student["_id"]),
        "roll_number": student.get("roll_number", ""),
        "first_name": first_name,
        "last_name": last_name,
        "full_name": f"{first_name} {last_name}".strip(),
        "email": student.get("email", ""),
        "age": student.get("age"),
        "department": student.get("department", ""),
        "year": student.get("year"),
        "gpa": student.get("gpa", 0.0),
        "phone": student.get("phone"),
        "address": student.get("address"),
        "courses": student.get("courses", []),
        "status": student.get("status", "active"),
        "is_deleted": student.get("is_deleted", False),
        "created_at": student.get("created_at"),
        "updated_at": student.get("updated_at"),
    }


def serialize_students(students: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Serialize an iterable of MongoDB student documents."""
    return [serialize_student(student) for student in students]
