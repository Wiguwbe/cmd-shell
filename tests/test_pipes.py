import pytest

from cmd_shell import (
        shell,
)

class Commander:

    def do_echo(self, *argv: str):
        yield str.join(" ", argv[1:])

    def do_rev(self, *_: str, pipes):

        for line in pipes[0]:
            yield str.join("", reversed(line))

def test_basic(capsys: "pytest.CaptureFixture[str]", resources):

    runner = shell.Shell(Commander())

    runner.run(resources.input)

    captured = capsys.readouterr()

    with open(resources.expect) as fd:
        expected = fd.read()

    assert captured.out == expected
