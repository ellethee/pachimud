# Sistemi opzionali (`pachimud.extras.*`)

Questa pagina dice come e' fatto un sistema opzionale. Per sapere quali ci sono e come si accendono: [Catalogo delle estensioni](catalogo-estensioni.md).

Decisione: il nucleo non conosce i sistemi "di contorno" (mercenari, clan, mercato, taglie, sfide, rune, invasioni, negromante, wild...).
Ognuno e' un'**estensione** dentro `src/pachimud/extras/<sistema>/`, caricata da `pachimud.yaml`:

```yaml
extensions: [pachimud.extras.mercenary]      # tolta da qui, il gioco non ha il sistema
```

Nel nucleo restano quest e trasporti. Il pilota e' `mercenary` (F11.8); il lotto 1 ha portato `bounty` (taglie), `challenge` (sfide), `runes` (rune) e `necromancer` (anime) e `psionic` (la classe Psionico e i suoi poteri); il lotto 2 `invasion`, `wild`, `market` e `clan`; poi `maze` (labirinti a runtime), `favor` (divinita' e favore) `joust` (giostre di clan) `clanwar` (guerre di clan), `casino` (casa da gioco), `gather` (materie prime), `expedition` (spedizioni di clan) e `dragonlore` (consapevolezza del drago); questo file e' lo schema da ripetere. Le estensioni usano solo `pachimud.api`
(vedi `docs/estendere.md`); il nucleo non importa mai `pachimud.extras`.

## Struttura di un'estensione

```
src/pachimud/extras/<sistema>/
  __init__.py        definitions_path = <cartella definitions>; register() che importa i moduli e chiama setup()
  setup.py           gli agganci al nucleo: mob_field(...), on_event(...), registrazioni non fatte da decoratori
  service.py ...     le regole (ex src/pachimud/<sistema>/)
  commands.py        i comandi (GROUP = "<sistema>", `@command` da pachimud.api; alias, posizione e attesa in `definitions/commands/<sistema>.yaml`)
  specs.py           le spec_proc (`@mob_special`...)
  schema.py          i modelli Pydantic dei campi YAML
  definitions/       locales/<lingua>/<sistema>.yaml e commands/<sistema>/<sistema>.yaml, gruppo `groups.<sistema>`, classi/skill/tabelle
tests/test_extra_<sistema>.py   fixture `extension` (sotto) + un test "spenta"
```

## Cosa si sposta, passo per passo

1. **Codice**: `src/pachimud/<sistema>/` e `command/<sistema>.py` in `extras/<sistema>/` (la storia resta con `git mv`/rename). Gli import dal nucleo si
   sostituiscono con `pachimud.api` o, se serve un helper davvero comune (esempio: `character/category.py`, la categoria dalla media dei livelli,
   usata da mercenari e invasioni), l'helper **resta nel nucleo**.
2. **Comandi**: `@command` da `pachimud.api`; alias italiano, posizione minima e attesa stanno nel YAML dell'estensione, `definitions/commands/<sistema>.yaml` (`hire: {aliases: [assoldo], min_position: STANDING}`: `docs/contenuti.md`);
   `GROUP`/`GROUP_DESCRIPTION` nel modulo come prima. Spenta, i comandi non esistono (comando sconosciuto), nessun errore.
3. **Tick**: niente codice in `server/tick.py`. L'estensione si iscrive con `on_event("hour", funzione)` (eventi `hour`, `week`, `month`, stagioni:
   `weather/events.py`); `subscribe` e' idempotente per modulo+nome, quindi la ricarica a caldo non raddoppia. Altri eventi (`weather/events.py`, `emit(evento, *args)`):
   `startup(server)` all'avvio, `second(server)` ogni secondo (`Ticker.second`), e di gioco `kill(killer, victim)` dopo l'uccisione di un mob, `death(victim, killer)`
   prima della morte di una creatura, `login(character)` all'ingresso in gioco. `registries.snapshot/restore/unregister_module` conoscono anche gli ascoltatori.
4. **Campi YAML dei mob** (e in futuro di oggetti/stanze): `mob_field("nome", ModelloPydantic)` in `setup.py`. Il valore validato finisce in `Mob.ext["nome"]`;
   lo stato a runtime dell'estensione sta nella stessa mappa (`Mob.ext["<sistema>_<stato>"]`), mai in campi nuovi di `Mob`. Il nucleo non ha piu' il
   campo nel modello: `LoaderMob` accetta campi extra (`extra="allow"`) e li valida solo se registrati. Per gli **oggetti** c'e' `object_field("nome", Modello)` (`object/schema/extra_fields.py`): il campo YAML dell'oggetto finisce in `proto.ext["nome"]` (il prototipo e' `Object.proto`; un
   `model_validator(mode="before")` lo toglie dal dizionario, quindi i refusi restano errori); per le **stanze** c'e' `Room.ext` (la wild: `ext["wild"] = (blocco, x, y)`); le zone non ne hanno bisogno.
5. **Spec_proc**: `@mob_special` da `pachimud.api` in `specs.py`. Il catalogo delle spec (`tables/specs.yaml`) tiene il nome come "riservato"
   (inerte) finche' l'estensione non lo registra; `IMPLEMENTED_NAMES` e le descrizioni del sistema escono dal nucleo.
6. **Locale**: i file `locales/<lingua>/<sistema>.yaml`, `commands/<sistema>/<sistema>.yaml` e `groups.<sistema>` (in `messages.yaml`) si spostano in
   `extras/<sistema>/definitions/` (stessa struttura; `definitions_path` li aggiunge agli strati). `locale check` li vede quando l'estensione e'
   in `extensions:` della configurazione. `tests/test_i18n.py::test_keys_used_in_code_exist` salta `extras/`.
7. **Validate / json-schema**: `validate` carica le estensioni (`extension-load` se non si importano); i campi `mob_field` sono "chiavi note"
   (`content/keycheck.py`); spenta, `mercenary:` e' una `unknown-key` ("chiave sconosciuta... viene ignorata") con file e riga, senza crash.
   `pachimud json-schema` scrive il nucleo; con `--cfg-path pachimud.yaml` aggiunge i campi delle estensioni attive (`mobs.json`).
8. **Contenuti del mondo che usano il sistema**: non stanno in `definitions/` (il mondo serve solo per i test); si aggiungono in uno strato proprio quando servono,
   perche' lo strato dell'estensione precede quello di `definition_path` e quindi non puo' fare `extends_zone` su una zona del mondo. Spenta
   quindi un test che li usa li crea da sé.
9. **Configurazione**: `extensions: [pachimud.extras.<sistema>]` in `pachimud.yaml.example` e in `docker/pachimud.yaml.template`.
10. **Test**: il file di test del sistema diventa `tests/test_extra_<sistema>.py`; la fixture accende l'estensione e a fine test ripristina i registri:

```python
@pytest.fixture
def extension() -> Iterator[None]:
    snap = registries.snapshot()
    for name in ("commands", "specs"):
        importlib.reload(importlib.import_module(f"pachimud.extras.<sistema>.{name}"))   # rifa' i decoratori
    <sistema>.register()
    yield
    registries.restore(snap)
```

   Il test "spenta" deve prima fare `registries.unregister_module("pachimud.extras.<sistema>")` (un altro test puo' aver acceso l'estensione:
   i registri sono globali) e verificare: nessun comando, spec non `implemented`, campo non registrato, evento `hour` senza errori.

## Classi, razze e magie di serie (`races`, `race_choices`, `skills`)

Una classe di un'estensione dichiara da sola chi la ammette e a che livello impara le magie di serie: `races: {<razza>|"*": <livello massimo>}`, `race_choices: {<razza>: [[...]]}`,
`skills: {<skill>: <livello>}` (`character/classes/overlay.py`, applicate ai dati grezzi prima della validazione; il valore scritto nella razza o nella skill vince; `validate`
avvisa di razze e skill sconosciute). Cosi' il Necromante (`extras/necromancer`) non e' piu' nei 16 file di razza ne' nelle 21 skill di serie che lo citavano. Le magie solo sue
(`appraise_undead`, `appraise_infernals`, `bone_shield`, `cold_missile`, `foul_cloud`) sono nell'estensione; `animate_dead` e le altre condivise con maghi e chierici restano di serie.

## Database, modelli e migrazioni

- **Scelta di Luca (presa)**: le tabelle restano nella catena alembic unica e sono sempre create; i modelli si spostano nell'estensione sulla stessa `metadata`; mai `drop_table`, nessuna migrazione distruttiva.
- **Mercenari: nessuna tabella** (lo stato di un assoldo e' in `Mob.ext` e non sopravvive al riavvio, come prima): nessuna migrazione.
- **Sistemi con tabelle** (clan, market, bounty, challenge, runes, invasion/scalpi): le tabelle e le migrazioni **restano dove sono** (la catena
  alembic e' una sola e lineare; spostare o riscrivere le revisioni romperebbe i DB esistenti, e le tabelle vuote non costano). Regola proposta:
    - i modelli SQLAlchemy si spostano in `extras/<sistema>/models.py` ma sulla **stessa** `Base`/`metadata` (basta importarli in `register()`);
    - `alembic/env.py` importa i modelli di tutte le estensioni elencate in `extensions:` solo per l'autogenerate; le revisioni esistenti non cambiano;
    - nuove revisioni dell'estensione: stessa catena, `down_revision` lineare, create con l'estensione accesa; **mai** `drop_table` per
      "spegnere" un sistema: spento, i dati restano intatti e inutilizzati.
    - **Scelta per Luca**: tabelle sempre create (anche con l'estensione spenta, soluzione piu' semplice e sicura) oppure catena alembic per estensione
      (branch labels): piu' pulito ma richiede di migrare i DB esistenti. Il pilota non ha tabelle e non decide.
- Le colonne di tabelle del nucleo usate da un sistema (es. `ClanMember.mercenary`, che e' del clan e non dei mercenari) restano dove sono.

## Punti di aggancio generici del nucleo (`pachimud.hooks`, tutti in `pachimud.api`)

Quando un sistema tocca una regola del nucleo, il nucleo tiene la regola di base e offre un registro dove l'estensione aggiunge la sua (ogni registro e' un `Registry` di `common/registry.py`, che `registries.py` vede da solo: `docs/estendere.md`, «Dove finisce una registrazione»):

- `pvp_allowed(fn(ch, target) -> bool)`: ammette il PKILL tra due giocatori (il nucleo lo vieta, salvo in arena: `hooks.pvp_error`, messaggio `fight.pvp.no_pkill`);
- `death_rule(fn(victim, killer) -> bool)`: chiamata prima che un giocatore muoia, vero se non si applica la perdita di esperienza (`hooks.death_no_hole`; l'arena e' del nucleo);
- `game_settings(nome, Modello, definitions_path)`: i numeri di gioco dell'estensione (prezzi, limiti, durate). I valori di serie stanno in
  `definitions/tables/<nome>.yaml` dell'estensione, il modello Pydantic ne dichiara tipi e limiti; un mondo li cambia con un suo
  `definitions/tables/<nome>.yaml` che contiene solo le righe da cambiare (es. `fee: 2000` in `tables/dragonlore.yaml`). Esempio: `extras/dragonlore/balance.py`;
- una `spec:` che serve solo a **marcare** un mob o una stanza (l'altare, il fabbro) non vuole Python: `implemented: true` nel
  `definitions/tables/specs.yaml` dell'estensione. `@mob_special`/`@room_special` servono quando la spec fa qualcosa;
- `quit_blocker(fn(ch) -> chiave | None)`: impedisce `quit`/`rent`;
- `spell_blocker(fn(skill, caster, target) -> chiave | None)`: impedisce una magia, lanciata o partita da un oggetto (le giostre lo usano per le magie con `escape: true`);
- `prompt_token("z")(fn(ch))`: una lettera in piu' del prompt (spenta, resta com'e'); `vitals_field(fn(ch) -> dict)`: campi in piu' di `Char.Vitals` per il client italiano;
- helper `responsible(killer)` (chi risponde di un'uccisione: il giocatore o il padrone del seguace) e `vanish(mob)` (esce dal gioco senza cadavere), da `fight/responsible.py`;
- `async_command`, `requires_level` (comandi asincroni e per livello).

Stato dei personaggi: `character_state(nome, Modello)` (vedi la sezione **Stato per personaggio** qui sotto). Lo stato a runtime dei mob (`bounty_target`, `bounty_id`) sta in `Mob.ext`.

## Stato per personaggio (`character_state`, `Character.ext`, tabelle `ext_<nome>`)

Lo stato persistente di un'estensione vive in una **tabella propria**, una riga per personaggio, e non in colonne di `player_character`:

```python
# models.py: sulla stessa Base/metadata del nucleo
from sqlalchemy.orm import Mapped, mapped_column
from pachimud.api import CharacterExt           # chiave primaria `character_id`, FK -> player_character.id ON DELETE CASCADE
from pachimud.database.base import Base

class RunesState(CharacterExt, Base):
    __tablename__ = "ext_runes"                  # sempre `ext_<nome>`
    runes: Mapped[int] = mapped_column(default=0, nullable=False)   # ogni colonna ha un default

# __init__.py
def register() -> None:
    from pachimud.api import character_state
    character_state("runes", RunesState)         # ch.ext["runes"].runes
```

- **Uso**: `ch.ext["runes"]` e' un'istanza del modello (mai `None`): se il personaggio non ha ancora la riga nasce coi default. `ext_of(ch, "runes")` da' lo stato o `None`
  se `ch` non e' un personaggio (un mob ha un'altra `ext`). Un JSON si modifica sul posto (`ch.ext["market"].data["points"] += 1`).
- **Caricamento**: al login (`Character.load_from_db_and_create`) il nucleo fa **una query per tabella registrata** (chiave primaria, una sola sessione), solo per le estensioni accese.
- **Salvataggio**: `save_if_dirty` confronta i valori con quelli dell'ultimo caricamento/salvataggio e scrive (`merge`: insert o update) **solo gli stati cambiati**; se cambia solo lo stato
  di un'estensione la riga del personaggio non si riscrive. Uno stato uguale ai default non scrive nulla: **nessuna riga per chi non ha mai usato il sistema**.
- **Estensione spenta**: `character_state` non e' stata chiamata, `ch.ext` e' vuoto (`ch.ext["runes"]` e' un `KeyError`, ma nessun codice del nucleo lo chiede), la tabella esiste vuota o coi dati dormienti.
  Il nucleo non importa `pachimud.extras` (lo verifica `tests/test_core_extras_boundary.py`): ogni estensione dichiara il proprio modulo dei modelli con `model_module(...)` nel suo `register()`/`setup()`
  (come il clan), e `database/registry.py` lo usa. Le regole del database:
    - `db init` crea le tabelle del nucleo e quelle delle estensioni accese in `extensions` del cfg (con un'estensione spenta la sua `ext_*` non nasce).
    - `db upgrade` esegue la catena alembic (`a1c5e7b3d902`/`b7d2f4a8c613` creano e popolano le sei tabelle con DDL esplicito, non si modificano) e poi crea le tabelle mancanti delle estensioni accese (terze o accese dopo).
    - `db copy` copia le tabelle del nucleo e delle estensioni accese; rifiuta con errore chiaro una sorgente con dati in una tabella che nessun modello caricato conosce (le tabelle vuote si ignorano).
    - alembic `env.py` usa `load_models()` e non importa `extras`: l'autogenerate vede solo le estensioni caricate.
- **Cancellazione**: la FK ha `ON DELETE CASCADE` (SQLite ha `foreign_keys=ON`): cancellare il personaggio toglie le righe. `db copy` le copia con tutte le tabelle della `metadata`.
- **Ricarica a caldo / test**: `registries.unregister_module` toglie lo stato e la tabella da `Base.metadata`, cosi' ricaricare il modulo dei modelli non da' "table already defined".
- **Estensioni di terzi**: le loro tabelle non sono nella catena alembic; `pachimud db init|upgrade|copy` caricano le `extensions` del `pachimud.yaml` e `db upgrade` crea le tabelle `ext_*` che mancano
  (`create_all` con controllo: non modifica tabelle gia' esistenti, un cambio di colonne richiede una migrazione dell'autore). Esempio: `examples/pacco_esempio` (`models.py`, `register()`, comando `fischia`).
- **Costo**: al massimo **una riga in piu' per personaggio e per sistema usato** (non una per ogni sistema acceso) e una `SELECT` per tabella a ogni login; al salvataggio periodico una transazione
  in piu' solo per chi ha cambiato lo stato. Il salvataggio a blocchi (`performance.save_concurrency`) resta com'e': ogni personaggio salva la propria riga e le proprie tabelle dentro lo stesso
  `save_if_dirty`, con lo stesso tetto di tempo (`save_timeout`). Un personaggio con stato di 6 sistemi cambiati fa 2 sessioni (riga + stati), non 7.
- **Migrazioni**: `a1c5e7b3d902` crea le sei tabelle e vi copia i dati esistenti delle colonne (solo i valori non di default); `b7d2f4a8c613` toglie le colonne (il `downgrade` le ricrea e ricopia i dati).
  Con `db upgrade` le due girano di seguito; `db init` su un DB nuovo crea le tabelle dai modelli.

## GMCP

`@gmcp_package("Invasion.Info")` su `fn(player) -> dict` (`pachimud.api`): `server/gmcp/sync.py` lo invia solo a chi lo chiede e solo se cambia e `gmcp_package` registra anche la richiesta `<nome>.Get`. Esempi: `extras/invasion/setup.py`, `extras/wild/setup.py`.

## Ostacoli incontrati col pilota (mercenari), poi risolti per gli altri

- `Mob.mercenary`/`Mob.hired` e `LoaderMob.mercenary` erano nel modello del mob: risolto con `Mob.ext` + `mob_field`. Per i sistemi che aggiungono
  campi a oggetti o stanze (market, wild) c'e' lo stesso registro: `object_field` e `Room.ext` (punto 4).
- `server/tick.py` chiamava `mercenary.service.hour`: risolto con l'evento `hour`. Clan e invasioni usavano tick al secondo / manutenzione all'avvio
  (`clan_maintenance` in `run_server`, `invasion.service.tick`): ora sono gli eventi `startup` e `second`.
- `spec/stalls.py` conteneva la spec e `spec/catalog.py` la descrizione: spostate; la spec nel catalogo resta "riservata".
- `command/italian.py` conteneva gli alias: ora `definitions/commands/*.yaml` sia per i comandi delle estensioni (ognuna il suo) sia, per il nucleo, `definitions/commands/*.yaml` (F11.12).
- `invasion/service.py` importava `category` dai mercenari: l'helper e' passato al nucleo (`character/category.py`).
- Dipendenze incrociate: `clan` ha `clmercenario` (mercenari di clan, colonna `mercenary` della tabella clan: restano al clan), `bounty` cita i
  mercenari in un commento, `objectives` ha l'obiettivo `committente` (assolda un mercenario) che oggi non ha un controllo attivo: se lo
  avra', dovra' sentire l'estensione via un evento. `quest` e `transport` restano nel nucleo.
- Registri: `registries.snapshot/restore/unregister_module/isolated` conoscono `MOB_FIELDS`; un registro nuovo e' un `Registry("nome")` e si iscrive da se'.
- Test di integrazione che caricano un `pachimud.yaml` con l'estensione accesa lasciano i registri globali accesi: i test "spenta" li azzerano da soli.

## Cosa ha insegnato il lotto 1 (taglie, sfide, rune, anime)

- **Tabelle proprie** (`ext_bounty`, `ext_challenge`, `ext_runes`, `ext_necromancer`): lo stato per personaggio sta li' e non in colonne di `player_character` (vedi **Stato per personaggio**); spenta l'estensione i dati dormono.
- **Test**: una `fixture` autouse che fotografa i registri, ricarica `commands`/`specs`/`spells` e chiama `register()`. Non importare a livello di modulo i file che usano i decoratori
  (`commands.py`, `specs.py`, `spells.py`): registrerebbero gia' alla raccolta dei test e finirebbero nella fotografia (si vede con `test_i18n`, che trova comandi senza aiuto). Si importa
  solo `service.py`/`souls.py` (regole pure) e i comandi si chiamano da `COMMANDS[...]`, le spec da `spec.registry._REGISTRY`.
- **Spec_proc nell'estensione e mondo**: i cacciatori di taglie (`survival/mobs.yaml`, vnum 9601-9603) sono usciti dal mondo; chi accende `bounty` li scrive nel proprio strato
  (spec `cacciatore_di_taglie`, livelli diversi: se ne sceglie uno per livello vicino a quello del protetto).
- **Cosa resta nel nucleo e perche'**: `Object.is_runed`/`owner` e `owner_refuses` (stato dell'oggetto letto da equip e mob), il valore `souls` del cadavere, gli obiettivi (`bounties_cleared`,
  `duel_wins`...) del catalogo `objectives` (sparsi tra i sistemi: spenti, non maturano mai), il flag `PROTECTED`, `ARENA` e `NO_RUNES`.
- **Locale**: `locale check` senza estensioni accese segnala le chiavi che il codice di `extras/mercenary` usa ma il nucleo non ha (verificato, esisteva gia' dal pilota); con la configurazione di esempio e' pulito.
- **Cosa serviva al lotto 2 (clan, mercato, invasioni, wild)**, ora fatto (sezione seguente): `ext` + `*_field` per oggetti/stanze (market, wild), il registro dei pacchetti GMCP (`gmcp_package`),
  l'evento `startup` asincrono per `clan_maintenance`, `second` per le invasioni, `kill` per gli scalpi. Lo stato persistente dei personaggi e' `Character.ext` (vedi **Stato per personaggio**).

## Cosa ha insegnato il lotto 2 (invasioni, wild, mercato, clan)

Nuovi agganci generici (tutti in `pachimud.api`, registri comuni `Registry`, quindi fotografati/ripristinati/svuotati con l'estensione):

- `zone_file(prefisso, Modello, check, schema_name=, provides_rooms=)`: un tipo di file YAML in piu' nella cartella di una zona (`invasion*.yaml`, `wild*.yaml`). `validate` lo legge col modello,
  chiama `check(report, files, mobs, objects, rooms)` (se `provides_rooms`, **prima** dei controlli sulle stanze e con `rooms.virtual` dove registrare i vnum che il file crea), lo accetta
  nel controllo `file-not-loaded` e `pachimud json-schema` ne scrive lo schema (solo con l'estensione accesa: `--cfg-path pachimud.yaml`; i vecchi `invasions.json`/`wild.json` non sono piu' nel nucleo).
- `zone_loader`: `fn(zona, ZoneManager)` chiamata dopo la lettura delle stanze di una zona (la wild registra i suoi blocchi). `ZoneManager.rooms` e' un `LazyRooms` con `providers`
  (`fn(vnum) -> Room | None`): la wild vi mette `WildCells` (era `RoomDict` nel nucleo). `room_view`: righe in piu' nella descrizione della stanza (la mappa con la X).
- `gmcp_package(nome)`: vedi sopra. `aggression_spare(fn(mob, bersaglio) -> bool)`: un mob aggressivo risparmia un bersaglio (gli invasori e i novizi).
- `object_field` / `Room.ext`: vedi punto 4. `take_refusal(fn(ch, oggetto, contenitore) -> chiave | None)`: una ragione in piu' per cui `take` rifiuta (la materia prima del mercato); il testo
  sta nel locale dell'estensione sotto `commands.actions.take.player.<chiave>`.
- Eventi: `startup` e `enter(character)` si emettono con `emit_async` (`weather/events.py`): l'ascoltatore puo' essere una **coroutine** (DB all'avvio e all'ingresso in gioco: la
  manutenzione dei clan e la loro sincronizzazione), un errore e' loggato e non ferma l'avvio. `second` porta il calendario delle invasioni (`Ticker.invasions` non c'e' piu'); `kill` porta
  gli scalpi (`fight/combat.py` non cita piu' le invasioni). `transports` resta un pulse del nucleo (i trasporti sono nel nucleo).
- Helper esposti da `pachimud.api` per le estensioni: `find_item` (ora `common.helpers.target.find_item`), `find_character` (ex `command.wiz._find_char`), `group_mates` (ex `skill.effects._group_mates`).
  I gradi degli immortali non sono piu' costanti: stanno in `balance.levels` (`tables/balance.yaml`) e il livello di un comando di estensione si scrive come `min_level:` nel suo `commands/*.yaml`.

Cosa resta nel nucleo e perche':

- **Invasioni**: la sezione `invasions:` di `pachimud.yaml` (`InvasionsConfig`, letta anche con l'estensione spenta ma senza
  effetto), gli obiettivi `invasion_defences`/`scalps_taken`; il mob `fabbro` della zona di Ravnfjord resta nel mondo (la spec e' inerte senza l'estensione).
- **Wild**: la razza `wild_elf`, il flag `STAY_SECTOR`, il settore `ROAD`, il gruppo di comandi `wild` in `command/catalog.py`. Il blocco di prova e l'uscita nord di Ravnfjord escono dal mondo e stanno
  in `examples/wild/` (due zone, `RavnFjordWild` e `RavnFjordWildLink` che con `extends_zone` rimette l'uscita): chi accende `wild` le aggiunge come strato. `area lista`/`area info` sono un comando del nucleo
  (`command/area.py`); la wild vi risponde in wilderness con l'aggancio `area_info(fn(ch) -> righe | None)` (`pachimud.api`, registro `hooks.AREA_INFOS`), spenta `area info` dice solo la zona.
- **Segnaposto inerti**: il catalogo non contiene piu' le spec_proc e i flag che nessun codice legge (`docs/segnaposto-inerti.md`); i nomi riservati a un'estensione (`fabbro`, `cacciatore_di_taglie`...) restano e sono `inert` finche' l'estensione e' spenta.
- **Mercato**: i tipi `RAW_MATERIAL`/`PROCESSED_MATERIAL`/`CRAFTED`/`MERCHANT`, il flag `MARKET_STALLS`. Il campo `market:` degli oggetti non e' piu' nel modello:
  spento e' un campo sconosciuto (errore di caricamento e `unknown-key` in `validate`).
- **Clan**: i **modelli sono dell'estensione** (`extras/clan/models.py`: `clan`, `clan_member`, `clan_diary`, stessa `metadata`, stessi nomi e colonne: nessuna migrazione nuova, test dello schema `init` contro la catena alembic).
  Il nucleo non importa `pachimud.clan` (il pacchetto non esiste piu'): l'estensione dichiara il modulo con `model_module("pachimud.extras.clan.models")` (registro `hooks.MODEL_MODULES`, `database/registry.py`) e
  `db init|upgrade|copy` (che caricano le `extensions` del cfg prima di agire) e alembic lo vedono. La cancellazione del personaggio chiama i `character_deleter` registrati (il clan toglie la riga di `clan_member`:
  non c'e' FK, la chiave e' il nome). **Estensione spenta**: il gioco parte, le tabelle gia' esistenti restano intatte (la catena alembic le crea comunque); `db init` su un DB nuovo non le crea (`db upgrade` con l'estensione
  accesa le crea se mancano); `db copy` con una sorgente che ha **dati** in una tabella che nessun modello caricato conosce si **rifiuta** (errore con il nome della tabella: accendi l'estensione e riprova) invece di perdere dati in silenzio.
  Rischio noto: con il clan spento la cancellazione di un personaggio lascia la riga di `clan_member` (nessun hook caricato). Nel nucleo restano `Character.clan*` (stato a runtime, nessuna colonna in `player_character`),
  `CLAN_ONLY`/`clan_id` degli oggetti, il campo `clan` dei mob (`same_clan`) e la riga del Capoclan nel `chi`. Si sono spostati regole, servizi, comandi, alias e testi.
- Colonne di stato dei personaggi: non ce ne sono piu' (runes, souls, scalps, market, bounty, duel sono in tabelle `ext_*`); resta nel nucleo `personal_mounts` (le cavalcature sono del nucleo).
