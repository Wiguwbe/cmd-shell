import pytest

from cmd_shell import (
        exc,
        shell,
)

class Commander:

    async def do_echo(self, *argv: str, pipes):
        await pipes[1].send( str.join(" ", argv[1:]))

    async def do_false(self, *_):
        return 1

    async def do_true(self, *_):
        return 0

def test_basic(capsys: "pytest.CaptureFixture[str]", resources):

    runner = shell.Shell(Commander())

    runner.run(resources.input)

    captured = capsys.readouterr()

    with open(resources.expect) as fd:
        expected = fd.read()

    assert expected == captured.out

def test_error(resources):

    runner = shell.Shell(Commander())

    with pytest.raises(exc.CommandError):
        runner.run(resources.input)

def test_semi(capsys, resources):

    runner = shell.Shell(Commander())

    runner.run(resources.input)

    captured = capsys.readouterr()

    with open(resources.expect) as fd:
        expected = fd.read()

    assert expected == captured.out

def test_not(resources):

    runner = shell.Shell(Commander())

    with pytest.raises(exc.CommandError):
        runner.run(resources.input)
