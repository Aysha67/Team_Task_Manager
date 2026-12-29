# Task Manager API

A backend API built with **FastAPI**, **SQLAlchemy**, and **PostgreSQL** featuring JWT authentication, role-based access (Admin vs Member), and team task management.

## 1. Setup & Installation

1. **Clone the repository:**
   ```bash
   git clone <your-repo-url>
   cd <Task_manager>
   ```

2. **Create and activate virtual environment:**
   ```bash
   python -m venv env
   # Windows:
   env\Scripts\activate
   # Mac/Linux:
   source env/bin/activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure Environment Variables:**
   Create a `.env` file in the root directory and add:
   ```env
   DATABASE_URL=postgresql://user:ayesha.7@localhost/shop_db
   SECRET_KEY=786786
   ALGORITHM=HS256
   ```

## 2. Database Migration

Apply Alembic migrations to create the database tables:
```bash
alembic upgrade head
```

## 3. How to Run

Start the FastAPI development server:
```bash
uvicorn main:app --reload
```
Open your browser and go to: **`http://127.0.0:8000`** to test the API via Swagger UI.

## 4. How to Test

Run the test suite using `pytest`:
```bash
pytest
```
