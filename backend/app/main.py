import hashlib, hmac, os, secrets
from datetime import timedelta
from typing import Literal
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPBearer
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .db import Profile, Token, User, get_db, now
from .guardrails import normalize_allergens
from .security import current, sha

app = FastAPI(title="Twiggy Commerce API")
City = Literal["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]

class Prefs(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = Field(default_factory=list, max_length=20)
    city: City
    budget: int = Field(gt=0, le=100000)
    @field_validator("allergens")
    @classmethod
    def known(cls, v): return sorted(normalize_allergens(v))
class ProfileIn(Prefs):
    address: str = Field(min_length=3, max_length=300)
class Login(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
class Register(Login, ProfileIn):
    name: str = Field(min_length=1, max_length=100)

def hash_password(pw, salt=None):
    salt = salt or secrets.token_bytes(16)
    return salt.hex() + ":" + hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1).hex()
def issue(db, user_id):
    token = secrets.token_urlsafe(32)
    db.add(Token(user_id=user_id, token_hash=sha(token), expires_at=now() + timedelta(days=30)))
    db.commit()
    return {"token": token}

@app.post("/api/auth/register", status_code=201)
def register(body: Register, db=Depends(get_db)):
    user = User(name=body.name, email=body.email.lower(), password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        raise HTTPException(409, "email already registered")
    db.add(Profile(user_id=user.id, **body.model_dump(include=set(ProfileIn.model_fields))))
    return issue(db, user.id)

@app.post("/api/auth/login")
def login(body: Login, db=Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    stored = user.password_hash if user else "00" * 16 + ":"
    if not hmac.compare_digest(hash_password(body.password, bytes.fromhex(stored[:32])), stored):
        raise HTTPException(401, "wrong email or password")
    return issue(db, user.id)

@app.post("/api/auth/logout", status_code=204)
def logout(token=Depends(current), db=Depends(get_db)):
    token.revoked = True
    db.commit()

@app.get("/api/profile", response_model=ProfileIn)
def read_profile(token=Depends(current), db=Depends(get_db)):
    return db.get(Profile, token.user_id, ).__dict__

@app.put("/api/profile", response_model=ProfileIn)
def write_profile(body: ProfileIn, token=Depends(current), db=Depends(get_db)):
    db.merge(Profile(user_id=token.user_id, **body.model_dump()))
    db.commit()
    return body

@app.post("/api/eval/token")
def eval_token(body: Prefs, db=Depends(get_db)):
    if os.getenv("ENABLE_EVAL_TOKENS", "true") != "true":
        raise HTTPException(404)
    user = User(name="eval", is_eval=True)
    db.add(user)
    db.flush()
    db.add(Profile(user_id=user.id, address=f"{body.city} city centre", **body.model_dump()))
    return issue(db, user.id)

import asyncio, contextlib, logging
from fastapi.responses import JSONResponse
from .api import router
from .services import Rejected, advance
from .mcp_server import mcp, mcp_app
app.include_router(router)

@app.exception_handler(Rejected)
def rejected(_, e):
    return JSONResponse({"detail": str(e)}, status_code=e.status)

def tick():
    for db in get_db():
        advance(db, int(os.getenv("ORDER_STEP_SECONDS", "30")))

@contextlib.asynccontextmanager
async def lifespan(_):
    async def run():
        while True:
            try:
                await asyncio.to_thread(tick)
            except Exception:
                logging.exception("simulator tick failed")
            await asyncio.sleep(5)
    async with mcp.session_manager.run():
        task = asyncio.create_task(run())
        yield
        task.cancel()
app.router.lifespan_context = lifespan
from .agent import router as chat_router
app.include_router(chat_router)
app.mount("/", mcp_app)
