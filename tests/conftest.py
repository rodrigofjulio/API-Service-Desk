import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import User

PASSWORD = "senha12345"


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture()
def client(db):
    def override():
        yield db

    app.dependency_overrides[get_db] = override
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture()
def make_user(client, db):
    """Cria um usuário e, se necessário, promove para tech/admin. Retorna (id, headers)."""

    def _make(email: str, role: str = "user", name: str = "Usuário Teste"):
        r = client.post("/auth/register", json={"name": name, "email": email, "password": PASSWORD})
        assert r.status_code == 201, r.text
        if role != "user":
            user = db.scalar(select(User).where(User.email == email))
            user.role = role
            db.commit()
        token = client.post("/auth/login", data={"username": email, "password": PASSWORD}).json()["access_token"]
        return r.json()["id"], {"Authorization": f"Bearer {token}"}

    return _make
