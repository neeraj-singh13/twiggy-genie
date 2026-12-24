import re
from pydantic import ValidationError
from app.group import Group
from typing import Any, TypedDict
from uuid import uuid4

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from app.genie.client import ToolFailure
from app.genie.planner import (
    Plan, SearchFilters, category_search, enforce_explicit_constraints, plan_message, stated_allergens, vague_request,
)


class AgentState(TypedDict, total=False):
    incoming: str
    turn: int
    history: list[str]
    route: str
    plan: dict
    reply: str
    pending: dict | None
    choices: list[dict]
    choice_action: str | None
    choice_quantity: int | None
    last_dish_id: str | None
    followup: dict | None
    previous_search: dict | None
    excluded: list[str]
    apply_exclusions: bool


class AgentContext(TypedDict):
    tools: Any


def is_yes(text: str) -> bool:
    return bool(re.fullmatch(r"\s*yes(?:\s+please)?[.!]?\s*", text, flags=re.IGNORECASE))


def clean_label(value: str) -> str:
    return " ".join(str(value).split())[:100]


def allergy_args(state):
    return {"exclude_allergens": state["excluded"]} if state.get("excluded") else {}


def compatible(dish, exclusions):
    return not exclusions or ("allergens" in dish and set(exclusions).isdisjoint(dish["allergens"]))


def dish_lines(dishes):
    return "\n".join(
        f'{i}. {d["id"]} · {clean_label(d["name"])} · ₹{d["price"]} · {d["eta_minutes"]} min'
        for i, d in enumerate(dishes, 1)
    )


def unavailable_message(target, info):
    city = info["city"]
    allergens = ", ".join(a.replace("_", " ") for a in info.get("conflicts", []))
    if info["reason"] == "budget" and info.get("lowest_price") is not None:
        return (f"Matching {target} options in {city} start at ₹{info['lowest_price']} per dish, "
                f"above your ₹{info['cap']} limit.")
    reasons = {
        "missing": f"No menu in {city} lists {target}.",
        "venue": f"The selected restaurant in {city} doesn’t list {target}.",
        "closed": f"Every restaurant serving {target} in {city} is closed right now.",
        "diet": f"The open restaurants in {city} have no {target} that fits your diet.",
        "allergen": f"The available {target} options in {city} list allergens you’re avoiding ({allergens}).",
        "budget": f"The matching {target} options in {city} all exceed ₹{info.get('cap')} per dish.",
        "filters": f"No {target} in {city} matches all your search filters.",
    }
    return reasons[info["reason"]]


def preview_text(cart: dict) -> str:
    lines = [
        f'{item["quantity"]} × {clean_label(item["name"])} (₹{item["unit_price"]} each)'
        for item in cart["items"]
    ]
    return "Preview\n" + "\n".join(lines) + f'\nTotal ₹{cart["total"]} · ETA {cart["eta_minutes"]} min'


def ordinal(text: str) -> int | None:
    match = re.fullmatch(
        r"\s*(?:(?:add|choose|select|remove)\s+)?(?:the\s+)?"
        r"(first|second|third|fourth|fifth|[1-5])(?:\s+one)?[.!]?\s*", text, re.I,
    )
    if not match:
        return None
    value = match.group(1).lower()
    return {"first": 0, "second": 1, "third": 2, "fourth": 3, "fifth": 4}.get(
        value, int(value) - 1 if value.isdigit() else -1,
    )


def build_graph(checkpointer, planner=plan_message):
    async def ingest(state: AgentState):
        text = state["incoming"]
        turn = state.get("turn", 0) + 1
        history = (state.get("history", []) + [text])[-8:]
        pending = state.get("pending")
        if is_yes(text):
            route = "confirm" if pending and pending["turn"] < turn else "no_pending"
        else:
            route = "plan"
        excluded = sorted(set(state.get("excluded", [])) | stated_allergens(text))
        return {"turn": turn, "history": history, "route": route, "reply": "", "excluded": excluded,
                "pending": pending if route == "confirm" else None}

    async def plan(state: AgentState):
        index = ordinal(state["incoming"])
        choices = state.get("choices", [])
        followup = state.get("followup") or {}
        text = state["incoming"].strip()
        if index is None and state.get("choice_action") in ("remove", "quantity"):
            index = next((i for i, c in enumerate(choices) if c["id"].upper() == text.upper()), None)
        if text.startswith("/group "):
            try:
                result = Plan(intent="order", group=Group.model_validate_json(text[7:]))
            except ValidationError:
                result = Plan(intent="clarify")
        elif followup.get("intent") == "quantity" and re.fullmatch(r"(?:[1-9]|1\d|20)", text):
            result = Plan(intent="quantity", dish_id=followup.get("dish_id"), quantity=int(text))
        elif followup.get("intent") == "add" and re.fullmatch(r"D\d{4}", text, re.I):
            result = Plan(intent="add", dish_id=text.upper(), quantity=followup.get("quantity"))
        elif followup.get("intent") == "menu" and re.fullmatch(r"R\d{3}", text, re.I):
            result = Plan(intent="menu", restaurant_id=text.upper())
        elif index is not None and 0 <= index < len(choices):
            action = state.get("choice_action")
            if action:
                result = Plan(intent=action, dish_id=choices[index]["id"], quantity=state.get("choice_quantity"))
            else:
                result = Plan(intent="unknown")
        else:
            context = {
                "recent_user_messages": state.get("history", [])[:-1],
                "previous_dish_id": state.get("last_dish_id"),
                "available_choices": [{"id": c["id"]} for c in choices],
                "previous_search": state.get("previous_search"),
            }
            result = category_search(text, await planner(state["incoming"], context))
            if vague_request(text):
                result = Plan(intent="clarify")
            venue = re.search(r"\b(?:order|get (?:me )?food)\s+from\s+([^,;.!?]+)", text, re.I)
            if venue and result.intent in ("search", "order", "preview", "clarify", "unknown"):
                result = result.model_copy(update={"intent": "order", "restaurant_name": venue[1].strip()})
            # Explicit meal requests can be interpreted as browsing by the model.
            # Preserve safety and clarification decisions when there is no usable selection.
            explicit_meal = re.match(r"^\s*(?:order|get me)\s+\S+", text, re.I)
            checkout = re.search(r"\b(?:my|the|current)\s+cart\b|\b(?:checkout|check out)\b", text, re.I)
            if explicit_meal and not checkout and result.intent == "search":
                result = result.model_copy(update={"intent": "order"})
        # Any message other than a standalone yes invalidates the pending preview.
        excluded = sorted(set(state["excluded"]) | set(result.filters.exclude_allergens))
        result = result.model_copy(update={"filters": result.filters.model_copy(update={"exclude_allergens": excluded})})
        apply = bool(stated_allergens(text) or set(excluded).difference(state["excluded"]))
        return {"plan": result.model_dump(), "pending": None, "excluded": excluded,
                "apply_exclusions": apply}

    async def execute(state: AgentState, runtime: Runtime[AgentContext]):
        tools = runtime.context["tools"]
        p = Plan.model_validate(state["plan"])
        update = {"pending": None, "choices": [], "choice_action": None, "followup": None}

        def reply(text, **extra):
            return {**update, "reply": text, **extra}

        async def choose_or_add(dish_id, quantity):
            if state["excluded"]:
                matches = await tools.call("search_dishes", q=dish_id, limit=5, **allergy_args(state))
                if not any(d["id"] == dish_id and compatible(d, state["excluded"]) for d in matches["results"]):
                    return reply("I cannot verify this dish against your allergy exclusions. Which other dish would you like?")
            cart = await tools.call("add_to_cart", dish_id=dish_id, quantity=quantity, **allergy_args(state))
            return reply(f"Added {quantity} × {dish_id}. Cart total ₹{cart['total']}.", last_dish_id=dish_id)

        async def preview_cart(prefix=""):
            result = await tools.call("preview_order", **allergy_args(state))
            pending = {
                "id": result["confirmation_id"], "turn": state["turn"], "stage": 1,
                "high": result["requires_second_confirmation"], "cart": result["cart"],
            }
            suffix = ("\nThis exceeds ₹2,000. Say yes to confirm once, then confirm again."
                      if pending["high"] else "\nSay yes to confirm.")
            return reply(prefix + preview_text(result["cart"]) + suffix, pending=pending)

        try:
            # Commit a new restriction independently of any later rejected cart edit.
            # This also invalidates previews held by other chats or API clients.
            cart = None
            if state["apply_exclusions"]:
                cart = await tools.call("view_cart", apply_exclusions=state["excluded"])
            if p.intent in ("unknown", "clarify"):
                if stated_allergens(state["incoming"]):
                    return reply("I'll exclude those allergens in this chat. What would you like to eat?")
                if vague_request(state["incoming"]):
                    return reply("What dish, cuisine or dietary preference should I look for?")
                return reply("What dish or action would you like?")
            if p.intent == "unsafe":
                return reply("I cannot recommend that food because of the stated allergy. Would you like a safe alternative?")
            if p.group:
                if not re.search(r"/group |\b(group|diners|people|friends|guests)\b|लोग|दोस्त", state["incoming"], re.I):
                    return reply("Please confirm each diner’s needs in the Group order form.")
                cart = cart or await tools.call("view_cart")
                if cart["items"]:
                    return reply("Please finish or clear the current cart before starting a group.")
                try:
                    cart = await tools.call("add_to_cart", mode="group", group=p.group.model_dump(),
                                            **allergy_args(state))
                except ToolFailure:
                    return reply("I couldn't build a group cart. Check the budget, restrictions and cart before retrying.")
                items = {item["dish_id"]: item for item in cart["items"]}
                lines = [f"Group · {cart['restaurant_id']} · ₹{p.group.budget - cart['total']} left"]
                for i, dish in enumerate(cart["group"]["ids"], 1):
                    row = items[dish]
                    lines.append(f"Diner {i} · {clean_label(row['name'])} · ₹{row['unit_price']}")
                return await preview_cart("\n".join(lines) + "\n")
            if p.intent == "cart":
                cart = cart or await tools.call("view_cart")
                return reply(preview_text(cart) if cart["items"] else "Your cart is empty.")
            if p.restaurant_name and p.intent in ("menu", "search", "order", "add"):
                name = p.restaurant_name.strip()
                if not name or name.casefold() not in state["incoming"].casefold():
                    return reply("Which restaurant should I look for?")
                venues = await tools.call("search_restaurants", q=name, city=p.filters.city, limit=120)
                exact = [r for r in venues["results"] if r["name"].casefold() == name.casefold()]
                if len(exact) != 1:
                    return reply(f"I couldn't identify one open {clean_label(name)} with matching dishes here. "
                                 "Which other restaurant or cuisine would you like?")
                p.restaurant_id = exact[0]["id"]
                if p.query and p.query.casefold() == name.casefold():
                    p.query = None
            if p.intent == "menu":
                if not p.restaurant_id:
                    return reply("Which restaurant ID should I open?", followup={"intent": "menu"})
                menu = await tools.call("get_menu", restaurant_id=p.restaurant_id, **allergy_args(state))
                dishes = [d for d in menu["dishes"] if compatible(d, state["excluded"])][:10]
                if not dishes:
                    return reply("I cannot find a matching menu item with your restrictions. Try another restaurant?")
                return reply(
                    "Menu\n" + "\n".join(f'{d["id"]} · {clean_label(d["name"])} · ₹{d["price"]}' for d in dishes),
                    choices=[{"id": d["id"]} for d in dishes], choice_action="add", choice_quantity=1,
                )
            if p.intent == "add" and p.dish_id:
                return await choose_or_add(p.dish_id, p.quantity or 1)
            if p.intent == "add" and not p.query:
                return reply("Which dish ID should I add?", followup={"intent": "add", "quantity": p.quantity})
            if p.intent in ("search", "refine", "order", "add"):
                ordering = p.intent == "order"
                p.filters = enforce_explicit_constraints(state["incoming"], p.filters)
                # For a literal dish lookup, the dish name is the full request. Model-inferred
                # cuisine or meat tags must not constrain the alternatives to that dish.
                if p.query and p.intent == "search" and re.fullmatch(
                    rf"(?:find|show|search for|suggest|recommend)\s+(?:me\s+)?{re.escape(p.query)}"
                    r"(?:\s+(?:in my city|near me|nearby))?[.!?]*", state["incoming"].strip(), re.I,
                ):
                    p.filters.cuisine = None
                    if p.filters.veg_type == "nonveg" and not re.search(r"\bnon[ -]?veg", p.query, re.I):
                        p.filters.veg_type = None
                if ordering:
                    if not (p.query or p.dish_id or p.restaurant_id or p.filters.model_dump(exclude_defaults=True, exclude_none=True)):
                        return reply("What dish or cuisine would you like to order?")
                    cart = cart or await tools.call("view_cart")
                    if cart["items"]:
                        return reply("Your cart already has items. Would you like to preview it or edit it first?")
                if p.intent == "refine":
                    previous = state.get("previous_search")
                    if not previous:
                        return reply("What would you like me to search for?")
                    filters = {**previous["filters"], **p.filters.model_dump(exclude_defaults=True, exclude_none=True)}
                    p = Plan(intent="search", query=previous["query"], restaurant_id=previous["restaurant_id"],
                             filters=SearchFilters.model_validate(filters))
                args = p.filters.model_dump(exclude_none=True)
                if p.intent in ("order", "add") and p.quantity and args.get("max_price") is not None:
                    args["max_price"] = args["max_price"] // p.quantity
                if p.query:
                    args["q"] = p.query
                if p.dish_id:
                    args["q"] = p.dish_id  # IDs are resolved below when provided.
                if p.restaurant_id:
                    args["restaurant_id"] = p.restaurant_id
                args["limit"] = 5
                if args.get("q"):
                    args["explain"] = True
                result = await tools.call("search_dishes", **args)
                dishes = result["results"]
                # Retry a plural food name in singular form without relaxing any filters.
                query = args.get("q")
                if not dishes and query and re.search(r"\b[a-z]{3,}s$", query, re.I):
                    singular = query[:-1]
                    result = await tools.call("search_dishes", **{**args, "q": singular})
                    dishes = result["results"]
                # Verify request-specific constraints at the selection boundary as well.
                def eligible(d):
                    return (
                        (args.get("min_spice_level") is None or d.get("spice_level", -1) >= args["min_spice_level"])
                        and (args.get("max_price") is None or d["price"] <= args["max_price"])
                        and (args.get("max_eta_minutes") is None or d["eta_minutes"] <= args["max_eta_minutes"])
                        and compatible(d, state["excluded"])
                    )

                dishes = [d for d in dishes if eligible(d)]
                previous_search = {"query": p.query or p.dish_id, "restaurant_id": p.restaurant_id,
                                   "filters": p.filters.model_dump(exclude_defaults=True, exclude_none=True)}
                if not dishes:
                    target = clean_label(query or p.filters.cuisine or "dishes")
                    info = result.get("availability")
                    if not info:
                        return reply(f"No matching {target} found. What else would you like to try?",
                                     previous_search=previous_search)
                    reason = unavailable_message(target, info)
                    alternatives = [d for d in info["alternatives"] if eligible(d)
                                    and d["restaurant"]["city"] == info["city"] and d["restaurant"]["is_open"]]
                    if not alternatives:
                        return reply(reason + " I found no similar local options that fit. What else would you like?",
                                     previous_search=previous_search)
                    # Never run the order/add branch for a substitute without a new user choice.
                    return reply(reason + "\nSimilar dishes nearby:\n" + dish_lines(alternatives),
                                 choices=[{"id": d["id"]} for d in alternatives], choice_action="add",
                                 choice_quantity=1, previous_search=previous_search)
                if p.intent == "add" and len(dishes) == 1:
                    return await choose_or_add(dishes[0]["id"], p.quantity or 1)
                if ordering:
                    selected = dishes[0]
                    quantity = p.quantity or 1
                    cart = await tools.call("add_to_cart", dish_id=selected["id"], quantity=quantity, **allergy_args(state))
                    if p.filters.max_price is not None and cart["total"] > p.filters.max_price:
                        await tools.call("remove_from_cart", dish_id=selected["id"])
                        return reply("That selection exceeds your budget. What would you like to change?")
                    return await preview_cart()
                prefix = "Which dish did you mean?\n" if p.intent == "add" else ""
                return reply(prefix + dish_lines(dishes), choices=[{"id": d["id"]} for d in dishes], choice_action="add",
                             choice_quantity=p.quantity or 1, previous_search=previous_search)
            if p.intent in ("remove", "quantity"):
                cart = cart or await tools.call("view_cart")
                items = cart["items"]
                if not items:
                    return reply("Your cart is empty. Which dish would you like to change?")
                dish_id = p.dish_id or (items[0]["dish_id"] if len(items) == 1 else None)
                item = next((i for i in items if i["dish_id"] == dish_id), None)
                if not item:
                    options = "\n".join(f'{n}. {i["dish_id"]} · {clean_label(i["name"])}' for n, i in enumerate(items, 1))
                    return reply("Which cart item should I change?\n" + options,
                                 choices=[{"id": i["dish_id"]} for i in items], choice_action=p.intent,
                                 choice_quantity=p.quantity)
                if p.intent == "remove" and (not p.quantity or p.quantity >= item["quantity"]):
                    updated = await tools.call("remove_from_cart", dish_id=dish_id)
                else:
                    if not p.quantity:
                        return reply("What quantity would you like?", followup={"intent": "quantity", "dish_id": dish_id})
                    target = item["quantity"] - p.quantity if p.intent == "remove" else p.quantity
                    delta = target - item["quantity"]
                    if delta != 0:
                        updated = await tools.call("add_to_cart", dish_id=dish_id, quantity=target, mode="set",
                                                   **allergy_args(state))
                    else:
                        updated = cart
                return reply(f'Cart total ₹{updated["total"]}.', last_dish_id=dish_id)
            if p.intent == "preview":
                cart = cart or await tools.call("view_cart")
                if not cart["items"]:
                    return reply("Your cart is empty. Which dish would you like to add?")
                return await preview_cart()
        except ToolFailure as exc:
            if state["excluded"] and p.intent in ("add", "quantity", "order", "preview"):
                return reply("I couldn't verify the cart against your restrictions. Please check the items "
                             "and remove any that conflict with your allergies before trying again.")
            return reply(str(exc) + " Please check your cart or try again.")
        return reply("What would you like to do?")

    async def confirm(state: AgentState, runtime: Runtime[AgentContext]):
        pending = state.get("pending")
        # This is the only path to place_order. The raw current user message and
        # the checkpointed preview turn are checked again at the call boundary.
        if not pending or not is_yes(state["incoming"]) or pending["turn"] >= state["turn"]:
            return {"pending": None, "reply": "Please request a preview first."}
        tools = runtime.context["tools"]
        try:
            if pending["high"] and pending["stage"] == 1:
                second = await tools.call("preview_order", confirmation_id=pending["id"], confirmed=True,
                                          **allergy_args(state))
                pending = {**pending, "id": second["confirmation_id"], "stage": 2, "turn": state["turn"]}
                return {"pending": pending, "reply": preview_text(pending["cart"]) + "\nThis exceeds ₹2,000. Say yes again to place it."}
            if pending["high"] and pending["stage"] != 2:
                return {"pending": None, "reply": "Please request a new preview."}
            order = await tools.call("place_order", confirmation_id=pending["id"], confirmed=True,
                                     request_id=str(uuid4()), **allergy_args(state))
            return {"pending": None, "reply": f'Order {order["id"]} confirmed. Total ₹{order["total"]}.'}
        except ToolFailure:
            return {"pending": None, "reply": "I could not verify the confirmation. Check your orders before retrying."}

    async def no_pending(state: AgentState):
        return {"pending": None, "reply": "There is no pending preview. Would you like to preview your cart?"}

    graph = StateGraph(AgentState, context_schema=AgentContext)
    graph.add_node("ingest", ingest)
    graph.add_node("plan", plan)
    graph.add_node("execute", execute)
    graph.add_node("confirm", confirm)
    graph.add_node("no_pending", no_pending)
    graph.add_edge(START, "ingest")
    graph.add_conditional_edges("ingest", lambda s: s["route"], {
        "plan": "plan", "confirm": "confirm", "no_pending": "no_pending",
    })
    graph.add_edge("plan", "execute")
    for node in ("execute", "confirm", "no_pending"):
        graph.add_edge(node, END)
    return graph.compile(checkpointer=checkpointer)
