# Mob vivi

I mob non restano immobili dove li mette il reset: vagano, tornano a casa, raccolgono, aiutano e cercano un'arma migliore. Il codice sta
in `src/pachimud/mob/behavior.py`, il giro parte da `mobile_activity` (ogni `pulse_mobile`, 30 pulse = 7,5 s).

## Interruttore (`pachimud.yaml`)

```yaml
mobs:
  alive: true          # interruttore generale: false ferma tutto quello che segue
  wander: true         # vagare (mobile_wander)
  home_return: true    # un SENTINEL spostato torna a casa (SentinelBackHome)
  scavenge: true       # SCAVENGER raccoglie gli oggetti a terra (MobScavenge)
  assist: true         # aiutare chi e' dei suoi (AssistFriend) e GUARDIAN (mobile_guardian)
  better_weapon: true  # in combattimento impugna l'arma migliore (FindABetterWeapon)
  hunting: flag        # flag | aggressive | all | off (vedi «Inseguimento e paura»)
  hunt_distance: 10
  hunt_ticks: 2
  afraid_levels: 5
  sleep_empty_zones: false  # true: i mob delle zone senza giocatori non vagano ne' raccolgono
```

`sleep_empty_zones` (estensione, spenta di serie) risparmia CPU nei mondi grandi: un mob in una zona dove non c'e' nessun
giocatore (link dead compresi) non vaga, non raccoglie e non torna a casa; combattimento, aggressivita', trigger e `spec` restano
uguali. Appena entra qualcuno nella zona i suoi mob riprendono a vivere. Altri tetti in `docs/prestazioni.md`.

Il default e' tutto acceso. `alive: false` lascia i mob fermi dove li mette il reset; aggressivita', odio e i flag che cambiano le
abilita' (`HUGE`, `DEADLY`) non dipendono da qui.

## Flag dei mob (campo `flags:` del mob)

| Flag | Effetto |
| --- | --- |
| *(nessuno)* | vaga: ogni giro, con `k` uscite libere resta fermo 3 volte su `3 + k`, altrimenti ne sceglie una a caso |
| `SENTINEL` | non vaga; se un reset lo ha messo in una stanza e finisce altrove (spinto, in fuga, evocato) ci torna lungo la strada piu' corta, o con una nuvola di fumo se non c'e' strada |
| `STAY_ZONE` | non esce dalla zona della stanza in cui si trova |
| `SCAVENGER` | raccoglie l'oggetto piu' caro che puo' portare (4 volte su 5; non nelle stanze `PEACEFUL`, non i cadaveri) e un umanoide ogni tanto indossa quello che porta |
| `WIMPY` | non aiuta nessuno; se `AGGRESSIVE` attacca solo chi non e' sveglio |
| `AGGRESSIVE` | attacca i giocatori (non quelli con `nohassle`) e i mob `ANNOYING` |
| `META_AGG` | attacca chiunque veda che non sia della sua razza o del suo gruppo, mob compresi (non il padrone, non un giocatore con `nohassle`) |
| `ANNOYING` | e' attaccato anche dai mob aggressivi |
| `HUNTING` | insegue chi gli fugge |
| `AFRAID` | fugge dai giocatori molto piu' forti |
| `NOCHASE` | non insegue nessuno |
| `GUARDIAN` | se e' un seguace affascinato difende il padrone da chi lo attacca (`guard`, `guard on`, `guard off` via `order`) |
| `HUGE` | si pugnala e si butta a terra (`backstab`, `bash`) solo se si e' giganti; non si sposta con `telekinesis` |
| `DEADLY` | il suo veleno (`poison`) uccide invece di avvelenare (danno `max(10, PF * 2)`) |

Un mob non vaga mai se combatte, dorme o e' seduto, segue qualcuno, e' affascinato, in sella o cavalcato, e' comandato (`switch`) o sta
correndo verso chi gli ha sparato. Vagando non entra mai in stanze `NO_MOB` o `DEATH`, non attraversa porte chiuse ne' uscite
da scalare, non esce dalla zona con `STAY_ZONE`; un pesce resta nell'acqua.

Vagando un mob paga un punto di movimento per passo; `tick_mob` glielo restituisce a ogni tick (prima i mob non
rigeneravano il movimento e dopo un centinaio di passi sarebbero rimasti fermi per sempre). Un mob non entra in una stanza di una
zona che il server non ha ancora caricato: le zone si caricano la prima volta che un giocatore o un reset ne richiede una stanza.

## Scelte

- **Mob fissi:** negozianti (`shop`), banchieri, postini, locandieri (`receptionist`) e maestri (`teaches_*`) non vagano mai, anche se
  il costruttore ha dimenticato `SENTINEL`.
- **Porte:** un mob non apre porte.
- **Cadaveri:** uno `SCAVENGER` non frugra' nei cadaveri.
- **Flag con alias:** `STAY_AREA` vale `STAY_ZONE`, `META_AGGRESSIVE` vale `META_AGG`, `GUARDING` vale `GUARDIAN` (catalogo dei flag,
  `content/flags.py`); minuscole e `-` valgono come `_`.

## Inseguimento e paura

Quando un giocatore fugge (`flee`) i mob che lo combattevano possono inseguirlo. `mobs.hunting` decide quali: `flag` (di serie:
solo i mob `HUNTING`), `aggressive` (anche gli aggressivi), `all` (tutti), `off`. Con `aggressive` e `all` chi sta al suo posto
(`SENTINEL`, negozianti, maestri) non si muove, se non ha `HUNTING`. `NOCHASE` e `WIMPY` non inseguono mai.

L'inseguitore fa un passo a ogni giro dei mob lungo la strada piu' corta, al massimo `hunt_distance` passi (10) e `hunt_ticks`
tick (2). Rinuncia se la preda esce dalla zona o dal gioco, o se la strada passa da una porta chiusa o da una stanza dove il mob
non puo' entrare; poi torna alla stanza del reset (`home_return`). Se la preda fugge di nuovo i limiti ricominciano.

Un mob `AFRAID` (senza `NO_OPINIONS`) fugge appena vede un giocatore che ha almeno `afraid_levels` livelli (5) piu' di lui, anche
se sta combattendo, e non lo attacca.

L'arma migliore si sceglie sul danno medio: dadi piu' `DAMROLL` e `HITNDAM` dell'arma, contro i dadi e il bonus delle mani nude.

## `home_vnum`

Il reset segna in `mob.home_vnum` la stanza dove mette il mob. I mob creati in altro modo (evocati, caricati con `mload`) non
hanno una casa e un `SENTINEL` resta dove si trova.
