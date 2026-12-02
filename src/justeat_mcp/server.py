"""JustEat MCP entry point; site behavior is supplied by adapters."""
from fastmcp import FastMCP

from justeat_mcp.adapters.justeat_it import server as justeat
from justeat_mcp.adapters.justeat_it.auth import initialize_cookie_file

mcp = FastMCP("JustEat MCP", instructions=justeat.INSTRUCTIONS)
justeat.register_tools(mcp)


def main() -> None:
    initialize_cookie_file()
    mcp.run()


if __name__ == "__main__":
    main()
