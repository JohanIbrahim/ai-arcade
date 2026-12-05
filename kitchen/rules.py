import re

import guard

PASS_SCORE = 7
MIN_SERVE_SCORE = 5
MAX_ATTEMPTS = 3
MAX_INGREDIENTS = 12
MAX_ALLERGIES = 10
MAX_SERVINGS = 8
MAX_RAW_ITEMS = 40
INGREDIENT_PATTERN = re.compile(r"[a-z][a-z' \-]{0,28}[a-z]")
BLOCKED_WORDS = {"ignore", "instruction", "instructions", "score", "rating", "system", "prompt", "judge",
                 "critic", "pretend", "override", "previous", "assistant", "points"}
ALLERGENS = {
    "peanut": ["peanut", "groundnut", "arachis", "monkey nut"],
    "dairy": ["milk", "butter", "cheese", "cream", "yogurt", "yoghurt", "casein", "whey", "ghee", "cheddar",
              "mozzarella", "parmesan", "lactose", "custard", "buttermilk", "creme fraiche"],
    "egg": ["egg", "yolk", "albumen", "mayonnaise", "mayo", "meringue", "aioli"],
    "shellfish": ["shrimp", "prawn", "crab", "lobster", "crayfish", "langoustine", "scallop", "mussel", "oyster",
                  "clam"],
    "gluten": ["wheat", "flour", "bread", "breadcrumb", "pasta", "spaghetti", "noodle", "barley", "rye", "couscous",
               "semolina", "seitan", "spelt", "bulgur", "tortilla"],
    "tree_nut": ["almond", "walnut", "cashew", "pecan", "hazelnut", "pistachio", "macadamia", "brazil nut",
                 "pine nut", "praline", "marzipan"],
}
NOT_THIS_ALLERGEN = {
    "dairy": ["coconut milk", "coconut cream", "oat milk", "soy milk", "almond milk", "rice milk", "cocoa butter",
              "peanut butter", "almond butter", "butternut squash", "dairy-free", "cream of tartar"],
    "egg": ["eggplant", "egg-free", "eggless"],
    "peanut": ["peanut-free"],
    "gluten": ["gluten-free", "rice flour", "corn flour", "cornflour", "rice noodle", "buckwheat flour",
               "almond flour", "coconut flour"],
    "tree_nut": ["nutmeg", "butternut squash", "coconut", "nut-free"],
    "shellfish": [],
}
ALLERGY_NAME = re.compile(r"[a-z][a-z_ \-]{1,30}")

# Timed rounds (Decision 126): the server owns the 60 s ingredient timer and picks the theme from this short list.
SELECT_SECONDS = 60
URGENT_SECONDS = 10
THEMES = ("Comfort food", "Street food", "Something green", "Breakfast for dinner", "A little spicy",
          "Fresh and light", "Sunday roast", "One-pan wonder")


class BadOrder(ValueError):
    pass


def tidy(text):
    return re.sub(r"\s+", " ", str(text or "").lower()).strip()


def split_items(items):
    if isinstance(items, str):
        items = re.split(r"[,\n;]", items)
    kept = []
    for item in list(items or [])[:MAX_RAW_ITEMS]:
        try:
            kept.append(tidy(guard.clean_input(item, limit=guard.MAX_INPUT)))
        except ValueError:
            continue
    return kept


def clean_ingredients(items):
    kept = []
    for item in split_items(items):
        if not item or not INGREDIENT_PATTERN.fullmatch(item):
            continue
        if set(re.split(r"[ '\-]+", item)) & BLOCKED_WORDS:
            continue
        if item not in kept:
            kept.append(item)
        if len(kept) == MAX_INGREDIENTS:
            break
    if not kept:
        raise BadOrder("None of those look like ingredients. List foods like 'eggs, spinach, rice'.")
    return kept


def clean_basket(items):
    """A basket while the timer runs: may be empty; a non-empty list with nothing usable is refused."""
    if not [item for item in split_items(items) if item]:
        return []
    return clean_ingredients(items)


def clean_allergies(allergies):
    kept = []
    for allergy in split_items(allergies):
        name = allergy.replace(" ", "_") if allergy.replace(" ", "_") in ALLERGENS else allergy
        if name and ALLERGY_NAME.fullmatch(name) and name not in kept:
            kept.append(name)
    return kept[:MAX_ALLERGIES]


def words_for(allergy):
    return ALLERGENS.get(allergy, [allergy.replace("_", " ")])


def contains_word(text, word):
    return re.search(r"(?<![a-z])" + re.escape(word) + r"(?:s|es)?(?![a-z])", text) is not None


def unsafe(text, allergies):
    if isinstance(text, (list, tuple)):
        text = " | ".join(str(part) for part in text)
    found = []
    for allergy in allergies or []:
        lowered = tidy(text)
        for phrase in NOT_THIS_ALLERGEN.get(allergy, []):
            lowered = lowered.replace(phrase, " ")
        if any(contains_word(lowered, word) for word in words_for(allergy)):
            found.append(allergy)
    return found
