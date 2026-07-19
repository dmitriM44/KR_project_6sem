# file: backend/tests/fake_session.py
"""Shared FakeSession for unit-testing SQLAlchemy queries without PostgreSQL."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock

from sqlalchemy.sql.elements import BinaryExpression, BooleanClauseList
from sqlalchemy import inspect as sa_inspect


class FakeSession:
    def __init__(self):
        self._store: dict[uuid.UUID, object] = {}

    def add(self, obj):
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        self._store[obj.id] = obj

    async def commit(self):
        pass

    async def refresh(self, obj):
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
            self._store[obj.id] = obj
        if getattr(obj, "uploaded_at", None) is None:
            obj.uploaded_at = datetime.now(timezone.utc)

    async def get(self, model, pk):
        obj = self._store.get(pk)
        if obj is not None and isinstance(obj, model):
            return obj
        return None

    async def delete(self, obj):
        if getattr(obj, "id", None) is not None:
            self._store.pop(obj.id, None)

    def _resolve_value(self, val):
        type_name = type(val).__name__
        if type_name in ("BooleanTrue", "BooleanFalse"):
            return type_name == "BooleanTrue"
        if hasattr(val, "value"):
            return val.value
        if hasattr(val, "element") and hasattr(val.element, "value"):
            return val.element.value
        if hasattr(val, "clauses"):
            return [self._resolve_value(c) for c in val.clauses]
        if hasattr(val, "name"):
            return val.name
        if isinstance(val, bool):
            return val
        return val

    def _eval_binary(self, obj, expr) -> bool:
        col_name = None
        if hasattr(expr.left, "name"):
            col_name = expr.left.name
        elif hasattr(expr.left, "element") and hasattr(expr.left.element, "name"):
            col_name = expr.left.element.name

        if col_name is None:
            return True

        obj_val = getattr(obj, col_name, None)
        if obj_val is None:
            return False
        if hasattr(obj_val, "value"):
            obj_val = obj_val.value

        operator_str = str(expr.operator)

        if "in_" in operator_str:
            expected_list = self._resolve_value(expr.right)
            if isinstance(expected_list, list):
                obj_str = str(obj_val)
                return obj_str in [str(e) for e in expected_list]
            return False

        expected = self._resolve_value(expr.right)
        return obj_val == expected

    def _eval_clause(self, obj, clause) -> bool:
        if isinstance(clause, BooleanClauseList):
            return all(self._eval_clause(obj, sub) for sub in clause.clauses)
        if isinstance(clause, BinaryExpression):
            return self._eval_binary(obj, clause)
        return True

    async def execute(self, stmt):
        result = MagicMock()

        target_model = None
        if hasattr(stmt, "column_descriptions"):
            for desc in stmt.column_descriptions:
                if "entity" in desc and desc["entity"] is not None:
                    target_model = desc["entity"]
                    break

        where_clause = getattr(stmt, "whereclause", None)

        if where_clause is None and hasattr(stmt, "_from_obj"):
            for from_obj in stmt._from_obj:
                inner = getattr(from_obj, "element", from_obj)
                if hasattr(inner, "whereclause") and inner.whereclause is not None:
                    where_clause = inner.whereclause
                if target_model is None and hasattr(inner, "column_descriptions"):
                    for desc in inner.column_descriptions:
                        if "entity" in desc and desc["entity"] is not None:
                            target_model = desc["entity"]
                            break

        if target_model is not None:
            items = [v for v in self._store.values() if isinstance(v, target_model)]
        else:
            items = list(self._store.values())

        if where_clause is not None:
            items = [obj for obj in items if self._eval_clause(obj, where_clause)]

        total = len(items)

        offset_obj = getattr(stmt, "_offset_clause", None)
        limit_obj = getattr(stmt, "_limit_clause", None)
        if offset_obj is not None:
            offset_int = offset_obj.value if hasattr(offset_obj, "value") else int(offset_obj)
            items = items[offset_int:]
        if limit_obj is not None:
            limit_int = limit_obj.value if hasattr(limit_obj, "value") else int(limit_obj)
            items = items[:limit_int]

        result.scalars.return_value.all.return_value = items
        result.scalar_one_or_none.return_value = items[0] if items else None
        result.scalar.return_value = total
        return result
