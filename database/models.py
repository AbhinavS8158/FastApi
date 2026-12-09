from datetime import datetime
from enum import Enum
import re
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator


EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


class StudentStatus(str, Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    GRADUATED = "graduated"
    SUSPENDED = "suspended"


def _validate_email_value(value: str) -> str:
    cleaned = value.strip().lower()
    if not EMAIL_REGEX.match(cleaned):
        raise ValueError("Invalid email address format")
    return cleaned


def _validate_non_empty_text(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} cannot be empty")
    return cleaned


def _normalize_courses(courses: List[str]) -> List[str]:
    seen = set()
    normalized: List[str] = []
    for course in courses:
        item = course.strip()
        if item and item.lower() not in seen:
            seen.add(item.lower())
            normalized.append(item)
    return normalized


class StudentCreate(BaseModel):
    roll_number: str = Field(..., min_length=1, max_length=32, examples=["CS2026-001"])
    first_name: str = Field(..., min_length=1, max_length=60, examples=["Aarav"])
    last_name: str = Field(..., min_length=1, max_length=60, examples=["Sharma"])
    email: str = Field(..., examples=["aarav.sharma@university.edu"])
    age: int = Field(..., ge=5, le=100, examples=[20])
    department: str = Field(..., min_length=1, max_length=80, examples=["Computer Science"])
    year: int = Field(..., ge=1, le=8, examples=[2])
    gpa: float = Field(default=0.0, ge=0.0, le=4.0, examples=[3.75])
    phone: Optional[str] = Field(default=None, max_length=25, examples=["+91-9876543210"])
    address: Optional[str] = Field(default=None, max_length=250, examples=["12 Campus Road"])
    courses: List[str] = Field(default_factory=list, examples=[["Data Structures", "Databases"]])
    status: StudentStatus = Field(default=StudentStatus.ACTIVE)

    @field_validator("roll_number", "first_name", "last_name", "department")
    @classmethod
    def validate_required_strings(cls, v: str, info) -> str:
        return _validate_non_empty_text(v, info.field_name)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        return _validate_email_value(v)

    @field_validator("courses")
    @classmethod
    def validate_courses(cls, v: List[str]) -> List[str]:
        return _normalize_courses(v)

    def to_document(self) -> dict:
        now = int(datetime.now().timestamp())
        data = self.model_dump()
        data["status"] = self.status.value
        data["is_deleted"] = False
        data["created_at"] = now
        data["updated_at"] = now
        return data


class StudentUpdate(BaseModel):
    roll_number: Optional[str] = Field(default=None, min_length=1, max_length=32)
    first_name: Optional[str] = Field(default=None, min_length=1, max_length=60)
    last_name: Optional[str] = Field(default=None, min_length=1, max_length=60)
    email: Optional[str] = None
    age: Optional[int] = Field(default=None, ge=5, le=100)
    department: Optional[str] = Field(default=None, min_length=1, max_length=80)
    year: Optional[int] = Field(default=None, ge=1, le=8)
    gpa: Optional[float] = Field(default=None, ge=0.0, le=4.0)
    phone: Optional[str] = Field(default=None, max_length=25)
    address: Optional[str] = Field(default=None, max_length=250)
    courses: Optional[List[str]] = None
    status: Optional[StudentStatus] = None

    @field_validator("roll_number", "first_name", "last_name", "department")
    @classmethod
    def validate_optional_strings(cls, v: Optional[str], info) -> Optional[str]:
        if v is None:
            return None
        return _validate_non_empty_text(v, info.field_name)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _validate_email_value(v)

    @field_validator("courses")
    @classmethod
    def validate_courses(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if v is None:
            return None
        return _normalize_courses(v)


class CourseEnrollment(BaseModel):
    course: str = Field(..., min_length=1, max_length=100, examples=["Operating Systems"])

    @field_validator("course")
    @classmethod
    def validate_course(cls, v: str) -> str:
        return _validate_non_empty_text(v, "course")
