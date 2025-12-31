import regex as re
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
    # FIXME this function is pretty much not needed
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

#
# patterns
#

def pattern_to_re(
    pattern: str,
    greedy: bool = True,
    match_start: bool = False,
    match_end: bool = False,
    from_end: bool = False,
) -> str:
    # mostly copied from cpython/Lib/fnmatch.py

    index, end = 0, len(pattern)

    res = ''

    while index < end:
        char = pattern[index]
        index += 1

        if char == '*':
            res += '.*'
            if not greedy:
                res += '?'
        elif char == '?':
            res += '.'
        elif char == '[':
            close_index = index
            if close_index < end and pattern[close_index] == '!':
                close_index += 1
            if close_index < end and pattern[close_index] == ']':
                close_index += 1
            # can probably replace with a `str.find`
            while close_index < end and pattern[close_index] != ']':
                close_index += 1
            if close_index >= end:
                res += '\\['
            else:
                inner = pattern[index:close_index]
                if '--' not in inner:
                    # no idea why
                    inner = inner.replace('\\', r'\\')
                else:
                    # '--' in inner, set difference? wtf?
                    chunks = []
                    set_index = index+2 if pattern[index] == '!' else index+1
                    while True:
                        set_index = pattern.find('-', set_index, close_index)
                        if set_index < 0:
                            break
                        chunks.append(pattern[index:set_index])
                        index = set_index + 1
                        set_index += 3
                    chunks.append(pattern[index:close_index])
                    # escape backslashes and hyphens
                    inner = str.join(
                        '-',
                        (
                            s.replace('\\', r'\\').replace('-', r'\-')
                            for s in chunks
                        )
                    )
                # escape set operations
                inner = re.sub(r'([&~|])', r'\\\1', inner)
                index = close_index + 1
                if inner[0] == '!':
                    inner = '^' + inner[1:]
                elif inner[0] in ('^', '['):
                    inner = '\\' + inner
                res += '[%s]' % inner
        else:
            res += re.escape(char)
    if match_start:
        res = "^" + res
    if match_end:
        res += "$"
    if from_end:
        res = "(?r)" + res
    return res

def trim_r(value: str, pattern: str, max: bool=False) -> str:
    re_pattern = pattern_to_re(
            pattern,
            greedy=max,
            match_end=True,
            from_end=True,
    )

    match = re.search(re_pattern, value)
    if match is None:
        return value
    return value[:match.start()]

def trim_l(value: str, pattern: str, max: bool=False) -> str:
    re_pattern = pattern_to_re(
            pattern,
            greedy=max,
            match_start=True,
    )

    match = re.search(re_pattern, value)
    if match is None:
        return value
    return value[match.end():]

