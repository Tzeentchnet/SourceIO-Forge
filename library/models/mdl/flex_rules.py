from ....logger import SourceLogMan
from .flex_expressions import (Add, Combo, Div, Dominator, FetchController, FetchFlex, LowerEye, Max, Min, Mul, Neg,
                               NWay, Remap, Sub, TwoWay0, TwoWay1, UpperEye, Value)
from .structs.flex import FlexController, FlexOpType, FlexRule

logger = SourceLogMan().get_logger('MDL::FlexRules')

FlexInputs = list[tuple[str, str]]

_BINARY_OPS = {
    FlexOpType.ADD: Add,
    FlexOpType.SUB: Sub,
    FlexOpType.MUL: Mul,
    FlexOpType.DIV: Div,
    FlexOpType.MAX: Max,
    FlexOpType.MIN: Min,
}


def _rebuild_rule(rule: FlexRule, controllers: list[FlexController], flex_names: list[str]):
    """Follow CStudioHdr::RunFlexRules, building an expression instead of a number."""
    stack = []
    inputs: FlexInputs = []

    def fetch(index: int, kind: str):
        controller = controllers[index]
        inputs.append((controller.name, kind))
        return FetchController(controller.name)

    def fetch_normalised(index: int):
        controller = controllers[index]
        return Remap(fetch(index, 'DUE'), controller.min, controller.max)

    for flex_op in rule.flex_ops:
        op, value = flex_op.op, flex_op.value
        if op == FlexOpType.CONST:
            stack.append(Value(round(value, 4)))
        elif op == FlexOpType.FETCH1:
            stack.append(fetch(value, 'fetch1'))
        elif op == FlexOpType.FETCH2:
            inputs.append((flex_names[value], 'fetch2'))
            stack.append(FetchFlex(flex_names[value]))
        elif op in _BINARY_OPS:
            stack.append(_BINARY_OPS[op](stack.pop(), stack.pop()))
        elif op == FlexOpType.NEG:
            stack.append(Neg(stack.pop()))
        elif op == FlexOpType.COMBO:
            stack.append(Combo(*[stack.pop() for _ in range(value)]))
        elif op == FlexOpType.DOMINATE:
            stack.append(Dominator(*[stack.pop() for _ in range(value + 1)]))
        elif op == FlexOpType.TWO_WAY_0:
            stack.append(TwoWay0(fetch(value, '2WAY0')))
        elif op == FlexOpType.TWO_WAY_1:
            stack.append(TwoWay1(fetch(value, '2WAY1')))
        elif op == FlexOpType.NWAY:
            multi_control = fetch(int(stack.pop().value), 'NWAY')
            f_w, f_z, f_y, f_x = (stack.pop() for _ in range(4))
            stack.append(NWay(multi_control, fetch(value, 'NWAY'), f_x, f_y, f_z, f_w))
        elif op in (FlexOpType.DME_UPPER_EYELID, FlexOpType.DME_LOWER_EYELID):
            close_lid = fetch_normalised(int(stack.pop().value))
            stack.pop()  # blink controller, which the engine does not use either
            eyes_index = int(stack.pop().value)
            eyes = fetch_normalised(eyes_index) if eyes_index >= 0 else None
            eyelid = UpperEye if op == FlexOpType.DME_UPPER_EYELID else LowerEye
            stack.append(eyelid(eyes, fetch_normalised(value), close_lid))
        elif op == FlexOpType.OPEN:
            continue
        else:
            raise ValueError(f'Unsupported flex operation {op!r}')

    if len(stack) != 1:
        raise ValueError(f'Expected one value on the stack, got {len(stack)}')
    return stack[0], inputs


def rebuild_flex_rules(rules: list[FlexRule], controllers: list[FlexController],
                       flex_names: list[str]) -> list[tuple[str, tuple]]:
    """Return ``(flex name, (expression, inputs))`` for every rule that can be rebuilt, in evaluation order.

    ``inputs`` lists the ``(name, kind)`` pairs the expression reads; kind ``fetch2`` is a flex, anything else is a
    controller.
    """
    result = []
    for rule in rules:
        try:
            result.append((flex_names[rule.flex_index], _rebuild_rule(rule, controllers, flex_names)))
        except (IndexError, ValueError, AttributeError, TypeError) as ex:
            logger.warn(f'Skipping flex rule for flex #{rule.flex_index}: {ex}')
    return result
