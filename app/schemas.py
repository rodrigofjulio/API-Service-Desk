from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models import Priority, Role, Status


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Usuários / autenticação ----------
class UserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)


class UserBrief(ORM):
    id: int
    name: str


class UserOut(ORM):
    id: int
    name: str
    email: EmailStr
    role: Role
    is_active: bool
    created_at: datetime


class RoleUpdate(BaseModel):
    role: Role


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ---------- Chamados ----------
class TicketCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=1)
    category: str = Field(default="Outros", min_length=1, max_length=50)
    priority: Priority = Priority.medium


class TicketUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, min_length=1)
    category: str | None = Field(default=None, min_length=1, max_length=50)
    priority: Priority | None = None
    status: Status | None = None
    assignee_id: int | None = None


class TicketOut(ORM):
    id: int
    title: str
    description: str
    category: str
    priority: Priority
    status: Status
    requester: UserBrief
    assignee: UserBrief | None
    created_at: datetime
    updated_at: datetime
    due_at: datetime
    resolved_at: datetime | None
    sla_breached: bool


class CommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)
    internal: bool = False


class CommentOut(ORM):
    id: int
    author: UserBrief
    body: str
    internal: bool
    created_at: datetime


class HistoryOut(ORM):
    id: int
    user: UserBrief
    action: str
    created_at: datetime


# ---------- Relatórios ----------
class SlaOut(BaseModel):
    met: int
    breached: int
    compliance_percent: float | None


class SummaryOut(BaseModel):
    total: int
    by_status: dict[str, int]
    by_priority: dict[str, int]
    avg_resolution_hours: float | None
    sla: SlaOut


class TechnicianStats(BaseModel):
    technician_id: int
    name: str
    resolved_tickets: int
