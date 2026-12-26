"""Deterministic safety rules. Every cart/preview/order path must call these."""
import math
from datetime import datetime, time
from zoneinfo import ZoneInfo

DIETS = {"veg": {"veg"}, "jain": {"veg"}, "eggetarian": {"veg", "egg"},
         "nonveg": {"veg", "egg", "nonveg"}}
KNOWN = {"dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"}
ALIASES = {"peanuts": {"peanut"}, "nuts": {"peanut", "tree_nut"}, "tree nuts": {"tree_nut"},
           "eggs": {"egg"}, "milk": {"dairy"}, "lactose": {"dairy"}, "wheat": {"gluten"},
           "soya": {"soy"}, "prawn": {"shellfish"}}

def normalize_allergens(values):
    """Dataset says 'peanut', requests may say 'peanuts'. Unknown terms raise (fail closed)."""
    out = set()
    for v in values:
        key = v.strip().lower()
        found = ALIASES.get(key, {key})
        if not found <= KNOWN:
            raise ValueError(f"unsupported allergen: {v}")
        out |= found
    return out

def violations(dish, diet, allergens):
    bad = []
    if dish.get("veg_type") not in DIETS[diet]:
        bad.append("diet")
    if diet == "jain" and dish.get("jain_friendly") is not True:
        bad.append("jain")
    user = normalize_allergens(allergens)
    listed = dish.get("allergens")
    if user and listed is None:
        bad.append("allergen_unknown")
    elif user & set(listed or []):
        bad.append("allergen")
    if diet in ("veg", "jain") and "egg" in (listed or []):
        bad.append("egg_in_dish")
    return bad

def is_open(restaurant, now=None):
    if restaurant.get("is_open") is not True:
        return False
    now = (now or datetime.now(ZoneInfo("Asia/Kolkata"))).time()
    start, end = (time.fromisoformat(x) for x in restaurant["open_hours"].split("-"))
    return start <= now < end if start < end else now >= start or now < end

def eta_minutes(prep_minutes, src, dst, kmph=25):
    """Haversine distance at a fixed speed, plus preparation time."""
    a1, o1, a2, o2 = map(math.radians, (*src, *dst))
    h = math.sin((a2-a1)/2)**2 + math.cos(a1)*math.cos(a2)*math.sin((o2-o1)/2)**2
    return prep_minutes + math.ceil(12742 * math.asin(math.sqrt(h)) / kmph * 60)
