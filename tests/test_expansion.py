import pytest

from cmd_shell import shell

class Commander:

    def do_echo(self, *argv: str):
        yield str.join(" ", argv[1:])
        return 0

    def do_lines(self, *argv: str):
        yield from argv[1:]
        return 0

def _common(capsys, resources):
    runner = shell.Shell(Commander())

    runner.run(resources.input)

    captured = capsys.readouterr()

    with open(resources.expect) as fd:
        expected = fd.read()

    assert expected == captured.out

def test_quoted(capsys, resources):
    _common(capsys, resources)

def test_arithmetic(capsys, resources):
    _common(capsys, resources)

def test_sub(capsys, resources):
    _common(capsys, resources)
