"""Delayed and recurring task scheduling for Tigrbl."""

from __future__ import annotations

from .app import app, build_app
from .callbacks import register_callback_task, run_callback_attempts
from .executor import execute_due_tasks
from .registry import (
    TaskHandler,
    clear_registry,
    get_handler,
    register_task,
    unregister_task,
)
from .router import build_router, router
from .tables import ScheduledTask, TaskRun
from .webhook import TaskWebhook

__all__ = [
    "ScheduledTask",
    "TaskRun",
    "TaskWebhook",
    "TaskHandler",
    "router",
    "build_router",
    "app",
    "build_app",
    "execute_due_tasks",
    "register_callback_task",
    "run_callback_attempts",
    "register_task",
    "unregister_task",
    "get_handler",
    "clear_registry",
]
