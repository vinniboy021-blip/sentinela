## O que muda e por quê

<!-- Descreva a motivação, não só o diff. Referencie issues com "Fecha #123". -->

## Checklist

- [ ] `make lint` e os testes relevantes passam (`pytest`; `npm test` no frontend)
- [ ] Mudança de banco inclui migração Alembic com `upgrade`/`downgrade` e `alembic check` limpo
- [ ] Rotas novas verificam papel e escopo da investigação, com teste de 403/404
- [ ] Sem credenciais, dados pessoais ou fixtures que pareçam coletas reais
- [ ] `CHANGELOG.md` (seção `Unreleased`) e a documentação afetada foram atualizados
- [ ] Mudanças de interface foram verificadas no navegador (descreva ou anexe captura)
