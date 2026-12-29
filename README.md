# Service Desk API

API REST para **gestão de chamados de suporte técnico**, desenvolvida em Python com FastAPI.
O projeto nasceu da minha experiência prática em Service Desk e infraestrutura: reproduz o fluxo real de um
atendimento de TI, com **SLA por prioridade**, **perfis de acesso**, **histórico de alterações** e **relatórios**.

## Funcionalidades

- **Autenticação JWT** com senhas protegidas por hash (bcrypt)
- **Três perfis de acesso:** `user` (solicitante), `tech` (técnico) e `admin`
- **Chamados** com categoria, prioridade, status e responsável
- **SLA automático:** o prazo é calculado pela prioridade (crítica 4h · alta 8h · média 24h · baixa 72h) e recalculado se a prioridade mudar
- **Comentários** públicos e **notas internas** (visíveis só para a equipe técnica)
- **Histórico (auditoria)** de cada alteração: quem mudou, o quê e quando
- **Filtros e paginação:** status, prioridade, categoria, responsável e busca por título
- **Relatórios:** chamados por status e prioridade, tempo médio de resolução, cumprimento de SLA e produtividade por técnico
- **Documentação interativa** (Swagger) gerada automaticamente em `/docs`
- **Testes automatizados** (pytest) cobrindo autenticação, permissões, fluxo do chamado e relatórios
- **Docker Compose** com PostgreSQL

## Regras de negócio

| Perfil | O que pode fazer |
|---|---|
| `user` | Abrir chamados, ver apenas os próprios, editar título/descrição enquanto ativos, comentar |
| `tech` | Ver todos os chamados, alterar status/prioridade/categoria, atribuir responsável, notas internas, relatórios |
| `admin` | Tudo do técnico + alterar o perfil de usuários |

- Ao atribuir um responsável a um chamado aberto, ele passa automaticamente para **em andamento**
- Ao marcar como **resolvido/fechado**, a data de resolução é registrada; se for reaberto, ela é limpa
- O responsável precisa ser um técnico ou administrador ativo
- Usuário comum recebe `404` ao acessar chamado de outra pessoa (não revela que ele existe)

## Tecnologias

Python 3.12 · FastAPI · SQLAlchemy 2.0 · Pydantic v2 · PostgreSQL (SQLite em desenvolvimento) · JWT (PyJWT) · bcrypt · Docker · pytest

## Como executar

### Opção 1: Docker (recomendado)

```bash
docker compose up --build
```

A API sobe em `http://localhost:8000` com PostgreSQL. Documentação: **http://localhost:8000/docs**

Um administrador é criado automaticamente (padrão `admin@empresa.com` / `admin12345`).
Para mudar, defina `ADMIN_EMAIL`, `ADMIN_PASSWORD` e `SECRET_KEY` (veja `.env.example`).

### Opção 2: local (SQLite)

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # opcional
uvicorn app.main:app --reload
```

### Testes

```bash
pytest
```

## Exemplo de uso

```bash
# 1. Cadastrar usuário
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"name":"Maria","email":"maria@empresa.com","password":"senha12345"}'

# 2. Login (o e-mail vai no campo "username")
curl -X POST http://localhost:8000/auth/login \
  -d "username=maria@empresa.com&password=senha12345"

# 3. Abrir um chamado
curl -X POST http://localhost:8000/tickets \
  -H "Authorization: Bearer <TOKEN>" -H "Content-Type: application/json" \
  -d '{"title":"VPN não conecta","description":"Erro 809","category":"Rede","priority":"high"}'
```

## Endpoints principais

| Método | Rota | Descrição | Acesso |
|---|---|---|---|
| POST | `/auth/register` | Cadastro | Público |
| POST | `/auth/login` | Login (retorna JWT) | Público |
| GET | `/users/me` | Meus dados | Autenticado |
| GET | `/users` | Listar usuários | Técnico/Admin |
| PATCH | `/users/{id}/role` | Alterar perfil | Admin |
| POST | `/tickets` | Abrir chamado | Autenticado |
| GET | `/tickets` | Listar (filtros e paginação) | Autenticado |
| GET | `/tickets/{id}` | Detalhes | Dono / Equipe |
| PATCH | `/tickets/{id}` | Atualizar | Dono (parcial) / Equipe |
| POST/GET | `/tickets/{id}/comments` | Comentários | Dono / Equipe |
| GET | `/tickets/{id}/history` | Histórico | Dono / Equipe |
| GET | `/reports/summary` | Resumo e SLA | Técnico/Admin |
| GET | `/reports/technicians` | Resolvidos por técnico | Técnico/Admin |

## Estrutura

```
app/
├── main.py          # aplicação, rotas e carga do admin inicial
├── config.py        # variáveis de ambiente
├── database.py      # conexão e sessão
├── models.py        # tabelas e regras de SLA
├── schemas.py       # validação de entrada e saída
├── security.py      # hash de senha e JWT
├── deps.py          # autenticação e controle de permissões
└── routers/         # auth, users, tickets, reports
tests/               # testes automatizados
```

## Próximos passos

- Migrações de banco com Alembic
- Notificações por e-mail na abertura e resolução do chamado
- Anexos nos chamados
- Limite de requisições (rate limiting) no login
- Deploy com CI/CD (GitHub Actions)
