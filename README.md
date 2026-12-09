# Student Management App

A FastAPI + MongoDB Student Management backend with a **Flutter** frontend app (`flutter_app/`).

## Project Structure

- `main.py` — FastAPI application setup, CORS middleware, `/health`, and `/` API root
- `configuration.py` — MongoDB connection (`MONGODB_URI` / `MONGODB_DB` env vars with default fallback) and `get_student_collection` dependency
- `database/models.py` — Pydantic models (`StudentCreate`, `StudentUpdate`, `CourseEnrollment`, `StudentStatus`)
- `database/schema.py` — MongoDB document serializers (`serialize_student`, `serialize_students`)
- `routes/students.py` — All `/students` API endpoints
- `tests/test_students.py` — Automated backend API tests
- `flutter_app/` — Flutter frontend (`pubspec.yaml`, `lib/main.dart`, `lib/models/student.dart`, `lib/services/student_api_service.dart`, `lib/screens/`)

## Running the Backend (FastAPI)

```powershell
.\venv\Scripts\activate
uvicorn main:app --reload
```

- API Root: http://127.0.0.1:8000/
- Swagger API Docs: http://127.0.0.1:8000/docs

## Running the Frontend (Flutter)

```powershell
cd flutter_app
flutter pub get
flutter run
```

By default, `StudentApiService` connects to `http://10.0.2.2:8000` on Android emulators and `http://127.0.0.1:8000` on desktop/web/iOS. You can override it with:

```powershell
flutter run --dart-define=API_BASE_URL=http://YOUR_HOST:8000
```

## Running Backend Tests

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -v
```
"# FastApi" 
