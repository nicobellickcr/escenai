# Contribuir · Contributing

## Español
¡Gracias por ayudar! Antes de abrir un PR:
1. Para dudas o ayuda, usa el Discord (https://discord.gg/MaEqa3ztGM), no los issues.
2. Abre un issue (bug o idea) para cambios grandes y acordamos el enfoque.
3. Rama desde `master`, commits pequeños con mensajes convencionales (`feat:`, `fix:`, `docs:`).
4. `make check` debe pasar (ruff, mypy strict, pytest). Cada bug corregido lleva su test.
5. Nunca subas claves, archivos `.env`, audios de voz ni videos renderizados.
6. No copies código ni recursos con licencias incompatibles; lo de terceros va en `THIRD_PARTY_NOTICES.md`.
7. Antes de abrir un PR corre `make leak-scan` (busca claves, rutas privadas y términos privados).

## English
Thanks for helping! Before opening a PR:
1. For questions or help, use Discord (https://discord.gg/MaEqa3ztGM), not issues.
2. Open an issue (bug or idea) for larger changes so we agree on the approach first.
3. Branch from `master`, small commits with conventional messages (`feat:`, `fix:`, `docs:`).
4. `make check` must pass (ruff, mypy strict, pytest). Every bug fix gets a regression test.
5. Never commit keys, `.env` files, voice recordings or rendered videos.
6. Don't copy code or assets under incompatible licenses; third-party work goes in `THIRD_PARTY_NOTICES.md`.

By contributing you agree your work is released under the MIT license and you follow the [Code of Conduct](CODE_OF_CONDUCT.md).
