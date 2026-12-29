from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import STAFF, require_roles
from app.models import Priority, Status, Ticket, User, utcnow
from app.schemas import SlaOut, SummaryOut, TechnicianStats

router = APIRouter(prefix="/reports", tags=["Relatórios"])


@router.get("/summary", response_model=SummaryOut)
def summary(db: Session = Depends(get_db), _: User = Depends(require_roles(*STAFF))):
    """Visão geral: totais, tempo médio de resolução e cumprimento de SLA."""
    by_status = {s.value: 0 for s in Status}
    for value, count in db.execute(select(Ticket.status, func.count()).group_by(Ticket.status)):
        by_status[value] = count

    by_priority = {p.value: 0 for p in Priority}
    for value, count in db.execute(select(Ticket.priority, func.count()).group_by(Ticket.priority)):
        by_priority[value] = count

    finished = db.scalars(select(Ticket).where(Ticket.resolved_at.is_not(None))).all()
    hours = [(t.resolved_at - t.created_at).total_seconds() / 3600 for t in finished]
    avg_hours = round(sum(hours) / len(hours), 2) if hours else None

    met = sum(1 for t in finished if t.resolved_at <= t.due_at)
    breached = sum(1 for t in finished if t.resolved_at > t.due_at)
    breached += db.scalar(
        select(func.count()).select_from(Ticket).where(Ticket.resolved_at.is_(None), Ticket.due_at < utcnow())
    )
    total_sla = met + breached
    compliance = round(met / total_sla * 100, 1) if total_sla else None

    return SummaryOut(
        total=sum(by_status.values()),
        by_status=by_status,
        by_priority=by_priority,
        avg_resolution_hours=avg_hours,
        sla=SlaOut(met=met, breached=breached, compliance_percent=compliance),
    )


@router.get("/technicians", response_model=list[TechnicianStats])
def technicians(db: Session = Depends(get_db), _: User = Depends(require_roles(*STAFF))):
    """Chamados resolvidos por técnico."""
    rows = db.execute(
        select(User.id, User.name, func.count(Ticket.id))
        .join(Ticket, Ticket.assignee_id == User.id)
        .where(Ticket.resolved_at.is_not(None))
        .group_by(User.id, User.name)
        .order_by(func.count(Ticket.id).desc())
    )
    return [TechnicianStats(technician_id=i, name=n, resolved_tickets=c) for i, n, c in rows]
