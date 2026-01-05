"""Type definitions for Agent TODOs."""

from enum import Enum
from typing import Optional
from datetime import datetime
from pydantic import BaseModel, Field


class TodoStatus(str, Enum):
    """Todo status enumeration."""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class TodoPriority(str, Enum):
    """Todo priority enumeration."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class TodoItem(BaseModel):
    """A single todo item."""
    id: str = Field(..., description="Unique identifier for the task")
    content: str = Field(..., min_length=1, description="Description of what needs to be done")
    status: TodoStatus = Field(..., description="Current state of the task")
    priority: TodoPriority = Field(..., description="Importance level")
    adr: Optional[str] = Field(None, max_length=500, description="Architecture Decision Record")

    class Config:
        use_enum_values = True


class TodoWriteInput(BaseModel):
    """Input for writing todos."""
    todos: list[TodoItem] = Field(..., description="Complete array of all todos")
    title: Optional[str] = Field(None, description="Descriptive name for the todo list")


class SavedTodoList(BaseModel):
    """A saved todo list (archive)."""
    id: str = Field(..., description="Unique identifier")
    title: str = Field(..., description="Title of the saved list")
    todos: list[TodoItem] = Field(..., description="List of todos")
    saved_at: datetime = Field(default_factory=datetime.now, description="When the list was saved")
    slug: str = Field(..., description="URL-friendly identifier")

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }

