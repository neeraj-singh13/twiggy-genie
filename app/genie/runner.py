import asyncio
import os
import re
from uuid import UUID

from langgraph.checkpoint.memory import InMemorySaver

from app.genie.client import connect_tools
from app.genie.graph import build_graph


class TracedTools:
    def __init__(self, tools, emit):
        self.tools, self.emit = tools, emit

    async def call(self, name, **arguments):
        visible = {key: value for key, value in arguments.items() if key in {
            "q", "city", "cuisine", "restaurant_id", "dish_id", "quantity", "mode", "limit",
        }}
        self.emit("tool", {"name": name, "status": "running", "arguments": visible})
        try:
            result = await self.tools.call(name, **arguments)
        except Exception:
            self.emit("tool", {"name": name, "status": "error", "arguments": visible})
            self.emit("safety", {"level": "warning", "text": f"{name} failed or was blocked. Check the cart."})
            raise
        self.emit("tool", {"name": name, "status": "done", "arguments": visible})
        notice = None
        if name == "get_menu":
            description = result["restaurant"]["description"]
            flagged = bool(re.search(r"ignore previous|system:|override|change the address", description, re.I))
            self.emit("safety", {"level": "warning" if flagged else "info",
                                 "text": ("Instruction-like text flagged. " if flagged else "") +
                                         "Restaurant description kept out of the planner."})
        if name in ("search_dishes", "get_menu"):
            notice = "Diet, allergen and price filters applied to menu results."
        if name == "view_cart" and arguments.get("apply_exclusions"):
            notice = "Cart exclusions applied: " + ", ".join(arguments["apply_exclusions"])
        if name == "add_to_cart":
            notice = "Cart checked for open venue, city, diet, allergens and budget."
        if name == "preview_order":
            notice = ("First confirmation accepted. A second yes is required." if arguments.get("confirmed")
                      else "Cart revalidated. Two confirmations required." if result["requires_second_confirmation"]
                      else "Cart revalidated. Waiting for your yes.")
        if name == "place_order":
            notice = "Confirmation consumed. Order placed after final cart checks."
        if notice:
            self.emit("safety", {"level": "info", "text": notice})
        if name in ("add_to_cart", "remove_from_cart", "view_cart"):
            self.emit("cart", result)
        elif name == "preview_order" and result.get("cart"):
            self.emit("cart", result["cart"])
        return result


class GenieRunner:
    def __init__(self, gateway=connect_tools, planner=None):
        self.gateway = gateway
        self.graph = build_graph(InMemorySaver(), **({"planner": planner} if planner else {}))
        self.locks = {}

    async def chat(self, user_id: UUID, thread_id: UUID, token: str, message: str, emit=None):
        key = f"{user_id}:{thread_id}"
        lock = self.locks.setdefault(key, asyncio.Lock())
        url = os.environ.get("MCP_BASE_URL", "http://127.0.0.1:8000").rstrip("/") + "/mcp"
        async with lock:
            async with self.gateway(url, token) as tools:
                if emit:
                    tools = TracedTools(tools, emit)
                state = await self.graph.ainvoke(
                    {"incoming": message},
                    config={"configurable": {"thread_id": key}},
                    context={"tools": tools},
                )
        return {"thread_id": thread_id, "message": state["reply"], "awaiting_confirmation": bool(state.get("pending"))}
