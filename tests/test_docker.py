"""Configurazione Docker: compose, entrypoint e template (senza Docker: la build non si prova qui)."""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from pachimud.config.loader import load_pachimud_config

ROOT = Path(__file__).parent.parent
ENTRYPOINTS = [ROOT / "docker" / "entrypoint.sh", ROOT / "docker" / "editor-entrypoint.sh"]
TOKEN = "t" * 32


def _compose() -> dict:
    return yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))


def _bash(script: Path, body: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """Carica le funzioni dell'entrypoint (senza avviare `main`) ed esegue `body`."""
    full_env = {"PATH": os.environ["PATH"], **env}
    return subprocess.run(
        ["bash", "-c", f"set -euo pipefail; source {script}; {body}"],
        capture_output=True, text=True, env=full_env, check=False,
    )


def test_compose_ha_i_tre_servizi_e_postgres_non_e_pubblicato() -> None:
    services = _compose()["services"]
    assert set(services) == {"postgres", "pachimud", "pachimudeditor"}
    assert "ports" not in services["postgres"]
    assert services["postgres"]["healthcheck"]["test"][1].startswith("pg_isready")
    assert services["pachimud"]["depends_on"]["postgres"]["condition"] == "service_healthy"
    assert services["pachimud"]["ports"] == ["${PACHIMUD_BIND:-0.0.0.0}:${PACHIMUD_PORT:-6001}:6001"]
    # l'editor e' pubblicato solo su 127.0.0.1 salvo scelta esplicita
    assert services["pachimudeditor"]["ports"] == ["${EDITOR_BIND:-127.0.0.1}:${EDITOR_PORT:-8123}:8123"]
    assert services["postgres"]["restart"] == services["pachimudeditor"]["restart"] == "unless-stopped"
    assert services["pachimud"]["restart"] == "on-failure"  # `shutdown reboot` (75) e i crash ripartono, `shutdown` (0) no


def test_ogni_servizio_ruota_i_log_del_container() -> None:
    """Il driver `json-file` di Docker non ruota da solo: ogni servizio ha `max-size` e `max-file` (con un default)."""
    for name, service in _compose()["services"].items():
        log = service.get("logging")
        assert log and log["driver"] == "json-file", name
        assert {"max-size", "max-file"} <= set(log["options"]), name


def test_nessun_segreto_nei_file_docker() -> None:
    """Le password arrivano dall'ambiente: nei file ci sono solo riferimenti `${...}` o il segnaposto."""
    files = [ROOT / "compose.yaml", ROOT / ".env.example", ROOT / "Dockerfile", *(ROOT / "docker").glob("*.*")]
    for path in files:
        for line in path.read_text(encoding="utf-8").splitlines():
            match = re.match(r"\s*([A-Z_]*(PASSWORD|TOKEN|SECRET)[A-Z_]*)\s*[:=]\s*(.*)$", line)
            if match:
                value = match.group(3).split("#")[0].strip().strip('"')
                assert value in ("", "CAMBIAMI") or value.startswith("${") or value.startswith("$"), (path, line)


@pytest.mark.parametrize("script", ENTRYPOINTS, ids=lambda p: p.name)
def test_entrypoint_sintassi_e_shellcheck(script: Path) -> None:
    assert subprocess.run(["bash", "-n", str(script)], check=False).returncode == 0
    if shutil.which("shellcheck"):
        result = subprocess.run(["shellcheck", str(script)], capture_output=True, text=True, check=False)
        assert result.returncode == 0, result.stdout


def _game_env(tmp_path: Path, **extra: str) -> dict[str, str]:
    return {
        "PGPASSWORD": "pw-di-prova", "PGUSER": "u", "PGHOST": "h", "PGPORT": "5432", "PGDATABASE": "d",
        "EXTRA_CONTENT_DIR": str(tmp_path / "content"), **extra,
    }


def test_il_template_del_gioco_produce_un_pachimud_yaml_valido(tmp_path: Path, monkeypatch) -> None:
    out = tmp_path / "pachimud.yaml"
    script = ROOT / "docker" / "entrypoint.sh"
    template = ROOT / "docker" / "pachimud.yaml.template"
    body = f"set_defaults; derive_settings; render_config {template} {out}"
    result = _bash(script, body, _game_env(tmp_path, SERVER_NAME="Mio Mud", LIVECTL_TOKEN=TOKEN))
    assert result.returncode == 0, result.stderr
    for name, value in _game_env(tmp_path).items():
        monkeypatch.setenv(name, value)
    cfg = load_pachimud_config(out)
    assert cfg.server_name == "Mio Mud" and cfg.port == 6001 and cfg.start_room == 400001
    assert cfg.database_url == "postgresql+asyncpg://u:pw-di-prova@h:5432/d"  # la password si espande dall'ambiente
    assert "pw-di-prova" not in out.read_text(encoding="utf-8")  # e non e' mai scritta nel file generato
    assert cfg.livectl.enabled and cfg.livectl.socket_path == "/run/pachimud/pachimud.sock" and not cfg.livectl.allow_write
    assert cfg.welcome_message == "Welcome to {G}PachiMud!{x}" and cfg.extra_definition_paths == []


def test_livectl_spento_senza_token_e_contenuti_extra_solo_se_pieni(tmp_path: Path, monkeypatch) -> None:
    out = tmp_path / "pachimud.yaml"
    content = tmp_path / "content"
    content.mkdir()
    (content / ".gitkeep").touch()
    script = ROOT / "docker" / "entrypoint.sh"
    body = f"set_defaults; derive_settings; render_config {ROOT / 'docker' / 'pachimud.yaml.template'} {out}"
    assert _bash(script, body, _game_env(tmp_path, LIVECTL_TOKEN="corto")).returncode == 0
    for name, value in _game_env(tmp_path).items():
        monkeypatch.setenv(name, value)
    cfg = load_pachimud_config(out)
    assert not cfg.livectl.enabled and cfg.extra_definition_paths == []  # token troppo corto, cartella vuota
    (content / "zones").mkdir()
    assert _bash(script, body, _game_env(tmp_path)).returncode == 0
    assert load_pachimud_config(out).extra_definition_paths == [str(content)]


def test_il_template_dell_editor_e_yaml_valido(tmp_path: Path) -> None:
    out = tmp_path / "pachimudeditor.yaml"
    script = ROOT / "docker" / "editor-entrypoint.sh"
    template = ROOT / "docker" / "editor.yaml.template"
    body = f"set_defaults; build_live_block; build_database_url; render_config {template} {out}"
    env = {"PGPASSWORD": "p@ss/w", "SERVER_NAME": "Mio Mud", "LIVECTL_TOKEN": TOKEN}
    assert _bash(script, body, env).returncode == 0
    data = yaml.safe_load(out.read_text(encoding="utf-8"))
    world = data["webeditor_worlds"][0]
    assert world["kind"] == "pachimud" and world["name"] == "Mio Mud"
    assert world["params"]["live"] == {"socket": "/run/pachimud/pachimud.sock", "token_env": "LIVECTL_TOKEN", "timeout_ms": 3000}
    # l'adapter non espande `${VAR}`: l'URL e' scritto per intero (password codificata) e il file e' 0600
    assert world["params"]["database_url"] == "postgresql+asyncpg://pachimud:p%40ss%2Fw@postgres:5432/pachimud"
    assert out.stat().st_mode & 0o077 == 0 and TOKEN not in out.read_text(encoding="utf-8")
    out.chmod(0o644)  # un file gia' esistente (creato da `pachimudeditor init`) torna 0600
    assert _bash(script, body, env).returncode == 0 and out.stat().st_mode & 0o077 == 0
    assert _bash(script, body, {"PGPASSWORD": "pw"}).returncode == 0  # senza token: nessun blocco `live`
    assert "live" not in yaml.safe_load(out.read_text(encoding="utf-8"))["webeditor_worlds"][0]["params"]


def test_senza_password_l_entrypoint_si_ferma() -> None:
    result = subprocess.run(
        ["bash", str(ROOT / "docker" / "entrypoint.sh")], capture_output=True, text=True, check=False,
        env={"PATH": os.environ["PATH"]},
    )
    assert result.returncode != 0 and "PGPASSWORD" in result.stderr


def test_il_gioco_nel_container_puo_scrivere_app_log() -> None:
    """`app.log` e' scritto nella cartella corrente: il WORKDIR dell'immagine deve essere dell'utente e il file un link a /dev/null."""
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "ln -s /dev/null /var/log/pachimud/app.log" in dockerfile and "WORKDIR /var/log/pachimud" in dockerfile


def test_l_editor_locale_copia_solo_il_necessario_e_installa_wheel() -> None:
    """Con `EDITOR_SOURCE=local` il contesto e' la cartella di lavoro dell'editor: niente `COPY . /src` (.venv, .env, database, centinaia
    di MB nel layer), via il blocco LOCAL-DEV del pyproject e wheel invece di un'installazione editabile (un .pth verso /src, che
    nell'immagine finale non c'e')."""
    dockerfile = (ROOT / "docker" / "editor.Dockerfile").read_text(encoding="utf-8")
    assert not re.search(r"COPY --from=editor_src \. ", dockerfile)
    assert "LOCAL-DEV" in dockerfile and "uv build --wheel" in dockerfile
    # i pattern con `[x]` restano validi col contesto vuoto di EDITOR_SOURCE=pypi
    assert all("[" in line for line in dockerfile.splitlines() if line.startswith("COPY --from=editor_src"))
