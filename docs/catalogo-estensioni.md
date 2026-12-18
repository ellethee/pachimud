# Catalogo delle estensioni

PachiMud porta con sé 17 sistemi di gioco opzionali: clan, mercato, mercenari, wilderness e così via. Questa pagina dice cosa fa
ciascuno, come si accende e cosa serve per vederlo in gioco. Per **scriverne uno**, invece: [Sistemi opzionali](estensioni-opzionali.md)
ed [Estendere PachiMud](estendere.md).

## Accendere e spegnere

1. Aggiungi il sistema a `extensions` in `pachimud.yaml` (per spegnerlo, toglilo):

    ```yaml
    extensions: [pachimud.extras.clan, pachimud.extras.gather]
    ```

2. Se nella tabella qui sotto ha una **tabella nel database** e il database esiste già, fai un backup e poi `pachimud db upgrade`.
3. Riavvia il server. `pachimud doctor` controlla prima che configurazione, contenuti e database siano a posto.

Spegnere un sistema non cancella i suoi dati: restano nel database e tornano quando lo riaccendi. `pachimud.yaml.example` li accende tutti.

## Si usano appena accesi

Non chiedono contenuti nel mondo.

| Estensione | Cosa aggiunge | Comandi | Database |
|---|---|---|---|
| `challenge` | Sfide uno contro uno fra giocatori, con vittorie, sconfitte e punti | `challenge` (`sfida`) | `ext_challenge` |
| `clan` | Clan con livelli sociali e militari, diario, gloria, elezione dei Capiclan, canali propri. I clan li fondano gli Immortali | `clanlist` (`cllista`), `claninfo` (`clinfo`), `clanleave` (`clesci`), `clanadd` (`claggiungi`), `clanremove` (`cltogli`), `clanlevel` (`clcambia`), `clantitle` (`cltitolo`), `clanvote` (`clvoto`), `clanshout` (`clurlo`), `clansay` (`cldico`), `clandiary` (`cldiario`), `clanmerc` (`clmercenario`), `noclan`. Immortali: `clanfound`, `clandisband`, `clanglory` | `clan`, `clan_member`, `clan_diary` |
| `necromancer` | La classe Necromante, con le sue magie e le anime da prelevare dai cadaveri e assorbire | abilità e magie della classe | `ext_necromancer` |
| `psionic` | La classe Psionico, con 18 poteri mentali (si lanciano con `mind`) e 15 abilità. Nel nucleo restano la capacità di classe `psionic` e `telepathy` | `mind` (`penso`), `doorway`, `portal`, `summon`, `canibalize` (`cannibalizzo`), `flame` (`fiamme`), `aura`, `great`, `blast`, `hypnotize` (`ipnotizzo`), `scry` (`scruto`), `psinvis`, `adrenalize` (`adrenalizza`), `meditate` (`medito`), `shield` (`scudo`), `esp` | nessuna |
| `runes` | Rune da accumulare, oggetti runati che usa solo il proprietario. Le rune le danno gli Immortali o i premi delle missioni | `runes`, `runed` (`runati`), `sacrifice` (`sacrifico`), `runemount` (`runacavalcatura`). Immortali: `giverunes`, `runeobject` | `ext_runes` |

## Chiedono i clan

Vanno accese insieme a `pachimud.extras.clan`.

| Estensione | Cosa aggiunge | Comandi | Cosa mettere nel mondo | Database | Guida |
|---|---|---|---|---|---|
| `clanwar` | Guerre fra clan: dichiarazione, 48 ore di attesa, 24 ore di guerra a punti | `clanwar` (`clguerra`) | niente; i tempi si cambiano in `extension_settings.clanwar` | `clan_war` | [Guerre di clan](guerre-di-clan.md) |
| `expedition` | Spedizioni di clan in una zona a tempo, con premi al clan. Un riavvio annulla quelle in corso | `expedition` (`spedizione`) | un `expedition*.yaml` nella zona | nessuna | [Spedizioni di clan](spedizioni-di-clan.md) |
| `joust` | Giostre fra due clan, N contro N in un'arena, a morte senza perdite. Un riavvio annulla quelle in corso | `joust` (`clgiostra`) | un `joust*.yaml` nella zona dell'arena | nessuna | [Giostre di clan](giostre.md) |

## Chiedono contenuti nel mondo

Accese da sole non danno errori, ma finché il tuo mondo non le usa non si vede niente.

| Estensione | Cosa aggiunge | Comandi | Cosa mettere nel mondo | Database | Guida |
|---|---|---|---|---|---|
| `bounty` | Chi uccide un mob protetto prende una taglia e un cacciatore sulle sue tracce | `ransom` (`riscatto`), `hunters` (`cacciatori`) | mob col flag `PROTECTED`, mob cacciatori con `spec: cacciatore_di_taglie`, una stanza con `spec: guarnigione` dove pagare | `ext_bounty` | |
| `casino` | Slot machine con jackpot progressivo | `play` (`gioca`) | una stanza con `spec: casa_da_gioco`; puntate e jackpot in `extension_settings.casino` | `ext_casino` | [Casa da gioco](casa-da-gioco.md) |
| `dragonlore` | Chi ha ucciso un drago può studiarli e subire meno danni dai soffi | `dragonlore` (`consapevolezza`) | mob di razza `dragon` e un saggio con `spec: saggio_dei_draghi` | `ext_dragonlore` | [Consapevolezza del drago](dragonlore.md) |
| `favor` | Divinità a cui votarsi, con favore da guadagnare e da spendere | `devote` (`devoto`), `tribute` (`tributo`, `sacrifica`), `invoke` (`invoca`, `prega`) | un `deities*.yaml` e una stanza con `spec: altare` | `ext_favor` | [Divinità e favore](favori.md) |
| `gather` | Erbe, minerali e legname da raccogliere. Un riavvio riempie i giacimenti | `gather` (`raccogli`) | un `gather*.yaml` nella zona e gli oggetti da trovare | nessuna | [Raccolta di materie prime](raccolta.md) |
| `invasion` | Zone invase secondo un calendario, scalpi, un fabbro che ripara e riforgia | `invasions` (`invasioni`), `repair` (`ripara`), `reforge` (`riforgia`), `eye` (`occhio`) | un `invasion*.yaml` nella zona, un mob con `spec: fabbro`; frequenza e costi nella sezione `invasions:` di `pachimud.yaml` | `ext_invasion` | [Invasioni](invasioni.md) |
| `market` | Economia fra giocatori: bancarelle, ricette, inserzioni, licenza di Mercante | `market` (`mercato`) | oggetti con il campo `market:` (le ricette) e stanze col flag `MARKET_STALLS` | `ext_market` | |
| `maze` | Labirinti generati mentre si gioca. Un riavvio li cancella | nessuno: si aprono con le azioni dei trigger `mpgenerate`, `mpdestroy`, `mpclean` | un `mazes*.yaml` e un trigger che li generi | nessuna | [Labirinti](labirinti.md) |
| `mercenary` | Mob da assoldare. Un riavvio li congeda | `hire` (`assoldo`), `mercenaries` (`mercenari`), `dismiss` (`congedo`) | un agente con `spec: agente_mercenari` e `agency:`, e mob con il campo `mercenary:` | nessuna | [Mercenari](mercenari.md) |
| `wild` | Wilderness: mappe a celle create man mano che si esplora, con la X dove sei | `location` (`posizione`), `surroundings` (`dintorni`). Immortali: `wildlink` (`ingressowild`) | un `wild*.yaml` nella zona e un'uscita che ci porti | nessuna | [La wilderness](wild.md) |

## Provarle senza scrivere niente

Il mondo di serie (Ravnfjord) non usa questi sistemi. Per alcuni c'è un esempio pronto nel repository, da aggiungere come strato in
`pachimud.yaml`:

| Per provare | Riga in `pachimud.yaml` |
|---|---|
| `casino`, `dragonlore`, `expedition` | `extra_definition_paths: [examples/eventi]` |
| `gather` | `extra_definition_paths: [examples/gather]` |
| `wild` | `extra_definition_paths: [examples/wild]` |

Con `examples/wild`, `pachimud validate` avvisa che la stanza 400018 è definita due volte: è voluto, l'esempio la ridefinisce per
aggiungere a Ravnfjord l'uscita verso la wilderness.
