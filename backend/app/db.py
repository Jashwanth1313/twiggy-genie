import os
from datetime import datetime, timezone
from sqlalchemy import JSON, CheckConstraint, ForeignKey, UniqueConstraint, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped as M, Session, mapped_column as col

def now(): return datetime.now(timezone.utc)
def url(): return os.getenv("DATABASE_URL", "sqlite:///twiggy.db")
def user_fk(**kw): return col(ForeignKey("users.id"), index=True, **kw)

class Base(DeclarativeBase): pass
class Id:
    id: M[int] = col(primary_key=True)
    created_at: M[datetime] = col(default=now)

class Restaurant(Base):
    __tablename__ = "restaurants"
    id: M[str] = col(primary_key=True)
    name: M[str]; city: M[str] = col(index=True); cuisine: M[str] = col(index=True)
    description: M[str]; lat: M[float]; lng: M[float]; rating: M[float]
    open_hours: M[str]; is_open: M[bool]; price_band: M[int]
class Dish(Base):
    __tablename__ = "dishes"
    id: M[str] = col(primary_key=True)
    restaurant_id: M[str] = col(ForeignKey("restaurants.id"), index=True)
    name: M[str]; veg_type: M[str]; jain_friendly: M[bool]; spice_level: M[int]
    allergens: M[list | None] = col(JSON(none_as_null=True))
    price: M[int]; prep_minutes: M[int]; rating: M[float]

class User(Id, Base):
    __tablename__ = "users"
    name: M[str]; email: M[str | None] = col(unique=True)
    password_hash: M[str | None]; is_eval: M[bool] = col(default=False)
class Profile(Base):
    __tablename__ = "user_profiles"
    user_id: M[int] = col(ForeignKey("users.id"), primary_key=True)
    address: M[str]; city: M[str]; diet: M[str]
    allergens: M[list] = col(JSON); budget: M[int]
class Token(Id, Base):
    __tablename__ = "authentication_tokens"
    user_id: M[int] = user_fk(); token_hash: M[str] = col(unique=True)
    expires_at: M[datetime]; revoked: M[bool] = col(default=False)
class Cart(Id, Base):
    __tablename__ = "carts"
    user_id: M[int] = user_fk(unique=True)
    restaurant_id: M[str | None] = col(ForeignKey("restaurants.id"))
    version: M[int] = col(default=1)
class CartItem(Id, Base):
    __tablename__ = "cart_items"
    cart_id: M[int] = col(ForeignKey("carts.id"), index=True)
    dish_id: M[str] = col(ForeignKey("dishes.id")); quantity: M[int]
    __table_args__ = (UniqueConstraint("cart_id", "dish_id"), CheckConstraint("quantity > 0"))
class Confirmation(Id, Base):
    __tablename__ = "order_confirmations"
    user_id: M[int] = user_fk(); code_hash: M[str] = col(unique=True)
    cart_version: M[int]; total: M[int]; snapshot: M[dict] = col(JSON)
    expires_at: M[datetime]; used_at: M[datetime | None]
class Order(Id, Base):
    __tablename__ = "orders"
    user_id: M[int] = user_fk(); restaurant_id: M[str] = col(ForeignKey("restaurants.id"))
    confirmation_id: M[int] = col(ForeignKey("order_confirmations.id"), unique=True)
    status: M[str] = col(default="PLACED", index=True); total: M[int]; address: M[str]
    updated_at: M[datetime] = col(default=now, onupdate=now)
class OrderItem(Id, Base):
    __tablename__ = "order_items"
    order_id: M[int] = col(ForeignKey("orders.id"), index=True)
    dish_id: M[str] = col(ForeignKey("dishes.id")); quantity: M[int]; unit_price: M[int]
class ChatSession(Id, Base):
    __tablename__ = "conversation_sessions"
    user_id: M[int] = user_fk()
class Message(Id, Base):
    __tablename__ = "messages"
    session_id: M[int] = col(ForeignKey("conversation_sessions.id"), index=True)
    role: M[str]; content: M[str]
class Preference(Id, Base):
    __tablename__ = "user_preferences"
    user_id: M[int] = user_fk(); key: M[str]; value: M[str]
    __table_args__ = (UniqueConstraint("user_id", "key"),)

_engines = {}
def get_db():
    engine = _engines.setdefault(url(), create_engine(url()))
    with Session(engine) as session:
        yield session
