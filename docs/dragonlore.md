# Consapevolezza del drago (estensione `dragonlore`)

Si attiva con `extensions: [pachimud.extras.dragonlore]`. Obiettivo di profilo ALITO PESANTE (contatore `dragon_awareness`, target 1).

- **Comando**: `dragonlore` (`consapevolezza`) mostra lo stato; `dragonlore study` davanti a un mob con la spec `saggio_dei_draghi` la acquisisce.
- **Stato**: tabella `ext_dragonlore` (`slain`, `aware`).
- **Regole inventate** (costanti in `service.py`): serve aver ucciso almeno 1 mob di razza `dragon`, si pagano 5000 monete, una volta sola;
  da consapevoli i soffi (`fight/breath.py`, soffi fissi) fanno il 40% di danno in meno, tramite il nuovo punto di estensione `breath_resistance`.
- **Mondo**: nessun saggio incluso; per crearlo basta `spec: saggio_dei_draghi` nel mob.
- **Limiti**: valori non configurabili da YAML; nessun avviso dei soffi in arrivo; i draghi uccisi si contano solo da quando l'estensione e' accesa.
