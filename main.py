import time
from typing import Optional
from datetime import date
import traceback
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Depends, Form, status, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse,PlainTextResponse
from fastapi.templating import Jinja2Templates
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload,joinedload
from jose import jwt, JWTError
from database import get_db
from database import engine, Base, get_db
from models import User, Workspace, Task, Project, Comment 
import auth
import workspaces
import tasks
import models
from logger import logger
from sqlalchemy import func
from fastapi import Query


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("App is starting and database tables checking...")
    
    yield
    logger.info("App is closing.")


app = FastAPI(
    title="Team Task Manager",
    lifespan=lifespan
)

templates = Jinja2Templates(directory="templates")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API Routers
app.include_router(auth.router, prefix="/api/v1")
app.include_router(workspaces.router, prefix="/api/v1")
app.include_router(tasks.router, prefix="/api/v1")


# Helper: Get current user from cookie
async def get_web_user(request: Request, db: AsyncSession):
    token = request.cookies.get("access_token")

    if not token:
        return None

    try:
        payload = jwt.decode(
            token,
            auth.SECRET_KEY,
            algorithms=[auth.ALGORITHM]
        )
        username = payload.get("sub")
        result = await db.execute(
            select(User).where(User.username == username)
        )
        return result.scalars().first()

    except JWTError as e:
        logger.warning(f"Invalid or expired JWT token recevied: {e}")
        return None


# --- Jinja2 Web Routes ---

@app.get("/", response_class=HTMLResponse)
async def home(
    request: Request,
    # Filters
    task_status: Optional[str] = None,
    assignee_id: Optional[str] = None,
    due_date: Optional[str] = None,
    search: Optional[str] = None,
    # Pagination
    page: int = Query(1, ge=1),
    limit: int = Query(2, ge=1),
    db: AsyncSession = Depends(get_db)
):
    try:
        user = await get_web_user(request, db)

        if not user:
            return RedirectResponse(
                url="/login",
                status_code=status.HTTP_302_FOUND
            )

        ws_res = await db.execute(select(Workspace))

        # 1. Base query
        task_query = select(Task).options(
            joinedload(Task.project).joinedload(Project.owner),
            joinedload(Task.assignee),
            selectinload(Task.comments).joinedload(Comment.author)
        )

        if user.role != "admin":
            task_query = (
                task_query
                .join(Task.project)
                .join(Project.members)
                .where(User.id == user.id)
            )

        if task_status:
            task_query = task_query.where(Task.status == task_status)

        if assignee_id and assignee_id.isdigit():
            task_query = task_query.where(Task.assignee_id == int(assignee_id))

        if due_date:
            parsed_date = date.fromisoformat(due_date)
            task_query = task_query.where(func.date(Task.due_date) == parsed_date)

        if search:
            task_query = task_query.where(Task.title.ilike(f"%{search}%"))

        count_query = select(func.count(func.distinct(Task.id))).select_from(task_query.subquery())
        total_tasks = await db.scalar(count_query) or 0
        total_pages = (total_tasks + limit - 1) // limit

        offset = (page - 1) * limit
        task_query = task_query.order_by(Task.id.desc()).offset(offset).limit(limit)

        task_res = await db.execute(task_query)
        tasks = task_res.unique().scalars().all()

        # --- NAYA CODE: Projects bhi sirf member/admin ko dikhayein ---
        proj_query = select(Project).options(
            selectinload(Project.members),
            joinedload(Project.owner)
        )
        if user.role != "admin":
            proj_query = proj_query.join(Project.members).where(User.id == user.id)

        proj_res = await db.execute(proj_query)
        projects = proj_res.unique().scalars().all()

        users_res = await db.execute(select(User))

        return templates.TemplateResponse(
            request=request,
            name="dashboard.html",
            context={
                "user": user,
                "workspaces": ws_res.scalars().all(),
                "tasks": tasks,
                "projects": projects,
                "all_users": users_res.scalars().all(),
                # Filter values
                "selected_status": task_status or "",
                "selected_assignee": assignee_id or "",
                "selected_due_date": due_date or "",
                "search_query": search or "",
                # Pagination values
                "page": page,
                "total_pages": total_pages,
                "total_tasks": total_tasks,
            }
        )
    except Exception:
        err = traceback.format_exc()
        logger.error(f"Dashboard Error:\n{err}")
        return PlainTextResponse(err, status_code=500)



@app.get("/signup", response_class=HTMLResponse)
async def signup_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="signup.html"
    )

@app.post("/signup")
async def signup_submit(
    request: Request,
    username: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    role: str = Form("member"),
    db: AsyncSession = Depends(get_db)
):
    res = await db.execute(
        select(User).where(
            (User.email == email) |
            (User.username == username)
        )
    )

    if res.scalars().first():
        logger.warning(f"Signup fail: Username '{username}' ya Email '{email}' already exist.")
        return templates.TemplateResponse(
            request=request,
            name="signup.html",
            context={
                "error": "Username ya Email already exist"
            }
        )

    new_user = User(
        username=username,
        email=email,
        hashed_password=auth.hash_password(password),
        role=role
    )

    db.add(new_user)
    await db.commit()
    logger.info(f"New user registered: '{username}' (Role: {role})")

    return RedirectResponse(
        url="/login",
        status_code=status.HTTP_302_FOUND
    )


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={}
    )


@app.post("/login")
async def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: AsyncSession = Depends(get_db)
):
    res = await db.execute(
        select(User).where(User.username == username)
    )
    user = res.scalars().first()

    if not user or not auth.verify_password(
        password,
        user.hashed_password
    ):
        logger.warning(f"Failed login attempt for username: '{username}'")
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={
                "error": "Wrong username or password"
            }
        )

    token = auth.create_access_token(
        data={"sub": user.username, "role": user.role}
    )

    response = RedirectResponse(
        url="/",
        status_code=status.HTTP_302_FOUND
    )
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True
    )

    logger.info(f"User '{user.username}' login successfully.")
    return response


@app.get("/logout")
async def logout():
    logger.info("One user logged out.")
    response = RedirectResponse(
        url="/login",
        status_code=status.HTTP_302_FOUND
    )
    response.delete_cookie("access_token")
    return response


@app.post("/web/workspaces")
async def web_create_workspace(
    request: Request,
    name: str = Form(...),
    db: AsyncSession = Depends(get_db)
):
    user = await get_web_user(request, db)

    if user:
        db.add(Workspace(name=name, owner_id=user.id))
        await db.commit()
        logger.info(f"User '{user.username}'  workspace '{name}' created.")

    return RedirectResponse(
        url="/",
        status_code=status.HTTP_302_FOUND
    )


@app.post("/web/projects")
async def web_create_project(
    request: Request,
    name: str = Form(...),
    description: str = Form(""),
    workspace_id: int = Form(...),
    db: AsyncSession = Depends(get_db)
):
    user = await get_web_user(request, db)

    if user:
        new_project = Project(
            name=name,
            description=description,
            workspace_id=workspace_id,
            owner_id=user.id
        )
        new_project.members.append(user)
        db.add(new_project)
        await db.commit()
        logger.info(f"User '{user.username}' project '{name}' create.")

    return RedirectResponse(
        url="/",
        status_code=status.HTTP_302_FOUND
    )


@app.post("/web/projects/add-member")
async def web_add_project_member(
    request: Request,
    project_id: int = Form(...),
    user_id: int = Form(...),
    db: AsyncSession = Depends(get_db)
):
    current_user = await get_web_user(request, db)
    if not current_user:
        return RedirectResponse(
            url="/login",
            status_code=status.HTTP_302_FOUND
        )

    proj_res = await db.execute(
        select(Project).options(selectinload(Project.members)).where(Project.id == project_id)
    )
    project = proj_res.scalars().first()

    user_res = await db.execute(select(User).where(User.id == user_id))
    member_to_add = user_res.scalars().first()

    if project and member_to_add:
        if member_to_add not in project.members:
            project.members.append(member_to_add)
            await db.commit()
            logger.info(f"User '{member_to_add.username}'  add to  '{project.name}' project.")
        else:
            logger.warning(f"User '{member_to_add.username}' already a part '{project.name}' member.")

    return RedirectResponse(
        url="/",
        status_code=status.HTTP_302_FOUND
    )


@app.post("/web/tasks")
async def web_create_task(
    request: Request,
    title: str = Form(...),
    description: str = Form(""),
    project_id: int = Form(...),
    assignee_id: Optional[str] = Form(None),
    status_val: str = Form("pending", alias="status"),
    priority: str = Form("medium"),
    due_date: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db)
):
    user = await get_web_user(request, db)

    if user:
        parsed_assignee = int(assignee_id) if assignee_id and assignee_id.strip() else None
        parsed_date = date.fromisoformat(due_date) if due_date and due_date.strip() else None

        new_task = Task(
            title=title,
            description=description,
            project_id=project_id,
            assignee_id=parsed_assignee,
            status=status_val,
            priority=priority,
            due_date=parsed_date
        )
        db.add(new_task)
        await db.commit()
        logger.info(f"User '{user.username}'  task '{title}' project ID {project_id}  added.")

    return RedirectResponse(
        url="/",
        status_code=status.HTTP_302_FOUND
    )


@app.post("/web/tasks/{task_id}/status")
async def web_update_task_status(
    task_id: int,
    new_status: str = Form(...),
    db: AsyncSession = Depends(get_db)
):
    res = await db.execute(select(Task).where(Task.id == task_id))
    task = res.scalars().first()

    if task:
        task.status = new_status
        await db.commit()
        logger.info(f"Task ID {task_id} status '{new_status}' kar diya gaya.")

    return RedirectResponse(
        url="/",
        status_code=status.HTTP_302_FOUND
    )



@app.post("/web/tasks/{task_id}/complete")
async def web_complete_task(
    task_id: int,
    db: AsyncSession = Depends(get_db)
):
    res = await db.execute(
        select(Task).where(Task.id == task_id)
    )
    task = res.scalars().first()

    if task:
        task.status = "completed"
        await db.commit()
        logger.info(f"Task ID {task_id} completed.")

    return RedirectResponse(
        url="/",
        status_code=status.HTTP_302_FOUND
    )


@app.post("/web/tasks/{task_id}/delete")
async def web_delete_task(
    task_id: int,
    db: AsyncSession = Depends(get_db)
):
    res = await db.execute(
        select(Task).where(Task.id == task_id)
    )
    task = res.scalars().first()

    if task:
        await db.delete(task)
        await db.commit()
        logger.info(f"Task ID {task_id} delete kar diya gaya.")

    return RedirectResponse(
        url="/",
        status_code=status.HTTP_302_FOUND
    )

@app.post("/web/tasks/{task_id}/comments")
async def add_task_comment(
    task_id: int,
    content: str = Form(...),
    db: AsyncSession = Depends(get_db)
):
    if content.strip():
        new_comment = models.Comment(
            content=content.strip(),
            task_id=task_id,
            user_id=1  
        )
        db.add(new_comment)
        await db.commit()
    return RedirectResponse(url="/dashboard", status_code=303)
@app.get("/projects/{project_id}/tasks")
async def view_project_tasks(
    project_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    user = await get_web_user(request, db)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    result = await db.execute(
        select(Project)
        .options(selectinload(Project.members), selectinload(Project.tasks))
        .where(Project.id == project_id)
    )
    project = result.scalar_one_or_none()

    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    is_member = any(member.id == user.id for member in project.members)
    if not is_member and user.role != "admin":
        raise HTTPException(status_code=403, detail="Only project members see the tasks")

    return project.tasks


@app.post("/projects/{project_id}/delete")
async def delete_project(
    project_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    user = await get_web_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=302)

    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admin can delete the tasks")

    result = await db.execute(select(Project).where(Project.id == project_id))
    project = result.scalar_one_or_none()

    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    await db.delete(project)
    await db.commit()
    return RedirectResponse(url="/", status_code=303)
