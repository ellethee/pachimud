"""I numeri di bilanciamento del nucleo: i valori stanno in `definitions/tables/balance.yaml`, qui ci sono nomi, tipi e limiti.

Un mondo li cambia con un suo `definitions/tables/balance.yaml` che contiene solo le sezioni da cambiare (una lista si sostituisce
intera, una mappa si fonde voce per voce: regola di `config/tables.py`). `balance` e' l'istanza in vigore, aggiornata sul posto a
ogni `apply_tables`; `pachimud validate` controlla i nomi (terreni, tipi di oggetto, magie) in `content/tablecheck.py`."""

from pydantic import BaseModel, ConfigDict, Field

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

    def carry(self, strength: int) -> int:
        """Il peso trasportabile (x10) dalla Forza."""
        return self.str_carry[max(0, min(strength, len(self.str_carry) - 1))]

    def item_save(self, object_type: str) -> ItemSave:
        """Il tiro salvezza di un tipo di oggetto (`item_save_default` ovunque se non e' elencato)."""
        return self.item_saves.get(object_type) or ItemSave(fire=self.item_save_default, cold=self.item_save_default, elec=self.item_save_default,
                                                            blow=self.item_save_default, acid=self.item_save_default)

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
