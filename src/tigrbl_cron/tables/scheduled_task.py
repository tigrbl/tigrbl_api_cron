"""Scheduled task table definition."""

from __future__ import annotations

import datetime as dt

from tigrbl import TableBase
from tigrbl._spec import ColumnSpec, F, IO, S
from tigrbl.factories.column import acol
from tigrbl.orm.mixins import CRUD_IO, GUIDPk, Timestamped, tzutcnow
from tigrbl.types import CheckConstraint, Integer, JSON, Mapped, String, TZDateTime


class ScheduledTask(TableBase, GUIDPk, Timestamped):
    """A delayed one-shot or recurring invocation of a registered handler."""

    __tablename__ = "scheduled_tasks"

    task_name: Mapped[str] = acol(
        spec=ColumnSpec(
            storage=S(type_=String, nullable=False, index=True),
            field=F(py_type=str, constraints={"min_length": 1}),
            io=CRUD_IO,
        )
    )
    cron_expression: Mapped[str | None] = acol(
        spec=ColumnSpec(
            storage=S(type_=String, nullable=True),
            field=F(
                py_type=str | None,
                constraints={
                    "min_length": 3,
                    "examples": ["*/5 * * * *", "0 0 * * 0"],
                },
            ),
            io=CRUD_IO,
        )
    )
    run_at: Mapped[dt.datetime | None] = acol(
        spec=ColumnSpec(
            storage=S(type_=TZDateTime, nullable=True),
            field=F(py_type=dt.datetime | None),
            io=CRUD_IO,
        )
    )
    valid_from: Mapped[dt.datetime] = acol(
        spec=ColumnSpec(
            storage=S(type_=TZDateTime, default=tzutcnow, nullable=False),
            field=F(py_type=dt.datetime),
            io=CRUD_IO,
        )
    )
    valid_to: Mapped[dt.datetime | None] = acol(
        spec=ColumnSpec(
            storage=S(type_=TZDateTime, nullable=True),
            field=F(py_type=dt.datetime | None),
            io=CRUD_IO,
        )
    )
    payload: Mapped[dict] = acol(
        spec=ColumnSpec(
            storage=S(type_=JSON, default=dict, nullable=False),
            field=F(py_type=dict),
            io=CRUD_IO,
        )
    )
    last_run_at: Mapped[dt.datetime | None] = acol(
        spec=ColumnSpec(
            storage=S(type_=TZDateTime, nullable=True),
            field=F(py_type=dt.datetime | None),
            io=IO(out_verbs=("read", "list")),
        )
    )
    run_count: Mapped[int] = acol(
        spec=ColumnSpec(
            storage=S(type_=Integer, default=0, nullable=False),
            field=F(py_type=int, constraints={"ge": 0}),
            io=IO(out_verbs=("read", "list")),
        )
    )
    last_status: Mapped[str] = acol(
        spec=ColumnSpec(
            storage=S(type_=String, default="never", nullable=False),
            field=F(
                py_type=str,
                constraints={
                    "enum": ["never", "running", "success", "failed", "skipped"],
                },
            ),
            io=IO(out_verbs=("read", "list")),
        )
    )
    last_error: Mapped[str | None] = acol(
        spec=ColumnSpec(
            storage=S(type_=String, nullable=True),
            field=F(py_type=str | None),
            io=IO(out_verbs=("read", "list")),
        )
    )

    __table_args__ = (
        CheckConstraint(
            "(cron_expression IS NOT NULL AND run_at IS NULL) OR "
            "(cron_expression IS NULL AND run_at IS NOT NULL)",
            name="ck_scheduled_tasks_exactly_one_schedule",
        ),
    )


__all__ = ["ScheduledTask"]
