"""Flex rules against a direct port of the engine's evaluator (CStudioHdr::RunFlexRules in Valve's public SDK)."""
import random
from types import SimpleNamespace

import pytest

from SourceIO.library.models.mdl.flex_expressions import Add, Dominator, FetchController, FetchFlex, Mul, Neg, Sub, Value
from SourceIO.library.models.mdl.flex_rules import rebuild_flex_rules
from SourceIO.library.models.mdl.structs.flex import FlexController, FlexOp, FlexOpType as Op, FlexRule
from SourceIO.library.models.mdl.v2531.mdl_file import MdlV2531
from SourceIO.library.models.mdl.v36.mdl_file import MdlV36
from SourceIO.library.models.mdl.v44.mdl_file import MdlV44

# Names are part of each other and of driver functions on purpose.
CONTROLLERS = [FlexController('eyes', name, 0, low, high)
               for name, low, high in (('lid', 0.0, 1.0), ('lid_v', -1.0, 1.0), ('lid v2', 1.0, -1.0),
                                       ('eyes_updown', -45.0, 45.0), ('max', 0.25, 0.75), ('fixed', 1.0, 1.0))]
FLEXES = ['lid', 'lid_v', 'min']


def clamp(value, low=0.0, high=1.0):
    return max(low, min(high, value))


def remap(value, a, b, c, d):
    if a == b:
        return d if value >= b else c
    return c + (d - c) * clamp((value - a) / (b - a))


def engine(ops, controllers, flexes):
    stack = []

    def ranged(index, low=0.0, high=1.0):
        controller = CONTROLLERS[int(index)]
        return remap(controllers[controller.name], controller.min, controller.max, low, high)

    for op, value in ops:
        if op == Op.CONST:
            stack.append(value)
        elif op == Op.FETCH1:
            stack.append(controllers[CONTROLLERS[value].name])
        elif op == Op.FETCH2:
            stack.append(flexes[FLEXES[value]])
        elif op in (Op.ADD, Op.SUB, Op.MUL, Op.DIV, Op.MAX, Op.MIN):
            b, a = stack.pop(), stack.pop()
            stack.append({Op.ADD: lambda: a + b, Op.SUB: lambda: a - b, Op.MUL: lambda: a * b,
                          Op.DIV: lambda: a / b if b > 0.0001 else 0, Op.MAX: lambda: max(a, b),
                          Op.MIN: lambda: min(a, b)}[op]())
        elif op == Op.NEG:
            stack.append(-stack.pop())
        elif op in (Op.COMBO, Op.DOMINATE):
            product = 1.0
            for _ in range(value):
                product *= stack.pop()
            stack.append(product if op == Op.COMBO else stack.pop() * (1 - product))
        elif op == Op.TWO_WAY_0:
            stack.append(remap(controllers[CONTROLLERS[value].name], -1, 0, 1, 0))
        elif op == Op.TWO_WAY_1:
            stack.append(remap(controllers[CONTROLLERS[value].name], 0, 1, 0, 1))
        elif op == Op.NWAY:
            multi = controllers[CONTROLLERS[int(stack.pop())].name]
            w, z, y, x = (stack.pop() for _ in range(4))
            if multi <= x or multi >= w:
                multi = 0.0
            elif multi < y:
                multi = remap(multi, x, y, 0, 1)
            elif multi > z:
                multi = remap(multi, z, w, 1, 0)
            else:
                multi = 1.0
            stack.append(multi * controllers[CONTROLLERS[value].name])
        else:
            close_lid = ranged(stack.pop())
            stack.pop()
            eyes = stack.pop()
            eyes = ranged(eyes, -1, 1) if eyes >= 0 else 0.0
            close_lid_v = ranged(value)
            if op == Op.DME_LOWER_EYELID:
                stack.append((1 - max(eyes, 0)) * (1 - close_lid_v) * close_lid)
            else:
                stack.append((1 + min(eyes, 0)) * close_lid_v * close_lid)
    result, = stack
    return result


def random_ops(rng, depth):
    """A valid program that leaves one value on the stack."""
    index = rng.randrange(len(CONTROLLERS))
    if depth == 0 or rng.random() < 0.15:
        return rng.choice([[(Op.CONST, rng.choice([-1.5, -0.25, 0.0, 0.5, 2.0]))], [(Op.FETCH1, index)],
                           [(Op.FETCH2, rng.randrange(len(FLEXES)))], [(Op.TWO_WAY_0, index)], [(Op.TWO_WAY_1, index)]])
    kind = rng.randrange(6)
    if kind == 0:
        return random_ops(rng, depth - 1) + [(Op.NEG, 0)]
    if kind == 1:
        count = rng.randint(1, 3)
        return [op for _ in range(count) for op in random_ops(rng, depth - 1)] + [(Op.COMBO, count)]
    if kind == 2:
        count = rng.randint(1, 3)
        return [op for _ in range(count + 1) for op in random_ops(rng, depth - 1)] + [(Op.DOMINATE, count)]
    if kind == 3:
        ramp = rng.choice([(-11, -10, 0, 0.5), (0, 0.5, 0.5, 1), (0, 0.25, 0.5, 1), (0.5, 1, 10, 11), (0.2, 0.2, 0.6, 0.6)])
        return [(Op.CONST, value) for value in (*ramp, float(rng.randrange(len(CONTROLLERS))))] + [(Op.NWAY, index)]
    if kind == 4:
        eyes = rng.choice([-1, 3])
        return [(Op.CONST, float(value)) for value in (eyes, -1, rng.randrange(len(CONTROLLERS)))] + [
            (rng.choice([Op.DME_UPPER_EYELID, Op.DME_LOWER_EYELID]), index)]
    operator = rng.choice([Op.ADD, Op.SUB, Op.MUL, Op.DIV, Op.MAX, Op.MIN])
    return random_ops(rng, depth - 1) + random_ops(rng, depth - 1) + [(operator, 0)]


def rebuild(ops, flex_index=0):
    return rebuild_flex_rules([FlexRule(flex_index, [FlexOp(*op) for op in ops])], CONTROLLERS, FLEXES)


def evaluate(expression, inputs, controllers, flexes):
    names, values = {}, {'clamp': clamp, 'min': min, 'max': max}
    for name, kind in inputs:
        source = ('flex' if kind == 'fetch2' else 'controller', name)
        names[source] = f'V{len(names)}' if source not in names else names[source]
        values[names[source]] = (flexes if kind == 'fetch2' else controllers)[name]
    return eval(expression.as_simple(names), {'__builtins__': {}}, values)


def test_expressions_match_the_engine():
    rng = random.Random(1)
    for _ in range(3000):
        ops = random_ops(rng, 3)
        controllers = {c.name: rng.choice([c.min, c.max, rng.uniform(-1, 1), 0.2]) for c in CONTROLLERS}
        flexes = {name: rng.uniform(-1, 2) for name in FLEXES}
        (name, (expression, inputs)), = rebuild(ops)
        assert name == 'lid'
        assert evaluate(expression, inputs, controllers, flexes) == pytest.approx(
            engine(ops, controllers, flexes), abs=1e-6), (ops, expression)


@pytest.mark.parametrize('expression, expected', [
    # Expr(left, right): left was on top of the stack, so it is the second operand.
    (Sub(Add(Value(2), Value(1)), Value(10)), '10-(1+2)'),
    (Sub(Sub(Value(2), Value(5)), Value(10)), '10-(5-2)'),
    (Neg(Add(Value(1), Value(2))), '-(2+1)'),
    (Mul(Value(-0.5), Neg(Value(3))), '(-3)*(-0.5)'),
    (Dominator(Value(0.5), Value(0.5), Value(1)), '1*(1-0.5*0.5)'),
])
def test_rendering_keeps_the_grouping(expression, expected):
    assert expression.as_simple() == expected


def test_a_controller_and_a_flex_with_the_same_name_stay_apart():
    expression = Add(FetchFlex('lid'), FetchController('lid'))
    assert expression.as_simple({('flex', 'lid'): 'F', ('controller', 'lid'): 'C'}) == 'C+F'
    assert FetchFlex('lid') != FetchController('lid')


def test_a_rule_that_cannot_be_rebuilt_is_skipped():
    rules = [FlexRule(0, [FlexOp(Op.ADD, 0)]), FlexRule(1, [FlexOp(Op.FETCH1, 99)]), FlexRule(9, [FlexOp(Op.CONST, 1.0)]),
             FlexRule(2, [FlexOp(Op.CONST, 1.0)]), FlexRule(2, [FlexOp(Op.EXP, 0)])]
    assert [name for name, _ in rebuild_flex_rules(rules, CONTROLLERS, FLEXES)] == ['min']


@pytest.mark.parametrize('mdl_class', [MdlV36, MdlV2531, MdlV44])
def test_every_version_uses_the_same_rules(mdl_class):
    mdl = SimpleNamespace(flex_rules=[FlexRule(1, [FlexOp(Op.CONST, 3.0), FlexOp(Op.CONST, 1.0), FlexOp(Op.SUB, 0)])],
                          flex_controllers=CONTROLLERS, flex_names=FLEXES)
    (name, (expression, inputs)), = mdl_class.rebuild_flex_rules(mdl)
    assert (name, expression.as_simple(), inputs) == ('lid_v', '3-1', [])
