import pytest

from cmd_shell import shell

class Commander:

    async def do_eq(self, _: str, left: str, right: str):
        if left == right:
            return 0
        return 1

    async def do_true(self, *_):
        return 0

    async def do_false(self, *_):
        return 1

    async def do_echo(self, *args: str, pipes):
        await pipes[1].send(str.join(" ", args[1:]))
        return 0

def _common(capsys, resources):
    runner = shell.Shell(Commander())

    runner.run(resources.input)

    captured = capsys.readouterr()

    with open(resources.expect) as fd:
        expected = fd.read()

    assert expected == captured.out

def test_if(capsys, resources):
    _common(capsys, resources)

def test_while(capsys, resources):
    _common(capsys, resources)
