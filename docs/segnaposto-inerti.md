# Segnaposto inerti (F11.8 punto 3)

Misura del 2026-12-01 e rimozione dei nomi accettati dal catalogo ma che nessun codice legge: `spec_proc` (`spec/catalog.py`) e flag (`content/flags.py`). Un nome tolto non esiste piu' per `validate` (`spec-unknown`, `flag-unknown`): nessun contenuto del mondo di prova ne usava uno (`validate --strict` era e resta pulito). Non si tocca nessuna enum, nessun dato salvato e nessun file di razza/zona: sono voci del catalogo (validazione, JSON Schema, alias). Un'estensione che voglia reintrodurne uno lo registra con il suo comportamento (`@mob_special` per le spec; per i flag basta leggerlo nel codice e aggiungerlo a `tables/flags.yaml` nel suo strato; dal F11.12 il catalogo sta li' e `IMPLEMENTED` e' diventato il campo `implemented`, default `true`).

## Come si e' misurato

- **spec**: nel catalogo con tutte le estensioni accese, stato `inert` e nessun handler registrato (`@mob_special`...); poi grep del nome (snake e CamelCase) su codice, YAML, test e documenti.
- **flag**: voci del catalogo fuori da `IMPLEMENTED`; per ognuna grep del nome e degli alias in tutto `src/pachimud/` (nucleo ed estensioni), escluse le definizioni delle enum.
- **incantesimi**: ogni `kind: spell` di nucleo ed estensioni senza `effects`, `handler`, `object_handler` ne' `affects`: **nessuno** (il dato dell'audit, ~150, era di prima di F10.15).

## Numeri

| tipo | prima | tolti | restano |
|---|---|---|---|
| spec mob | 98 voci (68 inerti) | 68 | 30 |
| spec object | 18 voci (17 inerti) | 17 | 1 |
| spec room | 22 voci (20 inerti) | 20 | 2 |
| flag stanza | 45 voci (14 fuori da `IMPLEMENTED`) | 14 | 31 |
| flag mob | 54 voci (34 fuori da `IMPLEMENTED`) | 32 | 22 |
| flag oggetto (extra) | 44 voci (11 fuori da `IMPLEMENTED`) | 10 | 34 |
| flag oggetto (indossabile) | 18 voci (0 fuori da `IMPLEMENTED`) | 0 | 18 |
| flag uscita | 3 voci (0 fuori da `IMPLEMENTED`) | 0 | 3 |
| incantesimi | 191 | 0 | 191 |

Totale tolto: 105 spec_proc e 56 flag.

## spec_proc tolte

Il nome e' in `spec_<CamelCase>`; l'elenco e' per tipo.

### mob (68)

`spec_AcidoCorrosivo`, `spec_AlberoGiganteCanalone`, `spec_Alchimista`, `spec_Arciere`, `spec_BancoMetalli`, `spec_Beholder`, `spec_Berserk`, `spec_BrigantiMercante`, `spec_Cittadino`, `spec_CollezionistaRari`, `spec_ComandanteGuarnigione`, `spec_CorpoEmpyrea`, `spec_CreaturaSabbia`, `spec_DiavoloDellaFossa`, `spec_DisponeMoneteRandom`, `spec_DistruggiCorpi`, `spec_ElfoScuro`, `spec_EsplodeAllaMorte`, `spec_Fastidioso`, `spec_GettoAcido`, `spec_GiganteNuvole`, `spec_GiganteTempeste`, `spec_Giocoliere`, `spec_GolemFerro`, `spec_Greel`, `spec_Grick`, `spec_GuardiaCapitale`, `spec_GuardianoCombattente`, `spec_GuardianoGilda`, `spec_GuardianoMausoleoFamiglia`, `spec_GuardianoOrdineCivicoLystar`, `spec_GuardianoRazza`, `spec_GuardianoReginaUominiSerpente`, `spec_GuidaTuristica`, `spec_Idra`, `spec_IncantesimiFreddo`, `spec_Kraken`, `spec_Lamia`, `spec_LanciaRagnatele`, `spec_LucertolaFolgorante`, `spec_MangiaIdioti`, `spec_Medusa`, `spec_MelmaVerde`, `spec_MobLanciaIncantesimo`, `spec_MobSucchiaEnergia`, `spec_MostroFango`, `spec_NegozianteAnimali`, `spec_NegozianteCavalcature`, `spec_NegozianteFinimenti`, `spec_Nosferatu`, `spec_Ombra`, `spec_Paralizzante1`, `spec_Paralizzante2`, `spec_PredatoreEtereo`, `spec_RaccogliTesori`, `spec_Replicante`, `spec_Rigenerante`, `spec_ScappaConTeletrasporto`, `spec_SciameMortale`, `spec_Seppia`, `spec_SoffioRisucchiante`, `spec_SucchiaEnergia`, `spec_TrasformaRunati`, `spec_Tritone`, `spec_VampiriEmpyrea`, `spec_VivernaRossa`, `spec_VivernaVerde`, `spec_Yogoloth`

### object (17)

`spec_Brinante`, `spec_Ciambella`, `spec_CristalloNero`, `spec_ExtraServoInferi`, `spec_Fischietto`, `spec_FontanaCuratrice`, `spec_FontanaMagica`, `spec_OggettoDannato`, `spec_PergamenaApprendimento`, `spec_Portale`, `spec_PortaleGrigio`, `spec_RichiedeConoscenza`, `spec_Sapone`, `spec_ScheletroGnomo`, `spec_SlotMachine`, `spec_SpadaMalvagia`, `spec_Trabucco`

### room (20)

`spec_AllestimentoCavalcatura`, `spec_ApritiSesamo`, `spec_Biblioteca`, `spec_CastelloArpa`, `spec_CastelloFineQuest`, `spec_CastelloGrata`, `spec_CastelloStanzaCavaliere`, `spec_Discarica`, `spec_Eco`, `spec_FineQuestTempo`, `spec_Fortezza`, `spec_Glifo`, `spec_Latrina`, `spec_Passerella`, `spec_PiramideCalendarioMagico`, `spec_PiramideSpecchioMaledetto`, `spec_RondelloCastelloGN`, `spec_SalaOfferte`, `spec_StanzaDoni`, `spec_Taverna`

## spec_proc che restano (non sono inerti)

- **implementate dal nucleo**: `velenoso`, `guardia_cittadina`, `stalliere` (mob).
- **registrate da un'estensione** (nel nucleo il nome resta "riservato", cioe' `inert` finche' l'estensione e' spenta): `agente_mercenari` (`mercenary`), `cacciatore_di_taglie` (`bounty`), `fabbro` (`invasion`), `guarnigione` stanza (`bounty`).
- **alias di un campo** (`shop`, `receptionist`, `postmaster`, `stable`, `breath`, `teaches_*`/`GUILDMASTER`, `type: BOARD`, flag `BANK`): `negoziante`, `locandiere`, `postino`, `bacheca`, `banca`, i cinque `soffio_*` e i `maestro_*`.

## Flag tolti

### stanza (14)

| flag | motivo |
|---|---|
| `LARGE` | senza effetto; `SizeType.LARGE` e' un'altra cosa (Stanza grande.) |
| `DESERTIC` | nessun codice lo legge (Deserto (usa `climate: desert`).) |
| `ARTIC` | nessun codice lo legge (Artica (usa `climate: arctic`).) |
| `UNDERGROUND` | nessun codice lo legge (Sotterranea.) |
| `HOT` | nessun codice lo legge (Caldo significativo.) |
| `WET` | nessun codice lo legge (Umida.) |
| `COLD` | il freddo e' `ResistanceFlags.COLD`/`climate`; il flag di stanza non lo legge nessuno (Freddo significativo.) |
| `DRY` | nessun codice lo legge (Secca: la sete arriva prima.) |
| `FISHABLE` | nessun codice lo legge (Si puo' pescare (marcatore: non c'e' ancora la pesca).) |
| `NO_INVADERS` | nessun codice lo legge (Niente invasori.) |
| `HAS_WATER` | nessun codice lo legge (C'e' acqua da bere (fiume, lago).) |
| `POISONED_WATER` | nessun codice lo legge (L'acqua da bere e' avvelenata.) |
| `NO_WALL` | nessun codice lo legge (Niente muro di forza ne' di anime.) |
| `NO_ROOM_TRAPS` | nessuna logica di trappole su stanza lo legge; tolto anche dalle implicazioni di `SERVICE` (`SERVICE_FLAGS`) (Non si rilasciano trappole su stanza.) |

### mob (32)

| flag | motivo |
|---|---|
| `HATEFUL` | nessun codice lo legge (Odia chi gli somiglia.) |
| `AFRAID` | nessun codice lo legge (Teme chi gli somiglia.) |
| `HUNTING` | nessun codice lo legge (Sta cacciando qualcuno.) |
| `POLYMORPHED` | nessun codice lo legge (E' una persona trasformata.) |
| `ILLUSION` | nessun codice lo legge (E' un'illusione.) |
| `GREET` | nessun codice lo legge (Saluta chi arriva.) |
| `CLERIC` | nessun codice lo legge (Si comporta da chierico.) |
| `THIEF` | nessun codice lo legge (Si comporta da ladro.) |
| `DRUID` | nessun codice lo legge (Si comporta da druido.) |
| `MONK` | nessun codice lo legge (Si comporta da monaco.) |
| `BARBARIAN` | nessun codice lo legge (Si comporta da barbaro.) |
| `PALADIN` | nessun codice lo legge (Si comporta da paladino.) |
| `RANGER` | nessun codice lo legge (Si comporta da ranger.) |
| `PSIONIST` | nessun codice lo legge (Si comporta da psionico.) |
| `ARCHER` | nessun codice lo legge (Si comporta da arciere.) |
| `POLICE` | nessun codice lo legge (Corre in aiuto se chiamato e assiste le guardie.) |
| `QUEST_GIVER` | nessun codice lo legge (Assegna missioni.) |
| `NO_XP_IF_KNOWN` | nessun codice lo legge (Nessuna esperienza se ucciso durante il `conosci`.) |
| `FULL_XP_IF_KNOWN` | nessun codice lo legge (Esperienza piena anche durante il `conosci`.) |
| `NO_RESURRECT` | nessun codice lo legge (Non si puo' resuscitare.) |
| `WILD_MOB` | marcatore della wild che nessun codice legge (nemmeno `extras/wild`) (Appartiene alla wilderness.) |
| `NO_SKIN` | nessun codice lo legge (Il cadavere non si scuoia.) |
| `NO_SPELLS` | nessun codice lo legge (Non usa incantesimi.) |
| `NO_PSI` | nessun codice lo legge (Non usa poteri mentali.) |
| `NO_SKILLS` | nessun codice lo legge (Non usa abilita'.) |
| `POLYGLOT` | nessun codice lo legge (Conosce tutte le lingue razziali.) |
| `NO_ROOM_TRAPPER` | nessun codice lo legge (Non rilascia trappole su stanza.) |
| `NO_BUBBLE` | nessun codice lo legge (Non si imprigiona in una bolla d'aria.) |
| `NONHUMANOID_CASTER` | nessun codice lo legge (Usa incantesimi anche se non e' umanoide.) |
| `SAFE_FROM_INVADERS` | nessun codice lo legge (Gli invasori non lo attaccano.) |
| `STAY_SECTOR` | marcatore della wild che nessun codice legge (nemmeno `extras/wild`) (Si muove solo nel suo tipo di settore (mob della wild).) |
| `NECROMANCER` | nessun codice legge il flag; il Necromante e' una classe (estensione `necromancer`) (Si comporta da necromante.) |

### oggetto (extra) (10)

| flag | motivo |
|---|---|
| `METAL` | nessun codice li legge come flag; `material` e' un campo a parte dell'oggetto (Di metallo.) |
| `MINERAL` | idem METAL (Minerale.) |
| `ORGANIC` | idem METAL (Organico.) |
| `ARTIFACT` | nessun codice lo legge (Artefatto.) |
| `ANTI_SUN` | nessun codice lo legge (Soffre la luce del sole.) |
| `NO_TREAT` | nessun codice lo legge (Non si tratta con un composto alchemico.) |
| `NO_DILUTE` | nessun codice lo legge (Il composto alchemico non si diluisce.) |
| `NO_COLLECTOR` | nessun codice lo legge (Il collezionista di rari non lo cerca mai.) |
| `BARBARIAN_CAN_TAKE` | nessun codice lo legge (Il barbaro lo raccoglie anche se anti-barbaro.) |
| `ANTI_NECROMANCER` | il divieto `ANTI_<ID CLASSE>` vale gia' per ogni classe definita (anche del Necromante, che e' un'estensione) senza voce nel catalogo (Non lo usano i necromanti.) |

## Flag che restano anche se non erano in `IMPLEMENTED`

- mob `MAGIC_USER`: letto da `consider` (bonus di pericolosita'): non era inerte, ora e' in `IMPLEMENTED`.
- mob `WARRIOR`: letto da `consider` (bonus di pericolosita'): non era inerte, ora e' in `IMPLEMENTED`.
- object_extra `NO_RUNES`: letto dall'estensione `runes` (`extras/runes/service.py`): ora e' in `IMPLEMENTED`.

## Incantesimi e abilita'

- Nessun `kind: spell` e' privo di effetto (191 magie di nucleo ed estensioni: tutte hanno `effects`, `handler`, `object_handler` o `affects`). Nessuna rimossa.
- `safe_fall` (`kind: skill`, monaco 1) resta: e' una voce senza effetto **dichiarato nel suo YAML** (non c'e' il danno da caduta); toglierla cambierebbe l'elenco di `practice` del monaco. Se Luca la vuole fuori basta cancellare il file.
- Le altre skill senza riferimento letterale (`consider_*`, `lang_*`, `*_breath`) sono lette per nome composto (`f"consider_{kind}"`, `f"lang_{lingua}"`, `f"{kind}_breath"`): attive.

## Cosa non e' stato toccato e perche'

- Le enum (`MobileFlags`, `RoomFlags`...) e i bit nei dati salvati: la rimozione e' solo dal catalogo, nessun valore serializzato cambia.
- Il codice di `validate` per `spec-inert`/`flag-inert` resta: i quattro nomi di spec riservati alle estensioni sono ancora `inert` a estensione spenta, e ogni flag aggiunto al catalogo senza lettura nel codice viene segnalato.
- Gli obiettivi (`objectives`) e le colonne dei personaggi dei sistemi spenti (citati in `docs/estensioni-opzionali.md`): non sono segnaposto del catalogo, sono contatori che maturano a zero.
