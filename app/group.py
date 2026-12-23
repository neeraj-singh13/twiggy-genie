"""Find a lowest-cost assignment with distinct dish names at one venue."""
from collections import defaultdict
import re
from typing import Literal

from pydantic import Field
from app.core import StrictModel, Diet


class Diner(StrictModel):
    diet: Diet
    allergens: list[Literal["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"]]


class Group(StrictModel):
    budget: int = Field(strict=True, ge=1, le=1000000)
    diners: list[Diner] = Field(min_length=2, max_length=6)


def cheapest(rows, group, allowed):
    menus = defaultdict(lambda: defaultdict(list))
    for d in rows:
        key = re.sub(r"\s*\((regular|special|combo|large|small)\)$", "", d["name"].casefold()).strip()
        menus[d["restaurant_id"]][key].append(d)

    n = len(group.diners)
    best = None
    # One pass per dish family. A bit represents a diner already assigned a meal.
    for menu in menus.values():
        states = {0: (0, ("",) * n)}
        for variants in menu.values():
            options = [min(((d["price"], d["id"]) for d in variants
                            if allowed(d, diner.diet, [])), default=None) for diner in group.diners]
            for mask, (total, ids) in list(states.items()):
                for i, option in enumerate(options):
                    bit = 1 << i
                    if mask & bit or not option:
                        continue
                    price, dish = option
                    candidate = total + price, ids[:i] + (dish,) + ids[i+1:]
                    if candidate[0] <= group.budget and candidate < states.get(mask | bit, (float("inf"), ())):
                        states[mask | bit] = candidate
        solution = states.get((1 << n) - 1)
        if solution and (not best or solution < best):
            best = solution
    return best

