# Zona `survival`: prototipi di serie

Zona di **soli prototipi** (`prototypes_only: true`: nessuna stanza, nessun reset, vnum 9998) con gli oggetti che le
abilità di sopravvivenza creano, così che funzionino anche in un'installazione senza altri contenuti:

- **13**, un bicchiere pieno d'acqua: lo trova `find water` (`creates:` di `skills/find_water.yaml`);
- **21**, un mazzo di bacche e radici: lo trova `find food` (`creates:` di `skills/find_food.yaml`) ed è la razione di `carve`, che ne cambia i
  testi con il nome della creatura.
- **17005** e **17006**, la pergamena e la penna d'oca (`NOTE` e `PEN`): con `write <foglio> <penna>` si scrive una nota;
- **3097**, **3098** e **3099**, le bacheche (`BOARD`: `board_id`, livelli minimi per leggere, scrivere e togliere); i messaggi
  stanno nel DB (tabella `board_message`) e valgono per ogni bacheca con lo stesso `board_id`;
- il mob **3008**, l'impiegato postale (`postmaster: true`): con lui nella stanza funzionano `mail`, `check` e `receive`.

Un altro strato di contenuti (`definition_path`, `extra_definition_paths`) sostituisce un prototipo con lo stesso vnum.
- gli archi **5034** (lungo, +5 di portata) e **16032** (corto) e la balestra **9438** (`FIREWEAPON`), le frecce **16010** e i
  dardi **9439** e **16011** (`MISSILE`): con `wield`, `load` e `fire`/`shoot`. `ammo_type` dice quale
  proiettile va in quale arma: **1** frecce (archi), **2** dardi (balestra).
- il mob **3005**, Giulietta la receptionist (`receptionist: true`): con lei nella stanza funzionano `rent` e `offer`.
- gli oggetti **14** (borsa) e **67**-**73** (scudo, giacca, stivali, guanti, gambali, maniche ed elmo di cuoio): li fa `tan` dai cadaveri, che ne cambia testi e CA.
