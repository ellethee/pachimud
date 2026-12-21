---
type: Module
title: "Skill e magie: dati YAML, lancio, effetti, azioni"
description: "Come una skill/magia e' definita (definitions/skills/*.yaml), caricata (SkillManager), lanciata (cast) ed eseguita (effects, action, handler); src/pachimud/skill/"
tags: [skill, spells, yaml, casting]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/skill/
---
# Skill e magie: dati YAML, lancio, effetti, azioni

**Scopo.** Un'abilita' (`kind: skill`) o una magia (`kind: spell`) e' un file YAML in `packs/classic/definitions/skills/<id>.yaml` (71 skill, 163 magie; il nucleo non ne ha, vedi [/modules/packs-classic.md](/modules/packs-classic.md)).
Il codice Python in `src/pachimud/skill/` carica i dati, esegue il lancio (`cast`), applica gli `effects:` dichiarativi e chiama un `handler:` Python solo
per cio' che i dati non descrivono. Le magie con handler specifici sono in [/modules/skill-spells.md](/modules/skill-spells.md).

## File chiave

| file | ruolo | simboli |
|---|---|---|
| `skill/schema/loader_skill.py` | modello Pydantic del YAML | `LoaderSkill` (`title`, `names`, `message`), `SkillAction`, `ActionStep`, `ActionCheck`, `STEP_FIELDS` |
| `skill/manager.py` | carica a strati, traduzioni, ricerca per nome | `SkillManager.load_skills/load_translations/find/known/affect_skill` |
| `skill/casting.py` | comando `cast`/`recall`/`mind` | `cast`, `_may_cast`, `_cast_target`, `_concentrate`, `mana_cost`, `cast_level`, `spell_level`, `spell_fail_max`, `find_spell`, `must_recall`, `say_spell`, `cast_for_trigger` (MPCAST), `_start_fight_after_cast` |
| `skill/effects.py` | esecutore degli `effects:` | `run_effects`, `_EFFECTS`, `_OBJECT_EFFECTS`, `run_object_effects`, `apply_affect`, `revert_affect`, `heat_blind`, `_blocks_effect` |
| `skill/handlers.py` | hook Python delle magie | `@spell_handler`, `@object_handler`, `run_handler`, `run_object_handler`, `resolve_handler`, `load_builtin_handlers`, `CAST_WORD`, `CAST_REST` |
| `skill/actions.py` | abilita' d'azione in YAML (`action:`) | `perform`, `FACTS`, `Facts`, `STEPS`, `is_fact` |
| `skill/expr.py` | formule dei dati, senza `eval` | `evaluate`, `variables` |
| `skill/memorize.py` | memorizzazione (stregoni) | `tick_memorize`, `interrupt_study`, `stop_learning`, `memorized`, `learning`, `max_per_spell`, `total_max` |
| `skill/followers.py` | seguaci e fascino | `charm`, `decharm`, `stop_follower`, `circle_follow`, `too_many_followers` |
| `skill/summoning.py` | effetto `summon` | `summon`, `adopt`, `referenced_mob_vnums` |
| `skill/syllables.py` | parole di potere | `garble` |

## Struttura del YAML (`LoaderSkill`)
- Comuni: `skill_id`, `kind` (`spell`|`skill`), `name` (quello che si digita), `description`, `levels: {classe: livello}`, `disabled`, `messages`.
- Magia: `mana`, `beats` (attesa in pulse), `fail` (malus in combattimento), `min_position`, `targets` (`CHAR_ROOM`, `FIGHT_VICT`, `FIGHT_SELF`, `SELF_ONLY`,
  `SELF_NONO`, `IGNORE`, `CHAR_WORLD`, `OBJ_INV`, `OBJ_ROOM`, `OBJ_EQUIP`, `OBJ_WORLD`), `violent`, `element` (`fire`,`elec`,`cold`,`energy`,`acid`,`poison`,`blunt`,`pierce`,`slash`,`drain`),
  `saving`, `item_types` (`potion|scroll|wand|staff|ointment`; `[]`=nessuno), `effects`, `handler`, `object_handler`, `affects` (nomi degli effetti messi dall'handler, per messaggi di fine e `look`), `max_learn` (95).
- Abilita': `action:` (sotto) oppure comando Python.
- `params: {chiave: intero}`: i numeri propri della magia o abilita' (durate, soglie, margini, danni massimi); l'handler li legge con `LoaderSkill.param(chiave)` e i comandi con `skill_param` (`command/fight_skills.py`); chiave mancante = `KeyError` col nome, nessun valore di serie in Python. Restano in codice formule e dadi (`roll(level + 2, 8)`).
- `messages`: chiave -> testo o `{lingua: testo}`; si usano come `skill:<id>.<chiave>`. Convenzioni: `cast.you/room`, `hit|miss|kill.you/victim/room`, `player.<k>/target.<k>/room.<k>`, `name`, `wear_off`.
  Traduzioni extra in `skills/<id>.<lingua>.yaml` (solo `messages`; skill o chiave ignota = avviso).
- Livelli per classe possono arrivare anche dalla classe (`skills:` della classe, `character/classes/overlay.py::apply_skill_overlay`, solo `setdefault`).
- Caricamento a strati (`config/layers.py::load_layered`, chiave `skill_id`): stesso id sostituisce (o `extends`), `disabled: true` toglie, file con punto nel nome saltati (`skip_dotted`).

## Flusso del lancio (`casting.cast`)
1. `find_spell` (nome piu' lungo che combacia, anche nomi di altre lingue) -> `_may_cast` (posizione, soundproof, modo: psionici solo `mind`, stregoni/libro solo `recall`, classe con livello sufficiente).
2. `violent` + stanza `PEACEFUL` -> rifiuto; `_cast_target` (oggetto o creatura; immortal mob, `can_fight`, `SELF_NONO`; `_target` risolve `IGNORE`/`OBJ_WORLD` come chi lancia, `CHAR_WORLD` via `travel._find_world`).
3. `mana_cost` = `max(skill.mana, 100 // max(2, 2 + cast_level - spell_level))`; `_concentrate`: mana (o copia memorizzata in `recall`), `say_spell`, `set_wait(beats)` anche se fallisce, tiro `randint(1, spell_fail_max) > percentuale imparata` -> concentrazione persa, meta' mana, `learn_from_mistake`.
4. Stanza `NO_MAGIC` (non per `mind`), `NO_MIND` (solo `mind`): niente mana speso. Poi `ch.message("skills.cast.ok")`, mana tolto (o `forget` in `recall`), testo `cast.you/room`.
5. Su oggetto: `run_object_effects`; con `OBJ_WORLD`: `run_object_handler` con la parola; altrimenti `run_effects` con `CAST_WORD`/`CAST_REST` (ContextVar per le magie senza bersaglio, es. `conjure elemental fire`), poi `_start_fight_after_cast` (violent, non `IGNORE`, non charmato).
- Comandi che usano `cast`: `command/memorize.py` (cast/recall/mind), `command/magic_items.py` (oggetti magici, riusa `_start_fight_after_cast`), `trigger/mpcommands.py` (`cast_for_trigger`: senza classe/mana/lag/tiro).

## Effetti dichiarativi (`effects.py`, `_EFFECTS`)
`run_effects` scorre `skill.effects` in ordine (si ferma se il bersaglio muore), poi **sempre** `run_handler` (l'handler gira dopo gli effetti).
| type | note |
|---|---|
| `damage` | `amount` (formula), `area` (tutta la stanza tranne il gruppo), `save` (tipo di tiro: dimezza; `annul: true` annulla), `to_hit`, `heat_blind`, `weapon_die` |
| `heal` / `restore` | punti ferita / mana-movimento fino al massimo (`max_minus`, `heal_dying`) |
| `affect` | `name`, `duration`, modificatori `apply`/`stat`, `join`, `unless_affected`, `already_to`, `position`; usa `apply_affect` (mods derivati `ac`, `hitroll`, `damroll`, `saving_*`, `spellfail`, `immune`, `susc`, `m_immune`, `poly_*` non toccano i punteggi) |
| `summon` / `charm` | vedi `summoning.py` / `followers.charm` (`kind`) |
| `poison` / `cure_poison` / `remove_affect` | veleno (`object.trap.apply_poison/cure_poison`), `names` da togliere |
- Filtri comuni (`_blocks_effect`): `unless_affected`, `players_only`, `hold_immune` (`fight/immunity.holds_immune`), `shielded_by` (es. `MINDBLANK` + `saves_spell`). Il primo che scatta ferma TUTTA la magia (`return`).
- Effetti per oggetto bersaglio (`_OBJECT_EFFECTS`): `object_flag`, `object_flags`, `object_unflags` (`weight_factor`, `unless`).
- `apply_affect`: `affects[name]=durata` + `affect_mods[name]=scarti` (si salvano e si ripristinano con `revert_affect`); `FLYING` rifiutato in stanza `NO_FLY`; un punteggio non scende sotto zero.
- Formule (`expr.evaluate`): interi, `+ - * // %`, confronti, `and/or/not`, `a if c else b`, `dice() number() min() max()`; tutto il resto e' errore. `variables` serve a `validate`.

## Abilita' d'azione (`action:` + `actions.perform`)
Eseguita da un comando `type: skill` in `definitions/commands/*.yaml` (es. `fight.yaml`); oggi 4 skill (`bash`, `kick`, `spring_leap`, `berserk`; `tests/skill_action_snapshot.py` le blocca).
Ordine: `peaceful` -> `ability` (classe, `_can`) -> bersaglio (nominato o chi combatte; `no_target`, `self_target`) -> `checks` (primo `if` vero: `say`, stop) -> `before` -> `roll`
(fallisce se > min(100, imparata)) -> `success` / `failure`. Passi (`STEPS`): `damage` (+`to_hit`), `message` (`player|target|room.<key>`), `position`, `wait`, `learn`, `mana`, `affect`, `update_pos`; ognuno con `if` e `who: actor|victim`.
Formule leggono `FACTS` (`level`, `victim_level`, `pulse`, `mounted`, `attackers`, `victim_ac`, `victim_reaction`, `too_big`, `self`, `fighting`, `position`...), i nomi `Position`, `affected_<effetto>`, o il livello in una classe (0 se assente).
Cio' che cerca oggetti/porte/altre creature resta Python (`command/fight_skills.py`, `class_skills.py`...): `docs/abilita-yaml.md`.

## Memorizzazione
`memorize` mette in coda uno studio (`learning(ch)`), `character/regen.py` chiama `tick_memorize` a ogni tick: durata in tick per livello (`balance.skills.study_levels`), aggiunge a `memorized(ch)` se c'e' posto (`max_per_spell`, `total_max`). Si interrompe con alzarsi/dormire/fuggire/combattere (`interrupt_study`, chiamata anche da `fight/combat.py` e `command/declared.py`) e rimuove `MEDITATE`.
`recall` lancia una copia memorizzata senza mana (`forget`).

## Persistenza
Nessuna tabella propria: percentuali in `character.skill_percentages`, effetti in `affects`/`affect_mods`, memorizzati/in studio sul personaggio (`memorized`, `learning`).

## Punti di estensione
- `@spell_handler("nome")` / `@object_handler("nome")` (Registry `spell_handler`/`object_handler`; anche da estensioni; oppure `handler: pacchetto.modulo:funzione`). Firma `(skill, caster, target, level)`.
- Nuovi file YAML in una cartella di contenuti aggiuntiva (strati), traduzioni `<id>.<lingua>.yaml`, `class.skills`.
- Voce nuova di `effects:`: aggiungere a `_EFFECTS` (non c'e' registro: da verificare se serve un hook).

## Test
`tests/test_casting.py`, `test_skill_handlers.py`, `test_skill_actions.py`, `skill_action_snapshot.py`, `test_spells_damage.py`, `test_spells_affects.py`, `test_memorize.py`, `test_skill_names.py`, `test_class_skills.py`, `test_passive_skills.py`, `test_summon_content.py`.

## Collegamenti
[/modules/fight.md](/modules/fight.md) (`damage`, `learn_from_mistake`, `set_wait`), [/modules/skill-spells.md](/modules/skill-spells.md), [/modules/command-core.md](/modules/command-core.md), [/modules/character.md](/modules/character.md),
[/features/triggers.md](/features/triggers.md) (`mpcast`), [/features/mercenaries.md](/features/mercenaries.md); `docs/abilita-yaml.md`, `docs/estendere.md`, `docs/contenuti.md`.

[^src]: letti `skill/{manager,handlers,expr,actions,casting,effects,memorize,schema/loader_skill}.py`, `character/classes/overlay.py`, `definitions/skills/{bash,fireball}.yaml`, `docs/abilita-yaml.md`.
