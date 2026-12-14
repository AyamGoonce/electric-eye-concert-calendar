"""Explicit performer-role and venue-presentation normalization regressions."""
import unittest

from concert_calendar.billing_semantics import normalize_event_semantics
from concert_calendar.deduplication import deduplicate_events
from concert_calendar.models import ConcertEvent


def event(title, *, venue="Le Pop-Up du Label", source="DICE", date="2026-11-12"):
    return ConcertEvent(
        date=date, headliner=title, venue=venue, city="Paris",
        department="75", source_names=[source],
    )


class ExplicitTitleContextTests(unittest.TestCase):
    def test_support_in_parentheses_becomes_opener(self):
        item = event("namesbliss (première partie : Kadiata)")
        normalize_event_semantics(item)
        self.assertEqual("namesbliss", item.headliner)
        self.assertEqual(["Kadiata"], item.openers)
        self.assertEqual("namesbliss (première partie : Kadiata)", item.raw_title)
        normalize_event_semantics(item)
        self.assertEqual(["Kadiata"], item.openers)

    def test_corroborated_plain_show_and_support_title_reconcile(self):
        a = event("namesbliss (première partie : Kadiata)")
        b = event("namesbliss", source="Le Pop-Up du Label")
        result = deduplicate_events([a, b])
        self.assertEqual(1, len(result))
        self.assertEqual("namesbliss", result[0].headliner)
        self.assertEqual(["Kadiata"], result[0].openers)

    def test_exact_venue_suffix_stripped_and_duplicate_removed(self):
        a = event("Arthur Fu Bandini à La Maroquinerie", venue="La Maroquinerie")
        b = event("Arthur Fu Bandini", venue="La Maroquinerie", source="La Maroquinerie")
        result = deduplicate_events([a, b])
        self.assertEqual(1, len(result))
        self.assertEqual("Arthur Fu Bandini", result[0].headliner)

    def test_unmatched_venue_suffix_is_not_erased(self):
        a = event("Arthur Fu Bandini à La Maroquinerie", venue="Le Trabendo")
        normalize_event_semantics(a)
        self.assertEqual("Arthur Fu Bandini à La Maroquinerie", a.headliner)

    def test_release_party_suffix_keeps_artist_identity(self):
        a = event("MELO XXX – RELEASE PARTY Girly Punk Event", venue="La Marbrerie")
        normalize_event_semantics(a)
        self.assertEqual("MELO XXX", a.headliner)
        self.assertEqual("RELEASE PARTY Girly Punk Event", a.event_title)
        self.assertEqual("MELO XXX – RELEASE PARTY Girly Punk Event", a.raw_title)

    def test_exact_release_party_separator_not_part_of_artist(self):
        for separator in (" - ", " – ", " — "):
            with self.subTest(separator=separator):
                item = event("Pythies" + separator + "Release Party", venue="Petit Bain")
                result = deduplicate_events([item])
                self.assertEqual("Pythies", result[0].headliner)
                self.assertEqual("Release Party", result[0].event_title)
                self.assertIn("Pythies" + separator + "Release Party", result[0].identity_aliases)

    def test_retained_malformed_release_party_keeps_old_identity_alias(self):
        from concert_calendar.event_state import reconcile_state
        from datetime import datetime, timezone, timedelta
        old = event("Pythies -", venue="Petit Bain", date="2027-02-17")
        now = datetime(2026, 12, 14, tzinfo=timezone.utc)
        state = reconcile_state([old], None, now=now)
        retained = event("Pythies -", venue="Petit Bain", date="2027-02-17")
        retained.event_title = "Pythies - Release Party"
        retained.performers = ["Pythies -"]
        normalize_event_semantics(retained)
        self.assertEqual("Pythies", retained.headliner)
        self.assertEqual(["Pythies"], retained.performers)
        self.assertIn("Pythies -", retained.identity_aliases)
        reconcile_state([retained], state, now=now + timedelta(hours=1))
        self.assertEqual(old._public_id, retained._public_id)
        self.assertEqual(old.first_seen, retained.first_seen)

    def test_dash_without_release_context_is_not_removed(self):
        item = event("Example -")
        normalize_event_semantics(item)
        self.assertEqual("Example -", item.headliner)

    def test_opaque_artist_quoted_title_and_plus_remain_untouched(self):
        for value in ("Florence + The Machine", "Belle et Sebastian",
                      "The (Opening Act)", "La Femme à la Mode"):
            with self.subTest(value=value):
                a = event(value)
                normalize_event_semantics(a)
                self.assertEqual(value, a.headliner)


class ExplicitBillingResolverTests(unittest.TestCase):
    def resolve(self, title, catalog=None):
        from concert_calendar.artist_billings import resolve_artist_billings
        item = event(title)
        diagnostics = {}
        resolve_artist_billings([item], diagnostics, identity_catalog=catalog or {},
            reviews={"schemaVersion": 1})
        return item, diagnostics

    def test_support_tba_is_not_an_artist(self):
        item, diagnostics = self.resolve("Ivy Knight + Support tba")
        self.assertEqual("Ivy Knight", item.headliner)
        self.assertEqual(["Ivy Knight"], item.performers)
        self.assertEqual("Support tba", item.event_title)
        self.assertEqual("Ivy Knight + Support tba", item.raw_title)
        self.assertEqual(1, diagnostics["artist_billing_resolution"]["eventsResolved"])

    def test_known_compound_identity_is_protected(self):
        title = "Florence + The Machine"
        item, _ = self.resolve(title, {"florence the machine": title})
        self.assertEqual(title, item.headliner)

    def test_unresolved_mixed_separators_are_audited_not_split(self):
        for title in ("Unknown A & Unknown B", "Unknown A / Unknown B",
                      "Unknown A invite Unknown B", "Unknown A invitent Unknown B"):
            with self.subTest(title=title):
                item, diagnostics = self.resolve(title)
                self.assertEqual(title, item.headliner)
                audit = diagnostics["artist_billing_resolution"]
                self.assertEqual(1, audit["stillUnresolved"])
                self.assertEqual(title, audit["unresolved"][0]["billing"])

    def test_independent_roles_resolve_mixed_billing(self):
        from concert_calendar.artist_billings import resolve_artist_billings
        item = event("Unknown A & Unknown B / Unknown C")
        item.openers = ["Unknown C"]
        item.co_headliners = ["Unknown B"]
        resolve_artist_billings([item], identity_catalog={}, reviews={"schemaVersion": 1})
        self.assertEqual("Unknown A", item.headliner)
        self.assertEqual(["Unknown A", "Unknown B", "Unknown C"], item.performers)
        self.assertEqual(["Unknown C"], item.openers)
        self.assertEqual(["Unknown B"], item.co_headliners)

    def test_incomplete_roles_do_not_resolve_opaque_prefix(self):
        from concert_calendar.artist_billings import resolve_artist_billings
        item = event("Unknown A & Unknown B / Unknown C")
        item.openers = ["Unknown C"]
        resolve_artist_billings([item], identity_catalog={}, reviews={"schemaVersion": 1})
        self.assertEqual("Unknown A & Unknown B / Unknown C", item.headliner)

    def test_independent_coheadliner_roster_resolves_guest_billing(self):
        from concert_calendar.artist_billings import _cross_source_artists
        flat = event("Unknown A invitent Unknown B")
        structured = event("Unknown A", source="Official venue")
        structured.co_headliners = ["Unknown B"]
        self.assertEqual(["Unknown A", "Unknown B"],
            _cross_source_artists(flat, [flat, structured], flat.headliner))

    def test_independent_roster_rejects_conflicting_performance_times(self):
        from concert_calendar.artist_billings import _cross_source_artists
        flat = event("Unknown A & Unknown B")
        structured = event("Unknown A", source="Official venue")
        structured.co_headliners = ["Unknown B"]
        flat.start_time, structured.start_time = "19:00", "21:00"
        self.assertEqual([], _cross_source_artists(flat, [flat, structured], flat.headliner))

    def test_guest_catalog_requires_complete_independent_identities(self):
        from concert_calendar.artist_billings import _exact_catalog_bill_candidates
        catalog = {"unknown a": "Unknown A", "unknown b": "Unknown B"}
        self.assertEqual(["Unknown A", "Unknown B"],
            _exact_catalog_bill_candidates("Unknown A invite Unknown B", catalog))
        self.assertEqual([], _exact_catalog_bill_candidates(
            "Unknown A invite Unknown B", {"unknown a": "Unknown A"}))

    def test_album_context_spacing_variants(self):
        from concert_calendar.artist_billings import _presentation_context
        for separator in (" - ", " -", "- ", " – ", "—"):
            with self.subTest(separator=separator):
                self.assertEqual(("Clément Dodray Quintet", "Nouvel album"),
                    _presentation_context("Clément Dodray Quintet" + separator + "Nouvel album"))


if __name__ == "__main__":
    unittest.main()
