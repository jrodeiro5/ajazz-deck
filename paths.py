"""Where the config, icons, PID and log files live."""

from pathlib import Path

PROJECT_DIR = Path(__file__).parent.resolve()


def user_dir() -> Path:
    """A checkout keeps its files beside the code; an installed package cannot."""
    if any(
        (PROJECT_DIR / n).exists() for n in ("buttons.example.yaml", "buttons.yaml")
    ):
        return PROJECT_DIR
    path = Path.home() / ".config" / "ajazz"
    path.mkdir(parents=True, exist_ok=True)
    return path


USER_DIR = user_dir()
