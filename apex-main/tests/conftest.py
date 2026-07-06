"""apex-main 测试公共夹具。"""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pytest

from apex_config import AppConfig

from apex_main import ApexApp


@pytest.fixture()
def config(tmp_path: Path) -> AppConfig:
    return AppConfig(data_dir=tmp_path / "apex")


@pytest.fixture()
def app(config: AppConfig) -> Iterator[ApexApp]:
    application = ApexApp(config=config)
    yield application
    if application.context is not None:
        application.shutdown()
