"""Configurações do projeto.

Todos os segredos e valores que mudam entre ambientes vêm do arquivo backend/.env
(veja backend/.env.example).

O .env fica em backend/ e não na raiz de propósito: o Docker Compose lê sozinho o
.env da pasta dele e trata "$NOME" como variável, o que imprimia a chave do Asaas
(que começa com "$") nos avisos do terminal.
"""

import os
from pathlib import Path

import environ
from celery.schedules import crontab

BASE_DIR = Path(__file__).resolve().parent.parent
RAIZ_REPOSITORIO = BASE_DIR.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    DJANGO_ALLOWED_HOSTS=(list, []),
)
environ.Env.read_env(BASE_DIR / ".env")

# Sem valor padrão: o projeto não sobe se faltar a chave.
SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",  # busca que ignora acentos (unaccent)
    # Apps do projeto
    "contas",
    "cobranca",
    "conteudo",
    "mentoria",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Banco: PostgreSQL (sobe pelo Docker Compose no ambiente local)
DATABASES = {"default": env.db("DATABASE_URL")}

# Usuário personalizado: precisa estar definido antes da primeira migração.
AUTH_USER_MODEL = "contas.Aluno"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# Fotos enviadas no chat. A pasta é privada: de propósito, nenhuma rota serve o
# MEDIA_URL; as fotos saem só pela API (no deploy, vão para um armazenamento externo).
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Tempo real (chat): o Redis repassa os avisos entre os processos do servidor.
REDIS_URL = env("REDIS_URL", default="redis://127.0.0.1:6379/0")
CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        # O Channels espera avisos em rodadas de 5 s, e o cliente do Redis desiste também
        # em 5 s: sem aumentar este limite, toda conversa parada perderia a ligação.
        "CONFIG": {"hosts": [{"address": REDIS_URL, "socket_timeout": 15}]},
    }
}

# Contagens dos limites de uso, divididas entre os processos do servidor.
# Nunca chame cache.clear() fora dos testes: apagaria também a fila do Celery.
CACHES = {
    "default": {
        "BACKEND": "config.cache.CacheComReserva",
        "LOCATION": REDIS_URL,
        "KEY_PREFIX": "cache",
        # Redis travado: desiste em 1 s e usa a reserva, em vez de segurar o aluno.
        "OPTIONS": {"socket_connect_timeout": 1, "socket_timeout": 1},
    }
}

# Quantos proxies nossos ficam na frente do Django. 0 = nenhum: o cabeçalho
# X-Forwarded-For é ignorado, porque qualquer pessoa pode escrever nele.
NINJA_NUM_PROXIES = env.int("PROXIES_CONFIAVEIS", default=0)

# E-mail: sem EMAIL_HOST (desenvolvimento), as mensagens aparecem no terminal.
SERVIDOR_DE_EMAIL = env("EMAIL_HOST", default="").strip()
if SERVIDOR_DE_EMAIL:
    MAILERS = {
        "default": {
            "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
            "OPTIONS": {
                "host": SERVIDOR_DE_EMAIL,
                "port": env.int("EMAIL_PORT", default=587),
                "username": env("EMAIL_USUARIO", default=""),
                # Direto de os.environ, como a chave do Asaas: a senha pode começar com "$".
                "password": os.environ.get("EMAIL_SENHA", ""),
                "use_tls": True,
                "timeout": 10,  # segundos
            },
        },
    }
else:
    MAILERS = {"default": {"BACKEND": "django.core.mail.backends.console.EmailBackend"}}
DEFAULT_FROM_EMAIL = env("EMAIL_REMETENTE", default="Mentoria Fitness <nao-responda@localhost>")
# Endereço do app do aluno, para os e-mails.
APP_URL = env("APP_URL", default="http://127.0.0.1:8550")

# Tarefas em segundo plano. O "beat" olha a agenda abaixo e põe a tarefa na fila (Redis);
# o "worker" tira da fila e executa.
CELERY_BROKER_URL = REDIS_URL
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_IGNORE_RESULT = True
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
INTERVALO_DOS_LEMBRETES_SEGUNDOS = 5 * 60
CELERY_BEAT_SCHEDULE = {
    "lembretes-das-mentorias": {
        "task": "conteudo.tasks.lembrar_das_mentorias",
        "schedule": INTERVALO_DOS_LEMBRETES_SEGUNDOS,
        # Worker desligado: a tarefa vence em vez de acumular na fila.
        "options": {"expires": INTERVALO_DOS_LEMBRETES_SEGUNDOS},
    },
    "lembrete-do-checkin": {
        "task": "mentoria.tasks.lembrar_do_checkin",
        "schedule": crontab(day_of_week="sunday", hour=18, minute=0),
        "options": {"expires": 3 * 60 * 60},
    },
}

# Validade do token de login do app (em dias).
TOKEN_VALIDADE_DIAS = env.int("TOKEN_VALIDADE_DIAS", default=30)

# Asaas (pagamentos). Sem a chave, o projeto sobe, mas assinar dá erro claro.
# Lida direto de os.environ: as chaves do Asaas começam com "$", e o env() do
# django-environ trata "$NOME" como "use o valor da variável NOME" (e devolveria vazio).
ASAAS_API_KEY = os.environ.get("ASAAS_API_KEY", "").strip()
ASAAS_BASE_URL = env("ASAAS_BASE_URL", default="https://api-sandbox.asaas.com/v3")
# Token que o Asaas manda no cabeçalho do webhook. Vazio = recusa todos os webhooks.
ASAAS_WEBHOOK_TOKEN = env("ASAAS_WEBHOOK_TOKEN", default="").strip()

# Dias de atraso tolerados antes de bloquear o acesso.
# PROVISÓRIO: valor ainda a definir com a instrutora.
DIAS_TOLERANCIA_ATRASO = env.int("DIAS_TOLERANCIA_ATRASO", default=3)

# Bunny Stream (vídeos). Todas as chaves ficam só no servidor.
# .strip(): um espaço colado sem querer antes da chave faria o Bunny recusá-la.
BUNNY_LIBRARY_ID = env("BUNNY_LIBRARY_ID", default="").strip()
BUNNY_API_KEY = env("BUNNY_API_KEY", default="").strip()  # chave da biblioteca (aba API)
BUNNY_TOKEN_KEY = env("BUNNY_TOKEN_KEY", default="").strip()  # Security → token authentication
BUNNY_WEBHOOK_KEY = env("BUNNY_WEBHOOK_KEY", default="").strip()  # somente leitura (aba API)
# Quanto tempo o link de um vídeo vale. Curto: quem copiar o link não consegue reusar.
VALIDADE_LINK_VIDEO_SEGUNDOS = env.int("VALIDADE_LINK_VIDEO_SEGUNDOS", default=15 * 60)

# Logs no terminal, também em produção. O padrão do Django só mostra os erros com DEBUG
# ligado. Tudo sobe até o "root", o único que escreve: assim nada sai repetido.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"com_hora": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "com_hora"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {
        "django": {"handlers": [], "level": "INFO"},
        "cobranca": {"level": "INFO"},
    },
}
