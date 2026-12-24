# Registro delle modifiche

Tutte le modifiche rilevanti di PachiMud stanno in questo file. Il formato segue [Keep a Changelog](https://keepachangelog.com/it-IT/1.1.0/)
e il progetto usa il [Versionamento Semantico](https://semver.org/lang/it/) (`MAGGIORE.MINORE.CORREZIONE`). La versione ha una sola fonte,
`version` in `pyproject.toml`; come si fa un rilascio: `docs/rilascio.md`.

## Politica di versione

PachiMud e' un motore: chi gestisce un server dipende dai suoi contenuti YAML, dalle sue estensioni, dal suo database e dalla sua
configurazione, non solo dal codice. Per questo un cambiamento e' **incompatibile** quando obbliga chi aggiorna a cambiare qualcosa di
suo in una di queste interfacce pubbliche:

- **schema dei contenuti YAML** (`definitions/` e strati aggiuntivi): un campo tolto o rinominato, un significato o un default che
  cambia, un valore prima valido che `pachimud validate` ora rifiuta, la struttura delle cartelle, le chiavi dei cataloghi `locales/`
  che i contenuti usano, i JSON Schema generati (`pachimud json-schema`);
- **API delle estensioni**: `pachimud.api`, i decoratori e i registri che espone, l'entry point `pachimud.extensions`, `definitions_path`,
  `character_state`; il resto dei moduli `pachimud.*` e' interno e puo' cambiare senza preavviso (`docs/estendere.md`);
- **schema del database e migrazioni**: una migrazione che perde dati o chiede un intervento a mano. Ogni cambiamento dello schema
  arriva con una migrazione alembic applicata da `pachimud db upgrade`; il downgrade c'e' ma non e' garantito senza perdite;
- **configurazione `pachimud.yaml`**: una chiave tolta o rinominata, un default che cambia il comportamento (sicurezza, salvataggi,
  porte);
- **protocolli e interfacce di macchina**: il canale live `livectl` (comandi, parametri, risposte, classi `read`/`write`), i pacchetti
  e i campi GMCP, i campi MSSP, il formato di `pachimud validate --json`, i comandi e le opzioni della riga di comando, i codici
  d'uscita di `pachimud serve` (0, 1, 75) e le chiavi della riga `Metriche:` del log.

Non sono cambiamenti incompatibili le correzioni delle regole di gioco, i testi dei messaggi e del log, i numeri
delle prestazioni.

**Fino alla 1.0** l'interfaccia non e' ancora stabile: una versione **minore** (`0.2.0`) puo' contenere cambiamenti incompatibili, e li
elenca in una sezione «Note di migrazione» con cosa fare; una **correzione** (`0.1.1`) contiene solo cambiamenti compatibili. Dalla 1.0 i
cambiamenti incompatibili arrivano solo con una versione maggiore. In ogni versione: backup e `pachimud db upgrade` prima di avviare
(`docs/gestione-server.md`, «Aggiornare a una nuova versione»).

## [Non rilasciato]

### Aggiunto

- **Pacchetto `pachimud.packs.base`**: il minimo da giocare (razze `human`, `elf`, `dwarf`, `halfling`; classi `warrior`, `cleric`, `mage`, `thief`; 50 skill e magie essenziali; comandi `bash` e `kick`). `pachimud.packs.classic` lo comprende e aggiunge le altre classi, razze, skill, i social e le zone di prototipi: il contenuto che si carica con `classic` e' lo stesso di prima. `definitions_path` di classic diventa una lista e `extensions.definitions_paths` non ripete uno strato gia' trovato, cosi' si possono elencare tutti e due i pacchetti. `pachimud new world` scrive `extensions: [pachimud.packs.base]` (prima `classic`); `pachimud.yaml.example` e il template Docker restano su `classic`.
- **`mv`/`maxmv` in `Char.Vitals`**: ripetono `ep`/`maxep` (il movimento) col nome che legge la barra MV di `mudlet-base-ui`.
- **Reset con `count`**: ogni voce di `mobs`, `objects`, `inventory` e `contains` dei `resets*.yaml` accetta `count: N` (minimo 1, default 1), come ripetere la
  voce N volte con gli stessi tetti (`max_existing`, `room_limit`, `repop_percent`): dieci topi o dieci spade in una stanza con una riga. `reset-max-low` conta
  le copie di `count`. Dall'editor web (repo separato) non ancora.

### Cambiato

- **PachiMudLet: pannello e chat**: il pannello (prima una finestra utente agganciata a destra, che finiva stretta e vuota sotto l'interfaccia di serie) e la chat
  sono ora una `MiniConsole` in un contenitore spostabile di Mudlet (`lua/35-window.lua`): il pannello a sinistra, la chat a destra solo senza `mudlet-base-ui`
  (che ha gia' la sua sezione CHAT dallo stesso `Comm.Channel.Text`). Il pannello ha in piu' orario e cielo (`World.Clock`, `World.Sky`), persone nella stanza
  (`Room.Players`), combattimento (`Combat.Status`, `Combat.Share`), abilita' (`Char.Skills`) e il contenuto dei contenitori sotto l'inventario
  (`Char.Items.Contents`); le richieste si ripetono quando il personaggio entra in gioco (`Char.Skills` non si puo' chiedere prima del login). Le barre
  si adattano anche ai pannelli a sinistra. Il pacchetto si dichiara uno script di mapping (`mudlet.mapper_script`), cosi' Mudlet non propone «Nessun script di
  mapping trovato» dopo che il mapper generico e' stato tolto (non riprodotto in un Mudlet di prova: li' il flag era gia' vero).
- **Esperienza al prossimo livello negativa**: `score`, il prompt `%x`, `Char.Status.next_xp` e la riga di stato di PachiMudLet mostrano la differenza grezza, come LeU: dopo aver superato la soglia del livello successivo l'esperienza continua ad accumularsi (fino a un punto sotto il livello dopo, come prima) e quella che «manca» va in negativo, invece di restare a 0 (`BaseClass.exp_to_next_level`). Resta 0 senza classe o al livello massimo. `Char.Vitals.nl` resta limitato a 0-100.
- **GMCP, incompatibile**: `Room.Info` usa i nomi dei MUD IRE (`num`, `area`, `environment`, `details`, `exits`, nuovo `doors`) al posto di `vnum`, `zone`,
  `terrain`; le porte segrete chiuse non compaiono piu' in `exits` (come nel testo della stanza). `Char.Status` aggiunge `max_level`, `position`,
  `alignment`, `armor_class`, `hitroll`, `damroll`, `hunger`, `thirst`, `drunk`. Nuovo `Core.Goodbye` (una frase nella lingua del giocatore, come lo standard IRE) prima di chiudere la connessione; `Core.Ping` risponde e `Core.KeepAlive` si accetta; il router accetta un corpo scalare (arriva come `{"value": ...}`).
  `Char.Vitals.Get`, `Char.Status.Get` e `Room.Info.Get` rimandano lo stato. Il client web
  (`pachimudweb`) legge ancora i nomi vecchi.
- **GMCP, incompatibile**: tolto del tutto il set del client grafico italiano (`Char.Base`, `Char.Eq`, `Char.Inv`, `Char.Affects`, `Char.Groups`, `Char.Dpm`,
  `Char.Death`, `Char.Sri`, `Char.Stats`, `Char.Look`, `Room.Chars`, `Room.Objs`, `Shop.Objs`, `MP.Event`, `Config.Layout`, `World.Time`, `World.Weather`) e
  la tabella `tables/gmcp.yaml` (con il suo controllo in `validate` e lo schema `table-gmcp.json`): nessun client lo usava. Il giro del server
  (`Ticker.gmcp`) ora manda a ogni client i pacchetti che ha chiesto (`Char.Vitals`, `Char.Status`, `Room.Info`, quelli delle estensioni) solo quando
  cambiano, e non piu' solo i vitali a ogni tick. `Char.Vitals` chiama il movimento `ep`/`maxep` (era `mvs`/`maxmvs`) e aggiunge `nl` (percentuale
  verso il livello successivo); `Char.Died {corpse}` sostituisce `Char.Death`. Nuovi: `Char.Name`, `Char.Info`, `Char.Attributes`, `Char.Resistances`, `World.Clock`, `World.Sky`,
  `Room.WrongDir`, `Comm.Channel.Text` e `Comm.Channel.List` (standard IRE, `docs/gmcp.md`); solo i pacchetti leggeri (`Char.Name/Info/Vitals/Status`, `Room.Info`) arrivano a chi chiede
  `Char` o `Room`, gli altri vanno nominati. Nuovi anche `Char.Items` (inventario, stanza, contenitori: `List`, `Add`, `Update`, `Remove`, forma IRE con in piu'
  `vnum`, `type`, `wear`, `weight`, `condition`, `flags`), `Char.Equipment` (tutti gli slot, `Update` per quello cambiato) `Shop.List` (a ogni `list`), `Char.Effects` (effetti attivi, `List/Add/Update/Remove`) e `Char.Skills` (gruppi, elenco e scheda delle abilita' conosciute, su `Char.Skills.Get`), `Room.Players` (`Room.AddPlayer`/`Room.RemovePlayer`, i mostri in `Char.Items` `room` con `attrib` `m`), `Group.List`, `Combat.Status` e `Combat.Share`. I pacchetti delle estensioni cambiano nomi e valori: `Clan.War` (`active`, `state` `none|offer|scheduled|active`, `clan`, `opponent`, `score`, `opponent_score`, `minutes`), `Clan.Joust` (`stage` `none|offer|prepare|fight`, `standing`...), `Wild.Info` (`in_wild`, `sector`, `cell`) e `Invasion.Info` (`active`, `upcoming`); le chiavi `gmcp_states` e `gmcp_stages` di `tables/clanwar.yaml` e `tables/joust.yaml` non esistono piu' (un mondo che le ridefinisce fallisce `validate`). L'API delle estensioni resta: `gmcp_package` e `vitals_field` valgono per tutti i client
  (prima solo per quello italiano).
- `pachimud serve` si ferma con una riga e l'uscita 1 se il database non c'e' (un file SQLite non viene piu' creato vuoto dall'avvio), e' vuoto (`pachimud db init`) o ha uno schema di un'altra versione (`pachimud db upgrade`), invece di partire con una pagina di errori SQL; lo stesso se la zona di `start_room` non si carica (prima un traceback); il messaggio di configurazione mancante rimanda a `pachimud new world`, non a `pachimud.yaml.example` (che il pacchetto non porta).
- I residui del passo 4 passano nei file: le parole di `Clan.War.stato` e `Clan.Joust.fase` (`gmcp_states` in `tables/clanwar.yaml`, `gmcp_stages` in `tables/joust.yaml`), le parole con cui si sale su un mezzo (`words.transport.<tipo>` in `words.yaml`, non piu' `KEYWORDS`), il prompt di sistema del dialogo degli NPC e il nome della lingua (`dialogue.system_prompt`, `dialogue.language_name` in `locales/<lingua>/dialogue.yaml`). Tolti `CORPSE_PREFIX` e il ripiego sui cadaveri salvati fino alla 0.1.4 (`ration`, `mpmovecorpse`: il nome sta sempre in `state["of"]`). Restano in Python i vocabolari dei trigger (parole del linguaggio degli script, lette senza una lingua). Un mondo con `tables/clanwar.yaml` o `tables/joust.yaml` completo deve avere le nuove voci.
- In `command/` il margine di livelli dei maestri (`balance.skills.teacher_margin`), la lunghezza del nome di una cavalcatura (`limits.mount_name_max`), la scala dei rari del receptionist (`presentation.reception.rare`) e il numero 24 delle condizioni (`character.max_condition`, in `quaff` e `restore`) passano ai file di bilanciamento; i numeri di `steal` (monete rubate, perdita di allineamento), `ration` (mana), `disguise` e `first_aid` (durate) sono nel `params:` del YAML di ogni abilità. `validate` controlla anche la nuova scala.
- I numeri propri di alcune magie (danno massimo di `harm`, soglie di `pword kill` e `pword blind`, livelli di `earthquake`, `scare`, `fear`, margini e prova dell'arcano del fascino, durate di `slow poison`, `protection from evil group`, `animal friendship` e `conjure elemental`, perdita di allineamento e danno di `energy drain`, ore di `light`, livello di `dispel magic` sugli oggetti, limiti di `green slime`, livello del bonus di `golem`) passano da numeri scritti in `skill/` al blocco `params:` del YAML di ogni magia, letti con `LoaderSkill.param`. Chi sostituisce una di queste magie deve riscrivere anche i `params`.
- Il costo di mana del soffio dei mob (`breath_cost`) non ha più un default scritto nel modello: se il YAML del mob non lo dice vale `balance.combat.breath_cost`; le soglie di rarità degli oggetti (`balance.objects.rare_rent`, `legendary_rent`) e il livello minimo di serie per cancellare un messaggio di una bacheca (`balance.levels.low_immortal`) passano ai file di bilanciamento. Lo schema `mobs.json` ora dà `breath_cost` come facoltativo.
- In `extras/psionic` costi di mana e di fallimento, attese, durate, margini e soglie dei poteri (`doorway`, `portal`, `summon`, `canibalize`, `flame`, `aura`, `great`, `blast`, `hypnotize`, `scry`, `psinvis`, `adrenalize`, `meditate`, `shield`, `esp`, `cell_adjustment`) sono nel blocco `params:` del YAML di ogni abilità e i comandi li leggono con `skill_param`; il tetto di apprendimento dagli errori è quello comune (`learn_cap`). Restano in Python le formule di `blast` (potenza e tabella dei danni). Le soglie del SIGNORE DELLA GUERRA (`warlord_total`, `warlord_single`) stanno in `tables/clanwar.yaml` e il necromante usa `balance.character.max_condition` per il banchetto nero.
- In `command/` il peso dei mob in `consider` (`balance.mobs.bonus_*`) e le percentuali oltre cui stima attacchi, danno e tiro per colpire (`presentation.consider.detail_*`, `max_percent`), il titolo più lungo accettato (`limits.title_input_max`), il primo prompt numerato solo per gli immortali (`presentation.prompt.immortal_from`) e il livello dell'obiettivo della cassetta di sicurezza (`bank.box_objective_level`) passano ai file `balance.yaml` e `presentation.yaml`; il grado di `who` per i mortali usa la stessa categoria del resto del gioco (`character/category.py`).
- Altezza e corporatura del `look` (`presentation.build`), le soglie di sazietà e ubriachezza di `eat`/`drink`/`sip` (`balance.character.satiated`, `tipsy`, `sloshed`), la capacità delle fiale (`objects.vial_capacity`), i limiti di `run` (`movement.run_*`), l'esperienza di `junk` per i novizi e il bonus di `pray` (`skills.junk_*`, `prayer_bonus`) passano da numeri scritti in `command/` ai file `balance.yaml` e `presentation.yaml`; `validate` controlla le due nuove scale.
- I numeri delle abilità di classe di `command/class_skills.py` (mana, margini e dadi del ruggito, costo e danno di `doorbash`, fattore del palmo vibrante, guadagno di allineamento di `heroic`, soglie della benedizione, moltiplicatore di `layhands`) sono nel blocco `params:` del YAML di ogni abilità (`skills/<id>.yaml`) e il comando li legge con `skill_param`; le soglie di allineamento (350) usano `balance.alignment.good`. Chi sostituisce queste abilità deve riscrivere anche i `params`.
- In `command/` il tetto con cui si impara dagli errori non è più scritto nelle abilità (90 o 95): vale quello di `combat.learn_caps` secondo il numero di classi, anche nelle soglie in linea di `swim`, `disguise`, `spy`, `feign_death` e `steal`. Nuova funzione `learn_cap(ch)` in `fight/combat.py`.
- In `character/`: monete, esperienza e massimali di partenza (`character.start_*`), il sedicesimo di esperienza sotto cui si perde un livello
  (`character.level_loss_divisor`), fame e sete iniziali (`max_condition`) e le soglie di allineamento di ego e oggetti `ANTI_*` (`alignment.good`/`evil`,
  prima 350/-350) vengono da `tables/balance.yaml`; gli obiettivi di livello usano `levels.adept` e `levels.max_mortal`.
- In `skill/`: la durata del fascino (`skills.follow_ticks`, `follow_charisma`, `follow_fallback`, in un'unica funzione `followers.charm_duration`
  prima ripetuta in due punti), i livelli di studio (`skills.study_levels`) e le soglie di allineamento (`alignment.good`/`evil`) e di grado
  (`levels.max_mortal`, `levels.saint`) che erano 350, -350, 51 e 53. `learn_from_mistake(ch, skill_id)` ora ha `cap` facoltativo: senza, vale solo il
  tetto di `combat.learn_caps`.
- Le regole numeriche di `fight/` passano nei file: `combat.hit_points` (soglie incapace/moribondo/morto), `combat.learn_caps` (tetto di
  `learn_from_mistake` per numero di classi), `combat.group_exp` (guadagno e finestra di livelli del gruppo), `combat.exp_penalty_level`,
  `combat.breath_min_damage`, `combat.breath_cost`, `objects.corpse_ticks_player`/`corpse_ticks_mob` e `levels.adept` (il livello 41 degli
  obiettivi `adept_*`, prima ripetuto in otto punti); in `tables/progression.yaml` `berserk_thac0`, `berserk_damage` (percentuale: ora si
  calcola con interi) e `group_exp_gap`. Non esistono piu' `PC_CORPSE_TICKS` e `NPC_CORPSE_TICKS` (`fight/corpse.py`): **incompatibile** per
  le estensioni che li importavano.
- Le mappe fisse dei danni stanno in `tables/balance.yaml`: `combat.elements`, `combat.attack_elements`, `combat.breath_protections`,
  `combat.breath_object_damage`, `combat.peaceful_damage`, `combat.trap_damage_kinds` e `character.no_ego_types`; `validate` ne controlla i nomi.
  Non esistono piu' `ELEMENTS`, `ATTACK_ELEMENTS` (`fight/immunity.py`), `PROTECTIONS`, `OBJECT_DAMAGE` (`fight/breath.py`) e `PEACEFUL_DAMAGE`
  (`fight/combat.py`): **incompatibile** per le estensioni che le importavano (`immunity.element_flag(element)` ritorna il `ResistanceFlags`).
- I sotto-comandi e i sinonimi dei comandi (`steed`, `mission`, `redit`, `treat`, `invasions`, `clanlevel`/`clantitle`, `set` si/no, `look` di una
  bacheca) stanno nei cataloghi `locales/<lingua>/words.yaml` (`words.<area>.<id>`, sinonimi separati da spazio), non piu' in tuple Python: il parser
  li accetta in tutte le lingue caricate (`Translator.words`/`pick`). `mission` capisce anche i nomi inglesi (`ask`, `complete`, `time`, `refuse`,
  `stats`, `list`, `buy`). Chi aggiunge una lingua traduce anche `words.yaml`. Non esistono piu' `SUBCOMMANDS`, `MISSION_WORDS`, `BOARD_WORDS`,
  `FILLER`, `MEAL_WORDS`, `DRINK_WORDS`, `YES`, `NO` (**incompatibile** per le estensioni che li importavano).
- La scala dei livelli sta in `balance.levels` (`tables/balance.yaml`: `max_mortal`, `creator`, `saint`, `demigod`, `implementor`, `max_immortal`): le
  costanti `MAX_MORT`, `LOW_IMMORTAL`, `CREATOR`, `SAINT`, `DEMIGOD`, `IMPLEMENTOR`, `MAX_IMMORT` di `character/saving.py` e `pachimud.api.IMPLEMENTOR`
  non ci sono piu' (**incompatibile** per le estensioni che le importavano: leggere `balance.levels.<nome>` a ogni uso, mai in un default all'import).
  I comandi di amministrazione di clan e rune (`clanfound`, `clandisband`, `clanglory`, `giverunes`, `runeobject`) non usano piu' `@requires_level`: il livello (59)
  e' `min_level` nel `commands/*.yaml` dell'estensione. La lunghezza dei nomi di account e personaggio e' in `balance.limits`
  (`account_name_min/max`, `character_name_min/max`) e i messaggi `login.account_invalid` e `character.name_invalid` hanno i segnaposto `{min}` e `{max}`.
  `_NO_TELEPORT` (trappola e teletrasporto) e `WARNING` (controlli di stile e di zona) sono definiti una volta sola.
- Il profilo del client grafico italiano (`server/gmcp/italian.py`) sta in `tables/gmcp.yaml`: le scale di allineamento, CA, bonus, stato e ora,
  l'usura, i nomi di lingue, posizioni, tipi di oggetto e resistenze, le lettere dei buff e le parole `si`/`no`. `validate` controlla l'ordine
  delle soglie e i nomi di posizioni, resistenze e tipi. Nel codice restano solo i nomi dei campi e i numeri del protocollo. Le armature al
  femminile ora si scrivono con `{o}` nel file (prima una regex cambiava `difeso`, `protetto`, `corazzato`; `indifeso` resta com'era).
- Una razza accetta `disabled: true` come una classe: uno strato la toglie (`races/human.yaml` con `race_id` e `disabled`). I nomi di serie non sono piu' nel
  codice: la razza di chi ne ha una sconosciuta o nessuna e' `balance.character.fallback_race` (`validate` avvisa se non esiste; se manca vale la prima in
  ordine alfabetico) e quello che propongono i generatori (`mage`, `human`, stanza 3001) e' in `balance.scaffold`.
- Le soglie di presentazione stanno in una tabella nuova, `tables/presentation.yaml` (`consider`, `how_good`, `health`, `prompt`,
  `command_categories`, `report`): prima erano tuple in `consider.py`, `skills.py`, `explore.py`, `prompt.py`, `catalog.py` e `summary.py`.
  `validate` controlla l'ordine delle soglie, le categorie dei comandi e i testi di ogni gradino in ogni lingua. Il profilo GMCP italiano e' in `tables/gmcp.yaml`.
- I limiti di lunghezza e quantita' che erano costanti nei moduli stanno in `balance.limits` (tentativi, password e descrizione al collegamento, note e
  segnalazioni, titolo, alias, `who`, `help`, pagine, `track`, `show`, dialoghi con gli NPC, variabili e profondita' dei trigger); quelli del canale
  di controllo sono in `livectl` di `pachimud.yaml` (`hello_timeout`, `idle_timeout`, `rate_per_second`, `min_token`) e `security.max_tracked`
  vale anche per gli indirizzi con account creati (il costruttore di `Throttle` vuole `max_entries`).
- Le tabelle di gioco che stavano in Python sono in `tables/balance.yaml`: altezza e peso per taglia (`character.body_by_size`, `body_spread`),
  le categorie di `who` (`character.categories`), la rigenerazione per posizione (`character.regen_percent`), le parole dei discorsi non
  riusciti (`character.gibberish`), le soglie di `know alignment` (`alignment.steps`), i valori della locanda (`rent.ego_floor`,
  `restore_after_hours`, `clear_affects_after_hours`), i colori e il ritorno delle cavalcature (`mounts.colors`, `restore_seconds`), le soglie
  di rottura degli oggetti (`objects.blow_thresholds`), i comandi che il negoziante rifiuta (`shop.refused_attacks`, `refused_magic`), i tipi
  d'arma per colpire alle spalle (`combat.stab_weapon_types`) e gli avvisi di `shutdown` (`admin.countdown_marks`). L'elenco delle lingue
  parlate (`character.languages`) e' vuoto nel nucleo e lo porta `pachimud.packs.classic`; `validate` controlla taglie, posizioni, ordine delle
  soglie e l'abilita' `lang_<nome>` di ogni lingua.
- `start_room` non ha piu' un valore di serie (era 400001, la stanza della zona di prova): e' obbligatoria in `pachimud.yaml`, e senza la
  configurazione non si carica. L'ingresso del piano astrale non e' piu' la stanza 2701 scritta nel codice: e' `zone.astral_entrance` di
  `tables/balance.yaml`, vuoto nel nucleo (`astral_walk` dice che non si arriva), e `validate` controlla che la stanza esista. Un mondo con la
  stanza 2701 deve scrivere `zone: {astral_entrance: 2701}`.
- Il calendario (con la luna, le ore del giorno e le soglie della pressione) non e' piu' nel codice: ore, giorni, mesi e settimana, i mesi con una frase d'inizio, le stagioni, alba e tramonto per mese, i mesi
  caldi e quelli di bassa pressione stanno in `tables/calendar.yaml` (un mondo con l'anno di 12 mesi lo scrive li'). Il modello rifiuta un calendario
  incoerente e `validate` avvisa se mancano i testi `weather.months.N`, `weather.month.N` o `weather.weekdays.N`. `character.body.SECS_PER_YEAR`
  non c'e' piu': e' `calendar.secs_per_year`.
- I numeri di gioco che erano costanti nel codice (51: banca, posta, pensione, movimento, combattimento, mob, cavalcature, oggetti, missioni,
  negozi, zone, soglie d'allineamento, eta' iniziale, pratiche...) stanno in `tables/balance.yaml`, a gruppi (`bank`, `mail`, `rent`, `character`...),
  e un mondo li cambia scrivendo solo i campi che vuole. Le classi «pure» (guerriero, barbaro, ranger, paladino: obiettivo DURO E PURO) non sono
  piu' un elenco nel codice ma la capacita' di classe `pure`; la lista dei livelli di oggetti rari della pensione e' `rent.rare_items`.
  `command.stats.age_months` era una copia di `character.body.age_months` e non c'e' piu'. Chi importava queste costanti (`START_AGE`,
  `MAX_OWNED`, `SCRAP_TICKS`...) o `rent.max_limited` le legge da `balance`.
- Il nucleo non porta piu' nessuna skill: i 234 file di `skills/` (163 magie e 71 abilita') sono nel pacchetto
  `pachimud.packs.classic` (`src/pachimud/packs/classic/definitions/`), da accendere in `extensions` (lo fanno `pachimud.yaml.example`, il
  template Docker e `pachimud new world`). Con lui vanno quello che nomina le skill: i comandi `type: skill` (`kick`, `bash`, `berserk`,
  `springleap`) e i loro alias italiani, le `class_skills` di 15 razze, `equipment.skill_apply` e `balance.blessing_steps`. `validate` sul
  nucleo da solo non da' errori. Chi ha un `pachimud.yaml` con `extensions:` senza il pacchetto resta senza skill: va aggiunto.
- Nel pacchetto `pachimud.packs.classic` vanno anche 9 classi, 15 razze giocabili, i social (112, con gli alias italiani), le zone di
  prototipi `summons` e `survival`, `tables/polymorph.yaml` (nel nucleo la lista e' vuota) e `equipment.anti_classes`. Nel nucleo restano le
  29 razze dei mostri e un seme minimo per avviarsi: la classe `warrior` e la razza `human` (solo guerrieri; il pacchetto le estende con le
  altre classi e le competenze del ladro). Il nucleo da solo parte con un mondo (`pachimud new world`) ma senza social ne' skill. `hasmonoclass` riconosce i numeri e gli id delle classi di tutti
  gli strati applicati, non solo quelle di serie.

### Aggiunto

- GMCP: `Comm.Channel.Enable` (il client riaccende un canale spento) e `Comm.Channel.Players` (chi e' collegato e su quali canali), `enabled` in `Comm.Channel.List`;
  `Char.Defences` e `Char.Afflictions` nella forma dello standard IRE (lista nuda di `{name, desc}`, `Remove` con i nomi; gli effetti divisi per la magia che li mette, violenta o no). `SkillManager.affect_skill` ricorda le risposte. Il veleno (anche di un morso o di una trappola) conta come la magia `poison`, quindi e' un malanno. Nuovo `Comm.Channel.Disable` (spegne un canale come il comando che lo spegne) e `whisper`/`ask` passano da `Comm.Channel.Text` (`whisper <Nome>`, `ask <Nome>`).
- `tools/mudlet/pachimudlet/`: pacchetto di Mudlet per i giochi basati su PachiMud (barra con punti ferita, mana e movimento, righe di
  personaggio e stanza, mappa automatica da `Room.Info`, finestra con gruppo, effetti, equipaggiamento e inventario da `Group.List`,
  `Char.Effects`, `Char.Equipment`, `Char.Items`). Usa solo pacchetti GMCP generici; `build.py` genera il `.mpackage` dai sorgenti Lua. Non e' nel wheel. Provato in un Mudlet vero (profilo di prova, server di prova): barre, mappa su tre stanze, equipaggiamento e inventario. Le barre stanno sopra la riga di comando in un contenitore spostabile; la mappa usa la sezione MAP dell'interfaccia di serie di Mudlet se c'e' (un profilo ha un solo widget mappa: prima quella restava vuota), altrimenti apre il suo widget. Toglie da solo il mapper generico di Mudlet, che altrimenti alla prima apertura della mappa scrive «Prompt not auto-detected» e manda `look`. Definisce vuote le due funzioni di accessibilita' di `Geyser.Label` che l'ultimo `mudlet-base-ui` chiama e che Mudlet 5.0.1 non ha (senza, le barre di serie restavano un solo blocco verde senza etichetta).
- `definitions/tables/balance.yaml`: i numeri di bilanciamento che stavano in Python (peso trasportabile per Forza, costo di movimento per
  terreno, commissioni della banca, tiro salvezza degli oggetti, memorizzazione, benedizioni, armatura del golem). Un mondo cambia solo le
  sezioni che scrive; `validate` controlla i nomi.
- `pachimud new world`: un mondo di partenza di tre stanze e, se manca, un `pachimud.yaml` minimo con SQLite. Dopo un'installazione da
  zero bastano `pachimud new world`, `pachimud db init` e `pachimud serve`.
- Gli oggetti che crea il gioco (cadaveri, monete, resti, il fungo di `create food`, il mirtillo, la palla di luce, il portale, la
  pergamena di ritorno, la posta) stanno in `tables/created_objects.yaml`: uno strato di contenuti ne cambia testi e valori o gli da'
  una `spec:` o degli `scripts:`. I loro nomi e le loro descrizioni sono nella lingua di chi legge (prima erano sempre in italiano).
- Trigger: condizione `iskiller` (giocatore segnato come assassino) e `who: any` negli `if` (un giocatore nella stanza, che nel
  `then` diventa `$n`): una guardia cittadina si scrive in YAML.
- Magie: `conjures:` nel YAML dice quali mob evocano `conjure elemental`, `golem` e `animate dead` (e con quali pietre); prima i
  vnum erano nel codice.
- Procedure speciali dei mob in YAML: una voce di `tables/specs.yaml` con `triggers:` e' una `spec:` completa. `velenoso` e
  `guardia_cittadina` sono passate li'; `stalliere` si accende dal campo `stable:`. Nuova azione dei trigger `mpmessage <chiave>`
  per i testi tradotti.
- L'oggetto di `find food` e `find water` e' `creates:` nel YAML dell'abilita'; pelli e oggetti di `tan` stanno in `tables/tan.yaml`.
- Magie: gli handler `appraise`, `growth` e `dispel` leggono creature, durata e allineamento dai blocchi `appraise:`, `growth:` e
  `dispel:` del YAML: una valutazione, una crescita o un dissolvi nuovi non chiedono Python. Gli handler `dispel_evil` e
  `dispel_good` sono diventati `dispel` (una magia di un mondo che li usava passa a `handler: dispel` col suo blocco `dispel:`).
- Razze: categorie (`kinds`), cavalcabilita' (`rideable`), `dragon`, `always_evil`, `hunt_multiplier`, `aquatic`, `web_immune` e
  `withers_in_sun` sono campi del YAML della razza; prima il codice le riconosceva dall'id. Una razza di un mondo che contava sul
  suo id (`wolf` ridefinito da zero, `demon`, `fish`...) deve scrivere i campi. Il ratto ora e' `animal` e il mezzelfo `people`:
  prima non lo erano.
- Magie: `dispellable:` nel YAML dice che `dispel magic` ne toglie gli effetti (prima l'elenco era nel codice); i testi sono
  `dispelled` e `dispelled.room` nella magia, non piu' `effect.<NOME>` e `room.<NOME>` in `dispel_magic`.
- I colori delle cavalcature e i nomi casuali dei gruppi stanno nei cataloghi delle lingue (`mounts.color.<id>`,
  `commands.fight.group.player.random_names`); nel personaggio si salva l'id del colore.
- Giostre: il divieto di teletrasporti e richiami si aggirava col nome della magia (`cast 'word of recall'`), con un'abbreviazione
  (`cast wo`), con pergamene, pozioni e bacchette e con `doorway`. Ora una magia che porta via lo dichiara con `escape: true` nel suo
  YAML; per le estensioni c'e' l'aggancio `spell_blocker`.
- Alias, posizione minima e attesa dei comandi delle estensioni di serie stanno nel loro `definitions/commands/<estensione>.yaml`, come
  quelli del nucleo. Gli alias dati dal YAML di un'estensione si registrano subito dopo il nome del comando (contano per le abbreviazioni).
- I numeri di gioco delle estensioni di serie (prezzi, taglie, durate, limiti di clan, mercato e mercenari...) stanno in
  `definitions/tables/<estensione>.yaml` e un mondo li cambia con un suo file omonimo. Per le estensioni c'e' `api.game_settings`.
- Magie: `params:` nel YAML sono i numeri che l'handler legge da `skill.params`. Le magie del negromante lo usano, e `absorb_souls_major`
  non e' piu' un handler a parte (e' `absorb_souls` con altri numeri).
- Le `spec:` delle estensioni che marcano soltanto un mob o una stanza (`altare`, `fabbro`, `guarnigione`, `casa_da_gioco`,
  `saggio_dei_draghi`) sono righe di `tables/specs.yaml`. Le sigle dei ruoli nelle inserzioni del mercato seguono la lingua, e i testi che
  citano un limite (membri di un clan, ore delle inserzioni...) prendono il valore in vigore.
- Il pacchetto e' tipizzato (file `py.typed`, PEP 561): `mypy` e `pyright` di chi scrive un'estensione leggono le annotazioni di PachiMud. `pachimud.api` esporta anche i tipi `Creature`, `Character`, `Mob`, `Object`, `Room` e `LoaderSkill`, per annotare handler, comandi e spec_proc senza importare dai moduli interni.
- `pachimud doctor`: i controlli da fare prima di avviare il server, in sola lettura (configurazione e chiavi sconosciute, contenuti, database raggiungibile e all'ultima versione, porta libera, log e cartella delle segnalazioni scrivibili, `pg_dump` per PostgreSQL). Righe `OK`/`AVVISO`/`ERRORE` con il rimedio; esce con 1 se c'e' un errore.
- Mob: inseguono chi fugge (flag `HUNTING`, o gli altri modi di `mobs.hunting`) e il flag `AFRAID` li fa fuggire dai giocatori
  molto piu' forti; opzioni `hunt_distance`, `hunt_ticks`, `afraid_levels`.
- Wilderness: diagonali, blocchi contigui (`neighbors`), mob a caso per terreno (`spawns`), flag `STAY_SECTOR`, impostazione
  `senzagrafica`, settore `ROAD`.
- Quest: comandi degli Immortali per le quest divine (`quest assegna|chiudi`, `quest dico|gruppo`), mob generato per le missioni degli Adepti
  (`mission_givers[].generated`), tag `[OBIETTIVO]` sui bersagli e `[LEGGENDA]` in `chi`, premi di missione personali (`personal`) o in rune (`runes`).
- Cavalcature: finimenti (sella, bardatura, borse), assicurazione in banca, affitto a ore, cibo (`MOUNT_FOOD` con `hours`), rune
  (`runacavalcatura`), abilità `mounted_combat`, fuga sotto il 25% dei punti ferita, approvazione dei nomi (`mounts.name_approval`),
  conteggio degli obiettivi STALLIERE e GESTORE DI MANEGGIO; nome e colore si cambiano solo dallo stalliere (prima altrove erano gratis).
- Trasporti: orario di servizio (`hours`) e tempo di viaggio fra le fermate (`travel`, `legs`).
- API delle estensioni: `breath_weapon`, `shop_handler`, `command_interceptor` e i rispettivi `unregister_*`.
- Classi: campi `spell_column` (colonne di `allspells`) e `letters` (lettere di `advance`); capacità `spellbook`,
  `spell_circle` e `golem_body` al posto degli id di classe scritti nel codice.
- Trigger `act`: `$n` è chi ha fatto l'azione, quando si sa.
- `BLOCCO` (haste e slow senza effetto) in GMCP `Char.Sri` e nella condizione `isimmune` dei trigger.
- Estensioni di clan e di gioco, da accendere in `extensions` di `pachimud.yaml` (ognuna ha la sua pagina in `docs/`):
  `clanwar` (guerre di clan, tabella `clan_war`, livello militare sul personaggio), `joust` (giostre di clan, arene in `joust*.yaml`),
  `expedition` (spedizioni di clan, `expedition*.yaml`), `favor` (favori divini, `deities*.yaml`, comandi `devote`, `tribute`, `invoke`),
  `maze` (labirinti generati a runtime), `mercenary` (agenzia a rotazione, comando `mercenari`), `gather` (raccolta di materie prime,
  `gather*.yaml`, comando `gather`/`raccogli`), `casino` (casa da gioco, comando `play`/`gioca`, spec `casa_da_gioco`) e `dragonlore`
  (consapevolezza del drago: -40% ai soffi fissi dopo aver pagato un saggio, spec `saggio_dei_draghi`, tabella `ext_dragonlore`).
  Lo stato in memoria (giostre, spedizioni, scorte di `gather`) si azzera al riavvio.
- Invasioni: riparazione dal fabbro, Occhio del Fabbro, assedio e riforgiatura (`riforgia`/`reforge`: +armatura o +dado d'arma una volta
  per oggetto, `reforge_*` in `InvasionsConfig`).
- Obiettivi: ogni obiettivo ha un contatore, un traguardo (`target`) e una ricompensa (`reward`: `gold`, `quest_points`, `practices`,
  nel catalogo `tables/objectives.yaml`); nuova tabella `objective_combos.yaml` (combinazioni di classi dell'obiettivo SPERIMENTATORE).
  Nuovo incantesimo `rejuvenate` (toglie anni di età, `Character.rejuvenated_seconds`) e memoria della velocità ricevuta
  (`duro_e_puro`).
- Editor delle stanze in gioco: `redit` scrive nei `rooms*.yaml`; `ingressowild` per le coordinate della wilderness.
- Trigger: variabili persistenti dei giocatori, programmi richiamati con `mpcall`, `mpdelay`, `mplog`, `mpmovecorpse`, `mpobtadvance`,
  `mpbreath`, `mphelpclan`, `mpfavor`, `mpgenerate`, `mpdestroy`, `mpclean` e nuove condizioni (`isfavorpc`, `isfavorprofile`, `clan`,
  `clanlevel`, `milclanlevel`).
- GMCP del client italiano: `Char.Stats`, `Room.Chars`, `Room.Objs`, `Shop.Objs`, `Char.Look`, `MP.Event`, `Config.Layout` (salvata
  sul personaggio), `Clan.War`, `Clan.Joust`; dettagli in `Char.Eq` e la posizione in `Char.Inv`.
- Protocollo PROXY v1/v2 da proxy fidati (`protocols.proxy_protocol_from`) e pagina `docs/scelte-di-progetto.md`.
- Esempio di estensione `examples/brew` (comando `brew`, ricette in `brew*.yaml`, controllo in `validate`, testi it/en), spiegato in `docs/esempio-brew.md` e provato dai test.
- API delle estensioni: registri `breath_resistance` (riduzione dei soffi fissi di un personaggio) e `breath_warning` (avviso a chi sta per essere colpito).
- Bundle OKF (`.okf/`, un concetto per pacchetto in `.okf/modules/`).
- Estensione `psionic`: la classe Psionico, le sue 33 skill (18 poteri mentali e 15 abilità) e i 16 comandi (`mind`, `doorway`, `portal`, `summon`, `blast`,
  `meditate`...) escono dal nucleo, come il Necromante. Si accende con `extensions: [pachimud.extras.psionic]` (accesa in `pachimud.yaml.example` e
  nel template Docker). La classe porta da sola le razze che la ammettono e i livelli di `swim`, `sign` e `language_lore`; il dado di `psi strength`
  sta in `tables/psionic.yaml` (il campo di classe `psi_strength_die` non esiste più); `ANTI_PSIONIST`, la classe in `anti_classes` e le combinazioni
  dell'obiettivo SPERIMENTATORE arrivano con l'estensione. Chi aveva personaggi psionici deve accenderla. Cambiano due abbreviazioni (`ad` è `advance`,
  `mi` è `mission`) e nell'aiuto i comandi psionici stanno in fondo al gruppo «Abilità»; nella scelta di classe le combinazioni con `psi` seguono le altre.
- `validate`: segnala un `affects` di un oggetto che il gioco non legge (`affect-unknown`, con «intendevi X?»); i `targets` di una magia sono ora un elenco chiuso (errore `schema` per un nome sbagliato). Nuova sezione `other_apply` in `tables/equipment.yaml`; tolto il residuo `VIOLENT` dai `targets` di sei skill psioniche.
- Guide «Come si fa» per un mob, un oggetto, una magia e un comando (`docs/howto/`), con i passi di `pachimud new` e gli errori più comuni di `validate`.
- Comandi in YAML: il campo `category` (1-13) dice la categoria dell'elenco `comandi` senza nominare il comando in `command/catalog.py`.

### Corretto

- **Giro GMCP e loop**: `Ticker.gmcp` cede il loop dopo ogni giocatore sincronizzato. Con 50 giocatori e 100 mob nella stessa stanza i `sync` di uno scaglione lo tenevano fermo ~400 ms (il test `perf` in CI era rosso dal 22 dicembre); ora il blocco piu' lungo e' ~65 ms (tetto 150).
- **Destrezza in difesa in mischia**: `hit_or_miss` toglieva `dex_defensive` dalla CA della vittima invece di sommarlo. La tabella e' negativa per chi e' agile (il commento dice «negativo = piu' difficile da colpire»), quindi una Destrezza alta rendeva piu' facile colpire in mischia. Ora si somma. Anche `range_hit` (`ranged.py`) divideva la CA per 10 prima di sommare la Destrezza, che e' in decimi: pesava dieci volte di piu' che in mischia (una Destrezza alta bastava a non farsi mai colpire). Ora somma prima e divide dopo, come `hit_or_miss`. Cambia l'equilibrio dei combattimenti: chi e' agile si difende meglio. Test: `tests/test_combat.py::test_la_destrezza_alta_rende_piu_difficile_da_colpire`, `tests/test_ranged.py::test_la_destrezza_del_bersaglio_pesa_come_in_mischia`.
- `attribute`/`stat` mostravano il bonus Forza di una tabella ROM a parte, diversa da `str_tohit`/`str_todam` che applica il combattimento (Forza 19:
  +5 al danno mostrato, +7 applicato). Ora leggono le stesse tabelle.
- Un oggetto di zona con vnum 0, 10, 11, 12, 20, 30, 32 o 33, salvato in un inventario o in una stanza, tornava come un oggetto creato
  dal gioco (il vnum 11 diventava un fungo magico). Gli oggetti creati dal gioco hanno ora vnum negativi; i salvataggi di prima si
  leggono ancora. Tornando a una versione precedente, gli oggetti creati dal gioco e salvati dopo l'aggiornamento non si ricaricano.
- Un'uscita verso una zona che nessuno aveva ancora visitato dall'avvio non compariva fra le uscite, e il primo giocatore che la prendeva saltava i controlli sulla stanza di arrivo (`max_level` della zona, terreno). Ora la zona si carica quando un giocatore guarda o prende l'uscita.
- `pachimud locale check` non segnala piu' come mancanti le chiavi dei sistemi opzionali spenti (15 errori falsi con una configurazione senza `extensions`).
- Docker: il `pachimud.yaml` generato accende tutti i 17 sistemi opzionali, come `pachimud.yaml.example` (ne mancavano 8).
- Dopo `content.reload kind=extensions` (riuscito o fallito) le tabelle `ext_*` delle estensioni con uno stato per personaggio restavano fuori dai modelli (`Base.metadata`), pur con lo stato registrato. Ora rientrano insieme allo stato.
- MSSP: `PLAYERS` non conta piu' gli immortali con `invisible` (il numero e' pubblico: da fuori si capiva quando ne entrava uno).
- MSSP: `LANGUAGE` era `Italian` anche su un server in inglese. `protocols.mssp.language` ora e' vuoto di serie e prende la lingua da `default_language`.
- Un mob che esegue `eat`, `drink`, `sip` o `taste` (per esempio un seguace affascinato a cui il padrone dice `order <mob> eat pesce`) dava `AttributeError`: leggeva fame, sete e sbornia, che solo i giocatori hanno. Ora un mob non ha nulla da controllare (`condition` vale -1, come gia' faceva `gain_condition`).
- I flag di stanza e di mob si normalizzano alla creazione (`no-summon`, `mage` e gli alias valgono come il nome canonico): prima `validate` li accettava ma i controlli scritti a mano nel gioco li ignoravano.
- Un numero scritto con una cifra non ASCII (per esempio `²`) non fa piu' fallire i comandi `remove <n>`, `scava`, `crea` (redit), la scommessa del casino, `clanwar`, `joust`, `wildlink` e `mpfavor`, ne' i trigger `bribe`/`hour`: usano `is_uint`/`is_int`.
- `hunters` (bounty) legge l'id del cacciatore da `mob.ext`: prima dava un errore.
- Un reset di zona con un oggetto che non esiste lo salta con un avviso (prima fermava il ripopolamento dell'intera zona).
- I testi di `market`, `gather`, `expedition` e `duel` (e di `dragonlore`) comparivano come chiavi grezze (`commands.market.usage`): erano nel file sotto la chiave sbagliata. Un test controlla che ogni testo chiesto dalle estensioni esista.
- Le spedizioni (`expedition*.yaml`) e le arene delle giostre (`joust*.yaml`) si trovavano solo dopo che qualcuno aveva visitato la loro zona (le zone si caricano a richiesta): `expedition <id>` rispondeva «nessuna spedizione» e `joust` «nessuna arena libera». Ora si leggono i file di tutte le zone al primo uso.
- Nello stato di `expedition` e `joust` il tempo diceva «28 minuti e 1715 secondi»: i secondi erano il totale, non il resto.
- `reloadlocale` ricarica anche l'help.
- `reloadzone` rilegge anche quest, trasporti e invasioni (prima serviva riavviare).
- L'elenco delle uscite di una stanza è tradotto: in italiano dice `Uscite:` (era `Exits:` per tutti).
- Un mob sceglie l'arma contando anche i suoi bonus al danno: non impugna piu' un'arma peggiore dei suoi pugni.
- livectl `info`: `players.connecting` conta chi è al login (era sempre 0).

### Cambiato

- `Creature` dichiara `running`, `silent_move`, `speaks` e `trigger_vars`, che il codice gia' usava su ogni creatura senza dichiararli; `pachimud.character.creature` ha le funzioni di controllo `is_mob`, `is_player` e `has_skills`, con cui i tipi sanno che cosa si puo' leggere dopo il controllo (`Mob.flags`, `Character.hunger`...). Le funzioni di `mob/behavior.py`, `mob_aggressive`, `hatred_tick` e `trigger.engine.act` chiedono un `Mob`, non una `Creature`; mail e locanda lavorano su un `Mob`. Tolti 56 `type: ignore` che nascondevano proprio questi accessi.
- `Object.proto_as(TrapProto)` (e gli altri tipi di prototipo) da' il prototipo col suo tipo a chi sa gia' di che oggetto si tratta: trappole, bacheche, bacchette, armature e armi non leggono piu' i campi sull'unione di tutti i prototipi. Dei 167 `type: ignore` di `src/` ne restano 28: librerie senza tipi (`sqlalchemy`, `telnetlib3`, `functools`), valori `None` iniziali dichiarati col loro tipo (`srv`, `player`, `manager`) e `Optional` che la logica esclude.
- `CommandWithInfos` (il tipo di un comando registrato con `@command`) non conserva piu' la firma della funzione e ha un solo parametro di tipo, il valore di ritorno: il comando e' la funzione avvolta da `inject`, quindi si chiama con le parole digitate (`take_cmd(ch, "spada", "sacco")`) e non con gli argomenti `Annotated[..., Arg]` dell'originale. Nei test un `NS(...)` condiviso (`tests/fakes.py`) passa per qualunque oggetto del motore: dei 471 `type: ignore` dei test ne restano 141, quelli che provano di proposito un valore sbagliato (validazione di `Trigger`, `Condition`), un `srv = None` o un attributo che il tipo non dichiara.
- `online_characters(srv)` e `find_online(srv, nome, prefix=)` (`common/helpers/online.py`, esportati da `pachimud.api`) sostituiscono il ciclo su `srv.pcs` riscritto a mano in 15 punti (comandi, tick, estensioni).
- `content/report.py` (`Issue`, `Index`, `Report`, `ERROR`/`WARNING`, `yaml_line`) e' un modulo foglia: `validate.py`, i controlli e quelli delle estensioni lo importano in cima (tolti 46 import locali); `Report`, `Issue`, `ERROR`, `WARNING` e `yaml_line` sono esportati anche da `pachimud.api`, cosi' il `check=` di `zone_file` si scrive con la sola API.
- I controlli dei trigger e dei programmi (azioni, condizioni, funzioni MUDProg, comandi `mp*`) sono in `content/triggercheck.py`: `validate.py` scende a circa 950 righe. Nessun codice o messaggio cambia.
- I controlli sui file delle zone (`zone.yaml`, prototipi di stanze, mob e oggetti, reset, flag, spec, valori, negozi) sono in `content/worldcheck.py`: `validate.py` scende da 947 a 537 righe. Nessun codice o messaggio cambia; `VirtualRooms` ora si importa da `pachimud.content.worldcheck`.
- Le cinque funzioni di complessita' E (radon) sono spezzate in funzioni piu' piccole, senza cambiare comportamento: `triggercheck._check_mp`, `commandcheck.check_commands`, `mob.behavior._live`, `extras/invasion/service.tick` e `character.look.room_lines`; nessuna supera ora il grado D.
- Sei funzioni di complessita' D (radon) spezzate, senza cambiare comportamento: `combat.flee` e `combat.group_gain`, `command.skills.practice_cmd`, `command.layers.apply_aliases`, `Room.show` e `trigger.engine.fire`.
- Altre tredici funzioni di complessita' D (radon) spezzate, senza cambiare comportamento: in `content/` `triggercheck._check_condition` e `_fn_names`, `validate._check_action` e `_check_required`, `reload.reload_content`, `questcheck.check_quests`, `keycheck.unknown_keys` e `worldcheck._check_mobs`; fuori `clan.service.set_level`, `mob.behavior.aggression_targets`, `helpers.target._get_target`, `wild.check.check_wild` e `fight.ranged.range_hit`.
- Altre quattro funzioni di complessita' D spezzate, senza cambiare comportamento e con test sui rami che non erano coperti: `casting.cast`, `command.equipment._drink`, `Creature.move_to_room` e `protocols.parse_proxy_header`.
- `pachimud doctor`: con un file SQLite che non si apre poteva stampare un traceback `Event loop is closed` (aiosqlite chiude senza aspettare il suo thread); SQLite ora si controlla col driver sincrono.
- `pachimud doctor`: se il file SQLite di `database_url` non esiste lo dice (avviso, o errore se manca anche la cartella) invece di crearlo vuoto e dare `OK`.
- Tetto alla complessita' ciclomatica: `tests/test_complexity.py` (con `radon`, nuova dipendenza di sviluppo) fallisce se una funzione di `src/` supera il grado C o se una delle 15 eccezioni elencate peggiora.
- `LOW_IMMORTAL` e `MAX_MORT` stanno solo in `character/saving.py`: tolte le copie scritte a mano in 7 moduli di comandi e abilita' (e tre `51`/`50` letterali).
- `common/registry.resolve_ref`: un solo modo di risolvere un handler per nome o `pacchetto.modulo:funzione` (prima copiato in 4 punti: magie, handler di oggetto, negozi e `validate`).
- `i18n/helpers/catalog_tools.diff_catalogs`: `locale check` e `validate` confrontano le lingue con lo stesso codice; in `content/reload.py` il problema `load-failed` e la raccolta degli errori hanno un solo helper (erano copiati 5 e 2 volte).
- `character/preferences.pref_flags` al posto di tre copie di `_prefs` nei comandi; nei parser MP `mptransfer`, `mpgoto` e `mpmovecorpse` condividono `_room_last`.
- `Zone.files(pattern)`: i file di una zona (e delle sue estensioni) in ordine; sostituisce il doppio ciclo `paths` + `rglob` copiato in 11 punti (zone, mob, oggetti e 8 estensioni).
- `clan_of`, `members_online` e `send_to_room` in `common/helpers/online.py` (e in `pachimud.api`): `expedition`, `joust` e `clanwar` ne avevano ciascuna una copia.
- `content/triggercheck.py`: il controllo di una condizione `if` e' una funzione a parte (`_check_condition`), non piu' annidata in `check_actions`.
- Tolto il comando `resize` (impostava `screen_rows`, che nessuno leggeva) e il codice senza usi: `MaybeDoor`, `CommandUnknown`, `WORLD_KEYS`, `filename_for_area`, `SAVING_KINDS`, `GLORY_FOR_DISCOUNT`, `smith.eye_sees` e i campi `Mob.hp_dice_count`/`hp_die_size`/`hp_bonus`.
- Tolti dalle razze i campi che il motore leggeva dal YAML e poi ignorava: `offensive_flags`, `mob_flags`, `class_multiplier` (e l'enum `OffensiveFlags`). Un YAML che li contiene continua a caricarsi (la chiave e' ignorata); `race.json` e le 15 razze che li avevano sono aggiornati.
- Gli errori di `pachimud.yaml` (file mancante, YAML non valido con riga e colonna, valori sbagliati) sono una riga `Errore: ...` con uscita 1, non un traceback (`ConfigError`); `pachimud validate` avvisa anche dei refusi nelle chiavi della configurazione (`unknown-key`, es. `databse_url`); nell'aiuto del CLI i testi non vanno piu' a capo a meta' frase.
- `ruff check src tests` (errori veri: import inutilizzati o ridefiniti, variabili non usate, sintassi) e' nel gruppo `dev` e in CI, con la regola «ogni funzione e metodo pubblico ha il docstring» (aggiunti 99) e un motivo scritto per ogni `except Exception` che non registra l'errore (`# noqa: BLE001 - motivo`, 13 punti). Due moduli di comandi (`memorize`, `thief_skills`) avevano un import prima del docstring, che quindi non era piu' il docstring del modulo.
- Tolti 288 `# type: ignore` che non nascondevano piu' nessun errore (82 in `src`, 206 nei test); `pyright` ora fallisce se ne resta uno inutile (`reportUnnecessaryTypeIgnoreComment`). I 5 senza codice hanno il loro (`[assignment]`, `[arg-type]`...). Quelli rimasti (167 in `src`) segnano un accesso vero: attributi di `Mob` o `Character` letti su una `Creature`, campi di un solo tipo di oggetto letti sull'unione dei prototipi.
- `Creature.die`, `regen.tick_character` e `followers.charm` sono divise in funzioni piu' corte (`_rebirth`, `_tick_effects`/`_regain`, `_resists`/`_enthrall`); 42 import locali senza ciclo sono in cima ai moduli.
- Tolto il comando `brew`, che rispondeva solo «Non ancora implementato».
- `damage_stuff`: il danno perforante non rovina l'equipaggiamento (era già così, ora è documentato).
- Tolta l'abilità `safe_fall`, che non faceva nulla.
- In `allspells` la colonna dello stregone si intitola `So` (era `Sc`).

### Note di migrazione

- Tabelle e colonne nuove (`clan_war`, `ext_dragonlore`, `ext_casino` (montepremi), `clan_war.kills`, `rejuvenated_seconds` e altre, fino alla revisione `f3c8d4e6a0b5`):
  `pachimud db upgrade` prima di avviare. La revisione `f3c8d4e6a0b5` **toglie** la colonna `player_character.layout` (la configurazione del client grafico
  italiano, che il server non usa piu'): i suoi dati si perdono; `db downgrade` la rimette vuota. Le estensioni nuove sono spente finché non le elenchi in `extensions`.
- Gli obiettivi già completati restano tali e non danno la ricompensa. Un obiettivo il cui contatore ha già superato il nuovo traguardo si
  completa, e paga, alla prossima azione che fa avanzare quel contatore.
- Una classe nuova, non derivata con `extends` da quelle di serie, che deve avere colonna in `allspells`, lettera di `advance`,
  libro degli incantesimi o cerchio delle magie li dichiara con i campi e le capacità qui sopra.

## [0.1.4] - 2026-12-14

La storia del repository riparte da questa versione: le precedenti (e i loro tag) sono state ritirate.

### Aggiunto

- Sito della documentazione (MkDocs, in `docs/`), costruito e pubblicato su GitHub Pages da `.github/workflows/docs.yml`.

- Ravnfjord: il maestro cacciatore, nel Sentiero nella Foresta a ovest della piazza, insegna a ranger e barbari (prima
  non avevano un maestro: niente `practice`, `gain` né `hunt`).

### Cambiato

- Tolti dal repository i materiali di terzi e gli strumenti di importazione.
- Tolto il campo di riferimento dalle voci di `tables/specs.yaml`: uno strato che lo ha ancora va ripulito.
- Nomi interni rinominati: comandi del gruppo «Comandi generali», moduli `gmcp.italian`, `skill.utility_spells` e
  `skill.advanced_spells`; il client GMCP italiano si riconosce dai pacchetti richiesti, non più dal nome.
- `scan` (e `spot`) è degli immortali: nessuna classe impara più `spot`; i mortali cercano mob e giocatori con
  `track` (abilità `hunt`).

## 0.1.3 - 2026-12-12

### Aggiunto

- Ravnfjord: in piazza un cartello dice dove sono i maestri delle corporazioni.

### Cambiato

- Ravnfjord: i topi giganti passano da 3 a 8 (4 per stanza), c'erano poche prede per i primi livelli.

### Corretto

- I cadaveri raccolti, messi in un contenitore o posati in un'altra stanza ora marciscono come quelli a terra: prima restavano per sempre e la memoria del server cresceva.

- `sit`, `stand`, `rest` e `sleep` non si accettano più in piedi durante un combattimento né in sella.
- `follow` su se stessi smette di seguire.
- `stand`, `sit` e `rest` non rialzano più chi è a terra, stordito o addormentato (così si aggirava l'incantesimo del
  sonno), e `sleep`/`wake` non si usano da storditi: con la posizione minima richiesta.
- Chi è affascinato non può più liberarsi con `follow` o `unfollow`.
- **Duplicazione di oggetti e monete**: entrando dal menu di login si riprende il personaggio com'è adesso, non quello
  caricato quando lo si è scelto.
- Ricollegarsi durante il salvataggio d'uscita non lascia più il personaggio insieme in gioco e link dead; chi rientra non
  resta in pensione (con l'addebito) se il salvataggio era fallito.
- Un login riuscito non azzera più il blocco per IP dei tentativi falliti; il blocco vale anche per chi era già al prompt.
- Un paralizzato non fa nessun comando; chi sta morendo e fa `quit` muore; l'affascinato non esce e non attacca il
  padrone; `recite` e `pour` richiedono di stare in piedi, `fill` almeno seduti, la posta in piedi.
- Posta: le lettere si cancellano dopo aver salvato chi le ritira. `credit`: chi esce o entra durante l'accredito non perde
  le monete.
- GMCP `Char.Eq.Get` prima del login non dà più errore; niente più avvisi nel log per i mob senza razza e per il menu di
  `commands`.
- Il prompt si rimanda dopo i messaggi che arrivano mentre si aspetta un comando (combattimenti, tick, chi entra): prima i punti ferita restavano quelli dell'ultimo comando.
- Elenco della stanza: i cadaveri di vittime diverse non vengono più raggruppati sotto il nome del primo (avevano lo stesso vnum).
- Italiano: preposizione e articolo del nome si fondono («nel cadavere», «dell'orco», «dallo spuntone»), non più «in il».

## 0.1.2 - 2026-12-10

### Aggiunto

- `tools/mud_session.py` e `docs/test-agenti.md`: un client telnet persistente (registro con data e ora, niente colori, password non registrate) e il
  documento da dare a un agente Claude per far giocare fino a 4 personaggi di prova (crescere, equipaggiarsi, fare gruppo, uscire e rientrare ricordandosi,
  bacheche e posta per gli immortali), con il server di prova da preparare e i prompt del coordinatore e dei sotto-agenti.
- `content.reload` (livectl) ha la categoria `commands`: i file di `definitions/commands/*.yaml` (metadati, alias, comandi dichiarati) si
  applicano senza riavviare. Tutto o niente: un file che non si legge o una voce fuori schema (`min_level: [1]`) blocca la ricarica e il registro resta com'e'. `all` la include
  (`docs/contenuti.md`).

### Cambiato

- Prestazioni: i messaggi alla stanza (`Room.echo`, i colpi di `fight/messages.py`) si compongono una volta per lingua e per nomi visti da
  chi legge, non una volta per destinatario (`character/compose.py`): un colpo in una stanza con 50 giocatori costa il 57% in meno, con
  100 il 63%. Il testo che arriva a ognuno non cambia; un testo che usa i dati di chi legge (`{sexend}`, `{me}`) si compone ancora per
  ognuno. Misure in `docs/prestazioni.md`.
- Prestazioni: il reset di una zona conta gli oggetti con una pila e solo cio' che i reset della zona guardano (stanze, vnum dei mob),
  senza scorrere piu' volte tutto il mondo: un reset in un mondo di 12.000 oggetti passa da ~18-22 ms a ~9-13 ms. Stesso mondo
  risultante (fotografia di tre reset di fila).
- Prestazioni: dopo l'avvio il server fa `gc.collect()` e `gc.freeze()` (`performance.gc_freeze`, acceso di serie, `false` per spegnerlo):
  definizioni e mondo iniziale escono dalle scansioni del garbage collector e la sua pausa piu' lunga, in una microbenchmark con
  ~500.000 oggetti, passa da ~60-70 ms a ~7-16 ms. Un oggetto congelato finito in un ciclo di riferimenti non si libera piu'.
  Le raccolte dalla generazione 1 in su compaiono in `Ticker.timings` come `gc` (livectl `perf.stats`).

### Corretto

- Un personaggio nuovo parte con le sessioni di pratica che gli spettano (2 in tutto per una classe, `n * max(1, (2 + n - 1) / n)` per `n` classi):
  prima ne aveva 0 e non poteva imparare nulla dal maestro di gilda fino al livello 2 (trovato dalla prova con gli agenti, `docs/test-agenti.md`).
- `objectives` mostrava le chiavi `commands.objectives.header...` e `levels <classe>` la chiave `LOGIN.CLASS.<ID>.NAME` al posto dei testi (chiavi sbagliate in
  `command/objectives.py` e `command/misc.py`); ora un test controlla le chiavi sul catalogo vero.

- Creazione del personaggio: un errore del database che non e' il nome (uno schema vecchio con una colonna obbligatoria, per esempio
  `player_character.runes` dopo l'aggiornamento F11) veniva detto «Esiste gia' un personaggio con questo nome» e il nome si richiedeva all'infinito.
  Ora, se il nome non e' davvero preso, l'errore va nel log con il suggerimento `pachimud db upgrade` e il giocatore vede «creazione non riuscita».
- Salvataggio del personaggio: la riga e gli stati delle estensioni (`ext_*`) si copiano nello stesso istante, senza `await` in mezzo. Prima, se il
  giocatore agiva mentre il database rispondeva, sul disco potevano finire l'oro di un momento e le rune di quello dopo (un crash li lasciava
  incoerenti, come un oggetto sacrificato senza le rune in cambio). Trovato dal test `sigkill_during_saves` della CI (3.14), che sembrava solo instabile.
- Una voce di `definitions/commands/*.yaml` fuori schema (`min_level: [1]`) non si applica piu' ai comandi: all'avvio e a ogni ricarica si salta con un
  avviso nel log (le altre voci del file restano); prima il valore errato finiva nel comando. `content.reload` la rifiuta (`reload_failed`).

- Passaggi di oggetti e monete fra due giocatori (`give`, `market accept`, premio di una sfida) atomici sul database: i due personaggi si
  salvano nella stessa transazione (`Character.link_for_save`), cosi' un crash fra i due salvataggi non duplica e non fa sparire
  l'oggetto o l'oro. Se il salvataggio fallisce si riprova insieme. Nessuna migrazione, nessun cambio di configurazione
  (`docs/backup.md`).
- `backstab`, `rescue` e `assist` rifiutano subito in una stanza `PEACEFUL` (prima di
  bersaglio e classe; vale anche per gli immortali) e `breath` risponde «That wouldn't be nice at all.».
- `charm vegetable`: a chi viene incantato arriva «Ti senti attratto da X.» non il testo di `charm person`.
- Mercato: se il venditore non ha piu' posto per il prezzo (la borsa arriva al massimo di 2147483647 monete) la compravendita viene
  rifiutata con «Chi vende non puo' portare con se' altre monete.» prima di muovere oggetto e oro; prima il di piu' spariva in silenzio.

## 0.1.1 - 2026-12-09

### Aggiunto

- `pachimud db promote <nome> <livello>`: porta un personaggio a un livello (1-60) in tutte le sue classi, con `level` ed esperienza
  coerenti come `advance`, e stampa cosa ha cambiato; rifiuta personaggi inesistenti, livelli fuori scala o piu' bassi. Il primo
  immortale non si fa piu' con un `UPDATE` a mano (`docs/gestione-server.md`, «Il primo immortale»).
- `security.max_tracked` (default 2000, minimo 10): tetto agli indirizzi (e alle coppie account+IP) con errori di login tenuti in
  memoria. Prima il blocco per IP cresceva senza limite con molti indirizzi (IPv6) finche' le voci non scadevano; ora oltre il tetto
  si buttano le voci scadute, poi le piu' vecchie non bloccate (`docs/sicurezza.md`).
- `compose.yaml`: i tre servizi ruotano i log del container (`logging: json-file` con `max-size` 10 MB e `max-file` 5, cambiabili con
  `LOG_MAX_SIZE` e `LOG_MAX_FILES` in `.env`): il driver di serie di Docker non ruota e su un server acceso per mesi riempiva il disco
  (`docs/docker.md`, `docs/osservabilita.md`).
- `nosummon` (immortali, livello 51): interruttore che vieta `summon`, come `nokill`, `noportal` e `noastral`.
  Con `nosummon` acceso `summon` psionico e l'incantesimo `summon` rispondono «Una nebbia mistica blocca i
  tuoi tentativi!»; prima il potere psionico non controllava nulla e il flag non esisteva. `world` lo mostra fra i flag di sistema.

### Corretto

- `damage` non ferisce piu' nelle stanze PEACEFUL: se chi colpisce e' in una stanza PEACEFUL (anche un
  immortale) il danno e' annullato senza messaggi e nessuno inizia a combattere. Vale per colpi, abilita', magie, soffi, `fireshield` e tiri
  a distanza (conta la stanza di chi tira); passano solo il veleno (`poison`) e `heat_stuff`. Veleno a ogni tick, trappole, cadute,
  `mpdamage` e ferite mortali non passano da `damage` e non cambiano.
- `charm person`, `charm monster` e `charm veggie` falliscono su chi e' immune alle armi (`weapon_immunity`)
  come su chi e' immune al fascino: la vittima resiste e, se e' un mob, attacca chi lancia (come gia' `hypnotize`).
- Una chiave ripetuta nello stesso file dei testi (locale o messaggi delle skill) e' un errore di `locale check` e `validate`: prima
  l'ultima vinceva in silenzio. `run` perdeva cosi' il messaggio «troppo stanco per correre» (ora `run.too_tired`).
- Le stanze PEACEFUL valgono anche per gli immortali: magie violente (`cast`, bacchette, pergamene),
  abilita' di combattimento (`disarm`, `bellow`, `quivering`, `heroic`, `warcry`, poteri psionici, `steal`, soffi, abilita' YAML con
  `peaceful: true` e il fatto `peaceful`) e `summon` da una stanza pacifica ora rifiutano anche loro. Un solo controllo comune
  (`check_peaceful` in `fight/combat.py`) al posto delle sei copie.
- Un mob aggressivo (`AGGRESSIVE`, `META_AGG`) in una stanza PEACEFUL non attacca: ruggisce impotente
  (prima tentava il colpo, che `damage` annullava in silenzio).
- Un combattimento che si trova in una stanza PEACEFUL si ferma: chi colpisce
  (`hit`) o ha il suo round in una stanza pacifica smette di combattere senza colpire (prima il round continuava con colpi a vuoto).
- `attack` (`kill`, `hit`) in una stanza PEACEFUL rifiuta con «C'è troppa pace qui per essere violenti.», prima
  ancora di cercare il bersaglio (prima il colpo partiva e `damage` lo annullava in silenzio).
- `kick` e `bash` in una stanza PEACEFUL rifiutano prima di tutto: niente attesa,
  caduta o apprendimento (prima il colpo non ferisce ma l'attesa e, per `bash`, la caduta restavano). Nel loro YAML: `peaceful: true`.
- Il bastone (`use`) in una stanza PEACEFUL consuma la carica e lascia fare a `damage` (la stanza si controlla
  solo per la bacchetta e per le magie delle pergamene): prima rifiutava senza consumare la carica.
- Un tiro a distanza fatto da una stanza PEACEFUL fa comunque odiare chi ha sparato al mob colpito (`AddHated` prima di `damage`); prima, con il danno annullato, il mob non si ricordava di lui.
- Colpire un proprio seguace lo libera (`stop_follower`) e chi colpisce da invisibile torna visibile con «appare improvvisamente!»
  (perde `invisibility` e `invisibility to animals`); prima restava tutto com'era.
- Il veleno mortale di un mob `DEADLY` uccide con `damage(vittima, vittima)`: chi lo ha lanciato non
  riceve piu' l'esperienza (ne' le missioni) per la morte della vittima; una vittima mob odia chi l'ha avvelenata.
- Un mob che resiste a `charm person`, `charm monster` o `charm veggie` odia chi ha lanciato (`AddHated`) e, se dormiva, lo attacca una
  volta su due (prima non lo odiava e un mob addormentato non reagiva mai).
- L'immunita' (resistenza, suscettibilita') al fascino conta anche quella del prototipo del mob e degli oggetti e magie
  (`APPLY_M_IMMUNE`...): prima i `charm` guardavano solo la razza. Una sola funzione
  (`resist_flags` in `fight/immunity.py`) la dice a `charm`, a `pre_proc_dam` e alle funzioni `isimmune` dei trigger.
- `charm veggie` dura `24 * Carisma / Intelligenza della pianta` senza i bonus di allineamento di `charm person` (ne' toglie `AGGRESSIVE`
  a un seguace di un mob). `charm monster` e `charm veggie` controllano pianta, livello e numero di
  seguaci prima di guardare se la vittima e' gia' affascinata (prima restavano in silenzio), e circolo, immunita' e tiri salvezza
  dopo; `charm monster` fallisce anche su un mob immortale (`IsMobImmortal`) e chi ha `resistenza` al fascino tira due volte il
  tiro salvezza (basta uno per resistere).
- `mpcast` (MUDProg) non fa piu' combattere i due dopo un fascino riuscito ne' quando la magia ha portato via il bersaglio: usa lo
  stesso controllo di `cast`.
- `pachimud validate` non segnala piu' come errore un argomento numerico di un comando MP che contiene una variabile
  (`mpgivemoney $n ${premio}`, `mpgoto ${stanza}`, `mpdamage $n ${dadi}d6`): il valore si sa solo in gioco. I numeri scritti restano
  controllati, anche col tetto `trigger-give-capped` (`docs/trigger.md`, «Validazione»).
- Con `protocols.mccp: true` il server non offre piu' MCCP3 (resta MCCP2): in `telnetlib3` 5.0.2 MCCP3 perde quello che il client
  scrive appena dopo l'attivazione (`MCCP3 decompression error`, il giocatore resta senza risposta; con il client di `telnetlib3` in 26
  connessioni su 60). A un `DO MCCP3` il server risponde `WONT` (`docs/sicurezza.md`, «MCCP2»).
- `Player` non ha piu' un distruttore (`__del__`) che chiudeva la connessione: un `Player` raccolto dal garbage collector senza server
  (o gia' chiuso) sollevava un'eccezione ignorata (`PytestUnraisableExceptionWarning` in ogni giro della suite) e poteva togliere un
  personaggio dalla stanza nel momento sbagliato. La connessione si chiude solo dai percorsi espliciti (uscita, link dead, `purge`).
- `pachimud db`, `validate` e gli altri comandi della riga di comando non stampano piu' una riga INFO «Registered command» per ogni
  comando caricato: quella riga e' ora DEBUG (resta nel file di log), e `pachimud serve` scrive all'avvio una sola riga INFO
  `Comandi registrati: <n>`.
- Cancellazione di un personaggio: mentre una connessione aspetta la conferma, un'altra connessione dello stesso account non puo' piu'
  farlo entrare in gioco (sarebbe stato cancellato dal database mentre giocava): «gioca» risponde che e' in corso una cancellazione
  (`login.delete_pending`). Finita la domanda, anche con un no, il personaggio torna giocabile.
- Banca al tetto delle colonne a 32 bit: `deposit` che porterebbe il conto oltre 2147483647 monete e `withdraw` che riempirebbe la
  borsa oltre lo stesso tetto si rifiutano con un messaggio (`bank_full`, `purse_full`) invece di perdere il di piu' in silenzio, come gia'
  l'accredito a un conto pieno. Il saldo oltre il tetto di livello torna in tasca solo finche' ci sta; il resto rimane in banca.
- I contatori delle estensioni salvati in colonne a 32 bit restano tra 0 e 2147483647 come monete ed esperienza (`cap_counter`): la
  gloria del clan (e il suo record) con `clanglory`, gli scalpi totali e le invasioni difese. Oltre il tetto il salvataggio falliva.
- Con l'estensione `clan` spenta la cancellazione di un personaggio lasciava la sua riga `clan_member` (il nucleo non conosce le tabelle
  delle estensioni): un altro account che riusava il nome ereditava l'appartenenza. Ora, all'avvio con l'estensione accesa, le
  appartenenze senza personaggio vengono tolte.
- `memorize` rifiuta chi non ha forma umanoide («Mi dispiace ma non hai la forma giusta.»), prima di ogni altro controllo e anche per gli immortali.
- La memorizzazione e la meditazione finiscono subito quando cambia la posizione (alzarsi, dormire, fuggire,
  combattere): prima si controllava solo al tick, quindi alzarsi e risedersi fra due tick non
  interrompeva lo studio. Il controllo al tick resta come rete di sicurezza.
- `lock`/`unlock` (porte e contenitori) riconoscono la chiave solo nell'inventario o tenuta in mano (`HOLD`): una chiave indossata in un altro punto del corpo non conta piu'.
- `disguise` senza l'abilita' da il messaggio e l'effetto di 24 ore (il tiro fallisce sempre e non c'e' allenamento): lo può usare chiunque non sia un mob; prima il comando taceva.
- `swim` mentre gia' respiri sott'acqua esce in silenzio (dopo il «proverai a nuotare»): prima, se
  eri anche esausto, rispondeva «sei troppo esausto per nuotare».
- `sign` con difficolta' negativa (molte parole corte): chi guarda tira in un intervallo largo quanto la difficolta' invece di tirare sempre 1 e capire quasi sempre.
- `remove` accetta una lista di numeri (`remove 1,3`, tutti riferiti all'elenco di `equipment`
  di prima; un numero che non c'e' risponde «Sembra che tu non abbia un N» e la lista prosegue; si ferma alla prima voce che non comincia
  con una cifra), e `remove all` non fa piu' scattare il trigger `remove` degli oggetti (lo fanno solo `remove <nome>` e `remove <numero>`).
- `mail`: il francobollo si paga prima di aprire l'editor e non si rimborsa se si abbandona; prima si pagava a lettera scritta e si ricontrollavano le monete. Mentre si scrive non si possono piu' perdere le
  monete destinate alla lettera, che parte sempre.

## 0.1.0 - 2026-12-03

Primo rilascio: il motore completo, provato con un mondo di prova (la zona RavnFjord del repository, che non fa parte del pacchetto).

### Aggiunto

#### Motore di gioco (DikuMUD)

- Server telnet asyncio a un solo thread (`telnetlib3`) con un Ticker a pulse (combattimento, mob, tick, zone, salvataggio, ora di
  gioco) e le formule in stile Diku per combattimento, tiri salvezza, esperienza, livelli, rigenerazione, fame e sete.
- 11 classi con multiclasse e tabelle di esperienza, 12 razze giocabili (anche ibride), circa 270 incantesimi e abilita'
  (memorizzazione dello stregone, poteri psionici, evocazioni, polimorfismo, oggetti magici), lingue, cavalcature e cavalcature
  personali con stalle, seguaci e gruppi, mob che vagano, raccolgono, aiutano, odiano e tornano a casa, trappole, porte e contenitori.
- Vita del mondo: tempo di gioco, calendario, meteo e luce giorno/notte, clima per zona e stanza, stanze `SAVE_ROOM` che conservano gli
  oggetti a terra dopo il riavvio.
- Servizi: negozi, taverne, banca con cassetta di sicurezza e accrediti, posta e bacheche, deposito (rent), trasporti pubblici, quest di
  zona, missioni e leggende, obiettivi di profilo, aiuto per argomento, social, alias e prompt personalizzabili.
- Comandi degli immortali (`goto`, `transfer`, `mload`, `oload`, `advance`, `snoop`, `switch`, `freeze`, `wizlock`...) e `shutdown`
  (spegnimento o riavvio, anche con conto alla rovescia).
- Trigger alla MUDProg in YAML (eventi, condizioni, `if/then/else`, comandi MP, variabili di stato) con limiti anti-ciclo.
- Zone di soli prototipi nel pacchetto (`summons`, `survival`): mob e oggetti che le magie e le abilita' creano.

#### Contenuti YAML a strati

- Classi, razze, abilita', tabelle, testi, comandi, cataloghi e zone sono YAML in strati: contenuti del pacchetto, estensioni,
  `definition_path`, `extra_definition_paths`. Lo stesso id sostituisce, `extends` fonde, `+campo`/`-campo` aggiunge o toglie da una
  lista, `disabled` spegne (`docs/contenuti.md`).
- Cataloghi del nucleo in dati (`tables/`): flag, obiettivi, procedure speciali, equipaggiamento, tipi d'attacco.
- Comandi in YAML: alias (anche per lingua), livello e posizione minimi, attese, e comandi senza Python (`toggle`, `move`, `position`,
  `text`, `skill`); abilita' di combattimento semplici descritte con `action:` (`kick`, `bash`, `springleap`, `berserk`,
  `docs/abilita-yaml.md`); capacita' e regole di classe nei dati della classe.
- JSON Schema di ogni tipo di file YAML per l'editor e per chi scrive i contenuti a mano.

#### Estensioni

- API pubblica `pachimud.api` e registro comune dei punti di estensione (handler di magie e oggetti, procedure speciali, comandi,
  condizioni e azioni dei trigger, campi YAML dei mob, eventi del calendario, regole di gioco in `pachimud.hooks`), con sostituzione
  per chiave, pulizia per modulo e `isolated_registries()` per i test (`docs/estendere.md`).
- Estensioni caricate da `extensions:` (`modulo` o `percorso:modulo`) o dall'entry point `pachimud.extensions`; i loro contenuti YAML
  entrano negli strati con `definitions_path`; stato per personaggio in tabelle proprie (`character_state`, `ext_<nome>`).
- Sistemi opzionali di serie in `pachimud.extras.*`, ognuno acceso da `pachimud.yaml`: mercenari, taglie, sfide e arena, rune, anime del
  Necromante (con la sua classe), invasioni di zona, wilderness, mercato, clan (`docs/estensioni-opzionali.md`).
- Pacchetto di esempio completo e provato dai test (`examples/pacco_esempio/`).
- Dialoghi dei PNG con un modello linguistico (Ollama o API compatibile OpenAI), spenti di serie (`llm:`).

#### Persistenza

- PostgreSQL (`asyncpg`) o SQLite (`aiosqlite`) con SQLAlchemy asincrono e migrazioni alembic incluse nel pacchetto:
  `pachimud db init|upgrade|copy|backup` (`docs/backup.md`).
- `${VARIABILE}` in `database_url`: le password restano nell'ambiente, mai nel file.
- Salvataggio di un personaggio in una sola transazione (riga e stato delle estensioni), salvataggio periodico in un task a parte con
  concorrenza e timeout, nuovi tentativi se il database non risponde, avvisi agli immortali.
- Arresto pulito con SIGTERM/SIGINT o `shutdown`: avvisa, salva tutti ed esce con 0 (75 dopo `shutdown reboot`, 1 se qualcosa non si e'
  salvato) entro `performance.shutdown_timeout`.

#### Sicurezza

- Password con argon2 (in un thread, senza fermare il gioco); blocco dei login falliti per IP e per account+IP con attesa crescente,
  limite di connessioni e di account nuovi per IP, limite di comandi al secondo con disconnessione per raffica, righe troppo lunghe
  troncate; password e argomenti dei comandi mai nel log (`docs/sicurezza.md`).
- Canale live su socket Unix (permessi 0600, controllo dell'UID del chiamante, token da variabile d'ambiente, scritture spente di serie,
  registro di audit).

#### Protocolli

- GMCP (`Core`, `Room.Info`, `Char.Vitals`, `Char.Status`, piu' i pacchetti del client grafico italiano), MSSP per i siti di elenco
  dei MUD, compressione MCCP per i client che la chiedono (`docs/gmcp.md`, `docs/sicurezza.md`).
- `livectl` v1 per l'editor web [pachimudeditor](https://github.com/ellethee/pachimudeditor): stato del mondo, giocatori, zone,
  validazione e ricarica a caldo dei contenuti e del codice delle estensioni, reset di zona, moderazione delle bacheche, metriche
  (`docs/livectl-pachimud.md`).

#### Lingue

- Italiano e inglese: cataloghi dei messaggi per lingua (`locales/<lingua>/`), lingua scelta da ogni giocatore, testi delle abilita' per
  lingua nel loro file, alias dei comandi per lingua; `pachimud locale check|new|find`. Il contenuto del mondo si traduce nel database.

#### Riga di comando

- `pachimud serve`, `validate [--json] [--strict] [--report]` (tutti gli strati, file e riga, senza avviare il server),
  `new zone|race|class|skill|object|mob|room|shop|command` (modelli che rifiutano id e vnum gia' usati), `locale`, `json-schema`, `db` e
  `--version`.

#### Docker

- `Dockerfile` a due stadi con utente non root e `HEALTHCHECK` sul primo byte del gioco; `compose.yaml` con PostgreSQL non pubblicato,
  gioco ed editor; configurazione generata a ogni avvio dalle variabili d'ambiente; schema creato o aggiornato dall'entrypoint
  (`docs/docker.md`).

#### Osservabilita' e prestazioni

- Metriche in memoria senza dipendenze (giocatori, comandi, errori, login, salvataggi, p95 dei pulse e del ritardo, memoria): nel
  comando `world` degli immortali, in `livectl perf.stats` e in una riga `Metriche:` del log; un comando che fallisce avvisa gli
  immortali al massimo una volta al minuto (`docs/osservabilita.md`).
- Tempi dei pulse misurati dal Ticker, giri lunghi spezzati (reset di zona, mob, combattimento in folla), prova di carico con client
  telnet veri (`tools/load_test.py`): su un portatile, circa 200 giocatori con un comando al secondo ciascuno restano nel budget di
  50 ms (`docs/prestazioni.md`).

#### Qualita'

- Suite di test (unita', fotografie di comportamento prima di ogni migrazione a YAML, integrazione col server vero in un
  sottoprocesso) su SQLite e PostgreSQL, pyright senza errori, CI GitHub con Python 3.12 e 3.14, job PostgreSQL e tetti di prestazione
  (`docs/test.md`).

#### Regole e protezioni

- Magie violente rifiutate nelle stanze PEACEFUL e dissolte nelle NO_MAGIC (`cast`, `mind`, `recall`, bacchette, pergamene, bastoni);
  il divieto di PK vale anche per `blast`, `hypnotize` e gli oggetti magici.
- Memorizzazione e meditazione si interrompono alzandosi, dormendo o combattendo; `pick` solo per ladri e monaci, con il tiro
  sull'abilita'.
- Tetto per `mpgiveexp`/`mpgivemoney` (`triggers.max_give_exp`/`max_give_money`, avviso in `validate`) e tetto unico di oro, banca,
  esperienza e punti quest a 2^31-1, il limite delle colonne del database, con avviso nel log.
- Nomi di personaggio vietati, elencati in `definitions/tables/names.yaml` (a strati, con `*` all'inizio o alla fine);
  `pachimud db names` elenca i personaggi esistenti con un nome ora vietato.
- Due creazioni contemporanee dello stesso nome: il secondo giocatore torna alla scelta del nome; nomi degli account senza
  distinzione fra maiuscole e minuscole.
- Un oggetto maledetto non si toglie con `remove`, `remove <n>` o `remove all`.

### Limiti noti

- Il pacchetto contiene il motore e le zone di soli prototipi: il mondo (le zone giocabili) lo porta chi gestisce il server. La zona di
  prova RavnFjord sta nel repository (`definitions/zones/`) e nell'immagine Docker.
- Il primo immortale si crea con un `UPDATE` sul database (`docs/gestione-server.md`).
- Niente TLS nativo, protocollo PROXY, MSDP, websocket o webclient: TLS e proxy vanno messi davanti (`docs/gestione-server.md`).

[Non rilasciato]: https://github.com/ellethee/pachimud/compare/v0.1.4...HEAD
[0.1.4]: https://github.com/ellethee/pachimud/releases/tag/v0.1.4
