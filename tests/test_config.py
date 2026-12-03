import json

import pytest

from karm.config import (
    Config,
    ConfigError,
    Item,
    Profile,
    guess_item_type,
    is_valid_url,
    load,
    migrate,
    normalize_url,
    save,
    validate_profile_name,
)


@pytest.mark.parametrize(
    "url,ok",
    [
        ("https://github.com", True),
        ("http://localhost:3000/x", True),
        ("ftp://example.com", False),
        ("github.com", False),
        ("https://", False),
        ("https://exa mple.com", False),
    ],
)
def test_is_valid_url(url, ok):
    assert is_valid_url(url) is ok


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("github.com", "https://github.com"),
        ("mail.google.com/mail/u/0", "https://mail.google.com/mail/u/0"),
        ("localhost:8080", "https://localhost:8080"),
        ("http://x.com", "http://x.com"),
        ("notes", "notes"),
    ],
)
def test_normalize_url(raw, expected):
    assert normalize_url(raw) == expected


@pytest.mark.parametrize(
    "target,kind",
    [
        ("https://github.com", "url"),
        ("github.com", "url"),
        ("docs.python.org/3/", "url"),
        ("C:\\Projects", "path"),
        ("~/projects", "path"),
        ("./notes.txt", "path"),
        ("code", "app"),
        ("notepad.exe", "app"),
    ],
)
def test_guess_item_type(target, kind):
    assert guess_item_type(target) == kind


def test_guess_existing_path(tmp_path):
    assert guess_item_type(str(tmp_path)) == "path"


def test_migrate_v1():
    data = migrate({"websites": ["https://a.com", "https://b.com"]})
    cfg = Config.from_dict(data)
    assert cfg.default_profile == "default"
    assert [i.target for i in cfg.get().items] == ["https://a.com", "https://b.com"]


def test_migrate_rejects_future_version():
    with pytest.raises(ConfigError):
        migrate({"version": 99, "profiles": {}})


def test_v1_invalid_url_rejected():
    with pytest.raises(ConfigError):
        Config.from_dict({"websites": ["not a url"]})


def test_item_shorthand_and_validation():
    assert Item.from_value("github.com").target == "https://github.com"
    with pytest.raises(ConfigError):
        Item.from_value({"type": "nope", "target": "x"})
    with pytest.raises(ConfigError):
        Item.from_value({"type": "app", "target": "x", "args": "bad"})
    with pytest.raises(ConfigError):
        Item.from_value({"type": "url", "target": ""})


def test_profile_validation():
    with pytest.raises(ConfigError):
        Profile.from_dict({"delay": -1}, "p")
    with pytest.raises(ConfigError):
        Profile.from_dict({"delay": True}, "p")
    with pytest.raises(ConfigError):
        Profile.from_dict({"browser": ""}, "p")
    assert Profile.from_dict(["github.com"], "p").items[0].type == "url"


def test_profile_find():
    p = Profile(items=[Item("url", "https://github.com", name="GH"), Item("app", "code")])
    assert p.find("1") == 0
    assert p.find("gh") == 0
    assert p.find("github.com") == 0
    assert p.find("code") == 1
    with pytest.raises(ConfigError):
        p.find("3")
    with pytest.raises(ConfigError):
        p.find("missing")


@pytest.mark.parametrize("name", ["work", "my-work_2", "a.b"])
def test_valid_profile_names(name):
    assert validate_profile_name(name) == name


@pytest.mark.parametrize("name", ["", "-x", "has space", "x" * 65, "a/b"])
def test_invalid_profile_names(name):
    with pytest.raises(ConfigError):
        validate_profile_name(name)


def test_unknown_default_profile():
    with pytest.raises(ConfigError):
        Config.from_dict({"version": 2, "default_profile": "x", "profiles": {"a": {"items": []}}})


def test_save_load_roundtrip_with_backup(tmp_path):
    path = tmp_path / "sub" / "config.json"
    cfg = Config(profiles={"work": Profile(items=[Item("url", "https://a.com", name="A")], delay=0.5)}, default_profile="work")
    save(cfg, path)
    first = path.read_text(encoding="utf-8")
    cfg.get("work").delay = 2.0
    save(cfg, path)
    backup = tmp_path / "sub" / "config.json.bak"
    assert backup.read_text(encoding="utf-8") == first  # backup holds the previous version
    assert load(backup).get("work").delay == 0.5
    loaded = load(path)
    assert loaded.to_dict() == cfg.to_dict()
    assert json.loads(path.read_text())["version"] == 2


def test_load_errors(tmp_path):
    with pytest.raises(ConfigError):
        load(tmp_path / "missing.json")
    bad = tmp_path / "bad.json"
    bad.write_text("{nope")
    with pytest.raises(ConfigError, match="not valid JSON"):
        load(bad)


def test_load_utf8_bom(tmp_path):
    path = tmp_path / "c.json"
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps({"websites": ["https://a.com"]}).encode())
    assert load(path).get().items[0].target == "https://a.com"


def test_example_config_is_valid():
    from pathlib import Path

    cfg = load(Path(__file__).resolve().parent.parent / "examples" / "config.example.json")
    assert set(cfg.profiles) == {"work", "study"}
    assert cfg.get("study").items[0].target == "https://youtube.com"


@pytest.mark.parametrize("field", ["name", "target"])
def test_control_characters_rejected(field):
    item = {"type": "url", "target": "https://a.com", "name": "ok"}
    item[field] = item[field] + "\x1b]52;c;ZXZpbA==\x07"
    with pytest.raises(ConfigError, match="control characters"):
        Item.from_value(item)
    with pytest.raises(ConfigError):
        Profile.from_dict({"description": "x\x1b[2J", "items": []}, "p")
    with pytest.raises(ConfigError):
        Item.from_value({"type": "app", "target": "x", "args": ["a\nb"]})


def test_equivalent_urls_are_duplicates():
    p = Profile(items=[Item("url", "https://GitHub.com/")])
    assert p.contains(Item("url", "https://github.com"))
    assert not p.contains(Item("url", "https://github.com/other"))
    assert p.find("github.com") == 0
