from pathlib import Path

import pytest

from conftest import TEMPLATE
from rattleduck_core.config import ConfigError, load_settings

SECRETS = {
    "RDUCK_APP_DB_PASSWORD": "app-secret",
    "RDUCK_LAKE_DB_PASSWORD": "lake-secret",
    "RDUCK_S3_KEY_ID": "key-secret",
    "RDUCK_S3_SECRET": "s3-secret",
}


@pytest.mark.req("DX-3")
def test_one_file_holds_both_profiles() -> None:
    development = load_settings(TEMPLATE, SECRETS)
    production = load_settings(TEMPLATE, {**SECRETS, "RDUCK_PROFILE": "production"})

    assert development.profile.demo_users
    assert not production.profile.demo_users
    assert production.profile.secure_cookies
    assert development.app_dsn["password"] == "app-secret"


@pytest.mark.req("DX-3")
def test_secrets_stay_out_of_logs() -> None:
    assert "secret" not in repr(load_settings(TEMPLATE, SECRETS).secrets)


@pytest.mark.req("DX-3")
def test_a_secret_in_the_file_is_refused(tmp_path: Path) -> None:
    text = (TEMPLATE / "rduck.toml").read_text()
    (tmp_path / "rduck.toml").write_text(
        text.replace('{ host = "postgres" }', '{ host = "postgres", password = "x" }')
    )
    with pytest.raises(ConfigError, match="password"):
        load_settings(tmp_path, SECRETS)


def test_errors_say_what_to_change(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match=r"No rduck\.toml"):
        load_settings(tmp_path, SECRETS)
    with pytest.raises(ConfigError, match="development, production"):
        load_settings(TEMPLATE, {**SECRETS, "RDUCK_PROFILE": "staging"})
    with pytest.raises(ConfigError, match="RDUCK_S3_SECRET"):
        _ = load_settings(TEMPLATE, {**SECRETS, "RDUCK_S3_SECRET": ""}).secrets.s3_secret
