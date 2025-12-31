import pytest

from cmd_shell import shell

class Commander:

    async def do_echo(self, *argv, pipes):
        await pipes[1].send(str.join(" ", argv[1:]))

    async def do_false(self, *_):
        return 1

    async def do_true(self, *_):
        return 0

def test_and(capsys, resources):

    runner = shell.Shell(Commander(), False)

    runner.run(resources.input)

    captured = capsys.readouterr()

    with open(resources.expect) as fd:
        expected = fd.read()

    assert expected == captured.out

def test_or(capsys, resources):

    runner = shell.Shell(Commander(), False)

    runner.run(resources.input)

    captured = capsys.readouterr()

    with open(resources.expect) as fd:
        expected = fd.read()

    assert expected == captured.out

def test_complex(capsys, resources):

    runner = shell.Shell(Commander(), exit_on_error=False)

    runner.run(resources.input)

    captured = capsys.readouterr()

    with open(resources.expect) as fd:
        expected = fd.read()

    assert expected == captured.out
