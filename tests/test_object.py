"""Istanza di oggetto: prototipo condiviso, override e peso dei contenuti."""


def test_object_reads_proto_overrides_and_contents(make_object) -> None:
    bag = make_object(vnum=3, weight=2, short_description="una borsa")
    bag.contents.append(make_object(weight=5))
    assert (bag.vnum, bag.short_description, bag.weight) == (3, "una borsa", 7)
    bag.overrides["short_description"] = "la borsa di Luca"
    assert bag.short_description == "la borsa di Luca" and bag.proto.short_description == "una borsa"
