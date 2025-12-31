import pytest

from cmd_shell import shell

class Commander:

    async def do_echo(self, *argv: str, pipes):
        await pipes[1].send(str.join(" ", argv[1:]))

# TODO extract this somewhere
def _common(capsys, resources):
    runner = shell.Shell(Commander())

    runner.run(resources.input)

    captured = capsys.readouterr()

    with open(resources.expect) as fd:
        expected = fd.read()

    assert expected == captured.out

def test_vars(capsys, resources):
    _common(capsys, resources)

def test_trimming(capsys, resources):
    _common(capsys, resources)
