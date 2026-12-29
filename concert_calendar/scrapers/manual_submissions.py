"""Read the owner-maintained registry without making network requests."""
from concert_calendar.manual_events import registry_events


SOURCE_NAME = "Manual submissions"
SOURCE_PRIORITY = 90
ALLOW_EMPTY = True


def load_events():
    return registry_events()
