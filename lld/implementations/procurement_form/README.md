# Procurement Form System - AI Assisted Design

Welcome to the **Procurement Form System** design round!

### Instructions

You are given a prototype of a procurement form that lives in memory.

#### Part 1: other comparison operators

Extend the system to support the `<`, `>`, `<=`, and `>=` operators.

#### Part 2: more complex logical conditions

Right now the form supports single-condition rules. Extend it to support AND/OR conditionals, which may nest:

```
(x > 10) AND (x < 20)

((department == "ENGINEERING") AND (salary > 100000) AND (...)) OR (department == "LOGISTICS")
```

### Quick Start Instructions

Run every command from this folder.

1. **Verify / install environment** (optional):
   ```bash
   make setup
   ```
   *(Checks that `python3` is installed, then runs the test suite).*

2. **Run your tests**:
   ```bash
   make
   ```
   *(Runs the test suite).*

3. **Clean artifacts** (optional):
   ```bash
   make clean
   ```

---

## Directory & File Reference

- Source package: [`procurement_form/procurement_form/`](procurement_form/procurement_form/)
- Test suite: [`procurement_form/tests/test_procurement_form.py`](procurement_form/tests/test_procurement_form.py)
- Test framework: `unittest` (standard library, zero install)
