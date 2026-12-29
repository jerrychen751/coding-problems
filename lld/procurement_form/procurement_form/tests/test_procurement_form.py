import unittest
from procurement_form.enums import LogicalOperator, QuestionFormat, ConditionOperator
from procurement_form.models import Form, Question, Answer
from procurement_form.conditions import Condition, LogicalCondition
from procurement_form.service import evaluate_condition, evaluate_logical_condition, filter_conditions_met, get_form_question


class TestProcurementForm(unittest.TestCase):
    def setUp(self):
        self.q_dept = Question("q1", "What department?", QuestionFormat.SHORT_ANSWER)
        self.q_plan = Question(
            "q2",
            "Subscription tier?",
            QuestionFormat.SINGLE_SELECT,
            options=["Standard", "Enterprise"],
        )
        self.q_weight = Question("q3", "What weight (lbs)?", QuestionFormat.SHORT_ANSWER)
        self.form = Form("f1", questions=[self.q_dept, self.q_plan, self.q_weight])

    def test_get_question_utility(self):
        q = get_form_question(self.form, "q1")
        self.assertIsNotNone(q)
        self.assertEqual(q.text, "What department?")
        self.assertIsNone(get_form_question(self.form, "q_missing"))

    def test_evaluate_condition(self):
        self.form.submit_answer(Answer("a1", "q1", "Engineering"))

        c_equal = Condition("c1", "q1", ConditionOperator.EQUAL, "Engineering", self.form)
        c_unequal = Condition("c2", "q1", ConditionOperator.EQUAL, "Marketing", self.form)
        c_not_equal = Condition("c3", "q1", ConditionOperator.NOT_EQUAL, "Finance", self.form)

        self.assertTrue(evaluate_condition(c_equal))
        self.assertFalse(evaluate_condition(c_unequal))
        self.assertTrue(evaluate_condition(c_not_equal))

    def test_evaluate_logical_condition(self):
        self.form.submit_answer(Answer("a1", "q1", "Engineering"))
        self.form.submit_answer(Answer("a2", "q2", "Standard"))
        c1 = Condition("c1", "q1", ConditionOperator.EQUAL, "Engineering", self.form)
        c2 = Condition("c2", "q2", ConditionOperator.EQUAL, "Standard", self.form)

        lc = LogicalCondition("lc1", c1, c2, LogicalOperator.AND)
        self.assertTrue(evaluate_logical_condition(lc))
        # (a1 == "Engineering") AND (a2 == "Standard")

    def test_numeric_operator(self):
        self.form.submit_answer(Answer("a1", "q3", 10))
        c_lt = Condition("c1", "q3", ConditionOperator.LT, 20, self.form)

        self.assertTrue(evaluate_condition(c_lt))

    def test_filter_conditions_met(self):
        self.form.submit_answer(Answer("a1", "q1", "Engineering"))
        self.form.submit_answer(Answer("a2", "q2", "Enterprise"))

        c1 = Condition("c1", "q1", ConditionOperator.EQUAL, "Engineering", self.form)
        c2 = Condition("c2", "q1", ConditionOperator.EQUAL, "Design", self.form)
        c3 = Condition("c3", "q2", ConditionOperator.NOT_EQUAL, "Standard", self.form)

        met = filter_conditions_met([c1, c2, c3])
        self.assertEqual(len(met), 2)
        self.assertIn(c1, met)
        self.assertIn(c3, met)

    def test_form_submit(self):
        self.assertFalse(self.form.is_submitted)
        result = self.form.submit()
        self.assertTrue(result)
        self.assertTrue(self.form.is_submitted)


if __name__ == "__main__":
    unittest.main()