"""I numeri di bilanciamento del nucleo: i valori stanno in `definitions/tables/balance.yaml`, qui ci sono nomi, tipi e limiti.

Un mondo li cambia con un suo `definitions/tables/balance.yaml` che contiene solo le sezioni da cambiare (una lista si sostituisce
intera, una mappa si fonde voce per voce: regola di `config/tables.py`). `balance` e' l'istanza in vigore, aggiornata sul posto a
ogni `apply_tables`; `pachimud validate` controlla i nomi (terreni, tipi di oggetto, magie) in `content/tablecheck.py`."""

from pydantic import BaseModel, ConfigDict, Field, model_validator

from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.config.tables import settings


class ItemSave(BaseModel):
    """Il tiro salvezza di un tipo di oggetto contro ogni danno: l'oggetto resiste se il d20 (corretto dagli effetti) arriva a questo valore."""

    model_config = ConfigDict(extra="forbid")

    fire: int
    cold: int
    elec: int
    blow: int
    acid: int

    def against(self, damage_type: int) -> int:
        """Il valore contro `damage_type` (1 fuoco, 2 freddo, 3 elettricita', 4 colpo, 5 acido)."""
        return (self.fire, self.cold, self.elec, self.blow, self.acid)[damage_type - 1]


class BankFee(BaseModel):
    """Uno scaglione della commissione sugli accrediti in banca."""

    model_config = ConfigDict(extra="forbid")

    up_to: int | None = Field(default=None, ge=0)
    """Importo massimo dello scaglione (`null`: senza limite)."""
    same: int = Field(ge=0, le=100)
    """Percentuale trattenuta verso lo stesso account."""
    other: int = Field(ge=0, le=100)
    """Percentuale trattenuta verso un altro account."""


class MemorizeStep(BaseModel):
    """Quante volte si memorizza lo stesso incantesimo, sotto un certo livello da stregone."""

    model_config = ConfigDict(extra="forbid")

    below: int
    times: int = Field(ge=1)


class BlessingStep(BaseModel):
    """Una magia che `blessing` lancia quando il rating supera `above`."""

    model_config = ConfigDict(extra="forbid")

    above: int
    spell: str
    skip_if: str | None = None
    """L'effetto che, se il beneficiario ce l'ha gia', fa saltare la magia."""


class BodySize(BaseModel):
    """Altezza (cm) e peso (kg) medi di una taglia."""

    model_config = ConfigDict(extra="forbid")

    height: int = Field(ge=1)
    weight: int = Field(ge=1)


class Category(BaseModel):
    """Una categoria dalla media dei livelli: `name` per chi ha una media sotto `below`."""

    model_config = ConfigDict(extra="forbid")

    below: int
    name: str


class CharacterSection(BaseModel):
    """Numeri del personaggio: eta', pratiche, bisogni, veleno."""

    model_config = ConfigDict(extra="forbid")

    start_age: int = Field(ge=1)
    """Eta' in anni alla creazione: cresce con il tempo giocato."""
    max_practices: int = Field(ge=1)
    """Oltre questa soglia non si accumulano altre sessioni di pratica."""
    learned_by_practice: int = Field(ge=1, le=100)
    """Oltre questa percentuale il maestro non insegna piu': si migliora solo usando l'abilita'."""
    default_language_percent: int = Field(ge=1, le=100)
    """La lingua della razza si conosce a questa percentuale fin dall'inizio."""
    start_gold: int = Field(ge=0)
    """Le monete di un personaggio appena creato."""
    start_experience: int = Field(ge=0)
    """I punti esperienza di un personaggio appena creato."""
    start_hit_points: int = Field(ge=1)
    """I punti ferita di chi li ha a zero (personaggio salvato senza massimali)."""
    start_mana: int = Field(ge=1)
    """Il mana di chi lo ha a zero."""
    start_move: int = Field(ge=1)
    """Il movimento di chi lo ha a zero."""
    level_loss_divisor: int = Field(ge=1)
    """Chi ha meno di `1 / level_loss_divisor` dell'esperienza del suo livello in una classe perde quel livello."""
    max_condition: int = Field(ge=1)
    """`hunger`/`thirst` vanno da 0 a questo valore (`-1` non cambia mai)."""
    satiated: int = Field(ge=0)
    """Sopra questo valore di `hunger`/`thirst` non si riesce piu' a mangiare o bere e si e' sazi."""
    tipsy: int = Field(ge=0)
    """Sopra questo valore di `drunk` ci si sente ubriachi e non si assaggia piu' (`sip`)."""
    sloshed: int = Field(ge=0)
    """Sopra questo valore di `drunk` si rifiuta di bere ancora."""
    pkill_min_level: int = Field(ge=1)
    """Livello minimo per `set pkill`."""
    poison_damage: int = Field(ge=1)
    """Punti ferita che toglie il veleno a ogni tick (un quarto, minimo 1, se e' un veleno lento)."""
    poison_strength: int = Field(ge=1)
    """Forza tolta dal veleno delle trappole a ogni puntura, restituita quando finisce o alla morte."""
    ego_min_cost: int = Field(ge=0)
    """Costo minimo sotto il quale un oggetto non ha ego."""
    no_ego_types: list[str]
    """I tipi di oggetto (`ObjectType`) che non hanno mai ego."""
    body_by_size: dict[str, BodySize]
    """Altezza e peso medi per taglia (nome di `SizeType`)."""
    body_spread: float = Field(ge=0, lt=1)
    """Altezza e peso di un personaggio nuovo variano a caso di questa frazione attorno alla media."""
    categories: list[Category] = Field(min_length=1)
    """La categoria (come in `who`) dalla media dei livelli: la prima riga con `below` sopra la media; `category_beyond` per chi le supera."""
    category_beyond: str
    regen_percent: dict[str, int]
    """Moltiplicatore percentuale della rigenerazione per posizione (nome di `Position`); le altre posizioni valgono 100."""
    languages: list[str]
    """Le lingue parlate (ognuna con l'abilita' `lang_<nome>`): vuote nel nucleo, le porta il pacchetto dei contenuti."""
    gibberish: list[str] = Field(min_length=1)
    """Le parole che prendono il posto di quelle che non si riesce a pronunciare."""
    fallback_race: str
    """La razza di chi (personaggio o mob) ne ha una che non esiste piu' e di chi non ne ha (per `same_race`); se non esiste, vale la prima razza in ordine alfabetico. `validate` avvisa se manca."""


class AlignmentSection(BaseModel):
    """Le soglie dell'allineamento: da `good` in su e' buono, da `evil` in giu' malvagio, in mezzo bilanciato."""

    model_config = ConfigDict(extra="forbid")

    good: int
    evil: int
    steps: list[int] = Field(min_length=1)
    """Le soglie di `know alignment`, dal piu' alto: sopra la prima il testo `align.0`, ... sotto l'ultima `align.N`."""


class BankSection(BaseModel):
    """La banca: accrediti, tetto per livello, cassetta di sicurezza."""

    model_config = ConfigDict(extra="forbid")

    daily_transfers: int = Field(ge=1)
    """Accrediti al giorno reale per personaggio. shortcut: se ne potrebbero permettere fino a 15 con bonus (obiettivo BANCARIO, rune) che
    qui non esistono; quando ci saranno, il limite diventa una proprieta' del personaggio."""
    per_level: int = Field(ge=1)
    """Monete per livello che la banca custodisce."""
    unlimited_from: int = Field(ge=1)
    """Da questo livello non c'e' piu' un tetto."""
    box_price: int = Field(ge=0)
    """Costo della cassetta di sicurezza."""
    box_slots: int = Field(ge=1)
    """Oggetti che custodisce la cassetta base."""
    box_objective_level: int = Field(ge=1)
    """Livello (il piu' alto fra le classi) da cui comprare la cassetta vale l'obiettivo `safeboxes`."""


class MailSection(BaseModel):
    """La posta."""

    model_config = ConfigDict(extra="forbid")

    min_level: int = Field(ge=1)
    """Livello minimo per spedire posta."""
    stamp_price: int = Field(ge=0)
    """Monete per spedire una lettera."""
    max_size: int = Field(ge=1)
    """Lunghezza massima di una lettera, in caratteri."""


class RareItemCap(BaseModel):
    """Quanti oggetti rari si custodiscono fino a un livello."""

    model_config = ConfigDict(extra="forbid")

    up_to: int
    """Il livello massimo di questo scaglione."""
    max: int = Field(ge=0)


class RentSection(BaseModel):
    """La pensione (rent): costo e oggetti che si custodiscono."""

    model_config = ConfigDict(extra="forbid")

    min_cost: int = Field(ge=0)
    """Costo minimo al giorno."""
    max_objects: int = Field(ge=1)
    """Massimo di oggetti che si possono custodire."""
    rare_item_cost: int = Field(ge=1)
    """Un oggetto che costa almeno questo e' "raro": se ne custodiscono al massimo quanti dice `rare_items`."""
    rare_items: list[RareItemCap] = Field(min_length=1)
    """Oggetti rari custoditi per livello: la prima riga con `up_to` >= livello; oltre l'ultima vale `rare_items_beyond`."""
    rare_items_beyond: int = Field(ge=0)
    ego_floor: int
    """Sotto questo scontro di ego la locanda non tiene l'oggetto."""
    restore_after_hours: int = Field(ge=0)
    """Dopo queste ore reali fuori si rientra in piena forma."""
    clear_affects_after_hours: int = Field(ge=0)
    """Dopo queste ore reali fuori scompaiono tutti gli effetti, anche quelli cattivi."""


class MovementSection(BaseModel):
    """Movimento, scalate, nuoto e tracce."""

    model_config = ConfigDict(extra="forbid")

    min_step_cost: int = Field(ge=0)
    """Costo di un passo senza terreno (volo, barca, creature senza terreno)."""
    climb_cost: int = Field(ge=0)
    """Movimento che costa tentare di scalare (e altrettanto se riesce)."""
    swim_tired_ticks: int = Field(ge=1)
    """Durata della fatica dopo aver nuotato."""
    track_global_level: int = Field(ge=1)
    """Sotto questo livello si segue una traccia solo nella propria zona."""
    run_min_move: int = Field(ge=0)
    """`run` si ferma quando il movimento scende a questo valore (e non parte se e' gia' sotto)."""
    run_tired_move: int = Field(ge=0)
    """Alla fine di `run`, con il movimento a questo valore o meno, si e' stanchi; sopra, ci si ferma e basta."""


class ChannelsSection(BaseModel):
    """Costi dei canali."""

    model_config = ConfigDict(extra="forbid")

    shout_cost: int = Field(ge=0)
    """Mana e movimento che costa un `shout` ai mortali."""
    sending_mana: int = Field(ge=0)
    """Mana di un `sending` riuscito."""


class SkillsSection(BaseModel):
    """Durate e soglie delle abilita' di campo e di classe."""

    model_config = ConfigDict(extra="forbid")

    once_a_week: int = Field(ge=1)
    """Tick di una volta alla settimana (palmo tremante)."""
    once_a_day: int = Field(ge=1)
    """Tick di una volta al giorno."""
    prayer_hours: int = Field(ge=1)
    """Durata, in tick, dell'effetto `PRAYER`."""
    junk_max_value: int = Field(ge=0)
    """Valore massimo che un solo oggetto da' con `junk`."""
    junk_newbie_level: int = Field(ge=1)
    """Sotto questo livello `junk` da' esperienza invece di monete."""
    junk_max_exp: int = Field(ge=0)
    """Esperienza massima che `junk` da' in una volta a un novizio."""
    prayer_bonus: int = Field(ge=0)
    """Punti di probabilita' in piu' di `pray` per chi ha la capacita' `prayer`."""
    carcass_min_weight: int = Field(ge=0)
    """Sotto questo peso un cadavere non ha piu' carne buona."""
    ration_weight: int = Field(ge=0)
    """Peso che toglie al cadavere ogni razione."""
    teacher_margin: int = Field(ge=0)
    """Livelli in piu' che deve avere un maestro: la gilda (`gain`) e le abilita' che insegna (`practice`)."""
    web_move_loss: int = Field(ge=0)
    """`web`: movimento massimo tolto per `livello` tick."""
    follow_ticks: int = Field(ge=1)
    """Tick di fascino per punto di rapporto (`follow_time`: `follow_ticks * carisma / follow_charisma`)."""
    follow_charisma: int = Field(ge=1)
    """Il divisore del carisma nella durata del fascino (per le piante e' l'Intelligenza della vittima)."""
    follow_fallback: int = Field(ge=1)
    """Senza carisma (o senza Intelligenza della vittima) il fascino dura `follow_ticks * follow_fallback`."""
    study_levels: list[int]
    """Livelli di incantesimo oltre i quali lo studio richiede un tick in piu' (zero fino al primo)."""


class BreathObjectDamage(BaseModel):
    """Il danno di un soffio allo zaino di chi lo subisce."""

    model_config = ConfigDict(extra="forbid")

    message: str
    """La chiave del messaggio (`fight.breath.<message>`) per l'oggetto perso."""
    stop: list[str]
    """I tipi di oggetto (`ObjectType`) al primo dei quali ci si ferma."""


class HitPointThresholds(BaseModel):
    """I punti ferita (zero o negativi) sotto cui si cambia posizione: stordito sopra, poi incapace, moribondo, morto."""

    model_config = ConfigDict(extra="forbid")

    incapacitated: int = Field(le=0)
    """Da qui in giu' (e fino al prossimo) si e' incapaci."""
    mortally_wounded: int = Field(le=0)
    """Da qui in giu' si e' moribondi."""
    dead: int = Field(le=0)
    """Da qui in giu' si e' morti."""

    @model_validator(mode="after")
    def _ordered(self) -> "HitPointThresholds":
        """Le soglie scendono: incapace > moribondo > morto."""
        if not self.incapacitated > self.mortally_wounded > self.dead:
            raise ValueError("hit_points: incapacitated > mortally_wounded > dead")
        return self


class GroupExp(BaseModel):
    """L'esperienza di gruppo: il guadagno dei giocatori in piu' e la finestra di livelli che conta per il tetto."""

    model_config = ConfigDict(extra="forbid")

    leader_percent: int = Field(ge=0)
    """Per ogni altro giocatore del gruppo, quanti punti percentuali in piu' guadagna il capo."""
    member_percent: int = Field(ge=0)
    """Lo stesso, per gli altri membri."""
    max_players: int = Field(ge=1)
    """Quanti giocatori (oltre al capo) contano per il guadagno in piu'."""
    level_range: int = Field(ge=1)
    """Contano per il tetto i giocatori entro tanti livelli dal piu' alto del gruppo."""


class CombatSection(BaseModel):
    """Esperienza, tiro a distanza e le mappe fisse dei danni (elementi, soffi, trappole)."""

    model_config = ConfigDict(extra="forbid")

    exp_cap: int = Field(ge=1)
    """Esperienza massima per un singolo mob (senza gruppo)."""
    see_range: int = Field(ge=1)
    """Quante stanze in linea retta vede chi corre verso chi ha sparato."""
    max_throw: int = Field(ge=1)
    """Quante stanze al massimo percorre un oggetto lanciato senza bersaglio."""
    stab_weapon_types: list[int]
    """I tipi di attacco (`value[3]` delle armi) con cui si colpisce alle spalle."""
    elements: dict[str, str]
    """`element` di una magia o di un attacco -> nome del `ResistanceFlags` che conta per vulnerabilita', resistenza e immunita'."""
    attack_elements: dict[str, str]
    """Tipo di attacco dell'arma -> `element`; ogni altro (`hit`, `smash`, `crush`, `bite`...) e' contundente (`blunt`)."""
    breath_protections: dict[str, str]
    """Soffio -> l'effetto che ne protegge (oltre a `PROT_DRAGON_BREATH`, che li ferma tutti)."""
    breath_object_damage: dict[str, BreathObjectDamage]
    """Soffi che danneggiano lo zaino."""
    peaceful_damage: list[str]
    """Le magie il cui danno passa anche in una stanza `PEACEFUL`."""
    trap_damage_kinds: list[str]
    """I danni delle trappole che feriscono (come `elements`): gli altri (sonno, veleno...) hanno un effetto proprio."""
    hit_points: HitPointThresholds
    """Le soglie di punti ferita delle posizioni (stordito, incapace, moribondo, morto)."""
    learn_caps: list[int] = Field(min_length=1)
    """Il tetto del 1% per errore (`learn_from_mistake`) secondo quante classi ha il personaggio: una, due, tre (oltre l'ultima vale l'ultima)."""
    group_exp: GroupExp
    """L'esperienza di gruppo."""
    exp_penalty_level: int = Field(ge=1)
    """Oltre questo livello l'esperienza di un mob piu' debole si riduce (salvo mob aggressivi)."""
    breath_min_damage: int = Field(ge=0)
    """Il danno minimo di un soffio fisso (`spell_<kind>_breath`)."""
    breath_cost: int = Field(ge=0)
    """Il costo in mana di un soffio quando il mob o la forma non lo dichiarano."""


class MobsSection(BaseModel):
    """Comportamento dei mob."""

    model_config = ConfigDict(extra="forbid")

    bonus_magic_user: int = Field(ge=0)
    """Livelli in piu' che `consider` conta a un mob mago."""
    bonus_warrior: int = Field(ge=0)
    """Livelli in piu' che `consider` conta a un mob guerriero."""
    bonus_per_attack: int = Field(ge=0)
    """Livelli in piu' per ogni attacco oltre il primo."""
    bonus_hit_points: list[tuple[int, int]]
    """`(fattore, extra)`: con piu' di `livello * fattore` punti ferita `consider` conta `extra` livelli in piu' (sommati)."""
    home_search_depth: int = Field(ge=1)
    """Stanze che un mob visita al massimo cercando la strada di casa o della preda."""
    hunt_rounds: int = Field(ge=1)
    """Giri dei mob di un inseguimento quando il server non ha configurazione."""


class MountsSection(BaseModel):
    """Le cavalcature personali."""

    model_config = ConfigDict(extra="forbid")

    permanent_ticks: int = Field(ge=1)
    """Durata (tick) del fascino di una cavalcatura personale: di fatto non scade."""
    flee_percent: int = Field(ge=0, le=100)
    """Sotto questa percentuale di punti ferita, in combattimento, la cavalcatura fugge alla stalla."""
    max_owned: int = Field(ge=1)
    """Le cavalcature personali al massimo per personaggio."""
    colors: list[str] = Field(min_length=1)
    """Gli id dei colori del manto (`cavalcatura colore`), salvati nel personaggio; il testo e' `mounts.color.<id>`. Alla consegna e' il primo."""
    restore_seconds: int = Field(ge=0)
    """Dopo tanti secondi reali dal congedo la cavalcatura torna con punti ferita e movimento al massimo."""


class ObjectsSection(BaseModel):
    """Oggetti: usura, resti, trappole, affects."""

    model_config = ConfigDict(extra="forbid")

    max_armor_wear: int = Field(ge=1)
    """Punti che un'arma o un'armatura perde al massimo in un solo colpo."""
    scrap_ticks: int = Field(ge=1)
    """Tick di vita dei resti."""
    trap_sleep_ticks: int = Field(ge=1)
    """Durata del sonno di una trappola."""
    max_affects: int = Field(ge=1)
    """Quanti `affects` ha al massimo un oggetto."""
    max_saved_per_room: int = Field(ge=1)
    """Al massimo cosi' tanti oggetti salvati per stanza."""
    rare_rent: int = Field(ge=1)
    """Affitto da cui un oggetto e' raro (`LoaderObject.rarity`)."""
    legendary_rent: int = Field(ge=1)
    """Affitto da cui un oggetto e' leggendario."""
    vial_capacity: int = Field(ge=1)
    """Un recipiente di capacita' sotto questo valore e' una fiala: si butta via quando e' vuota."""
    corpse_ticks_player: int = Field(ge=1)
    """Tick di vita del cadavere di un giocatore; poi il contenuto cade a terra."""
    corpse_ticks_mob: int = Field(ge=1)
    """Tick di vita del cadavere di un mob."""
    blow_thresholds: dict[str, int]
    """Danno sopra cui un colpo fisico (`blunt`, `slash`) puo' rovinare un oggetto indossato; il tipo non elencato (`pierce`) non lo rovina mai."""


class QuestSection(BaseModel):
    """Le missioni."""

    model_config = ConfigDict(extra="forbid")

    max_points: int = Field(ge=1)
    """Il massimo di punti missione accumulabili."""


class ShopSection(BaseModel):
    """I negozi."""

    model_config = ConfigDict(extra="forbid")

    max_bunch: int = Field(ge=1)
    """Quanti oggetti si comprano insieme con `buy 5*spada`."""
    refused_attacks: list[str]
    """I comandi con cui si attacca: il negoziante li rifiuta se il bersaglio e' lui."""
    refused_magic: list[str]
    """I comandi magici che il negoziante non vuole in negozio."""


class ZoneSection(BaseModel):
    """Le zone."""

    model_config = ConfigDict(extra="forbid")

    countdown_step: int = Field(ge=1)
    """Ogni quanti pulse parla il conto alla rovescia."""
    astral_entrance: int | None = None
    """La stanza d'ingresso del piano astrale (`astral_walk`); senza, la magia dice che non si arriva. `validate` controlla che esista."""


class AdminSection(BaseModel):
    """Gli immortali: i comandi di amministrazione."""

    model_config = ConfigDict(extra="forbid")

    countdown_marks: list[int]
    """Secondi mancanti a cui il conto alla rovescia di `shutdown <secondi>` ripete l'avviso a tutti."""


class LimitsSection(BaseModel):
    """I limiti di lunghezza e di quantita' che il gioco impone ai testi e agli elenchi."""

    model_config = ConfigDict(extra="forbid")

    login_tries: int = Field(ge=1)
    """Tentativi per ogni domanda del collegamento (password, nome, scelte) prima di chiudere la connessione."""
    password_min: int = Field(ge=1)
    account_name_min: int = Field(ge=1)
    """Lunghezza minima del nome di un account (lettere, cifre e `_`, la prima una lettera)."""
    account_name_max: int = Field(ge=1, le=30)
    character_name_min: int = Field(ge=1)
    """Lunghezza minima del nome di un personaggio (solo lettere)."""
    character_name_max: int = Field(ge=1, le=30)
    mount_name_max: int = Field(ge=1, le=30)
    """Lunghezza massima del nome che si da' a una cavalcatura."""
    description_max: int = Field(ge=1)
    """Caratteri della descrizione del personaggio scritta alla creazione."""
    board_note_max: int = Field(ge=1)
    """Caratteri di una nota sulla bacheca."""
    report_line_max: int = Field(ge=1)
    """Caratteri di una segnalazione (`bug`, `idea`, `typo`)."""
    report_file_max: int = Field(ge=1)
    """Byte di `<tipo>.txt`: oltre, le segnalazioni si rifiutano (`reports_dir` non deve poter riempire il disco)."""
    title_max: int = Field(ge=1)
    title_input_max: int = Field(ge=1)
    """Caratteri oltre i quali `title` rifiuta il testo (si salvano `title_max`)."""
    alias_max: int = Field(ge=1)
    who_label_width: int = Field(ge=1)
    """Larghezza della colonna di livello e classi in `who`."""
    help_width: int = Field(ge=1)
    """Larghezza massima della tabella di `help`: sta in un terminale da 80 colonne."""
    help_columns: list[int] = Field(min_length=1)
    """Larghezza massima del testo di ogni colonna di `help` (categoria, comandi): il resto va a capo nella cella."""
    page_lines: int = Field(ge=1)
    """Righe per pagina dei testi lunghi."""
    track_max_rooms: int = Field(ge=1)
    """Stanze che `track` esamina al massimo."""
    show_max_lines: int = Field(ge=1)
    """Righe di `show` oltre le quali l'elenco si tronca."""
    npc_input_max: int = Field(ge=1)
    """Caratteri del messaggio del giocatore che arrivano al modello di un NPC."""
    npc_conversations_max: int = Field(ge=1)
    """Coppie giocatore-NPC ricordate: oltre, si dimentica la conversazione iniziata per prima."""
    trigger_vars_max: int = Field(ge=1)
    """Variabili di stato (`mpset`) per mob, stanza o oggetto."""
    trigger_value_max: int = Field(ge=1)
    """Caratteri del valore di una variabile di stato."""
    trigger_objective_step_max: int = Field(ge=1)
    """Quanto puo' far avanzare un contatore un solo `mpobtadvance`."""
    trigger_if_depth_max: int = Field(ge=1)
    """Quanti `if` possono stare uno dentro l'altro in un trigger."""


class LevelsSection(BaseModel):
    """La scala dei livelli: dove finiscono i mortali e i gradi degli immortali (il livello da cui vale un comando o una regola)."""

    model_config = ConfigDict(extra="forbid")

    max_mortal: int = Field(ge=1)
    """Livello massimo dei mortali: oltre si e' immortali, non si subiscono danni e si salva sempre."""
    creator: int
    """Grado da cui si usano i canali degli immortali e `stats` mostra i dettagli di un altro."""
    saint: int
    """Grado da cui `where` e `players` mostrano anche gli immortali."""
    demigod: int
    """Grado da cui `purge` e i comandi simili."""
    implementor: int
    """Il grado piu' alto dei comandi di amministrazione (`advance`, fondare un clan, ...)."""
    max_immortal: int
    """Livello piu' alto del gioco: l'ultima riga delle tabelle d'esperienza e il tetto di `db promote`."""
    adept: int = Field(ge=1)
    """Il livello minimo di un mob "adepto": uccidere, derubare o scuoiare quelli vale gli obiettivi `adept_*`."""

    @model_validator(mode="after")
    def _ordered(self) -> "LevelsSection":
        """I gradi stanno in ordine crescente sopra `max_mortal` e non superano `max_immortal`."""
        ranks = (self.max_mortal, self.creator, self.saint, self.demigod, self.implementor, self.max_immortal)
        if list(ranks) != sorted(ranks) or self.creator <= self.max_mortal:
            raise ValueError("levels: max_mortal < creator <= saint <= demigod <= implementor <= max_immortal")
        if self.adept > self.max_mortal:
            raise ValueError("levels: adept <= max_mortal")
        return self

    @property
    def low_immortal(self) -> int:
        """Il livello piu' basso di un immortale."""
        return self.max_mortal + 1


class ScaffoldSection(BaseModel):
    """Cosa propongono i generatori di `pachimud new`."""

    model_config = ConfigDict(extra="forbid")

    class_id: str
    """La classe dei nuovi incantesimi (se non esiste, la prima in ordine alfabetico)."""
    race_id: str
    """La razza dei nuovi mob (se non esiste, la prima in ordine alfabetico)."""
    world_start: int = Field(ge=1)
    """La stanza di partenza che `new world` propone quando la configurazione non c'e' (o non dice la sua `start_room`)."""


class Balance(BaseModel):
    """Il contenuto di `tables/balance.yaml`."""

    model_config = ConfigDict(extra="forbid")

    str_carry: list[int] = Field(min_length=1)
    """Colonna `carry` di `str_app` di ROM: peso trasportabile (x10) per Forza; una Forza oltre la tabella vale l'ultima voce."""
    movement_cost: dict[str, int]
    """Costo di movimento per terreno (nome di `SectorType`)."""
    bank_fees: list[BankFee] = Field(min_length=1)
    """Scaglioni della commissione sugli accrediti."""
    item_save_default: int
    """Il tiro salvezza dei tipi di oggetto che `item_saves` non elenca."""
    item_saves: dict[str, ItemSave]
    """Il tiro salvezza degli oggetti per tipo (nome di `ObjectType`)."""
    memorize_times: list[MemorizeStep] = Field(min_length=1)
    memorize_beyond_divisor: int = Field(ge=1)
    """Oltre l'ultima riga di `memorize_times`: livello da stregone // questo numero."""
    blessing_steps: list[BlessingStep]
    golem_armor: dict[str, int]
    """I pezzi d'armatura del golem (nome di `ObjectWearPosition`) col moltiplicatore della loro CA."""
    character: CharacterSection
    alignment: AlignmentSection
    bank: BankSection
    mail: MailSection
    rent: RentSection
    movement: MovementSection
    channels: ChannelsSection
    skills: SkillsSection
    combat: CombatSection
    mobs: MobsSection
    mounts: MountsSection
    objects: ObjectsSection
    quest: QuestSection
    shop: ShopSection
    zone: ZoneSection
    admin: AdminSection
    levels: LevelsSection
    limits: LimitsSection
    scaffold: ScaffoldSection

    def carry(self, strength: int) -> int:
        """Il peso trasportabile (x10) dalla Forza."""
        return self.str_carry[max(0, min(strength, len(self.str_carry) - 1))]

    def item_save(self, object_type: str) -> ItemSave:
        """Il tiro salvezza di un tipo di oggetto (`item_save_default` ovunque se non e' elencato)."""
        return self.item_saves.get(object_type) or ItemSave(fire=self.item_save_default, cold=self.item_save_default, elec=self.item_save_default,
                                                            blow=self.item_save_default, acid=self.item_save_default)

    def max_rare_items(self, level: int) -> int:
        """Quanti oggetti rari si possono custodire a questo livello."""
        return next((r.max for r in self.rent.rare_items if level <= r.up_to), self.rent.rare_items_beyond)

    def memorize_per_spell(self, level: int) -> int:
        """Quante volte si memorizza lo stesso incantesimo a questo livello da stregone (prima del bonus)."""
        return next((s.times for s in self.memorize_times if level < s.below), level // self.memorize_beyond_divisor)

    def bank_fee_percent(self, amount: int, same_profile: bool) -> int:
        """La percentuale trattenuta su `amount`: quella dello scaglione che lo contiene."""
        for fee in self.bank_fees:
            if fee.up_to is None or amount <= fee.up_to:
                return fee.same if same_profile else fee.other
        return 0  # irraggiungibile se l'ultimo scaglione non ha limite


balance = settings("balance", Balance, PACKAGED_DEFINITIONS)
"""I valori in vigore, aggiornati sul posto quando si applicano gli strati di contenuti."""
