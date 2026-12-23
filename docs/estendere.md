# Estendere PachiMud

PachiMud e' un motore: classi, razze, abilita', incantesimi, zone e trigger sono dati YAML; le procedure speciali (`spec_proc`),
gli effetti di magia che i dati non descrivono e i comandi sono moduli Python. Un pacchetto di contenuti sta **fuori** da
`src/pachimud` e si abilita da `pachimud.yaml`. L'esempio completo e provato dai test e' `examples/pacco_esempio/`
(`tests/test_example_pack.py`): una classe, una razza, tre incantesimi, una spec_proc, un trigger YAML con una condizione e un'azione scritte in
Python, un comando e una zona di 4 stanze. Il codice dell'estensione importa da `pachimud.api` (vedi sotto) e, per i tipi (`Character`, `Creature`...), dal nucleo.

Un esempio piu' piccolo, centrato su un file di zona con ricette YAML e il suo controllo in `validate`, e' `docs/esempio-brew.md`.

I sistemi opzionali di serie (`pachimud.extras.*`, es. i mercenari) sono estensioni di questo tipo: `docs/estensioni-opzionali.md`.

## Abilitare un pacchetto

```yaml
# pachimud.yaml
extensions: ["/percorso/examples/pacco_esempio:pacco_esempio"]    # percorso:modulo, una riga sola
```

- `extensions`: moduli Python importati all'avvio. La forma `percorso:modulo` aggiunge il percorso a `sys.path` prima dell'import (assoluto,
  o relativo alla cartella da cui parte il server): niente `PYTHONPATH`. Un nome semplice (`modulo`) deve essere gia' importabile (installato con
  `pip`/`uv`). Se il modulo ha `register()`, viene chiamata. Un pacchetto installato puo' dichiarare invece l'entry point `pachimud.extensions`
  (vedi `examples/pacco_esempio/pyproject.toml`) e non serve scriverlo in `extensions:`.
- **Contenuti dell'estensione**: se il modulo ha l'attributo `definitions_path` (una cartella, una lista di cartelle o una funzione che le
  ritorna), il caricatore le aggiunge da solo agli strati, anche per gli entry point: non serve `extra_definition_paths`. Ordine degli strati
  (l'ultimo vince): contenuti di serie, estensioni (nell'ordine di `extensions:`, poi gli entry point), `definition_path`, `extra_definition_paths`.
  La cartella ha la struttura di `src/pachimud/definitions` (`classes/ races/ skills/ zones/ tables/ locales/ texts/ commands/`), vedi `docs/contenuti.md`.
  Un id gia' definito si sostituisce, con `extends: <id>` si fonde.
- `extra_definition_paths` resta per cartelle di contenuti senza codice. I contenuti di serie di pachimud si caricano sempre da soli (primo strato,
  non va scritto nessun percorso del pacchetto installato) e i percorsi relativi di `definition_path` e `extra_definition_paths` valgono rispetto alla
  cartella del file di configurazione, non a quella da cui si lancia il comando: `extra_definition_paths: [definitions]` funziona ovunque.
- Le impostazioni di un'estensione stanno in `extension_settings: {<nome breve>: {...}}` di `pachimud.yaml` (sezione generica del nucleo, a dizionario): l'estensione
  le legge da `srv.cfg.extension_settings` e le valida con un proprio modello Pydantic (esempio: `pachimud.extras.clanwar`, `docs/guerre-di-clan.md`).
- `pachimud validate --strict` carica anche le estensioni: errori di handler, spec, testi e trigger si vedono prima di avviare il server.

## L'API pubblica: `pachimud.api`

Un'estensione **tua** (un pacchetto esterno) importa **solo** da `pachimud.api`; il resto dei moduli del motore (`pachimud.skill.effects._tell`,
`pachimud.fight.combat`...) puo' cambiare senza preavviso. Le estensioni di serie (`src/pachimud/extras/`) fanno parte del repository e importano
anche dal nucleo: non copiare le loro dipendenze.

| nome | a cosa serve |
|---|---|
| `spell_handler`, `object_handler` | registrano l'effetto Python di una magia (su creatura / su oggetto) |
| `mob_special`, `object_special`, `room_special` | registrano una spec_proc |
| `command` | registra un comando |
| `mob_field(nome, Modello)` | un campo YAML in piu' dei mob, validato col modello; il valore e' in `Mob.ext[nome]` (`unregister_mob_field`) |
| `on_event(evento, f)` | `f(server)` a ogni `hour` (ora-mud), `week`, `month`, stagioni (`weather/events.py`) |
| `trigger_condition`, `trigger_action` | registrano una condizione di `if:` / un'azione dei trigger (`docs/trigger.md`) |
| `tell(skill, chiave, chi, **params)` | manda il testo `skill:<id>.<chiave>` della magia nella lingua di `chi` |
| `echo_room(skill, chiave, chi_lancia, bersaglio)` | lo stesso, per gli altri nella stanza |
| `damage(chi, vittima, danno, skill)` | danno con resistenze, immunita', combattimento e morte |
| `heal(creatura, punti)` | cura fino al massimo, ritorna i punti ridati |
| `saves_spell(creatura, tipo)` | tiro salvezza (`para rod petri breath spell`) |
| `apply_affect`, `revert_affect` | mette / toglie un effetto temporaneo con modificatori |
| `get_character_target(chi, parola)` | il personaggio o mob visibile nella stanza che corrisponde alla parola |
| `roll(n, facce, bonus)` | tiro di dadi |
| `Creature`, `Character`, `Mob`, `Object`, `Room`, `LoaderSkill` | i tipi, per annotare handler, comandi e spec_proc senza importare dai moduli interni; il pacchetto e' tipizzato (`py.typed`), quindi `mypy` e `pyright` controllano l'estensione contro queste firme |
| `unregister_spell_handler`, `unregister_object_handler`, `unregister_special(tipo, nome)`, `unregister_command`, `unregister_trigger_condition`, `unregister_trigger_action` | tolgono una registrazione |
| `isolated_registries()` | contesto per i test: a fine blocco spariscono le registrazioni fatte dal codice che non e' di `pachimud` |

I decoratori sostituiscono una registrazione con lo stesso nome (come gli strati di contenuti); gli `unregister_*` non toccano altro. Nei test:

```python
from pachimud.api import isolated_registries

@pytest.fixture
def pack():
    with isolated_registries():      # handler, spec, comandi, condizioni e azioni del pacchetto spariscono a fine test
        yield
```

Gli handler di serie (moduli `pachimud.*`) restano comunque. Un comando i cui parametri hanno un tipo importato solo sotto `TYPE_CHECKING` da' all'import
un `NameError` che dice il comando e il modulo: i tipi dei parametri di `@command` si risolvono a runtime e vanno importati normalmente.

### Dove finisce una registrazione: il registro comune

Ogni decoratore e ogni funzione di registrazione (`@spell_handler`, `@mob_special`, `@command`, `@command_interceptor`, `@trigger_action`,
`mob_field`, `zone_file`, `@pvp_allowed`, `@gmcp_package`, `character_state`, `model_module`, `on_event`, `@shop_handler`, `@breath_weapon`...) scrive
in un `Registry` (`pachimud/common/registry.py`): un dizionario `chiave -> voce` che, creato, si iscrive da se' in `REGISTRIES` col nome del suo
decoratore (`"spell_handler"`, `"command"`, `"event"`...). Per un'estensione ne seguono tre regole:

- **la stessa chiave sostituisce**: il nome per handler, spec, comandi, campi e pacchetti GMCP; `modulo.nome` della funzione per le regole senza nome
  (`pvp_allowed`, `death_rule`, `room_view`, gli intercettatori, gli ascoltatori di `on_event`). Reimportare il modulo non duplica nulla;
- **il modulo d'origine e' quello della funzione o della classe registrata** (per `model_module`, il modulo stesso): `unregister_module("miopacco")`,
  la ricarica di `content.reload kind: extensions` e lo spegnimento nei test tolgono da **ogni** registro le voci definite in `miopacco` e nei suoi
  sottomoduli, con cio' che ne dipende (gli alias e il gruppo di un comando, la tabella di uno stato per personaggio da `Base.metadata`);
- **`isolated_registries()`** fotografa tutti i registri insieme (come `registries.snapshot`, che `restore` rimette tali e quali): a fine blocco
  spariscono le voci nuove che non sono di `pachimud.*` e tornano quelle sostituite.

Chi scrive il motore e aggiunge un punto di estensione crea il suo registro accanto al decoratore e non tocca `registries.py`:

```python
from pachimud.common.registry import Registry

DOOR_RULES: Registry[str, Callable[[Any, Any], bool]] = Registry("door_rule")   # il nome del decoratore

def door_rule(fn):
    """Decoratore: registra una regola sulle porte."""
    return DOOR_RULES.add(fn)          # chiave `modulo.nome`; per un nome: DOOR_RULES.register(nome, fn)
```

Un registro con una semantica sua ne fa una sottoclasse: `remove` per togliere anche cio' che dipende dalla voce (comandi, stati per personaggio),
`snapshot`/`restore`/`unregister_module`/`revert` se non tiene una voce per chiave (gli ascoltatori di eventi, una lista per evento). Restano fuori i
cataloghi di `tables/` (`config/tables.py`): li registrano solo i moduli del nucleo e si riapplicano dagli strati di contenuti, non si fotografano.

## Come aggiungere...

### una classe

`classes/<id>.yaml`. Il modo piu' breve e' `extends: <classe di serie>` (eredita esperienza, thac0, tiri salvezza, punti ferita, titoli) e
si cambia solo cio' che serve. Obbligatori `class_id`, `index` (unico: e' il bit multiclasse `1 << index`), `name`, `abbreviation`.
Poi:

1. i testi mostrati: `locales/<lingua>/...yaml` con `class.<id>.name` e `class.<id>.description` (it ed en);
2. le razze che la ammettono: nella **classe** `races: {<razza>: <livello massimo>, "*": 0}` (il jolly `"*"` vale per le razze non elencate) e, per le combinazioni
   scelte alla creazione, `race_choices: {<razza>: [[warrior, <id>], [<id>]]}`; oppure, all'antica, `class_max_level: {<id>: <livello massimo>}` nelle razze
   (vedi sotto; `validate` avvisa con `class-no-race`, e con `race-not-defined` se la classe nomina una razza che non c'e');
3. gli incantesimi e le abilita' che la classe impara: nella **classe** `skills: {<id skill>: <livello>}`, oppure `levels: {<id>: <livello>}` nei file di `skills/`
   (`skill-not-defined` se la skill non esiste);

   Le fette `races`/`race_choices`/`skills` si applicano ai dati letti a strati prima della validazione (`character/classes/overlay.py`) e **non sovrascrivono mai**
   quanto la razza o la skill scrive gia' per quella classe (`class_max_level[<id>]`, `levels[<id>]`). Una razza senza `class_max_level` (nessun limite) o senza
   `class_choices` non si tocca. Una classe di un'estensione (il Necromante, `extras/necromancer`; lo Psionico, `extras/psionic`) cosi' non riscrive i file di razza e di skill di serie;

4. **cosa sa fare**: `abilities:` (sotto). Nessun comando guarda l'id della classe: guarda le sue capacita'.

**Cambiare una classe di serie senza cambiarne l'id** (per esempio il `barbarian` del pacchetto classic che nel tuo gioco si chiama «Berserkr»): nei tuoi
contenuti un file `classes/barbarian.yaml` con `extends: barbarian` e `class_id: barbarian` si fonde sopra la classe di serie (un elemento con lo stesso id
sostituisce quello di prima, e `extends` tiene tutto il resto: esperienza, titoli, capacita', regole, `index`), e un file di locale con le stesse chiavi
di serie cambia i testi:

```yaml
# definitions/classes/barbarian.yaml
extends: barbarian
class_id: barbarian
name: Berserkr
abbreviation: Be          # la sigla mostrata nelle liste (opzionale)
description: Un guerriero invasato dalla furia.
# titles: [...]           # opzionale: i titoli per livello; una lista si sostituisce per intero
```

```yaml
# definitions/locales/it/classi.yaml (e lo stesso in en)
class:
  barbarian:
    name: Berserkr
    description: Un guerriero invasato dalla furia, che combatte senza paura del dolore.
```

L'id interno resta `barbarian`: cosi' non si rompe nulla di cio' che lo nomina (razze con `class_max_level`, `levels` delle skill, il flag `ANTI_BARBARIAN`,
i personaggi gia' salvati) e la classe di serie non compare piu' sotto il suo nome. I testi di serie che citano «barbari» a parole (le descrizioni di
`bash`, `kick`, `berserk`...) si cambiano allo stesso modo, con la loro chiave nel locale dei tuoi contenuti. Un id nuovo (`berserkr` con `extends: barbarian`)
invece **affianca** la classe di serie, non la sostituisce; `disabled: true` sul `barbarian` la toglie, ma lascia appesi tutti i riferimenti (`validate` da' errore, per esempio, per la formula di `kick`). Passo per passo: [howto](howto/classe-esistente.md).

`pachimud new class <id> --into <cartella>` scrive una classe con `extends: warrior` e solo i campi propri (indice, nomi, `description`) piu'
i suggerimenti commentati: adattala invece di copiare il guerriero.

**Capacita' (`abilities:`)**: lista di nomi; un comando funziona per chi ha **almeno una classe** con quella capacita'. Con `extends` la lista
si eredita; `+abilities: [memorize]` ne aggiunge, `-abilities: [bellow]` ne toglie.

| capacita' | cosa abilita' |
|---|---|
| `backstab` | `backstab` |
| `bash`, `kick`, `rescue`, `disarm` | i comandi omonimi |
| `doorbash`, `feign`, `bellow`, `berserk`, `springleap`, `quivering` | i comandi omonimi (barbaro, monaco...) |
| `heroic`, `blessing`, `layhands`, `warcry` | le abilita' sacre del paladino |
| `carve` | `carve` (razioni dai cadaveri) |
| `memorize` | `memorize`/`recall` non rifiutano la classe |
| `panic_flee` | una fuga in preda al panico (senza `retreat`) costa esperienza |
| `martial_arts` | arti marziali del monaco: schivata totale di `dodge` (e un decimo del livello di chi attacca assorbito), `disarm` a mani nude senza penalita' e con il livello intero |
| `hide` | `hide` (ladro, monaco, barbaro, ranger) |
| `thievery` | `steal`, `peek` dell'inventario con `look`; `sneak` dura quanto il livello nella classe |
| `pick_lock` | `pick` (ladro, monaco): senza, "Non sei un ladro!" prima ancora di cercare la serratura |
| `tan` | `tan` (barbaro, guerriero, ranger) |
| `first_aid` | `first aid` cura col livello nella classe (barbaro, monaco, paladino, ranger) |
| `ambidextrous` | con due armi chi fallisce `dual_wield` puo' non farle cadere (ranger) |
| `shuns_magic` | rifiuta gli oggetti con alone, brusio, magici, benedetti o maledetti (`tables` `anti_barbarian`, testi `barbarian`) |
| `spellbook` | il libro degli incantesimi: quelli della classe si studiano con `memorize` e si lanciano solo con `recall` (stregone) |
| `spell_circle` | il livello a cui la classe impara una magia ne dice il cerchio (globi protettivi, tempo di studio: mago) |
| `golem_body` | la classe che prende il golem evocato (guerriero) |
| `pure` | classe «pura»: l'obiettivo DURO E PURO scatta a chi arriva al 50 con **solo** classi `pure` (guerriero, barbaro, ranger, paladino) |
| `scrolls` | `recite` senza conoscere `read magic` (mago, chierico, stregone) |
| `prayer` | `pray` con +10 (chierico, druido) |
| `arcane` | chi ha **solo** classi `arcane` (mago, stregone) a volte la scampa quando `charm` fallisce |
| `psionic` | le abilita' psioniche e `telepathy`; chi ha **solo** classi `psionic` lancia con `mind`, non con `cast` |

I livelli "da paladino" (`blessing`, `layhands`, `warcry`), "da ladro" (`backstab`), "da monaco" (`martial_arts`), "psionico" (`psionic`) e
di `first_aid` sono il livello piu' alto fra le classi del personaggio che hanno quella capacita' (`ability_level`).

**Regole della classe** (campi del YAML, si ereditano con `extends`; prima erano id di classe nel codice):

| campo | cosa fa | di serie |
|---|---|---|
| `attacks: {per_level, max_level, unarmed}` | attacchi in piu' per round: `min(livello, max_level) * per_level`; fra le classi conta quella che ne da' di piu', una `unarmed` solo se nessun'altra ne da' e con un'arma impugnata torna a 1 | guerriero, barbaro, paladino, ranger `0.05` fino al 30; monaco `0.0625` `unarmed` |
| `to_hit_bonus: always\|bare_hands` | il bonus al colpire contro le immunita' alle armi dalle fasce `to_hit_bonus.<classe>` di `tables/progression.yaml`: sempre o solo a mani nude (senza: a mani nude la fascia `other`) | barbaro `always`, monaco `bare_hands` |
| `hold_immune_level` | da questo livello nella classe `haste` e `slow` non fanno effetto | monaco 11 |
| `affects` + `affects_min_alignment` | effetti sempre attivi (`is_affected`), se l'allineamento e' almeno il minimo | paladino `[DETECT_EVIL, PROTECT_EVIL]` da 350 |
| `faith: {keep, steps, convert}` | la via dell'allineamento: `keep: neutral` (deviare e' allontanarsi da 0) o `extreme` (avvicinarsi a 0); passate le soglie `steps` del valore assoluto si e' avvisati (`fight.align.step<n>`) e alla terza si perde un livello; `convert: {to, beyond\|below}` cambia classe (testo `fight.align.excommunicated.<classe>`) | druido neutral `[150, 275, 425]` -> chierico oltre 600; paladino extreme `[950, 550, 350]` -> guerriero sotto 350; ranger extreme `[500, 0, -350]` -> guerriero sotto -350 |
| `outdoors_only: [sneak, hide]` | le abilita' che la classe usa solo all'aperto | ranger `[sneak, hide]`, barbaro `[hide]` |
| `hunt_multiplier` | moltiplica la distanza di `hunt`/`track` (piu' classi: si moltiplicano) | ranger 3, ladro 2 |
| `tan_bonus` | CA in piu' sul bonus degli oggetti conciati | ranger 1 |
| `poses` | la colonna di `tables/poses.yaml` con cui la classe fa `pose` (senza: nessuna posa) | mago, chierico, ladro, guerriero |
| `poverty_below` | fino a questo livello (il piu' alto del personaggio, escluso) niente ricchezze in banca (testo `commands.bank.errors.monk`) | monaco 40 |
| `rent_max_items` | quanti oggetti al massimo la locanda custodisce (testo `commands.reception.errors.monk`) | monaco 20 |

Altri campi di una classe che il codice legge al posto degli id:

- `cast_order`: posizione in `BestMagicClass`; fra le classi di un personaggio decide il livello di lancio quella col numero piu' basso
  (di serie: mago 0, stregone 1, druido 2, chierico 3, paladino 4, psi 5, negromante 6, ranger 7, ladro 8, guerriero 9, barbaro 10, monaco 11).
  Senza `cast_order` vale `magic_order` (che ordina i tiri salvezza); senza nessuno dei due la classe non conta per il livello di lancio.
- `spell_column`: posizione fra le colonne di `allspells` (senza: nessuna colonna); `letters`: le lettere con cui `advance` indica la classe.
- `memorize_refusal`: per una classe senza `memorize`, il messaggio con cui `memorize` la rimanda al suo mestiere
  (`fight|steal|meditate|not_your_way`, default `not_your_way`).
- flag degli oggetti `ANTI_<ID CLASSE>` (es. `ANTI_BARDO`): vale per **ogni** classe definita, nessuna registrazione; `ONLY_CLASS` li legge allo stesso modo
  e ammette anche la `variant` delle classi nominate (lo stregone, `variant` del mago, con `ONLY_CLASS ANTI_MAGE`).
  `validate` accetta `ANTI_<id>` solo per le classi che esistono.

`validate` segnala una capacita' sconosciuta (`ability-unknown`), un `memorize_refusal` non valido (`memorize-refusal-unknown`) e, per le
regole della classe, una colonna di `poses` che non c'e' (`class-poses-unknown`), un `outdoors_only` diverso da `sneak`/`hide`
(`class-outdoors-unknown`), un `to_hit_bonus` senza fasce in `progression.yaml` (`class-to-hit-bands-missing`), una `faith.convert.to` che
non e' una classe (`class-unknown`) e il testo `fight.align.excommunicated.<classe>` mancante (`catalog-missing`).
Esempio: `examples/pacco_esempio/definitions/classes/bardo.yaml` (eredita dal guerriero attacchi e `tan`, aggiunge `hide` e `scrolls`,
posa come un ladro, `hunt_multiplier: 2`).
Le capacita' che il motore controlla sono in `pachimud.character.classes.abilities.ABILITIES`; un'estensione Python puo' controllarne di sue
con `has_ability(ch, "nome")` (un nome sconosciuto al motore si scrive nel YAML ma `validate` lo avvisa).

### una razza

`races/<id>.yaml` (`pachimud new race <id> --into <cartella>`). `class_max_level` elenca le classi ammesse col livello massimo: una classe che
manca vale 0 (non ammessa), a meno che ci sia la voce jolly `"*": <livello>`, che vale per tutte le classi non elencate (anche quelle dei
pacchetti caricati dopo: `"*": 0` le esclude, `"*": 51` le ammette a pieno livello). Il livello massimo di una classe nuova per una razza di
serie si scrive meglio nella classe (`races: {human: 51}`, vedi sopra) o, dalla razza, con `class_max_level: {bardo: 51}` (i dizionari si fondono). Nome e descrizione: `race.<id>.name|description` nei cataloghi. Per aggiungere una classe nuova a una razza di serie:

```yaml
race_id: human
extends: human
class_max_level: {bardo: 51}      # i dizionari si fondono
+class_choices: [[bardo]]         # `+campo` aggiunge alla lista di serie; `-class_choices: [[warrior, druid]]` ne toglie una combinazione
```

Nel merge di `extends` le liste si sostituiscono, ma **ogni** campo lista (di classi, razze, skill, oggetti...) accetta anche le chiavi `+campo`
(aggiunge gli elementi mancanti) e `-campo` (toglie quelli indicati), anche per le liste di liste come `class_choices`.

### un incantesimo solo YAML

`skills/<id>.yaml`: `levels` per classe, `mana`, `beats`, `targets`, `effects` (vocabolario sotto) e `messages` per lingua
(`skill:<id>.<chiave>`; chiavi: `name`, `hit.you|victim|room`, `miss.*`, `target`, `caster`, `room`, `heal`, `wear_off`...). Esempi:
`examples/pacco_esempio/definitions/skills/nota_acuta.yaml` (danno + effetto), `canto_di_riposo.yaml` (cura + movimento).

### un incantesimo con un effetto in Python

Nel YAML `handler: <nome>`; in Python (modulo di un'estensione):

```python
from pachimud.api import spell_handler

@spell_handler("risonanza")
def risonanza(skill, caster, target, level) -> None: ...
```

L'handler gira **dopo** gli `effects` dichiarativi (si possono combinare). Senza registrazione si puo' scrivere `handler: pacchetto.modulo:funzione`.
Per un incantesimo lanciato su un oggetto c'e' `object_handler` (`@object_handler` in `pachimud.skill.handlers`).
Le funzioni utili (`damage`, `heal`, `saves_spell`, `tell`, `roll`...) sono in `pachimud.api` (tabella sopra); i testi della magia si mandano
con `tell(skill, "chiave", chi)`. Se l'handler chiede una chiave che `messages:` non ha, il motore scrive un avviso nel log (una volta per skill e
chiave) e `pachimud validate` segnala `handler-message-missing` per le chiavi scritte come stringa fissa nel sorgente (`tell(skill, "drain", ...)`).

### una spec_proc

Funzione `func(owner, event, **ctx) -> bool` registrata con `@mob_special("nome")`, `@object_special("nome")` o `@room_special("nome")`
(da `pachimud.api`); nel YAML del mob/oggetto/stanza `spec: nome`. Eventi:

| evento | quando | `ctx` |
|---|---|---|
| `pulse` | a ogni giro dei mob (un mob solo se libero; stanze e oggetti sempre) | — |
| `fight` | giro di un mob che combatte (solo mob) | — |
| `enter` | qualcuno entra nella stanza (di owner, o dove si trova owner) | `who` |
| `command` | un giocatore scrive un comando nella stanza; `True` lo annulla | `who`, `name`, `args` |

Ritorna `False` per gli eventi che ignora. Un'eccezione e' loggata e non ferma il giro. I nomi gia' nel catalogo
(`tables/specs.yaml`) hanno il loro stato; un nome nuovo e' accettato da `validate` se e' registrato. Per dargli una descrizione (`specs.json`,
l'editor) o farne un alias di un campo, il pacchetto lo aggiunge al catalogo con un `tables/specs.yaml` nel suo strato:

```yaml
# miopacco/definitions/tables/specs.yaml
mob:
  cantastorie: {implemented: true, description: {it: "Canta per chi entra.", en: "Sings to whoever comes in."}}
```

### un flag, un tipo d'attacco, un obiettivo, uno slot (cataloghi di `tables/`)

Flag, obiettivi di profilo, spec_proc, tabelle dell'equipaggiamento e tipi d'attacco sono cataloghi YAML in `definitions/tables/`
(`flags.yaml`, `objectives.yaml`, `specs.yaml`, `equipment.yaml`, `attacks.yaml`), letti a strati: il pacchetto mette lo stesso file nel suo
strato e scrive **solo le voci che aggiunge o cambia**. Una chiave nuova aggiunge la voce, una chiave che c'e' gia' la ridefinisce campo per
campo, `-chiave: ~` la toglie; una lista si sostituisce, `+lista: [...]` aggiunge e `-lista: [...]` toglie (come `+campo`/`-campo` delle
classi). I testi ai giocatori stanno nei cataloghi di traduzione del pacchetto (it + en). L'esempio provato dai test e'
`examples/pacco_esempio/definitions/tables/attacks.yaml`, un tipo d'attacco nuovo per le armi con `weapon_type: 14`:

```yaml
# miopacco/definitions/tables/attacks.yaml
attacks: {14: strum}
# miopacco/definitions/locales/it/miopacco.yaml (e lo stesso in en)
fight:
  attack:
    strum: {verb3: "pizzica", verb2: "Pizzichi", noun: "pizzicata"}
```

Altri esempi: un flag (`flags.yaml`: `room: {ECHO: {description: {it: ..., en: ...}}}`, il codice del pacchetto lo legge con
`room_has_flag(room, "ECHO")` di `pachimud.zone.room.flag_helpers`), un obiettivo (`objectives.yaml`: `objectives: {cantastorie: {counter: songs,
target: 100, reward: {gold: 5000}}}`, avanzato da `pachimud.objectives.add(ch, "songs")`, nome e descrizione in `objectives.items.cantastorie.name`/`.desc`), un flag di indossabilita' con il suo slot
(`flags.yaml` `object_wear: {TAIL: ...}` piu' `equipment.yaml` `keywords: {tail: TAIL}`, `+chain: [TAIL]`, `slots: {TAIL: [BACK]}`: le
posizioni sono quelle di `ObjectWearPosition`, fisse nel codice). `pachimud validate` controlla schema, doppioni e riferimenti (flag, slot,
testi in ogni lingua) con file e riga. Regole e campi: «Cataloghi del nucleo» in `docs/contenuti.md`.

### un trigger

Nel mob (`triggers:`), nell'oggetto (`scripts:`) o nella stanza (`triggers:`): un evento (`type`), un `argument` e una lista di `actions`
(comandi del mob, `mpecho*`, comandi MP, blocchi `if/then/else`). Tutti i tipi, le variabili `$x` e i comandi sono in `docs/trigger.md`.

```yaml
triggers:
  - type: speech
    argument: fiordo eco
    actions:
      - say Il fiordo ricorda tutto, $n.
      - if: {class: bardo}
        then: [say Tu sei un bardo!]
        else: [say Se solo sapessi cantare...]
```

### un comando

```python
from pachimud.api import command
from pachimud.character.character import Character   # a runtime: l'iniezione dei parametri legge i type hint

@command("fischia", description="Fischietta.\nusage: fischia")
def fischia(character: Character) -> None:
    character.qrm(to_me="miopacco.fischia.you", to_room="miopacco.fischia.room")
```

Altri decoratori: `requires_level`, `not_while_fighting`, `cooldown`; argomenti risolti con `Annotated[T, Arg(...)]` (`command/injection.py`).
I testi vanno in `locales/<lingua>/*.yaml` con una chiave a piacere (es. `miopacco:`): le chiavi dei pacchetti si fondono con quelle di serie.

Il decoratore (`aliases=`, `min_position=`, `waits=`, `@requires_level`; il livello di un comando di amministrazione e' meglio nel YAML, `min_level:`) dice i **valori di default**; un file `definitions/commands/*.yaml` del
pacchetto (o dei contenuti) li sovrascrive, e puo' ridefinire anche i metadati dei comandi di serie, senza codice:

```yaml
# miopacco/definitions/commands/miopacco.yaml
commands:
  fischia: {lang_aliases: {it: [fischio]}, min_position: RESTING, min_level: 5}   # i campi del decoratore vengono sostituiti
  rest:    {"+aliases": [pausa]}                                                  # un comando del nucleo: un alias in piu'
```

### un comando senza Python (`type:`)

Cinque tipi di comando si dichiarano in YAML, senza una riga di Python: `toggle` (accende e spegne una preferenza del personaggio, o un flag del
server, con due messaggi), `move` (una direzione), `position` (sit, stand, rest, sleep), `text` (mostra un testo lungo di `texts/`), `skill`
(esegue l'azione di una skill: la sezione seguente). I campi sono nella
sezione «Comandi» di `docs/contenuti.md`; l'esempio provato dai test e' `examples/pacco_esempio/definitions/commands/pacco.yaml`:

```yaml
commands:
  nocanti:
    type: toggle
    group: pacco
    description: "Non ascolta (o torna ad ascoltare) i canti dei bardi."
    flag: nocanti                                  # il codice la legge con `"nocanti" in ch.preferences`
    messages: {"on": commands.pacco.nocanti.on, "off": commands.pacco.nocanti.off}   # chiavi dei cataloghi, it + en
    lang_aliases: {it: [silenzio]}
    min_position: DEAD
  fiordo: {type: text, group: pacco, description: "La storia del fiordo.", min_position: SLEEPING}   # texts/fiordo.<lingua>.txt
```

`pachimud new command <nome> --type toggle` scrive la voce e i cataloghi da riempire; `validate` controlla chiavi dei messaggi, alias e valori
(file e riga). Un comando con logica propria resta `@command` in Python.

### un'abilita' di combattimento solo YAML (`action:`)

Un'abilita' d'azione semplice (come `kick`, `bash`, `springleap` e `berserk` di serie: bersaglio, controlli, un tiro contro la percentuale imparata, danno, posizioni,
attese) si scrive tutta in YAML, in due file dello strato del pacchetto: la skill con la sezione `action:` (vocabolario sotto) e un comando
`type: skill` che la esegue e porta alias, posizione minima e attese come ogni comando. L'esempio provato dai test e' la `spinta` del bardo:

```yaml
# miopacco/definitions/skills/spinta.yaml
skill_id: spinta
kind: skill
name: spinta
levels: {bardo: 5}
action:
  ability: spinta                     # capacita' di classe: il bardo la ha in `+abilities`
  checks:
    - {if: peaceful, say: fight.skill.peaceful}
    - {if: "victim_mounted or attackers > 3", say: fight.skill.no_space}
  roll: "number(1, 101) + (victim_level - level) * 2"
  success:
    - {type: damage, amount: "dice(1, 4)"}
    - {type: message, key: push, if: victim_alive}       # player.push, target.push, room.push in messages:
    - {type: position, who: victim, position: SITTING, if: victim_alive}
    - {type: wait, pulses: "pulse * 2"}
  failure:
    - {type: damage, amount: 0}
    - {type: learn, cap: 90}
    - {type: wait, pulses: "pulse * 2"}
messages:
  player.push: {it: 'Spingi {target} a terra!', en: 'You shove {target} to the ground!'}
  # ... target.push, room.push

# miopacco/definitions/commands/miopacco.yaml
commands:
  spinta: {type: skill, skill: spinta, group: miopacco, description: "Spinge a terra l'avversario.", min_position: FIGHTING, waits: true}
```

Servono anche l'aiuto `commands.<gruppo>.spinta.help.usage|description` nei cataloghi (it + en) e la capacita' nella classe
(`+abilities: [spinta]`). Esempio completo: `examples/pacco_esempio/definitions/skills/spinta.yaml`. Quali abilita' di serie sono in YAML e
perche' le altre restano Python: `docs/abilita-yaml.md`. Se serve una regola che il vocabolario non ha (cercare altre creature, oggetti, porte,
tabelle) l'abilita' resta un comando `@command` in Python.

### uno stato per personaggio (tabella propria)

Per ricordare qualcosa di ogni personaggio (un contatore, un elenco) l'estensione dichiara una tabella `ext_<nome>` con una riga per personaggio; il nucleo la carica al login e la salva
solo se cambia. Esempio completo in `examples/pacco_esempio` (`models.py`, test in `tests/test_example_pack.py`):

```python
# miopacco/models.py
from sqlalchemy.orm import Mapped, mapped_column
from pachimud.api import CharacterExt
from pachimud.database.base import Base

class MioStato(CharacterExt, Base):                      # `character_id`: chiave primaria e FK con ON DELETE CASCADE
    __tablename__ = "ext_miopacco"                        # sempre `ext_<nome>`
    fischi: Mapped[int] = mapped_column(default=0, nullable=False)   # un `default` per colonna: lo stato nuovo non scrive nulla

# miopacco/__init__.py
def register() -> None:
    from pachimud.api import character_state
    from miopacco.models import MioStato
    character_state("miopacco", MioStato)

# in un comando
character.ext["miopacco"].fischi += 1                      # salvato col personaggio solo se e' cambiato
```

Le colonne JSON si modificano sul posto. `pachimud db upgrade` crea le tabelle `ext_*` dei pacchetti configurati (`extensions`); per cambiare le colonne di una tabella esistente serve una
migrazione tua. Dettagli e costo: `docs/estensioni-opzionali.md` (sezione "Stato per personaggio").

### una zona

`zones/<id>/zone.yaml` (vnum, `bottom_vnum`/`top_vnum`), `rooms.yaml`, `mobs.yaml`, `objects.yaml`, `resets.yaml`
(`pachimud new zone <id> --vnum N --into <cartella>`). `validate` segnala collisioni di vnum con le altre zone e stanze irraggiungibili.

## Vocabolario degli `effects` (skill YAML)

`effects:` e' una lista di `{type: ..., ...}` eseguiti in ordine (`skill/effects.py::run_effects`). Le formule (`amount`, `duration`) usano
`dice(n, s)`, `number(a, b)`, `min`, `max`, `+ - * // %`, i confronti (`< <= > >= == !=`, valgono 1 o 0), `and`, `or`, `not`,
`a if condizione else b`, `level` (e `strength`): `dice(level, 4) + 2`. `validate` controlla le chiavi obbligatorie (`effect-invalid`) e le formule.

Chiavi valide per **ogni** effetto: `save` (`para|rod|petri|breath|spell`: il bersaglio puo' salvarsi), `annul` (il salvataggio annulla invece di
dimezzare), `unless_affected: [NOMI]` (non agisce se ha gia' uno di questi effetti; `already_to: target` avvisa lui), `players_only`, `hold_immune`,
`shielded_by`.

| `type` | chiavi (obbligatorie in **grassetto**) | cosa fa |
|---|---|---|
| `damage` | **`amount`**, `area` (tutti i nemici nella stanza), `to_hit`, `heat_blind`, `announce`, `heal_dying`; `element` e' della skill | danno, con resistenze e immunita' |
| `heal` | **`amount`**, `max_minus` | cura (messaggio `heal`) |
| `affect` | **`name`**, **`duration`** (tick), `apply: {ac, hitroll, damroll, saving_*, strength...}`, `join`, `not_fighting`, `position`, `alignment` | effetto temporaneo con modificatori; `name` libero (messaggio `wear_off`) |
| `restore` | **`stat`** (`mana`\|`move`), **`amount`** | ridona mana o movimento |
| `summon` | `mobs` / `mob_range: [a, b]` / `by_level: [[livello max, vnum]...]`, `count`, `duration`, `outdoors`, `cooldown: {name, ...}` | evoca mob che seguono chi lancia (i prototipi devono esistere) |
| `charm` | `kind` (`person`, `monster`, `veggie`, `animal_friendship`) | affascina il bersaglio |
| `poison` | **`duration`** | avvelena |
| `remove_affect` | **`names`**, `alignment` | toglie gli effetti nominati |
| `cure_poison` | — | toglie il veleno |
| `object_flag` | **`flag`**, `weight_factor`, `unless` | solo su oggetti: mette un flag all'istanza (bless) |
| `object_flags` / `object_unflags` | **`flags`**, `weapon_die` | solo su oggetti: mette / toglie piu' flag (curse / remove curse) |

Tutto il resto (teletrasporto, evocazioni particolari, effetti sul mondo) e' un `handler` Python.

## Vocabolario delle azioni (`action:` delle skill)

Una skill con `action:` e' un comando d'azione: la esegue un comando `type: skill` di `commands/*.yaml` (`skill/actions.py`). Il bersaglio e'
la creatura nominata o, senza parola, chi combatte con chi agisce. I campi, nell'ordine in cui contano:

| Campo | Cosa fa |
|---|---|
| `peaceful` | `true`: prima di tutto, nelle stanze `PEACEFUL` rifiuta con `fight.skill.peaceful` (anche gli immortali) |
| `ability` | la capacita' di classe richiesta (`abilities:` della classe; un mob non la ha): senza, `fight.skill.wrong_class` |
| `no_target` | il testo se non c'e' bersaglio (default `fight.skill.no_target`) |
| `self_target` | il testo se il bersaglio e' chi agisce (default `fight.skill.self`); `null` toglie questo controllo, che si scrive allora fra i `checks` col fatto `self` nell'ordine voluto |
| `checks` | lista di `{if: formula, say: chiave}`: il primo vero manda `say` a chi agisce (con `{target}`, il nome della vittima) e ferma tutto. `say` e' una chiave dei cataloghi (`fight.skill.no_space`) o un testo della skill (`skill:<id>.<chiave>`); lo stesso vale per `no_target` e `self_target` |
| `before` | passi eseguiti dopo i controlli e prima del tiro (es. `{type: message, key: leap}`) |
| `roll` | il tiro (formula): l'azione **fallisce** se supera la percentuale imparata (al massimo 100; un immortale ha 100) |
| `success`, `failure` | i passi dell'esito, in ordine; ognuno con `if: formula` facoltativo |

| Passo (`type`) | Campi | Cosa fa |
|---|---|---|
| `damage` | **`amount`** (formula), `to_hit` | un colpo fisico di chi agisce, con i testi del colpo (`dam_message`) e le resistenze; anche `0` fa iniziare il combattimento. Con `to_hit: true` prima si tira per colpire (`HitOrMiss`): se manca il danno e' 0 |
| `message` | **`key`** | manda `player.<key>` a chi agisce, `target.<key>` alla vittima e `room.<key>` agli altri (quelli che `messages:` ha) |
| `position` | **`position`** (`SITTING`...), `who` | cambia la posizione di chi agisce (default) o della vittima (`who: victim`) |
| `update_pos` | `who` | la posizione segue i punti ferita (chi e' sopra 0 si rialza, sotto e' stordito...) |
| `wait` | **`pulses`** (formula), `who` | l'attesa prima di un'altra azione (`WAIT_STATE`): `pulse` e' un round |
| `learn` | **`cap`** | si impara dall'errore fino a `cap` (`learn_from_mistake`) |
| `mana` | **`amount`** (formula), `who` | spende mana, mai sotto zero |
| `affect` | **`name`**, **`duration`** (formula, tick), `who` | mette un effetto **senza modificatori** (`BERSERK`); se servono modificatori, tiri salvezza o testi di fine e' una magia con gli `effects:` |

Le formule sono quelle degli `effects`; i nomi che leggono sono i fatti dell'azione, calcolati quando servono (vero = 1):

| Nome | Valore |
|---|---|
| `level`, `victim_level` | livello piu' alto di chi agisce, della vittima |
| `immortal` | chi agisce e' un immortale |
| `pulse` | i pulse di un round di combattimento |
| `mounted`, `victim_mounted` | cavalca |
| `attackers`, `victim_attackers` | quanti lo stanno combattendo |
| `victim_ac` | la classe d'armatura della vittima (`GET_AC`) |
| `victim_reaction` | il bonus di reazione della Destrezza della vittima (`dex_app[].reaction`) |
| `victim_awake`, `victim_alive` | la vittima e' sveglia, e' viva |
| `too_big` | la vittima e' un mob `HUGE` e chi agisce non e' un gigante |
| `peaceful` | la stanza di chi agisce e' `PEACEFUL` (anche per un immortale) |
| `self` | il bersaglio e' chi agisce (con `self_target: null`) |
| `fighting` | chi agisce sta combattendo |
| `position` e i nomi delle posizioni (`SITTING`, `STANDING`...) | la posizione di chi agisce: `position > SITTING` |
| `affected_<effetto>` | chi agisce ha quell'effetto (`affected_berserk`; maiuscole o minuscole) |
| il nome di una classe (`monk`, `barbarian`...) | il livello di chi agisce in quella classe, 0 se non la ha |

Esempi di serie: `skills/kick.yaml` (`level if monk or barbarian else level // 2`, `1 if not victim_awake else ...`), `skills/bash.yaml`,
`skills/spring_leap.yaml` (`self_target: null`, `before`, `to_hit`, `update_pos`) e `skills/berserk.yaml` (`peaceful`, `affected_berserk`, `mana`,
`affect`). `pachimud validate` controlla lo schema (passi e campi sconosciuti, con file e riga), le formule e i nomi (`action-invalid`), i testi
dei passi `message`, dei `say`, di `no_target` e di `self_target` (`action-message-missing`) e che un comando `type: skill` nomini una skill con
`action:` (`command-skill-missing`).

## Trigger: eventi, condizioni e azioni (riassunto)

Il riferimento completo e' `docs/trigger.md`.

- **Eventi** (`type`): mob `speech greet give random death fight hitprcnt act tell bribe all_greet entry command init reset hour listen exit`;
  oggetto `get drop wear wield throw remove put give random init reset greet exit listen fight fightwashit ocommand`; stanza
  `enter exit speech random init reset hour listen open rcommand`.
- **Condizioni** (`if:`): `chance level hp sex race class carries is_player is_fighting has_effect vnum time is_night var sameroom cansee ispresent
  isimmort inroom position alignment gold mana move hit_points name text quest or who` e le funzioni sul mondo (`mobexists objexists mobinroom ovnumhere
  pcinzone pcinroom isweather stat hasmonoclass isresistant isimmune ifsaves ...`).
- **Azioni**: qualunque comando del mob, `mpecho mpechoat mpechoaround mpechozone mpechoworld mpasound`, i comandi MP (`mptransfer mpgoto mpat mpload
  mppurge mpkill mpforce mpset mpunset mpadd mpdamage mpheal mpgiveexp mpgivemoney mpcast mpscast block mpopen mpclose mpcommand mpquest ...`) e
  `if/then/else` annidati. Variabili `$n $i $t $o $r $R ...`, `${nome}` per le variabili di stato.
- Condizioni e azioni **si aggiungono da Python** con `@trigger_condition("nome")` e `@trigger_action("nome")` (`pachimud.api`; nomi diversi da quelli
  di serie, riconosciuti da `validate`): vedi "Condizioni e azioni scritte in Python" in `docs/trigger.md` e `examples/pacco_esempio/pacco_esempio/triggers.py`.

## Punti di estensione, in sintesi

| Cosa | Dove | Come |
|---|---|---|
| classi, razze, skill, tabelle, zone, testi | `extra_definition_paths` | file YAML in strati, `extends` per fondere |
| cataloghi dei messaggi | `locales/<lingua>/*.yaml` | chiavi nuove o sostitutive, per lingua |
| effetto di magia | skill `handler:` | `@spell_handler` o `pacchetto.modulo:funzione` |
| magia su oggetto | skill `object_handler:` | `@object_handler` |
| procedure speciali | campo `spec:`, e `triggers:` delle spec dei mob in `tables/specs.yaml` | `@mob_special`, `@object_special`, `@room_special`; descrizione e alias in `tables/specs.yaml` |
| flag, obiettivi, equipaggiamento, tipi d'attacco | `tables/*.yaml` di un pacchetto o dei contenuti | voci nuove o ridefinite, `-voce: ~` per toglierle, `+lista`/`-lista` (`docs/contenuti.md`, «Cataloghi del nucleo») |
| comandi | `extensions` / entry point | `@command`; senza Python `type: toggle\|move\|position\|text\|skill` in `definitions/commands/` |
| abilita' di combattimento semplici | skill `action:` + comando `type: skill` | YAML (vocabolario delle azioni) |
| alias e metadati dei comandi | `commands/*.yaml` di un pacchetto o dei contenuti | `aliases`, `+aliases`, `lang_aliases`, `shortcuts`, `min_level`, `min_position`, `waits` (sovrascrivono il decoratore) |
| condizioni e azioni dei trigger | `extensions` / entry point | `@trigger_condition`, `@trigger_action` |
| contenuti dell'estensione | attributo `definitions_path` del modulo | cartelle YAML aggiunte da sole agli strati |
| stato per personaggio | `extensions` | `character_state("nome", Modello)` + `CharacterExt`, `ch.ext["nome"]` (tabella `ext_<nome>`) |
| intercettare i comandi | `extensions` | `@command_interceptor` (`command/registry.py`) |
| soffi dei mob | `breath:` | registro `fight/breath.py` |
| scripting | `triggers:` / `scripts:` | YAML (`docs/trigger.md`) e, per la logica nuova, condizioni/azioni Python |
| ricarica del codice | livectl `content.reload` `kind: extensions` | reimporta i moduli delle estensioni, tutto o niente |
| controllo | `pachimud validate [--strict]` | carica anche le estensioni |

## Limiti noti (cosa richiede ancora il core)

Annotati scrivendo il pacchetto di esempio e non ancora risolti (classi, `class_choices`, `class_max_level`, API pubblica, contenuti delle estensioni,
registri e condizioni dei trigger non sono piu' un limite: vedi le sezioni dedicate):

1. **Ricarica a caldo del codice**: `content.reload` con `kind: extensions` reimporta i moduli delle estensioni e riregistra (tutto o niente). Non
   ricarica i moduli di PachiMud, le librerie che l'estensione importa, ne' le istanze vive di classi definite dall'estensione; una registrazione
   tolta dal sorgente sparisce, ma i dati gia' calcolati (per esempio una skill che puntava a un handler tolto) vanno ricaricati con `kind: skills`.
