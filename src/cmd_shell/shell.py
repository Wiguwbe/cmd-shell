import asyncio
import inspect
import sys
import traceback
import types
import typing as t

import shasta.ast_node

from cmd_shell import (
    eval as module_eval,
    exc,
    parser,
    pipe as i_pipe,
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
            self._last_return = self._run_command(node)

        return self._last_return

    def _run_command(self, node: "shasta.ast_node.Command"):

        # prepare pipes
        # TODO may also want a stdin
        stdout_w = i_pipe.StdoutWriter()

        pipes = {
            # 0: no stdin
            1: stdout_w,
            # 2: no stderr
        }

        command_awaitable = self._visit(node, pipes)

        async def inner_command(awaitable):
            try:
                return await awaitable
            finally:
                stdout_w.close()
        command_awaitable = inner_command(command_awaitable)

        async def returner() -> int:
            result = await command_awaitable
            if result is None:
                result = 0
            if isinstance(result, BaseException):
                raise result
            return result

        loop = asyncio.get_event_loop()
        result = loop.run_until_complete(
            self._run_single(returner(), self._exit_on_error[-1])
        )

        return result

    async def _run_single(self, runner: t.Awaitable, exit_on_error: bool = False) -> int:
        try:
            result = await runner
        except exc.NotImplementedErrorI as e:
            raise e
        except BaseException as e:
            if exit_on_error:
                raise exc.CommandError() from e
            print(traceback.format_exc(), file=sys.stderr)
            return 1
        if result is None:
            result = 0
        if result != 0 and exit_on_error:
            raise exc.CommandError()
        return result

    async def _do_function(self, body: "shasta.ast_node.Command", *args: str, pipes) -> t.Any:
        # FIXME make it async?
        pos_args = {
            str(i): arg
            for i, arg in enumerate(args)
        }

        self._vars.push(pos_args)

        command_future = self._visit(body, pipes)

        try:
            return await command_future
        finally:
            self._vars.pop()

    #
    # _visit_* to traverse the Node Tree
    #

    def _visit(self, node: "shasta.ast_node.Command", pipes) -> t.Awaitable:

        try:
            visitor = getattr(self, f"_visit_{node.NodeName}")
        except AttributeError as ex:
            raise exc.NotImplementedErrorI(f"Unknown node type {node.NodeName}") from ex

        return visitor(node, dict(pipes)) # copy the dict

    def _visit_Pipe(self, node: "shasta.ast_node.PipeNode", pipes) -> t.Awaitable:
        # TODO check `is_background` (or ignore? error?)

        # TODO check errors in between

        r = pipes.get(0, None)
        w = pipes.get(1, None)

        futures = []

        intra_pipes = [r]
        for _ in range(len(node.items)-1):
            pw,pr = i_pipe.Pipe().pair()
            intra_pipes.extend([pw,pr])
        intra_pipes.append(w)

        intra_pipes_gen = iter(intra_pipes)
        for command in node.items:
            cmd_pipes = dict(pipes)
            cmd_pipes[0] = next(intra_pipes_gen)
            cmd_pipes[1] = next(intra_pipes_gen)

            cmd_future = self._visit(command, cmd_pipes)
            futures.append(cmd_future)

        gatherer = asyncio.gather(*futures)

        async def _gatherer() -> t.Any:
            results = await gatherer
            return results[-1]

        return _gatherer()

    def _visit_Command(self, node: "shasta.ast_node.CommandNode", pipes) -> t.Awaitable:

        # check assignments
        command_vars = {}
        for a_node in node.assignments:
            assert isinstance(a_node, shasta.ast_node.AssignNode)
            value = self._expand_arg_list(a_node.val)
            command_vars[a_node.var] = value

        # check redir_list (modify `pipes`)
        # make a local copy
        pipes = dict(pipes)
        for redir_node in node.redir_list:
            fd, rw = self._redir(redir_node)

            pipes[fd] = rw

        # FIXME may be an expansion error
        try:
            argv = [
                self._expand_arg_list(arg)
                for arg in node.arguments
            ]
        except exc.ExpansionError as err:
            msg = err.args[0]
            async def nil_error():
                await pipes[1].send(msg)
                return 1
            return nil_error()

        if len(argv) == 0:
            # assignment only
            self._vars.set_all(command_vars)
            async def nil(): ...
            return nil()
        # else, set for context only
        # FIXME for async, how the hell to vars push/pop work?
        #self._vars.push(command_vars)

        command_name = argv[0]

        try:
            command = self._functions[command_name]
        except KeyError:
            try:
                command = getattr(self._commander, f"do_{command_name}")
            except AttributeError:
                command = self._commander.default

        # TODO for "backwards" compatibility, if the result if a generator,
        # we could wrap it in an async function;
        # as well, if it's just a return value, wrap it as well
        if not inspect.iscoroutinefunction(command):
            # TODO it may return an awaitable?
            raise RuntimeError("Function is not async/coroutine")

        kwds = {}

        signature = inspect.signature(command)
        if 'pipes' in signature.parameters:
            kwds["pipes"] = pipes

        #self._vars.pop()

        return command(*argv, **kwds)

    # probably wont implement
    #def _visit_Subshell(self, node: "shasta.ast_node.SubshellNode") -> t.Any: ...

    def _visit_And(self, node: "shasta.ast_node.AndNode", pipes) -> t.Awaitable:
        async def inner():
            ret = await self._run_single(
                    self._visit(node.left_operand, pipes), self._exit_on_error[-1]
            )
            if ret == 0:
                ret = await self._run_single(
                        self._visit(node.right_operand, pipes),
                        self._exit_on_error[-1],
                )
            return ret
        return inner()

    def _visit_Or(self, node: "shasta.ast_node.OrNode", pipes) -> t.Awaitable:
        async def inner():
            ret = await self._run_single(self._visit(node.left_operand, pipes))
            if ret != 0:
                ret = await self._run_single(
                    self._visit(node.right_operand, pipes)
                )
            return ret

        return inner()

    def _visit_Semi(self, node: "shasta.ast_node.SemiNode", pipes) -> t.Awaitable:

        # TODO what is the `semicolon`? Probably just to group commands

        # how the fuck do we do for semicolon?

        left_future = self._visit(node.left_operand, pipes)
        right_future = self._visit(node.right_operand, pipes)

        async def inner():
            unused_ret = await self._run_single(
                    left_future,
                    self._exit_on_error[-1],)
            return await self._run_single(
                    right_future,
                    self._exit_on_error[-1],
            )

        return inner()

    def _visit_Not(self, node: "shasta.ast_node.NotNode", pipes) -> t.Awaitable:
        future = self._visit(node.body, pipes)
        async def inner():
            ret = await self._run_single(future)
            if ret == 0:
                return 1
            return 0

        return inner()

    def _visit_Redir(self, node: "shasta.ast_node.RedirNode", pipes) -> t.Awaitable:
        pipes = dict(pipes)

        for redir_node in node.redir_list:
            fd, rw = self._redir(redir_node)
            pipes[fd] = rw

        return self._visit(node.node, pipes)


    def _visit_Background(self, node: "shasta.ast_node.BackgroundNode") -> t.Any:
        # we don't do this at all
        raise exc.NotImplementedErrorI()

    def _visit_Defun(self, node: "shasta.ast_node.DefunNode", pipes) -> t.Awaitable:
        name = self._expand_arg_list(node.name)

        command = types.MethodType(self._do_function, node.body)

        self._functions[name] = command

        async def nil(): ...
        return nil()

    # need to figure out how to do splitting
    #def _visit_For(self, node: "shasta.ast_node.ForNode") -> t.Any: ...

    def _visit_While(self, node: "shasta.ast_node.WhileNode", pipes) -> t.Awaitable:

        ret = 0

        # how do I do the pipes here?

        async def inner():
            ret = 0
            while True:
                cond_ret = await self._run_single(self._visit(node.test, pipes))

                if cond_ret != 0:
                    break

                ret = await self._run_single(
                        self._visit(node.body, pipes), self._exit_on_error[-1]
                )
            return ret

        return inner()

    def _visit_If(self, node: "shasta.ast_node.IfNode", pipes) -> t.Awaitable:

        ret = 0  # default

        async def inner():
            cond_ret = await self._run_single(self._visit(node.cond, pipes))

            if cond_ret == 0:
                return await self._run_single(
                        self._visit(node.then_b, pipes),
                        self._exit_on_error[-1],
                )
            elif node.else_b is not None:
                return await self._run_single(
                        self._visit(node.else_b, pipes),
                        self._exit_on_error[-1]
                )
            return 0

        return inner()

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
        raise exc.ExpansionError(a)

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

        w,r = i_pipe.Pipe().pair()
        async def pipe_reader():
            output = [
                str(item)
                async for item in r
            ]
            r.close()
            return str.join("\n", output)

        command_future = self._visit(arg.node, {1: w})
        async def command_wrapper():
            try:
                return await command_future
            finally:
                w.close()
        command_future_wrapper = command_wrapper()
        reader_future = pipe_reader()
        gatherer = asyncio.gather(command_future_wrapper, reader_future)

        loop = asyncio.get_event_loop()
        command_result, command_output = loop.run_until_complete(gatherer)

        return command_output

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
    ) -> tuple[int, i_pipe.IReader|i_pipe.IWriter]:


        subtype = node.redir_type
        fd_type, fd_arg = node.fd

        # fd_type should always be fixed?

        if fd_type == "var":
            # how do we even handle this?
            raise NotImplementedError

        location = self._expand_arg_list(node.arg)

        fd, redir = fd_arg, None

        if subtype in ("To", "Clobber", "Append"): # >, >|, >>, writers
            append = subtype == "Append"
            # may raise an AttributeError
            writer_function = self._commander.file_writer(location, append)
            redir = writer_function
        elif subtype == "From": # <
            # may raise an Exception (any)
            reader_generator = self._commander.file_reader(location)
            redir = reader_generator
        else: # <> , <<< (bash)
            raise NotImplementedError

        return fd, redir

    def _redir_Heredoc(
            self, node: "shasta.ast_node.FileRedirNode"
    ) -> tuple[int, i_pipe.IReader]:
        fd_type, fd_arg = node.fd

        if fd_type == "var":
            raise NotImplementedError

        fd = fd_arg

        content = self._expand_arg_list(node.arg)

        content_lines = content.splitlines()
        # TODO do we need to "kill_leading" explicitly?

        return fd, i_pipe.LinesReader(content_lines)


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
