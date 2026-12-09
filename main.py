from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routes.students import router as students_router

app = FastAPI(
    title="Student Management App",
    description="FastAPI + MongoDB Student Management System with CRUD, filtering, course enrollment, and analytics.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(students_router)


@app.get("/", tags=["System"], summary="API Root")
async def root():
    return {
        "message": "Student Management API is running",
        "docs": "/docs",
        "health": "/health",
        "students": "/students",
    }


@app.get("/health", tags=["System"], summary="Health check")
async def health_check():
    return {"status": "ok", "service": "student-management-app"}
