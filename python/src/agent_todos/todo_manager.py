"""Todo manager - core business logic for managing todos."""

import uuid
from typing import Callable
from datetime import datetime
from .types import TodoItem, TodoStatus, TodoPriority, SavedTodoList
from .storage import InMemoryStorage
from .utils.todo_validator import TodoValidator
from .utils.slug_utils import generate_unique_slug


class TodoManager:
    """Manages todos with persistence and change notifications."""

    _instance: "TodoManager | None" = None

    def __init__(self, storage: InMemoryStorage | None = None):
        """Initialize the todo manager."""
        if storage is None:
            storage = InMemoryStorage()
        self._storage = storage
        self._todos: list[TodoItem] = []
        self._title: str = "Todos"
        self._saved_lists: dict[str, SavedTodoList] = {}
        self._change_callbacks: list[Callable[[dict], None]] = []
        self._saved_list_change_callbacks: list[Callable[[], None]] = []
        self._last_update_hash: str = ""
        self._update_version: int = 0

        # Load from storage
        self._load_from_storage()

        # Listen for storage changes
        self._storage.on_did_change(self._on_storage_change)

    @classmethod
    def get_instance(cls, storage: InMemoryStorage | None = None) -> "TodoManager":
        """Get or create the singleton instance."""
        if cls._instance is None:
            cls._instance = cls(storage)
        return cls._instance

    def _load_from_storage(self) -> None:
        """Load todos from storage."""
        import asyncio

        try:
            loop = asyncio.get_event_loop()
            todos, title = loop.run_until_complete(self._storage.load())
        except RuntimeError:
            # No event loop, create one
            todos, title = asyncio.run(self._storage.load())

        self._todos = todos
        self._title = title

        # Load saved lists
        try:
            loop = asyncio.get_event_loop()
            saved_lists = loop.run_until_complete(self._storage.load_saved_lists())
        except RuntimeError:
            saved_lists = asyncio.run(self._storage.load_saved_lists())

        self._saved_lists = {list.slug: list for list in saved_lists}
        self._fire_consolidated_change()

    async def _load_from_storage_async(self) -> None:
        """Load todos from storage (async version)."""
        todos, title = await self._storage.load()
        self._todos = todos
        self._title = title

        saved_lists = await self._storage.load_saved_lists()
        self._saved_lists = {list.slug: list for list in saved_lists}
        self._fire_consolidated_change()

    def _on_storage_change(self) -> None:
        """Handle storage changes."""
        self._load_from_storage()

    def _fire_consolidated_change(self) -> None:
        """Fire a consolidated change event."""
        previous_todo_count = 0
        isEmpty_transition = False

        try:
            if self._last_update_hash:
                import json
                previous_data = json.loads(self._last_update_hash)
                previous_todo_count = previous_data.get("todos", {}).get("length", 0)
        except Exception:
            pass

        current_todo_count = len(self._todos)
        isEmpty_transition = (previous_todo_count > 0 and current_todo_count == 0) or (
            previous_todo_count == 0 and current_todo_count > 0
        )

        # Include version and hash for forced updates
        import json

        current_hash = json.dumps(
            {
                "todos": [t.model_dump() for t in self._todos],
                "title": self._title,
                "version": self._update_version + 1 if isEmpty_transition else self._update_version,
            }
        )

        if current_hash != self._last_update_hash or isEmpty_transition:
            if isEmpty_transition:
                self._update_version += 1

            self._last_update_hash = current_hash

            # Fire consolidated event
            change_data = {"todos": list(self._todos), "title": self.get_title()}
            for callback in self._change_callbacks:
                try:
                    callback(change_data)
                except Exception as e:
                    print(f"Error in change callback: {e}")

    def on_did_change(self, callback: Callable[[dict], None]) -> Callable[[], None]:
        """Register a callback for todo changes."""
        self._change_callbacks.append(callback)

        def unsubscribe():
            if callback in self._change_callbacks:
                self._change_callbacks.remove(callback)

        return unsubscribe

    def on_saved_list_change(self, callback: Callable[[], None]) -> Callable[[], None]:
        """Register a callback for saved list changes."""
        self._saved_list_change_callbacks.append(callback)

        def unsubscribe():
            if callback in self._saved_list_change_callbacks:
                self._saved_list_change_callbacks.remove(callback)

        return unsubscribe

    def get_todos(self) -> list[TodoItem]:
        """Get all todos."""
        return list(self._todos)

    def get_base_title(self) -> str:
        """Get the base title (without count)."""
        return self._title

    def get_title(self) -> str:
        """Get the title with completion count."""
        completed_count = sum(1 for todo in self._todos if todo.status == TodoStatus.COMPLETED)
        total_count = len(self._todos)

        if total_count == 0:
            return "" if self._title == "Todos" else self._title

        return f"{self._title} ({completed_count}/{total_count})"

    async def update_todos(self, todos: list[TodoItem], title: str | None = None) -> None:
        """Update todos."""
        await self.set_todos(todos, title)

    async def set_title(self, title: str) -> None:
        """Set the title."""
        if title != self._title:
            self._title = title
            self._fire_consolidated_change()
            await self._save_to_storage()

    async def set_todos(self, todos: list[TodoItem], title: str | None = None) -> None:
        """Set todos (replaces entire list)."""
        had_todos = len(self._todos) > 0
        previous_todos = list(self._todos)

        # Save current list ONLY when title is explicitly changing to a different value
        if (
            len(self._todos) > 0
            and self._title != "Todos"
            and title is not None
            and title != self._title
        ):
            await self._save_current_list(f'title change from "{self._title}" to "{title}"')

        self._todos = list(todos)
        if title is not None and title != self._title:
            self._title = title

        self._fire_consolidated_change()
        await self._save_to_storage()

    async def clear_todos(self) -> None:
        """Clear all todos."""
        self._todos = []
        self._title = "Todos"
        self._fire_consolidated_change()
        await self._save_to_storage()

    async def delete_todo(self, todo_id: str) -> None:
        """Delete a todo by ID."""
        self._todos = [t for t in self._todos if t.id != todo_id]
        self._fire_consolidated_change()
        await self._save_to_storage()

    async def set_todo_status(self, todo_id: str, status: TodoStatus) -> None:
        """Set the status of a todo."""
        todo = next((t for t in self._todos if t.id == todo_id), None)
        if todo:
            # Check if trying to set to in_progress when another task is already in progress
            if status == TodoStatus.IN_PROGRESS:
                has_in_progress = any(
                    t.id != todo_id and t.status == TodoStatus.IN_PROGRESS for t in self._todos
                )
                if has_in_progress:
                    raise ValueError(
                        "Only one task can be in progress at a time. Please complete the current task first."
                    )

            todo.status = status
            self._fire_consolidated_change()
            await self._save_to_storage()

    async def set_todo_priority(self, todo_id: str, priority: TodoPriority) -> None:
        """Set the priority of a todo."""
        todo = next((t for t in self._todos if t.id == todo_id), None)
        if todo:
            todo.priority = priority
            self._fire_consolidated_change()
            await self._save_to_storage()

    async def toggle_todo_status(self, todo_id: str) -> None:
        """Toggle the status of a todo (pending -> in_progress -> completed -> pending)."""
        todo = next((t for t in self._todos if t.id == todo_id), None)
        if todo:
            if todo.status == TodoStatus.PENDING:
                # Check if another task is already in progress
                has_in_progress = any(
                    t.id != todo_id and t.status == TodoStatus.IN_PROGRESS for t in self._todos
                )
                if has_in_progress:
                    raise ValueError(
                        "Only one task can be in progress at a time. Please complete the current task first."
                    )
                todo.status = TodoStatus.IN_PROGRESS
            elif todo.status == TodoStatus.IN_PROGRESS:
                todo.status = TodoStatus.COMPLETED
            else:  # completed
                todo.status = TodoStatus.PENDING

            self._fire_consolidated_change()
            await self._save_to_storage()

    async def set_todo_adr(self, todo_id: str, adr: str | None) -> None:
        """Set the ADR (Architecture Decision Record) for a todo."""
        todo = next((t for t in self._todos if t.id == todo_id), None)
        if todo:
            sanitized_adr = TodoValidator.sanitize_adr(adr)
            if sanitized_adr is None:
                todo.adr = None
            else:
                todo.adr = sanitized_adr
            self._fire_consolidated_change()
            await self._save_to_storage()

    async def _save_to_storage(self) -> None:
        """Save todos to storage."""
        await self._storage.save(self._todos, self._title)

    async def _save_current_list(self, reason: str = "title change") -> None:
        """Save the current list to saved lists."""
        # Only save if we have todos and a non-default title
        if len(self._todos) > 0 and self._title != "Todos":
            # Create the potential saved list to check for duplicates
            potential_saved = SavedTodoList(
                id=f"saved-{int(datetime.now().timestamp() * 1000)}-{uuid.uuid4().hex[:9]}",
                title=self._title,
                todos=list(self._todos),
                saved_at=datetime.now(),
                slug="",  # Will be set after duplicate check
            )

            # Check for exact duplicates in existing saved lists
            for existing_list in self._saved_lists.values():
                if self._are_lists_exact_match(potential_saved, existing_list):
                    print(
                        f'Prevented duplicate save of "{self._title}" ({reason}) - exact match found with existing list "{existing_list.slug}"'
                    )
                    return  # Silent prevention - do not save duplicate

            # No duplicate found, proceed with saving
            existing_slugs = set(self._saved_lists.keys())
            slug = generate_unique_slug(self._title, existing_slugs)
            potential_saved.slug = slug

            self._saved_lists[slug] = potential_saved
            print(f'Saved todo list "{self._title}" as "{slug}" ({reason}), {len(self._todos)} todos')

            # Persist saved lists to storage
            await self._save_saved_lists_to_storage()

            # Notify saved list change listeners
            for callback in self._saved_list_change_callbacks:
                try:
                    callback()
                except Exception as e:
                    print(f"Error in saved list change callback: {e}")

    def _are_lists_exact_match(self, list1: SavedTodoList, list2: SavedTodoList) -> bool:
        """Check if two saved lists are exact matches."""
        if list1.title != list2.title or len(list1.todos) != len(list2.todos):
            return False

        for t1, t2 in zip(list1.todos, list2.todos):
            if not TodoValidator.are_todo_items_equal(t1, t2):
                return False

        return True

    async def _save_saved_lists_to_storage(self) -> None:
        """Save saved lists to storage."""
        saved_lists_array = list(self._saved_lists.values())
        await self._storage.save_saved_lists(saved_lists_array)

    def get_not_completed_count(self) -> int:
        """Get the count of todos that are not completed."""
        return sum(1 for todo in self._todos if todo.status != TodoStatus.COMPLETED)

    # Saved list management methods
    def get_saved_lists(self) -> list[SavedTodoList]:
        """Get all saved lists, sorted by saved_at (newest first)."""
        return sorted(
            list(self._saved_lists.values()),
            key=lambda x: x.saved_at,
            reverse=True,
        )

    def get_saved_list_by_slug(self, slug: str) -> SavedTodoList | None:
        """Get a saved list by slug."""
        return self._saved_lists.get(slug)

    def get_saved_list_slugs(self) -> list[str]:
        """Get all saved list slugs."""
        return list(self._saved_lists.keys())

    async def clear_saved_lists(self) -> None:
        """Clear all saved lists."""
        self._saved_lists.clear()
        await self._save_saved_lists_to_storage()
        for callback in self._saved_list_change_callbacks:
            try:
                callback()
            except Exception as e:
                print(f"Error in saved list change callback: {e}")

    async def delete_saved_list(self, slug: str) -> bool:
        """Delete a saved list by slug."""
        deleted = self._saved_lists.pop(slug, None) is not None
        if deleted:
            await self._save_saved_lists_to_storage()
            for callback in self._saved_list_change_callbacks:
                try:
                    callback()
                except Exception as e:
                    print(f"Error in saved list change callback: {e}")
        return deleted

