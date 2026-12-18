# Abilita' di combattimento in YAML (F11.12 punto 4, F12.1)

Le abilita' d'azione (`kick`, `bash`...) erano comandi Python in `command/fight_skills.py`, `class_skills.py`, `thief_skills.py`,
`field_skills.py` e `psi_skills.py` (poi spostato in `extras/psionic/commands.py`). Questo documento e' la **misura** fatta prima di spostarle: per ognuna dice se si esprime con un
vocabolario piccolo e chiaro (gruppo **a**) o se resta in Python perche' ha regole proprie (gruppo **b**).

Il criterio: un'abilita' e' del gruppo **a** se e' "chi combatte con me (o l'argomento) + controlli che rifiutano con un messaggio + un tiro
contro la percentuale imparata + una lista di esiti fra danno, posizione, attesa, apprendimento e messaggi". Tutto cio' che cerca altre
creature, tocca oggetti o porte, cambia chi combatte chi, ha tabelle proprie o sceglie fra molti esiti resta Python: scriverlo in YAML
vorrebbe dire un linguaggio di programmazione, non un vocabolario.

## Gruppo a: in YAML

| Abilita' | Stato | Note |
|---|---|---|
| `kick` | migrata | tiro `10 - CA/10 + d101` (1 contro chi dorme), danno = livello (meta' se non monaco o barbaro), attesa 1,5 o 3 round |
| `bash` | migrata | tiro `d101 + reazione*10` (+5 per livello oltre il 12 della vittima), chi sbaglia cade, chi riesce butta a terra |
| `springleap` | migrata (F12.1) | `skills/spring_leap.yaml`: stanza pacifica prima della classe, testi propri per "a chi?" e "contro te stesso" (dopo il controllo "seduto e in combattimento", con il fatto `self`), lo slancio annunciato prima del tiro (`before`), calcio da meta' livello solo se colpisce (`to_hit`), ci si rialza (`position` + `update_pos`) |
| `berserk` | migrata (F12.1) | `skills/berserk.yaml`: stanza pacifica prima della classe, "furia gia' attiva" (`affected_berserk`), 15 di mana (`mana`), l'effetto `BERSERK` senza modificatori (`affect`), tiro `number(0, 101)`; precisione e danno della furia restano in `fight/combat.py` (`thac0`, `damage`) |

## Gruppo b: restano in Python (con un handler)

| Abilita' | Modulo | Perche' resta Python |
|---|---|---|
| `backstab` | fight_skills | arma da punta richiesta (`weapon_type`), la vittima puo' accorgersi (`avoid back attack`, un suo tiro che fa iniziare lo scontro), bonus di conoscenza del tipo di creatura (`consider <tipo>`), colpo d'arma con moltiplicatore dalla tabella per livello da ladro, esito diverso contro chi dorme |
| `rescue` | fight_skills | cerca chi combatte il compagno e scambia gli avversari fra tre creature |
| `assist` | fight_skills | non ha tiro ne' percentuale: attacca il nemico di un altro, l'attesa va all'aiutato |
| `disarm` | class_skills | due comandi in uno (senza avversario disinnesca trappole con `remove_trap`); toglie l'arma impugnata e la posa a terra; tiro con la Destrezza di tutti e due e la capacita' `martial_arts` (il monaco) |
| `doorbash` | class_skills | il bersaglio e' una porta: direzione, `PICKPROOF`, spostamento nella stanza accanto, danno a se' |
| `feign` | class_skills | ferma tutti i combattimenti contro chi finge, puo' nascondere, impara a modo suo (+1 senza `learn_from_mistake`) |
| `bellow` | class_skills | ad area, con un esito diverso per ogni presente (tiro salvezza, stordisce o fa fuggire), mana |
| `quivering` | class_skills | una volta alla settimana, solo umanoidi, uccide in un colpo se l'avversario non e' piu' forte |
| `heroic` | class_skills | cerca nel gruppo chi e' attaccato e ne prende il posto; cambia l'allineamento |
| `blessing` | class_skills | una scala di magie lanciate gratis secondo un punteggio (allineamento, gruppo) |
| `layhands` | class_skills | cura in base al livello da paladino e all'allineamento del bersaglio |
| `warcry` | class_skills | tabella sulla differenza di livello, paralisi, tiro salvezza che dimezza, allineamento richiesto |
| `sneak`, `hide` | thief_skills | non sono azioni contro qualcuno: stato di chi le usa, bonus di Destrezza, regole di classe in dati (`hide`, `thievery`, `outdoors_only`) e di stanza |
| `steal` | thief_skills | monete o oggetti (inventario o indossati), peso trasportabile, chi scopre il furto attacca, allineamento |
| `swim`, `sign`, `carve`, `tan`, `disguise` | field_skills | fuori dal combattimento: acqua, testo storpiato, oggetti creati da un cadavere, memoria dei mob |
| abilita' psioniche (`doorway`, `portal`, `summon`, `scry`, `canibalize`, `blast`, `hypnotize`, `adrenalize`, `meditate`, `flame`, `aura`, `great`, `psinvis`, `shield`, `esp`) | psionic | hanno un'altra forma: la guardia comune (classe psionica, `feeblemind`, mana con meta' perso se fallisce); viaggi e bersagli nel mondo, tabella di potenza (`blast`), fascino (`hypnotize`). Quelle che mettono un effetto su di se' (`flame`, `shield`, `esp`, `psinvis`) si potranno dichiarare con gli `effects:` delle magie quando servira' quella guardia, non con il vocabolario delle azioni |

## Cose viste misurando

- Alla migrazione `kick` e `bash` non controllavano la stanza
  `PEACEFUL` e la fotografia lo registrava cosi'. Ora hanno `peaceful: true` nel loro YAML (come `springleap` e `berserk`): in una stanza
  pacifica rifiutano con `fight.skill.peaceful`, senza attese, apprendimento ne' caduta; la fotografia e' stata rifatta e cambiano solo gli
  scenari `peaceful` di `kick` e `bash`.

## Vocabolario aggiunto e numeri

Il vocabolario (`action:` delle skill, descritto in `docs/estendere.md`, «Vocabolario delle azioni») e' quello che servono `kick` e `bash`, niente
di piu': `ability`, `checks` (`if` + `say`), `roll`, `success`/`failure` con cinque passi (`damage`, `message`, `position`, `wait`, `learn`) e 14
fatti (`level`, `victim_level`, `immortal`, `pulse`, `mounted`, `victim_mounted`, `attackers`, `victim_attackers`, `victim_ac`, `victim_reaction`,
`victim_awake`, `victim_alive`, `too_big`, `peaceful`) piu' i livelli per classe. Le formule hanno guadagnato confronti, `and`/`or`/`not` e
`a if c else b` (valgono anche negli `effects:`). Il comando e' un comando dichiarato `type: skill` (`definitions/commands/fight.yaml`), quindi
alias, posizione minima e attese restano dove sono gli altri comandi.

F12.1 ha aggiunto solo quello che servono `springleap` e `berserk`:

| Aggiunta | Dove | Per |
|---|---|---|
| `peaceful: true` | `action:` | la stanza `PEACEFUL` rifiuta prima di tutto, anche prima della classe |
| `no_target`, `self_target` | `action:` | i testi propri per "a chi?" e "contro te stesso"; `self_target: null` sposta il secondo fra i `checks` (fatto `self`) |
| `before` | `action:` | passi dopo i controlli e prima del tiro (lo slancio annunciato) |
| `to_hit` | passo `damage` | il calcio fa danno solo se colpisce (`HitOrMiss`, come `to_hit` degli `effects`) |
| `update_pos` | passo | la posizione segue i punti ferita |
| `mana` | passo | il mana speso, mai sotto zero |
| `affect` (`name`, `duration`) | passo | un effetto senza modificatori (per i modificatori ci sono gli `effects:` delle magie) |
| `self`, `fighting`, `position`, `SITTING`..., `affected_<effetto>` | fatti | "seduto e in combattimento", "contro te stesso", "furia gia' attiva" |

| | Prima | Dopo |
|---|---|---|
| righe dei cinque moduli Python delle abilita' | 1690 | 1633 (`fight_skills.py` 216 -> 159); dopo F12.1 1554 (`class_skills.py` 518 -> 439) |
| motore nuovo | - | `skill/actions.py` 126 righe (170 dopo F12.1); ~60 di schema (`loader_skill.py`, ~85 dopo F12.1), ~40 di `expr.py`, ~50 di controlli in `validate` |
| abilita' in YAML | 0 | 4 di serie (`kick`, `bash`, `springleap`, `berserk`) + `spinta` del pacchetto di esempio |

Il comportamento e' fissato dalla fotografia `tests/skill_action_snapshot.py` (`tests/data/skill_actions.json.gz`, 2232 casi: le quattro
abilita', due lingue, tre tiri, tre percentuali, 31 situazioni, con mana ed effetti), presa prima di ogni spostamento e identica dopo.

## Regole di classe in dati (F12.1 B)

Le abilita' sopra controllano la capacita' della classe (`ability`), ma 28 regole di dettaglio sparse nel codice guardavano ancora gli id
delle classi di serie (monaco, ladro, barbaro, ranger, paladino...). Ora sono capacita' (`abilities:`) o campi della classe: l'elenco
completo, con i valori di serie, e' in `docs/estendere.md` («una classe», «Regole della classe»). Una classe di un pacchetto le ottiene
scrivendole nel suo YAML (il bardo di `examples/pacco_esempio`: `hide`, `scrolls`, `poses: thief`, `hunt_multiplier: 2`).

| | Prima | Dopo |
|---|---|---|
| punti del codice che decidevano con un id di classe | 28 regole in 20 moduli | 0 (restano solo quelli in «Limiti noti» di `docs/estendere.md`) |
| capacita' del motore | 18 | 29 (`martial_arts`, `hide`, `thievery`, `tan`, `first_aid`, `ambidextrous`, `shuns_magic`, `scrolls`, `prayer`, `arcane`, `psionic`) |
| campi della classe nuovi | - | 12 (`attacks`, `to_hit_bonus`, `hold_immune_level`, `affects`, `affects_min_alignment`, `faith`, `outdoors_only`, `hunt_multiplier`, `tan_bonus`, `poses`, `poverty_below`, `rent_max_items`) |
| righe dei moduli delle regole | 6191 | 6213 (stessa logica, letta dai dati; il resto e' docstring) |
| schema, capacita' e controlli | 1465 | 1571 (`loader_class.py` 101 -> 166, `validate.py` +34) |

Il comportamento e' fissato dalla fotografia `tests/class_rule_snapshot.py` (`tests/data/class_rules.json.gz`: 28 regole, 11 classi da
sole e le 21 combinazioni ammesse dalle razze, livelli diversi per classe), presa prima dello spostamento e identica dopo; anche la
fotografia delle tabelle (`tests/table_snapshot.py`) resta identica.
