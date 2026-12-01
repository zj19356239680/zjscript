"""ZJ: a small tree-walking interpreter. No Python eval/exec."""
import sys
import json
import operator
from pathlib import Path


class ZJError(Exception):
    pass


class Symbol(str):
    pass


def parse(source):
    tokens = []
    i = 0
    while i < len(source):
        c = source[i]
        if c.isspace():
            i += 1
        elif c == '#':
            end = source.find('\n', i)
            i = len(source) if end < 0 else end
        elif c in '[]':
            tokens.append(c)
            i += 1
        elif c == '"':
            value, size = json.JSONDecoder().raw_decode(source[i:])
            tokens.append(('literal', value))
            i += size
        else:
            end = i
            while end < len(source) and not source[end].isspace() and source[end] not in '[]#':
                end += 1
            word = source[i:end]
            try:
                value = int(word)
            except ValueError:
                value = Symbol(word)
            tokens.append(('literal', value))
            i = end
    position = 0

    def expression():
        nonlocal position
        if position >= len(tokens):
            raise ZJError('unexpected end of source')
        token = tokens[position]
        position += 1
        if token == '[':
            result = []
            while position < len(tokens) and tokens[position] != ']':
                result.append(expression())
            if position == len(tokens):
                raise ZJError('missing ]')
            position += 1
            if not result:
                raise ZJError('empty expression; use [array]')
            return result
        if token == ']':
            raise ZJError('unexpected ]')
        return token[1]

    result = []
    while position < len(tokens):
        result.append(expression())
    return result


class Env(dict):
    def __init__(self, parent=None):
        super().__init__()
        self.parent = parent

    def owner(self, key):
        if key in self:
            return self
        if self.parent is not None:
            return self.parent.owner(key)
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


class Runtime:
    def __init__(self):
        self.env = Env()
        self.env.update({'true': True, 'false': False, 'nil': None})
        self.env.update({'+': operator.add, '-': operator.sub, '*': operator.mul,
                         '/': operator.floordiv, '%': operator.mod,
                         '=': operator.eq, '!=': operator.ne, '<': operator.lt,
                         '>': operator.gt, '<=': operator.le, '>=': operator.ge,
                         'not': operator.not_, 'array': lambda *x: list(x),
                         'len': len, 'get': operator.getitem, 'put': self.put,
                         'push': lambda a, x: a.append(x), 'pop': lambda a: a.pop(),
                         'str': str, 'int': int, 'say': print, 'ask': input,
                         'record': self.record, 'assert': self.check,
                         'read': lambda p: Path(p).read_text(encoding='utf-8'),
                         'write': lambda p, s: Path(p).write_text(s, encoding='utf-8'),
                         'json': lambda x: json.dumps(x, ensure_ascii=False),
                         'unjson': json.loads})

    @staticmethod
    def put(container, key, value):
        container[key] = value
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
        if isinstance(node, Symbol):
            return env.owner(node)[node]
        if not isinstance(node, list):
            return node
        head, *args = node
        if head in ('let', 'set'):
            if len(args) != 2 or not isinstance(args[0], Symbol):
                raise ZJError('binding requires name and value')
            name, expression = args
            target = env if head == 'let' else env.owner(name)
            if head == 'let' and name in env:
                raise ZJError('duplicate binding: ' + name)
            value = self.evaluate(expression, env)
            target[name] = value
            return value
        if head == 'fn':
            if len(args) < 2 or not isinstance(args[0], list):
                raise ZJError('fn requires parameter list and body')
            params = args[0]
            if any(not isinstance(x, Symbol) for x in params) or len(set(params)) != len(params):
                raise ZJError('invalid parameters')
            return Function(params, args[1:], env, self)
        if head == 'if':
            if len(args) != 3:
                raise ZJError('if requires condition and two branches')
            return self.evaluate(args[1] if self.evaluate(args[0], env) else args[2], env)
        if head == 'while':
            if len(args) < 2:
                raise ZJError('while requires condition and body')
            while self.evaluate(args[0], env):
                self.block(args[1:], env)
            return None
        if head == 'do':
            return self.block(args, env)
        if head == 'and':
            return all(self.evaluate(x, env) for x in args)
        if head == 'or':
            return any(self.evaluate(x, env) for x in args)
        function = self.evaluate(head, env)
        if not callable(function):
            raise ZJError('value is not callable')
        return function(*(self.evaluate(x, env) for x in args))

    def run(self, source):
        return self.block(parse(source), self.env)


def main():
    if len(sys.argv) != 2:
        print('usage: python zj.py file.zj', file=sys.stderr)
        return 2
    try:
        Runtime().run(Path(sys.argv[1]).read_text(encoding='utf-8-sig'))
        return 0
    except (ZJError, ValueError, TypeError, KeyError, IndexError, OSError,
            ZeroDivisionError, RecursionError, EOFError) as error:
        print('ZJ error: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
