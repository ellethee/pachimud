"""Lo stato per personaggio delle estensioni (`Character.ext`): caricato col personaggio, salvato solo se cambiato."""

from __future__ import annotations

import copy
from typing import Any

import sqlalchemy as sa

from pachimud import hooks
from pachimud.server.instance import get_server


def _columns(row_or_model: Any) -> list[str]:
    """I nomi delle colonne di stato (tutte tranne `character_id`)."""
    model = row_or_model if isinstance(row_or_model, type) else type(row_or_model)
    return [a.key for a in sa.inspect(model).column_attrs if a.key != "character_id"]


def _snapshot(row: Any) -> dict[str, Any]:
    """Copia dei valori di `row` (i JSON si modificano in place: serve una copia profonda per vedere il cambio)."""
    return {k: copy.deepcopy(getattr(row, k)) for k in _columns(row)}


def _new(model: type) -> Any:
    """Una riga con i default delle colonne gia' applicati (SQLAlchemy li applica solo al salvataggio)."""
    row = model()
    for attr in sa.inspect(model).column_attrs:
        default = attr.columns[0].default
        if attr.key != "character_id" and default is not None:
            setattr(row, attr.key, default.arg(None) if default.is_callable else default.arg)
    return row


class ExtStates(dict[str, Any]):
    """`ch.ext[nome]`: la riga di stato dell'estensione `nome` (un'istanza del suo modello); se il personaggio non l'ha
    ancora ne nasce una coi default, che si salva solo quando cambia. `KeyError` se l'estensione e' spenta."""

    def __init__(self) -> None:
        super().__init__()
        self._saved: dict[str, dict[str, Any]] = {}
        """Valori all'ultimo caricamento/salvataggio, per vedere cosa e' cambiato."""

    def __missing__(self, name: str) -> Any:
        """Crea lo stato coi default (e' gia' "salvato": uguale ai default non si scrive)."""
        row = self[name] = _new(hooks.CHARACTER_STATES[name])
        self._saved[name] = _snapshot(row)
        return row

    def changed(self) -> list[str]:
        """I nomi degli stati cambiati dall'ultimo salvataggio."""
        return [n for n, row in self.items() if _snapshot(row) != self._saved.get(n)]

    async def load(self, character_id: int) -> None:
        """Carica gli stati di tutte le estensioni attive: una query per tabella, in una sola sessione."""
        if not hooks.CHARACTER_STATES or not character_id:
            return
        async with get_server().get_session() as session:
            for name, model in hooks.CHARACTER_STATES.items():
                row = (await session.execute(sa.select(model).where(model.character_id == character_id))).scalar_one_or_none()  # type: ignore[attr-defined]
                if row is not None:
                    session.expunge(row)
                    self[name] = row
                    self._saved[name] = _snapshot(row)

    def capture(self) -> dict[str, dict[str, Any]]:
        """Le copie degli stati cambiati, prese ORA e senza `await`: nome -> valori. Va chiamata nello stesso istante in cui si copia la riga
        del personaggio (`Character.save_to_db`), cosi' riga e stati sono dello stesso momento anche se il gioco cambia durante l'attesa del
        database (oro e rune non si scambiano di posto: un crash non lascia l'uno nuovo e l'altro vecchio)."""
        return {name: snap for name, row in list(self.items()) if (snap := _snapshot(row)) != self._saved.get(name)}

    async def write(self, session: Any, character_id: int, captured: dict[str, dict[str, Any]] | None = None) -> dict[str, dict[str, Any]]:
        """Mette in `session` (insert o update, senza confermare) gli stati `captured` (default: quelli cambiati adesso); ritorna le loro
        copie, da passare a `mark_saved` dopo il commit. Si scrivono le copie, non le righe vive: un cambio durante l'attesa del database
        resta da salvare e non finisce a meta' nella transazione."""
        written = self.capture() if captured is None else captured
        for name, snap in written.items():
            await session.merge(hooks.CHARACTER_STATES[name](character_id=character_id, **snap))
        return written

    def mark_saved(self, written: dict[str, dict[str, Any]]) -> None:
        """Dopo il commit: gli stati scritti da `write` risultano salvati."""
        self._saved.update(written)

    async def save(self, character_id: int) -> int:
        """Scrive (insert o update) solo gli stati cambiati, in una transazione; ritorna quanti."""
        if not self.changed():
            return 0
        async with get_server().get_session() as session:
            written = await self.write(session, character_id)
            await session.commit()
        self.mark_saved(written)
        return len(written)


def ext_of(ch: Any, name: str) -> Any | None:
    """Lo stato `name` di `ch`, o `None` se `ch` non e' un personaggio (un mob ha un'altra `ext`)."""
    return ch.ext[name] if isinstance(getattr(ch, "ext", None), ExtStates) else None
