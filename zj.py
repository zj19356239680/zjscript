"""ZJ: a tree-walking interpreter; never evaluates user code as Python."""
import sys
import json
import operator
import re
from dataclasses import dataclass
from pathlib import Path

INTEGER = re.compile(r'[+-]?[0-9]+(?:_[0-9]+)*\Z')
SPECIAL = frozenset(('let', 'set', 'fn', 'if', 'while', 'do', 'and', 'or'))


class ZJError(Exception):
    def __init__(self, message, location=None):
        super().__init__(message)
        self.location = location


class Symbol(str):
    pass


@dataclass
class Node:
    value: object
    location: tuple


def parse(source, filename='<source>'):
    i, line, column = 0, 1, 1

    def advance(end):
        nonlocal i, line, column
        part = source[i:end]
        if '\n' in part:
            line += part.count('\n')
            column = len(part.rsplit('\n', 1)[1]) + 1
        else:
            column += len(part)
        i = end

    def space():
        while i < len(source):
            if source[i].isspace():
                advance(i + 1)
            elif source[i] == '#':
                end = source.find('\n', i)
                advance(len(source) if end < 0 else end)
            else:
                break

    def expression(parameters=False):
        space()
        location = (filename, line, column)
        if i == len(source):
            raise ZJError('unexpected end of source', location)
        char = source[i]
        if char == '[':
            advance(i + 1)
            items = []
            space()
            while i < len(source) and source[i] != ']':
                is_params = (len(items) == 1 and isinstance(items[0].value, Symbol)
                             and items[0].value == 'fn')
                items.append(expression(is_params))
                space()
            if i == len(source):
                raise ZJError('missing ]', location)
            advance(i + 1)
            if not items and not parameters:
                raise ZJError('empty expression; use [array]', location)
            return Node(items, location)
        if char == ']':
            raise ZJError('unexpected ]', location)
        if char == '"':
            try:
                value, size = json.JSONDecoder().raw_decode(source[i:])
            except json.JSONDecodeError as error:
                prefix = source[i:i + error.pos]
                err_line = line + prefix.count('\n')
                err_column = (len(prefix.rsplit('\n', 1)[1]) + 1
                              if '\n' in prefix else column + error.pos)
                raise ZJError('invalid string: ' + error.msg,
                              (filename, err_line, err_column)) from None
            advance(i + size)
            return Node(value, location)
        end = i
        while end < len(source) and not source[end].isspace() and source[end] not in '[]#"':
            end += 1
        word = source[i:end]
        advance(end)
        if INTEGER.fullmatch(word):
            try:
                value = int(word.replace('_', ''), 10)
            except ValueError as error:
                raise ZJError('integer limit: ' + str(error), location) from None
        elif word[0].isdecimal() or (word[0] in '+-' and len(word) > 1 and word[1].isdecimal()):
            raise ZJError('invalid integer literal: ' + word, location)
        else:
            value = Symbol(word)
        return Node(value, location)

    result = []
    space()
    while i < len(source):
        result.append(expression())
        space()
    return result


class Env(dict):
    def __init__(self, parent=None):
        super().__init__()
        self.parent = parent

    def owner(self, key):
        current = self
        while current is not None:
            if key in current:
                return current
            current = current.parent
        raise ZJError('undefined name: ' + str(key))


class Function:
    def __init__(self, params, body, env, runtime):
        self.params, self.body, self.env, self.runtime = params, body, env, runtime

    def __call__(self, *args):
        if len(args) != len(self.params):
            raise ZJError('wrong function argument count')
        local = Env(self.env)
        local.update(zip(self.params, args))
        return self.runtime.block(self.body, local)


class Builtin:
    def __init__(self, name, function, arity):
        self.name, self.function, self.arity = name, function, arity

    def __call__(self, *args):
        if self.arity is not None and len(args) != self.arity:
            raise ZJError(f'{self.name} requires {self.arity} arguments; got {len(args)}')
        # Only host operations exposed to user values translate these failures.
        # Unexpected interpreter errors (e.g. AttributeError) remain visible.
        try:
            return self.function(*args)
        except (ValueError, TypeError, KeyError, IndexError, OSError,
                ZeroDivisionError, OverflowError, EOFError) as error:
            raise ZJError(f'{self.name}: {type(error).__name__}: {error}') from None


def require(value, types, description):
    if not isinstance(value, types):
        raise ZJError('expected ' + description)
    return value


class Runtime:
    def __init__(self):
        self.env = Env()
        self.env.update({'true': True, 'false': False, 'nil': None})
        binary = {'+': operator.add, '-': operator.sub, '*': operator.mul,
                  '/': operator.floordiv, '%': operator.mod,
                  '=': operator.eq, '!=': operator.ne, '<': operator.lt,
                  '>': operator.gt, '<=': operator.le, '>=': operator.ge}
        definitions = {name: (fn, 2) for name, fn in binary.items()}
        definitions.update({
            'not': (operator.not_, 1), 'array': (lambda *x: list(x), None),
            'len': (lambda x: len(require(x, (str, list, dict), 'string, array or record')), 1),
            'get': (self.get, 2), 'put': (self.put, 3),
            'push': (lambda a, x: require(a, list, 'array').append(x), 2),
            'pop': (lambda a: require(a, list, 'array').pop(), 1),
            'str': (str, 1), 'int': (int, 1), 'say': (print, None),
            'ask': (lambda p: input(require(p, str, 'string prompt')), 1),
            'record': (self.record, None), 'assert': (self.check, 1),
            'read': (lambda p: Path(require(p, str, 'string path')).read_text(encoding='utf-8'), 1),
            'write': (lambda p, s: Path(require(p, str, 'string path')).write_text(
                require(s, str, 'string content'), encoding='utf-8'), 2),
            'json': (lambda x: json.dumps(x, ensure_ascii=False), 1),
            'unjson': (lambda x: json.loads(require(x, str, 'JSON string')), 1)})
        self.env.update({name: Builtin(name, fn, arity)
                         for name, (fn, arity) in definitions.items()})

    @staticmethod
    def get(container, key):
        return require(container, (str, list, dict), 'string, array or record')[key]

    @staticmethod
    def put(container, key, value):
        require(container, (list, dict), 'array or record')[key] = value
        return value

    @staticmethod
    def record(*items):
        if len(items) % 2:
            raise ZJError('record requires key/value pairs')
        return dict(zip(items[::2], items[1::2]))

    @staticmethod
    def check(value):
        if not value:
            raise ZJError('assertion failed')
        return True

    def block(self, expressions, env):
        value = None
        for expression in expressions:
            value = self.evaluate(expression, env)
        return value

    def evaluate(self, node, env):
        try:
            return self._evaluate(node, env)
        except ZJError as error:
            if error.location is None:
                error.location = node.location
            raise
        except RecursionError:
            raise ZJError('recursion limit exceeded', node.location) from None

    def _evaluate(self, node, env):
        value = node.value
        if isinstance(value, Symbol):
            return env.owner(value)[value]
        if not isinstance(value, list):
            return value
        if not value:
            raise ZJError('empty expression; use [array]')
        head, *args = value
        keyword = head.value if isinstance(head.value, Symbol) else None
        if keyword in ('let', 'set'):
            if len(args) != 2 or not isinstance(args[0].value, Symbol):
                raise ZJError('binding requires name and value')
            name, expression = args[0].value, args[1]
            if name in SPECIAL:
                raise ZJError('reserved binding: ' + name)
            target = env if keyword == 'let' else env.owner(name)
            if keyword == 'let' and name in env:
                raise ZJError('duplicate binding: ' + name)
            result = self.evaluate(expression, env)
            target[name] = result
            return result
        if keyword == 'fn':
            if len(args) < 2 or not isinstance(args[0].value, list):
                raise ZJError('fn requires parameter list and body')
            params = [x.value for x in args[0].value]
            if any(not isinstance(x, Symbol) or x in SPECIAL for x in params):
                raise ZJError('invalid parameters')
            if len(set(params)) != len(params):
                raise ZJError('invalid parameters: duplicate name')
            return Function(params, args[1:], env, self)
        if keyword == 'if':
            if len(args) != 3:
                raise ZJError('if requires condition and two branches')
            return self.evaluate(args[1] if self.evaluate(args[0], env) else args[2], env)
        if keyword == 'while':
            if len(args) < 2:
                raise ZJError('while requires condition and body')
            while self.evaluate(args[0], env):
                self.block(args[1:], env)
            return None
        if keyword == 'do':
            return self.block(args, env)
        if keyword == 'and':
            return all(self.evaluate(x, env) for x in args)
        if keyword == 'or':
            return any(self.evaluate(x, env) for x in args)
        function = self.evaluate(head, env)
        if not isinstance(function, (Function, Builtin)):
            raise ZJError('value is not callable')
        return function(*(self.evaluate(x, env) for x in args))

    def run(self, source, filename='<source>'):
        try:
            expressions = parse(source, filename)
        except RecursionError:
            raise ZJError('parser nesting limit exceeded', (filename, 1, 1)) from None
        return self.block(expressions, self.env)


def main():
    # Keep CLI pipes deterministic on Windows, including Unicode source paths.
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    sys.stdin.reconfigure(encoding='utf-8')
    if len(sys.argv) != 2:
        print('usage: python zj.py file.zj', file=sys.stderr)
        return 2
    filename = sys.argv[1]
    try:
        try:
            source = Path(filename).read_text(encoding='utf-8-sig')
        except (OSError, UnicodeError, ValueError) as error:
            raise ZJError('source read: ' + str(error), (filename, 1, 1)) from None
        Runtime().run(source, filename)
        return 0
    except ZJError as error:
        file, line, column = error.location or (filename, 1, 1)
        print(f'ZJ error: {file}:{line}:{column}: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
