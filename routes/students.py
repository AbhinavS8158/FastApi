from datetime import datetime
import re
from typing import Any, Dict, Optional

from bson.objectid import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, status

from configuration import get_student_collection
from database.models import (
    CourseEnrollment,
    StudentCreate,
    StudentStatus,
    StudentUpdate,
)
from database.schema import serialize_student, serialize_students

router = APIRouter(prefix="/students", tags=["Students"])

ALLOWED_SORT_FIELDS = {
    "created_at",
    "updated_at",
    "first_name",
    "last_name",
    "roll_number",
    "gpa",
    "year",
    "age",
    "department",
}


def _parse_object_id(student_id: str) -> ObjectId:
    if not ObjectId.is_valid(student_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid student ID format",
        )
    return ObjectId(student_id)


def _get_student_or_404(
    collection: Any,
    student_object_id: ObjectId,
    include_deleted: bool = False,
) -> Dict[str, Any]:
    query: Dict[str, Any] = {"_id": student_object_id}
    if not include_deleted:
        query["is_deleted"] = False

    student = collection.find_one(query)
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student not found",
        )
    return student


def _check_uniqueness(
    collection: Any,
    roll_number: Optional[str] = None,
    email: Optional[str] = None,
    exclude_id: Optional[ObjectId] = None,
) -> None:
    if roll_number is not None:
        query: Dict[str, Any] = {
            "roll_number": {"$regex": f"^{re.escape(roll_number)}$", "$options": "i"},
            "is_deleted": False,
        }
        if exclude_id is not None:
            query["_id"] = {"$ne": exclude_id}
        if collection.find_one(query):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Student with roll number '{roll_number}' already exists",
            )

    if email is not None:
        query = {
            "email": email.lower(),
            "is_deleted": False,
        }
        if exclude_id is not None:
            query["_id"] = {"$ne": exclude_id}
        if collection.find_one(query):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Student with email '{email}' already exists",
            )


@router.get("", summary="List and filter students")
async def list_students(
    search: Optional[str] = Query(default=None, description="Search by name, roll number, or email"),
    department: Optional[str] = Query(default=None, description="Filter by department"),
    year: Optional[int] = Query(default=None, ge=1, le=8, description="Filter by academic year"),
    student_status: Optional[StudentStatus] = Query(default=None, alias="status", description="Filter by status"),
    min_gpa: Optional[float] = Query(default=None, ge=0.0, le=4.0),
    max_gpa: Optional[float] = Query(default=None, ge=0.0, le=4.0),
    include_deleted: bool = Query(default=False, description="Include soft-deleted students"),
    sort_by: str = Query(default="created_at", description="Field to sort by"),
    order: str = Query(default="desc", pattern="^(asc|desc)$", description="Sort order: asc or desc"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    collection: Any = Depends(get_student_collection),
):
    if sort_by not in ALLOWED_SORT_FIELDS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid sort_by field. Allowed: {sorted(ALLOWED_SORT_FIELDS)}",
        )

    if min_gpa is not None and max_gpa is not None and min_gpa > max_gpa:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="min_gpa cannot be greater than max_gpa",
        )

    query: Dict[str, Any] = {}
    if not include_deleted:
        query["is_deleted"] = False

    if department:
        query["department"] = {"$regex": f"^{re.escape(department.strip())}$", "$options": "i"}

    if year is not None:
        query["year"] = year

    if student_status is not None:
        query["status"] = student_status.value

    if min_gpa is not None or max_gpa is not None:
        gpa_filter: Dict[str, float] = {}
        if min_gpa is not None:
            gpa_filter["$gte"] = min_gpa
        if max_gpa is not None:
            gpa_filter["$lte"] = max_gpa
        query["gpa"] = gpa_filter

    if search and search.strip():
        pattern = re.escape(search.strip())
        query["$or"] = [
            {"first_name": {"$regex": pattern, "$options": "i"}},
            {"last_name": {"$regex": pattern, "$options": "i"}},
            {"roll_number": {"$regex": pattern, "$options": "i"}},
            {"email": {"$regex": pattern, "$options": "i"}},
            {"department": {"$regex": pattern, "$options": "i"}},
        ]

    sort_direction = 1 if order == "asc" else -1
    total = collection.count_documents(query)
    cursor = collection.find(query).sort(sort_by, sort_direction).skip(skip).limit(limit)

    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "students": serialize_students(cursor),
    }


@router.get("/stats", summary="Get student statistics")
async def get_student_stats(collection: Any = Depends(get_student_collection)):
    docs = list(collection.find({"is_deleted": False}))
    total_students = len(docs)

    if total_students == 0:
        return {
            "total_students": 0,
            "average_gpa": 0.0,
            "highest_gpa": 0.0,
            "lowest_gpa": 0.0,
            "by_department": {},
            "by_year": {},
            "by_status": {},
        }

    gpas = [float(doc.get("gpa", 0.0)) for doc in docs]
    by_department: Dict[str, int] = {}
    by_year: Dict[str, int] = {}
    by_status: Dict[str, int] = {}

    for doc in docs:
        dept = doc.get("department", "Unknown")
        by_department[dept] = by_department.get(dept, 0) + 1

        yr = str(doc.get("year", "Unknown"))
        by_year[yr] = by_year.get(yr, 0) + 1

        st = doc.get("status", "active")
        by_status[st] = by_status.get(st, 0) + 1

    return {
        "total_students": total_students,
        "average_gpa": round(sum(gpas) / total_students, 2),
        "highest_gpa": round(max(gpas), 2),
        "lowest_gpa": round(min(gpas), 2),
        "by_department": by_department,
        "by_year": by_year,
        "by_status": by_status,
    }


@router.get("/roll/{roll_number}", summary="Get a student by roll number")
async def get_student_by_roll(
    roll_number: str,
    collection: Any = Depends(get_student_collection),
):
    student = collection.find_one(
        {
            "roll_number": {"$regex": f"^{re.escape(roll_number.strip())}$", "$options": "i"},
            "is_deleted": False,
        }
    )
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student not found",
        )
    return serialize_student(student)


@router.get("/{student_id}", summary="Get a student by ID")
async def get_student(
    student_id: str,
    include_deleted: bool = Query(default=False),
    collection: Any = Depends(get_student_collection),
):
    student_object_id = _parse_object_id(student_id)
    student = _get_student_or_404(collection, student_object_id, include_deleted=include_deleted)
    return serialize_student(student)


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create a new student")
async def create_student(
    payload: StudentCreate,
    collection: Any = Depends(get_student_collection),
):
    _check_uniqueness(collection, roll_number=payload.roll_number, email=payload.email)
    doc = payload.to_document()
    resp = collection.insert_one(doc)
    created = collection.find_one({"_id": resp.inserted_id})
    return {
        "message": "Student created successfully",
        "student": serialize_student(created),
    }


@router.put("/{student_id}", summary="Replace a student record")
async def replace_student(
    student_id: str,
    payload: StudentCreate,
    collection: Any = Depends(get_student_collection),
):
    student_object_id = _parse_object_id(student_id)
    existing = _get_student_or_404(collection, student_object_id)

    _check_uniqueness(
        collection,
        roll_number=payload.roll_number,
        email=payload.email,
        exclude_id=student_object_id,
    )

    update_data = payload.model_dump()
    update_data["status"] = payload.status.value
    update_data["created_at"] = existing.get("created_at", int(datetime.now().timestamp()))
    update_data["updated_at"] = int(datetime.now().timestamp())
    update_data["is_deleted"] = False

    collection.update_one({"_id": student_object_id}, {"$set": update_data})
    updated = collection.find_one({"_id": student_object_id})
    return {
        "message": "Student updated successfully",
        "student": serialize_student(updated),
    }


@router.patch("/{student_id}", summary="Partially update a student record")
async def update_student(
    student_id: str,
    payload: StudentUpdate,
    collection: Any = Depends(get_student_collection),
):
    student_object_id = _parse_object_id(student_id)
    _get_student_or_404(collection, student_object_id)

    updates = payload.model_dump(exclude_unset=True, exclude_none=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No valid fields provided for update",
        )

    if "status" in updates and isinstance(updates["status"], StudentStatus):
        updates["status"] = updates["status"].value

    _check_uniqueness(
        collection,
        roll_number=updates.get("roll_number"),
        email=updates.get("email"),
        exclude_id=student_object_id,
    )

    updates["updated_at"] = int(datetime.now().timestamp())
    collection.update_one({"_id": student_object_id}, {"$set": updates})
    updated = collection.find_one({"_id": student_object_id})
    return {
        "message": "Student updated successfully",
        "student": serialize_student(updated),
    }


@router.post("/{student_id}/courses", summary="Enroll a student in a course")
async def enroll_course(
    student_id: str,
    payload: CourseEnrollment,
    collection: Any = Depends(get_student_collection),
):
    student_object_id = _parse_object_id(student_id)
    student = _get_student_or_404(collection, student_object_id)

    courses = list(student.get("courses", []))
    if any(c.lower() == payload.course.lower() for c in courses):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Student is already enrolled in '{payload.course}'",
        )

    courses.append(payload.course)
    collection.update_one(
        {"_id": student_object_id},
        {"$set": {"courses": courses, "updated_at": int(datetime.now().timestamp())}},
    )
    updated = collection.find_one({"_id": student_object_id})
    return {
        "message": f"Enrolled in '{payload.course}'",
        "student": serialize_student(updated),
    }


@router.delete("/{student_id}/courses/{course_name}", summary="Drop a course from a student")
async def drop_course(
    student_id: str,
    course_name: str,
    collection: Any = Depends(get_student_collection),
):
    student_object_id = _parse_object_id(student_id)
    student = _get_student_or_404(collection, student_object_id)

    courses = list(student.get("courses", []))
    remaining = [c for c in courses if c.lower() != course_name.strip().lower()]
    if len(remaining) == len(courses):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Course '{course_name}' not found for this student",
        )

    collection.update_one(
        {"_id": student_object_id},
        {"$set": {"courses": remaining, "updated_at": int(datetime.now().timestamp())}},
    )
    updated = collection.find_one({"_id": student_object_id})
    return {
        "message": f"Dropped '{course_name}'",
        "student": serialize_student(updated),
    }


@router.delete("/{student_id}", summary="Soft-delete or permanently delete a student")
async def delete_student(
    student_id: str,
    hard: bool = Query(default=False, description="Permanently delete the student record"),
    collection: Any = Depends(get_student_collection),
):
    student_object_id = _parse_object_id(student_id)
    _get_student_or_404(collection, student_object_id, include_deleted=hard)

    if hard:
        collection.delete_one({"_id": student_object_id})
        return {
            "message": "Student permanently deleted",
            "id": student_id,
        }

    collection.update_one(
        {"_id": student_object_id},
        {
            "$set": {
                "is_deleted": True,
                "updated_at": int(datetime.now().timestamp()),
            }
        },
    )
    return {
        "message": "Student deleted successfully",
        "id": student_id,
    }


@router.post("/{student_id}/restore", summary="Restore a soft-deleted student")
async def restore_student(
    student_id: str,
    collection: Any = Depends(get_student_collection),
):
    student_object_id = _parse_object_id(student_id)
    student = _get_student_or_404(collection, student_object_id, include_deleted=True)

    if not student.get("is_deleted", False):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Student is not deleted",
        )

    _check_uniqueness(
        collection,
        roll_number=student.get("roll_number"),
        email=student.get("email"),
        exclude_id=student_object_id,
    )

    collection.update_one(
        {"_id": student_object_id},
        {
            "$set": {
                "is_deleted": False,
                "updated_at": int(datetime.now().timestamp()),
            }
        },
    )
    restored = collection.find_one({"_id": student_object_id})
    return {
        "message": "Student restored successfully",
        "student": serialize_student(restored),
    }
