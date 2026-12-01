
# Task Manager API

A task management API built with FastAPI and PostgreSQL.

## Features

- User registration and login
- Password hashing using bcrypt
- JWT authentication
- Role-based access control
- Admin: full access
- Secretary: read-only access to all data
- User: access to their own data
- Database migrations using Alembic

## Requirements

- Python 3.13
- PostgreSQL
- pip

## Installation

Clone the repository:

```bash
git clone https://github.com/yehudit5700/task-manager.git
cd FasrAPI-task_manager
```

Create a virtual environment:

```bash
python -m venv .venv
```

Activate it on Windows:

```bash
.venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Create a `.env` file in the project root and configure:

- DB_HOST
- DB_NAME
- DB_USER
- DB_PASSWORD
- DB_PORT
- JWT_SECRET_KEY

## Database

Create a PostgreSQL database named:

```text
task_manager
```

Run the migrations:

```bash
alembic upgrade head
```

For an existing database that has already been initialized with the baseline, do not stamp it again.

## Run the API

```bash
uvicorn main:app --reload
```

Swagger documentation:

http://127.0.0.1:8000/docs

## Authentication

Register a new user using:

POST /register

Login using:

POST /login

The login endpoint returns an access token.

In Swagger, click Authorize and enter the token using the Bearer authentication scheme.

All protected endpoints require a valid JWT.

## API Endpoints

### Users

- POST /register
- POST /login
- GET /users
- GET /users/{user_id}
- DELETE /users/{user_id}

### Projects

- POST /projects
- GET /projects
- GET /projects/{project_id}

### Tasks

- POST /tasks
- GET /tasks
- GET /tasks/{task_id}
- PUT /tasks/{task_id}
- DELETE /tasks/{task_id}

### Authentication test

- GET /protected

## Roles and Permissions

### Admin
Can access all users, projects and tasks, and perform administrative operations.

### Secretary
Can read all users, projects and tasks.
Cannot create, update or delete data.

### User
Can access and manage their own projects and tasks.
Cannot access another user's private data.

New registrations receive the user role by default.

## HTTP Status Codes

- 200: Successful request
- 201: Resource created
- 401: Missing, invalid or expired JWT
- 403: Authenticated user does not have permission
- 404: Resource not found
- 409: Email already registered
