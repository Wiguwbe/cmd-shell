import os
import typing as t

class Vars(t.Mapping):

    def __init__(self, vars: "dict[str,str]|None" = None):
        self._stack: "list[dict[str,str]]" = []
        if vars is None:
            vars = {}
        self._stack.append(vars)

    def push(self, vars: "dict[str, str]"):
        self._stack.append(vars)

    def pop(self) -> "dict[str, str]":
        return self._stack.pop()

    def set_all(self, data: dict):
        self._stack[-1].update(data)

    def __getitem__(self, key):
        for vars in reversed(self._stack):
            try:
                return vars[key]
            except KeyError:
                continue
        # else
        return os.environ[key]

    def __setitem__(self, key, value):
        self._stack[-1][key] = value

    def __iter__(self):
        raise NotImplementedError

    def __len__(self):
        raise NotImplementedError

class VarsView(t.Mapping):

    def __init__(self, vars: Vars):
        self._vars = vars

    def __getitem__(self, key):
        return self._vars[key]

    def __iter__(self):
        raise NotImplementedError

    def __len__(self):
        raise NotImplementedError
