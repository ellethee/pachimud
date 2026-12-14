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
- **Non ci sono:** l'inseguimento di chi e' scappato in un'altra stanza (`MobHunt`), la paura (`ACT_AFRAID`), i bonus dell'arma nel
  confronto di `FindABetterWeapon`.

## `home_vnum`

Il reset segna in `mob.home_vnum` la stanza dove mette il mob. I mob creati in altro modo (evocati, caricati con `mload`) non
hanno una casa e un `SENTINEL` resta dove si trova.
