from fastapi import FastAPI, HTTPException, Depends
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel
from typing import Optional
import psycopg2
import psycopg2.errors
from dotenv import load_dotenv
import os

from security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token,
)

load_dotenv()

app = FastAPI()

# קבלת הטוקן מכל בקשה מוגנת
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")


# ---------- פרטי חיבור למסד הנתונים ----------

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "database": os.getenv("DB_NAME", "task_manager"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD"),
    "port": int(os.getenv("DB_PORT", "5432")),
}


def get_connection():
    return psycopg2.connect(**DB_CONFIG)


# ---------- בדיקת הטוקן והמשתמש ----------

def get_current_user(token: str = Depends(oauth2_scheme)):
    payload = decode_access_token(token)

    if payload is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )

    user_id = payload.get("sub")

    if user_id is None:
        raise HTTPException(
            status_code=401,
            detail="Token does not contain user ID"
        )

    try:
        user_id = int(user_id)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=401,
            detail="Invalid user ID"
        )

    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            "SELECT id, role FROM users WHERE id = %s",
            (user_id,)
        )

        row = cur.fetchone()

    finally:
        cur.close()
        conn.close()

    if row is None:
        raise HTTPException(
            status_code=401,
            detail="User does not exist"
        )

    return {
        "id": row[0],
        "role": row[1]
    }


# ---------- מודלים ----------

class UserCreate(BaseModel):
    name: str
    email: str
    password: str


class UserResponse(BaseModel):
    id: int
    name: str
    email: str


class ProjectCreate(BaseModel):
    name: str
    description: Optional[str] = None


class TaskCreate(BaseModel):
    title: str
    description: Optional[str] = None
    status: str = "todo"
    priority: str = "medium"
    user_id: Optional[int] = None
    project_id: Optional[int] = None


class TaskUpdate(BaseModel):
    status: Optional[str] = None
    priority: Optional[str] = None
    user_id: Optional[int] = None
    project_id: Optional[int] = None


# ================= משתמשים =================

# הרשמה
@app.post("/register", response_model=UserResponse, status_code=201)
def register(user: UserCreate):

    hashed = hash_password(user.password)

    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            """
            INSERT INTO users (name, email, password_hash)
            VALUES (%s, %s, %s)
            RETURNING id
            """,
            (user.name, user.email, hashed),
        )

        user_id = cur.fetchone()[0]

        conn.commit()

    except psycopg2.errors.UniqueViolation:
        conn.rollback()

        raise HTTPException(
            status_code=409,
            detail="האימייל כבר רשום"
        )

    finally:
        cur.close()
        conn.close()

    return {
        "id": user_id,
        "name": user.name,
        "email": user.email
    }


# התחברות
@app.post("/login")
def login(user: OAuth2PasswordRequestForm = Depends()):

    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            "SELECT id, password_hash FROM users WHERE email = %s",
            (user.username,),
        )

        row = cur.fetchone()

    finally:
        cur.close()
        conn.close()

    if row is None:
        raise HTTPException(
            status_code=401,
            detail="Email or password incorrect"
        )

    user_id = row[0]
    hashed_password = row[1]

    if not verify_password(user.password, hashed_password):
        raise HTTPException(
            status_code=401,
            detail="Email or password incorrect"
        )

    access_token = create_access_token({
        "sub": str(user_id)
    })

    return {
        "access_token": access_token,
        "token_type": "bearer",
    }


# כל הקריאות מכאן והלאה דורשות JWT


# ================= הצגת משתמשים =================

@app.get("/users")
def get_users(current_user: dict = Depends(get_current_user)):

    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            "SELECT id, name, email FROM users"
        )

        rows = cur.fetchall()

    finally:
        cur.close()
        conn.close()

    return [
        {
            "id": row[0],
            "name": row[1],
            "email": row[2]
        }
        for row in rows
    ]


@app.get("/users/{user_id}")
def get_user(
    user_id: int,
    current_user: dict = Depends(get_current_user)
):

    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            "SELECT id, name, email FROM users WHERE id = %s",
            (user_id,),
        )

        row = cur.fetchone()

    finally:
        cur.close()
        conn.close()

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="לא נמצא"
        )

    return {
        "id": row[0],
        "name": row[1],
        "email": row[2]
    }


@app.delete("/users/{user_id}")
def delete_user(
    user_id: int,
    current_user: dict = Depends(get_current_user)
):

    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            "DELETE FROM users WHERE id = %s",
            (user_id,)
        )

        conn.commit()

        deleted = cur.rowcount

    finally:
        cur.close()
        conn.close()

    if deleted == 0:
        raise HTTPException(
            status_code=404,
            detail="לא נמצא"
        )

    return {
        "message": "נמחק"
    }


# ================= פרויקטים =================

@app.post("/projects", status_code=201)
def create_project(
    project: ProjectCreate,
    current_user: dict = Depends(get_current_user)
):

    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            """
            INSERT INTO projects (name, description)
            VALUES (%s, %s)
            RETURNING id
            """,
            (project.name, project.description),
        )

        project_id = cur.fetchone()[0]

        conn.commit()

    finally:
        cur.close()
        conn.close()

    return {
        "id": project_id,
        "message": "פרויקט נוצר"
    }


@app.get("/projects")
def get_projects(
    current_user: dict = Depends(get_current_user)
):

    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            "SELECT id, name, description FROM projects"
        )

        rows = cur.fetchall()

    finally:
        cur.close()
        conn.close()

    return [
        {
            "id": row[0],
            "name": row[1],
            "description": row[2]
        }
        for row in rows
    ]


@app.get("/projects/{project_id}")
def get_project(
    project_id: int,
    current_user: dict = Depends(get_current_user)
):

    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            """
            SELECT id, name, description
            FROM projects
            WHERE id = %s
            """,
            (project_id,),
        )

        row = cur.fetchone()

    finally:
        cur.close()
        conn.close()

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="לא נמצא"
        )

    return {
        "id": row[0],
        "name": row[1],
        "description": row[2]
    }


# ================= משימות =================

@app.post("/tasks", status_code=201)
def create_task(
    task: TaskCreate,
    current_user: dict = Depends(get_current_user)
):

    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            """
            INSERT INTO tasks
                (title, description, status, priority, user_id, project_id)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                task.title,
                task.description,
                task.status,
                task.priority,
                task.user_id,
                task.project_id,
            ),
        )

        task_id = cur.fetchone()[0]

        conn.commit()

    finally:
        cur.close()
        conn.close()

    return {
        "id": task_id,
        "message": "משימה נוצרה"
    }


@app.get("/tasks")
def get_tasks(
    current_user: dict = Depends(get_current_user)
):

    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            """
            SELECT id, title, status, priority, user_id, project_id
            FROM tasks
            """
        )

        rows = cur.fetchall()

    finally:
        cur.close()
        conn.close()

    return [
        {
            "id": row[0],
            "title": row[1],
            "status": row[2],
            "priority": row[3],
            "user_id": row[4],
            "project_id": row[5],
        }
        for row in rows
    ]


@app.get("/tasks/{task_id}")
def get_task(
    task_id: int,
    current_user: dict = Depends(get_current_user)
):

    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            """
            SELECT id, title, status, priority, user_id, project_id
            FROM tasks
            WHERE id = %s
            """,
            (task_id,),
        )

        row = cur.fetchone()

    finally:
        cur.close()
        conn.close()

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="לא נמצא"
        )

    return {
        "id": row[0],
        "title": row[1],
        "status": row[2],
        "priority": row[3],
        "user_id": row[4],
        "project_id": row[5],
    }


@app.put("/tasks/{task_id}")
def update_task(
    task_id: int,
    task: TaskUpdate,
    current_user: dict = Depends(get_current_user)
):

    # מעדכנים רק שדות שנשלחו בבקשה
    update_data = task.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=400,
            detail="לא נשלחו נתונים לעדכון"
        )

    allowed_fields = {
        "status",
        "priority",
        "user_id",
        "project_id"
    }

    fields = [
        field for field in update_data
        if field in allowed_fields
    ]

    set_clause = ", ".join(
        f"{field} = %s" for field in fields
    )

    values = [update_data[field] for field in fields]
    values.append(task_id)

    conn = get_connection()
    cur = conn.cursor()

    try:
        query = f"""
            UPDATE tasks
            SET {set_clause}
            WHERE id = %s
        """

        cur.execute(query, values)

        conn.commit()

        updated = cur.rowcount

    finally:
        cur.close()
        conn.close()

    if updated == 0:
        raise HTTPException(
            status_code=404,
            detail="לא נמצא"
        )

    return {
        "message": "עודכן"
    }


@app.delete("/tasks/{task_id}")
def delete_task(
    task_id: int,
    current_user: dict = Depends(get_current_user)
):

    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            "DELETE FROM tasks WHERE id = %s",
            (task_id,)
        )

        conn.commit()

        deleted = cur.rowcount

    finally:
        cur.close()
        conn.close()

    if deleted == 0:
        raise HTTPException(
            status_code=404,
            detail="לא נמצא"
        )

    return {
        "message": "נמחק"
    }


# ================= בדיקת טוקן =================

@app.get("/protected")
def protected_route(
    current_user: dict = Depends(get_current_user)
):

    return {
        "message": f"Hello user {current_user['id']}",
        "role": current_user["role"]
    }