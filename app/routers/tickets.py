import enum
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, is_staff
from app.models import SLA_HOURS, Comment, Priority, Status, Ticket, TicketHistory, User, utcnow
from app.schemas import (
    CommentCreate,
    CommentOut,
    HistoryOut,
    TicketCreate,
    TicketOut,
    TicketUpdate,
)

router = APIRouter(prefix="/tickets", tags=["Chamados"])

STAFF_ONLY_FIELDS = {"status", "priority", "category", "assignee_id"}
ACTIVE_STATUSES = {Status.open.value, Status.in_progress.value, Status.waiting.value}
FINISHED_STATUSES = {Status.resolved.value, Status.closed.value}


def get_ticket_or_404(db: Session, ticket_id: int, user: User) -> Ticket:
    """Usuário comum só enxerga os próprios chamados (404 para não revelar existência)."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None or (not is_staff(user) and ticket.requester_id != user.id):
        raise HTTPException(status_code=404, detail="Chamado não encontrado")
    return ticket


def _plain(value):
    return value.value if isinstance(value, enum.Enum) else value


@router.post("", response_model=TicketOut, status_code=201)
def create_ticket(
    data: TicketCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Abre um chamado. O prazo (SLA) é calculado a partir da prioridade."""
    now = utcnow()
    priority = data.priority.value
    ticket = Ticket(
        title=data.title.strip(),
        description=data.description.strip(),
        category=data.category.strip(),
        priority=priority,
        status=Status.open.value,
        requester_id=user.id,
        created_at=now,
        updated_at=now,
        due_at=now + timedelta(hours=SLA_HOURS[priority]),
    )
    ticket.history.append(TicketHistory(user_id=user.id, action="Chamado criado"))
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return ticket


@router.get("", response_model=list[TicketOut])
def list_tickets(
    status: Status | None = None,
    priority: Priority | None = None,
    category: str | None = None,
    assignee_id: int | None = None,
    q: str | None = Query(default=None, description="Busca no título"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Lista chamados com filtros e paginação. Usuário comum vê apenas os seus."""
    stmt = select(Ticket)
    if not is_staff(user):
        stmt = stmt.where(Ticket.requester_id == user.id)
    if status:
        stmt = stmt.where(Ticket.status == status.value)
    if priority:
        stmt = stmt.where(Ticket.priority == priority.value)
    if category:
        stmt = stmt.where(Ticket.category == category)
    if assignee_id is not None:
        stmt = stmt.where(Ticket.assignee_id == assignee_id)
    if q:
        stmt = stmt.where(Ticket.title.ilike(f"%{q}%"))
    stmt = stmt.order_by(Ticket.created_at.desc(), Ticket.id.desc()).limit(limit).offset(offset)
    return db.scalars(stmt).all()


@router.get("/{ticket_id}", response_model=TicketOut)
def get_ticket(
    ticket_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return get_ticket_or_404(db, ticket_id, user)


@router.patch("/{ticket_id}", response_model=TicketOut)
def update_ticket(
    ticket_id: int,
    data: TicketUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """
    Atualiza um chamado.
    - Solicitante: pode editar título e descrição enquanto o chamado estiver ativo.
    - Técnico/admin: também altera status, prioridade, categoria e responsável.
    """
    ticket = get_ticket_or_404(db, ticket_id, user)
    changes = data.model_dump(exclude_unset=True)
    staff = is_staff(user)

    if not staff:
        if changes.keys() & STAFF_ONLY_FIELDS:
            raise HTTPException(status_code=403, detail="Somente a equipe técnica altera esses campos")
        if ticket.status in FINISHED_STATUSES:
            raise HTTPException(status_code=400, detail="Chamado encerrado não pode ser editado")

    for field in ("title", "description", "category", "priority", "status"):
        if field in changes and changes[field] is None:
            raise HTTPException(status_code=422, detail=f"O campo '{field}' não pode ser nulo")

    if changes.get("assignee_id") is not None:
        assignee = db.get(User, changes["assignee_id"])
        if not assignee or not assignee.is_active or not is_staff(assignee):
            raise HTTPException(status_code=400, detail="Responsável deve ser um técnico ou administrador ativo")

    for field, raw in changes.items():
        new = _plain(raw)
        old = getattr(ticket, field)
        if new == old:
            continue
        setattr(ticket, field, new)
        ticket.history.append(TicketHistory(user_id=user.id, action=f"{field}: {old} → {new}"))

        if field == "priority":
            ticket.due_at = ticket.created_at + timedelta(hours=SLA_HOURS[new])
        if field == "status":
            if new in FINISHED_STATUSES and ticket.resolved_at is None:
                ticket.resolved_at = utcnow()
            elif new in ACTIVE_STATUSES:
                ticket.resolved_at = None

    # Ao atribuir um responsável a um chamado aberto, ele passa para "em andamento".
    if (
        changes.get("assignee_id") is not None
        and "status" not in changes
        and ticket.status == Status.open.value
    ):
        ticket.status = Status.in_progress.value
        ticket.history.append(
            TicketHistory(user_id=user.id, action="status: open → in_progress (atribuição automática)")
        )

    ticket.updated_at = utcnow()
    db.commit()
    db.refresh(ticket)
    return ticket


@router.post("/{ticket_id}/comments", response_model=CommentOut, status_code=201)
def add_comment(
    ticket_id: int,
    data: CommentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Comenta um chamado. Notas internas (`internal=true`) são exclusivas da equipe técnica."""
    ticket = get_ticket_or_404(db, ticket_id, user)
    if data.internal and not is_staff(user):
        raise HTTPException(status_code=403, detail="Somente a equipe técnica cria notas internas")
    if ticket.status == Status.closed.value:
        raise HTTPException(status_code=400, detail="Chamado fechado não aceita comentários")
    comment = Comment(ticket_id=ticket.id, author_id=user.id, body=data.body.strip(), internal=data.internal)
    db.add(comment)
    ticket.updated_at = utcnow()
    db.commit()
    db.refresh(comment)
    return comment


@router.get("/{ticket_id}/comments", response_model=list[CommentOut])
def list_comments(
    ticket_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ticket = get_ticket_or_404(db, ticket_id, user)
    staff = is_staff(user)
    return [c for c in ticket.comments if staff or not c.internal]


@router.get("/{ticket_id}/history", response_model=list[HistoryOut])
def ticket_history(
    ticket_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Linha do tempo de alterações do chamado."""
    return get_ticket_or_404(db, ticket_id, user).history
