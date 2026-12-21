"""`pachimud db promote`: porta un personaggio a un livello in tutte le sue classi direttamente sul database, come farebbe `advance`
in gioco per livelli ed esperienza (serve per il primo immortale, che nessuno puo' promuovere in gioco)."""

from collections.abc import Mapping

import sqlalchemy as sa

from pachimud.character.models import PlayerCharacter
from pachimud.database.database import create_engine
from pachimud.database.registry import load_models
from pachimud.config.balance import balance

load_models()  # le relazioni di `PlayerCharacter` (account) devono essere registrate


async def promote(url: str, name: str, level: int, exp_tables: Mapping[str, list[int]]) -> list[str]:
    """Porta il personaggio `name` (maiuscole indifferenti) a `level` in ogni sua classe: `class_levels`, `level` (il piu' alto fra le
    classi, come `Creature.set_class_level`) ed `experience` almeno quella del livello in ogni classe (`exp_tables`, come `advance`).
    Ritorna le righe `colonna: prima -> dopo` di cio' che ha cambiato; `ValueError` se il personaggio non c'e', il livello e' fuori
    da 1..`balance.levels.max_immortal` o abbasserebbe una classe."""
    if not 1 <= level <= balance.levels.max_immortal:
        raise ValueError(f"livello {level} fuori scala: va da 1 a {balance.levels.max_immortal}")
    pc = PlayerCharacter
    engine = create_engine(url)
    try:
        async with engine.begin() as conn:  # solo le colonne che servono: il resto della riga non si legge ne' si riscrive
            query = sa.select(pc.id, pc.name, pc.level, pc.class_id, pc.class_levels, pc.experience)
            row = (await conn.execute(query.where(sa.func.lower(pc.name) == name.lower()))).one_or_none()
            if row is None:
                raise ValueError(f"nessun personaggio si chiama {name}")
            old = row.class_levels or {row.class_id: row.level}  # `Creature.levels`
            if level < max(old.values()):
                raise ValueError(f"{row.name} ha gia' il livello {max(old.values())}: promote non toglie livelli")
            new = dict.fromkeys(old, level)
            exp = max([row.experience, *(t[level] for cid in new if level < len(t := exp_tables.get(cid, [])))])
            await conn.execute(sa.update(pc).where(pc.id == row.id).values(level=level, class_levels=new, experience=exp))
            changes = (("level", row.level, level), ("class_levels", old, new), ("experience", row.experience, exp))
            return [f"{row.name}: {col}: {before} -> {after}" for col, before, after in changes if before != after]
    finally:
        await engine.dispose()
