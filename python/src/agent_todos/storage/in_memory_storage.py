"""In-memory storage implementation."""

from typing import Callable
from ..types import TodoItem, SavedTodoList


class InMemoryStorage:
    """In-memory storage for todos (no persistence)."""

    def __init__(self):
        self._todos: list[TodoItem] = []
        self._title: str = "Todos"
        self._saved_lists: list[SavedTodoList] = []
        self._change_callbacks: list[Callable[[], None]] = []

    @property
    def supports_external_changes(self) -> bool:
        """Whether this storage supports external changes."""
        return False

    async def load(self) -> tuple[list[TodoItem], str]:
        """Load todos and title from storage."""
        return (list(self._todos), self._title)

    async def save(self, todos: list[TodoItem], title: str) -> None:
        """Save todos and title to storage."""
        self._todos = list(todos)
        self._title = title
        self._notify_change()

    async def clear(self) -> None:
        """Clear all todos."""
        self._todos = []
        self._title = "Todos"
        self._notify_change()

    def on_did_change(self, callback: Callable[[], None]) -> Callable[[], None]:
        """Register a callback for storage changes."""
        self._change_callbacks.append(callback)
        # Return unsubscribe function
        def unsubscribe():
            if callback in self._change_callbacks:
                self._change_callbacks.remove(callback)
        return unsubscribe

    async def load_saved_lists(self) -> list[SavedTodoList]:
        """Load saved todo lists."""
        return list(self._saved_lists)

    async def save_saved_lists(self, saved_lists: list[SavedTodoList]) -> None:
        """Save todo lists."""
        self._saved_lists = list(saved_lists)
        self._notify_change()

    async def clear_saved_lists(self) -> None:
        """Clear all saved lists."""
        self._saved_lists = []
        self._notify_change()

    def _notify_change(self) -> None:
        """Notify all registered callbacks of a change."""
        for callback in self._change_callbacks:
            try:
                callback()
            except Exception as e:
                print(f"Error in storage change callback: {e}")

