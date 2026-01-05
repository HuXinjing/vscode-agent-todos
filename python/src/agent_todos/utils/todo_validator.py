"""Todo validation utilities."""

from ..types import TodoItem, TodoStatus, TodoPriority


class TodoValidator:
    """Validates todo items."""

    @staticmethod
    def validate_todo(todo: dict) -> tuple[bool, str | None]:
        """Validate a todo item."""
        # Validate required fields
        if not todo.get("id") or not isinstance(todo.get("id"), str):
            return (False, "Todo must have a valid id")

        if not todo.get("content") or not isinstance(todo.get("content"), str) or not todo["content"].strip():
            return (False, "Todo content cannot be empty")

        if todo.get("status") not in [s.value for s in TodoStatus]:
            return (False, "Invalid todo status")

        if todo.get("priority") not in [p.value for p in TodoPriority]:
            return (False, "Invalid todo priority")

        # Validate optional fields
        if todo.get("adr") is not None and not isinstance(todo.get("adr"), str):
            return (False, "Todo adr must be a string")

        return (True, None)

    @staticmethod
    def validate_todos(todos: list[dict]) -> tuple[bool, list[str]]:
        """Validate multiple todos."""
        errors: list[str] = []

        if not isinstance(todos, list):
            return (False, ["Todos must be an array"])

        # Validate each todo
        for index, todo in enumerate(todos):
            valid, error = TodoValidator.validate_todo(todo)
            if not valid:
                errors.append(f"Todo at index {index}: {error}")

        # Check for duplicate IDs
        ids = [t.get("id") for t in todos]
        unique_ids = set(ids)
        if len(ids) != len(unique_ids):
            errors.append("Duplicate todo IDs found")

        return (len(errors) == 0, errors)

    @staticmethod
    def validate_single_in_progress(todos: list[TodoItem], exclude_id: str | None = None) -> bool:
        """Validate that only one task is in progress."""
        in_progress_count = sum(
            1 for t in todos
            if t.status == TodoStatus.IN_PROGRESS and t.id != exclude_id
        )
        return in_progress_count == 0

    @staticmethod
    def are_todos_equal(todos1: list[TodoItem], todos2: list[TodoItem]) -> bool:
        """Compare two todo arrays for equality."""
        if len(todos1) != len(todos2):
            return False

        for i in range(len(todos1)):
            if not TodoValidator.are_todo_items_equal(todos1[i], todos2[i]):
                return False

        return True

    @staticmethod
    def are_todo_items_equal(todo1: TodoItem, todo2: TodoItem) -> bool:
        """Compare two todo items for equality."""
        # Compare basic properties
        if (
            todo1.id != todo2.id
            or todo1.content != todo2.content
            or todo1.status != todo2.status
            or todo1.priority != todo2.priority
        ):
            return False

        # Compare adr
        if todo1.adr != todo2.adr:
            return False

        return True

    @staticmethod
    def sanitize_adr(adr: str | None) -> str | None:
        """Sanitize and validate adr."""
        if adr is None or not adr.strip():
            return None

        # Trim and limit length
        sanitized = adr.strip()
        if len(sanitized) > 500:
            return sanitized[:500]

        return sanitized

