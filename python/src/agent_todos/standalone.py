"""Standalone entry point for running the MCP server without VS Code."""

import os
import sys
import asyncio
from pathlib import Path
from .mcp.server import TodoMCPServer
from .storage import InMemoryStorage, FileStorage


async def main() -> None:
    """Main entry point for standalone server."""
    # Get configuration from environment variables
    port = int(os.environ.get("MCP_PORT", "3000"))
    workspace_root = os.environ.get("WORKSPACE_ROOT", os.getcwd())
    auto_inject = os.environ.get("MCP_AUTO_INJECT", "false").lower() == "true"
    auto_inject_file_path = os.environ.get(
        "MCP_AUTO_INJECT_FILE_PATH", ".github/instructions/todos.instructions.md"
    )

    # Check for --auto-inject flag
    if "--auto-inject" in sys.argv:
        auto_inject = True

    print("Starting MCP Todo Server in standalone mode...")
    print(f"Workspace root: {workspace_root}")
    print(f"Port: {port}")
    print(f"Auto-inject: {auto_inject}")

    if auto_inject:
        print(f"Todo export file: {auto_inject_file_path}")

    print("Todo storage: In-memory")

    # Create and start the server
    server = TodoMCPServer(
        port=port,
        workspace_root=workspace_root,
        standalone=True,
        auto_inject=auto_inject,
        auto_inject_file_path=auto_inject_file_path,
    )

    try:
        await server.start()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        await server.stop()
        sys.exit(0)
    except Exception as e:
        print(f"Failed to start server: {e}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())

