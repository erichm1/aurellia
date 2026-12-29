import os
import re
import subprocess
import sys

import pytest
from django.core.exceptions import ImproperlyConfigured

from config import env


@pytest.fixture
def own_env(tmp_path, monkeypatch):
    """A file of its own, and an environment that forgets everything afterwards."""
    monkeypatch.setattr(os, "environ", {"ENV_FILE": str(tmp_path / ".env")})
    return tmp_path / ".env"


def test_the_file_fills_in_what_the_environment_does_not_say(own_env):
    own_env.write_text('\ufeff# A=1\nB = two words \nC="x=y"\nD=\nE=file\n#F=1\n', encoding="utf-8")
    os.environ["E"] = "environment"
    env.load()
    assert {name: os.environ.get(name) for name in "ABCDEF"} == {"A": None, "B": "two words", "C": "x=y", "D": None, "E": "environment", "F": None}


def test_the_first_start_makes_a_file_with_a_secret_of_its_own(own_env):
    assert env.create() and not env.create()  # never over an existing one
    env.load()
    first = env.needed("DJANGO_SECRET_KEY")
    assert len(first) >= 50 and not env.public()
    own_env.unlink()
    env.create()
    assert first not in own_env.read_text(encoding="utf-8")
    os.environ["ENV_FILE"] = ""
    assert not env.create()


def test_values(own_env):
    os.environ |= {"N": "7", "S": "0", "P": "some/where", "GAME_MODE": " Public "}
    assert (env.number("N", 1), env.number("M", 1), env.switch("S", True), env.switch("T", True), env.public()) == (7, 1, False, True, True)
    assert env.place("P", env.ROOT / "x") == env.ROOT / "some" / "where" and env.place("Q", env.ROOT / "x") == env.ROOT / "x"
    with pytest.raises(ImproperlyConfigured, match="DOMAIN is not set"):
        env.needed("DOMAIN")
    os.environ["GAME_MODE"] = "pubic"
    with pytest.raises(SystemExit, match="local or public"):  # a slip must not open a server with the settings for playing at home
        env.public()


def test_the_example_explains_every_setting_and_has_no_secrets():
    told = dict(re.findall(r"^#?([A-Z][A-Z_]+)=(.*)$", env.EXAMPLE.read_text(encoding="utf-8"), re.M))
    code = "".join(path.read_text(encoding="utf-8") for path in (env.ROOT / "server" / "config").rglob("*.py"))
    read = set(re.findall(r'(?:text|needed|number|switch|place)\(\s*[\'"]([A-Z_]+)[\'"]', code))
    assert read - {"ENV_FILE"} == set(told) and len(read) > 20
    assert not told["DJANGO_SECRET_KEY"] and not told["EMAIL_HOST_PASSWORD"]
    ignored = (env.ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert {".env", ".env.*", "!.env.example"} <= set(ignored)


@pytest.mark.parametrize(("lines", "said"), [("", "DJANGO_SECRET_KEY is not set"), ("GAME_MODE=public\nDJANGO_SECRET_KEY=" + "x7" * 30, "DOMAIN is not set")])
def test_programs_say_what_is_missing(tmp_path, lines, said):
    (tmp_path / ".env").write_text(lines, encoding="utf-8")
    environment = {name: value for name, value in os.environ.items() if name not in ("DJANGO_SETTINGS_MODULE", "DJANGO_SECRET_KEY")} | {"ENV_FILE": str(tmp_path / ".env")}
    done = subprocess.run([sys.executable, "manage.py", "check"], cwd=env.ROOT / "server", env=environment, capture_output=True, text=True)
    assert done.returncode and said in done.stderr
