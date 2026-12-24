# Fare un rilascio

Per chi mantiene PachiMud. Le versioni seguono `CHANGELOG.md` («Politica di versione»); la versione sta **solo** in `pyproject.toml`
(`pachimud --version`, `world`, MSSP e livectl la leggono dal pacchetto installato) e il tag e' `vX.Y.Z`. La pubblicazione su PyPI si fa
solo quando e' stata decisa.

## Prima del tag

1. **CI verde** sul commit da rilasciare (job `check`, `perf` e `postgres` di `.github/workflows/ci.yml`), e in locale:

   ```bash
   uv run pytest -q && uv run pyright && uv run pachimud validate --strict && uv lock --check
   ```

2. **Versione**: `uv version X.Y.Z` (oppure `uv version --bump minor|patch`) aggiorna `pyproject.toml` e `uv.lock`; nient'altro da
   toccare.
3. **CHANGELOG**: il contenuto di `[Non rilasciato]` diventa `## [X.Y.Z] - AAAA-MM-GG` (la data del tag), sopra resta un
   `## [Non rilasciato]` vuoto, i link in fondo puntano al tag nuovo. Un cambiamento incompatibile ha la sua riga in «Note di migrazione»
   (cosa deve fare chi aggiorna).
4. Commit `Rilascio X.Y.Z` con questi due file.

## Pacchetti: costruirli e provarli

```bash
rm -rf dist && uv build                          # dist/pachimud-X.Y.Z.tar.gz e dist/pachimud-X.Y.Z-py3-none-any.whl
```

`uv_build` mette nel wheel tutto `src/pachimud` e solo quello. Controlla che ci siano i file che non sono Python:

```bash
w=dist/pachimud-X.Y.Z-py3-none-any.whl
list=$(unzip -l "$w")
for p in packs/base/definitions/classes/ packs/base/definitions/skills/ packs/classic/definitions/classes/ packs/classic/definitions/skills/ definitions/tables/ definitions/commands/ definitions/locales/it/ definitions/locales/en/ \
         definitions/texts/ packs/classic/definitions/zones/summons/ packs/classic/definitions/zones/survival/ extras/clan/definitions/ migrations/env.py \
         migrations/script.py.mako migrations/versions/ config/schema/json-schema/; do
  grep -q "pachimud/$p" <<<"$list" && echo "ok  $p" || echo "MANCA $p"
done
grep -c 'pachimud/migrations/versions/.*\.py$' <<<"$list"   # come `ls src/pachimud/migrations/versions/*.py | wc -l`
grep 'dist-info/licenses/LICENSE' <<<"$list"
```

Restano fuori, per scelta: la zona di prova RavnFjord (`definitions/` della radice, che va nell'immagine Docker), `pachimud.yaml.example`,
`docs/`, `tests/`, `tools/`, `examples/` e i file Docker. Il sdist ha `src/`, `pyproject.toml`, `README.md` e `LICENSE`.

Poi installali in un ambiente pulito, **fuori dal repository** (cosi' non si legge nulla della copia di lavoro), con il Python minimo
e con quello di sviluppo:

```bash
repo=$PWD; d=$(mktemp -d) && cd "$d"
uv venv -q --python 3.12 whl && uv pip install -q --python whl "$repo"/dist/pachimud-X.Y.Z-py3-none-any.whl
uv venv -q --python 3.14 sd && uv pip install -q --python sd "$repo"/dist/pachimud-X.Y.Z.tar.gz
printf 'database_url: "sqlite+aiosqlite:///prova.db"\n' > prova.yaml
for v in whl sd; do
  $v/bin/pachimud --version                                  # X.Y.Z
  $v/bin/pachimud validate --strict                          # 0 errori, 0 avvisi (1 strati di contenuti)
  rm -f prova.db && $v/bin/pachimud db init --cfg-path prova.yaml && $v/bin/pachimud db upgrade --cfg-path prova.yaml
done
cd "$repo" && rm -rf "$d"
```

`validate --cfg-path prova.yaml` invece da' `start-room-missing`: il pacchetto non ha zone giocabili (`docs/gestione-server.md`). Per una
prova di avvio, in una cartella vuota: `pachimud new world`, `pachimud db init`, `pachimud serve` e un `telnet localhost 6000`.

Per la 0.1.0 (2026-12-03): wheel su Python 3.12 e sdist su 3.14 installati e provati cosi', tutti i file attesi presenti (44 migrazioni);
dal wheel anche l'avvio con una zona creata da `pachimud new zone`, un personaggio nuovo via telnet, il primo immortale di
`docs/gestione-server.md` e l'arresto con SIGTERM (`Arresto: tutto salvato`).

## Tag e rilascio su GitHub

```bash
git push origin main
git tag -a vX.Y.Z -m "PachiMud X.Y.Z"            # tag annotato, sul commit `Rilascio X.Y.Z`
git push origin vX.Y.Z
gh release create vX.Y.Z dist/* --title "PachiMud X.Y.Z" --notes-file note.md   # note.md = la sezione del CHANGELOG
```

## Immagine Docker

```bash
docker build --build-arg PACHIMUD_VERSION=$(uv version --short) -t pachimud:$(uv version --short) .
docker inspect --format '{{ index .Config.Labels "org.opencontainers.image.version" }}' pachimud:$(uv version --short)
```

Senza `--build-arg` (per esempio con `docker compose build`) la label vale `dev`. Un registro dove pubblicare l'immagine non e' ancora
stato scelto.

## PyPI (solo su decisione)

Prima TestPyPI, poi PyPI, con il token in `UV_PUBLISH_TOKEN` (mai in un file, nella cronologia o negli argomenti):

```bash
uv publish --publish-url https://test.pypi.org/legacy/ dist/*
uv venv -q /tmp/prova-pypi && uv pip install --python /tmp/prova-pypi --index-url https://test.pypi.org/simple/ \
  --extra-index-url https://pypi.org/simple/ --index-strategy unsafe-best-match pachimud==X.Y.Z
uv publish dist/*
```

Una versione caricata su PyPI non si puo' sostituire: un errore si corregge con una nuova versione di correzione (`X.Y.Z+1`).
