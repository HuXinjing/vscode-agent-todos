"""File-based storage implementation."""

import json
import os
from pathlib import Path
from typing import Callable
from datetime import datetime
from ..types import TodoItem, SavedTodoList


class FileStorage:
    """File-based storage for todos with persistence."""

    def __init__(self, storage_dir: str | Path | None = None):
        if storage_dir is None:
            storage_dir = Path.home() / ".agent-todos"
        self._storage_dir = Path(storage_dir)
        self._storage_dir.mkdir(parents=True, exist_ok=True)
        
        self._todos_file = self._storage_dir / "todos.json"
        self._saved_lists_file = self._storage_dir / "saved_lists.json"
        self._change_callbacks: list[Callable[[], None]] = []

    @property
    def supports_external_changes(self) -> bool:
        """Whether this storage supports external changes."""
        return True

    async def load(self) -> tuple[list[TodoItem], str]:
        """Load todos and title from storage."""
        if not self._todos_file.exists():
            return ([], "Todos")
        
        try:
            with open(self._todos_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                todos = [TodoItem(**item) for item in data.get("todos", [])]
                title = data.get("title", "Todos")
                return (todos, title)
        except Exception as e:
            print(f"Error loading todos from file: {e}")
            return ([], "Todos")

    async def save(self, todos: list[TodoItem], title: str) -> None:
        """Save todos and title to storage."""
        try:
            data = {
                "todos": [todo.model_dump() for todo in todos],
                "title": title
            }
            with open(self._todos_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            self._notify_change()
        except Exception as e:
            print(f"Error saving todos to file: {e}")

    async def clear(self) -> None:
        """Clear all todos."""
        if self._todos_file.exists():
            try:
                self._todos_file.unlink()
            except Exception as e:
                print(f"Error clearing todos file: {e}")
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
        if not self._saved_lists_file.exists():
            return []
        
        try:
            with open(self._saved_lists_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                saved_lists = []
                for item in data.get("saved_lists", []):
                    # Convert saved_at string back to datetime
                    if isinstance(item.get("saved_at"), str):
                        item["saved_at"] = datetime.fromisoformat(item["saved_at"])
                    saved_lists.append(SavedTodoList(**item))
                return saved_lists
        except Exception as e:
            print(f"Error loading saved lists from file: {e}")
            return []

    async def save_saved_lists(self, saved_lists: list[SavedTodoList]) -> None:
        """Save todo lists."""
        try:
            data = {
                "saved_lists": [list.model_dump(mode="json") for list in saved_lists]
            }
            with open(self._saved_lists_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False, default=str)
            self._notify_change()
        except Exception as e:
            print(f"Error saving saved lists to file: {e}")

    async def clear_saved_lists(self) -> None:
        """Clear all saved lists."""
        if self._saved_lists_file.exists():
            try:
                self._saved_lists_file.unlink()
            except Exception as e:
                print(f"Error clearing saved lists file: {e}")
        self._notify_change()

    def _notify_change(self) -> None:
        """Notify all registered callbacks of a change."""
        for callback in self._change_callbacks:
            try:
                callback()
            except Exception as e:
                print(f"Error in storage change callback: {e}")

