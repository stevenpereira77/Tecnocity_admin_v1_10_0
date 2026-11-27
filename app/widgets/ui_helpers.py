from __future__ import annotations

from decimal import Decimal, InvalidOperation

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QLineEdit,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
)

from app.calculations.financial import money


def parse_money(text: str | None) -> Decimal:
    raw = (text or "").strip().replace("$", "").replace(" ", "")
    if not raw:
        return Decimal("0.00")
    # Acepta 1000.00, 1000,00 y 1.000,00.
    if "," in raw:
        raw = raw.replace(".", "").replace(",", ".")
    elif raw.count(".") > 1:
        raw = raw.replace(".", "")
    elif "." in raw and len(raw.rsplit(".", 1)[1]) == 3:
        raw = raw.replace(".", "")
    try:
        return money(Decimal(raw))
    except (InvalidOperation, ValueError):
        raise ValueError("Ingresa un importe válido.") from None


def fmt_money(value: Decimal | int | str) -> str:
    v = money(value)
    integer_part = int(v)
    grouped = f"{integer_part:,}".replace(",", ".")
    if v < 0 and integer_part == 0:
        grouped = "-0"
    if v == Decimal(integer_part):
        return f"$ {grouped}"
    cents = f"{abs(v):.2f}".split(".", 1)[1]
    return f"$ {grouped},{cents}"


def format_money_input(value: Decimal | int | str | None, *, allow_empty: bool = False) -> str:
    """Format a monetary value for editing in COP with automatic dot thousands separators."""
    if value is None:
        return "" if allow_empty else "0"
    if isinstance(value, str) and not value.strip():
        return "" if allow_empty else "0"
    amount = money(value) if isinstance(value, (Decimal, int)) else parse_money(str(value))
    if amount < 0:
        raise ValueError("El importe no puede ser negativo.")
    integer_part = int(amount)
    grouped = f"{integer_part:,}".replace(",", ".")
    if amount == Decimal(integer_part):
        return grouped
    cents = f"{amount:.2f}".split(".", 1)[1]
    return f"{grouped},{cents}"


def _format_live_money_text(raw: str) -> str:
    """Format live user input with COP dot thousands separators while preserving partial decimals."""
    if not raw:
        return ""
    if "," in raw:
        int_raw, dec_raw = raw.split(",", 1)
    else:
        int_raw, dec_raw = raw, None

    int_digits = "".join(ch for ch in int_raw if ch.isdigit())
    if int_digits:
        int_digits = int_digits.lstrip("0") or "0"
    elif dec_raw is not None:
        int_digits = "0"
    else:
        return ""

    grouped = f"{int(int_digits):,}".replace(",", ".")
    if dec_raw is not None:
        dec_digits = "".join(ch for ch in dec_raw if ch.isdigit())[:2]
        return f"{grouped},{dec_digits}"
    return grouped


class MoneyLineEdit(QLineEdit):
    """QLineEdit specialized for COP input with automatic thousands dots (e.g. 1000 -> 1.000)."""

    def __init__(
        self,
        placeholder: str = "0",
        *,
        allow_empty: bool = False,
        default: str = "0",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._allow_empty = allow_empty
        self._formatting = False
        self.setPlaceholderText(placeholder)
        self.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.textChanged.connect(self._on_text_changed)
        if default:
            self.setText(default)
        elif not allow_empty:
            self.setText("0")

    def setText(self, text: str | None) -> None:  # noqa: N802
        raw = "" if text is None else str(text)
        if not raw.strip():
            formatted = ""
        else:
            try:
                formatted = format_money_input(raw, allow_empty=True)
            except ValueError:
                formatted = raw
        self._formatting = True
        try:
            super().setText(formatted)
        finally:
            self._formatting = False

    def focusInEvent(self, event) -> None:  # noqa: N802
        super().focusInEvent(event)
        if self.text().strip() == "0":
            QTimer.singleShot(0, self.selectAll)

    def focusOutEvent(self, event) -> None:  # noqa: N802
        super().focusOutEvent(event)
        current = self.text().strip()
        if not current:
            if not self._allow_empty:
                self.setText("0")
            return
        if current.endswith(","):
            self._formatting = True
            try:
                super().setText(current[:-1] or ("0" if not self._allow_empty else ""))
            finally:
                self._formatting = False

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if not self.hasSelectedText():
            pos = self.cursorPosition()
            current = self.text()
            if event.key() == Qt.Key.Key_Backspace and pos > 0 and current[pos - 1] == ".":
                self.setCursorPosition(pos - 1)
            elif event.key() == Qt.Key.Key_Delete and pos < len(current) and current[pos] == ".":
                self.setCursorPosition(pos + 1)
        super().keyPressEvent(event)

    def _on_text_changed(self, text: str) -> None:
        if self._formatting:
            return
        formatted = _format_live_money_text(text)
        if formatted == text:
            return
        cursor_pos = self.cursorPosition()
        meaningful_before = sum(1 for ch in text[:cursor_pos] if ch.isdigit() or ch == ",")
        self._formatting = True
        try:
            super().setText(formatted)
        finally:
            self._formatting = False
        new_pos = self._cursor_for_meaningful_count(formatted, meaningful_before)
        self.setCursorPosition(new_pos)

    @staticmethod
    def _cursor_for_meaningful_count(text: str, count: int) -> int:
        if count <= 0:
            return 0
        seen = 0
        for index, ch in enumerate(text, start=1):
            if ch.isdigit() or ch == ",":
                seen += 1
                if seen >= count:
                    return index
        return len(text)


def show_error(parent, message: str) -> None:
    QMessageBox.critical(parent, "No se pudo completar", message)


def show_info(parent, message: str) -> None:
    QMessageBox.information(parent, "Tecnocity Admin", message)


def confirm(parent, title: str, message: str) -> bool:
    return QMessageBox.question(parent, title, message, QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes


def make_lineedit(placeholder: str = "") -> QLineEdit:
    edit = QLineEdit()
    edit.setPlaceholderText(placeholder)
    return edit


def make_money_edit(placeholder: str = "0", *, allow_empty: bool = False, default: str = "0") -> MoneyLineEdit:
    return MoneyLineEdit(placeholder=placeholder, allow_empty=allow_empty, default=default)


def add_table_columns(table: QTableWidget, headers: list[str]) -> None:
    table.setColumnCount(len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setAlternatingRowColors(True)
    table.setSelectionBehavior(QTableWidget.SelectRows)
    table.setSelectionMode(QTableWidget.SingleSelection)
    table.setEditTriggers(QTableWidget.NoEditTriggers)
    table.setWordWrap(False)
    table.setSortingEnabled(False)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(36)
    table.horizontalHeader().setMinimumSectionSize(70)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)


def add_row(table: QTableWidget, values: list[str]) -> None:
    row = table.rowCount()
    table.insertRow(row)
    for col, value in enumerate(values):
        item = QTableWidgetItem(str(value))
        if col == len(values) - 1:
            item.setTextAlignment(Qt.AlignCenter)
        table.setItem(row, col, item)


def fit_table(table: QTableWidget, stretch_column: int = 0) -> None:
    """Ajusta columnas al contenido y deja una sola columna elástica (sin textos cortados)."""
    header = table.horizontalHeader()
    for col in range(table.columnCount()):
        header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
    header.setSectionResizeMode(stretch_column, QHeaderView.ResizeMode.Stretch)
    header.setMinimumSectionSize(90)
    table.setTextElideMode(Qt.TextElideMode.ElideRight)
