#
# copied mostly from libdash/parser.py
#
# modified to return a shasta's Node and to pass the interactive flag
#

import ctypes
import libdash.parser
import shasta.ast_node
import shasta.json_to_ast
import typing as t

def parse(
    input_file: str|None = None,
    init: bool = True
) -> "t.Generator[shasta.ast_node.Command, None, None]":

    # TODO maybe the `init` is avoidable if we make it an attribute
    dash = ctypes.CDLL(libdash.parser.libdash_library_path())

    if init:
        libdash.parser.initialize(dash)

    if input_file is None or input_file == "-":
        interactive = True
        libdash.parser.setinputtostdin(dash)
    else:
        interactive = False
        libdash.parser.setinputfile(dash, input_file)

    # ?
    smark = libdash.parser.init_stack(dash)

    NEOF = ctypes.addressof(ctypes.c_int.in_dll(dash, "tokpushback"))
    NERR = ctypes.addressof(ctypes.c_int.in_dll(dash, "lasttoken"))

    while True:

        n_ptr_c = libdash.parser.parsecmd_safe(dash, interactive)

        if n_ptr_c is None:
            continue
        if n_ptr_c == NEOF:
            break
        if n_ptr_c == NERR:
            raise libdash.parser.ParsingException()
        # else
        n_ptr = ctypes.cast(n_ptr_c, ctypes.POINTER(libdash.parser.union_node))

        new_ast = libdash.parser.of_node(n_ptr)

        yield shasta.json_to_ast.to_ast_node(new_ast)

        libdash.parser.pop_stack(dash, smark)

if __name__ == "__main__":
    import os
    import sys

    os.environ["PS1"] = "$ "
    os.environ["PS2"] = "> "
    os.environ["PS4"] = "+ "

    try:
        file = sys.argv[1]
    except IndexError:
        file = "-"

    for node in parse(file):
        print(repr(node))
