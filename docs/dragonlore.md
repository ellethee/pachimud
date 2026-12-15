# Consapevolezza del drago (estensione `dragonlore`)

Si attiva con `extensions: [pachimud.extras.dragonlore]`. Obiettivo di profilo ALITO PESANTE (contatore `dragon_awareness`, target 1).

- **Comando**: `dragonlore` (`consapevolezza`) mostra lo stato; `dragonlore study` davanti a un mob con la spec `saggio_dei_draghi` la acquisisce.
- **Stato**: tabella `ext_dragonlore` (`slain`, `aware`).
- **Regole inventate** (costanti in `service.py`): serve aver ucciso almeno 1 mob di razza `dragon`, si pagano 5000 monete, una volta sola;
  da consapevoli i soffi (`fight/breath.py`, soffi fissi) fanno il 40% di danno in meno, tramite il nuovo punto di estensione `breath_resistance`.
- **Mondo**: nessun saggio nel mondo di serie; per crearlo basta `spec: saggio_dei_draghi` nel mob. L'esempio sta in `examples/eventi/zones/estensioni/` (sala da gioco, faglia con `expedition.yaml` e un drago minore che soffia fuoco, studio del saggio): per provarlo si mette `examples/eventi` in `extra_definition_paths`.
- **Limiti**: valori non configurabili da YAML; chi ha la consapevolezza riceve un avviso («riconosci i segni del soffio in arrivo») quando un mob inspira per soffiare (nuovo punto di estensione `breath_warning`); i draghi uccisi si contano solo da quando l'estensione e' accesa.
