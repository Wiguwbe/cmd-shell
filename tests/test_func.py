import pytest

from cmd_shell import shell

class Commander:

    async def do_echo(self, _, *args: str, pipes):
        await pipes[1].send(str.join(" ", args))

    async def do_cat(self, _, *args: str, pipes: dict):
        # usually: check if file is given, otherwise read from 0/stdin
        # here, for testing, just cat stdin
        async for item in pipes[0]:
            await pipes[1].send(item)
        return 0


def _common(capsys, resources):
    runner = shell.Shell(Commander())

    runner.run(resources.input)

    captured = capsys.readouterr()

    with open(resources.expect) as fd:
        expected = fd.read()

    assert expected == captured.out

def test_func(capsys, resources):
    _common(capsys, resources)

def test_func_pipe(capsys, resources):
    _common(capsys, resources)
