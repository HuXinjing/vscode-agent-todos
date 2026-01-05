"""Markdown formatting utilities for todos."""

import re
from datetime import datetime
from ..types import TodoItem, TodoStatus, TodoPriority


class TodoMarkdownFormatter:
    """Formats todos as markdown and parses markdown into todos."""

    CHECKBOX_REGEX = re.compile(r"^(\s*)- \[([ x-])\] ([^:]+): (.+)$")
    ADR_REGEX = re.compile(r"^(\s*)_(.+)_$")
    TITLE_REGEX = re.compile(r"^# (.+)$")

    PRIORITY_EMOJI: dict[TodoPriority, str] = {
        TodoPriority.HIGH: "🔴",
        TodoPriority.MEDIUM: "🟡",
        TodoPriority.LOW: "🟢",
    }

    EMOJI_PRIORITY: dict[str, TodoPriority] = {
        "🔴": TodoPriority.HIGH,
        "🟡": TodoPriority.MEDIUM,
        "🟢": TodoPriority.LOW,
    }

    @staticmethod
    def format_todos_as_markdown(todos: list[TodoItem], title: str | None = None) -> str:
        """Format todos as markdown string."""
        markdown = ""

        # Add title if provided
        if title:
            markdown += f"# {title}\n\n"

        # Format each todo
        for todo in todos:
            markdown += TodoMarkdownFormatter._format_todo(todo)

        return markdown.strip()

    @staticmethod
    def _format_todo(todo: TodoItem) -> str:
        """Format a single todo item."""
        # Determine checkbox based on status
        if todo.status == TodoStatus.COMPLETED:
            checkbox = "[x]"
        elif todo.status == TodoStatus.IN_PROGRESS:
            checkbox = "[-]"
        else:
            checkbox = "[ ]"

        priority_emoji = TodoMarkdownFormatter.PRIORITY_EMOJI[todo.priority]
        result = f"- {checkbox} {todo.id}: {todo.content} {priority_emoji}\n"

        # Add ADR if present
        if todo.adr:
            result += f"  _{todo.adr}_\n"

        return result

    @staticmethod
    def parse_markdown(content: str) -> tuple[list[TodoItem], str | None]:
        """Parse markdown content into TodoItem array and optional title."""
        lines = content.split("\n")
        todos: list[TodoItem] = []
        current_todo: TodoItem | None = None
        title: str | None = None

        for line in lines:
            # Check for title
            title_match = TodoMarkdownFormatter.TITLE_REGEX.match(line)
            if title_match:
                title = title_match.group(1).strip()
                continue

            # Check for todo item
            todo_match = TodoMarkdownFormatter.CHECKBOX_REGEX.match(line)
            if todo_match:
                # Save previous todo if exists
                if current_todo:
                    todos.append(current_todo)

                checkbox_state = todo_match.group(2)
                todo_id = todo_match.group(3)
                content_text = todo_match.group(4)

                # Extract priority from emoji at end of content
                priority = TodoPriority.MEDIUM
                clean_content = content_text.strip()

                # Check for priority emoji at the end
                for emoji, prio in TodoMarkdownFormatter.EMOJI_PRIORITY.items():
                    if clean_content.endswith(emoji):
                        priority = prio
                        clean_content = clean_content[: -len(emoji)].strip()
                        break

                # Determine status from checkbox
                if checkbox_state == "x":
                    status = TodoStatus.COMPLETED
                elif checkbox_state == "-":
                    status = TodoStatus.IN_PROGRESS
                else:
                    status = TodoStatus.PENDING

                current_todo = TodoItem(
                    id=todo_id.strip(),
                    content=clean_content,
                    status=status,
                    priority=priority,
                )
                continue

            # Check for ADR (must come after a todo)
            if current_todo:
                adr_match = TodoMarkdownFormatter.ADR_REGEX.match(line)
                if adr_match:
                    current_todo.adr = adr_match.group(2).strip()
                    continue

        # Don't forget the last todo
        if current_todo:
            todos.append(current_todo)

        return (todos, title)

    @staticmethod
    def generate_id(prefix: str = "todo") -> str:
        """Generate a unique ID for new items during import."""
        timestamp = int(datetime.now().timestamp() * 1000)
        random_part = hex(hash(f"{prefix}{timestamp}"))[2:11]
        return f"{prefix}-{timestamp}-{random_part}"

    @staticmethod
    def validate_and_sanitize_todos(todos: list[TodoItem]) -> list[TodoItem]:
        """Validate and sanitize imported todos."""
        seen_ids: set[str] = set()
        sanitized_todos: list[TodoItem] = []

        for todo in todos:
            # Ensure unique IDs
            todo_id = todo.id
            if not todo_id or todo_id in seen_ids:
                todo_id = TodoMarkdownFormatter.generate_id("todo")
            seen_ids.add(todo_id)

            # Validate required fields
            if not todo.content or not todo.content.strip():
                continue  # Skip empty todos

            # Ensure valid status
            if todo.status not in [s.value for s in TodoStatus]:
                status = TodoStatus.PENDING
            else:
                status = todo.status

            # Ensure valid priority
            if todo.priority not in [p.value for p in TodoPriority]:
                priority = TodoPriority.MEDIUM
            else:
                priority = todo.priority

            sanitized_todos.append(
                TodoItem(
                    id=todo_id,
                    content=todo.content.strip(),
                    status=status,
                    priority=priority,
                    adr=todo.adr.strip() if todo.adr else None,
                )
            )

        return sanitized_todos

