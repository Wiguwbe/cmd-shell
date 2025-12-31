import asyncio
import collections
import typing as t

# Pipe core

class Pipe:

    _pending_writes: "collections.deque[tuple[t.Any, asyncio.Future]]"
    _pending_reads: "collections.deque[asyncio.Future]"

    def __init__(self):
        self._readers = 0
        self._writers = 0

        self._pending_reads = collections.deque()
        self._pending_writes = collections.deque()

    @property
    def readers(self) -> int:
        return self._readers

    @readers.setter
    def readers(self, value: int):
        self._readers = value
        if self._readers <= 0:
            self._readers = 0

            while self._pending_writes:
                _, fut = self._pending_writes.popleft()
                fut.set_exception(BrokenPipeError())

    @property
    def writers(self) -> int:
        return self._writers

    @writers.setter
    def writers(self, value: int):
        self._writers = value
        if self._writers <= 0:
            self._writers = 0

            while self._pending_reads:
                fut = self._pending_reads.popleft()
                fut.set_exception(EOFError())

    def pair(self) -> "tuple[Writer,Reader]":
        w = Writer(self)
        r = Reader(self)
        return w,r

    async def read(self) -> t.Any:

        if self._pending_writes:
            value, write_future = self._pending_writes.popleft()
            write_future.set_result(None)
            return value

        if self._writers == 0:
            raise EOFError()

        loop = asyncio.get_running_loop()
        fut = loop.create_future()
        self._pending_reads.append(fut)

        try:
            return await fut
        except asyncio.CancelledError:
            if not fut.done():
                self._pending_reads.remove(fut)
            raise

    async def write(self, value: t.Any):

        if self._pending_reads:
            read_future = self._pending_reads.popleft()
            read_future.set_result(value)
            return

        if self._readers == 0:
            raise BrokenPipeError()

        loop = asyncio.get_running_loop()
        fut = loop.create_future()
        self._pending_writes.append((value, fut))

        try:
            await fut
        except asyncio.CancelledError:
            if not fut.done():
                self._pending_writes.remove(fut)
            raise

class Reader:

    _pipe: "Pipe|None"
    # could replace `_closed` with `_pipe is None`
    _closed: bool

    def __init__(self, pipe: Pipe):
        self._pipe = pipe
        self._closed = False
        self._pipe.readers += 1

    def __del__(self):
        self.close()

    async def recv(self):
        if self._closed:
            # or broken pipe?
            raise EOFError()
        assert self._pipe is not None
        return await self._pipe.read()

    def close(self):
        if self._closed:
            return
        self._closed = True
        assert self._pipe is not None
        self._pipe.readers -= 1
        self._pipe = None

    def dup(self) -> "Reader":
        if self._closed:
            raise BrokenPipeError()
        return Reader(self._pipe)

    async def __aiter__(self):
        # it's a consuming generator
        while not self._closed:
            assert self._pipe is not None
            try:
                yield await self._pipe.read()
            except EOFError:
                break
        return

class Writer:

    _pipe: "Pipe|None"
    _closed: bool

    def __init__(self, pipe: Pipe):
        self._pipe = pipe
        self._closed = False
        self._pipe.writers += 1

    def __del__(self):
        self.close()

    async def send(self, value):
        if self._closed:
            raise BrokenPipeError()
        assert self._pipe is not None
        return await self._pipe.write(value)

    def close(self):
        if self._closed:
            return
        self._closed = True
        assert self._pipe is not None
        self._pipe.writers -= 1
        self._pipe = None

    def dup(self) -> "Writer":
        if self._closed:
            raise BrokenPipeError()
        return Writer(self._pipe)
