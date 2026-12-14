"""Il lettore YAML sicuro dei contenuti (senza dipendenze dal resto della configurazione: lo usano anche i cataloghi di `tables/`, che
si caricano mentre la configurazione si sta ancora importando)."""

from collections.abc import Hashable
from typing import Any

import yaml

_BaseLoader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


class YamlLoader(_BaseLoader):  # type: ignore[misc, valid-type]
    """Il lettore YAML sicuro (quello in C se c'e': la validazione legge centinaia di file) che rifiuta le chiavi doppie
    nello stesso mapping: l'ultima vincerebbe in silenzio e un refuso nasconderebbe la prima."""

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
        """Come l'originale, ma una chiave ripetuta e' un errore (le chiavi `<<` di unione sono escluse)."""
        seen: set[Any] = set()
        for key_node, _ in node.value:
            if key_node.tag == "tag:yaml.org,2002:merge":
                continue
            key = self.construct_object(key_node, deep=True)
            if isinstance(key, Hashable) and key in seen:
                raise yaml.constructor.ConstructorError(None, None, f"chiave duplicata {key!r}", key_node.start_mark)
            seen.add(key)
        return super().construct_mapping(node, deep)
