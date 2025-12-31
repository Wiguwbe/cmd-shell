import pytest

from cmd_shell import (
        shell,
)

class Commander:

    async def do_echo(self, *argv: str, pipes):
        await pipes[1].send(str.join(" ", argv[1:]))

    async def do_rev(self, *_: str, pipes):
        async for line in pipes[0]:
            await pipes[1].send(str.join("", reversed(line)))

def test_basic(capsys: "pytest.CaptureFixture[str]", resources):

    runner = shell.Shell(Commander())

    runner.run(resources.input)

    captured = capsys.readouterr()

    with open(resources.expect) as fd:
        expected = fd.read()

    assert captured.out == expected
