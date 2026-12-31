from fastmcp import FastMCP
from typing import Literal,Annotated
from pathlib import Path
from pydantic import BaseModel
from datetime import datetime, timezone
from fastmcp.exceptions import ToolError
from uuid import uuid4
import json
import threading

mcp = FastMCP(
    name="Todos",
    instructions=(
        "A simple todo list. USe create_todo, get_todos, list_todo"
        "update_todo, delete_todo to manage your todos"
    )
)

Status = Literal["pending","completed","deleted"]

STORE_PATH = Path(__file__).with_name("todos.json")

_lock = threading.Lock()


class Todo(BaseModel):
    id: str
    title: str
    description: str
    status: Status = "pending"
    created_at: str
    updated_at: str

def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()

def _load() -> dict[str,Todo]:
    if not STORE_PATH.exists():
        return {}
    raw = json.loads(STORE_PATH.read_text() or "[]")

    return {item["id"]: Todo.model_validate(item) for item in raw}

def _get_or_raise(todo_id: str) -> tuple[dict[str,Todo],Todo]:
    todos = _load()
    todo = todos.get(todo_id)
    if todo is None:
        raise ValueError(f"Todo with TodoId {todo_id} not found")
    return todos,todo


def _save(todos: dict[str,Todo])-> None : 
    STORE_PATH.write_text(
        json.dumps([todo.model_dump() for todo in todos.values()],indent=2) + "\n"
    )

@mcp.tool
def create_todo(
    title: Annotated[str,"Short title of the todo"],
    description: Annotated[str, "Optional description of the todo"]="",
    status: Annotated[Status,"pending,completed,deleted"]="pending"
) -> Todo | None :
    """ Create a Todo and return it"""
    title = title.strip()
    if title is None:
        raise ToolError("Title cannot be empty")
    
    now = _now()
    todo = Todo(
        id=uuid4().hex[:8],
        title=title,
        description=description,
        status=status,
        created_at=now,
        updated_at=now
     )

    with _lock:
        todos = _load()
        todos[todo.id] = todo
        _save(todos)
    
    return todo

@mcp.tool
def list_todos(status: 
    Annotated[Status | None,"pending, completed, deleted or None to list all"] = None) -> list[Todo]:
    """List todos, newest first. Optionally filter by status. """

    with _lock:
        todos = list(_load().values())
    
    if status is not None:
        todos = [todo for todo in todos if todo.status == status]
    todos.sort(key=lambda todo:todo.created_at,reverse=True)
    return todos


@mcp.tool
def get_todo(todo_id:Annotated[str,"The id of the todo to get"]) -> Todo | None:
    with _lock :
        _,todo = _get_or_raise(todo_id)
    return todo


@mcp.tool
def delete_todo(todo_id: Annotated[str,"The id of the todo to delete"]) -> str:
    """
    Delete the todo by id or return the id
    """
    with _lock:
        todos,todo = _get_or_raise(todo_id)
        del todos[todo_id]
        _save(todos)
    return f"Deleted Todo {todo_id}"

@mcp.tool
def update_todo(
    todo_id: Annotated[str,"Id of the todo"],
    title: Annotated[str,"Title of the todo"]=None,
    description: Annotated[str,"Description of the todo"]=None,
    status: Annotated[Status | None,"pending,completed,delete"]=None
) -> Todo:
    """
        Updates Todo's title,description, status and return it
    """
    with _lock:
        todos,todo = _get_or_raise(todo_id)
        if title is not None:
            title = title.strip()
            if not title:
                raise ValueError("Title cannot be empty")
            todo.title=title

        if description is not None:
            todo.description = description
        if status is not None:
            todo.status = status
        todo.updated_at = _now()
        todos[todo_id]=todo
        _save(todos)

    return todo


@mcp.resource("todo://all")
def todos_resource() -> list[dict]:
    """
        All todos as readable resource 
    """
    with _lock:
        todos = list(_load().values())
    todos.sort(key=lambda todo:todo.created_at, reverse=True)
    return [todo.model_dump() for todo in todos]

if __name__ == "__main__":
    mcp.run(transport="http",host="127.0.0.1",port=8080)