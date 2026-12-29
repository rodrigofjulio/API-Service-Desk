from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import select

from app.config import ADMIN_EMAIL, ADMIN_PASSWORD
from app.database import Base, SessionLocal, engine
from app.models import Role, User
from app.routers import auth, reports, tickets, users
from app.security import hash_password


def seed_admin() -> None:
    """Cria o administrador inicial a partir das variáveis ADMIN_EMAIL e ADMIN_PASSWORD."""
    if not (ADMIN_EMAIL and ADMIN_PASSWORD):
        return
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.email == ADMIN_EMAIL.lower())):
            return
        db.add(
            User(
                name="Administrador",
                email=ADMIN_EMAIL.lower(),
                hashed_password=hash_password(ADMIN_PASSWORD),
                role=Role.admin.value,
            )
        )
        db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    seed_admin()
    yield


app = FastAPI(
    title="Service Desk API",
    description=(
        "API REST para gestão de chamados de suporte: autenticação JWT, perfis de acesso, "
        "SLA por prioridade, comentários, histórico e relatórios."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(tickets.router)
app.include_router(reports.router)


@app.get("/health", tags=["Sistema"])
def health():
    return {"status": "ok"}
