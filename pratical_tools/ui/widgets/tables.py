"""Reusable table helpers for the desktop UI."""

from __future__ import annotations

from typing import Any


def safe_set_table_items(table: Any, rows: list[list[str]]) -> None:
    """Populate a Qt table widget without importing Qt at module import time."""

    from PySide6 import QtWidgets

    table.setRowCount(len(rows))
    for row_index, row in enumerate(rows):
        for column_index, value in enumerate(row):
            table.setItem(row_index, column_index, QtWidgets.QTableWidgetItem(value))
