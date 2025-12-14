import sys
import traceback
import types
import typing as t

from cmd_shell import exc

# generator wrapper

class GeneratorW:

    def __init__(self, candidate: "t.Any"):
        if isinstance(candidate, types.GeneratorType):
            self._gen = candidate
            self._value = None
        else:
            self._gen = []
            self._value = candidate

    @property
    def ret(self):
        return self._value

    def __iter__(self):
        ret = yield from self._gen
        if ret is None:
            return self._value
        self._value = ret
        return ret

# helper to "normalize" errors
def do_command(function: t.Callable, *args: t.Any):
    try:
        ret = yield from GeneratorW(function(*args))
        if ret is None:
            ret = 0
    except exc.NotImplementedErrorI as e:
        raise e
    except Exception as e:
        print(traceback.format_exc(), file=sys.stderr)
        ret = 1

    return ret
