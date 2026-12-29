from datetime import datetime


def new_ticket(client, headers, **overrides):
    payload = {"title": "Computador não liga", "description": "Tela preta ao ligar", "priority": "medium"}
    payload.update(overrides)
    r = client.post("/tickets", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


# ---------- Autenticação ----------
def test_register_login_and_me(client, make_user):
    _, headers = make_user("ana@empresa.com", name="Ana")
    r = client.get("/users/me", headers=headers)
    assert r.status_code == 200
    assert r.json()["email"] == "ana@empresa.com"
    assert r.json()["role"] == "user"


def test_duplicate_email_is_rejected(client, make_user):
    make_user("ana@empresa.com")
    r = client.post(
        "/auth/register", json={"name": "Outra Ana", "email": "ANA@empresa.com", "password": "senha12345"}
    )
    assert r.status_code == 409


def test_wrong_password_and_invalid_token(client, make_user):
    make_user("ana@empresa.com")
    r = client.post("/auth/login", data={"username": "ana@empresa.com", "password": "errada123"})
    assert r.status_code == 401
    r = client.get("/users/me", headers={"Authorization": "Bearer token-invalido"})
    assert r.status_code == 401
    assert client.get("/tickets").status_code == 401


# ---------- Chamados ----------
def test_sla_due_date_depends_on_priority(client, make_user):
    _, headers = make_user("ana@empresa.com")
    ticket = new_ticket(client, headers, priority="critical")
    created = datetime.fromisoformat(ticket["created_at"])
    due = datetime.fromisoformat(ticket["due_at"])
    assert (due - created).total_seconds() == 4 * 3600
    assert ticket["sla_breached"] is False


def test_user_only_sees_own_tickets(client, make_user):
    _, ana = make_user("ana@empresa.com")
    _, bia = make_user("bia@empresa.com")
    _, tech = make_user("tec@empresa.com", role="tech")
    ticket = new_ticket(client, ana)

    assert len(client.get("/tickets", headers=ana).json()) == 1
    assert client.get("/tickets", headers=bia).json() == []
    assert client.get(f"/tickets/{ticket['id']}", headers=bia).status_code == 404
    assert len(client.get("/tickets", headers=tech).json()) == 1


def test_requester_cannot_change_status_but_can_edit_text(client, make_user):
    _, ana = make_user("ana@empresa.com")
    ticket = new_ticket(client, ana)
    r = client.patch(f"/tickets/{ticket['id']}", json={"status": "resolved"}, headers=ana)
    assert r.status_code == 403
    r = client.patch(f"/tickets/{ticket['id']}", json={"title": "PC não liga (urgente)"}, headers=ana)
    assert r.status_code == 200
    assert r.json()["title"] == "PC não liga (urgente)"


def test_technician_workflow_assign_resolve_and_history(client, make_user):
    _, ana = make_user("ana@empresa.com")
    tech_id, tech = make_user("tec@empresa.com", role="tech", name="Rodrigo Técnico")
    ticket = new_ticket(client, ana)

    r = client.patch(f"/tickets/{ticket['id']}", json={"assignee_id": tech_id}, headers=tech)
    assert r.status_code == 200
    assert r.json()["status"] == "in_progress"
    assert r.json()["assignee"]["id"] == tech_id

    r = client.patch(f"/tickets/{ticket['id']}", json={"status": "resolved"}, headers=tech)
    assert r.json()["status"] == "resolved"
    assert r.json()["resolved_at"] is not None

    r = client.patch(f"/tickets/{ticket['id']}", json={"status": "open"}, headers=tech)
    assert r.json()["resolved_at"] is None

    history = client.get(f"/tickets/{ticket['id']}/history", headers=ana).json()
    actions = [h["action"] for h in history]
    assert actions[0] == "Chamado criado"
    assert any("resolved" in a for a in actions)


def test_cannot_assign_to_regular_user(client, make_user):
    ana_id, ana = make_user("ana@empresa.com")
    _, tech = make_user("tec@empresa.com", role="tech")
    ticket = new_ticket(client, ana)
    r = client.patch(f"/tickets/{ticket['id']}", json={"assignee_id": ana_id}, headers=tech)
    assert r.status_code == 400


def test_filters_and_pagination(client, make_user):
    _, ana = make_user("ana@empresa.com")
    _, tech = make_user("tec@empresa.com", role="tech")
    new_ticket(client, ana, title="Impressora travada", category="Impressora", priority="low")
    new_ticket(client, ana, title="VPN não conecta", category="Rede", priority="high")
    new_ticket(client, ana, title="Wi-Fi lento", category="Rede", priority="high")

    assert len(client.get("/tickets?category=Rede", headers=tech).json()) == 2
    assert len(client.get("/tickets?priority=low", headers=tech).json()) == 1
    assert len(client.get("/tickets?q=vpn", headers=tech).json()) == 1
    assert len(client.get("/tickets?limit=2", headers=tech).json()) == 2
    assert len(client.get("/tickets?limit=2&offset=2", headers=tech).json()) == 1


def test_internal_notes_are_hidden_from_requester(client, make_user):
    _, ana = make_user("ana@empresa.com")
    _, tech = make_user("tec@empresa.com", role="tech")
    ticket = new_ticket(client, ana)
    tid = ticket["id"]

    assert client.post(f"/tickets/{tid}/comments", json={"body": "Reiniciei o PC"}, headers=ana).status_code == 201
    assert (
        client.post(f"/tickets/{tid}/comments", json={"body": "nota interna", "internal": True}, headers=ana).status_code
        == 403
    )
    assert (
        client.post(f"/tickets/{tid}/comments", json={"body": "Suspeita: fonte", "internal": True}, headers=tech).status_code
        == 201
    )

    assert len(client.get(f"/tickets/{tid}/comments", headers=ana).json()) == 1
    assert len(client.get(f"/tickets/{tid}/comments", headers=tech).json()) == 2


# ---------- Relatórios e permissões ----------
def test_reports_require_staff(client, make_user):
    _, ana = make_user("ana@empresa.com")
    assert client.get("/reports/summary", headers=ana).status_code == 403
    assert client.get("/reports/technicians", headers=ana).status_code == 403


def test_summary_report(client, make_user):
    _, ana = make_user("ana@empresa.com")
    tech_id, tech = make_user("tec@empresa.com", role="tech", name="Téc")
    t1 = new_ticket(client, ana, priority="high")
    new_ticket(client, ana, priority="low")
    client.patch(f"/tickets/{t1['id']}", json={"assignee_id": tech_id, "status": "resolved"}, headers=tech)

    data = client.get("/reports/summary", headers=tech).json()
    assert data["total"] == 2
    assert data["by_status"]["resolved"] == 1
    assert data["by_status"]["open"] == 1
    assert data["by_priority"]["high"] == 1
    assert data["avg_resolution_hours"] is not None
    assert data["sla"]["met"] == 1
    assert data["sla"]["compliance_percent"] == 100.0

    techs = client.get("/reports/technicians", headers=tech).json()
    assert techs == [{"technician_id": tech_id, "name": "Téc", "resolved_tickets": 1}]


def test_only_admin_changes_roles(client, make_user):
    ana_id, ana = make_user("ana@empresa.com")
    _, tech = make_user("tec@empresa.com", role="tech")
    admin_id, admin = make_user("adm@empresa.com", role="admin")

    assert client.patch(f"/users/{ana_id}/role", json={"role": "tech"}, headers=tech).status_code == 403
    r = client.patch(f"/users/{ana_id}/role", json={"role": "tech"}, headers=admin)
    assert r.status_code == 200 and r.json()["role"] == "tech"
    assert client.patch(f"/users/{admin_id}/role", json={"role": "user"}, headers=admin).status_code == 400
