from __future__ import annotations

import importlib.util
from decimal import Decimal

import pytest

from app.widgets.ui_helpers import _format_live_money_text, format_money_input, parse_money


def test_format_money_input_and_live_text():
    assert _format_live_money_text("1000") == "1.000"
    assert _format_live_money_text("1250000") == "1.250.000"
    assert _format_live_money_text("1500,5") == "1.500,5"
    assert _format_live_money_text("1500,50") == "1.500,50"
    assert _format_live_money_text("00500") == "500"
    assert format_money_input(Decimal("25000.00")) == "25.000"
    assert format_money_input(Decimal("25000.75")) == "25.000,75"
    assert format_money_input("0,00") == "0"
    assert format_money_input("", allow_empty=True) == ""


@pytest.mark.skipif(importlib.util.find_spec("PySide6") is None, reason="PySide6 no está instalado.")
def test_money_line_edit_formats_thousands_and_handles_backspace(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    from app.widgets.ui_helpers import MoneyLineEdit

    app = QApplication.instance() or QApplication([])
    edit = MoneyLineEdit()
    edit.clear()

    QTest.keyClicks(edit, "1000")
    assert edit.text() == "1.000"
    assert parse_money(edit.text()) == Decimal("1000.00")

    QTest.keyClicks(edit, "000")
    assert edit.text() == "1.000.000"
    assert parse_money(edit.text()) == Decimal("1000000.00")

    # Cursor right after the first dot ("1.|000.000"): Backspace must delete the "1".
    edit.setCursorPosition(2)
    QTest.keyClick(edit, Qt.Key.Key_Backspace)
    assert edit.text() == "0"

    edit.clear()
    QTest.keyClicks(edit, "1500,50")
    assert edit.text() == "1.500,50"
    assert parse_money(edit.text()) == Decimal("1500.50")

    edit.deleteLater()
    app.processEvents()


@pytest.mark.skipif(importlib.util.find_spec("PySide6") is None, reason="PySide6 no está instalado.")
def test_product_dialog_and_sales_page_format_cop_prices(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    from app.database import create_database_engine, create_session_factory, initialize_database
    from app.services import SHIPPING_CUSTOMER_ORDER, StoreService
    from app.widgets.products_page import ProductDialog
    from app.widgets.transaction_pages import SalesPage

    app = QApplication.instance() or QApplication([])
    engine = create_database_engine("sqlite+pysqlite:///:memory:")
    initialize_database(engine)
    service = StoreService(create_session_factory(engine))
    created = service.create_product(sku="COP-1", name="Cargador", sale_price=Decimal("45000.00"))
    product = service.get_product(created.id)

    dialog = ProductDialog(product=product)
    assert dialog.price.text() == "45.000"
    assert dialog.values()["sale_price"] == Decimal("45000.00")

    sales = SalesPage(service)
    assert sales.price.text() == "45.000"

    idx = sales.shipping_payer.findData(SHIPPING_CUSTOMER_ORDER)
    sales.shipping_payer.setCurrentIndex(idx)
    sales.shipping_cost.clear()
    QTest.keyClicks(sales.shipping_cost, "8000")
    assert sales.shipping_cost.text() == "8.000"
    assert sales.shipping_charge.text() == "8.000"

    dialog.deleteLater()
    sales.deleteLater()
    app.processEvents()
