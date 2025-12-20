
import inspect
import typing as t

from cmd_shell import (
    exc,
    parser,
    util,
    vars,
)

if t.TYPE_CHECKING:
    import shasta.ast_node

Pipes = t.NewType("Pipes", "dict[int, t.Generator]")

class Shell:

    def __init__(self, commander: t.Any, exit_on_error: bool = True):
        self._commander = commander
        self._vars = vars.Vars()
        self._init = True

        self._exit_on_error = [exit_on_error]
        self._pipes: "list[Pipes]" = []

    def run(self, input_file: str|None = None):

        init = self._init
        self._init = False

        for node in parser.parse(input_file, init):
            generator = self._run_command(node)

            for line in generator:
                print(line)

    def _run_command(self, node: "shasta.ast_node.Command"):
        ret_val = yield from util.do_command(self._visit, node)

        if ret_val != 0 and self._exit_on_error[-1]:
            raise exc.CommandError()

    #
    # _visit_* to traverse the Node Tree
    #

    def _visit(self, node: "shasta.ast_node.Command") -> t.Any:

        try:
            visitor = getattr(self, f"_visit_{node.NodeName}")
        except AttributeError as ex:
            raise exc.NotImplementedErrorI(f"Unknown node type {node.NodeName}") from ex

        return visitor(node)


    def _visit_Pipe(self, node: "shasta.ast_node.PipeNode") -> t.Any:
        # TODO check `is_background` (or ignore? error?)

        # TODO check errors in between

        in_generator = None
        for command in node.items:
            if in_generator is not None:
                pipes = {0: in_generator}
                self._pipes.append(pipes)

            out_generator = self._visit(command)

            if in_generator is not None:
                self._pipes.pop()

            in_generator = out_generator

        # last generator goes
        return out_generator

    def _visit_Command(self, node: "shasta.ast_node.CommandNode") -> t.Any:

        # TODO check assignments

        pipes = {}
        try:
            pipes.update(self._pipes[-1])
        except IndexError:
            pass

        # TODO check redir_list

        argv = [
            self._expand_arg_list(arg)
            for arg in node.arguments
        ]

        # TODO if len(argv) == 0, it's only to set variables/assignments

        command_name = argv[0]

        try:
            command = getattr(self._commander, f"do_{command_name}")
        except AttributeError:
            command = self._commander.default

        kwds = {}

        signature = inspect.signature(command)
        if 'pipes' in signature.parameters:
            kwds["pipes"] = pipes

        return command(*argv, **kwds)

    #def _visit_Subshell(self, node: "shasta.ast_node.SubshellNode") -> t.Any: ...
    def _visit_And(self, node: "shasta.ast_node.AndNode") -> t.Any:
        ret = yield from util.do_command(self._visit, node.left_operand)
        if ret == 0:
            ret = yield from util.do_command(self._visit, node.right_operand)
        return ret

    def _visit_Or(self, node: "shasta.ast_node.OrNode") -> t.Any:
        ret = yield from util.do_command(self._visit, node.left_operand)
        if ret != 0:
            ret = yield from util.do_command(self._visit, node.right_operand)

        return ret

    def _visit_Semi(self, node: "shasta.ast_node.SemiNode") -> t.Any:

        # TODO what is the `semicolon`? Probably just to group commands

        # how the fuck do we do for semicolon?

        ret = yield from util.do_command(self._visit, node.left_operand)
        if ret != 0 and self._exit_on_error[-1]:
            raise exc.CommandError()

        ret = yield from util.do_command(self._visit, node.right_operand)
        return ret

    #def _visit_Not(self, node: "shasta.ast_node.NotNode") -> t.Any: ...
    # wtf is a RedirNode?

    def _visit_Background(self, node: "shasta.ast_node.BackgroundNode") -> t.Any:
        # we don't do this at all
        raise exc.NotImplementedErrorI()

    # do we allow functions?
    #def _visit_Defun(self, node: "shasta.ast_node.DefunMode") -> t.Any: ...

    #def _visit_For(self, node: "shasta.ast_node.ForNode") -> t.Any: ...



    #
    # _expand_* to expand Args/Strings
    #

    def _expand_arg_list(self, arg_list: "list[shasta.ast_node.ArgChar]") -> str:

        return str.join('', (self._expand(arg) for arg in arg_list))

    def _expand(self, arg: "shasta.ast_node.ArgChar") -> str:

        try:
            expander = getattr(self, f"_expand_{arg.NodeName}")
        except AttributeError as ex:
            raise exc.NotImplementedErrorI(f"Unknown arg type {arg.NodeName}") from ex

        return expander(arg)

    def _expand_C(self, arg: "shasta.ast_node.CArgChar") -> str:
        return chr(arg.char)

    # TODO _redir_* for RedirectionNode


if __name__ == "__main__":
    import os
    from types import SimpleNamespace

    os.environ["PS1"] = "$ "
    os.environ["PS2"] = "> "
    os.environ["PS4"] = "+ "

    def default(*argv):
        print("would execute:", argv)

    commander = SimpleNamespace(default=default)

    shell = Shell(commander)

    shell.run()
