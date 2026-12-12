"""The committed configs/ folder loads and validates in every environment."""

from pathlib import Path

import pytest

from app_template.core.config import Environment, load_config

CONFIG_DIR = Path(__file__).resolve().parents[2] / "configs"


@pytest.mark.parametrize("environment", list(Environment))
def test_committed_configs_every_environment_loads(environment: Environment) -> None:
    # Act: a missing or broken file, an unknown key or a committed secret would raise ConfigError
    loaded = load_config(config_dir=CONFIG_DIR, environment=environment.value, environ={})

    # Assert
    assert loaded.environment is environment
    assert loaded.paths.root == CONFIG_DIR.parent.resolve()


def test_committed_configs_local_example_holds_only_known_keys(tmp_path: Path) -> None:
    # Arrange: use the example as this machine's config.local.json
    folder = tmp_path / "configs"
    folder.mkdir()
    for name in ("config.json", "config.dev.json"):
        (folder / name).write_text((CONFIG_DIR / name).read_text(encoding="utf-8"), encoding="utf-8")
    (folder / "config.local.json").write_text(
        (CONFIG_DIR / "config.local.example.json").read_text(encoding="utf-8"), encoding="utf-8"
    )

    # Act
    loaded = load_config(config_dir=folder, environment="dev", environ={})

    # Assert
    assert loaded.sources["paths.output_dir"] == "configs/config.local.json"
