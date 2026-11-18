"""Built-in defaults. Every setting the service reads should have an entry here."""

DEFAULTS = {
    "debug": False,
    "log_level": "info",
    "workers": 4,
    "server": {
        "host": "127.0.0.1",
        "port": 8080,
        "timeout": 30.0,
        "tls": False,
    },
    "database": {
        "url": "sqlite:///app.db",
        "echo": False,
        "pool": {
            "size": 5,
            "timeout": 10.0,
            "recycle": True,
        },
    },
    "features": {
        "beta_ui": False,
        "max_upload_mb": 25,
    },
    "sentry_dsn": None,
}
