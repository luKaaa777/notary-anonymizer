"""Errors shown to the notary. `key` is a string key in static/ro.json."""


class AppError(Exception):
    """A problem with one file; the other files can still go through."""

    def __init__(self, key: str, **params):
        super().__init__(key)
        self.key = key
        self.params = params

    def as_dict(self) -> dict:
        return {"key": self.key, "params": self.params}


class ModelUnavailable(AppError):
    """The model cannot be used at all, so the whole batch stops."""
