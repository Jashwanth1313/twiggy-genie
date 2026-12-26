from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from . import services as s
from .db import Dish, get_db
from .guardrails import violations
from .security import current

router = APIRouter(prefix="/api")
def uid(token=Depends(current)): return token.user_id

class Qty(BaseModel):
    quantity: int = Field(ge=0, le=50)
class Preview(BaseModel):
    max_total: int | None = Field(None, gt=0)
class Place(BaseModel):
    confirmation_id: str
    approve_over_budget: bool = False
    approve_large_order: bool = False

@router.get("/restaurants")
def restaurants(city: str | None = None, cuisine: str | None = None, min_rating: float | None = None,
                vegetarian: bool | None = None, budget: int | None = None, max_eta: int | None = None,
                limit: int = Query(10, ge=1, le=50), dish: str | None = None, u=Depends(uid), db=Depends(get_db)):
    return s.search(db, u, city, cuisine, min_rating, vegetarian, budget, max_eta, limit, dish)
@router.get("/restaurants/{rid}")
def restaurant(rid: str, u=Depends(uid), db=Depends(get_db)):
    r = s.row(s.need(db, s.Restaurant, rid))
    return r | {"accepting_orders": s.is_open(r)}
@router.get("/restaurants/{rid}/menu")
def menu(rid: str, max_price: int | None = None, min_spice: int | None = None, max_spice: int | None = None,
         exclude: list[str] = Query([]), max_eta: int | None = None, u=Depends(uid), db=Depends(get_db)):
    try:
        return s.menu(db, u, rid, max_price, min_spice, max_spice, exclude, max_eta=max_eta)
    except ValueError as e:
        raise s.Rejected(str(e), 422)
@router.get("/dishes/{did}")
def dish(did: str, u=Depends(uid), db=Depends(get_db)):
    d, p = s.row(s.need(db, Dish, did)), s.need(db, s.Profile, u)
    return d | {"violations": violations(d, p.diet, p.allergens)}
@router.get("/cart")
def cart(u=Depends(uid), db=Depends(get_db)): return s.quote(db, u)
@router.post("/cart/items/{did}")
def add(did: str, body: Qty, u=Depends(uid), db=Depends(get_db)): return s.set_item(db, u, did, body.quantity, add=True)
@router.put("/cart/items/{did}")
def put(did: str, body: Qty, u=Depends(uid), db=Depends(get_db)): return s.set_item(db, u, did, body.quantity)
@router.post("/orders/preview")
def preview(body: Preview, u=Depends(uid), db=Depends(get_db)): return s.preview(db, u, body.max_total)
@router.post("/orders", status_code=201)
def place(body: Place, u=Depends(uid), db=Depends(get_db)): return s.place(db, u, **body.model_dump())
@router.get("/orders/{oid}")
def track(oid: int, u=Depends(uid), db=Depends(get_db)): return s.track(db, u, oid)
@router.post("/orders/{oid}/cancel")
def cancel(oid: int, u=Depends(uid), db=Depends(get_db)): return s.cancel(db, u, oid)
