# Mentoria Fitness

App para uma instrutora de academia atender seus alunos: vídeos de postura, treinos, chat privado, grupos de assinantes e mentorias ao vivo. O acesso a cada recurso depende do plano de assinatura (Básico ou Premium).

> Projeto em desenvolvimento. O nome definitivo do app ainda vai ser escolhido.

## Stack

- **Backend:** Python 3.12+, Django, Django Ninja (API REST)
- **Tempo real:** Django Channels + Redis
- **App:** Flet (web/PWA primeiro, Android e iOS depois)
- **Banco:** PostgreSQL
- **Tarefas em segundo plano:** Celery + Redis
- **Pagamentos:** Asaas (Pix, boleto e cartão)
- **Vídeo:** Bunny Stream
- **Ambiente local:** Docker Compose

## Estrutura

```
backend/
  config/     configurações, URLs e a API (Django Ninja)
  contas/     Aluno (usuário com login por e-mail) e tokens do app
  cobranca/   Plano, Assinatura e Pagamento
  conteudo/   salas, exercícios, vídeos, treinos e mentorias ao vivo
  mentoria/   chat privado aluno x instrutora
docker-compose.yml   Postgres e Redis para desenvolvimento
```

## Como rodar localmente

Pré-requisitos: Python 3.12+ e Docker Desktop.

```powershell
# 1. Variáveis de ambiente: copie e preencha DJANGO_SECRET_KEY
copy .env.example .env

# 2. Banco e Redis
docker compose up -d

# 3. Ambiente virtual e dependências
py -m venv .venv
.\.venv\Scripts\pip install -r backend\requirements-dev.txt

# 4. Tabelas e usuário da instrutora
cd backend
..\.venv\Scripts\python manage.py migrate
..\.venv\Scripts\python manage.py createsuperuser

# 5. Servidor
..\.venv\Scripts\python manage.py runserver
```

- Painel da instrutora: http://127.0.0.1:8000/admin/
- Documentação da API: http://127.0.0.1:8000/api/docs

## Testes e qualidade

Dentro de `backend/`:

```powershell
..\.venv\Scripts\python -m pytest --cov   # testes com cobertura
..\.venv\Scripts\ruff format .           # formatação
..\.venv\Scripts\ruff check .            # lint
```

## API de contas

| Método | Rota | O que faz |
| --- | --- | --- |
| POST | `/api/contas/cadastro` | Cria a conta (exige aceite dos termos) e devolve o token |
| POST | `/api/contas/login` | Entra com e-mail e senha e devolve o token |
| GET | `/api/contas/eu` | Dados do aluno logado |
| POST | `/api/contas/sair` | Invalida o token atual |
| DELETE | `/api/contas/eu` | Apaga a conta (LGPD), pedindo a senha |

O app envia o token no cabeçalho `Authorization: Bearer <token>`. No banco fica só o hash do token, que vence em 30 dias e é invalidado ao sair ou trocar a senha. Login e cadastro aceitam até 10 tentativas por minuto.

## Cronograma do MVP

1. ✅ Projeto Django, usuário personalizado, modelos, login por e-mail, Django Admin, Docker Compose
2. Asaas (sandbox), webhooks e regra de acesso por plano
3. Bunny Stream, biblioteca e treinos no app
4. Chat privado e salas de grupo
5. Agenda de mentorias e lembretes por e-mail
6. Deploy, termos de uso e LGPD, turma piloto
