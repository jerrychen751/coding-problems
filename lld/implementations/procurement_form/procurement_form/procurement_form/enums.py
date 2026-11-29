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

# Extend system to support <, >, <=, >= operators


"""
Extend the procurement form system to support more complex logical conditions. Right now the form supports single condition rules, but we want to extend the form to support AND/OR conditionals

(x > 10) AND (x < 20)

((department == "ENGINEERING") AND (salary > 100000) AND (...)) OR (department == "LOGISTICS")

LogicalConditon = c1 AND/OR c2
- c1/c2 are Conditions in the base case
- LogicalConditions if nested


Feedback:
- Improve explanation for design choices (encapsulation, avoiding class bloat)
- When sightreading, don't just read what the code/syntax says (don't parrot what's on the screen), instead start discussing hypotheses and theories of how the system works and update as we read more files
- Place stuff in right files when working in multi-file system
- Try to anticipate ambiguous points early; don't wait for interviewer to probe
- If manually writing unit-tests, try to copy-paste as much as possible for speed

- Get better at thinking about real-world systems. Failing open vs. closed. Time complexity / system requirements.
"""
