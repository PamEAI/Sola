"""A minimal stdio MCP server for real-environment validation."""

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("sola-real-test-server")


@mcp.tool()
def echo(message: str) -> str:
    """Echo the input message back."""
    return f"Echo: {message}"


@mcp.tool()
def add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


if __name__ == "__main__":
    mcp.run(transport="stdio")
