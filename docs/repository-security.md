# Seguridad de `main`

Que un repositorio sea público solo permite leerlo y crear forks; no concede permiso para publicar.
Para reducir errores incluso entre colaboradores, configure un ruleset para `main`:

1. Require a pull request before merging (1 aprobación y resolver conversaciones).
2. Require status checks: `test` y `research-backtest`.
3. Block force pushes and deletions; require linear history.
4. Do not allow bypass / apply rules to administrators.
5. Restrict updates a los mantenedores autorizados cuando el plan de GitHub lo permita.

El workflow usa `permissions: contents: read`; por tanto no puede modificar el repositorio.

