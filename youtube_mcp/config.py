import os
from typing import Optional

from dotenv import load_dotenv


load_dotenv()


# Keep all credentials in environment variables or a local .env file that is ignored by git.
# Do not commit secrets or API keys to this repository.

def get_env(name: str) -> Optional[str]:
    value = os.getenv(name)
    return value.strip() if value is not None and value.strip() else None


YOUTUBE_API_KEY = get_env("YOUTUBE_API_KEY")
GOOGLE_CLIENT_ID = get_env("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = get_env("GOOGLE_CLIENT_SECRET")
YOUTUBE_ACCESS_TOKEN = get_env("YOUTUBE_ACCESS_TOKEN")
YOUTUBE_REFRESH_TOKEN = get_env("YOUTUBE_REFRESH_TOKEN")
YOUTUBE_CHANNEL_ID = get_env("YOUTUBE_CHANNEL_ID")


def require_oauth_env_vars() -> None:
    """Validate that OAuth-related environment variables are present for authenticated YouTube operations."""
    missing = [
        name
        for name, value in {
            "GOOGLE_CLIENT_ID": GOOGLE_CLIENT_ID,
            "GOOGLE_CLIENT_SECRET": GOOGLE_CLIENT_SECRET,
            "YOUTUBE_REFRESH_TOKEN": YOUTUBE_REFRESH_TOKEN,
        }.items()
        if value is None
    ]
    if missing:
        raise RuntimeError(
            "Missing OAuth environment variables required for YouTube API calls: "
            + ", ".join(missing)
            + ". Set them in your shell or in a local .env file that is not committed to git."
        )
