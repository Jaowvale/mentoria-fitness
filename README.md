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

## Como rodar localmente

As instruções completas entram aqui na etapa 1 (projeto Django + Docker Compose).

1. Copie `.env.example` para `.env` e preencha os valores.
2. _(em breve)_ `docker compose up -d` para subir Postgres e Redis.
3. _(em breve)_ instalar dependências, rodar migrações e o servidor.

## Cronograma do MVP

1. Projeto Django, usuário personalizado, modelos, login por e-mail, Django Admin, Docker Compose
2. Asaas (sandbox), webhooks e regra de acesso por plano
3. Bunny Stream, biblioteca e treinos no app
4. Chat privado e salas de grupo
5. Agenda de mentorias e lembretes por e-mail
6. Deploy, termos de uso e LGPD, turma piloto
