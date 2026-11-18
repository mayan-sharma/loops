"""python -m notifier [--env PATH] [--check]"""

import argparse
import sys

from .dotenv import DotenvError, load_dotenv
from .settings import Settings, SettingsError


def main(argv=None):
    parser = argparse.ArgumentParser(prog="notifier")
    parser.add_argument("--env", default=".env", help="path of the .env file (default: .env)")
    parser.add_argument("--check", action="store_true",
                        help="load and validate the configuration, then exit")
    args = parser.parse_args(argv)
    try:
        env = load_dotenv(args.env)
        settings = Settings.from_env(env)
    except (OSError, DotenvError, SettingsError) as exc:
        print(f"notifier: cannot start: {exc}", file=sys.stderr)
        return 1
    if args.check:
        print(f"config ok: {len(env)} keys, env={settings.app_env}, "
              f"smtp={settings.smtp_host}:{settings.smtp_port}")
        return 0
    print(f"notifier starting ({settings.app_env})")
    # The real service loop lives in the deployment image; this repo only carries
    # the configuration layer.
    return 0


if __name__ == "__main__":
    sys.exit(main())
