import pytest

from cmd_shell import pipe as pipe_module

import asyncio

async def producer(w: pipe_module.Writer, to_send: int = 3):
    for i in range(to_send):
        await w.send(i)
    w.close()

async def consumer(r: pipe_module.Reader, to_recv: int = 3):
    received = []
    for i in range(to_recv):
        received.append(await r.recv())
    r.close()
    return received

test_data = [
    # to send, to receive, expected results
    (3, 3, None, [0,1,2]),
    (3, 4, None, EOFError),
    (4, 2, BrokenPipeError, [0,1])
]


@pytest.mark.parametrize("to_send,to_recv,exp_send,exp_recv", test_data)
def test_basic(to_send, to_recv, exp_send, exp_recv):

    pipe = pipe_module.Pipe()
    w,r = pipe.pair()

    task = asyncio.gather(
        producer(w, to_send),
        consumer(r, to_recv),
        return_exceptions=True,
    )

    loop = asyncio.get_event_loop()
    results = loop.run_until_complete(task)
    loop.close()

    if isinstance(exp_send, type) and issubclass(exp_send, BaseException):
        assert isinstance(results[0], exp_send)
    else:
        assert results[0] == exp_send

    if isinstance(exp_recv, type) and issubclass(exp_recv, BaseException):
        assert isinstance(results[1], exp_recv)
    else:
        assert results[1] == exp_recv

if __name__ == "__main__":
    test_basic(4,2,BrokenPipeError,[0,1])


