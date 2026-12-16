"""Difese del server contro abusi: tentativi di login, connessioni, creazione di account e raffiche di comandi.

Tutto in memoria (niente DB): i contatori scadono da soli e si azzerano al riavvio. Si configura con `security:` in
`pachimud.yaml`; `security.enabled: false` spegne ogni controllo. Gli indirizzi in `security.exempt_ips` (di serie solo
localhost) non vengono mai bloccati per i tentativi di login ne' per il numero di connessioni.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from logging import getLogger

from pachimud.config.schema.pachimud import SecurityConfig

log = getLogger(__name__)

_MAX_ENTRIES = 2000
"""Tetto di serie delle chiavi tenute (`security.max_tracked`) e degli indirizzi con account creati: oltre si buttano quelle
scadute, poi le piu' vecchie (un attaccante non deve poter riempire la memoria)."""


@dataclass
class _Entry:
    failures: list[float] = field(default_factory=list)
    strikes: int = 0
    locked_until: float = 0.0
    last: float = 0.0


class Throttle:
    """Blocco temporaneo dopo troppi errori per la stessa chiave (un IP, un account): `max_failures` errori in `window`
    secondi bloccano per `lockout` secondi; ogni blocco ripetuto raddoppia l'attesa fino a `lockout_max`."""

    def __init__(
        self, max_failures: int, window: float, lockout: float, lockout_max: float, clock: Callable[[], float] = time.monotonic,
        max_entries: int = _MAX_ENTRIES,
    ) -> None:
        self.max_failures, self.window, self.lockout, self.lockout_max = max_failures, window, lockout, lockout_max
        self.max_entries = max_entries
        self.clock = clock
        self.entries: dict[str, _Entry] = {}

    def locked(self, key: str) -> float:
        """Secondi che mancano alla fine del blocco di `key` (0 = libero)."""
        entry = self.entries.get(key)
        return max(0.0, entry.locked_until - self.clock()) if entry else 0.0

    def fail(self, key: str) -> float:
        """Registra un errore di `key`; ritorna i secondi di blocco se questo errore l'ha bloccata (0 altrimenti)."""
        now = self.clock()
        if key not in self.entries and len(self.entries) >= self.max_entries:
            self._purge(now)  # fa posto a quella nuova
        entry = self.entries.setdefault(key, _Entry())
        if now - entry.last > self.lockout_max * 2 and entry.locked_until <= now:
            entry.strikes = 0  # un blocco vecchio non pesa piu'
        entry.last = now
        entry.failures = [t for t in entry.failures if now - t <= self.window]
        entry.failures.append(now)
        if len(entry.failures) < self.max_failures:
            return 0.0
        seconds = min(self.lockout * 2**entry.strikes, self.lockout_max)
        entry.strikes += 1
        entry.failures.clear()
        entry.locked_until = now + seconds
        return seconds

    def clear(self, key: str) -> None:
        """Login riuscito: si ricomincia da zero."""
        self.entries.pop(key, None)

    def _purge(self, now: float) -> None:
        """Butta le voci scadute; se non basta, le piu' vecchie (prima quelle non bloccate) fino a lasciare posto a una voce nuova."""
        horizon = self.lockout_max * 2
        for key in [k for k, e in self.entries.items() if e.locked_until <= now and now - e.last > horizon]:
            del self.entries[key]
        excess = len(self.entries) - self.max_entries + 1
        if excess > 0:
            for key in sorted(self.entries, key=lambda k: (self.entries[k].locked_until > now, self.entries[k].last))[:excess]:
                del self.entries[key]


class RateBucket:
    """Secchio di gettoni per i comandi di una connessione: `rate` gettoni al secondo fino a `burst`. Un comando senza
    gettone viene scartato; `flood` scarti di fila (senza nessun comando accettato in mezzo) chiedono di chiudere."""

    def __init__(self, rate: float, burst: int, flood: int, clock: Callable[[], float] = time.monotonic) -> None:
        self.rate, self.burst, self.flood, self.clock = rate, burst, flood, clock
        self.tokens = float(burst)
        self.last = clock()
        self.dropped = 0
        """Scarti consecutivi."""

    def take(self) -> bool:
        """`True` se il comando passa, `False` se va scartato."""
        now = self.clock()
        self.tokens = min(float(self.burst), self.tokens + (now - self.last) * self.rate)
        self.last = now
        if self.tokens >= 1:
            self.tokens -= 1
            self.dropped = 0
            return True
        self.dropped += 1
        return False

    @property
    def should_disconnect(self) -> bool:
        """Troppi scarti di fila: il client sta inondando il server."""
        return self.flood > 0 and self.dropped >= self.flood


class Security:
    """Stato delle difese di un server (vedi `SecurityConfig`)."""

    def __init__(self, cfg: SecurityConfig, clock: Callable[[], float] = time.monotonic) -> None:
        self.cfg = cfg
        self.clock = clock
        args = (cfg.login_window, cfg.login_lockout, cfg.login_lockout_max, clock, cfg.max_tracked)
        self.by_ip = Throttle(cfg.login_max_failures, *args)
        self.by_account = Throttle(cfg.account_max_failures, *args)
        self.connections: dict[str, int] = {}
        self.created: dict[str, list[float]] = {}

    @staticmethod
    def _pair(ip: str, account: str) -> str:
        """Chiave del blocco per account: coppia account+IP, cosi' chi sbaglia da un IP non puo' bloccare l'account (immortali
        compresi) agli altri; chi prova molti account dallo stesso IP e' fermato da `by_ip`."""
        return f"{account.lower()}|{ip}"

    def exempt(self, ip: str) -> bool:
        """Gli indirizzi esentati non vengono bloccati (di serie solo localhost)."""
        return ip in self.cfg.exempt_ips

    @property
    def active(self) -> bool:
        """True se le difese sono accese nella configurazione (`enabled`)."""
        return self.cfg.enabled

    # --- connessioni -------------------------------------------------------------------------------------------

    def connect(self, ip: str) -> str | None:
        """Una nuova connessione da `ip`: `None` se accettata, altrimenti il motivo del rifiuto (`locked` o `crowded`)."""
        if self.active and not self.exempt(ip):
            if self.by_ip.locked(ip):
                log.warning("Connessione da %s rifiutata: troppi tentativi di login falliti.", ip)
                return "locked"
            limit = self.cfg.max_connections_per_ip
            if limit and self.connections.get(ip, 0) >= limit:
                log.warning("Connessione da %s rifiutata: gia' %s connessioni.", ip, limit)
                return "crowded"
        self.connections[ip] = self.connections.get(ip, 0) + 1
        return None

    def disconnect(self, ip: str) -> None:
        """La connessione da `ip` e' finita."""
        left = self.connections.get(ip, 0) - 1
        if left > 0:
            self.connections[ip] = left
        else:
            self.connections.pop(ip, None)

    # --- login ---------------------------------------------------------------------------------------------------

    def locked(self, ip: str, account: str | None = None) -> float:
        """Secondi di attesa per `ip` (e, se dato, per l'account): 0 = si puo' provare."""
        if not self.active:
            return 0.0
        seconds = 0.0 if self.exempt(ip) else self.by_ip.locked(ip)
        if account:
            seconds = max(seconds, self.by_account.locked(self._pair(ip, account)))
        return seconds

    def login_failed(self, ip: str, account: str) -> float:
        """Password sbagliata per `account` da `ip`; ritorna i secondi di blocco scattati ora (0 = nessuno). Mai la password nel log."""
        if not self.active:
            return 0.0
        seconds = 0.0
        if not self.exempt(ip):
            seconds = self.by_ip.fail(ip)
        seconds = max(seconds, self.by_account.fail(self._pair(ip, account)))
        if seconds:
            log.warning("Troppi tentativi di login falliti da %s (account %r): blocco di %.0f secondi.", ip, account, seconds)
        return seconds

    def login_ok(self, ip: str, account: str) -> None:
        """Login riuscito: si azzerano gli errori dell'account da `ip`. Quelli dell'IP no, o chi ha un account suo si azzererebbe il
        blocco fra un tentativo e l'altro su account altrui: scadono da soli dopo `login_window`."""
        self.by_account.clear(self._pair(ip, account))

    # --- creazione di account --------------------------------------------------------------------------------------

    def can_create_account(self, ip: str) -> bool:
        """`ip` non ha ancora creato troppi account nell'ultima ora."""
        limit = self.cfg.max_accounts_per_ip_hour
        if not self.active or not limit or self.exempt(ip):
            return True
        now = self.clock()
        recent = [t for t in self.created.get(ip, []) if now - t < 3600]
        self.created[ip] = recent
        if len(recent) >= limit:
            log.warning("Creazione di account da %s rifiutata: gia' %s nell'ultima ora.", ip, limit)
            return False
        return True

    def account_created(self, ip: str) -> None:
        """Registra un account creato da `ip`."""
        if self.active and not self.exempt(ip):
            self.created.setdefault(ip, []).append(self.clock())
            if len(self.created) > _MAX_ENTRIES:  # buttiamo gli indirizzi senza creazioni recenti
                now = self.clock()
                self.created = {k: v for k, v in self.created.items() if any(now - t < 3600 for t in v)}

    # --- comandi ---------------------------------------------------------------------------------------------------

    def new_bucket(self) -> RateBucket | None:
        """Il secchio dei comandi di una nuova connessione (`None` se il limite e' spento)."""
        if not self.active or not self.cfg.commands_per_second:
            return None
        return RateBucket(self.cfg.commands_per_second, self.cfg.command_burst, self.cfg.flood_disconnect, self.clock)


def client_ip(writer: object) -> str:
    """Indirizzo del client dal socket (mai da header o da quello che dice il client: telnet non ne ha)."""
    peer = getattr(writer, "get_extra_info", lambda *_: None)("peername")
    return str(peer[0]) if peer else "?"


def minutes_left(seconds: float) -> int:
    """Minuti da mostrare al giocatore (almeno 1)."""
    return max(1, round(seconds / 60))
