# Creare e controllare i contenuti

I contenuti di PachiMud (classi, razze, magie e abilità, tabelle, zone, testi e cataloghi di traduzione) sono file YAML. Due comandi
aiutano a scriverli e a controllarli senza avviare il server:

- `uv run pachimud validate`: carica **tutti** i contenuti come li carica il server e riporta tutti i problemi, con file e riga.
- `uv run pachimud new <tipo> <id|vnum>`: crea i file modello di un contenuto nel posto giusto.

## Strati di contenuti

Le cartelle di contenuti si applicano in quest'ordine, e l'ultima vince:

1. quella del nucleo (`src/pachimud/definitions`, sempre presente);
2. quelle delle estensioni di `extensions` (`definitions_path`, nell'ordine in cui sono elencate);
3. `definition_path` di `pachimud.yaml` (di default `./definitions`);
4. ogni cartella di `extra_definition_paths`, nell'ordine indicato.

### Il nucleo e i contenuti di serie

Il nucleo porta il motore, i comandi, i cataloghi di meccanica (flag, equipaggiamento, attacchi...), i testi di sistema, le razze degli
animali e dei mostri (`mob_only: true`) e un **seme minimo** per avviarsi: la classe `warrior` e la razza `human` (solo guerrieri). Il resto sta in
due pacchetti che si accendono come un'estensione:

- `pachimud.packs.base` (`src/pachimud/packs/base/definitions/`): il **minimo da giocare**. Le razze `human`, `elf`, `dwarf` e `halfling`, le classi
  `warrior` (quella del nucleo), `cleric`, `mage` e `thief`, 50 skill e magie essenziali (le abilita' di combattimento e del ladro, le magie di
  attacco, di difesa e di cura piu' usate, `word of recall`...) e i comandi `bash` e `kick`. Niente social, niente zone di prototipi.
- `pachimud.packs.classic` (`src/pachimud/packs/classic/`): **comprende `base`** e vi aggiunge le altre 6 **classi**, le altre 12 **razze giocabili**, i
  **social**, le altre 184 **skill e magie di serie**, le zone di soli prototipi `summons` e `survival` e i dati che le nominano.

```yaml
extensions: [pachimud.packs.classic]    # tutto: pachimud.yaml.example e `pachimud new world` lo scrivono gia'
# extensions: [pachimud.packs.base]     # solo il minimo (si possono elencare tutti e due: `base` si carica una volta)
```

Senza nessuno dei due, il server parte con il solo guerriero umano, nessuna skill e nessun social (serve comunque un mondo: `pachimud new world`): per
scegliere tu cosa c'e', spegni il pacchetto e scrivi classi, razze e skill in `definition_path`; `warrior` e `human` si sostituiscono o si
estendono come ogni altro elemento. Il nucleo non nomina nessuna skill ne' altre classi (`validate` sul nucleo da solo non da' ne'
errori ne' avvisi): le altre classi e razze, i `skill_apply` e gli `anti_classes` degli oggetti, i `blessing_steps` di
`balance.yaml`, le forme di `polymorph self` e i comandi `type: skill` (`kick`, `bash`, `berserk`, `springleap`) stanno nel pacchetto e
fondono i campi sopra a quelli del nucleo (`extends`, tabelle).

Ogni cartella ha la stessa struttura:

| Cartella | Cosa contiene | Chiave |
|---|---|---|
| `races/*.yaml` | razze (`disabled: true` toglie quella gia' definita) | `race_id` |
| `classes/*.yaml` | classi (`disabled: true` toglie quella gia' definita); capacita' (`abilities:`) e regole della classe (`attacks`, `faith`, `poses`, `outdoors_only`... in `docs/estendere.md`) | `class_id` |
| `skills/*.yaml` | incantesimi e abilita' (`messages:` per lingua) | `skill_id` |
| `skills/<id>.<lingua>.yaml` | sole traduzioni di una skill | — |
| `tables/*.yaml` | punteggi, liquidi, social (`socials.<lingua>.yaml`), forme di `polymorph self`, pose; i cataloghi del nucleo: flag, obiettivi, spec_proc, equipaggiamento, tipi d'attacco (sezione «Cataloghi del nucleo») | — |
| `texts/<nome>.<lingua>.txt` | testi lunghi (`info`, `news`, `credits`, `wizlist`) | — |
| `commands/*.yaml` | alias e metadati dei comandi, e comandi dichiarati senza Python (sezione «Comandi») | nome del comando |
| `locales/<lingua>/**/*.yaml` | cataloghi dei messaggi di sistema (la cartella e' il prefisso delle chiavi, poi le chiavi del file: `commands/market/market.yaml` con `usage:` al primo livello da' `commands.market.usage`, con `usage:` sotto `market:` da' `commands.market.market.usage`) | — |
| `zones/<zona>/` | una zona: `zone.yaml`, `rooms*.yaml`, `mobs*.yaml`, `objects*.yaml`, `resets*.yaml` | `vnum` |

Un elemento con lo stesso id (o, per le zone, lo stesso vnum) di uno gia' definito lo **sostituisce**; con `extends: <id>` (zone:
`extends_zone: <vnum>`) si **fonde** sopra quello esistente invece di sostituirlo. I file che non rispettano i nomi qui sopra non si
leggono (`validate` li segnala come `file-not-loaded`).

**Reset** (`resets*.yaml`): ogni voce di `mobs` e `objects` carica una copia, entro `max_existing` (nel mondo), `room_limit` (nella stanza) e `repop_percent`.
`count: N` equivale a ripetere la voce N volte (ogni copia rispetta gli stessi tetti): `{obj_vnum: 400010, count: 10, room_vnum: 400000, room_limit: 10}`
mette dieci oggetti uguali in una stanza. Vale anche per le voci di `inventory` e `contains`. `reset-max-low` conta le copie di `count`.

### Vnum riservati

Alcuni vnum sono usati dal codice e dalle magie e hanno i prototipi nelle zone del pacchetto classic, che non vanno riutilizzate (quali mob evocano
`conjure elemental`, `golem` e `animate dead`, e con quali pietre, lo dice `conjures:` nel YAML della magia):

- `summons` (zona 9999, solo prototipi): elementali 10-13, golem 38, servitori 40-43, zombie 100, `monsum` 16034, 9191 e 221-270,
  `animal summon` 9007-9026 (il 9012 non c'e'), `familiar` 3090-3094, le forme di `polymorph self` e le pietre degli
  elementali (5230, 5233, 5239, 5243);
- `survival` (zona 9998, solo prototipi): gli oggetti 13 e 21 (acqua e cibo trovati da `find water`, `find food`, `carve`: sono
  `creates:` nel YAML delle due abilita'), carta e penna
  di `write` (17005, 17006), le bacheche 3097-3099, l'impiegato postale 3008, il receptionist 3005 e pelli e armature di `tan` (14, 67-73).

Gli oggetti che crea il gioco (cadaveri, monete, resti, il fungo di `create food`, il portale, la posta...) **non** occupano vnum delle
zone: ne hanno di negativi e stanno in `tables/created_objects.yaml` (vedi «Cataloghi del nucleo»).

Un vnum definito in due posti non da' errore al gioco (vale l'ultimo): `validate` lo segnala come avviso (`vnum-duplicate`,
`zone-vnum-collision`).

### Magie con un handler e dei parametri

Alcuni handler servono un'intera famiglia di magie e leggono i loro parametri dal YAML: per aggiungerne una basta un file in `skills/`,
con i suoi `messages:` (si parte copiando la magia di serie).

```yaml
handler: appraise                # valuta un mob
appraise:
  kind: animal                   # oppure `races: [dragon, wyvern]`; `appraise: {}` = qualunque mostro

handler: growth                  # raddoppia i punti ferita di un mob
affects: [DRAGON_GROWTH]         # l'effetto messo sul bersaglio, uno solo
growth:
  races: [dragon]                # o `kind:`
  duration: 2 * level            # tick, formula su `level`; default 12
  checks: [kind, indoors, already, strong, pc]   # i rifiuti, in ordine; toglierne uno lo disattiva
  doubles_level: true            # default false

handler: dispel                  # scaccia un mob da questo piano
dispel:
  races: [undead, ghost]         # o `kind:`
  against: evil                  # o `good`
  max_exp: 50000                 # tetto all'esperienza; assente = nessuno
  resist_damage: 1               # danno a chi supera il tiro salvezza; default 0
```

Le categorie di `kind` sono quelle di `consider` (`animal`, `veggie`, `demon`, `reptile`, `undead`, `giant`, `people`, `other`).

### Cosa e' una razza

Le regole del gioco non guardano l'id di una razza: guardano questi campi di `races/<id>.yaml`, tutti facoltativi.

```yaml
race_id: grifone
kinds: [animal]         # animal, veggie, demon, reptile, undead, giant, people, other: per `consider` e per le magie su una categoria
rideable: true          # i suoi mob si cavalcano
dragon: false           # cavalcarla e' una prova di volonta' e ucciderla conta come uccidere un drago
always_evil: false      # allineamento fisso a -1000
hunt_multiplier: 1      # distanza a cui segue le tracce (elfo: 2)
aquatic: false          # i suoi mob non escono dall'acqua
web_immune: false       # `web` non le fa nulla
withers_in_sun: false   # `sunray` le fa il danno pieno, anche col tiro salvezza riuscito
```

### I numeri di un handler

Una magia con un `handler:` puo' dargli dei numeri (costi, dadi, soglie) in `params:`; l'handler li legge con `skill.param("chiave")` (se la chiave manca, `KeyError` col nome della magia: l'handler non ha valori di serie). Cosi' due magie che
cambiano solo per i numeri usano lo stesso codice (`absorb souls` e `absorb souls major` del negromante):

```yaml
handler: absorb_souls
params: {cost: 8, dice: 15, sides: 6}
```

### Cosa toglie `dispel magic`

Gli effetti delle magie con `dispellable:`. Una protezione nuova che deve potersi dissolvere lo dichiara:

```yaml
effects:
- type: affect
  name: RUNE_WARD
dispellable: true       # oppure `{always: true}` (senza tiro salvezza) e/o `{angers: true}` (il mob attacca chi la dissolve)
messages:
  dispelled:            # a chi la perde; se manca si usa `wear_off`
    it: La runa sulla tua pelle si spegne.
    en: The rune on your skin goes dark.
  dispelled.room:       # facoltativo: alla stanza
    it: La runa su {target} si spegne.
    en: The rune on {target} goes dark.
```

Se l'effetto lo mette un `handler`, il suo nome va anche in `affects:`.

### Traduzioni

- I testi che il giocatore legge vanno nei cataloghi `locales/<lingua>/` (italiano e inglese); `pachimud locale check` e `validate`
  controllano che ogni lingua abbia le stesse chiavi e gli stessi segnaposto.
- I testi di una skill stanno nella skill, per lingua: `messages: {chiave: {it: ..., en: ...}}`, e si usano come `skill:<id>.<chiave>`.
  Una lingua in piu' si puo' dare con un file `skills/<id>.<lingua>.yaml`.
- Stanze, mob e oggetti hanno i testi nella lingua del file: la traduzione dei contenuti del mondo sta nel database, non nei YAML.

## Comandi: alias, metadati e comandi senza Python

`commands/*.yaml` (in ogni strato, anche in quelli delle estensioni) dice **come si chiama e quando si usa** un comando, senza toccare il
Python, e puo' **dichiarare** comandi semplici. Ogni file ha una voce per comando; i campi non scritti restano quelli del decoratore `@command`
(che e' il valore di default per i comandi delle estensioni):

```yaml
commands:
  north: {aliases: [n, nord], min_position: STANDING}       # nomi propri, posizione minima
  kick:  {lang_aliases: {it: [calcio]}, shortcuts: [ki]}    # nomi per lingua e nomi brevi
  wake:  {aliases: [wakeup], min_level: 5, waits: true}
```

| Campo | Significato |
|---|---|
| `aliases` | altri nomi del comando, sempre registrati; sostituisce quelli del decoratore (`+aliases`: ne aggiunge, `-aliases`: ne toglie) |
| `lang_aliases` | `{lingua: [nomi]}`, i verbi italiani: attivi **sempre**, in qualunque lingua del giocatore, ma mai a spese dell'inglese: un nome gia' preso da un altro comando, o che sarebbe l'abbreviazione di un comando esistente (`do` per `down`), non si registra (`validate`: `command-alias-skipped`) |
| `shortcuts` | nomi brevi (`o`, `f`, `for`): valgono anche se sono l'abbreviazione di un comando; resta fuori solo un nome gia' preso per intero |
| `min_level` | livello minimo (`GetMaxLevel` in una qualsiasi classe) |
| `min_position` | posizione minima (`DEAD`..`MOUNTED`, nomi di `Position`); `null` la toglie |
| `waits` | non si usa finche' dura l'attesa dopo un'azione di combattimento |
| `internal` | non si elenca e non si raggiunge con le abbreviazioni |
| `description`, `group`, `group_description` | descrizione e gruppo mostrati da `help`/`comandi` (la chiave del catalogo `commands.<gruppo>.<nome>.help.*` resta quella di quando il comando e' nato) |

**Strati.** Le voci dello stesso comando si fondono nell'ordine degli strati (serie, estensioni, `definition_path`, `extra_definition_paths`)
e dei file (alfabetico): l'ultimo che scrive un campo vince, `+campo`/`-campo` si applicano sul valore di quel momento. Cosi' un'estensione
ridefinisce i metadati di un comando di serie con un proprio file (`rest: {+aliases: [pausa], min_position: SITTING}`) senza modificarlo, e togliendo
l'estensione tutto torna com'era. Gli `aliases=` nel decoratore di un comando di estensione restano validi (sono il default).
**Ordine.** Le abbreviazioni scelgono il primo comando registrato che combacia: i comandi di serie sono in Python nell'ordine dei moduli, gli alias di
lingua e i nomi brevi vengono dopo (nell'ordine delle voci: se due danno la stessa abbreviazione vince la prima), i comandi dichiarati dopo i comandi in
Python, a meno di `before: <comando>`.

**Comandi dichiarati** (`type:`): nessuna riga di Python. Campi comuni: `group` (obbligatorio), `description`, `before`, piu' i metadati sopra.

| `type` | Cosa fa | Campi |
|---|---|---|
| `toggle` | accende/spegne un flag e dice com'e' ora | `flag` (preferenza del personaggio in `ch.preferences`; con `scope: server` un attributo del server, come `nokill`), `messages: {"on": chiave, "off": chiave}`, `refuse_args` (se si scrive un argomento non fa nulla e mostra questa chiave) |
| `move` | un passo in una direzione | `direction`: `north south east west up down` |
| `position` | porta il personaggio in una posizione (sit, stand, rest, sleep) | `position`, `messages: {already, to_me, to_room}` (gia' li', a chi agisce, alla stanza) |
| `text` | mostra un testo lungo nella lingua di chi lo scrive | `text`: il file `texts/<text>.<lingua>.txt` (default: il nome del comando) |
| `skill` | esegue l'azione di una skill (`action:` di `skills/<id>.yaml`: bersaglio, controlli, tiro, esiti) | `skill`: l'id della skill (vocabolario delle azioni in `docs/estendere.md`; di serie `kick`, `bash`, `springleap` e `berserk`) |

I messaggi sono **chiavi dei cataloghi** (it ed en, `locales/<lingua>/`): `validate` controlla che esistano in ogni lingua (`command-message-missing`)
e che ci siano `commands.<gruppo>.<nome>.help.usage` e `.help.description` (`command-help-missing`, come `locale check`). In YAML 1.1 `on` e `off` senza
apici diventano booleani: nei `messages` si scrivono tra virgolette (`{"on": ..., "off": ...}`, il caricatore tollera comunque i booleani). Un comando con
logica propria (un bersaglio, un controllo speciale) resta in Python. Esempi di serie: `definitions/commands/` (`brief`, `nogossip`, `nokill`, le direzioni, `sit`, `news`...);
di un'estensione: `examples/pacco_esempio/definitions/commands/pacco.yaml`.

`pachimud validate` controlla: `command-unknown` (la voce nomina un comando che non esiste e non ha `type`), `command-declared-exists` (dichiara un comando
che esiste gia' in Python), `command-group-missing`, `command-alias-duplicate` (lo stesso alias su due comandi), `command-alias-shadows` (un alias proprio e' il
nome di un altro comando), `command-alias-invalid` (con spazi), `command-alias-case` (maiuscole), `command-alias-skipped` (un alias di lingua o un nome
breve non si registra), `command-text-missing`, `command-skill-missing` (un `type: skill` nomina una skill che non c'e' o non ha `action:`), i valori
non validi (`schema`: `min_position` sconosciuta, `min_level` fuori scala, campi mancanti di un `type`) e le chiavi sconosciute (`unknown-key`), tutti con
file e riga. Nelle skill con `action:` controlla anche formule e nomi (`action-invalid`) e i testi dei passi `message` e dei `say` (`action-message-missing`).
I JSON Schema sono `config/schema/json-schema/commands.json` e `skill.json` (`pachimud json-schema`).
`pachimud new command <nome> --type toggle|move|position|text` scrive la voce e i cataloghi da riempire (un `type: skill` si scrive a mano con la sua skill).

## `pachimud validate`

```
uv run pachimud validate [--cfg-path pachimud.yaml] [--json] [--strict] [--report]
```

Legge `definition_path`, `extra_definition_paths`, `extensions`, `default_language` e `start_room` dalla configurazione (senza il file valgono
i soli contenuti del pacchetto) e **non** avvia il server ne' tocca il database: la password di `database_url` non serve. Usa gli stessi
loader e modelli Pydantic del gioco, ma un file errato non ferma la lettura: ogni problema ha un livello, un codice, il file e la riga.
Esce con 1 se trova errori (con `--strict` anche avvisi), altrimenti 0. Con `--json` stampa `{ok, errors, warnings, issues[]}`. Con `--report` stampa in fondo un
riepilogo per zona (stanze, porte, passaggi segreti, mob per fascia di livello, oggetti).

| Errori | Significato |
|---|---|
| `yaml-syntax`, `schema`, `id-missing`, `extends-unknown`, `load-error` | file non leggibile, campi non validi, id mancante, `extends` verso un id che non c'e' |
| `table-invalid` | una tabella (`ability_scores`, `liquids`, `socials`, `polymorph`) non si legge; un catalogo di `tables/` non ha la forma `sezione: ...`, gli strati insieme non vanno, `damage_levels` non crescenti, `favoured` fuori da `locations` |
| `locale-load`, `locale-missing`, `locale-extra`, `locale-placeholder` | cataloghi: file rotto, chiave mancante o in piu' in una lingua, segnaposto diversi |
| `wild-duplicate`, `wild-range`, `wild-vnum-collision`, `wild-flag-unknown`, `wild-link-target-missing` | blocco di wild: numero usato due volte, celle fuori dai vnum della zona, una stanza con il vnum di una cella, flag di terreno inesistente, ingresso verso una stanza che non c'e' |
| `zone-extends-missing` | `extends_zone` verso una zona che non c'e' |
| `race-unknown`, `class-unknown`, `skill-unknown` | un mob, una razza o un oggetto nomina un id che non esiste (anche `faith.convert.to` di una classe) |
| `exit-target-missing`, `room-missing`, `mob-missing`, `object-missing`, `wear-slot-invalid` | uscite e reset verso vnum o slot inesistenti |
| `shop-object-missing`, `shop-room-missing` | un negozio vende un oggetto o sta in una stanza che non esiste |
| `handler-missing`, `breath-unknown`, `effect-unknown` | `handler` o `object_handler` non risolvibile, soffio non registrato, tipo di effetto sconosciuto |
| `summon-vnum-missing`, `required-vnum-missing` | un mob o un oggetto che una magia o il codice usano non esiste |
| `spec-unknown` | il campo `spec:` di un mob, oggetto o stanza nomina una procedura speciale che non esiste |
| `start-room-missing`, `extension-load`, `class-index-duplicate`, `memorize-refusal-unknown`, `class-poses-unknown` | `start_room` inesistente, estensione che non si importa, due classi con lo stesso `index`, `memorize_refusal` non valido, `poses` di una classe che non e' una colonna di `tables/poses.yaml` |
| `flag-alias-duplicate`, `flag-implies-unknown` | `tables/flags.yaml`: lo stesso alias su due flag dello stesso tipo (o il nome di un altro flag); `implies` verso un flag di stanza che non c'e' |
| `spec-requires-unknown` | `tables/specs.yaml`: un requisito `flag:X` o `type:X` che non esiste (`breath-unknown` per un soffio non registrato) |
| `equipment-flag-unknown`, `equipment-slot-missing`, `table-duplicate` | `tables/equipment.yaml`: un flag che il catalogo dei flag non ha, un flag di `keywords`/`chain` senza posizioni in `slots`, una voce ripetuta in una lista (anche `locations` di `attacks.yaml`) |

| Avvisi | Significato |
|---|---|
| `zone-vnum-collision`, `vnum-duplicate`, `zone-range-overlap`, `room-out-of-range` | vnum in comune fra strati, file o zone; stanza fuori dall'intervallo della sua zona |
| `zone-no-rooms`, `prototypes-only-rooms`, `file-not-loaded` | zona senza stanze, stanze in una zona di soli prototipi, file che il gioco non legge |
| `unknown-key` | chiave YAML che nessun modello conosce (refuso): e' ignorata, l'avviso suggerisce `forse volevi X`. Sempre lecite `extends`, `+campo`, `-campo`, `_...`, `x-...`; altre con `validate.known_keys` in `pachimud.yaml`. Le chiavi doppie nello stesso mapping sono un errore di sintassi |
| `translation-missing`, `translation-orphan`, `text-missing-language` | una skill senza testo in una lingua, traduzione per una skill o una chiave che non c'e', testo lungo mancante in una lingua |
| `catalog-missing`, `class-no-race`, `class-abbreviation-duplicate` | manca `race.<id>.name`/`description`, `class.<id>.name`/`description` o, per una classe con `faith.convert`, `fight.align.excommunicated.<id>` in una lingua (il giocatore vedrebbe la chiave), nessuna razza ammette la classe (`class_max_level`), due classi con la stessa sigla |
| `class-outdoors-unknown`, `class-to-hit-bands-missing` | `outdoors_only` di una classe con un'abilita' diversa da `sneak`/`hide`, `to_hit_bonus` di una classe senza fasce `to_hit_bonus.<id>` in `tables/progression.yaml` |
| `key-missing`, `door-exit-missing`, `summon-range-missing`, `polymorph-form-missing`, `class-not-defined`, `ability-unknown` | chiave o uscita citata ma non definita, vnum di un intervallo o di una forma senza mob, classe citata ma non definita, capacita' di classe che il motore non controlla |
| `flag-unknown` | un flag di stanza, mob o oggetto che non e' nel catalogo (con «intendevi X?»); vedi «Catalogo dei flag» |
| `affect-unknown` | una chiave di `affects` di un oggetto che il gioco non legge (con «intendevi X?»): valgono `stat_apply`, `skill_apply` e `other_apply` di `tables/equipment.yaml`, con o senza `APPLY_`, e `WEAPON_SPELL:<magia>`/`EAT_SPELL:<magia>` |
| `flag-description-missing`, `spec-description-missing` | una voce di `tables/flags.yaml` o `tables/specs.yaml` senza descrizione in una lingua dei cataloghi |
| `catalog-missing` (cataloghi di `tables/`) | un obiettivo senza `objectives.items.<id>.name`/`desc`, un tipo d'attacco, punto colpito o livello di danno senza i testi `fight.*` in una lingua; `class-unknown`/`skill-unknown` per `anti_classes`/`skill_apply` di `equipment.yaml` |
| `spec-field-missing`, `spec-inert` | una spec `alias` senza il campo che le serve; (solo con `--strict`) una spec riservata che il gioco non esegue ancora; vedi «Procedure speciali» |
| `flag-inert` | (solo con `--strict`) un flag valido che il gioco non legge ancora; una riga per file e flag, con quanti sono |
| `value-range` | valori fuori scala: livello del mob 1-70, allineamento -1000..1000, thac0 -20..30, CA -100..100, attacchi 1-20, dadi 1-200 per 1-1000 facce, peso 0-9999, `cost` e `rent` non negativi |
| `item-spell-not-allowed` | una pergamena, pozione, bacchetta o bastone con un incantesimo che non ammette quel tipo (`item_types` della skill; assente = nessun vincolo) |
| `shop-limit`, `shop-hours`, `shop-arbitrage`, `shop-keeper-room` | negozio con piu' di 5 merci o 5 tipi acquistati, orari fuori da 0..28 o con la chiusura prima dell'apertura, `profit_sell` > `profit_buy` (si guadagna comprando e rivendendo), negoziante caricato dai reset in stanze diverse da quella del negozio |
| `exit-one-way` | un'uscita verso una stanza della stessa zona che non ha nessuna uscita che torna indietro (le uscite verso altre zone non si controllano: sono spesso a senso unico di proposito) |
| `room-unreachable` | una stanza a cui non porta nessuna uscita: gli ingressi di una zona sono le stanze raggiunte da un'altra zona, `start_room` o, se non ce ne sono, la stanza col vnum piu' basso; portali e teleport non contano |
| `door-state-mismatch`, `door-no-keywords` | una porta che da un lato c'e' e dall'altro no, o con parole chiave che non hanno nulla in comune; una porta senza parole chiave (il motore la apre con qualunque parola: e' solo un consiglio) |
| `mob-never-loaded`, `object-never-loaded` | un mob o un oggetto di una zona che si carica ma che nessun reset, negozio, evocazione, forma o codice mette mai nel mondo (le zone di soli prototipi sono escluse) |
| `reset-max-low` | un mob o un oggetto messo da piu' reset del suo `max_existing` (tetto di copie nel mondo, `0` o assente = nessun tetto): gli ultimi non partono mai |
| `wild-link-no-return`, `wild-no-links` | un ingresso di wilderness verso una stanza che non ha un'uscita verso la cella; un blocco di wild senza ingressi (`docs/wild.md`) |
| `exit-target-out-of-zone` | (solo con `--strict`) uscita che porta in un'altra zona: informativa |
| `style-room-name`, `style-room-description`, `style-time-word` | titolo della stanza oltre 80 caratteri, con il punto finale o in minuscolo; descrizione fuori da 3-8 righe di 80 colonne; parole che legano la stanza a un'ora o al meteo (giorno, notte, pioggia, neve...) |
| `style-short`, `style-long`, `style-mob-keywords` | descrizione corta di mob e oggetti oltre 40 caratteri, con il punto o in maiuscolo (a meno di un nome proprio che sia anche una parola chiave); descrizione lunga oltre 80 caratteri, senza maiuscola iniziale, senza punto finale o senza nessuna parola chiave; nome proprio non per primo tra le parole chiave di un mob |

Sui contenuti di serie l'unico avviso e' `summon-range-missing` per il vnum 9012 (`animal summon` lo salta).

### Lo stile e le opzioni di `validate`

Le regole di stile (`style-*`) e i controlli di zona sono
**consigli di scrittura**, non bloccano nulla. Si leggono solo le zone che si caricano (le zone di soli prototipi, come `summons` e
`survival`, sono escluse dal lint). Soglie e codici da ignorare si impostano nella sezione `validate:` di `pachimud.yaml` (tutto facoltativo;
i default sono quelli mostrati):

```yaml
validate:
  ignore: [exit-one-way]        # codici da non riportare mai
  style:
    enabled: true               # false spegne tutto il lint di stile (style-*)
    room_name_max: 80           # titolo della stanza
    description_min_lines: 3    # righe della descrizione
    description_max_lines: 8
    description_width: 80       # colonne per riga
    short_max: 40               # descrizione corta di mob e oggetti
    long_max: 80                # descrizione lunga
    time_words: [giorno, notte, pioggia, neve]   # parole proibite nelle stanze (sostituisce l'elenco di serie, it e en)
```

La descrizione di una stanza conta le righe del testo (quelle piu' lunghe delle colonne contano come piu' righe) e rifiuta le parole in
`time_words`: una stanza e' «una fotografia immobile». Un nome proprio (Soker, il barbaro) puo' avere la descrizione corta in maiuscolo
purche' la prima parola sia anche una parola chiave, e il nome proprio va per primo tra le parole chiave (`Soker barbaro mezzogigante`).
Nel JSON di `content.validate` i nuovi codici hanno la stessa forma degli altri (`code`, `severity: warning`, `file`, `line`, `message`): all'editor basta
mostrarli, senza duplicare le regole.

La logica sta in `pachimud.content` (`validate_content(roots, ...)` ritorna un `Report` con `issues` e un `Index` di id e vnum): la
usano anche i test e puo' usarla l'editor al posto di duplicare i modelli.

## `pachimud new`

```
uv run pachimud new <tipo> [id|vnum] [--into DIR] [--zone ZONA] [--vnum N] [--bottom B --top T] [--name NOME] [--type TIPO] [--force] [--dry-run]
```

`--into` e' la cartella di contenuti in cui scrivere (di default `definition_path` della configurazione). Prima di scrivere `new` controlla
**tutti** gli strati e rifiuta un id o un vnum gia' usato; non sovrascrive file esistenti (`--force` rifa' i file di un contenuto che esiste
gia' in `--into`, mai quello di un altro strato). Dopo aver scritto valida i file nuovi e stampa i problemi. `--dry-run` stampa cosa farebbe.

| Tipo | Esempio | Cosa crea |
|---|---|---|
| `world` | `new world` | per cominciare da zero: `zones/inizio/` (l'id si puo' cambiare) con tre stanze collegate, la prima alla `start_room` della configurazione; se `pachimud.yaml` non c'e' lo scrive, minimo e con SQLite (`start_room: 3001`), se c'e' non lo tocca |
| `zone` | `new zone fiordo --vnum 500` | `zones/fiordo/` con `zone.yaml`, `rooms.yaml` (una stanza di esempio), `mobs.yaml`, `objects.yaml`, `resets.yaml`; i vnum delle stanze sono `vnum*100`..`+99` o `--bottom/--top`, senza sovrapporsi alle altre zone |
| `race` | `new race gnoll` | `races/gnoll.yaml` con i punteggi di una razza media, le classi gia' definite e i campi facoltativi commentati, piu' `locales/<lingua>/race_gnoll.yaml` (nome e descrizione mostrati ai giocatori, da tradurre) |
| `class` | `new class bardo` | `classes/bardo.yaml` con `extends: warrior` (solo i campi propri, il resto lo eredita) e il prossimo `index` e una sigla liberi, piu' `locales/<lingua>/class_bardo.yaml`; la classe non e' ammessa a nessuna razza finche' non la aggiungi a `class_max_level` delle razze (o il jolly `"*"`) (`new` lo ricorda e `validate` lo segnala) |
| `skill` | `new skill fulmine` | `skills/fulmine.yaml`: un incantesimo di danno con i testi `it` ed `en` da riempire |
| `object` | `new object 50001 --zone fiordo --type WEAPON` | una voce in coda a `zones/fiordo/objects.yaml` |
| `mob` | `new mob 50002 --zone fiordo --name goblin` | una voce in coda a `zones/fiordo/mobs.yaml` |
| `room` | `new room 50003 --zone fiordo --name cantina` | una voce in coda a `zones/fiordo/rooms.yaml` (il vnum deve stare nell'intervallo della zona) |
| `shop` | `new shop 50002` | stampa il blocco `shop:` da incollare sotto il mob: un negozio e' un campo del mob, non un file |
| `command` | `new command nocanti --type toggle` | `commands/nocanti.yaml` con un comando dichiarato (`toggle`, `move`, `position` o `text`) e `locales/<lingua>/command_nocanti.yaml` con help e messaggi da tradurre (e `texts/` per un `text`); rifiuta il nome di un comando che esiste |

Le voci aggiunte in coda mantengono i commenti e il resto del file; se la voce non e' l'ultima del file `new` si ferma e dice di aggiungerla a mano.

## Per chi costruisce strumenti (l'editor)

- `pachimud validate --json` e `pachimud.content.validate_content` danno un rapporto unico (errori con file e riga, collisioni di vnum
  fra strati): l'editor puo' lanciarlo come sottoprocesso invece di mantenere copie dei modelli.
- L'`Index` del rapporto elenca id e vnum per strato: serve a proporre id liberi e a evitare collisioni.
- Ricarica a caldo: `livectl` ha `content.validate` e `content.reload` (sezione sotto); gli hook Python delle estensioni si ricaricano con `content.reload` `kind: extensions`.

### Formato di `validate --json` (stabile)

```json
{"ok": false, "errors": 1, "warnings": 2,
 "issues": [{"level": "error", "severity": "error", "code": "skill-unknown",
             "message": "mob 400004: la skill 'cecita' non esiste",
             "file": "definitions/zones/RavnFjord/mobs.yaml", "line": 98}]}
```

- `issues[]` e' ordinato per gravita' (errori prima), poi file e riga. `severity` (`error` | `warning`) e' la chiave da usare; `level` ne e'
  la copia (compatibilita'). `code` e' stabile (elenchi sopra). `file` e `line` sono `null` quando il problema non sta in un file (per esempio
  `locale-missing` indica `locales/<lingua>`, `start-room-missing` non ha file). `message` e' in italiano e non e' una chiave di catalogo.
- `ok` e' `true` senza errori; con `strict` (`--strict`, o `strict: true` in `content.validate`) anche senza avvisi.

### Struttura dei file (per chi li scrive senza importare pachimud)

Tutti i YAML sono UTF-8; una chiave sconosciuta o un tipo sbagliato e' un errore `schema` con la riga. Gli id sono stringhe minuscole senza spazi.

**Skill** — `skills/<id>.yaml` (un file per skill; lo `skill_id` e' dentro il file). Campi: `skill_id`, `kind` (`spell`|`skill`), `name`,
`description`, `disabled`, `extends`, `levels` (`{class_id: livello minimo}`), `mana`, `beats`, `fail`, `min_position` (nome di `Position`:
`DEAD`..`STANDING`, default `STANDING`), `targets` (lista di bersagli `TAR_*` senza prefisso: `CHAR_ROOM`, `FIGHT_VICT`, `OBJ_INV`, `SELF_ONLY`...),
`violent`, `max_learn`, `saving` (`para`|`rod`|`petri`|`breath`|`spell`), `element` (`fire`, `elec`, `cold`, `energy`, `acid`, `poison`, `blunt`,
`pierce`, `slash`), `effects` (lista di `{type: ...}` con `type` in `damage heal affect restore summon charm poison remove_affect object_flag
object_flags object_unflags cure_poison`), `handler` / `object_handler` (`modulo:funzione`, devono esistere: `handler-missing`), `affects`,
`messages` (`{chiave: testo | {lingua: testo}}`, chiavi come `hit.you`, `hit.victim`, `hit.room`, `miss.*`, `kill.*`, `target`, `caster`, `wear_off`).
Traduzioni a parte: `skills/<id>.<lingua>.yaml` con solo `messages: {chiave: testo}`. Non esiste un JSON Schema in `json-schema/`: il modello e'
`pachimud.skill.schema.loader_skill.LoaderSkill`, ma `content.validate` lo applica.

**Mob: effetti e resistenze** — `affects` (lista di nomi come `FLYING`, `SANCTUARY`, `INVISIBLE`: sempre attivi, non scadono e non si dissolvono) e
`immunity` / `resistance` / `vulnerability` (liste di nomi di `ResistanceFlags`: `FIRE COLD LIGHTNING ACID POISON NEGATIVE HOLY ENERGY MENTAL BASH
PIERCE SLASH`..., stesso formato delle razze; danno nullo / meta' / doppio, in aggiunta a quelli della razza). Tutti opzionali, default lista vuota.

**Oggetti: altri tipi e metadati** — nuovi `object_type`: `PORTAL` (`duration` ore-mud, -1 = resta; `destination` vnum: `enter` lo attraversa, a
tempo scompare), `BOOK` (`language`), `CORPSE` (`souls`), `OINTMENT` (`level max_uses uses spell`), `ALCHEMY` (`applies_to duration effect`) e, senza
valori, `LIFESAVER FURNISHING PRECIOUS RAW_MATERIAL PROCESSED_MATERIAL CRAFTED MERCHANT` (solo dichiarati, senza comportamento, salvo
`PORTAL`); `MOUNT_FOOD` (`hours`, default 24, e `affects`) e' il cibo per cavalcature (`docs/cavalcature.md`). Campi opzionali per ogni oggetto: `rent` (-1 = non affittabile; da 5000 raro, da 20000 leggendario: `rarity`), `durability` (-1 = eterna,
dichiarata), `min_level` / `max_level` (1-70, rifiutano `wear`/`wield`/`hold`), `sex` (`NEUTRAL MALE FEMALE`, dichiarato) e `material` (`METAL MINERAL ORGANIC`, dichiarato).

**Clima** — `climate` (`temperate`|`desert`|`arctic`, il tempo che fa fuori) sta nella zona (default `temperate`) e, opzionale, in ogni stanza
(`rooms.yaml`): una stanza senza `climate` eredita quello della zona (`Room.effective_climate`); un valore sbagliato e' un errore `schema` con la riga.

**Settore** — `sector_type` di una stanza (nome di `SectorType`, valori numerici fissi): `INSIDE`=0 `CITY` `FIELD` `FOREST` `HILLS` `MOUNTAIN`
`WATER_SWIM` `WATER_NOSWIM` `FLYING` `UNDERWATER` `DESERT` `TREE` `DARKCITY`=12, `CLOUD`=13 (nuvola: si arriva
anche senza volare, ma si cade nella stanza dell'uscita `down` con 3d6 danni), `TUNDRA`=14, `FORTRESS`=15, `ICE_WATER`=16 (acqua ghiacciata,
non bevibile), `BEACH`=17, `JUNGLE`=18, `ROAD`=19. Costo di movimento (`movement_cost` di `tables/balance.yaml`): 2 4 2 6 3 5 nell'ordine, senza altre regole di terreno.

**Tabelle** — `tables/` (nessun id: uno strato sostituisce il file o la voce con lo stesso nome):

- `ability_scores.yaml`: mappa `nome tabella -> lista di 26 numeri` (indice = punteggio 0-25): `con_hp int_memorize wis_practices int_learn str_tohit
  str_todam dex_defensive dex_reaction dex_miss_att backstab_mult`... Gli strati si fondono per nome di tabella.
- `balance.yaml`: i numeri di bilanciamento del nucleo (`config/balance.py`): `str_carry` (peso trasportabile per Forza), `movement_cost` (costo di
  un passo per terreno, per nome di `SectorType`), `bank_fees` (scaglioni della commissione sugli accrediti), `item_saves` e `item_save_default`
  (tiro salvezza degli oggetti per tipo e danno), `memorize_times` e `memorize_beyond_divisor`, `blessing_steps` (le magie di `blessing`),
  `golem_armor` (i sei pezzi del golem e il peso della loro CA), e i numeri di gioco a gruppi: `character` (eta' iniziale, pratiche, bisogni, veleno, `body_by_size` e `body_spread` per altezza e peso, `categories` di `who`, `fallback_race` (la razza di chi ne ha una che non c'e' piu': `validate` avvisa se manca), `regen_percent` per posizione, `languages` e `gibberish`: le lingue le porta il pacchetto classic),
  `alignment` (soglie buono/malvagio e `steps` di `know alignment`), `bank`, `mail`, `rent` (pensione, oggetti rari per livello, ego, ritorni), `movement`, `channels`, `skills`, `combat` (anche `stab_weapon_types` e le mappe fisse dei danni: `elements` e `attack_elements` per resistenze e immunita', `breath_protections` e `breath_object_damage` dei soffi, `peaceful_damage`, `trap_damage_kinds`, `hit_points` (soglie di posizione), `learn_caps`, `group_exp`, `exp_penalty_level`, `breath_min_damage`, `breath_cost`; `character.no_ego_types`; `objects.corpse_ticks_*`; `levels.adept`; `character.start_*`, `character.level_loss_divisor`; `skills.follow_*` e `skills.study_levels`), e in `tables/progression.yaml` la furia (`berserk_thac0`, `berserk_damage`) e la distanza di livello del gruppo (`group_exp_gap`),
  `mobs`, `mounts` (anche `colors`), `objects` (anche `blow_thresholds`), `quest`, `shop` (anche i comandi rifiutati), `admin` (`countdown_marks` di `shutdown`), `levels` (la scala dei livelli: `max_mortal` e i gradi degli immortali `creator`, `saint`, `demigod`, `implementor`, `max_immortal`; i comandi di amministrazione dicono il loro grado con `min_level` nel `commands/*.yaml`), `scaffold` (classe, razza e stanza di partenza che propongono `new skill`, `new mob` e `new world`), `limits` (lunghezze e quantita': tentativi, password e lunghezza dei nomi di account e personaggio del collegamento, note, titolo, alias, pagine, `help`, `track`, dialoghi con gli NPC e variabili dei trigger), `zone` (il conto alla rovescia e `astral_entrance`, la stanza d'ingresso del piano astrale di `astral_walk`: vuota nel nucleo, e se la scrivi `validate` controlla che la stanza esista). Nel codice Python non resta nessun numero di gioco: ogni valore si legge da qui a ogni
  uso, quindi un mondo li cambia senza toccare il codice (`bank: {box_price: 500000}` cambia solo il prezzo della cassetta). Una mappa si fonde
  voce per voce (`movement_cost: {MOUNTAIN: 9}` cambia solo la montagna), una lista si sostituisce intera; `validate` controlla i nomi di terreni,
  tipi di oggetto, pezzi e magie.
- `presentation.yaml`: le soglie con cui il gioco racconta i numeri a parole (`config/presentation.py`): le scale di `consider` (`level`, `ratio`,
  `damage`, `attacks`), `how_good` (il giudizio di `practice` e `skills`), `health` (lo stato di chi guardi e le parole di `%C`/`%c` del prompt),
  `prompt` (maschere di serie, quelle numerate di `prompt <n>`, lettere delle protezioni di `%S`), `command_categories` (la categoria di ogni
  gruppo di comandi e le eccezioni per comando, per `commands`) e `report.level_bands` (le fasce di `validate --report`). Ogni gradino e'
  `{limit, name}` e `name` e' la fine della chiave di traduzione (`validate` avvisa se manca in una lingua); il confronto lo sceglie chi usa
  la scala. Una lista si sostituisce intera: per cambiare una scala la si riscrive tutta.
- `calendar.yaml`: il calendario (`weather/calendar.py`): `hours_per_day`, `days_per_month`, `months_per_year`, `days_per_week`, `played_secs_per_hour`
  (solo per l'eta' del personaggio), `month_messages` (i mesi con una frase d'inizio, `weather.month.N`), `seasons` (da quale mese si emette
  `spring`/`summer`/`fall`/`winter`), `daylight` (alba e tramonto per intervalli di mesi, ogni mese in uno solo), `warm_months` (pioggia e non neve),
  `low_pressure_months` e `calm_start_months`. Un anno di 12 mesi si scrive qui; il modello rifiuta un calendario incoerente (mesi senza alba,
  stagioni sconosciute, intervalli fuori dall'anno) e `validate` avvisa (`catalog-missing`) se mancano `weather.months.N`, `weather.month.N` o
  `weather.weekdays.N` in una lingua. Anche il meteo e' qui: `moon` (giorni del ciclo, ore in cui sorge e cala, mezzogiorno, nome delle fasi e giorni di luce piena o di buio al calare), `pressure` (limiti, quanto cambia in un'ora, valori verso cui tende, soglie del cambio di cielo) e `night` (le ore di buio all'avvio).
- `liquids.yaml`: `{id: {drunk, full, thirst, names: {lingua: nome}}}`; un id nuovo si aggiunge, uno esistente si sostituisce.
- `polymorph.yaml`: lista di `{name, level, vnum}` (il vnum deve essere un mob esistente: `polymorph-form-missing`).
- `poses.yaml`: lista di `{level, messages: {lingua: {classe: {poser, room}}}}`.
- i cataloghi del nucleo (`flags.yaml`, `objectives.yaml`, `specs.yaml`, `equipment.yaml`, `attacks.yaml`, `names.yaml`): sezione «Cataloghi del nucleo».

### Cataloghi del nucleo (`tables/`)

I dati che il codice usava come tabelle Python stanno in file di `tables/`, letti a strati come tutto il resto (pacchetto, estensioni
con `definitions_path`, `definition_path`, `extra_definition_paths`: `config/tables.py`). Si leggono una volta all'avvio del server (e con
`reload tables`, tutto o niente), non a ogni uso; il Python resta come caricatore, indici e logica.

| File | Cosa contiene | Dove si usa |
|---|---|---|
| `flags.yaml` | i flag validi per tipo (`room`, `mob`, `object_extra`, `object_wear`, `exit`): `aliases`, `origin`, `description: {lingua: testo}`, `implemented` (default `true`), `implies` (solo stanze) | `validate`, `flags.json`, alias dei flag di stanze, mob e oggetti (anche quelli di `wear`) |
| `objectives.yaml` | `objectives: {id: {counter, target, distinct, reward: {gold, quest_points, practices}}}`, nell'ordine in cui si mostrano; `reward` va una volta sola al personaggio che completa l'obiettivo | il comando degli obiettivi e il loro avanzamento |
| `specs.yaml` | le spec_proc per tipo (`mob`, `object`, `room`): `implemented`, `requires`, `breath`, `description` | `validate`, `specs.json`, il soffio dei mob con una `soffio_*` |
| `equipment.yaml` | `keywords`, `chain`, `slots`, `show_order`, `armor_factor`, `anti_classes`, `anti_barbarian`, `stat_apply`, `skill_apply`, `other_apply`, `immunity` | `wear`, `equipment`, `remove`, CA, `APPLY_*` degli oggetti |
| `attacks.yaml` | `attacks: {weapon_type: tipo}`, `locations`, `favoured`, `damage_levels` | i messaggi di colpo (`fight.attack.<tipo>.*`, `fight.hitloc.<punto>`, `fight.dam.<livello>.*` nei cataloghi) |
| `names.yaml` | `forbidden: [...]`: i nomi vietati ai personaggi nuovi, senza maiuscole: intero (`all`), inizio (`dio*`), fine (`*killer`) o pezzo (`*merda*`) | la scelta del nome alla creazione; `pachimud db names` elenca i personaggi gia' esistenti con un nome ora vietato (non li rinomina) |
| `created_objects.yaml` | `objects: {id: {proto, short, long, extra}}`: gli oggetti che crea il gioco, col prototipo (anche `spec:` e `scripts:`) e i testi per lingua; segnaposto `{name}`, `{amount}`, `{room}` | cadaveri, monete, resti, `create food`, `goodberry`, `light`, `portal`, `succor`, la posta |
| `tan.yaml` | `default`, `races: {razza: {hide, halve}}`, `items: {parola: {vnum, armor, bonus}}`: che pelle da' un cadavere e cosa se ne fa con `tan` | 25 razze, 8 oggetti |

**Regola di fusione** (uguale per tutti, la stessa `+campo`/`-campo` di classi e razze):

- in una sezione a mappa (i flag di `room:`, `objectives:`, `keywords:`, `attacks:`...) una **chiave nuova aggiunge** la voce (in coda: conta
  per gli ordini, come `objectives`); una **chiave che c'e' gia' la ridefinisce campo per campo** (i campi non scritti restano);
  `-chiave: ~` (vuoto) **toglie** la voce;
- una **lista** (`chain`, `show_order`, `locations`, `damage_levels`...) si **sostituisce** intera; `+lista: [...]` aggiunge in coda gli
  elementi che mancano, `-lista: [...]` toglie quelli dati. Vale anche per un campo lista di una voce (`NO_SUMMON: {+aliases: [NOPORT]}`).

```yaml
# miopacco/definitions/tables/flags.yaml
room:
  ECHO: {aliases: [ECO], description: {it: "Ogni parola rimbomba.", en: "Every word echoes."}}  # un flag nuovo (lo legge il codice del pacchetto)
  DARK: {+aliases: [BUIA]}                                                                       # un alias in piu' a un flag di serie
# miopacco/definitions/tables/attacks.yaml
attacks: {14: strum}             # weapon_type 14: i testi `fight.attack.strum.*` vanno nei cataloghi del pacchetto (it + en)
```

Cosa resta fisso nel codice: i tipi di flag (le cinque sezioni), le posizioni di `ObjectWearPosition` (uno slot nuovo puo' solo usare quelle
che ci sono: si salvano col personaggio), le regole sulle mani di `WIELD`/`HOLD`/`SHIELD` e della luce, i nomi dei punteggi limitati dalla razza
(`STAT_NAMES`), il tipo d'attacco `hit` (mani nude o `weapon_type` sconosciuto). I numeri di `hasmonoclass` dei trigger sono l'`index` delle classi.

`pachimud validate` controlla ogni file (sintassi, `unknown-key`, `schema` con la riga) e il catalogo fuso, con il file e la riga dello strato
che ha scritto la voce per ultimo (codici nella tabella di `validate`). `pachimud json-schema` scrive lo schema di ognuno in
`json-schema/table-<nome>.json`.

**Social** — `tables/socials.yaml`: `{nome: {aliases: [..], position: <Position>, victim_min_position: int, hide: bool, messages: {lingua: {chiave: testo}}}}`;
chiavi dei testi: `no_arg others_no_arg found others_found victim_found not_found auto others_auto` (`$n` chi agisce, `$N` il bersaglio, `$e $m $s` pronomi).
Traduzioni: `tables/socials.<lingua>.yaml` = `{nome: {chiave: testo}}`. Un nome gia' preso da un comando vero non diventa social.

**Cataloghi dei messaggi** — `locales/<lingua>/**/*.yaml`: chiavi annidate; il percorso dei dizionari forma la chiave (`fight.dam.3.you`); la
cartella della lingua e' un codice breve (`it`, `en`...). Segnaposto `{nome}` come `str.format` (`{{` per una graffa letterale), codici colore
`{R}` `{x}`... lasciati nel testo. Ogni lingua deve avere le stesse chiavi e gli stessi segnaposto (`locale-missing`, `locale-extra`,
`locale-placeholder`); `race.<id>.name|description` e `class.<id>.name|description` sono i nomi mostrati ai giocatori. I testi lunghi stanno in
`texts/<nome>.<lingua>.txt`.

**Parole dei comandi** — `locales/<lingua>/words.yaml` (anche nelle estensioni): `words.<area>.<id>: "sinonimo altro"` elenca le parole che il
giocatore scrive per un sotto-comando o un sinonimo (`words.steed.list: "lista"`, `words.board.name`, `words.setting.yes`...). Il parser unisce le
parole di tutte le lingue caricate, qualunque sia quella di chi scrive; l'id e' lo stesso in ogni lingua. Una lingua nuova traduce anche questo file.

**Zona** — `max_level` e' il livello massimo di accesso degli avventurieri (default 50): chi ha un livello
maggiore non vi entra a piedi da un'altra zona (immortali esclusi). `min_level` non esiste piu'.

### Skill: `item_types` e nome italiano

Ogni magia puo' avere `item_types: [potion, scroll, wand, staff, ointment]` (dove puo' stare; assente = nessun vincolo, `[]` = in nessun oggetto) e `messages.name: {it: ..., en: ...}`, il nome mostrato da
`skills`, `practice`, `allspells` e `memorize` nella lingua del giocatore. Il nome che si digita resta `name` (inglese), ma `cast` e
`practice` accettano anche il nome italiano (prefisso; il nome inglese ha la precedenza).
130 magie li hanno, le altre restano senza (si possono scrivere a mano).

### Catalogo dei flag

`tables/flags.yaml` (letto da `pachimud.content.flags`) elenca i flag validi per `room` (`flags` delle stanze), `mob` (`flags`), `object_extra`
(`extra_flags`), `object_wear` (`wear_flags`) ed `exit` (`door_flag`): nome canonico (maiuscolo con `_`; minuscole e `-` valgono lo stesso), alias
(`STAY-ZONE`, `STAY_AREA`...), descrizione per lingua, `origin` e `implemented` (il codice lo legge: default
`true`, `false` per un flag valido ma inerte). `implies` (solo stanze) dice quali altri flag ha una stanza con quello: `SERVICE` (`SERVIZIO`) vale `NO_STEAL`, `NO_SUMMON`, `NO_MOB`... Un'estensione aggiunge i suoi flag con un `tables/flags.yaml` nel suo strato
(«Cataloghi del nucleo»). `pachimud json-schema` scrive il catalogo in `json-schema/flags.json`:
`{room: [{name, aliases, description: {it, en}, origin, implemented}, ...], mob: [...], object_extra: [...], object_wear: [...], exit: [...]}`,
pensato per le liste di scelta dell'editor. I flag che il gioco non legge non stanno nel catalogo: sono stati tolti (`docs/segnaposto-inerti.md`, con l'elenco e il motivo); un flag con `implemented: false`
e' inerte e `validate --strict` lo segnala (`flag-inert`). `SAVE_ROOM` (gli oggetti a terra restano dopo il riavvio, tabella `room_objects`, salvati a ogni `pulse_save` e all'arresto,
ripristinati prima del reset di zona; al massimo 50 per stanza), `NO_REGAIN`, `NO_MOB`, `NO_DEATH` (si torna a meta' dei PF e si fugge, niente esperienza) e `NO_STEAL` (niente `steal`) sono attivi.

### Procedure speciali (`spec:`)

I mob, gli oggetti (`ObjectBaseProto`) e le stanze hanno il campo opzionale `spec:` con il nome di una `spec_proc` in snake_case
(`guardia_cittadina`). `tables/specs.yaml` (letto da `pachimud.spec.catalog`; un'estensione ne aggiunge altre nel suo
strato) elenca quelle che hanno un comportamento (30, 1 e 2 voci; le altre 105 erano segnaposto e sono state tolte: `docs/segnaposto-inerti.md`);
`pachimud json-schema` scrive l'elenco in `json-schema/specs.json` per le liste di scelta dell'editor:
`{mob: [{name, status, requires, description: {it, en}}, ...], object: [...], room: [...]}`. `status` e':

- `implemented`: la spec ha dei `triggers:` nel catalogo (solo i mob), o un'estensione ne ha registrato la funzione Python;
- `alias`: il comportamento esiste gia' in un campo del prototipo e `requires` dice quale (`campo`, `flag:X` o `type:X`; uno basta). `validate`
  avvisa se manca (`spec-field-missing`). Le `soffio_*` valgono `breath` col soffio corrispondente: un mob senza `breath` lo riceve dalla spec;
- `inert`: nome riservato a un'estensione, senza effetto finche' l'estensione non lo registra (`validate --strict`: `spec-inert`).

Oggi: implementate `velenoso` (in combattimento morde e lancia `poison`) e `guardia_cittadina` (attacca chi ha `PLR_KILLER`);
alias di `stable` (`stalliere`), `shop` (`negoziante`), `receptionist` (`locandiere`), `postmaster` (`postino`), `teaches_class_ids`/`teaches_skill_ids`/`GUILDMASTER` (i 16 `maestro_*`),
`breath` (`soffio_acido`, `soffio_gassoso`, `soffio_elettrico`, `soffio_gelido`, `soffio_infuocato`), `object_type: BOARD` (`bacheca`), flag `BANK` (`banca`);
le registrate dalle estensioni (`agente_mercenari`, `cacciatore_di_taglie`, `fabbro`, `guarnigione`) sono `inert` a estensione spenta.

Una spec dei mob si scrive in YAML, senza Python: e' un nome per dei trigger (`docs/trigger.md`), che ogni mob con quella `spec:`
riceve oltre ai suoi. Di serie `velenoso` e `guardia_cittadina` sono fatte cosi'; un mondo aggiunge le sue nel proprio
`tables/specs.yaml`:

```yaml
mob:
  ubriacone:
    description: {it: "Saluta chi vede.", en: "Greets whoever it sees."}
    triggers:
      - type: greet
        chance: 30
        actions:
          - say Un goccetto, $n?
```

La funzione Python serve solo per cio' che i trigger non sanno fare.

Un nome che non c'e' e' un errore `spec-unknown` (con «intendevi X?» e la riga). Una spec si scrive come funzione `func(owner, event, **ctx) -> bool`
registrata con `@mob_special("nome")`, `@object_special("nome")` o `@room_special("nome")` (da `pachimud.spec`, anche in un'estensione);
`event` e' `pulse` (giro dei mob: per un mob solo se e' libero; per stanze e oggetti sempre; gli oggetti nell'inventario di chi li porta non girano), `fight`
(solo mob, mentre combatte), `enter` (`who` e' entrato nella stanza) o `command` (`who` ha scritto `name` con `args`; `True` annulla il comando).
La funzione ritorna `False` per gli eventi che ignora; un'eccezione e' loggata e non ferma il giro.

## Ricarica a caldo via `livectl`

Il gioco in esecuzione espone (vedi `docs/livectl-pachimud.md`) due comandi, elencati in `hello.commands` e `hello.features`:

- **`content.validate`** (`read`) `{strict?: bool}` — equivale a `pachimud validate --json` sulle cartelle del server: risposta `{ok, errors, warnings, issues[]}`
  come sopra. Legge solo i file (circa 0,6 s sul loop del gioco).
- **`content.reload`** (`write`, serve `allow_write`) `{kind}` con `kind` in `races classes skills tables socials commands locales extensions all` (`all` non ricarica `extensions`) — rilegge gli strati da
  disco e sostituisce i registri in memoria, tutto o niente. Risposta `{ok: true, kind, reloaded: {<categoria>: [id...]}, errors: []}`; `tables` elenca
  `ability_scores` e gli id dei liquidi, `locales` le lingue, `commands` i comandi dichiarati in YAML (metadati, alias e comandi con `type` di `definitions/commands/*.yaml`; un file che non si legge o una voce fuori schema blocca la ricarica), `extensions` i moduli reimportati. Se qualcosa e' invalido: errore `reload_failed` con
  `params: {kind, errors: [{severity, code, message, file, line}...]}` e il server resta com'era. `kind` sconosciuto: `bad_params`.
- Non tocca giocatori connessi, zone/stanze/mob e database. Limiti: i personaggi gia' in gioco tengono i vecchi oggetti razza/classe finche' non rientrano;
  gli hook Python delle estensioni (`@spell_handler`, `@command`, spec, condizioni di trigger) si ricaricano solo con `kind: extensions` (reimporta i moduli di `extensions:` e degli entry point, tutto o niente; i moduli di PachiMud no: per i comandi di serie `reloadcode` o il riavvio); i social nuovi non
  sostituiscono un comando vero con lo stesso nome.

Per provare in locale con un socket livectl: `LIVECTL_TOKEN=$(openssl rand -hex 24) uv run pachimud serve --cfg-path pachimud.yaml` con in
`pachimud.yaml` `livectl: {enabled: true, socket_path: /percorso/assoluto/p.sock, allow_write: true}`.
