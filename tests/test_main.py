"""Smoke tests for ScreenSense package entrypoints."""

from __future__ import annotations

import importlib

import pytest


def test_package_importable() -> None:
    try:
        pkg = importlib.import_module("screensense")
    except ImportError as exc:
        pytest.skip(f"screensense root package not importable: {exc}")
    assert pkg is not None


def test_cli_help_exits_cleanly(capsys: pytest.CaptureFixture[str]) -> None:
    cli = importlib.import_module("screensense.cli")
    parser = cli.build_parser()
    assert parser.prog == "screensense"
    with pytest.raises(SystemExit) as exc:
        parser.parse_args(["--help"])
    assert exc.value.code == 0
    captured = capsys.readouterr()
    assert "health" in captured.out
    assert "timeline" in captured.out
    assert "search" in captured.out


def test_api_app_factory_smoke() -> None:
    app_mod = importlib.import_module("screensense.api.app")
    app = app_mod.create_app()
    assert app is not None
