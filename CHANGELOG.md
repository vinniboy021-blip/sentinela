# Changelog

## Unreleased

## 0.4.6 — apresentação do repositório e da interface (2026-12-31)

### Repositório

- **README** reformulado: cabeçalho com badges (CI, licença, versão, stack), capturas de tela da interface (`docs/images/`), seção "Por que o Sentinela", diagrama de arquitetura (Mermaid), início rápido com `git clone` e fluxo de uso atualizado para a interface nova. Corrigidas linhas defasadas (`X-Forwarded-For`, comandos `make`, comando de testes).
- **`.github/`**: modelos de issue (bug e melhoria, com aviso para não colar credenciais e link para relato privado de vulnerabilidade), modelo de pull request com checklist, e Dependabot (pip, npm, GitHub Actions e Docker).
- **CONTRIBUTING**: paginação (`skip` vs `offset`), `alembic check`, testes do frontend e uso dos modelos.
- **Versão** alinhada em `pyproject.toml`, `package.json` e na API (estava `0.1.0` com changelog em `0.4.x`).
- Metadados do GitHub: tópicos adicionais e remoção do link de "homepage" que apontava para o próprio repositório.

### Interface

- Títulos de seção, cabeçalhos de tabela e cartões do dashboard em português (antes "Correlations", "Created At", `jobs_failed`).
- Tabelas sem colunas sempre vazias, com até 4 colunas de dados quando há ações (a coluna "Ações" não fica mais cortada) e SHA-256 abreviado (valor completo no tooltip).

---

## 0.4.5 — interface operacional e robustez do backend (2026-12-30)

### Backend

- **Limite de taxa da fonte** — uma coleta que bate no limite de uma fonte (ex.: GitHub sem token, 1 consulta/min) agora é adiada 60 s **sem consumir tentativa** nem marcar o conector com erro; só falha normalmente se persistir por mais de 1 h. Antes, duas coletas seguidas na mesma fonte podiam acabar em dead-letter sem falha real.
- **Upload de evidência** — leitura e `fsync` saem do loop de eventos (threadpool) e o lock `FOR UPDATE` da versão só é pego depois que o arquivo chegou, não durante o upload.
- **IP real** — `_RealIPMiddleware` escolhe o primeiro endereço não-privado lendo `X-Forwarded-For` da direita para a esquerda, em vez de confiar na primeira entrada (forjável). Verificado que o Next repassa o header do Caddy sem alterá-lo.
- **Auditoria** — criação de usuário, entidade e item de workspace, leitura e entrega de alerta passam a gerar registro; entidade duplicada retorna `409` em vez de `500`.
- **Entrega de alertas** — `POST /alerts/{id}/deliver` só envia para o e-mail do próprio usuário ou domínios de `ALERT_RECIPIENT_DOMAINS` (`403` nos demais).
- **Ingestão** — o snapshot anterior de cada identidade vem de uma única consulta (era uma por item).
- **Sessões** — `last_used_at` é atualizado (no máximo a cada 5 min) e sessões expiradas são removidas periodicamente pelo `sweep`.
- Mastodon valida o teto de `limit` (40) na configuração, não só na coleta; `TRUSTED_HOSTS` não inclui mais `testserver`; removido o endpoint estático `/metrics`.

### Frontend

- Listas em **tabela** (colunas inferidas, datas em pt-BR, sem colunas de UUID) em vez de JSON cru.
- **Ações na interface**: enviar/baixar/verificar evidência, gerar/baixar relatório, criar entidade, criar/pausar/retomar/executar monitor, iniciar/cancelar/reenviar coleta, sugerir e revisar correlações (justificativa inline), marcar alerta como lido. Novas seções `Coletas` e `Correlações` no menu.
- Testes unitários com Vitest (`npm test`, também no CI); página inicial sem promessa de cadastro gratuito.

### Testes

- 85 testes de backend (eram 77) e 11 de frontend; fluxos verificados no navegador contra a API real.

---

## 0.4.4 — migrações em sincronia, log de acesso e licença (2026-12-29)

- **Migração `0005`** — `alembic check` (rodado num PostgreSQL real) falhava: `users.email`, `sessions.token_hash` e `connector_configurations.connector_id` tinham constraint única *e* índice equivalente (e o índice de `connector_configurations` nem era único); `ix_observations_ext_lookup` existia só na migração e `ix_monitors_next_run_at` só no modelo. Modelos e migração alinhados; ciclo upgrade → downgrade base → upgrade validado.
- **CI** — o job de backend passa a rodar `alembic check`; o de frontend roda `npm run lint` e `npm run typecheck` (antes só `npm ci`).
- **Log de acesso** — `request_completed` não registrava método, rota, status nem duração; agora registra (somente o path, nunca a query string). Coberto por teste.
- **`LICENSE`** — titular do copyright atualizado para "Sentinela contributors" (MIT).
- Validado em PostgreSQL real: exclusão de evidência pelo ramo JSONB, paginação com window function, auditoria e CSRF não-ASCII.

---

## 0.4.3 — correções da revisão completa do código (2026-12-24)

### Correções

- **`docker-compose.override.yml` → `docker-compose.dev.yml`** — o override referenciava `build.target: dev`, estágio que nenhum Dockerfile tinha; o `docker compose up --build` documentado falhava. Os Dockerfiles ganharam os estágios `dev` e `production` (o último continua sendo o alvo padrão) e o arquivo deixou de ser carregado automaticamente, para não forçar `ENVIRONMENT=development` em hosts de produção. Uso: `make dev`.
- **`GET /monitors/{id}/diff`** — nunca funcionava: filtrava runs `completed` (o worker grava `succeeded`), ordenava por UUID aleatório e comparava fingerprints que nunca coincidem (coletas sem mudança não gravam observações). Agora compara o estado das observações do monitor ao fim das duas últimas coletas bem-sucedidas; coberto por teste com o worker real.
- **Frontend `[section]`** — Observações, Entidades, Evidências e Relatórios retornavam 422 (exigem `investigation_id`); a página ganhou seletor de investigação. A paginação passou a usar `skip` ou `offset` conforme o endpoint (monitores, evidências e relatórios paginam por `offset` e mostravam sempre a primeira página).
- **`GET /audit`** — eventos sem investigação (login, alterações de usuário, conectores) nunca apareciam, nem para administradores. `/audit`, `/workspace-items` e `/admin/connectors` agora aceitam `skip`/`limit` e têm ordenação estável; `skip` negativo é ajustado e `limit` de `/search` é limitado.
- **IA local (Ollama)** — `validate_public_url` rejeitava `http://ollama:11434`, então toda análise caía em `fallback`. Novo `validate_model_url` aceita hosts internos e bloqueia credenciais, query e endereços link-local/não especificados.
- **Caddy** — removida a `Content-Security-Policy` estática (`script-src 'self'`), que bloqueava os scripts inline com nonce do Next; a CSP vem apenas do `proxy.ts` (com `unsafe-eval` só fora de produção).
- **Redis** — `maxmemory-policy` volta a `noeviction`: o mesmo Redis guarda a fila do Celery e os contadores de login, que `allkeys-lru` podia evictar.
- **Limite global de requisições** — `request_rate_limit` existia, mas nenhuma rota o usava; agora protege todos os routers `/api/v1` (fail-open se o Redis cair; o login segue fail-closed).
- **CSRF** — header `X-CSRF-Token` com caracteres não-ASCII causava 500; agora 403.
- **`pause_monitor`** — mesma consulta N+1 de `toggle_connector` removida.

### Testes

- 76 testes (eram 69): diff de monitor ponta a ponta, auditoria de admin, paginação, CSRF não-ASCII, rate limit global e validação da URL do modelo local.

---

## 0.4.2 — ferramenta, paginação e divisão de intelligence.py (2026-12-14)

### Backend

- **`routes/intelligence.py`** → **`routes/intelligence/`** (pacote) — dividido em
  `correlations.py` (correlações + grafo), `evidence.py`, `reports.py`,
  `ai_analysis.py`, `indicators.py` e `_shared.py` (helpers comuns: `DB`, `Actor`,
  `public_record`, `page`, `scoped_record`, `audit`, `context_for`,
  `InvestigationBody`). O arquivo tinha 762 linhas misturando cinco domínios
  diferentes; `from app.routes.intelligence import router` continua funcionando
  sem mudanças para quem importa o módulo.
- **`routes/collection.py`** — `toggle_connector` cancelava runs em um loop por
  job (N+1: uma query de `CollectionRun` por `CollectionJob` ativo); substituído
  por uma única query com `job_id.in_(...)`.
- **`routes/kali.py`** — `response_model=KaliHealthOut` adicionado ao único
  endpoint que tinha ficado de fora da rodada anterior de schemas Pydantic.
- **`auth.py`** — `cast()` nos retornos de `_redis_client.eval()`/`.get()`; os
  stubs do `redis-py` compartilham um tipo `Union[Awaitable, Any]` entre os
  clients sync e async, e o `window` do rate limit precisa ser `str` (não `int`)
  para o `ARGV` do script Lua. mypy tinha 3 erros reais (não cosméticos) aqui.
- **`pyproject.toml`** — `UP046` (sintaxe PEP 695 para genéricos) ignorado
  deliberadamente; `TypeVar` é mantido por compatibilidade mais ampla com
  Pydantic, não por preferência de estilo.

### Frontend

- **`[section]/page.tsx`** e **`admin/page.tsx`** — paginação visível (Anterior
  / Próxima + contagem "X–Y de Z") usando o `total` que a API já retornava e
  era descartado; antes, com mais de 50 registros, os itens extras
  desapareciam silenciosamente da tela sem nenhum aviso.
- **`admin/page.tsx`**, **`investigations/new/page.tsx`** — `queryClient`
  adicionado às dependências dos `useCallback` que o usam
  (`react-hooks/exhaustive-deps`).
- **`graph/page.tsx`** — `nodes`/`edges` derivados de `data` agora memoizados
  com `useMemo`; antes eram recriados a cada render e invalidavam a
  memoização de `useMemo`/`useCallback` que dependiam deles.
- **`middleware.ts`** → **`proxy.ts`** — Next.js 16 renomeou a convenção
  (`middleware` → `proxy`); comportamento idêntico, remove o aviso de
  depreciação do build.
- **`smoke.spec.ts`** — tipo de `storageState` agora inferido do retorno real
  de `ctx.storageState()` em vez de um shape manual incompleto (faltavam
  `origins`, `expires`, `httpOnly`, `secure`, `sameSite` obrigatórios), o que
  quebrava `tsc`; também captura todos os atributos reais do cookie.
- **`apps/web/package-lock.json`** — estava fora de sincronia com
  `package.json` desde a adição do React Query e do `openapi-typescript`;
  `npm ci` (Makefile, Dockerfile, CI) falhava com `EUSAGE`. Regenerado.

### Testes

- Suíte dividida junto com `intelligence.py`; 69/69 testes continuam passando
  após a reorganização em pacote. `ruff`, `mypy`, `eslint --max-warnings=0`,
  `tsc --noEmit` e `next build` sem nenhum erro ou warning.

---

## 0.4.1 — correções de bugs e consolidação de módulos (2026-12-11)

### Backend

- **`routes/core.py`** — restaurado import `func` removido por engano; causava `NameError` em runtime no endpoint `/dashboard` ao tentar executar `func.count()`.
- **`routes/intelligence.py`** — `cast(JSONB)` na rotina de purge de evidências falhava no SQLite (usado nos testes); adicionado fallback para dialetos que não são PostgreSQL, usando varredura completa na investigação quando `JSONB` não está disponível.
- **`routes/intelligence.py`** — `page()` e `public_record()` locais substituídos por `dump()` e `page_simple()` de `pagination.py`; elimina o terceiro duplicado de serialização e alinha comportamento de exclusão de campos com `core.py` e `collection.py`.

### Frontend

- **`investigations/new/page.tsx`** — `queryClient.invalidateQueries(['section','investigations'])` chamado após `POST` bem-sucedido; sem isso a lista em `/investigations` ficava obsoleta até o `staleTime` de 30 s.
- **`admin/page.tsx`** — `invalidateQueries(['section','admin/users'])` adicionado após `changeRole`, `toggleActive` e `createUser` para manter o cache React Query em sincronia com o estado local imediato.

### Testes

- Todos os 62 testes passando; dois bugs foram descobertos e corrigidos durante a execução: `NameError` no `/dashboard` e falha de `JSONB` no SQLite.

---

## 0.4.0 — melhorias de qualidade, performance e DX (2026-12-08)

### Backend

- **`app/schemas.py`** (novo) — schemas Pydantic de saída para todos os recursos principais (`InvestigationOut`, `EntityOut`, `ObservationOut`, `AlertOut`, `ConnectorOut`, `DashboardOut`, `PageOut[T]`, etc.); `response_model=` adicionado a todos os endpoints de `core.py` e `collection.py` para documentação OpenAPI automática e validação de saída.
- **`routes/core.py`** — `page()` reescrito com window function `count(*) OVER()` para eliminar o segundo `COUNT(*)` em toda listagem paginada; fallback para `COUNT` explícito quando `skip` ultrapassa o total.
- **`routes/core.py`** — novo endpoint `GET /observations/cursor` com paginação cursor-based (`collected_at + id`) estável sob inserções concorrentes.
- **`routes/collection.py`** — novo endpoint `GET /monitors/{id}/diff` que compara fingerprints entre as duas coletas (`CollectionRun`) mais recentes concluídas, retornando listas de fingerprints novos, removidos e contagem de inalterados.
- **`routes/intelligence.py`** — `ConnectorError` adicionado ao bloco `except` em `/ai/analyze`; exceção não era capturada e vazava como 500.
- **`app/models.py`** — tabelas RBAC mortas (`roles`, `permissions`, `role_permissions`) removidas; RBAC já era baseado em `user.role`.
- **`migrations/0004`** — migração DDL para remoção das tabelas RBAC com `downgrade` correto (`server_default=sa.func.now()` em `created_at`).
- **`app/auth.py`** — comentário documentando a limitação do fallback `_local_attempts` com múltiplos processos worker.

### Infra / DevEx

- **`docker-compose.yml`** — `maxmemory-policy` do Redis corrigido de `noeviction` para `allkeys-lru`; healthcheck adicionado ao serviço `worker` Celery.
- **`docker-compose.override.yml`** (novo; renomeado para `docker-compose.dev.yml` na 0.4.3) — overrides de desenvolvimento com `uvicorn --reload`, volume mount de código-fonte como `:ro` e hot-reload do frontend Next.js; ativado automaticamente por `docker compose up` (a partir da 0.4.3, apenas via `make dev`).

### Frontend

- **`apps/web/package.json`** — `@tanstack/react-query ^5.0.0` adicionado como dependência; `openapi-typescript ^7.0.0` adicionado como devDependency; script `types:generate` para sincronizar tipos TypeScript com a OpenAPI spec.
- **`src/lib/query-client.ts`** (novo) — `QueryClient` com singleton browser-side, `staleTime` de 30 s, retry excluindo 401/403.
- **`src/lib/api.ts`** (novo) — funções de fetch tipadas (`api.me()`, `api.dashboard()`, `api.investigations()`, `api.section()`).
- **`src/components/QueryProvider.tsx`** (novo) — provider `'use client'` envolvendo `{children}` em `layout.tsx`.
- **`app/dashboard/page.tsx`** — migrado de `useEffect + fetch + useState` para `useQuery`; redireciona para `/login` em erro 401.
- **`app/[section]/page.tsx`** — migrado para `useQuery`; `use(params)` em vez de `params.then()`.
- **`src/types/api.d.ts`** (novo) — tipos TypeScript manuais (substituídos na primeira execução de `npm run types:generate`).

### Testes

- **`apps/api/tests/test_endpoints.py`** (novo) — 12 testes de integração HTTP cobrindo: 401 sem autenticação, CSRF em POST e PATCH, RBAC (viewer bloqueado, analyst autorizado), paginação com total correto e sem sobreposição, fluxo completo criar/ler investigação, 404, isolamento de investigação entre usuários, health check.
- **`apps/web/tests/e2e/smoke.spec.ts`** — `beforeAll` autentica via API e persiste cookies em `storageState`; dois testes authenticated: dashboard visível sem redirecionar para `/login`, link "Criar investigação" acessível para analistas; `test.skip` gracioso quando usuário de teste não está semeado.

## 0.3.4 — revisão completa do código (2026-11-24)

### Segurança / Correções

- **`monitoring.py`** — `str(error)` → `error.args[0]` com verificação de tipo; consistente
  com a correção aplicada em `collection.py` na 0.3.2.
- **`cli.py`** — argumento `--password` removido do CLI `create-admin`; senha sempre via
  `getpass` para evitar exposição em `ps aux` e histórico do shell (CWE-214).
- **`routes/intelligence.py`** — `AIBody.task` usa `Literal` com todos os valores válidos;
  validação redundante `if body.task not in TASKS` removida da rota.
- **`routes/core.py`** — `InvestigationIn.objective` e `.scope` têm `max_length=10000`.
- **`ci.yml`** — `REDIS_PASSWORD: ci-only-redis-password` adicionado a todos os jobs de
  container; CI deixaria de funcionar após a adição de `--requirepass` ao Redis.

## 0.3.3 — hardening de validação de entrada (2026-11-23)

### Segurança / Validação

- **`routes/core.py`** — `WorkspaceIn.kind` e `.status` usam `Literal` (validação antes do banco);
  `WorkspaceIn.label`/`content` têm `max_length`; `EntityIn` com `Field(max_length=...)`
  em todos os campos string; `UserIn.role` usa `Literal`; `MemberIn.role` usa `Literal`;
  `MemberIn.email` trocado de `str` para `EmailStr`; verificações de role duplicadas removidas
  das rotas (já cobertas pelo schema Pydantic).
- **`config.py`** — `smtp_from` validado como `EmailStr`; impede header injection no campo `From:`
  de e-mails de alerta.
- **`migrations/0002`** — corrigida para adicionar colunas `label` e `status` faltantes em
  `workspace_items` (ausentes de `0001`) e dois CHECK constraints (`valid_kind`,
  `valid_workspace_status`).

## 0.3.2 — auditoria de segurança: achados restantes (2026-11-23)

### Segurança

- **`main.py`** (FIND-05 / CWE-200) — `/metrics/prometheus` agora retorna 404 para qualquer
  peer que não seja loopback ou RFC-1918; guarda na camada ASGI, independente do Caddy.
- **`collection.py`** (FIND-10 / CWE-209) — `str(error)` substituído por `error.args[0]`
  com verificação de tipo; garante que somente o texto literal da `ConnectorError` é serializado,
  nunca `repr()` de objetos arbitrários com tokens ou payloads.
- **`Dockerfile` (api)** (FIND-09) — `--proxy-headers --forwarded-allow-ips 127.0.0.1`
  removidos do uvicorn; flag era ineficaz na rede bridge Docker (Caddy chega com IP 172.x.x.x)
  e conflitava com `_RealIPMiddleware`, que já faz o trabalho correto.
- **`package.json`** (FIND-11) — `next` e `eslint-config-next` corrigidos de `^16.4.3`
  (versão inexistente) para `^15.1.0`.

## 0.3.1 — auditoria de segurança (2026-11-23)

### Segurança — ALTA

- **`kali_mcp.py`** (FIND-01 / CWE-918) — `httpx.get()` direto substituído por `PublicNetworkBackend`
  com `validate_public_url()`; endpoint nunca chamava a pilha SSRF dos conectores.
- **`config.py`** (FIND-02 / CWE-311) — `CONNECTOR_SECRET_KEY` vazia agora falha em qualquer ambiente
  fora de `development`; credenciais de conector não ficam mais desprotegidas em staging/produção.

### Segurança — MÉDIA

- **`docker-compose.yml`** (FIND-03 / CWE-306) — Redis agora exige `REDIS_PASSWORD`; `--requirepass`
  passado ao servidor; `REDIS_URL` atualizada para incluir senha.
- **`main.py`** (FIND-04 / CWE-200) — `/docs`, `/redoc` e `/openapi.json` desabilitados quando
  `ENVIRONMENT=production`; OpenAPI nunca exposto em produção.
- **`notifications.py`** (FIND-06 / CWE-321) — Webhook bloqueado quando `ALERT_WEBHOOK_SECRET` está
  vazio; `config.py` em produção valida a presença da chave quando `ALERT_WEBHOOK_URL` está definida.
- **`notifications.py`** (FIND-12) — `smtp.starttls()` agora usa `ssl.create_default_context()`;
  certificado do servidor SMTP verificado corretamente.
- **`models.py`** (FIND-07 / CWE-20) — `WorkspaceItem.status` protegido com `CHECK` constraint
  `('open','in_progress','resolved','dismissed')`.
- **`routes/core.py`** (FIND-08 / CWE-20) — `UserIn.email` trocado de `str` para `EmailStr`.

### Infraestrutura

- **`.env.example`** — adicionado `REDIS_PASSWORD`; corrigido `SMTP_FROM` legado.
- **`scripts/setup_env.py`** — gera `REDIS_PASSWORD` automaticamente junto com os outros secrets.
- **`migrations/versions/0002_workspace_status_constraint.py`** — migração DDL para o novo
  CHECK constraint em `workspace_items.status`.

## 0.3.0 — melhorias de qualidade e acessibilidade (2026-11-22)

### Frontend

- **`globals.css`** — desminificado; adicionada classe `.error` (vermelho `#f87171`), `:focus` outline,
  hover com transição, tipografia com `line-height`, media query legível.
- **`next.config.ts`** — desminificado; adicionado `headers()` com `X-Frame-Options: DENY`,
  `Content-Security-Policy`, `Referrer-Policy`, `Permissions-Policy` e `X-Content-Type-Options`
  no nível Next.js (camada adicional ao Caddy).
- **`Dockerfile` (web)** — `--chown=node:node` nos `COPY` do standalone; copia `public/`;
  `NEXT_TELEMETRY_DISABLED=1`; `--ignore-scripts` no `npm ci`.
- **`layout.tsx`** — declara `icons` em `metadata` para favicon e `apple-touch-icon`.
- **`login/page.tsx`**, **`investigations/new/page.tsx`**, **`search/page.tsx`** —
  handlers convertidos para `useCallback` com dependências explícitas.
- **`[section]/page.tsx`** — adicionado `?skip=0&limit=50` para paginação explícita;
  trata 401/403 com mensagens diferenciadas.
- **`graph/page.tsx`** — `useCallback` em `exportJson`; `<title>` e `aria-label` em cada
  nó SVG para acessibilidade de leitores de tela.
- **`smoke.spec.ts`** — desminificado; `describe` blocks; teste de mensagem de erro com
  credenciais inválidas; teste de botão desabilitado durante envio.

### Backend

- **`routes/core.py`** — anotações de tipo explícitas em `dump()` e `page()`.

### Documentação

- **`ROADMAP.md`** — criado com itens curto/médio/longo prazo e seção "fora do escopo".
- Toda documentação atualizada para refletir o estado atual do código.

---

## 0.2.0 — hardening e qualidade de código (2026-11-18)

### Segurança

- **`Dockerfile` (api)** — `--forwarded-allow-ips *` substituído por `127.0.0.1`;
  uvicorn agora só confia em `X-Forwarded-For` do proxy Caddy (loopback), consistente
  com `_RealIPMiddleware`; a configuração anterior permitia que qualquer cliente
  falsificasse o IP e escapasse do throttle de login.
- **`Caddyfile`** — adicionados `X-Frame-Options: DENY`, `Content-Security-Policy`,
  `Permissions-Policy`; HSTS reforçado com `preload`.

### Migrações

- **`migrations/versions/0001_initial.py`** — substituído `Base.metadata.create_all/drop_all`
  (anti-padrão Alembic) por DDL explícito com todas as tabelas, índices e `downgrade` correto
  em ordem reversa.

### Scripts

- **`scripts/purge_expired_evidence.py`** — modernizado para SQLAlchemy 2.x `select()`;
  shebang; saída estruturada com contagem de erros; `sys.exit(1)` quando há falhas de storage.
- **`scripts/demo_public.py`** — reformatado de código minificado para legível;
  tratamento de `HTTPError`/`URLError` com mensagem em `stderr`.

### Frontend

- Todos os 8 arquivos de página Next.js desminificados e reestruturados com estados
  `loading`/`error`, `role="alert"` em mensagens de erro, `autoComplete` em campos de senha.

---

## 0.1.1 — correções de segurança (2026-11-12)

- **`notifications.py`** — corrigido `hmac.new` (inexistente) para `hmac.HMAC`;
  webhook estava inoperante.
- **`notifications.py`** — webhook HTTPS passa por `PublicNetworkBackend` com DNS pin,
  prevenindo DNS rebinding.
- **`notifications.py`** — `_validate_recipient()` com regex e proteção contra
  header injection via e-mail malformado.
- **`routes/core.py`** — parâmetro `recipient` trocado de `str` livre para `EmailStr`;
  `ValueError` retorna 422 em vez de 502.
- **`main.py`** — `_RealIPMiddleware` só lê `X-Forwarded-For` quando o peer TCP direto
  é loopback ou RFC-1918/ULA.
- **`observability.py`** — `X-Request-ID` sanitizado (`[A-Za-z0-9\-_]`, máx 64 chars)
  antes de ser refletido no response header e gravado no log.

---

## 0.1.0 — desenvolvimento inicial (2026-10-12)

- Plataforma MIT com monólito modular FastAPI/Next.js e PostgreSQL/Redis/Celery.
- Docker Compose com serviço isolado de migração, volumes persistentes, worker e Beat.
- HTTPS Caddy para produção; Prometheus opcional.
- Geração local de segredos; backup/restauração consistente de banco e evidências.
- Logging JSON com `request_id`, usuário e contexto operacional de jobs.
- Busca global persistida; revogação global de sessões; configuração administrativa de conectores.
- CI: inicia API, worker, Beat; smoke tests Playwright.
- Grafo web com filtros de escopo e exportação JSON.
- Notificações SMTP e webhooks HMAC SHA-256 para alertas.
- Revogação global de sessões e expurgo de evidências expiradas via `make purge`.
- Documentação de arquitetura, conectores autorizados, segurança, privacidade e operação.
