from __future__ import annotations
from typing import Any, Optional
from procurement_form.enums import ConditionOperator, NUMERIC_OPERATORS, LogicalOperator
from procurement_form.models import Form


class Condition:
    def __init__(
        self,
        condition_id: str,
        question_id: str,
        operator: ConditionOperator,
        value: Any,
        form: Optional[Form] = None,
    ):
        self.condition_id: str = condition_id
        self.question_id: str = question_id
        self.operator: ConditionOperator = operator
        self.value: Any = value
        self.form: Optional[Form] = form

    def evaluate(self, form: Optional[Form] = None) -> bool:
        target_form = form or self.form
        if target_form is None:
            return False

        question = target_form.get_question(self.question_id)
        if not question:
            return False

        answer = target_form.get_answer(self.question_id)
        if answer is None:
            return False
        if self.operator in NUMERIC_OPERATORS and not isinstance(answer.value, (int, float)):
            return False

        match self.operator:
            case ConditionOperator.EQUAL:
                return answer.value == self.value
            case ConditionOperator.NOT_EQUAL:
                return answer.value != self.value
            case ConditionOperator.LT:
                return answer.value < self.value
            case ConditionOperator.LTE:
                return answer.value <= self.value
            case ConditionOperator.GT:
                return answer.value > self.value
            case ConditionOperator.GTE:
                return answer.value >= self.value
            case _:
                return False

        return False

    def __repr__(self) -> str:
        return f"<Condition id={self.condition_id!r} q_id={self.question_id!r} {self.operator.value} {self.value!r}>"

class LogicalCondition:
    def __init__(self, id: str, c1: Condition | LogicalCondition, c2: Condition | LogicalCondition, op: LogicalOperator):
        self.id = id
        self.c1 = c1
        self.c2 = c2
        self.op = op

    def evaluate(self) -> bool:
        match self.op:
            case LogicalOperator.AND:
                return self.c1.evaluate() and self.c2.evaluate()
            case LogicalOperator.OR:
                return self.c1.evaluate() or self.c2.evaluate()
            case _:
                return False
