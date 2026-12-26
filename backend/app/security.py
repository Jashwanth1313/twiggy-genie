import hashlib
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer
from sqlalchemy import select
from .db import Token, get_db, now

def sha(token): return hashlib.sha256(token.encode()).hexdigest()

def current(cred=Depends(HTTPBearer()), db=Depends(get_db)):
    row = db.scalar(select(Token).where(Token.token_hash == sha(cred.credentials),
                                        Token.revoked.is_(False), Token.expires_at > now()))
    if not row:
        raise HTTPException(401, "invalid or expired token")
    return row

