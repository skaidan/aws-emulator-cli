"""The root command loads its subcommands on demand."""

from __future__ import annotations

import os
import subprocess
import sys

import click
import pytest
from click.testing import CliRunner

from awsemu.cli import LAZY_COMMANDS, cli
from awsemu.commands._common import AliasedGroup


@pytest.mark.parametrize("name", sorted(LAZY_COMMANDS))
def test_every_lazy_command_loads_under_its_name(name):
    ctx = click.Context(cli)
    command = cli.get_command(ctx, name)
    assert command is not None, name
    assert command.name == name


@pytest.mark.parametrize(("alias", "target"), sorted(AliasedGroup.ALIASES.items()))
def test_aliases_load_their_command(alias, target):
    assert cli.get_command(click.Context(cli), alias).name == target


def test_unambiguous_prefixes_load_their_command():
    ctx = click.Context(cli)
    assert cli.get_command(ctx, "stat").name == "status"
    assert cli.get_command(ctx, "overv").name == "overview"


def test_help_lists_every_command():
    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    for name in LAZY_COMMANDS:
        assert f"  {name} " in result.output, name


def test_version_imports_no_command_and_no_heavy_dependency():
    code = (
        "import sys\n"
        "from awsemu.cli import cli\n"
        "try:\n"
        "    cli(['--version'], prog_name='awsemu')\n"
        "except SystemExit:\n"
        "    pass\n"
        "heavy = ['rich', 'boto3', 'botocore', 'awsemu.ui', 'awsemu.proxy', 'awsemu.runtime', 'yaml']\n"
        "loaded = [m for m in sys.modules if m.startswith('awsemu.commands.') and m != 'awsemu.commands._common']\n"
        "loaded += [m for m in heavy if m in sys.modules]\n"
        "print('loaded=' + ','.join(loaded))\n"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert "loaded=\n" in out, out


HEAVY_FOR_FAST_PATHS = (
    "rich",
    "boto3",
    "botocore",
    "yaml",
    "cryptography",
    "ssl",
    "urllib.request",
    "awsemu.proxy",
    "awsemu.health",
    "awsemu.runtime",
    "awsemu.clients",
)


def _loaded_after(tmp_path, body: str, extra_env: dict[str, str]) -> list[str]:
    code = (
        "import sys\n"
        "from awsemu.cli import cli\n"
        f"heavy = {HEAVY_FOR_FAST_PATHS!r}\n"
        "try:\n"
        f"    {body}\n"
        "except SystemExit:\n"
        "    pass\n"
        "cmds = [m for m in sys.modules if m.startswith('awsemu.commands.') and m != 'awsemu.commands._common']\n"
        "print('loaded=' + ','.join([m for m in heavy if m in sys.modules] + cmds))\n"
    )
    env = {**os.environ, "HOME": str(tmp_path), "USERPROFILE": str(tmp_path), **extra_env}
    env.pop("AWSEMU_PROXY", None)
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True, env=env, cwd=tmp_path
    )
    line = [x for x in result.stdout.splitlines() if x.startswith("loaded=")][-1]
    return line[7:].split(","), result.stdout


def test_env_imports_no_rich_tls_or_proxy_module(tmp_path):
    loaded, _ = _loaded_after(tmp_path, "cli(['env'], prog_name='awsemu')", {})
    assert loaded == ["awsemu.commands.env"]  # the command itself, nothing heavy


def test_command_name_completion_imports_no_command_dependency(tmp_path):
    loaded, out = _loaded_after(
        tmp_path,
        "cli(prog_name='awsemu')",
        {"_AWSEMU_COMPLETE": "bash_complete", "COMP_WORDS": "awsemu s", "COMP_CWORD": "1"},
    )
    assert loaded == [""]
    assert "plain,status" in out


def test_broken_rich_falls_back_to_plain(tmp_path):
    (tmp_path / "rich").mkdir()
    (tmp_path / "rich" / "__init__.py").write_text("raise ImportError('broken')\n")
    code = (
        "from awsemu import ui\n"
        "ui.echo('hello')\n"
        "ui.table(['a'], [[ui.styled('x', 'warn')]])\n"
        "ui.kv([('k', 'v')])\n"
        "print('HAVE_RICH=' + str(ui.HAVE_RICH))\n"
    )
    env = {**os.environ, "PYTHONPATH": str(tmp_path), "AWSEMU_PLAIN": ""}
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True, env=env).stdout
    assert "hello" in out
    assert "x" in out
    assert "k  v" in out
    assert "HAVE_RICH=False" in out


@pytest.mark.parametrize("incomplete", ["", "s", "re", "-", "--"])
def test_bash_completion_matches_click(monkeypatch, incomplete):
    def items(shell):
        monkeypatch.setenv("_AWSEMU_COMPLETE", shell)
        ctx = click.Context(cli)
        return [(i.type, i.value) for i in cli.shell_complete(ctx, incomplete)]

    monkeypatch.setenv("_AWSEMU_COMPLETE", "zsh_complete")
    expected = [(i.type, i.value) for i in click.Group.shell_complete(cli, click.Context(cli), incomplete)]
    assert items("bash_complete") == expected


def test_no_lazy_command_is_hidden():
    """The bash completion shortcut lists every name, so it relies on this."""
    ctx = click.Context(cli)
    assert [n for n in LAZY_COMMANDS if cli.get_command(ctx, n).hidden] == []


def test_sdk_env_uses_the_proxy_only_when_the_project_asks(tmp_path, monkeypatch):
    from awsemu import envvars, proxy

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(proxy, "running", lambda port: {"endpoint_url": "http://127.0.0.1:9298", "ca": None})
    assert envvars.sdk_env(9297, None, []) == ({}, [])  # no project: no proxy
    (tmp_path / "awsemu.toml").write_text("proxy = true\n")
    assert envvars.sdk_env(9297, None, []) == ({"AWS_ENDPOINT_URL": "http://127.0.0.1:9298"}, [])
    assert envvars.sdk_env(9297, False, []) == ({}, [])
    monkeypatch.setattr(proxy, "running", lambda port: None)
    assert envvars.sdk_env(9297, None, []) == ({}, [])
