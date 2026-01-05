"""MCP (Model Context Protocol) HTTP server implementation using FastAPI."""

import json
import uuid
from typing import Optional, Dict, Any
from pathlib import Path
from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from ...todo_manager import TodoManager
from ...types import TodoItem, TodoWriteInput, TodoStatus, SavedTodoList
from ...storage import InMemoryStorage, FileStorage
from ...utils.todo_markdown_formatter import TodoMarkdownFormatter
from ...utils.todo_validator import TodoValidator


class TodoMCPServer:
    """MCP HTTP server for Agent TODOs."""

    def __init__(
        self,
        port: int = 3000,
        workspace_root: str | Path | None = None,
        standalone: bool = True,
        auto_inject: bool = False,
        auto_inject_file_path: str = ".github/instructions/todos.instructions.md",
        storage: InMemoryStorage | FileStorage | None = None,
    ):
        """Initialize the MCP server."""
        self.port = port
        self.workspace_root = Path(workspace_root) if workspace_root else Path.cwd()
        self.standalone = standalone
        self.auto_inject = auto_inject
        self.auto_inject_file_path = auto_inject_file_path
        self.is_running = False

        # Initialize storage and todo manager
        if storage is None:
            if standalone:
                storage = InMemoryStorage()
            else:
                storage = FileStorage(self.workspace_root / ".agent-todos")

        self.storage = storage
        self.todo_manager = TodoManager.get_instance(storage)

        # Session management
        self.sessions: Dict[str, Dict[str, Any]] = {}

        # Setup FastAPI app
        self.app = FastAPI(title="Agent TODOs MCP Server", version="0.0.2")

        # CORS middleware
        self.app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

        # Setup routes
        self._setup_routes()

    def _setup_routes(self) -> None:
        """Setup FastAPI routes."""

        @self.app.get("/health")
        async def health_check():
            """Health check endpoint."""
            return {
                "status": "healthy",
                "version": "0.0.2",
                "sessions": len(self.sessions),
                "standalone": self.standalone,
            }

        @self.app.post("/mcp")
        async def handle_mcp_request(request: Request):
            """Handle MCP protocol requests."""
            try:
                body = await request.json()
                session_id = request.headers.get("mcp-session-id")

                # Handle initialize request
                if body.get("method") == "initialize":
                    if not session_id:
                        session_id = str(uuid.uuid4())
                    await self._initialize_session(session_id, body)
                    return JSONResponse(
                        {
                            "jsonrpc": "2.0",
                            "id": body.get("id"),
                            "result": {
                                "protocolVersion": "2024-11-05",
                                "capabilities": {
                                    "tools": {},
                                    "resources": {},
                                },
                                "serverInfo": {
                                    "name": "todos-mcp-server",
                                    "version": "0.0.2",
                                },
                            },
                        },
                        headers={"mcp-session-id": session_id},
                    )

                # Handle tool calls
                if body.get("method") == "tools/call":
                    if not session_id or session_id not in self.sessions:
                        raise HTTPException(status_code=400, detail="Session not found")

                    tool_name = body.get("params", {}).get("name")
                    arguments = body.get("params", {}).get("arguments", {})

                    if tool_name == "todo_read":
                        result = await self._handle_todo_read()
                    elif tool_name == "todo_write":
                        result = await self._handle_todo_write(arguments)
                    else:
                        raise HTTPException(status_code=400, detail=f"Unknown tool: {tool_name}")

                    return JSONResponse(
                        {
                            "jsonrpc": "2.0",
                            "id": body.get("id"),
                            "result": result,
                        },
                        headers={"mcp-session-id": session_id},
                    )

                # Handle list tools
                if body.get("method") == "tools/list":
                    tools = await self._list_tools()
                    return JSONResponse(
                        {
                            "jsonrpc": "2.0",
                            "id": body.get("id"),
                            "result": {"tools": tools},
                        },
                        headers={"mcp-session-id": session_id} if session_id else {},
                    )

                # Handle list resources
                if body.get("method") == "resources/list":
                    resources = await self._list_resources()
                    return JSONResponse(
                        {
                            "jsonrpc": "2.0",
                            "id": body.get("id"),
                            "result": {"resources": resources},
                        },
                        headers={"mcp-session-id": session_id} if session_id else {},
                    )

                # Handle read resource
                if body.get("method") == "resources/read":
                    uri = body.get("params", {}).get("uri", "")
                    resource = await self._read_resource(uri)
                    return JSONResponse(
                        {
                            "jsonrpc": "2.0",
                            "id": body.get("id"),
                            "result": resource,
                        },
                        headers={"mcp-session-id": session_id} if session_id else {},
                    )

                # Default response
                return JSONResponse(
                    {
                        "jsonrpc": "2.0",
                        "id": body.get("id"),
                        "error": {"code": -32601, "message": "Method not found"},
                    }
                )

            except Exception as e:
                return JSONResponse(
                    {
                        "jsonrpc": "2.0",
                        "id": body.get("id") if "body" in locals() else None,
                        "error": {
                            "code": -32603,
                            "message": "Internal error",
                            "data": str(e),
                        },
                    },
                    status_code=500,
                )

        @self.app.get("/mcp")
        async def handle_sse(request: Request):
            """Handle SSE for server-to-client notifications."""
            # Simple SSE implementation
            async def event_generator():
                session_id = request.headers.get("mcp-session-id")
                if not session_id:
                    yield f"data: {json.dumps({'error': 'No session ID'})}\n\n"
                    return

                # Send initial connection message
                yield f"data: {json.dumps({'type': 'connected'})}\n\n"

                # Keep connection alive (simplified - in production, implement proper SSE)
                import asyncio

                while True:
                    await asyncio.sleep(30)
                    yield f"data: {json.dumps({'type': 'ping'})}\n\n"

            return StreamingResponse(
                event_generator(), media_type="text/event-stream"
            )

    async def _initialize_session(self, session_id: str, init_request: Dict[str, Any]) -> None:
        """Initialize a new MCP session."""
        self.sessions[session_id] = {
            "initialized": True,
            "created_at": json.dumps({"timestamp": "now"}),
        }
        print(f"[TodoMCPServer] Initialized session: {session_id}")

    async def _list_tools(self) -> list[Dict[str, Any]]:
        """List available MCP tools."""
        tools = []

        # Check if we should show todo_read tool
        auto_inject = self.auto_inject
        has_todos = len(self.todo_manager.get_todos()) > 0
        should_show_todo_read = self.standalone or (not auto_inject and has_todos)

        if should_show_todo_read:
            tools.append(
                {
                    "name": "todo_read",
                    "description": self._build_read_description(),
                    "inputSchema": {
                        "type": "object",
                        "properties": {},
                        "required": [],
                    },
                }
            )

        tools.append(
            {
                "name": "todo_write",
                "description": self._build_write_description(),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "todos": {
                            "type": "array",
                            "description": "Complete array of all todos (this replaces the entire existing list)",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "id": {
                                        "type": "string",
                                        "description": "Unique kebab-case identifier for the task",
                                    },
                                    "content": {
                                        "type": "string",
                                        "minLength": 1,
                                        "description": "Clear, specific description of what needs to be done",
                                    },
                                    "status": {
                                        "type": "string",
                                        "enum": ["pending", "in_progress", "completed"],
                                        "description": "Current state: pending (not started), in_progress (actively working), completed (finished). Only ONE task can be in_progress.",
                                    },
                                    "priority": {
                                        "type": "string",
                                        "enum": ["low", "medium", "high"],
                                        "description": "Importance level: high (urgent/critical), medium (important), low (nice-to-have)",
                                    },
                                    "adr": {
                                        "type": "string",
                                        "description": "Architecture Decision Record: technical context, rationale, implementation notes, or decisions made",
                                    },
                                },
                                "required": ["id", "content", "status", "priority"],
                            },
                        },
                        "title": {
                            "type": "string",
                            "description": "Descriptive name for the entire todo list",
                        },
                    },
                    "required": ["todos"],
                },
            }
        )

        return tools

    async def _handle_todo_read(self) -> Dict[str, Any]:
        """Handle todo_read tool call."""
        # Check if auto-inject is enabled
        if self.auto_inject and not self.standalone:
            return {
                "content": [
                    {
                        "type": "text",
                        "text": "Todo list is automatically available in custom instructions when auto-inject is enabled. This tool is disabled.",
                    }
                ]
            }

        todos = self.todo_manager.get_todos()
        title = self.todo_manager.get_base_title()

        result = {
            "title": title,
            "todos": [todo.model_dump() for todo in todos],
        }

        return {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(result, indent=2, ensure_ascii=False),
                }
            ]
        }

    async def _handle_todo_write(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """Handle todo_write tool call."""
        try:
            # Validate input
            todos_data = arguments.get("todos", [])
            if not isinstance(todos_data, list):
                return {
                    "content": [{"type": "text", "text": "Error: todos must be an array"}],
                    "isError": True,
                }

            # Check for multiple in_progress tasks
            in_progress_count = sum(
                1 for t in todos_data if t.get("status") == "in_progress"
            )
            if in_progress_count > 1:
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"Error: Only ONE task can be in_progress at a time. Found {in_progress_count} tasks marked as in_progress.",
                        }
                    ],
                    "isError": True,
                }

            # Validate each todo
            todos: list[TodoItem] = []
            for todo_data in todos_data:
                valid, error = TodoValidator.validate_todo(todo_data)
                if not valid:
                    return {
                        "content": [{"type": "text", "text": f"Error: {error}"}],
                        "isError": True,
                    }
                todos.append(TodoItem(**todo_data))

            title = arguments.get("title")

            # Update todos
            await self.todo_manager.set_todos(todos, title)

            # Generate success message
            pending_count = sum(1 for t in todos if t.status == TodoStatus.PENDING)
            in_progress_count = sum(1 for t in todos if t.status == TodoStatus.IN_PROGRESS)
            completed_count = sum(1 for t in todos if t.status == TodoStatus.COMPLETED)

            status_summary = f"({pending_count} pending, {in_progress_count} in progress, {completed_count} completed)"
            title_msg = f' and title to "{title}"' if title else ""

            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"Successfully updated {len(todos)} todo items {status_summary}{title_msg}",
                    }
                ]
            }

        except Exception as e:
            return {
                "content": [{"type": "text", "text": f"Error: {str(e)}"}],
                "isError": True,
            }

    async def _list_resources(self) -> list[Dict[str, Any]]:
        """List available MCP resources."""
        resources = []

        # Current todos resource
        resources.append(
            {
                "uri": "todos://current",
                "name": "Current Todo List",
                "description": "Active todo list in markdown format",
                "mimeType": "text/markdown",
            }
        )

        # Historical todo lists
        saved_lists = self.todo_manager.get_saved_lists()
        for saved_list in saved_lists:
            resources.append(
                {
                    "uri": f"todos://{saved_list.slug}",
                    "name": saved_list.title,
                    "description": f"{len(saved_list.todos)} todos, saved {saved_list.saved_at.strftime('%Y-%m-%d')}",
                    "mimeType": "text/markdown",
                }
            )

        return resources

    async def _read_resource(self, uri: str) -> Dict[str, Any]:
        """Read a resource by URI."""
        if uri == "todos://current":
            todos = self.todo_manager.get_todos()
            title = self.todo_manager.get_base_title()
            markdown = TodoMarkdownFormatter.format_todos_as_markdown(todos, title)
            return {
                "contents": [
                    {
                        "uri": uri,
                        "mimeType": "text/markdown",
                        "text": markdown,
                    }
                ]
            }

        # Handle saved list resources
        if uri.startswith("todos://"):
            slug = uri.replace("todos://", "")
            saved_list = self.todo_manager.get_saved_list_by_slug(slug)
            if saved_list:
                markdown = TodoMarkdownFormatter.format_todos_as_markdown(
                    saved_list.todos, saved_list.title
                )
                return {
                    "contents": [
                        {
                            "uri": uri,
                            "mimeType": "text/markdown",
                            "text": markdown,
                        }
                    ]
                }

        raise HTTPException(status_code=404, detail=f"Resource not found: {uri}")

    def _build_read_description(self) -> str:
        """Build description for todo_read tool."""
        return """Use this tool to read the current to-do list for the session. This tool should be used proactively and frequently to ensure that you are aware of the status of the current task list.

<when-to-use>
You should make use of this tool as often as possible, especially in the following situations:
• At the beginning of conversations to see what's pending
• Before starting new tasks to prioritize work
• When the user asks about previous tasks or plans
• Whenever you're uncertain about what to do next
• After completing tasks to update your understanding of remaining work
• After every few messages to ensure you're on track
• When working on tasks that would benefit from a todo list
</when-to-use>

<persistence-reminder>
CRITICAL: Keep checking todos throughout the conversation. Do not assume you remember - always verify current state. You CANNOT maintain context between conversations without reading todos.
</persistence-reminder>

<instructions>
  <comprehensive-coverage>
  This tool tracks ALL work types:
  • Development (features, bugs, refactoring, optimization)
  • Research (analysis, exploration, investigation, learning)
  • Documentation (guides, API docs, specifications, tutorials)
  • Planning (architecture, roadmaps, strategies, workflows)
  • Reviews (code review, security audit, performance analysis)
  </comprehensive-coverage>

  <skip-conditions>
  Only skip when:
  • User explicitly says "start fresh" or "ignore previous todos"
  • You JUST updated todos (< 30 seconds ago)
  • Pure factual questions with zero task implications
  • Auto-inject is enabled (todos already in context)
  </skip-conditions>
</instructions>

<usage-notes>
• This tool takes no parameters - leave the input blank
• Returns a list of todo items with their status, priority, and content
• Use this information to track progress and plan next steps
• If no todos exist yet, an empty list will be returned
• When empty: Immediately use todo_write to plan the requested work
</usage-notes>

<response>
Returns JSON with title and todos array. Each todo includes id, content, status, priority, adr.
</response>"""

    def _build_write_description(self) -> str:
        """Build description for todo_write tool."""
        base_prompt = """Use this tool to create and manage a structured task list for your current coding session. This helps you track progress, organize complex tasks, and demonstrate thoroughness to the user.

<when-to-use>
Use this tool proactively in these scenarios:
1. Complex multi-step tasks - When a task requires 3 or more distinct steps or actions
2. Non-trivial and complex tasks - Tasks that require careful planning or multiple operations
3. User explicitly requests todo list - When the user directly asks you to use the todo list
4. User provides multiple tasks - When users provide a list of things to be done
5. After receiving new instructions - Immediately capture user requirements as todos
6. When you start working on a task - Mark it as in_progress BEFORE beginning work
7. After completing a task - Mark it as completed and add any new follow-up tasks

Skip when:
• Single, straightforward task
• Task is trivial (< 3 steps)
• Purely conversational or informational
</when-to-use>

<persistence-reminder>
CRITICAL: Keep planning until the user's request is FULLY broken down. Do not stop at high-level tasks - decompose until each task is independently actionable (2-4 hour chunks).
</persistence-reminder>

<instructions>
  <threshold-rule>
  Use todos for ANY work requiring 3+ steps OR multiple contexts/files
  </threshold-rule>
  
  <task-categories>
  This tool tracks ALL work types:
  • Coding: features, bugs, refactoring, optimization, security
  • Research: codebase exploration, technology evaluation, root cause analysis
  • Documentation: API docs, guides, architecture docs, migration guides
  • Planning: system design, roadmaps, technical debt, process improvements
  • Learning: framework deep-dives, technology exploration, codebase onboarding
  </task-categories>

  <workflow-rules>
  ⚠️ PLAN FIRST: Never start work without todos for 3+ step tasks
  ⚠️ SINGLE PROGRESS: Only ONE task can be in_progress at any time
  ⚠️ IMMEDIATE UPDATES: Mark in_progress BEFORE starting, completed IMMEDIATELY when done
  ⚠️ COMPLETE FIRST: Finish current task before starting next
  ⚠️ DOCUMENT BLOCKERS: Keep tasks in_progress with ADR notes if blocked
  </workflow-rules>
  
  <status-transitions>
  • pending → in_progress: BEFORE starting work
  • in_progress → completed: IMMEDIATELY after finishing
  • Never leave tasks in_progress when switching
  </status-transitions>
</instructions>

<parameter-guidance>
  <todos>Complete array replacing entire todo list - include ALL existing incomplete todos</todos>
  <id>kebab-case verb-noun (e.g., "implement-auth", "fix-memory-leak")</id>
  <content>Specific, actionable description of what needs to be done</content>
  <status>pending/in_progress/completed - only ONE in_progress allowed</status>
  <priority>high (urgent/blocking), medium (important), low (nice-to-have)</priority>
  <adr>Architecture decisions, trade-offs, blockers, implementation notes</adr>
</parameter-guidance>

<critical-warning>
⚠️ This tool REPLACES the entire todo list - always include existing todos you want to keep
⚠️ Use todo_read first if uncertain about current todos
⚠️ Never lose existing work by forgetting to include current todos in the update
</critical-warning>

<success-pattern>
1. Read current todos (if any exist)
2. Analyze task complexity (3+ steps = use todos)
3. Plan new work by adding/updating tasks
4. Mark appropriate task as in_progress before coding
5. Update progress as you work
6. Mark completed when finished
</success-pattern>

<best-practices>
• Front-load research and investigation tasks
• Make each task independently verifiable
• Use subtasks for multi-day efforts
• Document assumptions and decisions in ADR
• Keep task descriptions specific and measurable
</best-practices>"""

        return base_prompt

    async def start(self, port: int | None = None) -> None:
        """Start the MCP server."""
        if self.is_running:
            raise RuntimeError("Server is already running")

        server_port = port or self.port
        self.port = server_port

        config = uvicorn.Config(
            self.app,
            host="0.0.0.0",
            port=server_port,
            log_level="info",
        )
        self.server = uvicorn.Server(config)
        self.is_running = True

        print(f"[TodoMCPServer] Starting server on port {server_port}")
        print(f"[TodoMCPServer] Health check: http://localhost:{server_port}/health")
        print(f"[TodoMCPServer] MCP endpoint: http://localhost:{server_port}/mcp")
        print(f"[TodoMCPServer] Server configuration: standalone={self.standalone}, auto_inject={self.auto_inject}")

        await self.server.serve()

    async def stop(self) -> None:
        """Stop the MCP server."""
        if not self.is_running:
            return

        if hasattr(self, "server"):
            self.server.should_exit = True
        self.is_running = False
        print("[TodoMCPServer] Server stopped")

    def get_config(self) -> Dict[str, Any]:
        """Get server configuration."""
        return {
            "port": self.port,
            "workspace_root": str(self.workspace_root),
            "standalone": self.standalone,
            "auto_inject": self.auto_inject,
            "auto_inject_file_path": self.auto_inject_file_path,
        }