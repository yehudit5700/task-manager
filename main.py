
from fastapi import FastAPI, HTTPException, Depends
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel
from typing import Optional
import psycopg2

from db import get_connection
from security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token,
)

app = FastAPI(title="Task Manager API")

from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")


# ================= מודלים =================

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
    owner_id: Optional[int] = None


class TaskCreate(BaseModel):
    title: str
    description: Optional[str] = None
    status: str = "todo"
    priority: str = "medium"
    user_id: Optional[int] = None
    project_id: Optional[int] = None


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[str] = None
    user_id: Optional[int] = None
    project_id: Optional[int] = None


# ================= חיבור ואימות =================

def get_current_user(token: str = Depends(oauth2_scheme)):
    payload = decode_access_token(token)

    if payload is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )

    user_id = payload.get("sub")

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


def require_admin(current_user):
    if current_user["role"] != "admin":
        raise HTTPException(
            status_code=403,
            detail="Admin permission required"
        )


def block_secretary(current_user):
    if current_user["role"] == "secretary":
        raise HTTPException(
            status_code=403,
            detail="Secretary has read-only access"
        )


def check_project_owner(project_id, user_id):
    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            "SELECT owner_id FROM projects WHERE id = %s",
            (project_id,)
        )
        row = cur.fetchone()
    finally:
        cur.close()
        conn.close()

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    if row[0] != user_id:
        raise HTTPException(
            status_code=403,
            detail="You do not have access to this project"
        )


# ================= הרשמה והתחברות =================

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
            (user.name, user.email, hashed)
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


@app.post("/login")
def login(user: OAuth2PasswordRequestForm = Depends()):
    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            """
            SELECT id, password_hash
            FROM users
            WHERE email = %s
            """,
            (user.username,)
        )
        row = cur.fetchone()
    finally:
        cur.close()
        conn.close()

    if row is None or not verify_password(user.password, row[1]):
        raise HTTPException(
            status_code=401,
            detail="Email or password incorrect"
        )

    access_token = create_access_token({
        "sub": str(row[0])
    })

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }


# ================= משתמשים =================

@app.get("/users")
def get_users(current_user: dict = Depends(get_current_user)):
    conn = get_connection()
    cur = conn.cursor()

    try:
        if current_user["role"] in ("admin", "secretary"):
            cur.execute(
                "SELECT id, name, email FROM users ORDER BY id"
            )
        else:
            cur.execute(
                """
                SELECT id, name, email
                FROM users
                WHERE id = %s
                """,
                (current_user["id"],)
            )

        rows = cur.fetchall()
    finally:
        cur.close()
        conn.close()

    return [
        {"id": row[0], "name": row[1], "email": row[2]}
        for row in rows
    ]


@app.get("/users/{user_id}")
def get_user(
    user_id: int,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] == "user" and user_id != current_user["id"]:
        raise HTTPException(
            status_code=403,
            detail="You can only access your own user data"
        )

    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            "SELECT id, name, email FROM users WHERE id = %s",
            (user_id,)
        )
        row = cur.fetchone()
    finally:
        cur.close()
        conn.close()

    if row is None:
        raise HTTPException(status_code=404, detail="User not found")

    return {"id": row[0], "name": row[1], "email": row[2]}


@app.delete("/users/{user_id}")
def delete_user(
    user_id: int,
    current_user: dict = Depends(get_current_user)
):
    require_admin(current_user)

    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            "DELETE FROM users WHERE id = %s",
            (user_id,)
        )
        deleted = cur.rowcount
        conn.commit()
    finally:
        cur.close()
        conn.close()

    if deleted == 0:
        raise HTTPException(status_code=404, detail="User not found")

    return {"message": "User deleted"}


# ================= פרויקטים =================

@app.post("/projects", status_code=201)
def create_project(
    project: ProjectCreate,
    current_user: dict = Depends(get_current_user)
):
    block_secretary(current_user)

    if current_user["role"] == "user":
        owner_id = current_user["id"]
    else:
        owner_id = project.owner_id

    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            """
            INSERT INTO projects (name, description, owner_id)
            VALUES (%s, %s, %s)
            RETURNING id
            """,
            (project.name, project.description, owner_id)
        )
        project_id = cur.fetchone()[0]
        conn.commit()
    finally:
        cur.close()
        conn.close()

    return {
        "id": project_id,
        "message": "Project created"
    }


@app.get("/projects")
def get_projects(current_user: dict = Depends(get_current_user)):
    conn = get_connection()
    cur = conn.cursor()

    try:
        if current_user["role"] in ("admin", "secretary"):
            cur.execute(
                """
                SELECT id, name, description, owner_id
                FROM projects
                ORDER BY id
                """
            )
        else:
            cur.execute(
                """
                SELECT id, name, description, owner_id
                FROM projects
                WHERE owner_id = %s
                ORDER BY id
                """,
                (current_user["id"],)
            )

        rows = cur.fetchall()
    finally:
        cur.close()
        conn.close()

    return [
        {
            "id": row[0],
            "name": row[1],
            "description": row[2],
            "owner_id": row[3]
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
            SELECT id, name, description, owner_id
            FROM projects
            WHERE id = %s
            """,
            (project_id,)
        )
        row = cur.fetchone()
    finally:
        cur.close()
        conn.close()

    if row is None:
        raise HTTPException(status_code=404, detail="Project not found")

    if current_user["role"] == "user" and row[3] != current_user["id"]:
        raise HTTPException(
            status_code=403,
            detail="You do not have access to this project"
        )

    return {
        "id": row[0],
        "name": row[1],
        "description": row[2],
        "owner_id": row[3]
    }


# ================= משימות =================

@app.post("/tasks", status_code=201)
def create_task(
    task: TaskCreate,
    current_user: dict = Depends(get_current_user)
):
    block_secretary(current_user)

    if current_user["role"] == "user":
        if task.user_id is not None and task.user_id != current_user["id"]:
            raise HTTPException(
                status_code=403,
                detail="You can only create tasks for yourself"
            )

        assigned_user_id = current_user["id"]

        if task.project_id is not None:
            check_project_owner(task.project_id, current_user["id"])
    else:
        assigned_user_id = task.user_id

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
                assigned_user_id,
                task.project_id
            )
        )
        task_id = cur.fetchone()[0]
        conn.commit()
    finally:
        cur.close()
        conn.close()

    return {"id": task_id, "message": "Task created"}


@app.get("/tasks")
def get_tasks(current_user: dict = Depends(get_current_user)):
    conn = get_connection()
    cur = conn.cursor()

    try:
        if current_user["role"] in ("admin", "secretary"):
            cur.execute(
                """
                SELECT id, title, description, status, priority,
                       user_id, project_id
                FROM tasks
                ORDER BY id
                """
            )
        else:
            cur.execute(
                """
                SELECT id, title, description, status, priority,
                       user_id, project_id
                FROM tasks
                WHERE user_id = %s
                ORDER BY id
                """,
                (current_user["id"],)
            )

        rows = cur.fetchall()
    finally:
        cur.close()
        conn.close()

    return [
        {
            "id": row[0],
            "title": row[1],
            "description": row[2],
            "status": row[3],
            "priority": row[4],
            "user_id": row[5],
            "project_id": row[6]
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
            SELECT id, title, description, status, priority,
                   user_id, project_id
            FROM tasks
            WHERE id = %s
            """,
            (task_id,)
        )
        row = cur.fetchone()
    finally:
        cur.close()
        conn.close()

    if row is None:
        raise HTTPException(status_code=404, detail="Task not found")

    if current_user["role"] == "user" and row[5] != current_user["id"]:
        raise HTTPException(
            status_code=403,
            detail="You do not have access to this task"
        )

    return {
        "id": row[0],
        "title": row[1],
        "description": row[2],
        "status": row[3],
        "priority": row[4],
        "user_id": row[5],
        "project_id": row[6]
    }


@app.put("/tasks/{task_id}")
def update_task(
    task_id: int,
    task: TaskUpdate,
    current_user: dict = Depends(get_current_user)
):
    block_secretary(current_user)

    update_data = task.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=400,
            detail="No data provided for update"
        )

    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            "SELECT user_id, project_id FROM tasks WHERE id = %s",
            (task_id,)
        )
        existing_task = cur.fetchone()

        if existing_task is None:
            raise HTTPException(status_code=404, detail="Task not found")

        if current_user["role"] == "user":
            if existing_task[0] != current_user["id"]:
                raise HTTPException(
                    status_code=403,
                    detail="You can only update your own tasks"
                )

            if "user_id" in update_data and update_data["user_id"] != current_user["id"]:
                raise HTTPException(
                    status_code=403,
                    detail="You cannot assign a task to another user"
                )

            if update_data.get("project_id") is not None:
                cur.execute(
                    "SELECT owner_id FROM projects WHERE id = %s",
                    (update_data["project_id"],)
                )
                project = cur.fetchone()

                if project is None:
                    raise HTTPException(
                        status_code=404,
                        detail="Project not found"
                    )

                if project[0] != current_user["id"]:
                    raise HTTPException(
                        status_code=403,
                        detail="You cannot use another user's project"
                    )

        allowed_fields = {
            "title", "description", "status", "priority",
            "user_id", "project_id"
        }

        fields = [field for field in update_data if field in allowed_fields]

        set_clause = ", ".join(f"{field} = %s" for field in fields)
        values = [update_data[field] for field in fields]
        values.append(task_id)

        cur.execute(
            f"UPDATE tasks SET {set_clause} WHERE id = %s",
            values
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()

    return {"message": "Task updated"}


@app.delete("/tasks/{task_id}")
def delete_task(
    task_id: int,
    current_user: dict = Depends(get_current_user)
):
    block_secretary(current_user)

    conn = get_connection()
    cur = conn.cursor()

    try:
        if current_user["role"] == "admin":
            cur.execute(
                "DELETE FROM tasks WHERE id = %s",
                (task_id,)
            )
        else:
            cur.execute(
                "DELETE FROM tasks WHERE id = %s AND user_id = %s",
                (task_id, current_user["id"])
            )

        deleted = cur.rowcount
        conn.commit()
    finally:
        cur.close()
        conn.close()

    if deleted == 0:
        raise HTTPException(
            status_code=404,
            detail="Task not found or you do not have permission"
        )

    return {"message": "Task deleted"}


# ================= בדיקת טוקן =================

@app.get("/protected")
def protected_route(current_user: dict = Depends(get_current_user)):
    return {
        "message": f"Hello user {current_user['id']}",
        "role": current_user["role"]
    }
