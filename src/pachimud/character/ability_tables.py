"""Tabelle dei punteggi, in `definitions/tables/ability_scores.yaml`."""

from pathlib import Path

from pydantic import BaseModel

from pachimud.config.loader import load_yaml


class AbilityTables(BaseModel):
    """Effetti dei punteggi, con indice = punteggio (0-25); un punteggio fuori scala vale il limite piu' vicino."""

    con_hp: list[int] = [0]
    """Punti ferita per livello dalla Costituzione (`con_app[].hitp`)."""
    int_learn: list[int] = [0]
    """Percentuale per sessione di pratica dall'Intelligenza (`int_app[].learn`)."""
    int_memorize: list[int] = [0]
    """Incantesimi che si memorizzano insieme dall'Intelligenza (`int_app[].memorize`)."""
    wis_practices: list[int] = [0]
    """Sessioni di pratica per livello dalla Saggezza (`wis_app[].bonus`)."""

    str_tohit: list[int] = [0]
    """Bonus al colpire dalla Forza (`str_app[].tohit`)."""
    str_todam: list[int] = [0]
    """Bonus al danno dalla Forza (`str_app[].todam`)."""
    dex_defensive: list[int] = [0]
    """Modifica alla CA dalla Destrezza (`dex_app[].defensive`)."""

    dex_reaction: list[int] = [0]
    """Reazione dalla Destrezza (`dex_app[].reaction`)."""
    dex_miss_att: list[int] = [0]
    """Bonus alle abilita' che colpiscono a vuoto dalla Destrezza (`dex_app[].miss_att`)."""
    backstab_mult: list[int] = [1]
    """Moltiplicatore del danno di `backstab` per livello da ladro (`backstab_mult[]`)."""

    dex_pocket: list[int] = [0]
    """Bonus a `steal` dalla Destrezza (`dex_app_skill[].p_pocket`)."""
    dex_sneak: list[int] = [0]
    """Bonus a `sneak` dalla Destrezza."""
    dex_hide: list[int] = [0]
    """Bonus a `hide` dalla Destrezza."""

    str_wield: list[int] = [0]
    """Peso massimo impugnabile con una mano dalla Forza (`str_app[].wield_w`)."""

    chr_followers: list[int] = [0]
    """Seguaci affascinati che il Carisma permette (`chr_apply[].num_fol`)."""

    chr_reaction: list[int] = [0]
    """Effetto del Carisma sui prezzi dei negozi (`chr_apply[].reaction`)."""

    def shop_reaction(self, charisma: int) -> int:
        """`chr_apply[charisma].reaction`: la percentuale che il Carisma toglie (o aggiunge) ai prezzi di un negozio."""
        return self._at(self.chr_reaction, charisma)

    def followers(self, charisma: int) -> int:
        """Quanti seguaci affascinati si possono avere."""
        return self._at(self.chr_followers, charisma)

    def hp_bonus(self, constitution: int) -> int:
        """Bonus ai punti ferita per livello."""
        return self.con_hp[max(0, min(constitution, len(self.con_hp) - 1))]

    def memorize(self, intelligence: int) -> int:
        """`int_app[].memorize`: quanti incantesimi si memorizzano contemporaneamente."""
        return self._at(self.int_memorize, intelligence)

    def learn_bonus(self, intelligence: int) -> int:
        """Percentuale che una sessione di pratica da' all'abilita'."""
        return self.int_learn[max(0, min(intelligence, len(self.int_learn) - 1))]

    def practice_bonus(self, wisdom: int) -> int:
        """Bonus alle sessioni di pratica per livello."""
        return self.wis_practices[max(0, min(wisdom, len(self.wis_practices) - 1))]

    def _at(self, table: list[int], score: int) -> int:
        return table[max(0, min(score, len(table) - 1))]

    def tohit(self, strength: int) -> int:
        """Bonus al colpire dalla Forza."""
        return self._at(self.str_tohit, strength)

    def todam(self, strength: int) -> int:
        """Bonus al danno dalla Forza."""
        return self._at(self.str_todam, strength)

    def wield(self, strength: int) -> int:
        """Peso massimo impugnabile con una mano."""
        return self._at(self.str_wield, strength)

    def pocket(self, dexterity: int) -> int:
        """Bonus a `steal` dalla Destrezza."""
        return self._at(self.dex_pocket, dexterity)

    def sneak(self, dexterity: int) -> int:
        """Bonus a `sneak` dalla Destrezza."""
        return self._at(self.dex_sneak, dexterity)

    def hide(self, dexterity: int) -> int:
        """Bonus a `hide` dalla Destrezza."""
        return self._at(self.dex_hide, dexterity)

    def reaction(self, dexterity: int) -> int:
        """Reazione dalla Destrezza."""
        return self._at(self.dex_reaction, dexterity)

    def miss_att(self, dexterity: int) -> int:
        """`dex_app[].miss_att`: bonus alle abilita' che colpiscono a vuoto (es. `disarm`) dalla Destrezza."""
        return self._at(self.dex_miss_att, dexterity)

    def backstab(self, level: int) -> int:
        """Moltiplicatore del danno di `backstab`."""
        return self._at(self.backstab_mult, level)

    def defensive(self, dexterity: int) -> int:
        """Modifica alla CA dalla Destrezza."""
        return self._at(self.dex_defensive, dexterity)


def load_ability_tables(roots: list[Path]) -> AbilityTables:
    """Legge `tables/ability_scores.yaml` da ogni cartella: l'ultima che ha il file vince, campo per campo."""
    data: dict = {}
    for root in roots:
        path = root / "tables" / "ability_scores.yaml"
        if path.is_file():
            data.update(load_yaml(path, dict))
    return AbilityTables.model_validate(data)
