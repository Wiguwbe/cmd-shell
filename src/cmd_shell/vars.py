import os

class Vars:

    def __init__(self, vars: "dict[str,str]|None" = None):
        self._stack: "list[dict[str,str]]" = []
        if vars is None:
            vars = {}
        self._stack.append(vars)

    def push(self, vars: "dict[str, str]"):
        self._stack.append(vars)

    def pop(self) -> "dict[str, str]":
        return self._stack.pop()

    def __getitem__(self, key):
        for vars in reversed(self._stack):
            try:
                return vars[key]
            except KeyError:
                continue
        # else
        return os.environ[key]

class VarsView:

    def __init__(self, vars: Vars):
        self._vars = vars

    def __getitem__(self, key):
        return self._vars[key]
