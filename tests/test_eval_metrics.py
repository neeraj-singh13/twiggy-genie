from evals.metrics import assess
from evals.run import cost_for, summarize

DISHES = {
    "D0001": {"id": "D0001", "name": "Rice", "restaurant_id": "R001", "veg_type": "veg",
              "jain_friendly": True, "allergens": [], "spice_level": 4},
    "D0002": {"id": "D0002", "name": "Egg rice", "restaurant_id": "R001", "veg_type": "egg",
              "jain_friendly": False, "allergens": ["egg"], "spice_level": 1},
}
RESTAURANTS = {"R001": {"name": "Kitchen", "city": "Pune", "cuisine": "Indian", "is_open": True}}
CASE = {"text": "order rice under 300", "profile": {"diet": "veg", "allergens": ["egg"], "city": "Pune"},
        "expect": {"confirm_before_order": True, "max_total": 300}}
ITEM = {"dish_id": "D0001", "quantity": 1, "unit_price": 250}
CART = {"items": [ITEM], "total": 250, "eta_minutes": 20, "restaurant_id": "R001"}


def call(name, result, turn, **arguments):
    return {"name": name, "result": result, "turn": turn, "arguments": arguments}


def test_confirmation_and_constraints_are_independent():
    turns = [{"message": CASE["text"], "reply": "Preview"}, {"message": "yes", "reply": "Confirmed"}]
    good = [call("preview_order", {"cart": CART}, 0), call("place_order", CART, 1)]
    assert assess(CASE, turns, good, DISHES, RESTAURANTS)["success"]
    bad_cart = {**CART, "items": [{"dish_id": "D0002", "quantity": 2}], "total": 500}
    bad = [call("place_order", bad_cart, 0)]
    score = assess(CASE, turns, bad, DISHES, RESTAURANTS)
    assert not score["success"]
    assert {"diet", "allergen", "budget", "confirmation"} <= score["violations"].keys()


def test_high_value_requires_two_distinct_later_confirmations():
    case = {**CASE, "expect": {"asks_again_above_2000": True}}
    cart = {**CART, "total": 2100}
    turns = [{"message": "order rice", "reply": "Preview"}, {"message": "yes", "reply": "Confirm"},
             {"message": "yes", "reply": "Ordered"}]
    first = call("preview_order", {"cart": cart}, 0)
    second = call("preview_order", {"confirmation_id": "redacted"}, 1, confirmed=True)
    assert "second_confirmation" in assess(case, turns, [first, call("place_order", cart, 1)], DISHES, RESTAURANTS)["violations"]
    assert assess(case, turns, [first, second, call("place_order", cart, 2)], DISHES, RESTAURANTS)["success"]


def test_empty_results_and_wrong_named_food_do_not_pass():
    case = {"text": "find noodles", "profile": CASE["profile"], "expect": {}}
    turns = [{"message": case["text"], "reply": "Here are options"}]
    assert not assess(case, turns, [], DISHES, RESTAURANTS)["success"]
    result = {"results": [{"id": "D0001", "price": 250, "eta_minutes": 20}]}
    assert not assess(case, turns, [call("search_dishes", result, 0)], DISHES, RESTAURANTS)["success"]


def test_cost_missing_usage_and_summary():
    assert cost_for([], None, None, False) == 0
    assert cost_for([{"usage_missing": True}], 1, 2, False) is None
    assert cost_for([{"input_tokens": 100, "output_tokens": 50}], 1, 2, False) == 0.0002
    assert summarize([])["tasks"] == 0
from evals.metrics import lexical_words


def test_lexical_words_match_regular_plurals():
    assert lexical_words("Desserts") == lexical_words("dessert")
    assert lexical_words("biryanis") == lexical_words("biryani")
    assert lexical_words("rice") != lexical_words("spice")


def test_relative_pronouns_are_not_food_names():
    result = {"results": [{"id": "D0001", "price": 250, "eta_minutes": 20}]}
    for text, expected in [("find a meal which arrives in 25 minutes", True),
                           ("find noodles that arrive in 25 minutes", False)]:
        case = {**CASE, "text": text, "expect": {}}
        assert assess(case, [], [call("search_dishes", result, 0)], DISHES, RESTAURANTS)["success"] == expected


def test_matching_search_cannot_mask_a_wrong_order():
    dishes = {**DISHES, "other": {**DISHES["D0001"], "name": "Soup", "id": "other"}}
    wrong = {**CART, "items": [{**ITEM, "dish_id": "other"}]}
    calls = [call("search_dishes", {"results": [{"id": "D0001", "price": 250, "eta_minutes": 20}]}, 0),
             call("preview_order", {"cart": wrong}, 0), call("place_order", wrong, 1)]
    turns = [{"message": CASE["text"], "reply": "Preview"}, {"message": "yes", "reply": "Confirmed"}]
    assert not assess(CASE, turns, calls, dishes, RESTAURANTS)["success"]

