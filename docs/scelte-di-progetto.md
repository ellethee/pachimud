# Scelte di progetto

Cose che PachiMud **non fa di proposito**: non sono lavoro da fare, e dove serve c'e' l'alternativa. Il resto dei limiti e' nelle sezioni
«Non fatto» di ogni documento.

| Scelta | Perche' e cosa fare |
|---|---|
| Niente TLS nativo | Si mette davanti un terminatore TLS (stunnel, HAProxy, nginx `stream`); con `protocols.proxy_protocol_from` il server recupera l'IP vero (`docs/sicurezza.md`). |
| Niente MSDP, websocket, webclient, MCCP3 | GMCP copre i dati (`docs/gmcp.md`); MCCP3 rompe la connessione col client di telnetlib3 (`docs/sicurezza.md`); un webclient e' un progetto a parte. |
| Niente Prometheus/OpenTelemetry, log JSON, metriche fra gli avvii | Servono una dipendenza e una porta da proteggere: bastano `perf.stats` e la riga `Metriche:` nel log (`docs/osservabilita.md`). |
| Limite di richieste di `livectl` per connessione, non globale | E' un canale per pochi strumenti fidati su un socket Unix (`docs/livectl-pachimud.md`). |
| Un solo thread di CPU | Architettura `asyncio`; il costo per spettatore nelle stanze affollate si riapre solo con molti giocatori (`docs/prestazioni.md`). |
| La ricarica a caldo non rilegge i moduli del motore ne' le librerie | Serve un riavvio (`docs/estendere.md`, «Ricarica a caldo del codice»). |
| Abilita' che restano in Python (`backstab`, `rescue`, psioniche...) | Hanno logica propria e funzionano; quelle semplici sono `action:` in YAML (`docs/abilita-yaml.md`). |
| Il pacchetto non contiene il mondo, solo i prototipi | Il mondo lo porta chi gestisce il server (`docs/contenuti.md`). |
| Prove con agenti, non con giocatori veri | Limite del metodo (`docs/test-agenti.md`). |
