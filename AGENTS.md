## Introduction

MCP for the food app JustEat
https://www.justeat.it/


## Tool usage
You have some tools at your disposal:
- playwright-mcp - mcp to control a browser

## Development Rules
- Follow Python best practices.
- Follow DRY; prefer small, reusable components and explicit validation.
- Inspect existing implementations before introducing new abstractions.
- Preserve existing architecture, behavior and backward compatibility.
- Use English for code, comments, labels, messages and documentation.
- Keep readable model field declarations on one line when practical.
- Check relevant documentation before architectural changes.
- Update `README.md` when behavior changes.
- Keep changes within scope; ask before making unrelated changes.
- Never commit or push Git changes.


## Tool & Token Efficiency
- Minimize context, tool calls and unnecessary round-trips.
- Batch independent read-only operations.
- Execute dependent or state-changing operations sequentially.
- Locate before reading; inspect only relevant files and documentation.
- Limit command output; never dump large logs, databases or generated files.
- Never repeat successful checks without reason.
- Investigate specific errors rather than reading full logs.
- Prefer targeted modifications over broad refactoring.