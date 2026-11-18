from parcelapi import Response


class ScriptedTransport:
    """Replays queued outcomes: a Response is returned, an exception is raised."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.requests = []

    def request(self, method, path, body=None):
        self.requests.append((method, path, body))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def tracking_body(*statuses):
    return {
        "events": [
            {"timestamp": f"2024-05-0{i + 1}T09:00:00Z", "status": s, "location": "Leeds"}
            for i, s in enumerate(statuses)
        ]
    }


def ok_tracking(*statuses):
    return Response(200, tracking_body(*statuses))
