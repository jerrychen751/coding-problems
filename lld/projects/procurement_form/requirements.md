# Requirements

You are given a prototype of a procurement form that lives in memory.

## Part 1: other comparison operators

Extend the system to support the `<`, `>`, `<=`, and `>=` operators.

## Part 2: more complex logical conditions

Right now the form supports single-condition rules. Extend it to support AND/OR conditionals, which may nest:

```
(x > 10) AND (x < 20)

((department == "ENGINEERING") AND (salary > 100000) AND (...)) OR (department == "LOGISTICS")
```
