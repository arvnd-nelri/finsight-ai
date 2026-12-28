"""Settings loaded from the environment or from files outside the repository.

Nothing personal or secret is stored in code. Each setting is read from an
environment variable first, then from a small KEY=VALUE file under
~/.config/finsight-ai/.
"""

import os
from pathlib import Path

CONFIG_DIR = Path.home() / ".config" / "finsight-ai"
SEC_ENV_FILE = CONFIG_DIR / "sec.env"
DB_ENV_FILE = CONFIG_DIR / "db.env"
GEMINI_ENV_FILE = CONFIG_DIR / "gemini.env"
CLAUDE_ENV_FILE = CONFIG_DIR / "claude.env"

# The placeholder written into sec.env; a real value must replace it.
SEC_USER_AGENT_PLACEHOLDER = "Your Name your.email@example.com"


class ConfigError(RuntimeError):
    """A required setting is missing or still holds its placeholder."""


def read_env_file(path: Path) -> dict[str, str]:
    """Parse a simple KEY=VALUE file. Blank lines and # comments are ignored."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def get_sec_user_agent(env_file: Path = SEC_ENV_FILE) -> str:
    """Return the User-Agent the SEC requires: a name and an email address.

    Looks in the SEC_USER_AGENT environment variable, then in `env_file`.
    """
    value = os.environ.get("SEC_USER_AGENT") or read_env_file(env_file).get(
        "SEC_USER_AGENT", ""
    )
    if not value or value == SEC_USER_AGENT_PLACEHOLDER:
        raise ConfigError(
            f"SEC_USER_AGENT is not set. Edit {env_file} and replace the "
            'placeholder with your name and email, e.g. "Jane Doe jane@example.com".'
        )
    if "@" not in value:
        raise ConfigError("SEC_USER_AGENT must include an email address.")
    return value


def get_database_url(env_file: Path = DB_ENV_FILE) -> str:
    """Return the PostgreSQL connection URL (D015).

    Looks in the DATABASE_URL environment variable, then in `env_file`.
    Locally this is e.g. "postgresql:///finsight" (this Mac, current user,
    no password); a cloud database later only needs a different URL.
    """
    value = os.environ.get("DATABASE_URL") or read_env_file(env_file).get("DATABASE_URL", "")
    if not value:
        raise ConfigError(
            f"DATABASE_URL is not set. Add a line like DATABASE_URL=postgresql:///finsight "
            f"to {env_file}."
        )
    if not value.startswith(("postgresql://", "postgres://")):
        raise ConfigError("DATABASE_URL must start with postgresql://")
    return value


def get_gemini_api_key(env_file: Path = GEMINI_ENV_FILE) -> str:
    """Return the Gemini API key (D036). Never print or log it.

    Looks in the GEMINI_API_KEY environment variable, then in `env_file`
    (a line GEMINI_API_KEY=...). The key is created in Google AI Studio.
    """
    value = os.environ.get("GEMINI_API_KEY") or read_env_file(env_file).get("GEMINI_API_KEY", "")
    if not value:
        raise ConfigError(
            f"GEMINI_API_KEY is not set. Create a free key in Google AI Studio "
            f"(https://aistudio.google.com/apikey) and add a line GEMINI_API_KEY=<your key> "
            f"to {env_file}."
        )
    return value


def get_claude_api_key(env_file: Path = CLAUDE_ENV_FILE) -> str:
    """Return the Claude API key (D044). Never print or log it.

    Looks in the ANTHROPIC_API_KEY environment variable, then in `env_file`
    (a line ANTHROPIC_API_KEY=...). The key is created in the Claude Console.
    """
    value = os.environ.get("ANTHROPIC_API_KEY") or read_env_file(env_file).get("ANTHROPIC_API_KEY", "")
    if not value:
        raise ConfigError(
            f"No Claude key yet. Create one at https://platform.claude.com/keys/api-keys and add a line "
            f"ANTHROPIC_API_KEY=<your key> to {env_file}."
        )
    return value
