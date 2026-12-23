# Come si fa: cambiare una classe che c'è già

In cinque minuti il `barbarian` del pacchetto classic diventa il **Berserkr**: stesse regole, stesse abilità, stessi titoli, ma un altro nome e
un'altra descrizione, e la classe di serie non compare più col suo vecchio nome. Niente Python, niente da modificare nei file di PachiMud.
Per una classe tutta nuova vedi [Una classe nuova](classe.md); il riferimento dei campi è in [Estendere PachiMud](../estendere.md#una-classe).

## Come funziona

I contenuti si leggono a strati: il tuo strato viene dopo quello di serie. Un file `classes/barbarian.yaml` nei tuoi contenuti, con lo
**stesso `class_id`**, si fonde sopra la classe di serie, e con `extends: barbarian` tiene tutto il resto (esperienza, THAC0, titoli, capacità,
`index`). Quello che scrivi sostituisce, il resto resta.

L'id interno **non cambia**: è lui che nominano le razze (`class_max_level`), le abilità (`levels`), il flag `ANTI_BARBARIAN` e i personaggi già
salvati. Cambia solo ciò che il giocatore legge.

## Prima di cominciare

Serve un `pachimud.yaml` con una cartella di contenuti tua (`definition_path`), come nel [howto della classe nuova](classe.md#prima-di-cominciare).

## 1. La classe

`definitions/classes/barbarian.yaml`:

```yaml
extends: barbarian
class_id: barbarian        # lo stesso della classe di serie: è questo che la sostituisce
name: Berserkr
abbreviation: Be           # la sigla nelle liste (opzionale)
description: Un guerriero invasato dalla furia.
# titles: [...]            # opzionale: i titoli per livello; una lista si sostituisce per intero
```

Non scrivere `index`: arriva da `extends` ed è il bit multiclasse dei personaggi già salvati (cambiarlo li sposterebbe su un'altra classe). Per cambiare le capacità si usa `+abilities`
e `-abilities`, come per una classe nuova.

## 2. I testi

Il giocatore legge i testi dal locale, non dal file della classe. Si riscrivono le **stesse chiavi di serie**, in tutte e due le lingue.

`definitions/locales/it/classi.yaml`:

```yaml
class:
  barbarian:
    name: Berserkr
    description: Un guerriero invasato dalla furia, che combatte senza paura del dolore.
```

`definitions/locales/en/classi.yaml`:

```yaml
class:
  barbarian:
    name: Berserker
    description: A warrior seized by fury, fighting without fear of pain.
```

## 3. Controllare

```bash
pachimud validate --strict
pachimud locale check
```

```text
0 errori, 0 avvisi (3 strati di contenuti).
```

Poi riavvia il server (i contenuti si leggono all'avvio): nel menu delle classi e in `score` compare **Berserkr**.

## 4. I testi di serie che dicono «barbaro»

Cambia il nome della classe, non le frasi che la citano a parole: le descrizioni di `bash`, `kick`, `berserk` e simili. Si cambiano allo stesso modo, ridefinendo nel tuo locale la loro chiave (`skill:<id>.<chiave>` per le abilità, `class.<id>...` per
le classi). `pachimud locale check` non te le segnala, perché non sono errori: cerca «barbar» nei cataloghi di serie (`grep -ri barbar definitions/locales`) e decidi.

## Perché non un id nuovo

Un file `classes/berserkr.yaml` con `extends: barbarian` crea una classe **in più**: il barbaro resta, e non lo si nasconde senza guai.
Con `disabled: true` sul `barbarian` la classe sparisce, ma tutto ciò che la nomina resta appeso: `validate` dà un errore per la formula di
`kick` (usa `barbarian`) e un avviso per ogni abilità con `levels: {barbarian: ...}`, e le razze devono ammettere l'id nuovo. Va bene se
vuoi davvero rifare quei riferimenti; per un semplice cambio di nome non serve.

## Se qualcosa non va

| Sintomo | Di solito è |
|---|---|
| Compare ancora «Barbaro» | manca la chiave nel locale (passo 2) o il file è nell'altra lingua soltanto |
| Nella lista ci sono sia «Barbaro» sia «Berserkr» | l'id del file è diverso da `barbarian`: è una classe nuova, non una sostituzione |
| Le modifiche non si vedono | il server legge i contenuti all'avvio: riavvialo |
