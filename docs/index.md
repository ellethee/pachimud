---
template: home.html
hide:
  - navigation
  - toc
---

# PachiMud

Server MUD in Python, in stile **Diku**: i contenuti (classi, razze, abilità, tabelle, zone, testi in italiano e inglese) sono file
YAML, le estensioni sono pacchetti Python, i personaggi stanno in PostgreSQL o SQLite.

```bash
git clone https://github.com/ellethee/pachimud.git && cd pachimud
cp .env.example .env && docker compose up -d --build
```

## Dove andare

- **[Gestire un server](gestione-server.md)**: installazione, configurazione, primo immortale, backup e aggiornamenti.
- **[Contenuti](contenuti.md)**: scrivere zone, classi e abilità e controllarle con `pachimud validate`.
- **[Estensioni](estendere.md)**: aggiungere comandi, incantesimi e regole in Python. Quelle già pronte (clan, mercato, mercenari...) sono nel
  [catalogo](catalogo-estensioni.md).
- **Come si fa**, passo per passo: [una classe nuova](howto/classe.md), [un'estensione](howto/estensione.md),
  [portare un mondo da Diku](howto/diku.md).
- **[Rilasci](rilascio.md)** e **[Changelog](changelog.md)**.
