import os
import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.extensions import definitions_paths


class LivectlConfig(BaseModel):
    """Canale di controllo live (`livectl` v1), per l'editor. Il token sta in `LIVECTL_TOKEN`."""

    enabled: bool = False
    socket_path: str = ""  # percorso assoluto del socket Unix
    allow_write: bool = False  # abilita la classe `write` (zone.reset, zone.reload)
    audit_path: str = ""  # default: livectl.audit accanto al socket
    max_connections: int = 4
    hello_timeout: float = Field(default=5.0, gt=0)  # secondi per presentarsi con il token
    idle_timeout: float = Field(default=300.0, gt=0)  # secondi di silenzio dopo i quali una connessione autenticata si chiude
    rate_per_second: int = Field(default=20, ge=1)  # richieste al secondo per connessione
    min_token: int = Field(default=32, ge=1)  # lunghezza minima di `LIVECTL_TOKEN`: piu' corto, il canale non parte


class MobSavingThrowsConfig(BaseModel):
    """Tiri salvezza dei mob per classe. Di base i mob hanno solo il bonus degli oggetti (`saves_spell` usa la tabella
    di classe solo per i giocatori): qui e' un'estensione, spenta per impostazione predefinita."""

    enable: bool | list[str] = False
    """`True`: tutti i mob con `class_id`; elenco: solo i mob delle classi indicate; `False`: nessuno."""


class MobsConfig(BaseModel):
    """Comportamento dei mob che vivono nel mondo: vagano, tornano a casa, raccolgono
    oggetti, aiutano gli amici e cercano un'arma migliore. `alive: false` li spegne tutti con un solo interruttore (restano
    fermi dove li mette il reset; aggressivita' e odio non dipendono da qui)."""

    alive: bool = True
    """Interruttore generale: `False` spegne tutto quello che segue."""
    wander: bool = True
    """Un mob senza `SENTINEL` si muove da solo; con `STAY_ZONE` non esce dalla sua zona, mai in stanze
    `NO_MOB` o `DEATH`, mai attraverso porte chiuse."""
    home_return: bool = True
    """Un mob `SENTINEL` spostato torna alla stanza dove il reset l'ha messo."""
    scavenge: bool = True
    """Un mob `SCAVENGER` raccoglie gli oggetti a terra, non nelle stanze `PEACEFUL`."""
    assist: bool = True
    """Un mob aiuta chi e' dei suoi (stessa razza, gruppo) che combatte nella stessa stanza e un `GUARDIAN`
    difende il padrone."""
    better_weapon: bool = True
    """Un mob che combatte impugna l'arma migliore che ha o che trova."""
    hunting: Literal["off", "flag", "aggressive", "all"] = "flag"
    """Chi insegue un giocatore che gli fugge: `flag` solo i mob `HUNTING`, `aggressive` anche gli aggressivi, `all` tutti,
    `off` nessuno. `NOCHASE` e `WIMPY` non inseguono mai; si resta nella zona e non si aprono porte."""
    hunt_distance: int = Field(default=10, ge=1)
    """Passi al massimo di un inseguimento."""
    hunt_ticks: int = Field(default=2, ge=1)
    """Tick (`pulse_tick`) al massimo di un inseguimento."""
    afraid_levels: int = Field(default=5, ge=0)
    """Un mob `AFRAID` fugge dai giocatori che hanno almeno questi livelli piu' di lui."""
    sleep_empty_zones: bool = False
    """Estensione (risparmio di CPU): con `True` i mob delle zone senza giocatori non vagano e non raccolgono; restano fermi finche'
    arriva qualcuno. Con `False` (default) vivono sempre."""


class PerformanceConfig(BaseModel):
    """Tetti che evitano i giri lunghi del loop (un solo thread asyncio: ogni giro oltre ~50 ms e' lag per tutti)."""

    max_zone_resets_per_minute: int = Field(default=10, ge=0)
    """Zone resettate al massimo a ogni minuto (`pulse_zone`); le altre scadute aspettano il minuto dopo. 0 = nessun tetto."""
    save_concurrency: int = Field(default=8, ge=1)
    """Giocatori salvati in parallelo dal salvataggio periodico (che gira in un task a parte, non nel Ticker)."""
    save_timeout: float = Field(default=30.0, ge=0)
    """Secondi massimi per il salvataggio di un solo giocatore e per le query del database (`command_timeout` di asyncpg).
    0 = nessun limite."""
    shutdown_timeout: float = Field(default=20.0, ge=0)
    """Secondi massimi dell'arresto (SIGTERM/SIGINT): salvataggio di tutti i personaggi, stanze e chiusura delle connessioni; oltre,
    il processo esce lo stesso (con codice 1 e i nomi dei non salvati nel log). Tienilo sotto lo `stop_grace_period` di Docker
    (30 s in `compose.yaml`) o il `TimeoutStopSec` di systemd. 0 = nessun limite."""
    gmcp_slices: int = Field(default=4, ge=1)
    """Il giro periodico del GMCP (`Ticker.gmcp`) tocca 1/`gmcp_slices` dei giocatori a ogni pulse GMCP, a rotazione, invece che
    tutti nello stesso istante (4 = ogni giocatore ogni secondo, ma sfalsati)."""
    gc_freeze: bool = True
    """All'avvio, dopo aver caricato la prima zona, `gc.collect()` e `gc.freeze()`: tutto cio' che esiste (definizioni, prototipi,
    tabelle) esce dalle scansioni del garbage collector, che con ~500.000 oggetti tracciati fermava il loop fino a 60-70 ms (con
    il congelamento 7-16 ms). Gli oggetti congelati non si liberano piu' se finiscono in un ciclo di riferimenti (le definizioni
    non muoiono mai; un mob o un oggetto del mondo creato prima, uscito in un ciclo, resta in memoria: al massimo il mondo
    iniziale una volta). `false` lascia il garbage collector com'e'. Misure: `docs/prestazioni.md`."""


class TriggersConfig(BaseModel):
    """Trigger dei mob (`triggers:` nei YAML, `docs/trigger.md`): `enabled: false` li spegne tutti; i due limiti fermano i loop."""

    enabled: bool = True
    """Interruttore generale."""
    max_depth: int = Field(default=3, ge=1)
    """Quanti trigger possono scattare uno dentro l'altro (un mob che parla fa scattare un altro mob...)."""
    max_actions_per_pulse: int = Field(default=30, ge=1)
    """Azioni massime eseguite dai trigger tra un giro dei mob e il successivo; le altre vengono scartate."""
    max_spawned: int = Field(default=20, ge=1)
    """Esemplari massimi nel mondo di un mob o oggetto creato da `mpload`: oltre questo numero non ne crea altri (anti-loop)."""
    max_give_exp: int = Field(default=10_000_000, ge=1, le=2_147_483_647)
    """Punti esperienza massimi di un solo `mpgiveexp` (con `gmul` a ciascuno, con `gdiv` il totale prima di dividerlo): oltre si tagliano con un avviso
    nel log, e `validate` avvisa se un trigger scrive di piu'. 10 milioni ~ uno dei livelli piu' alti (il 50 ne chiede 70 milioni in tutto)."""
    max_give_money: int = Field(default=1_000_000, ge=1, le=2_147_483_647)
    """Monete massime di un solo `mpgivemoney`, come `max_give_exp`. Il tetto non supera l'intero a 32 bit delle colonne del database."""
    max_call_depth: int = Field(default=5, ge=1, le=20)
    """Quanti `mpcall` possono stare uno dentro l'altro (un programma che richiama se stesso si ferma qui, con un avviso nel log)."""
    max_delay_seconds: int = Field(default=60, ge=1, le=3600)
    """Attesa massima di un `mpdelay`; `validate` avvisa se un trigger scrive di piu'."""
    max_delayed: int = Field(default=10, ge=1)
    """Comandi in attesa (`mpdelay`) al massimo per ogni mob, oggetto o stanza: gli altri si scartano con un avviso nel log."""


class InvasionsConfig(BaseModel):
    """Le invasioni di zona (`invasion*.yaml`, `docs/invasioni.md`): il calendario del giorno reale."""

    enabled: bool = True
    """`false` spegne il calendario (restano i comandi)."""
    per_day: int = Field(default=4, ge=0, le=4)
    """Invasioni al giorno al massimo: ogni giorno ne cadono a caso da 1 a `per_day`, 0 non ne fa."""
    warning_minutes: int = Field(default=5, ge=1, le=30)
    """Minuti di preavviso (messaggio al mondo e `imminente` nel GMCP) prima dell'inizio."""
    repair_cost_percent: int = Field(default=100, ge=0)
    """Il mastro fabbro ripara un oggetto per questa percentuale del suo valore, in proporzione a quanto e' consumato (meno lo sconto del Carisma)."""
    eye_cost_per_level: int = Field(default=50, ge=0)
    """Monete d'oro per livello di chi chiede l'Occhio del Fabbro (meno lo sconto del Carisma)."""
    eye_ticks: int = Field(default=24, ge=1)
    """Durata dell'Occhio del Fabbro, in tick (ore-mud)."""
    reforge_cost_percent: int = Field(default=300, ge=0)
    """Il mastro fabbro riforgia un oggetto (livello 11 o piu', una volta sola) per questa percentuale del suo valore (meno lo sconto del Carisma)."""
    reforge_armor_bonus: int = Field(default=2, ge=0)
    """Punti di CA in piu' di un'armatura riforgiata."""
    reforge_weapon_bonus: int = Field(default=1, ge=0)
    """Facce in piu' al dado di un'arma riforgiata."""


class MountsConfig(BaseModel):
    """Cavalcature personali (`docs/cavalcature.md`)."""

    name_approval: bool = False
    """Il nome scelto con `cavalcatura nome` vale solo dopo che un immortale lo approva."""


class SecurityConfig(BaseModel):
    """Difese contro gli abusi (`server/security.py`): tentativi di login, connessioni, creazione di account e raffiche di
    comandi. Tutto in memoria. `enabled: false` spegne ogni controllo. L'indirizzo e' quello del socket: dietro un proxy o
    la rete di Docker tutti i client possono sembrare lo stesso IP (vedi docs/sicurezza.md)."""

    enabled: bool = True
    login_max_failures: int = Field(default=5, ge=1)
    """Password sbagliate da uno stesso IP, entro `login_window` secondi, che lo bloccano."""
    account_max_failures: int = Field(default=10, ge=1)
    """Password sbagliate per uno stesso account da uno stesso IP che bloccano quella coppia (un estraneo non chiude fuori il
    proprietario, vedi docs/sicurezza.md)."""
    login_window: int = Field(default=600, gt=0)
    """Finestra in secondi in cui si contano gli errori."""
    login_lockout: int = Field(default=300, gt=0)
    """Primo blocco in secondi; ogni blocco ripetuto raddoppia l'attesa."""
    login_lockout_max: int = Field(default=3600, gt=0)
    """Attesa massima in secondi."""
    max_connections_per_ip: int = Field(default=10, ge=0)
    """Connessioni contemporanee da uno stesso IP (0 = nessun limite)."""
    max_accounts_per_ip_hour: int = Field(default=5, ge=0)
    """Account creabili da uno stesso IP in un'ora (0 = nessun limite; `exempt_ips` non ha limite)."""
    commands_per_second: float = Field(default=10, ge=0)
    """Comandi al secondo di una connessione (0 = nessun limite); gli immortali non sono limitati."""
    command_burst: int = Field(default=30, ge=1)
    """Comandi in raffica ammessi prima che il limite scatti."""
    flood_disconnect: int = Field(default=100, ge=0)
    """Comandi scartati di fila oltre i quali si chiude la connessione (0 = mai)."""
    max_line_length: int = Field(default=1024, ge=64)
    """Caratteri massimi di una riga in ingresso: il resto viene ignorato."""
    max_tracked: int = Field(default=2000, ge=10)
    """Indirizzi (e coppie account+indirizzo) con errori di login tenuti in memoria: oltre si buttano prima le voci scadute, poi
    le piu' vecchie non bloccate (molti indirizzi IPv6 non fanno crescere la memoria senza limite). Vale anche per gli indirizzi con
    account creati di recente."""
    exempt_ips: list[str] = ["127.0.0.1", "::1"]
    """Indirizzi mai bloccati ne' limitati nelle connessioni (di serie: localhost)."""


class MsspConfig(BaseModel):
    """MSSP (MUD Server Status Protocol): i dati che i siti di elenco dei MUD chiedono al server. `NAME`, `PLAYERS`,
    `UPTIME`, `PORT` e `CODEBASE` si ricavano da soli; il resto sta qui."""

    enabled: bool = True
    hostname: str = ""
    """Nome di dominio pubblico (campo `HOSTNAME`)."""
    website: str = ""
    contact: str = ""
    """Email di contatto (campo `CONTACT`): e' pubblica, mettila solo se vuoi."""
    language: str = ""
    """Campo `LANGUAGE`, in inglese (`Italian`, `German`...); vuoto = quella di `default_language`, se e' una lingua di serie."""
    created: int = 0
    """Anno di apertura (campo `CREATED`); 0 = non indicarlo."""
    variables: dict[str, str | list[str]] = {}
    """Altri campi MSSP (`GENRE`, `FAMILY`, `GAMEPLAY`...) o sostituzioni di quelli calcolati."""


class ProtocolsConfig(BaseModel):
    """Protocolli telnet opzionali (GMCP e' sempre offerto)."""

    proxy_protocol_from: list[str] = []
    """Indirizzi dei proxy (HAProxy, nginx `stream` con `proxy_protocol on`) che anteporranno l'intestazione del protocollo PROXY v1/v2:
    da questi socket l'IP del giocatore e' quello dell'intestazione (limiti per IP, ban e log), e senza intestazione la connessione si
    chiude. Vuoto = spento. Mai un indirizzo raggiungibile da chiunque: chi lo usa puo' dichiarare l'IP che vuole."""

    mssp: MsspConfig = Field(default_factory=MsspConfig)
    mccp: bool = True
    """MCCP2: compressione dell'output per i client che la chiedono (disattivata dentro TLS)."""


class LlmConfig(BaseModel):
    """Dialogo degli NPC con un LLM locale (Ollama). Spento per impostazione predefinita."""

    enabled: bool = False
    api: Literal["ollama", "openai"] = "ollama"
    """`ollama`: `/api/chat` di Ollama; `openai`: `/v1/chat/completions`, come `llama-server` di llama.cpp o LM Studio."""
    url: str = "http://localhost:11434"
    model: str = "llama3.2"  # per llama-server non conta: serve il modello con cui e' stato avviato
    timeout: float = Field(default=20, gt=0)  # secondi di attesa della risposta
    max_concurrent: int = Field(default=2, ge=1)  # richieste insieme a Ollama
    history: int = Field(default=6, ge=0)  # scambi ricordati per coppia giocatore-NPC
    max_tokens: int = Field(default=120, gt=0)
    temperature: float = Field(default=0.7, ge=0)
    max_chars: int = Field(default=400, gt=0)  # lunghezza massima della risposta mostrata


class PachimudConfig(BaseModel):
    @field_validator("database_url")
    @classmethod
    def _expand_env(cls, value: str) -> str:
        """Espande `${VARIABILE}` dall'ambiente; una variabile mancante e' un errore (meglio che una password vuota)."""
        missing = [v for v in re.findall(r"\$\{(\w+)\}", value) if v not in os.environ]
        if missing:
            raise ValueError(f"variabili d'ambiente mancanti in database_url: {', '.join(missing)}")
        value = re.sub(r"\$\{(\w+)\}", lambda m: os.environ[m.group(1)], value)
        if "+asyncpg" in value:  # `sslmode` e' di libpq; asyncpg lo chiama `ssl` (stessi valori: disable, prefer, require...)
            value = re.sub(r"([?&])sslmode=", r"\1ssl=", value)
        return value

    @property
    def definition_roots(self) -> list[Path]:
        """Le cartelle di contenuti in ordine di applicazione: quella del pacchetto (default), quelle dichiarate dalle estensioni
        (`definitions_path`), `definition_path` e poi `extra_definition_paths`; una cartella ripetuta conta una volta."""

        roots: list[Path] = []
        for root in (PACKAGED_DEFINITIONS, *definitions_paths(self.extensions), Path(self.definition_path), *map(Path, self.extra_definition_paths)):
            if root.resolve() not in [r.resolve() for r in roots]:
                roots.append(root)
        return roots

    host: str = "0.0.0.0"
    """Indirizzo su cui il server ascolta (`0.0.0.0` = tutte le interfacce IPv4; `127.0.0.1` = solo questa macchina, per stare dietro a un proxy)."""
    port: int = 6000
    idle_timeout: int = Field(default=1800, ge=0)  # secondi senza input dopo i quali si chiude la connessione (0 = mai); telnetlib3 di suo usa 300
    linkdead_timeout: int = Field(default=900, ge=0)  # secondi che un personaggio resta nel mondo dopo la caduta della connessione (0 = esce subito)
    definition_path: str = "./definitions"
    extra_definition_paths: list[str] = []
    """Altre cartelle di contenuti, nello stesso formato di `definition_path`, applicate in ordine dopo di essa: un
    elemento con lo stesso id sostituisce quello gia' definito (o lo estende, con `extends`), uno nuovo si aggiunge."""
    extensions: list[str] = []
    """Moduli Python da importare all'avvio (oltre agli entry point `pachimud.extensions`): possono registrare comandi, handler e spec.
    Un elemento puo' essere `percorso:modulo` (il percorso entra in `sys.path`, niente `PYTHONPATH`). Se il modulo ha `definitions_path`
    i suoi contenuti YAML si aggiungono da soli alle cartelle di contenuti."""
    server_name: str = "PachiMud Demo"
    welcome_message: str = "Welcome to PachiMud!"
    default_language: str = "en"  # lingua dei messaggi per chi non ne ha scelta una; deve avere un catalogo in definitions/locales/
    database_url: str = "sqlite+aiosqlite:///pachimud.db"
    """URL del database (SQLite o PostgreSQL con `asyncpg`, es. `postgresql+asyncpg://utente:${PG_PASSWORD}@localhost/pachimud`).
    `${VARIABILE}` si espande dall'ambiente, cosi' le password non stanno nel file."""
    reports_dir: str = "reports"
    """Cartella dove `bug`, `idea` e `typo` accodano le segnalazioni dei giocatori (`<tipo>.txt`)."""
    start_room: int
    """La stanza in cui entrano i personaggi nuovi e in cui rinascono: deve esistere nel tuo mondo (`pachimud validate`). Non ha un valore di serie."""
    room_name_color: str = "C"
    room_description_color: str = "snow"
    pulse_ms: int = Field(default=250, gt=0)  # durata di un pulse (4 al secondo)
    pulse_tick: int = Field(
        default=240, gt=0
    )  # ogni quanti pulse rigenerare e consumare fame/sete (240 = 60 s)
    pulse_save: int = Field(
        default=1200, gt=0
    )  # ogni quanti pulse salvare i character (1200 = 5 min)

    secs_per_mud_hour: int = Field(default=75, gt=0)  # secondi reali per ora di gioco
    time_epoch: int = 650336715  # l'ora di gioco si calcola da qui (secondi unix)

    pvp: bool = False
    """Un giocatore puo' attaccare un altro giocatore (di default no)."""
    pulse_violence: int = Field(
        default=16, gt=0
    )  # ogni quanti pulse si combatte un round (16 = 4 s)
    pulse_mobile: int = Field(
        default=30, gt=0
    )  # ogni quanti pulse i mob agiscono (gli aggressivi attaccano)
    pulse_zone: int = Field(
        default=240, gt=0
    )  # ogni quanti pulse invecchiano le zone (240 = 60 s: `lifespan_minutes` e' in minuti)

    choose_attrs_priority: bool = False
    """Alla creazione il giocatore sceglie l'ordine dei punteggi; `False`: vale `attrs_priority` della classe,
    mostrato solo come informazione."""
    mob_saving_throws: MobSavingThrowsConfig = Field(default_factory=MobSavingThrowsConfig)
    mobs: MobsConfig = Field(default_factory=MobsConfig)
    performance: PerformanceConfig = Field(default_factory=PerformanceConfig)
    triggers: TriggersConfig = Field(default_factory=TriggersConfig)
    invasions: InvasionsConfig = Field(default_factory=InvasionsConfig)
    mounts: MountsConfig = Field(default_factory=MountsConfig)
    extension_settings: dict[str, dict[str, Any]] = Field(default_factory=dict)
    """Le impostazioni delle estensioni, per nome breve (`clanwar: {...}`): ognuna le legge e le valida con il proprio modello (`docs/estendere.md`)."""
    content_validate: dict[str, Any] = Field(default_factory=dict, alias="validate")
    """La sezione `validate:` (`ignore` e `style`): soglie e codici di `pachimud validate` e di livectl `content.validate`
    (descritta da `content/options.py::ValidateOptions`; qui e' un dizionario perche' `content` importa la configurazione)."""
    livectl: LivectlConfig = Field(default_factory=LivectlConfig)
    security: SecurityConfig = Field(default_factory=SecurityConfig)
    protocols: ProtocolsConfig = Field(default_factory=ProtocolsConfig)
    llm: LlmConfig = Field(default_factory=LlmConfig)

    exits_colors: dict[str, str] = Field(
        default_factory=lambda: {
            "north": "B",
            "south": "R",
            "east": "G",
            "west": "Y",
            "up": "C",
            "down": "M",
        },
        alias="exits_colors",
    )  # Colori per le direzioni delle uscite.
    logging: dict = Field(
        alias="logging", default_factory=dict
    )  # Configurazione del logging: `level`, `file`, `max_bytes` (rotazione, default 10 MB), `backup_count` (default 5), `metrics_interval`
    # (secondi fra due righe `Metriche:`, default 300, 0 = nessuna: docs/osservabilita.md).
