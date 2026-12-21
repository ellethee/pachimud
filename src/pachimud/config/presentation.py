"""Le soglie con cui il gioco racconta i numeri a parole (`consider`, `practice`, `look`, prompt) e le categorie dei comandi.

I valori stanno in `definitions/tables/presentation.yaml`; un mondo li cambia con un suo `tables/presentation.yaml` che contiene solo le
sezioni da cambiare (regola di fusione di `config/tables.py`: una lista si sostituisce intera, una mappa si fonde voce per voce).
`presentation` e' l'istanza in vigore. I nomi dei gradini sono la fine della chiave di traduzione (`pachimud validate` controlla che ci
sia in ogni lingua); il confronto (`<=`, `<`, `>`, `>=`) lo sceglie chi usa la scala, non il file."""

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.config.tables import settings


class Step(BaseModel):
    """Un gradino: `name` per chi supera `limit` (o resta sotto, secondo la scala)."""

    model_config = ConfigDict(extra="forbid")

    limit: float
    name: str


class Ladder(BaseModel):
    """Una scala di gradini, dal primo che il valore soddisfa; `beyond` per chi li supera tutti."""

    model_config = ConfigDict(extra="forbid")

    steps: list[Step] = Field(min_length=1)
    beyond: str

    def pick(self, value: float, test: Callable[[Any, Any], bool]) -> str:
        """Il nome del primo gradino con `test(value, limite)` vero (`operator.le`, `lt`, `gt`, `ge`), altrimenti `beyond`."""
        return next((s.name for s in self.steps if test(value, s.limit)), self.beyond)


class ConsiderSection(BaseModel):
    """Le scale di `consider`: livello, rapporti, danno, attacchi."""

    model_config = ConfigDict(extra="forbid")

    level: Ladder
    """`diff` (livello e classi del mob meno i tuoi, con i bonus) fino a cui vale la frase, `<=`, crescente."""
    ratio: Ladder
    """Il rapporto fra il valore del mob e il tuo: la frase del primo gradino che il rapporto supera (`>`), decrescente."""
    damage: Ladder
    """Il danno medio del mob, `<=` (un danno sotto 1 e' `minimal`: il danno e' un multiplo di 0,5), crescente."""
    attacks: Ladder
    """Gli attacchi per round, `<`, crescente."""
    detail_attacks: int = Field(ge=0, le=100)
    """Con `consider` oltre questa percentuale si stimano anche gli attacchi."""
    detail_damage: int = Field(ge=0, le=100)
    """Oltre questa percentuale si stima anche il danno."""
    detail_hit: int = Field(ge=0, le=100)
    """Oltre questa percentuale si stimano anche il tiro per colpire e il danno aggiunto."""
    max_percent: int = Field(ge=1, le=100)
    """La percentuale di `consider` non conta oltre questo valore."""


class HealthSection(BaseModel):
    """Lo stato di salute a parole."""

    model_config = ConfigDict(extra="forbid")

    look: Ladder
    """`look` su qualcuno: la percentuale di vita almeno pari al limite (`>=`), decrescente; `beyond` e' `dying`."""
    prompt: Ladder
    """`%C` e `%c` del prompt: come `look`, con le parole che il prompt mostra cosi' come sono scritte."""


class ReceptionSection(BaseModel):
    """Le parole del receptionist (`offer`)."""

    model_config = ConfigDict(extra="forbid")

    rare: Ladder
    """Quanti oggetti rari porti: il giudizio sul numero (chiave `commands.reception.speech.<nome>`), `<=`, crescente."""


class BuildSection(BaseModel):
    """Altezza e corporatura a parole (`look` su qualcuno)."""

    model_config = ConfigDict(extra="forbid")

    height: Ladder
    """L'altezza in centimetri: la frase del primo gradino che l'altezza supera (`>`), decrescente."""
    weight: Ladder
    """Il rapporto fra peso e altezza (peso / (altezza * 0,4536)): come `height`, decrescente."""


class AffectLetter(BaseModel):
    """Una protezione e la lettera che la rappresenta nel prompt (`%S`)."""

    model_config = ConfigDict(extra="forbid")

    affect: str
    letter: str = Field(min_length=1, max_length=1)


class PromptSection(BaseModel):
    """I prompt: la maschera di serie, quella degli immortali, quelle numerate di `prompt <n>`, le lettere delle protezioni."""

    model_config = ConfigDict(extra="forbid")

    default: str
    default_immortal: str
    immortal_from: int = Field(ge=1)
    """I prompt numerati da questo numero in su sono solo per gli immortali."""
    presets: dict[int, str]
    """I prompt numerati; da 40 in su solo per gli immortali."""
    affect_letters: list[AffectLetter]
    """`%S`: una lettera per ogni protezione attiva, maiuscola se dura ancora piu' di un tick (`%s` mostra anche `-` per le spente)."""


class CommandCategories(BaseModel):
    """Le 13 categorie del comando `commands` (i nomi stanno nel catalogo `commands.misc.commands.category`)."""

    model_config = ConfigDict(extra="forbid")

    groups: dict[str, int]
    """Categoria di default per gruppo (modulo) del comando; 13 per chi non e' elencato."""
    commands: dict[str, int]
    """Eccezioni al default di gruppo, per nome canonico del comando."""


class ReportSection(BaseModel):
    """Il riepilogo di `pachimud validate --report`."""

    model_config = ConfigDict(extra="forbid")

    level_bands: list[tuple[int, int]]
    """Le fasce di livello dei mob (da, a); i livelli fuori da tutte finiscono in `>` l'ultima."""


class Presentation(BaseModel):
    """Il contenuto di `tables/presentation.yaml`."""

    model_config = ConfigDict(extra="forbid")

    consider: ConsiderSection
    how_good: Ladder
    """`practice` e `skills`: il giudizio sulla percentuale (chiave `commands.skills.how_good.<nome>`), `<=`, crescente."""
    health: HealthSection
    build: BuildSection
    reception: ReceptionSection
    prompt: PromptSection
    command_categories: CommandCategories
    report: ReportSection


presentation = settings("presentation", Presentation, PACKAGED_DEFINITIONS)
"""I valori in vigore, aggiornati sul posto quando si applicano gli strati di contenuti."""
