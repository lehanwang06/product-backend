import os
import time

import jwt
from fastapi import APIRouter, HTTPException
from passlib.context import CryptContext
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel

router = APIRouter()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

JWT_SECRET = os.environ["JWT_SECRET"]
JWT_ALGORITHM = "HS256"
TOKEN_SECONDS = 60 * 60  # 1 hour


class Credentials(BaseModel):
    email: str
    password: str


def init_users_table(get_connection):
    conn = get_connection()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                "CREATE TABLE IF NOT EXISTS users ("
                "id SERIAL PRIMARY KEY, "
                "email VARCHAR(255) UNIQUE NOT NULL, "
                "password_hash VARCHAR(255) NOT NULL, "
                "created_at TIMESTAMP DEFAULT NOW())"
            )
    finally:
        conn.close()


def make_auth_routes(get_connection):
    @router.post("/register", status_code=201)
    def register(body: Credentials):
        email = body.email.strip().lower()
        if "@" not in email or len(body.password) < 6:
            raise HTTPException(status_code=400, detail="Invalid email or password too short (min 6)")
        conn = get_connection()
        try:
            with conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT id FROM users WHERE email = %s", (email,))
                if cur.fetchone():
                    raise HTTPException(status_code=409, detail="Email already registered")
                cur.execute(
                    "INSERT INTO users (email, password_hash) VALUES (%s, %s)",
                    (email, pwd_context.hash(body.password)),
                )
        finally:
            conn.close()
        return {"message": "Registered successfully"}

    @router.post("/login")
    def login(body: Credentials):
        email = body.email.strip().lower()
        conn = get_connection()
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT id, password_hash FROM users WHERE email = %s", (email,))
                user = cur.fetchone()
        finally:
            conn.close()
        if user is None or not pwd_context.verify(body.password, user["password_hash"]):
            raise HTTPException(status_code=401, detail="Wrong email or password")
        token = jwt.encode(
            {"sub": str(user["id"]), "email": email, "exp": int(time.time()) + TOKEN_SECONDS},
            JWT_SECRET,
            algorithm=JWT_ALGORITHM,
        )
        return {"access_token": token, "token_type": "bearer"}

    return router
