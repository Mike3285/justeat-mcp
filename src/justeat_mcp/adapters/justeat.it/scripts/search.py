import asyncio
import json

from fastmcp import Client
from justeat_mcp.server import mcp


async def main():
    async with Client(mcp) as client:
        result = await client.call_tool(
            "search_restaurants",
            {
                "query": "pizza",
                "min_rating": 4.0,
                "open_now": True,
                "max_delivery_minutes": 40,
                "sort_by": "rating",
                "limit": 10,
            },
        )

        print(json.dumps(
            result.data,
            indent=2,
            ensure_ascii=False,
        ))


asyncio.run(main())