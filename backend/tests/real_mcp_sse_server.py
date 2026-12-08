"""A minimal SSE MCP server for real-environment validation."""

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("sola-real-sse-server", host="127.0.0.1", port=9001, sse_path="/sse")


@mcp.tool()
def multiply(a: int, b: int) -> int:
    """Multiply two integers."""
    return a * b


@mcp.tool()
def hello(name: str) -> str:
    """Greet someone."""
    return f"Hello, {name}!"


if __name__ == "__main__":
    # FastMCP SSE transport starts an HTTP server on port 8001 by default.
    mcp.run(transport="sse")
