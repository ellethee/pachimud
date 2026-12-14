import logging
from logging.handlers import RotatingFileHandler

LOGGING_CONFIG = {
    "version": 1,
    # Imposta a False per non disattivare i logger delle librerie esterne già attivi
    "disable_existing_loggers": False,
    "formatters": {"standard": {"format": "[%(asctime)s] %(levelname)s [%(name)s:%(lineno)s] %(message)s"}},
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "standard",
            "level": "INFO",
        },
        "file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": "app.log",
            "maxBytes": 10 * 1024 * 1024,
            "backupCount": 5,
            "encoding": "utf-8",
            "delay": True,  # aperto alla prima riga: `pachimud --version` non crea app.log e parte anche da una cartella in sola lettura
            "formatter": "standard",
            "level": "DEBUG",
        },
    },
    "root": {  # <--- Configura il Root Logger (vale per TUTTI i logger)
        "handlers": ["console", "file"],
        "level": "DEBUG",
    },
}


def apply_logging_config(options: dict) -> None:
    """Applica `logging:` di pachimud.yaml sopra `LOGGING_CONFIG`: `level` (anche minuscolo) diventa il livello del root logger e
    di tutti i suoi handler; `max_bytes` e `backup_count` (default 10 MB e 5 copie) regolano la rotazione del file di log e `file`
    ne cambia il percorso (default `app.log`).

    `logging.basicConfig` qui non serve: `LOGGING_CONFIG` ha gia' installato gli handler sul root,
    quindi basicConfig non farebbe nulla."""
    root = logging.getLogger()
    for handler in root.handlers:
        if isinstance(handler, RotatingFileHandler):
            if "max_bytes" in options:
                handler.maxBytes = int(options["max_bytes"])
            if "backup_count" in options:
                handler.backupCount = int(options["backup_count"])
            if (path := options.get("file")) and str(path) != handler.baseFilename:
                new = RotatingFileHandler(str(path), maxBytes=handler.maxBytes, backupCount=handler.backupCount, encoding="utf-8")
                new.setFormatter(handler.formatter)
                new.setLevel(handler.level)
                root.removeHandler(handler)
                handler.close()
                root.addHandler(new)
    level = options.get("level")
    if level is None:
        return
    root.setLevel(str(level).upper())
    for handler in root.handlers:
        handler.setLevel(str(level).upper())
