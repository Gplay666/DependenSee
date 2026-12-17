import argparse

import pytest

from dependensee import cli
from dependensee import main as main_module
from dependensee.main import FRONTEND


def test_parser_defaults(monkeypatch):
    monkeypatch.delenv("DEPENDENSE_PORT", raising=False)
    monkeypatch.delenv("DEPENDENSE_HOST", raising=False)

    args = cli.build_parser().parse_args([])

    assert args.host == "0.0.0.0"
    assert args.port == 8000


@pytest.mark.parametrize("flag", ["-p", "--port"])
def test_parser_port(flag):
    args = cli.build_parser().parse_args([flag, "8123"])

    assert args.port == 8123


@pytest.mark.parametrize("value", ["0", "65536", "-1", "abc"])
def test_parser_rejects_invalid_port(value):
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["--port", value])


def test_port_number_message():
    with pytest.raises(argparse.ArgumentTypeError, match="1–65535"):
        cli.port_number("0")


def test_parser_reads_environment(monkeypatch):
    monkeypatch.setenv("DEPENDENSE_HOST", "127.0.0.1")
    monkeypatch.setenv("DEPENDENSE_PORT", "9000")

    args = cli.build_parser().parse_args([])

    assert args.host == "127.0.0.1"
    assert args.port == 9000


def test_ssh_server_address(monkeypatch):
    monkeypatch.setenv("SSH_CONNECTION", "192.168.0.105 5555 192.168.0.100 22")

    assert cli._ssh_server_address() == "192.168.0.100"


def test_ssh_server_address_ignores_ipv6(monkeypatch):
    monkeypatch.setenv("SSH_CONNECTION", "192.168.0.105 5555 2001:db8::1 22")

    assert cli._ssh_server_address() is None


def test_banner_wildcard(monkeypatch):
    monkeypatch.setattr(cli, "_lan_addresses", lambda: ["192.168.0.100"])

    banner = cli.format_banner("0.0.0.0", 8000)

    assert "http://192.168.0.100:8000/" in banner
    assert "http://127.0.0.1:8000/" in banner
    assert "http://192.168.0.100:8000/api/docs" in banner


def test_banner_lists_extra_addresses(monkeypatch):
    monkeypatch.setattr(cli, "_lan_addresses", lambda: ["192.168.0.100", "10.0.0.5"])

    banner = cli.format_banner("0.0.0.0", 8000)

    assert "http://10.0.0.5:8000/" in banner


def test_banner_single_host(monkeypatch):
    monkeypatch.setattr(cli, "_lan_addresses", lambda: ["192.168.0.100"])

    banner = cli.format_banner("127.0.0.1", 9000)

    assert "http://127.0.0.1:9000/" in banner
    assert "192.168.0.100" not in banner


def test_main_runs_uvicorn(monkeypatch, capsys):
    calls = {}
    monkeypatch.setattr(cli, "_lan_addresses", lambda: [])
    monkeypatch.setattr(
        cli.uvicorn,
        "run",
        lambda target, host, port, reload: calls.update(
            target=target, host=host, port=port, reload=reload
        ),
    )

    result = cli.main(["--host", "127.0.0.1", "-p", "8123"])

    assert result == 0
    assert calls == {
        "target": "dependensee.main:app",
        "host": "127.0.0.1",
        "port": 8123,
        "reload": False,
    }
    assert "http://127.0.0.1:8123/" in capsys.readouterr().out


def test_frontend_directory_is_found():
    assert FRONTEND is not None
    assert (FRONTEND / "index.html").is_file()
    assert (FRONTEND / "js" / "app.js").is_file()


def test_frontend_directory_from_system_prefix(monkeypatch, tmp_path):
    prefix = tmp_path / "prefix"
    frontend = prefix / "share" / "dependensee" / "frontend"
    frontend.mkdir(parents=True)
    (frontend / "index.html").write_text("ok", encoding="utf-8")
    fake_main = tmp_path / "site" / "dependensee" / "main.py"
    fake_main.parent.mkdir(parents=True)
    fake_main.write_text("", encoding="utf-8")

    monkeypatch.delenv("DEPENDENSE_FRONTEND", raising=False)
    monkeypatch.setattr(main_module, "__file__", str(fake_main))
    monkeypatch.setattr(main_module.sys, "prefix", str(prefix))
    monkeypatch.setattr(main_module.sys, "base_prefix", str(prefix))
    monkeypatch.setattr(
        main_module.sysconfig, "get_path", lambda name: str(prefix / "local")
    )

    assert main_module.frontend_directory() == frontend.resolve()
