from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import STAFF, get_current_user, require_roles
from app.models import Role, User
from app.schemas import RoleUpdate, UserOut

router = APIRouter(prefix="/users", tags=["Usuários"])


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.get("", response_model=list[UserOut])
def list_users(
    role: Role | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*STAFF)),
):
    """Lista usuários (técnicos e administradores)."""
    stmt = select(User).order_by(User.id)
    if role:
        stmt = stmt.where(User.role == role.value)
    return db.scalars(stmt).all()


@router.patch("/{user_id}/role", response_model=UserOut)
def update_role(
    user_id: int,
    data: RoleUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(Role.admin)),
):
    """Altera o perfil de um usuário (somente administrador)."""
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    if target.id == admin.id:
        raise HTTPException(status_code=400, detail="Você não pode alterar o seu próprio perfil")
    target.role = data.role.value
    db.commit()
    db.refresh(target)
    return target
