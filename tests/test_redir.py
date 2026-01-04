import pytest
import sys

from cmd_shell import (
        shell,
        pipe as i_pipe,
)

class FileWriter(i_pipe.IWriter):

    _closed = False

    def __init__(self, location):
        self._location = location

    async def send(self, value):
        if self._closed: raise BrokenPipeError()
        print(self._location, value)

    def close(self):
        self._closed = True

    def dup(self):
        if self._closed: raise BrokenPipeError()
        return FileWriter(self._location)

class Commander:

    async def do_echo(self, *argv: str, pipes):
        await pipes[1].send(str.join(" ", argv[1:]))
        return 0

    async def do_readline(self, *_, pipes):
        await pipes[1].send(
            await pipes[0].recv()
        )

    async def do_cat(self, *argv: str, pipes):
        for pipe in pipes.values():
            try:
                pipe.recv
            except AttributeError:
                continue

            async for item in pipe:
                await pipes[1].send(item)

        return 0

    def file_writer(self, location: str, ignore_append=False):
        return FileWriter(location)

    def file_reader(self, location: str):
        return i_pipe.LinesReader(
                f"{location} {no}"
                for no in range(3)
        )


def _common(c, r):
    runner = shell.Shell(Commander())

    runner.run(r.input)
    captured = c.readouterr()

    with open(r.expect) as fd:
        expected = fd.read()

    assert expected == captured.out

def test_basic(capsys, resources):
    _common(capsys, resources)

def test_heredoc(capsys, resources):
    _common(capsys, resources)
