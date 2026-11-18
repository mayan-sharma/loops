"""Typed service settings built from the environment."""

from dataclasses import dataclass

REQUIRED = ("APP_ENV", "SMTP_HOST", "SMTP_PORT", "SMTP_FROM", "SLACK_WEBHOOK")


class SettingsError(Exception):
    pass


@dataclass(frozen=True)
class Settings:
    app_env: str
    smtp_host: str
    smtp_port: int
    smtp_from: str
    slack_webhook: str
    retry_backoff: float = 1.0
    digest_subject: str = "Daily digest"

    @classmethod
    def from_env(cls, env):
        missing = [key for key in REQUIRED if not env.get(key)]
        if missing:
            raise SettingsError(f"missing required settings: {', '.join(missing)}")
        try:
            port = int(env["SMTP_PORT"])
        except ValueError:
            raise SettingsError(f"SMTP_PORT is not a number: {env['SMTP_PORT']!r}") from None
        try:
            backoff = float(env.get("RETRY_BACKOFF", "1.0"))
        except ValueError:
            raise SettingsError(f"RETRY_BACKOFF is not a number: {env['RETRY_BACKOFF']!r}") from None
        if not env["SLACK_WEBHOOK"].startswith("https://"):
            raise SettingsError("SLACK_WEBHOOK must be an https:// URL")
        return cls(
            app_env=env["APP_ENV"],
            smtp_host=env["SMTP_HOST"],
            smtp_port=port,
            smtp_from=env["SMTP_FROM"],
            slack_webhook=env["SLACK_WEBHOOK"],
            retry_backoff=backoff,
            digest_subject=env.get("DIGEST_SUBJECT", "Daily digest"),
        )
