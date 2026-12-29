"""Decide when to tell the user about a conversation: once, until it goes quiet."""

QUIET = 600  # A channel with no pings for this many seconds counts as quiet.


class Alerts:
    def __init__(self):
        self.last = {}

    def new_conversations(self, pings):
        """Return the pings, oldest first, that start a conversation."""
        starts = []
        for ping in pings:
            if ping["sound"]:
                continue  # There is nothing useful to say about an unknown sound.
            # A direct message has no channel, so each person is a conversation.
            place = (ping["server"], ping["channel"], ping["category"]) if ping["channel"] else ping["sender"]
            if ping["time"] - self.last.get(place, 0) > QUIET:
                starts.append(ping)
            self.last[place] = ping["time"]
        return starts
