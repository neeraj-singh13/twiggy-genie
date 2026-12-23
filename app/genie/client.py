import json
from contextlib import asynccontextmanager

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

TOOLS = frozenset({
    "search_restaurants", "search_dishes", "get_menu", "add_to_cart",
    "view_cart", "remove_from_cart", "preview_order", "place_order",
})


class ToolFailure(Exception):
    pass


class MCPTools:
    def __init__(self, session):
        self.session = session

    async def call(self, name: str, **arguments) -> dict:
        if name not in TOOLS:
            raise ToolFailure("Unknown tool")
        try:
            result = await self.session.call_tool(name, arguments=arguments)
            if result.isError:
                raise ToolFailure("The commerce service rejected the request.")
            if result.structuredContent is not None:
                return result.structuredContent
            for block in result.content:
                if block.type == "text":
                    return json.loads(block.text)
        except ToolFailure:
            raise
        except Exception as exc:
            raise ToolFailure("The commerce service could not be reached or verified.") from exc
        raise ToolFailure("The commerce service returned an invalid response.")


@asynccontextmanager
async def connect_tools(url: str, token: str):
    async with httpx.AsyncClient(
        headers={"Authorization": f"Bearer {token}"},
        timeout=httpx.Timeout(30, read=60),
    ) as http:
        async with streamable_http_client(url, http_client=http) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                yield MCPTools(session)
