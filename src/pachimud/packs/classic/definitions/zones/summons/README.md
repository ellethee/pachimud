# Zona `summons`: prototipi di serie

Zona di **soli prototipi** (`prototypes_only: true`: nessuna stanza, nessun reset, vnum 9999): contiene i mob e gli
oggetti che le magie evocano, così che `monsum`, `animal summon`, `find familiar`, i servitori, `conjure elemental`,
`golem`, `animate dead` e `polymorph self` funzionino anche in un'installazione senza altri contenuti.

- **Mob** (114): elementali 10-13, golem 38, servitori 40-43, zombie 100, `monsum` 16034/9191/221-270, `animal summon`
  9007-9026, `familiar` 3090-3094 e le forme di `definitions/tables/polymorph.yaml`. Il vnum 9012 non esiste:
  l'intervallo di `animal_summon_1` e' ristretto a 9007-9011.
- **Oggetti**: le pietre del `conjure elemental` (5230, 5233, 5239, 5243).
- I file si mantengono a mano; i vnum necessari sono quelli che `pachimud.skill.summoning.referenced_mob_vnums` ricava dalle skill.
- Limiti: la razza è la più vicina tra quelle di `definitions/races` (`unique` se non c'è); non ci sono i flag
  `affected_by` e le immunità a danni/magia (`immune`, `susc`), tranne `weapon_immunity`; i flag di classe dei mob non
  diventano `class_id`.
- Un altro strato di contenuti (`definition_path`, `extra_definition_paths`) sostituisce un prototipo con lo stesso vnum.
