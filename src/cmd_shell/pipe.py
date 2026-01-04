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
                self._pending_writes.remove((value,fut))
            raise

class IReader:
    async def recv(self) -> t.Any: ...
    def close(self) -> None: ...
    def dup(self) -> "IReader": raise NotImplementedError()
    async def __aiter__(self) -> "t.Generator[t.Any, None, None]":
        raise NotImplementedError()

class IWriter:
    async def send(self, value) -> None: ...
    def close(self) -> None: ...
    def dup(self) -> "IWriter": raise NotImplementedError()


class Reader(IReader):

    _pipe: "Pipe|None"

    def __init__(self, pipe: Pipe):
        self._pipe = pipe
        self._pipe.readers += 1

    def __del__(self):
        self.close()

    async def recv(self):
        if self._pipe is None:
            # or broken pipe?
            raise EOFError()
        return await self._pipe.read()

    def close(self):
        if self._pipe is None:
            return
        self._pipe.readers -= 1
        self._pipe = None

    def dup(self) -> "Reader":
        if self._pipe is None:
            raise BrokenPipeError()
        return Reader(self._pipe)

    async def __aiter__(self):
        # it's a consuming generator
        while self._pipe is not None:
            try:
                yield await self._pipe.read()
            except EOFError:
                break
        return

class Writer(IWriter):

    _pipe: "Pipe|None"

    def __init__(self, pipe: Pipe):
        self._pipe = pipe
        self._pipe.writers += 1

    def __del__(self):
        self.close()

    async def send(self, value):
        if self._pipe is None:
            raise BrokenPipeError()
        return await self._pipe.write(value)

    def close(self):
        if self._pipe is None:
            return
        self._pipe.writers -= 1
        self._pipe = None

    def dup(self) -> "Writer":
        if self._pipe is None:
            raise BrokenPipeError()
        return Writer(self._pipe)

class StdoutWriter(IWriter):

    _closed = False

    async def send(self, value):
        if self._closed:
            raise BrokenPipeError()
        print(value)

    def close(self):
        self._closed = True

    def dup(self):
        if self._closed:
            raise BrokenPipeError()
        return StdoutWriter()

class LinesReader(IReader):
    # for heredocs

    _items: "t.Iterator[t.Any]"
    _closed = False

    def __init__(self, items: "t.Iterable[t.Any]"):
        self._items = iter(items)

    async def recv(self):
        if self._closed:
            raise BrokenPipeError()
        try:
            return next(self._items)
        except StopIteration:
            raise EOFError()

    def close(self):
        self._closed = True

    def dup(self):
        if self._closed:
            raise BrokenPipeError()
        return LinesReader(self._items)

    async def __aiter__(self):
        # this may cause async problems
        for item in self._items:
            yield item

