"""Flex rule expression tree.

``as_simple`` renders a node as a Blender driver expression. ``names`` maps ``('controller', name)`` and
``('flex', name)`` to driver variable names; without it the source names are used, which is only for display.
"""


class Value:
    # Binding strength of the rendered text: 1 for sums and signs, 2 for products, 3 for atoms and calls.
    precedence = 3

    def __hash__(self):
        return hash(self.value)

    def __eq__(self, o: object) -> bool:
        return isinstance(o, self.__class__) and self.value == o.value

    def __init__(self, value):
        self.value = value

    def __repr__(self):
        return f'{self.value:.6g}'

    def as_simple(self, names=None) -> str:
        return f'{self.value:.6g}'


class Function:
    precedence = 3

    def __hash__(self) -> int:
        return hash((self.__class__, *self.values))

    def __eq__(self, o: object) -> bool:
        return isinstance(o, self.__class__) and self.values == o.values

    def __init__(self, *values):
        self.values: list = list(values)

    def __repr__(self):
        return f'{self.__class__.__name__}({", ".join(map(str, self.values))})'

    def as_simple(self, names=None) -> str:
        raise NotImplementedError


class Expr:
    """Binary operation. ``left`` is the top of the stack, so it is the second operand of the operation."""
    precedence = 1

    def __hash__(self) -> int:
        return hash((self.__class__, self.left, self.right))

    def __eq__(self, o: object) -> bool:
        return isinstance(o, self.__class__) and self.left == o.left and self.right == o.right

    def __init__(self, lhs, rhs):
        self.left = lhs
        self.right = rhs

    def __repr__(self):
        return self.as_simple()

    def as_simple(self, names=None) -> str:
        raise NotImplementedError


def _render(value, names, precedence=0) -> str:
    """Render an operand, parenthesised when it binds weaker than its context needs."""
    text = value.as_simple(names)
    own = 1 if text.startswith('-') else value.precedence
    return f'({text})' if own < precedence else text


class Neg(Value):
    precedence = 1

    def __repr__(self):
        return self.as_simple()

    def as_simple(self, names=None):
        return f'-{_render(self.value, names, 2)}'


class _Fetch(Value):
    kind = None

    def __repr__(self):
        return self.value.replace(" ", "_")

    def as_simple(self, names=None):
        return repr(self) if names is None else names[self.kind, self.value]


class FetchController(_Fetch):
    kind = 'controller'


class FetchFlex(_Fetch):
    kind = 'flex'


class Add(Expr):
    def as_simple(self, names=None):
        return f'{_render(self.right, names, 1)}+{_render(self.left, names, 2)}'


class Sub(Expr):
    def as_simple(self, names=None):
        return f'{_render(self.right, names, 1)}-{_render(self.left, names, 2)}'


class Mul(Expr):
    precedence = 2

    def as_simple(self, names=None):
        return f'{_render(self.right, names, 2)}*{_render(self.left, names, 2)}'


class Div(Expr):
    precedence = 3  # always rendered in parentheses

    def as_simple(self, names=None):
        divisor = _render(self.left, names, 3)
        # The engine returns 0 for a divisor that is not clearly positive.
        return f'({_render(self.right, names, 2)}/{divisor} if {divisor}>0.0001 else 0)'


class Remap(Function):
    """RemapValClamped(value, minimum, maximum, 0, 1)."""

    def __init__(self, value, minimum: float, maximum: float):
        super().__init__(value, minimum, maximum)

    def as_simple(self, names=None):
        value, minimum, maximum = self.values
        text = _render(value, names, 1)
        if minimum == maximum:
            return f'(1 if {text}>={maximum:.6g} else 0)'
        if minimum:
            text = f'({text}{-minimum:+.6g})'
        if maximum - minimum != 1:
            text = f'{text}/{Value(maximum - minimum).as_simple()}'
        return f'clamp({text})'


class TwoWay0(Function):
    def as_simple(self, names=None):
        return f'clamp({_render(self.values[0], names, 2)}*-1)'


class TwoWay1(Function):
    def as_simple(self, names=None):
        return f'clamp({_render(self.values[0], names)})'


class LowerEye(Function):
    """Lower eyelid from normalised (0..1) eyes up/down (or None), close lid V and close lid."""
    precedence = 2

    def as_simple(self, names=None):
        eyes, close_lid_v, close_lid = self.values
        # (1 - max(eyes, 0)) with eyes remapped from 0..1 to -1..1
        look = '' if eyes is None else f'min(2-2*{_render(eyes, names, 2)},1)*'
        return f'{look}(1-{_render(close_lid_v, names, 2)})*{_render(close_lid, names, 2)}'


class UpperEye(Function):
    """Upper eyelid from normalised (0..1) eyes up/down (or None), close lid V and close lid."""
    precedence = 2

    def as_simple(self, names=None):
        eyes, close_lid_v, close_lid = self.values
        # (1 + min(eyes, 0)) with eyes remapped from 0..1 to -1..1
        look = '' if eyes is None else f'min(2*{_render(eyes, names, 2)},1)*'
        return f'{look}{_render(close_lid_v, names, 2)}*{_render(close_lid, names, 2)}'


class NWay(Function):
    """One step of a multi-control: ramps up from x to y, holds to z and ramps down to w, times flex_cnt."""
    precedence = 2

    def as_simple(self, names=None):
        multi_cnt, flex_cnt, f_x, f_y, f_z, f_w = self.values
        multi = _render(multi_cnt, names, 2)
        x, y, z, w = (_render(value, names, 2) for value in (f_x, f_y, f_z, f_w))
        up = f'(1 if {multi}>{x} else 0)' if f_x == f_y else f'({multi}-{x})/({y}-{x})'
        down = f'(1 if {multi}<{w} else 0)' if f_z == f_w else f'({w}-{multi})/({w}-{z})'
        return f'max(min({up},{down},1),0)*{_render(flex_cnt, names, 2)}'


class Max(Function):
    def as_simple(self, names=None):
        return f'max({",".join(_render(value, names) for value in self.values)})'


class Min(Function):
    def as_simple(self, names=None):
        return f'min({",".join(_render(value, names) for value in self.values)})'


class Combo(Function):
    precedence = 2

    def as_simple(self, names=None):
        return '*'.join(_render(value, names, 2) for value in self.values)


class Dominator(Function):
    """The last value, suppressed by the product of the others."""
    precedence = 2

    def as_simple(self, names=None):
        *dominators, value = self.values
        product = '*'.join(_render(dominator, names, 2) for dominator in dominators)
        return f'{_render(value, names, 2)}*(1-{product})'
