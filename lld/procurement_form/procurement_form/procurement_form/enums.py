from enum import Enum


class QuestionFormat(str, Enum):
    SHORT_ANSWER = "short_answer"
    PARAGRAPH = "paragraph"
    SINGLE_SELECT = "single_select"


class ConditionOperator(str, Enum):
    EQUAL = "=="
    NOT_EQUAL = "!="
    LT = "<"
    LTE = "<="
    GT = ">"
    GTE = ">="

NUMERIC_OPERATORS = {ConditionOperator.LT, ConditionOperator.LTE, ConditionOperator.GT, ConditionOperator.GTE}

class LogicalOperator(str, Enum):
    AND = "AND"
    OR = "OR"
