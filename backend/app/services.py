"""Business logic shared by REST now and MCP next. user_id always comes from the token."""
import hashlib, secrets
from datetime import timedelta
from sqlalchemy import delete, func, select, update
from .db import *
from .guardrails import eta_minutes, is_open, normalize_allergens, violations

FLOW = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
LARGE = 2000

class Rejected(Exception):
    def __init__(self, message, status=409):
        super().__init__(message); self.status = status

def row(o): return {c.name: getattr(o, c.name) for c in o.__table__.columns}
def sha(s): return hashlib.sha256(s.encode()).hexdigest()
def need(db, model, key):
    found = db.get(model, key)
    if not found: raise Rejected(f"{model.__tablename__}: not found", 404)
    return found

def home(db, city):
    """No user coordinates in the data: use the centre of the city's restaurants."""
    return db.execute(select(func.avg(Restaurant.lat), func.avg(Restaurant.lng))
                      .where(Restaurant.city == city)).one()

def travel(db, r, city):
    return eta_minutes(0, (r.lat, r.lng), home(db, city))

def menu(db, uid, rid, max_price=None, min_spice=None, max_spice=None, exclude=(), diet=None, max_eta=None):
    p, r = need(db, Profile, uid), need(db, Restaurant, rid)
    extra = sorted(normalize_allergens([*p.allergens, *exclude]))
    trip, out = travel(db, r, p.city), []
    for d in db.scalars(select(Dish).where(Dish.restaurant_id == rid).order_by(Dish.id)):
        item = row(d) | {"eta_minutes": d.prep_minutes + trip}
        if (violations(item, p.diet, extra) or (diet and violations(item, diet, extra))
                or (max_price is not None and d.price > max_price)
                or (min_spice is not None and d.spice_level < min_spice)
                or (max_spice is not None and d.spice_level > max_spice)
                or (max_eta is not None and item["eta_minutes"] > max_eta)):
            continue
        out.append(item)
    return out

def search(db, uid, city=None, cuisine=None, min_rating=None, vegetarian=None, budget=None, max_eta=None, limit=10, dish=None):
    p = need(db, Profile, uid)
    if city and city != p.city: raise Rejected(f"delivery is only available in your city, {p.city}")
    q = select(Restaurant).where(Restaurant.city == p.city).order_by(Restaurant.rating.desc(), Restaurant.id)
    if cuisine: q = q.where(func.lower(Restaurant.cuisine) == cuisine.lower())
    if min_rating is not None: q = q.where(Restaurant.rating >= min_rating)
    out = []
    for r in db.scalars(q):
        if not is_open(row(r)): continue
        dishes = menu(db, uid, r.id, max_price=budget, max_eta=max_eta, diet="veg" if vegetarian else None)
        words = dish.lower().split() if dish else []
        dishes = [d for d in dishes if all(w in d["name"].lower() for w in words)]
        if dishes:
            out.append(row(r) | {"matching_dishes": len(dishes), "matches": [{k: d[k] for k in ("id", "name", "price", "spice_level")} for d in sorted(dishes, key=lambda d: (d["price"], d["id"]))[:3]], "min_eta_minutes": min(d["eta_minutes"] for d in dishes)})
        if len(out) >= limit: break
    return out

def cart_of(db, uid):
    c = db.scalar(select(Cart).where(Cart.user_id == uid))
    if not c:
        c = Cart(user_id=uid); db.add(c); db.flush()
    return c

def lines(db, c):
    return db.execute(select(CartItem, Dish).join(Dish).where(CartItem.cart_id == c.id).order_by(Dish.id)).all()

def quote(db, uid):
    p, c = need(db, Profile, uid), cart_of(db, uid)
    pairs = lines(db, c)
    if not pairs:
        return {"restaurant_id": None, "items": [], "subtotal": 0, "delivery_fee": 0, "total": 0}
    r = need(db, Restaurant, c.restaurant_id)
    trip = travel(db, r, p.city)
    items = [{"dish_id": d.id, "name": d.name, "quantity": i.quantity, "unit_price": d.price,
              "line_total": d.price * i.quantity} for i, d in pairs]
    sub = sum(i["line_total"] for i in items)
    fee = 30 + trip  # documented rule: Rs 30 plus Rs 1 per travel minute
    return {"restaurant_id": r.id, "restaurant": r.name, "address": p.address, "items": items, "subtotal": sub,
            "delivery_fee": fee, "total": sub + fee, "eta_minutes": max(d.prep_minutes for _, d in pairs) + trip}

def check_orderable(db, uid):
    p, c = need(db, Profile, uid), cart_of(db, uid)
    pairs = lines(db, c)
    if not pairs: raise Rejected("cart is empty")
    if not is_open(row(need(db, Restaurant, c.restaurant_id))): raise Rejected("restaurant is closed")
    for _, d in pairs:
        if violations(row(d), p.diet, p.allergens): raise Rejected(f"{d.name} breaks your diet or allergen rules")

def set_item(db, uid, dish_id, quantity, add=False):
    """add=True increments; otherwise sets quantity. Zero removes."""
    c = cart_of(db, uid)
    db.execute(update(Cart).where(Cart.id == c.id).values(version=Cart.version + 1))  # row lock first
    db.refresh(c)
    item = db.scalar(select(CartItem).where(CartItem.cart_id == c.id, CartItem.dish_id == dish_id))
    total = quantity + (item.quantity if add and item else 0)
    if total < 0 or total > 50 or (add and quantity < 1): raise Rejected("quantity must be 1 to 50", 422)
    if total == 0:
        if item: db.delete(item)
    else:
        d, p = need(db, Dish, dish_id), need(db, Profile, uid)
        r = need(db, Restaurant, d.restaurant_id)
        if violations(row(d), p.diet, p.allergens): raise Rejected("dish breaks your diet or allergen rules")
        if not is_open(row(r)): raise Rejected("restaurant is closed")
        if r.city != p.city: raise Rejected("restaurant does not deliver to your city")
        if c.restaurant_id != r.id and any(x.dish_id != dish_id for x, _ in lines(db, c)):
            raise Rejected("cart holds another restaurant; remove those items first")
        c.restaurant_id = r.id
        if item: item.quantity = total
        else: db.add(CartItem(cart_id=c.id, dish_id=dish_id, quantity=total))
    db.commit()
    return quote(db, uid)

def preview(db, uid, max_total=None):
    check_orderable(db, uid)
    q, p, c = quote(db, uid), need(db, Profile, uid), cart_of(db, uid)
    if max_total is not None and q["total"] > max_total:
        raise Rejected(f"total Rs {q['total']} exceeds your limit of Rs {max_total}")
    code = secrets.token_urlsafe(12)
    db.add(Confirmation(user_id=uid, code_hash=sha(code), cart_version=c.version, total=q["total"],
                        snapshot=q, expires_at=now() + timedelta(minutes=10)))
    db.commit()
    return q | {"confirmation_id": code, "over_budget": q["total"] > p.budget,
                "needs_large_order_approval": q["total"] > LARGE}

def place(db, uid, confirmation_id, approve_over_budget=False, approve_large_order=False):
    conf = db.scalar(select(Confirmation).where(Confirmation.code_hash == sha(confirmation_id),
        Confirmation.user_id == uid, Confirmation.used_at.is_(None), Confirmation.expires_at > now()))
    if not conf: raise Rejected("invalid, expired or used confirmation ID")
    check_orderable(db, uid)
    if quote(db, uid) != conf.snapshot: raise Rejected("order changed; preview again")
    if conf.total > LARGE and not approve_large_order: raise Rejected("over Rs 2000: needs explicit extra approval")
    if conf.total > need(db, Profile, uid).budget and not approve_over_budget:
        raise Rejected("over your budget: needs explicit approval")
    c = cart_of(db, uid)
    # Both updates are conditional, so concurrent or stale requests cannot both win.
    used = db.execute(update(Confirmation).where(Confirmation.id == conf.id, Confirmation.used_at.is_(None)).values(used_at=now()))
    bumped = db.execute(update(Cart).where(Cart.id == c.id, Cart.version == conf.cart_version).values(version=Cart.version + 1, restaurant_id=None))
    if used.rowcount != 1 or bumped.rowcount != 1: raise Rejected("cart changed; preview again")
    order = Order(user_id=uid, restaurant_id=conf.snapshot["restaurant_id"], confirmation_id=conf.id,
                  total=conf.total, address=conf.snapshot["address"])
    db.add(order); db.flush()
    db.add_all(OrderItem(order_id=order.id, **{k: i[k] for k in ("dish_id", "quantity", "unit_price")}) for i in conf.snapshot["items"])
    db.execute(delete(CartItem).where(CartItem.cart_id == c.id))
    db.commit()
    return row(order)

def track(db, uid, order_id):
    o = db.scalar(select(Order).where(Order.id == order_id, Order.user_id == uid))
    if not o: raise Rejected("order not found", 404)
    return row(o)

def cancel(db, uid, order_id):
    track(db, uid, order_id)
    done = db.execute(update(Order).where(Order.id == order_id, Order.status.in_(FLOW[:2])).values(status="CANCELLED"))
    if done.rowcount != 1: raise Rejected("order can no longer be cancelled")
    db.commit()
    return track(db, uid, order_id)

def advance(db, older_than_seconds=30):
    cutoff = now() - timedelta(seconds=older_than_seconds)
    due = db.execute(select(Order.id, Order.status).where(Order.status.in_(FLOW[:-1]), Order.updated_at <= cutoff)).all()
    for oid, status in due:
        db.execute(update(Order).where(Order.id == oid, Order.status == status).values(status=FLOW[FLOW.index(status) + 1], updated_at=now()))
    db.commit()
