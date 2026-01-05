# Agent TODOs - Python 实现

这是 Agent TODOs 项目的 Python 实现版本，完全使用 Python 和 PyPI 库实现，提供与 TypeScript 版本相同的功能。

## 功能特性

- ✅ **Todo 管理**：创建、更新、删除待办事项
- ✅ **状态跟踪**：pending → in_progress → completed
- ✅ **优先级管理**：high、medium、low
- ✅ **ADR 支持**：架构决策记录
- ✅ **Markdown 格式化**：导入/导出 Markdown 格式
- ✅ **MCP 服务器**：基于 FastAPI 的 HTTP MCP 服务器
- ✅ **存储支持**：内存存储和文件存储
- ✅ **历史记录**：保存的 todo 列表管理

## 技术栈

- **FastAPI** - 现代、快速的 Web 框架
- **Pydantic** - 数据验证和设置管理
- **Uvicorn** - ASGI 服务器
- **Python 3.10+** - 现代 Python 特性

## 安装

```bash
# 进入 python 目录
cd python

# 安装依赖
pip install -e .

# 或者使用开发依赖
pip install -e ".[dev]"
```

## 使用方法

### 作为独立服务器运行

```bash
# 使用默认端口 3000
python -m agent_todos.standalone

# 或使用命令行工具（安装后）
agent-todos-server

# 自定义端口
MCP_PORT=3001 python -m agent_todos.standalone

# 启用 auto-inject
MCP_AUTO_INJECT=true python -m agent_todos.standalone

# 自定义工作区根目录
WORKSPACE_ROOT=/path/to/project python -m agent_todos.standalone
```

### 作为 Python 库使用

```python
from agent_todos import TodoManager
from agent_todos.storage import InMemoryStorage
from agent_todos.types import TodoItem, TodoStatus, TodoPriority

# 创建存储和管理器
storage = InMemoryStorage()
manager = TodoManager.get_instance(storage)

# 创建 todo
todo = TodoItem(
    id="implement-auth",
    content="实现用户认证功能",
    status=TodoStatus.PENDING,
    priority=TodoPriority.HIGH
)

# 添加 todo
await manager.set_todos([todo], title="认证系统开发")

# 读取 todos
todos = manager.get_todos()
print(f"当前有 {len(todos)} 个待办事项")

# 更新状态
await manager.set_todo_status("implement-auth", TodoStatus.IN_PROGRESS)
```

### 运行 MCP 服务器

```python
from agent_todos.mcp.server import TodoMCPServer
import asyncio

async def main():
    server = TodoMCPServer(
        port=3000,
        standalone=True
    )
    await server.start()

asyncio.run(main())
```

## API 端点

### MCP 协议端点

- `POST /mcp` - MCP 协议请求
  - `initialize` - 初始化会话
  - `tools/list` - 列出可用工具
  - `tools/call` - 调用工具（todo_read, todo_write）
  - `resources/list` - 列出资源
  - `resources/read` - 读取资源

- `GET /mcp` - SSE 流（服务器到客户端通知）

- `GET /health` - 健康检查

### MCP 工具

#### todo_read

读取当前的 todo 列表。

**输入**：无参数

**输出**：
```json
{
  "title": "项目名称",
  "todos": [
    {
      "id": "implement-auth",
      "content": "实现用户认证",
      "status": "pending",
      "priority": "high",
      "adr": "使用 JWT token"
    }
  ]
}
```

#### todo_write

创建或更新 todo 列表。

**输入**：
```json
{
  "todos": [
    {
      "id": "implement-auth",
      "content": "实现用户认证",
      "status": "in_progress",
      "priority": "high",
      "adr": "使用 JWT token"
    }
  ],
  "title": "项目名称"
}
```

**输出**：成功消息

## 项目结构

```
python/
├── src/
│   └── agent_todos/
│       ├── __init__.py
│       ├── types.py              # 类型定义
│       ├── todo_manager.py       # Todo 管理器
│       ├── standalone.py          # 独立运行入口
│       ├── mcp/
│       │   ├── __init__.py
│       │   └── server.py          # MCP HTTP 服务器
│       ├── storage/
│       │   ├── __init__.py
│       │   ├── in_memory_storage.py  # 内存存储
│       │   └── file_storage.py       # 文件存储
│       └── utils/
│           ├── __init__.py
│           ├── todo_markdown_formatter.py  # Markdown 格式化
│           ├── todo_validator.py          # 验证器
│           └── slug_utils.py              # Slug 工具
├── pyproject.toml                 # 项目配置
└── README.md                      # 本文档
```

## 开发

### 运行测试

```bash
pytest
```

### 代码格式化

```bash
black src/
ruff check src/
```

### 类型检查

```bash
mypy src/
```

## 与 TypeScript 版本的差异

Python 版本实现了核心功能，但有一些差异：

1. **VS Code 集成**：Python 版本专注于独立服务器模式，不包含 VS Code 扩展功能
2. **Telemetry**：暂未实现遥测功能
3. **Copilot 集成**：暂未实现自动注入到 Copilot 指令文件的功能

## 许可证

MIT License - 与主项目相同

## 贡献

欢迎提交 Issue 和 Pull Request！

