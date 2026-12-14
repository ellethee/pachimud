"""
Hashing e verifica delle password con Argon2id.

Argon2id (vincitore della Password Hashing Competition) è l'algoritmo
raccomandato attualmente da OWASP per l'hashing delle password, al posto
di bcrypt/scrypt su nuovi progetti. La libreria argon2-cffi gestisce da
sola salt casuale, parametri di costo e formato di storage.

Installazione:
    uv add argon2-cffi
"""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHash

# Parametri di costo: valori di default di argon2-cffi già allineati alle
# raccomandazioni OWASP correnti (time_cost=3, memory_cost=64MB, parallelism=4).
# Puoi alzarli se il server ha risorse e vuoi rendere il brute-force più costoso.
_hasher = PasswordHasher()


def hash_password(plain_password: str) -> str:
    """
    Genera l'hash di una password in chiaro.

    Il risultato è una stringa autodescrittiva che include algoritmo,
    versione, parametri di costo e salt casuale: è tutto ciò che serve
    salvare nel database, in un'unica colonna testo.
    """
    return _hasher.hash(plain_password)


def verify_password(stored_hash: str, plain_password: str) -> bool:
    """
    Verifica che una password in chiaro corrisponda all'hash salvato.

    Ritorna True/False senza mai sollevare eccezioni per credenziali errate:
    da usare direttamente nella logica di login.
    """
    try:
        _hasher.verify(stored_hash, plain_password)
        return True
    except (VerifyMismatchError, VerificationError, InvalidHash):
        return False
