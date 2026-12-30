import tempfile
from pathlib import Path
from unittest import mock

import paths


def test_user_dir():
    with tempfile.TemporaryDirectory() as tmp:
        code, home = Path(tmp, "site-packages"), Path(tmp, "home")
        code.mkdir()
        with mock.patch.object(paths, "PROJECT_DIR", code):
            with mock.patch.object(Path, "home", return_value=home):
                assert paths.user_dir() == home / ".config" / "ajazz"
                (code / "buttons.yaml").touch()
                assert paths.user_dir() == code


if __name__ == "__main__":
    test_user_dir()
    print("ok")
