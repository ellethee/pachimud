# Casa da gioco (estensione `casino`)

Estensione opzionale `pachimud.extras.casino` (da aggiungere a `extensions:`): una slot machine a tre rulli con jackpot progressivo.

## Uso
- Le stanze con la spec di stanza `casa_da_gioco` (campo `spec` della stanza) ospitano la macchina; altrove `play` risponde che serve la casa da gioco.
- `play [puntata]` (alias `gioca`): puntata in oro (di serie la minima). Stampa i rulli, l'esito e il montepremi attuale.
- Obiettivo di profilo GAMBLER: contatore `jackpots`, traguardo 1 (vincere il jackpot).

## Dati
- `extras/casino/slots.yaml`: peso di ogni simbolo sul rullo, premi del tris (multipli della puntata), premio delle due ciliegie, simbolo del jackpot.
- `extension_settings: {casino: {min_bet: 10, max_bet: 1000, jackpot_seed: 500, jackpot_share: 0.10}}` (tutte facoltative).
- Nomi dei simboli e messaggi nei cataloghi it/en dell'estensione.

## Equilibrio (RTP)
Ritorno al giocatore teorico: premi della tabella 76,9% + quota di jackpot rimessa ai giocatori (10%) = circa **86,9%**: il banco tiene circa il 13% (`service.expected_return`, verificato dal test). Il tris di sette (1 su 9261) paga il montepremi, che a regime restituisce quanto incassato (il seme lo mette il banco).

## Scelte di design (inventate)
- Tre rulli indipendenti con pesi 8/6/4/2/1 (ciliegia, limone, campana, BAR, sette); tris x4/x6/x15/x40, due ciliegie x1 (qualsiasi posizione).
- Ogni puntata versa il 10% nel montepremi; dopo il jackpot torna al seme.
- Tiro iniettabile: `service.RNG` (un `random.Random`) o parametro `rng` di `service.play`.

## Limiti
- Il montepremi e' unico per tutte le stanze e sta nella tabella `ext_casino`: sopravvive al riavvio (si salva dopo ogni partita, si rilegge all'avvio). Serve `pachimud db upgrade`.
- Nessun limite di frequenza o di perdita per giocatore.

L'esempio sta in `examples/eventi/zones/estensioni/` (sala da gioco, faglia con `expedition.yaml`, studio del saggio): per provarlo si mette `examples/eventi` in `extra_definition_paths`.
