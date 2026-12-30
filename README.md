<h1 align="center">Sentinela</h1>

<p align="center">
  Plataforma open source para investigações sobre <strong>fontes públicas e autorizadas</strong>,<br>
  com proveniência auditável, controle de acesso por investigação e evidências verificáveis.
</p>

<p align="center">
  <a href="https://github.com/vinniboy021-blip/sentinela/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/vinniboy021-blip/sentinela/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="Licença MIT" src="https://img.shields.io/badge/licen%C3%A7a-MIT-blue.svg"></a>
  <img alt="Versão" src="https://img.shields.io/badge/vers%C3%A3o-0.4.6-informational">
  <img alt="Python 3.12" src="https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white">
  <img alt="Node 22" src="https://img.shields.io/badge/node-22-339933?logo=nodedotjs&logoColor=white">
</p>

<p align="center">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white">
  <img alt="Next.js" src="https://img.shields.io/badge/Next.js-000000?logo=nextdotjs&logoColor=white">
  <img alt="PostgreSQL" src="https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white">
  <img alt="Redis" src="https://img.shields.io/badge/Redis-DC382D?logo=redis&logoColor=white">
  <img alt="Celery" src="https://img.shields.io/badge/Celery-37814A?logo=celery&logoColor=white">
  <img alt="Docker" src="https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white">
</p>

> **Uso autorizado.** A existência de conteúdo publicamente acessível não elimina obrigações legais de finalidade, autorização e retenção. Veja [PRIVACY.md](PRIVACY.md) e [SECURITY.md](SECURITY.md).

<p align="center">
  <img alt="Dashboard" src="docs/images/dashboard.jpg" width="49%">
  <img alt="Monitoramento recorrente" src="docs/images/monitoramento.jpg" width="49%">
  <img alt="Revisão de correlações" src="docs/images/correlacoes.jpg" width="49%">
  <img alt="Evidências com SHA-256" src="docs/images/evidencias.jpg" width="49%">
</p>
<p align="center"><sub>Interface com dados de exemplo (domínios <code>example.org</code>/<code>example.net</code>).</sub></p>

## Por que o Sentinela

- **Proveniência em tudo.** Cada observação guarda a fonte, a URL de origem, o método de aquisição e um *fingerprint*; mudanças geram novas versões, nunca sobrescrevem.
- **Correlação sob revisão humana.** O motor apenas *sugere* vínculos (com explicação e pontuação); nada é confirmado sem justificativa de um analista, e toda decisão é reversível.
- **Evidências íntegras.** Upload com SHA-256, versões imutáveis, verificação sob demanda, download seguro e expurgo auditado.
- **Acesso por investigação.** Papéis `admin`, `analyst` e `viewer`, mais colaboradores por investigação; auditoria de todas as escritas.
- **Coleta responsável.** Conectores para fontes públicas com *rate limit*, DNS pinning contra SSRF, retries com backoff e *dead letter*.
- **Sem dependências pagas.** Funciona com PostgreSQL, Redis e fontes abertas; IA opcional e local (Ollama), desabilitada por padrão.

## Como funciona

```mermaid
flowchart LR
  U[Analista] --> W[Next.js]
  W --> A[FastAPI]
  A --> P[(PostgreSQL)]
  A --> R[(Redis)]
  B[Celery Beat] --> R
  R --> K[Workers Celery]
  K -->|HTTPS + DNS pin| S[Fontes públicas autorizadas]
  K --> P
  A --> E[(Evidências privadas)]
```

Detalhes em [ARCHITECTURE.md](ARCHITECTURE.md).

## Requisitos

| Componente | Versão mínima |
|---|---|
| Docker Engine | 24+ |
| Docker Compose | 2.24.4+ |
| RAM disponível | 4 GB |
| Python (scripts) | 3.12+ |

## Início rápido

```bash
git clone https://github.com/vinniboy021-blip/sentinela.git && cd sentinela
cp .env.example .env
python3 scripts/setup_env.py        # gera senhas e chave Fernet — não imprime segredos
docker compose up -d --build
docker compose exec api python -m app.cli create-admin --email admin@example.org
```

A senha é solicitada interativamente e não é registrada. **Não existe administrador ou senha padrão.**

- Interface web: http://localhost:3000
- Documentação OpenAPI: http://localhost:8000/docs
- PostgreSQL e Redis **não** publicam portas no host.

O serviço `migrate` aplica as migrações Alembic antes de liberar API, workers e scheduler.

## Fluxo de uso básico

1. Autentique-se e crie uma investigação com objetivo, escopo e base de autorização.
2. Em **Coletas**, escolha uma fonte (ex.: `rdap`, `github`) e consulte um domínio, perfil ou repositório público; em **Observações** veja os registros e suas URLs de origem.
3. Em **Monitoramento**, crie um monitor recorrente (intervalo ou cron UTC): o Beat despacha sem ação manual e cada execução fica registrada.
4. Em **Correlações**, gere sugestões a partir das entidades e confirme ou rejeite com justificativa; as relações confirmadas aparecem no **Grafo**.
5. Em **Evidências**, envie arquivos, verifique o SHA-256 e baixe cada versão; em **Relatórios**, exporte JSON, CSV ou Markdown.
6. Em **Alertas**, acompanhe mudanças detectadas pelos monitores.

Colaboradores são adicionados por e-mail ou ID via `POST /api/v1/investigations/{id}/members` com papel `editor` ou `viewer`; o RBAC vale em todas as consultas e mutações.

## Comandos de operação

```bash
make up          # sobe os containers
make dev         # modo desenvolvimento com hot-reload (docker-compose.dev.yml)
make health      # verifica saúde dos serviços
make logs        # acompanha logs em tempo real
make migrate     # aplica migrações pendentes
make backup      # backup consistente de banco + evidências
make restore BACKUP=/caminho/do/backup
make purge       # expurga evidências com retenção expirada
make audit       # linters, tipos, testes e auditoria de dependências
make down        # para os containers
```

> `make restore` substitui os dados configurados e pressupõe revisão prévia do backup pelo operador. Backups pausam brevemente os serviços escritores para preservar consistência. **`docker compose down -v` apaga os volumes permanentemente.**

## Segurança — resumo

- Argon2id para senhas; sessões opacas com token armazenado como hash; CSRF em todas as escritas; limite de tentativas de login e limite global de requisições por IP.
- DNS pin no TCP connect para todos os conectores e webhooks externos — previne SSRF e DNS rebinding.
- `X-Forwarded-For` só é aceito de peers loopback/RFC-1918 (proxy Caddy) e o IP do cliente é o primeiro endereço público lendo da direita, ignorando entradas forjadas.
- CSP com *nonce* por requisição e demais cabeçalhos de segurança.
- Credenciais de conectores criptografadas em repouso com Fernet (`CONNECTOR_SECRET_KEY`).
- Auditoria de todas as ações de escrita, incluindo eventos de login e administração.

Detalhes completos em [SECURITY.md](SECURITY.md).

## Documentação

| Documento | Conteúdo |
|-----------|----------|
| [INSTALLATION.md](INSTALLATION.md) | Docker, desenvolvimento local, cloud com proxy CA |
| [CONFIGURATION.md](CONFIGURATION.md) | Variáveis de ambiente e referência de configuração |
| [API.md](API.md) | Visão geral dos grupos de rotas REST |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Diagrama de componentes e fluxo de coleta |
| [CONNECTORS.md](CONNECTORS.md) | Fontes disponíveis, limitações e configuração |
| [DEPLOYMENT.md](DEPLOYMENT.md) | Produção com Caddy, TLS e hardening |
| [SECURITY.md](SECURITY.md) | Controles, boas práticas e reporte de vulnerabilidades |
| [PRIVACY.md](PRIVACY.md) | Princípios de privacidade e minimização de dados |
| [TESTING.md](TESTING.md) | Suíte de testes, fixtures e CI |
| [MONITORING.md](MONITORING.md) | Prometheus, alertas e observabilidade |
| [TROUBLESHOOTING.md](TROUBLESHOOTING.md) | Problemas comuns e diagnóstico |
| [CHANGELOG.md](CHANGELOG.md) | Histórico de versões e correções |
| [ROADMAP.md](ROADMAP.md) | Próximas funcionalidades planejadas |
| [docs/AUDIT.md](docs/AUDIT.md) | Registro de auditoria e evidências de validação |
| [docs/IMPLEMENTATION_MATRIX.md](docs/IMPLEMENTATION_MATRIX.md) | O que está implementado vs. validado vs. limitado |

## Desenvolvimento

```bash
make install     # instala dependências Python e Node.js
make lint        # Ruff + mypy + ESLint + tsc
make test        # pytest (API) — no frontend: cd apps/web && npm test
```

Veja [CONTRIBUTING.md](CONTRIBUTING.md) e [TESTING.md](TESTING.md) para o fluxo completo. A demonstração [scripts/demo_public.py](scripts/demo_public.py) consulta uma fonte pública real; os testes com fixtures permanecem separados.

## Contribuindo e licença

Issues e pull requests são bem-vindos: use os modelos em `.github/` e leia o [CONTRIBUTING.md](CONTRIBUTING.md). Vulnerabilidades devem ser reportadas de forma privada, conforme o [SECURITY.md](SECURITY.md).

Distribuído sob a licença [MIT](LICENSE).
