
import inspect
import types
import typing as t

import shasta.ast_node

from cmd_shell import (
    eval as module_eval,
    exc,
    parser,
    util,
    vars,
)


Pipes = t.NewType("Pipes", "dict[int, t.Generator]")

class Shell:

    def __init__(self, commander: t.Any, exit_on_error: bool = True):
        self._commander = commander
        self._vars: "vars.Vars" = vars.Vars()
        self._init = True

        self._exit_on_error = [exit_on_error]
        self._pipes: "list[Pipes]" = []
        self._last_return = 0
        self._functions: "dict[str, t.Callable]" = {}

    def run(self, input_file: str|None = None):

        init = self._init
        self._init = False

        for node in parser.parse(input_file, init):
            generator = self._run_command(node)

            for line in generator:
                print(line)

        return self._last_return

    def _run_command(self, node: "shasta.ast_node.Command"):
        ret_val = yield from util.do_command(self._visit, node)

        self._last_return = ret_val

        if ret_val != 0 and self._exit_on_error[-1]:
            raise exc.CommandError()

    def _do_function(self, body: "shasta.ast_node.Command", *args: str, pipes) -> t.Any:
        pos_args = {
            str(i): arg
            for i, arg in enumerate(args)
        }

        self._pipes.append(pipes)
        self._vars.push(pos_args)

        ret = yield from util.do_command(self._visit, body)

        self._vars.pop()
        self._pipes.pop()

        return ret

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

        # check assignments
        command_vars = {}
        for a_node in node.assignments:
            assert isinstance(a_node, shasta.ast_node.AssignNode)
            value = self._expand_arg_list(a_node.val)
            command_vars[a_node.var] = value

        # TODO may need to have the pipes as a stack/overlay as well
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

        if len(argv) == 0:
            # assignment only
            self._vars.set_all(command_vars)
            return 0
        # else, set for context only
        self._vars.push(command_vars)

        command_name = argv[0]

        try:
            command = self._functions[command_name]
        except KeyError:
            try:
                command = getattr(self._commander, f"do_{command_name}")
            except AttributeError:
                command = self._commander.default

        kwds = {}

        signature = inspect.signature(command)
        if 'pipes' in signature.parameters:
            kwds["pipes"] = pipes

        ret = command(*argv, **kwds)

        self._vars.pop()

        return ret

    # probably wont implement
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

    def _visit_Not(self, node: "shasta.ast_node.NotNode") -> t.Any:
        ret = yield from util.do_command(self._visit, node.body)
        if ret == 0:
            return 1
        # else
        return 0

    # wtf is a RedirNode?

    def _visit_Background(self, node: "shasta.ast_node.BackgroundNode") -> t.Any:
        # we don't do this at all
        raise exc.NotImplementedErrorI()

    def _visit_Defun(self, node: "shasta.ast_node.DefunNode") -> t.Any:
        name = self._expand_arg_list(node.name)

        command = types.MethodType(self._do_function, node.body)

        self._functions[name] = command

        return 0

    # need to figure out how to do splitting
    #def _visit_For(self, node: "shasta.ast_node.ForNode") -> t.Any: ...

    def _visit_While(self, node: "shasta.ast_node.WhileNode") -> t.Any:

        ret = 0

        while True:
            cond_ret = yield from util.do_command(self._visit, node.test)
            if cond_ret != 0:
                break

            ret = yield from util.do_command(self._visit, node.body)
            # TODO check return code?

    def _visit_If(self, node: "shasta.ast_node.IfNode") -> t.Any:

        ret = 0  # default

        cond_ret = yield from util.do_command(self._visit, node.cond)

        if cond_ret == 0:
            ret = yield from util.do_command(self._visit, node.then_b)
        elif node.else_b is not None:
            ret = yield from util.do_command(self._visit, node.else_b)

        return ret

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

    def _expand_E(self, arg: "shasta.ast_node.EArgChar") -> str:
        return chr(arg.char)

    # _expand_T? (that's tilde expansion)

    def _expand_A(self, arg: "shasta.ast_node.AArgChar") -> str:
        # arithmetic node $(( `arg` ))
        str_expr = self._expand_arg_list(arg.arg)
        value_int = module_eval.eval_expr(str_expr, vars.VarsView(self._vars))
        return str(value_int)

    def _v_transform_question(self, k: str, v: str, n: bool, h: bool, a: str) -> str:
        if v != "" or h and not n:
            return v
        # else, error
        raise KeyError(a)
        return ""

    def _v_transform_assign(self, k: str, v: str, n:bool, h: bool, a: str) -> str:
        if v != "" or h and not n:
            return v
        self._vars[k] = a
        return a

    # foo(self, Key, Value, allow_Null, Has_value, Alt_arg)
    _v_transformers: "dict[str, t.Callable[[Shell, str, str, bool, bool, str], str]]" = {
            "Normal": lambda _, k, v, n, h, a : v,
            "Minus": lambda _, k, v, n, h, a : a if (not h or n and v == "") else v,
            "Plus": lambda _, k, v, n, h, a : "" if (not h or n and v == "") else a,
            "Question": _v_transform_question,  # special case
            "Assign": _v_transform_assign,  # special case as well
            "TrimR": lambda _, k, v, n, h, a : util.trim_r(v,a),
            "TrimRMax": lambda _, k, v, n, h, a : util.trim_r(v,a,True),
            "TrimL": lambda _, k, v, n, h, a : util.trim_l(v,a),
            "TrimLMax": lambda _, k, v, n, h, a : util.trim_l(v,a,True),
            "Length": lambda _, k, v, n, h, a : str(len(v)),
    }

    def _expand_V(self, arg: "shasta.ast_node.VArgChar") -> str:
        # variable
        # fmt is from:
        # import shasta.print_lib
        # shasta.print_lib.STRING_OF_VAR_TYPE_DICT

        value: str = ""
        has_value: bool = False
        is_null: bool
        try:
            value = self._vars[arg.var]
            has_value = True
        except KeyError:
            pass

        alt_arg = self._expand_arg_list(arg.arg)

        assert isinstance(arg.fmt, str)
        value = self._v_transformers[arg.fmt](
                self,
                arg.var,
                value,
                arg.null,
                has_value,
                alt_arg,
        )

        return value

    def _expand_Q(self, arg: "shasta.ast_node.QArgChar") -> str:

        return self._expand_arg_list(arg.arg)

    def _expand_B(self, arg: "shasta.ast_node.BArgChar") -> str:
        # sub command thing

        # FIXME what about return code?
        value = str.join("\n", util.do_command(self._visit, arg.node))

        return value

    #
    # _redir_* to get/put input from/to "file"
    #

    def _redir(
            self, node: "shasta.ast_node.RedirectionNode"
    ) -> tuple[int, t.Generator|t.Callable]:
        # should return either an fd (int) and either a generator or a callable
        # tuple[int, t.Generator|t.Callable]

        try:
            builder = getattr(self, f"_redir_{node.NodeName}")
        except AttributeError as ex:
            raise exc.NotImplementedErrorI(
                    f"Unknown redirection type {node.NodeName}"
            ) from ex

        return builder(node)

    def _redir_File(
            self, node: "shasta.ast_node.FileRedirNode"
    ) -> tuple[int, t.Generator|t.Callable]:


        subtype = node.redir_type
        fd_type, fd_arg = node.fd

        # fd_type should always be fixed?

        if fd_type == "var":
            # how do we even handle this?
            raise NotImplementedError

        location = self._expand_arg_list(node.arg)

        fd, redir = -1, None

        if subtype in ("To", "Clobber", "Append"): # >, >|, >>, writers
            append = subtype == "Append"
            # may raise an AttributeError
            writer_function = self._commander.file_writer(location, append)
            redir = writer_function
        elif subtype == "From": # <
            # may raise an Exception (any)
            reader_generator = self._commander.file_reader(location)
            fd = fd_arg
            redir = reader_generator
        else: # <> , <<< (bash)
            raise NotImplementedError

        return fd, redir

    def _redir_Heredoc(
            self, node: "shasta.ast_node.FileRedirNode"
    ) -> tuple[int, t.Generator|t.Callable]:
        fd_type, fd_arg = node.fd

        if fd_type == "var":
            raise NotImplementedError

        fd = fd_arg

        content = self._expand_arg_list(node.arg)

        content_lines = content.splitlines()
        # TODO do we need to "kill_leading" explicitly?

        def generator():
            yield from content_lines

        return fd, generator()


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
