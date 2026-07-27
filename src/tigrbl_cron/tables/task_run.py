"""Task execution result table definition."""

from __future__ import annotations

import datetime as dt

from tigrbl import TableBase
from tigrbl._spec import ColumnSpec, F, ForeignKeySpec, IO, S
from tigrbl.factories.column import acol
from tigrbl.orm.mixins import GUIDPk, Timestamped
from tigrbl.types import JSON, Mapped, PgUUID, String, TZDateTime, UUID


class TaskRun(TableBase, GUIDPk, Timestamped):
    """Execution outcome for a :class:`ScheduledTask`."""

    __tablename__ = "task_runs"

    scheduled_task_id: Mapped[UUID] = acol(
        spec=ColumnSpec(
            storage=S(
                type_=PgUUID(as_uuid=True),
                fk=ForeignKeySpec(target="scheduled_tasks.id", on_delete="CASCADE"),
                nullable=False,
            ),
            field=F(py_type=UUID),
            io=IO(out_verbs=("read", "list")),
        )
    )
    status: Mapped[str] = acol(
        spec=ColumnSpec(
            storage=S(type_=String, nullable=False),
            field=F(
                py_type=str,
                constraints={"enum": ["success", "failed", "skipped"]},
            ),
            io=IO(out_verbs=("read", "list")),
        )
    )
    scheduled_for: Mapped[dt.datetime] = acol(
        spec=ColumnSpec(
            storage=S(type_=TZDateTime, nullable=False),
            field=F(py_type=dt.datetime),
            io=IO(out_verbs=("read", "list")),
        )
    )
    started_at: Mapped[dt.datetime] = acol(
        spec=ColumnSpec(
            storage=S(type_=TZDateTime, nullable=False),
            field=F(py_type=dt.datetime),
            io=IO(out_verbs=("read", "list")),
        )
    )
    finished_at: Mapped[dt.datetime | None] = acol(
        spec=ColumnSpec(
            storage=S(type_=TZDateTime, nullable=True),
            field=F(py_type=dt.datetime | None),
            io=IO(out_verbs=("read", "list")),
        )
    )
    result_payload: Mapped[dict | None] = acol(
        spec=ColumnSpec(
            storage=S(type_=JSON, nullable=True),
            field=F(py_type=dict | None),
            io=IO(out_verbs=("read", "list")),
        ),
        name="result",
    )
    error_message: Mapped[str | None] = acol(
        spec=ColumnSpec(
            storage=S(type_=String, nullable=True),
            field=F(py_type=str | None),
            io=IO(out_verbs=("read", "list")),
        )
    )


__all__ = ["TaskRun"]
