from concert_calendar.billing_semantics import apply_structured_performer_semantics
from concert_calendar.models import ConcertEvent


def event(title, **kwargs):
    return ConcertEvent("2027-01-15", title, "Test venue", "Paris", "75", **kwargs)


def test_unnamed_support_not_artist():
    item = event("Ivy Knight + Support tba", performers=["Ivy Knight", "Support tba"],
                 openers=["Support tba"], co_headliners=["TBC"])
    apply_structured_performer_semantics([item])
    assert item.headliner == "Ivy Knight"
    assert item.performers == ["Ivy Knight"]
    assert item.openers is None
    assert item.co_headliners is None
    assert item.raw_title == "Ivy Knight + Support tba"


def test_bare_album_descriptor():
    item = event("Clément Dodray Quintet - Nouvel album")
    apply_structured_performer_semantics([item])
    assert item.headliner == "Clément Dodray Quintet"
    assert item.event_title == "Nouvel album"


def test_named_support_and_compound_preserved():
    item = event("Earth, Wind & Fire (support act: Named Artist)")
    apply_structured_performer_semantics([item])
    assert item.headliner == "Earth, Wind & Fire"
    assert item.openers == ["Named Artist"]


def test_unmarked_compound_preserved():
    item = event("Artist + Another Artist")
    apply_structured_performer_semantics([item])
    assert item.headliner == "Artist + Another Artist"
