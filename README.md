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
  mentoria/   chat privado aluno x instrutora e check-in semanal
app/          app do aluno (Flet), conversa com o backend só pela API
  mentoria_app/api.py     cliente da API (único lugar com requisições HTTP)
  mentoria_app/rotas.py   mapa das rotas e para onde o "voltar" leva
  mentoria_app/telas/     uma tela por arquivo: entrar, inicio, biblioteca, exercicio, treinos, ficha...
  mentoria_app/tema.py    nome e cores (provisórios)
docker-compose.yml   Postgres e Redis para desenvolvimento
```

## Como rodar localmente

Pré-requisitos: Python 3.12+ e Docker Desktop.

```powershell
# 1. Variáveis de ambiente: copie e preencha DJANGO_SECRET_KEY
copy backend\.env.example backend\.env

# 2. Banco e Redis
docker compose up -d

# 3. Ambiente virtual e dependências
py -m venv .venv
.\.venv\Scripts\pip install -r backend\requirements-dev.txt

# 4. Tabelas e usuário da instrutora
cd backend
..\.venv\Scripts\python manage.py migrate
..\.venv\Scripts\python manage.py createsuperuser

# 5. Servidor (API, painel e chat ao vivo)
..\.venv\Scripts\python -m uvicorn config.asgi:application --port 8000 --reload
```

Para os lembretes por e-mail, mais dois terminais, também em `backend/`:

```powershell
..\.venv\Scripts\python -m celery -A config worker --pool=solo --loglevel=info
..\.venv\Scripts\python -m celery -A config beat --loglevel=info
```

O `--pool=solo` é por causa do Windows. O worker não recarrega sozinho: reinicie depois de mudar o código.

- Painel da instrutora: http://127.0.0.1:8000/admin/
- Documentação da API: http://127.0.0.1:8000/api/docs

### App do aluno (Flet)

Com o backend ligado, em outro terminal:

```powershell
.\.venv\Scripts\pip install -r app\requirements.txt
cd app
..\.venv\Scripts\python -m uvicorn servidor:app --port 8550 --reload
```

Abra http://127.0.0.1:8550. O app procura a API em `http://127.0.0.1:8000/api`; para outro endereço, defina `MENTORIA_API_URL`.

Por que não `flet run --web`: o servidor do Flet manda o cabeçalho `Cross-Origin-Embedder-Policy: require-corp`, que faz o navegador bloquear o player do Bunny (vídeo em branco). O `servidor.py` serve o mesmo app sem esse cabeçalho.

## Testes e qualidade

Dentro de `backend/` ou de `app/` (cada um tem os próprios testes):

```powershell
..\.venv\Scripts\python -m pytest --cov   # testes com cobertura (no backend, -n 4 usa 4 núcleos)
..\.venv\Scripts\ruff format .           # formatação
..\.venv\Scripts\ruff check .            # lint
```

## API de contas

| Método | Rota | O que faz |
| --- | --- | --- |
| POST | `/api/contas/cadastro` | Cria a conta (exige aceite dos termos) e devolve o token |
| POST | `/api/contas/login` | Entra com e-mail e senha e devolve o token |
| POST | `/api/contas/senha/codigo` | Esqueci minha senha: envia um código por e-mail |
| POST | `/api/contas/senha` | Confere o código, troca a senha e devolve o token |
| GET | `/api/contas/eu` | Dados do aluno logado |
| POST | `/api/contas/sair` | Invalida o token atual |
| DELETE | `/api/contas/eu` | Apaga a conta (LGPD), pedindo a senha |

O app envia o token no cabeçalho `Authorization: Bearer <token>`. No banco fica só o hash do token, que vence em 30 dias e é invalidado ao sair ou trocar a senha. Apagar a conta (pelo app ou pelo painel) ou desativar o aluno no painel cancela antes a assinatura no Asaas; se o Asaas falhar, nada muda. Se ele responder que a assinatura já não existe, ela conta como cancelada.

**Esqueci minha senha:** o código tem 6 números, vale 15 minutos e serve uma vez. São no máximo 3 pedidos por hora e 5 erros a cada 15 minutos. A resposta é a mesma com e sem conta. Quem envia é o worker do Celery: sem `EMAIL_HOST`, o código aparece no terminal dele.

**Limite de senha:** 10 tentativas a cada 15 minutos por e-mail, somando app, painel e "apagar conta"; acertar zera a contagem. Há também 30 logins e 30 cadastros por minuto por endereço de rede. As contagens ficam no Redis; se ele cair, continuam na memória de cada processo. No servidor, `PROXIES_CONFIAVEIS=1` faz valer o endereço anotado pelo proxy; sem proxy (0), o cabeçalho `X-Forwarded-For` é ignorado.

## Cobrança (Asaas)

| Método | Rota | O que faz |
| --- | --- | --- |
| GET | `/api/cobranca/planos` | Lista os planos (sem login) |
| POST | `/api/cobranca/assinar` | Cria a assinatura no Asaas e devolve o link de pagamento |
| GET | `/api/cobranca/minha-assinatura` | Plano, status e link de pagamento do aluno |
| POST | `/api/cobranca/cancelar` | Pede o cancelamento ao Asaas |
| POST | `/api/cobranca/webhook/asaas` | Recebe os avisos do Asaas (protegido por token) |

Como funciona:

1. O aluno escolhe o plano e informa o CPF (exigido pelo Asaas). O CPF vai direto ao Asaas e **não é guardado** no nosso banco.
2. O backend cria o cliente e a assinatura mensal no Asaas e devolve o link da página de pagamento (Pix, boleto ou cartão). O pagamento acontece fora do app.
3. O Asaas avisa por **webhook** quando a cobrança é criada, paga, vence ou a assinatura é cancelada. **Só os webhooks mudam o status da assinatura**; no painel, assinaturas e pagamentos são só para consulta.
4. Eventos repetidos são ignorados (o `id` de cada evento fica salvo em `EventoWebhook`).

**Regra de acesso:** `aluno.pode_acessar(recurso)` (em `cobranca/acesso.py`) é o único lugar que decide o que cada aluno pode usar. Assinatura vencida continua liberada por `DIAS_TOLERANCIA_ATRASO` dias (provisório: 3).

### Configurar o sandbox do Asaas

1. Crie uma conta em https://sandbox.asaas.com (dinheiro de mentira).
2. Em Integrações → Chaves de API, gere uma chave e coloque em `ASAAS_API_KEY` no `backend/.env`.
3. Invente um token longo e aleatório para `ASAAS_WEBHOOK_TOKEN` no `backend/.env`.
4. Para receber webhooks no seu PC, o Asaas precisa de um endereço público (um túnel). Testado com o localtunnel:
   ```powershell
   npx --yes localtunnel@2.0.2 --port 8000 --local-host 127.0.0.1
   ```
   Acrescente `.loca.lt` em `DJANGO_ALLOWED_HOSTS` no `backend/.env`: o localtunnel às vezes repassa o endereço público no cabeçalho `Host`, e o Django recusa (erro 400) endereços que não conhece. Cadastre `https://<endereço>/api/cobranca/webhook/asaas` em Integrações → Webhooks, com o mesmo token. O endereço muda toda vez que o túnel liga.
5. Para simular um pagamento no sandbox: abra a cobrança no painel e use **Ações de Sandbox → Confirmar pagamento**.

## Biblioteca e treinos

| Método | Rota | O que faz |
| --- | --- | --- |
| GET | `/api/conteudo/exercicios?busca=&grupo=&nivel=` | Exercícios com vídeo pronto; a busca ignora acentos e maiúsculas |
| GET | `/api/conteudo/exercicios/filtros` | Opções dos filtros (só grupos que têm vídeo) |
| GET | `/api/conteudo/exercicios/{id}` | Um exercício e os vídeos dele |
| GET | `/api/conteudo/treinos` | Fichas do aluno e treinos modelo |
| GET | `/api/conteudo/treinos/{id}` | Uma ficha com séries, repetições e descanso |

Todas pedem login e plano (`pode_acessar`), com 401 e 403. Ficha de outra pessoa responde 404. Treino sem aluno é "modelo" e aparece para todos os assinantes. A busca usa a extensão `unaccent` do PostgreSQL, criada pela migração.

## Vídeos (Bunny Stream)

- A instrutora envia o vídeo pelo painel (**Vídeos → Adicionar**). O arquivo vai direto para o Bunny, e no banco fica só o ID.
- O Bunny converte o vídeo e avisa por webhook (`POST /api/conteudo/webhook/bunny`). O aviso só é aceito com assinatura válida (`X-BunnyStream-Signature`, HMAC-SHA256 com a chave somente leitura), e mesmo assim o backend confere o estado no Bunny antes de marcar como **Pronto**. Sem túnel, use a ação **"Atualizar a situação no Bunny"** na lista de vídeos.
- `GET /api/conteudo/videos/{id}/assistir`: confere `pode_acessar(BIBLIOTECA)` e só então devolve um link assinado do player, que vale `VALIDADE_LINK_VIDEO_SEGUNDOS` (15 min).

| Código | Quando |
| --- | --- |
| 200 | Link assinado |
| 401 | Sem login |
| 403 | Plano não inclui a biblioteca |
| 404 | Vídeo não existe |
| 409 | Vídeo ainda processando |

Configuração: preencha as variáveis `BUNNY_*` do `backend/.env` (veja os comentários no `backend/.env.example`) e, em Security na biblioteca, ligue **Embed view token authentication** e **CDN token authentication** (sem a segunda, o arquivo do vídeo abre sem token) e desligue **Enable direct play** (entrega o vídeo a quem souber o ID).

Com essas opções, o player só abre dentro de uma página: um pedido sem o cabeçalho `Referer` recebe 403, mesmo com o link assinado. Na web o navegador manda esse cabeçalho sozinho; na versão Android/iOS, o WebView vai precisar carregar o player dentro de um HTML com `base_url`.

## Chat privado (tempo real)

| Método | Rota | O que faz |
| --- | --- | --- |
| GET | `/api/mentoria/conversa` | A conversa do aluno logado |
| GET | `/api/mentoria/conversas` | Todas as conversas (só a instrutora) |
| GET | `/api/mentoria/conversas/{id}/mensagens` | Histórico em páginas (`antes_de` busca as anteriores) |
| POST | `/api/mentoria/conversas/{id}/mensagens` | Envia (até 30 por minuto) |
| POST | `/api/mentoria/conversas/{id}/fotos` | Envia uma foto, com ou sem legenda (até 10 por minuto) |
| GET | `/api/mentoria/mensagens/{id}/foto` | A foto de uma mensagem |
| POST | `/api/mentoria/conversas/{id}/lida` | Marca as recebidas como lidas |
| POST | `/api/mentoria/conversas/{id}/resolver` | Encerra o assunto (só a instrutora) |
| WS | `/ws/mentoria/` | Avisa na hora: mensagem nova, mensagem lida e mensagem de sala |

Como funciona:

1. **Enviar é pela API, receber é pelo WebSocket.** Validação, limite e regra de acesso ficam num lugar só.
2. O aviso sai depois que o banco confirma e passa pelo Redis (Django Channels). Com o Redis fora do ar, a mensagem é salva do mesmo jeito e aparece ao abrir a tela.
3. O token vai no cabeçalho `Authorization`, nunca no endereço. O acesso é conferido ao conectar **e a cada aviso**: quem perde o plano ou sai da conta para de receber na hora.
4. O app reconecta sozinho, com espera crescente, e recarrega o que perdeu.

### Fotos no chat

- Entram JPG, PNG e WebP de até 10 MB. O backend **desenha a imagem de novo** em JPEG (até 1600 px): arquivo disfarçado não passa, e localização (GPS) e dados do celular somem.
- Não existe endereço público para as fotos. Elas saem só pela API, com login, para o dono da conversa e a instrutora.
- Apagar a conta apaga também os arquivos.
- Na versão web, a foto passa antes por uma pasta temporária do servidor do app, com um link assinado que vale 2 minutos, e é apagada assim que o app a lê.

No deploy: limitar o tamanho do corpo dos pedidos no proxy, guardar `backend/media/` num armazenamento privado e, se o app rodar em mais de um processo, definir a mesma `FLET_SECRET_KEY` para todos.

### Check-in semanal

| Método | Rota | O que faz |
| --- | --- | --- |
| GET | `/api/mentoria/checkin` | Diz de qual semana é a pergunta e se o aluno já respondeu |
| POST | `/api/mentoria/checkin` | Responde: treinos feitos, disposição (1 a 5), dor e comentário |
| GET | `/api/mentoria/conversas/{id}/checkins` | Os últimos 12, para o aluno e para a instrutora |

- Um por semana, garantido pelo banco. Abre na sexta, sobre a semana que está acabando, e aceita resposta até a quinta seguinte.
- O resumo entra no chat: a instrutora é avisada na hora e responde ali mesmo.

### Comunidade (salas de grupo)

| Método | Rota | O que faz |
| --- | --- | --- |
| GET | `/api/comunidade/salas` | As salas que o plano inclui |
| GET | `/api/comunidade/salas/{id}/mensagens` | Histórico em páginas e avisos fixados |
| POST | `/api/comunidade/salas/{id}/mensagens` | Envia (até 30 por minuto) |
| GET | `/api/comunidade/avisos` | Avisos fixados, para a tela Início |

- Cada aparelho tem **uma ligação só**, para o chat e as salas. A cada entrega, o servidor confere se aquela pessoa pode ver aquela sala: cancelou ou mudou de plano, vale na hora.
- Os colegas veem só o primeiro nome e a inicial ("Ana S."). E-mail e telefone nunca saem na API das salas.
- A instrutora cria salas, fixa avisos e apaga mensagens pelo painel. O texto de uma mensagem publicada não pode ser alterado.

## Mentorias ao vivo e lembretes

| Método | Rota | O que faz |
| --- | --- | --- |
| GET | `/api/mentorias` | Próximas mentorias e gravações |
| POST | `/api/mentorias/{id}/inscricao` | Participar |
| DELETE | `/api/mentorias/{id}/inscricao` | Desistir (até o início) |
| POST | `/api/mentorias/{id}/entrar` | Marca a presença |

- A instrutora marca a mentoria no painel e cola o link do Google Meet (só `https`).
- O link só sai na API para quem tem o plano, se inscreveu e está a 15 minutos ou menos do início. Ele não vai no e-mail.
- **Lembretes** (Celery): na véspera e uma hora antes. A tarefa roda a cada 5 minutos e procura quem ainda não foi avisado; a inscrição guarda para qual horário o aviso saiu, então mudar a data avisa de novo e rodar duas vezes não repete.
- Aos domingos, às 18h, sai um e-mail para quem ainda não fez o check-in da semana.
- Sem `EMAIL_HOST` no `backend/.env`, os e-mails só aparecem no terminal do worker. No deploy, preencha as variáveis `EMAIL_*` e `APP_URL`, e rode **um** beat só.

O `manage.py runserver` ainda serve para a API e o painel, mas sem o chat ao vivo.

## Cronograma do MVP

1. ✅ Projeto Django, usuário personalizado, modelos, login por e-mail, Django Admin, Docker Compose
2. ✅ Asaas (sandbox), webhooks e regra de acesso por plano
3. ✅ Bunny Stream, biblioteca e treinos no app, com o vídeo tocando dentro dele
4. ✅ Chat privado com foto, salas de grupo e check-in semanal
5. ✅ Agenda de mentorias e lembretes por e-mail
6. Deploy, termos de uso e LGPD, turma piloto
