from __future__ import annotations

import importlib.util
from datetime import datetime
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, inspect, text

from app.config import AppSettings, SettingsStore
from app.database import create_database_engine, create_session_factory, initialize_database
from app.reports.exporters import export_sale_receipt_pdf
from app.reports.exporters.receipt_pdf import _delivery_summary, _payment_label
from app.reports.formatting import format_value
from app.services import SHIPPING_CUSTOMER_ORDER, StoreService
from app.widgets.ui_helpers import fmt_money


def _service():
    engine = create_database_engine("sqlite+pysqlite:///:memory:")
    initialize_database(engine)
    return StoreService(create_session_factory(engine))


def test_cop_formatting_omits_zero_cents_for_integers():
    assert fmt_money(Decimal("1000.00")) == "$ 1.000"
    assert fmt_money(Decimal("1500000.00")) == "$ 1.500.000"
    assert fmt_money(Decimal("1000.50")) == "$ 1.000,50"
    assert fmt_money(Decimal("-2500.00")) == "$ -2.500"
    assert format_value(Decimal("45000.00"), "money") == "$45.000"
    assert format_value(Decimal("45000.25"), "money") == "$45.000,25"


def test_migration_adds_customer_email_column(tmp_path):
    db = tmp_path / "old.db"
    engine = create_engine(f"sqlite:///{db}", future=True)
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE products (id INTEGER PRIMARY KEY, sku VARCHAR(60), name VARCHAR(160), sale_price NUMERIC(18,2), stock_min INTEGER, stock_current INTEGER, active BOOLEAN)"))
        conn.execute(text("CREATE TABLE purchases (id INTEGER PRIMARY KEY, number VARCHAR(60), purchase_date DATETIME, supplier VARCHAR(160), shipping_cost NUMERIC(18,2), other_cost NUMERIC(18,2), subtotal NUMERIC(18,2), total NUMERIC(18,2), notes TEXT)"))
        conn.execute(text("CREATE TABLE purchase_items (id INTEGER PRIMARY KEY, purchase_id INTEGER, product_id INTEGER, quantity INTEGER, unit_cost NUMERIC(18,2), line_total NUMERIC(18,2))"))
        conn.execute(text("CREATE TABLE inventory_layers (id INTEGER PRIMARY KEY, product_id INTEGER, purchase_item_id INTEGER, received_at DATETIME, original_quantity INTEGER, remaining_quantity INTEGER, unit_cost NUMERIC(18,2))"))
        conn.execute(text("CREATE TABLE inventory_movements (id INTEGER PRIMARY KEY, product_id INTEGER, movement_type VARCHAR(40), quantity INTEGER, occurred_at DATETIME, document_type VARCHAR(40), document_id INTEGER, reason VARCHAR(200), user_name VARCHAR(120), notes TEXT)"))
        conn.execute(text("CREATE TABLE sales (id INTEGER PRIMARY KEY, number VARCHAR(60), sale_date DATETIME, discount NUMERIC(18,2), shipping_cost NUMERIC(18,2), other_cost NUMERIC(18,2), commission NUMERIC(18,2), payment_method VARCHAR(60), subtotal NUMERIC(18,2), total NUMERIC(18,2), cogs NUMERIC(18,2), gross_profit NUMERIC(18,2), net_profit NUMERIC(18,2), notes TEXT)"))
        conn.execute(text("CREATE TABLE sale_items (id INTEGER PRIMARY KEY, sale_id INTEGER, product_id INTEGER, sku_snapshot VARCHAR(60), product_name_snapshot VARCHAR(160), quantity INTEGER, unit_sale_price NUMERIC(18,2), discount NUMERIC(18,2), line_total NUMERIC(18,2), cogs NUMERIC(18,2))"))
        conn.execute(text("CREATE TABLE expenses (id INTEGER PRIMARY KEY, expense_date DATETIME, category VARCHAR(80), description VARCHAR(200), amount NUMERIC(18,2), sale_id INTEGER, direct_sale BOOLEAN, notes TEXT)"))
    initialize_database(engine)
    columns = {c["name"] for c in inspect(engine).get_columns("sales")}
    assert "customer_email" in columns
    engine.dispose()


def test_sale_receipt_pdf_creates_valid_pdf_with_delivery_and_cash(tmp_path):
    svc = _service()
    product = svc.create_product(sku="AUD-1", name="Audífonos Pro", sale_price="80000")
    svc.register_purchase(supplier="Importadora", items=[{"product_id": product.id, "quantity": 5, "unit_cost": "45000"}])
    sale = svc.register_sale(
        items=[{"product_id": product.id, "quantity": 2, "unit_sale_price": "80000"}],
        shipping_payer=SHIPPING_CUSTOMER_ORDER,
        shipping_cost="8000",
        shipping_charge="10000",
        payment_method="Efectivo",
        customer_name="Laura Gómez",
        customer_phone="3001234567",
        customer_email="laura@gmail.com",
        customer_address="Cra 15 # 80-20, Bogotá",
        sale_date=datetime(2026, 11, 25, 17, 15, 30),
    )
    loaded = svc.get_sale(sale.id)
    assert loaded.customer_email == "laura@gmail.com"
    has_delivery, mode, address = _delivery_summary(loaded)
    assert has_delivery is True
    assert "Sí" in mode
    assert address == "Cra 15 # 80-20, Bogotá"
    assert _payment_label("Nequi/Daviplata").startswith("App / Transferencia")
    assert _payment_label("Efectivo") == "Efectivo"

    pdf_a4 = export_sale_receipt_pdf(
        loaded,
        tmp_path / "comprobante_a4.pdf",
        business_name="Tecnocity",
        cash_received=Decimal("200000"),
        change_due=Decimal("30000"),
    )
    pdf_80 = export_sale_receipt_pdf(loaded, tmp_path / "comprobante_80.pdf", paper="80mm")
    assert pdf_a4.read_bytes().startswith(b"%PDF")
    assert pdf_80.read_bytes().startswith(b"%PDF")


@pytest.mark.skipif(importlib.util.find_spec("PySide6") is None, reason="PySide6 no está instalado.")
def test_sales_page_cart_buttons_loss_alerts_change_calculator_and_auto_pdf(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("TECNOCITY_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("TECNOCITY_LOGS_DIR", str(tmp_path / "logs"))
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QPushButton
    from app.widgets import transaction_pages
    from app.widgets.transaction_pages import SalesPage

    app = QApplication.instance() or QApplication([])
    svc = _service()
    product = svc.create_product(sku="TEC-10", name="Teclado Mecánico", sale_price="100000")
    svc.register_purchase(supplier="Proveedor", items=[{"product_id": product.id, "quantity": 5, "unit_cost": "70000"}])

    app_settings = AppSettings.load()
    store = SettingsStore(app_settings.user_settings_path)
    store.set("general", "business_name", "Tecnocity")
    page = SalesPage(svc, app_settings, store)

    # Add item and test +, -, Quitar buttons
    page.add_line()
    assert page.cart[0]["quantity"] == 1
    actions_widget = page.table.cellWidget(0, 4)
    buttons = {btn.text(): btn for btn in actions_widget.findChildren(QPushButton)}
    assert {"-", "+", "Quitar"} <= set(buttons)
    buttons["+"].click()
    assert page.cart[0]["quantity"] == 2
    assert page.total_label.text() == "Total: $ 200.000"
    buttons["-"].click()
    assert page.cart[0]["quantity"] == 1

    # Cash change calculator
    page.cash_received.clear()
    QTest.keyClicks(page.cash_received, "150000")
    assert page.change_label.text() == "Cambio / Devuelta: $ 50.000"
    assert page.change_label.property("state") == "ok"

    # Switch to app payment disables cash change input
    idx_nequi = page.payment.findText("Nequi/Daviplata")
    page.payment.setCurrentIndex(idx_nequi)
    assert not page.cash_received.isEnabled()
    assert "Nequi/Daviplata" in page.change_label.text()

    # Back to Efectivo and trigger loss alert with high discount
    page.payment.setCurrentIndex(0)
    page.discount.clear()
    QTest.keyClicks(page.discount, "50000")
    assert not page.loss_alert_label.isHidden()
    assert "Alerta de pérdida" in page.loss_alert_label.text()
    assert page.profit_label.property("state") == "loss"

    # Restore valid discount and save with auto PDF receipt
    page.discount.setText("0")
    assert page.loss_alert_label.isHidden()
    page.customer_name.setText("Carlos Ruiz")
    page.customer_phone.setText("3115550000")
    page.customer_email.setText("carlos@gmail.com")
    page.customer_address.setText("Calle 10 # 5-40")

    monkeypatch.setattr(transaction_pages, "confirm", lambda *_args: True)
    captured = []
    monkeypatch.setattr(transaction_pages, "show_info", lambda _parent, msg: captured.append(msg))
    page.save()

    assert captured and "Comprobante PDF guardado en:" in captured[0]
    pdfs = list((app_settings.data_dir / "comprobantes").glob("Comprobante_*.pdf"))
    assert len(pdfs) == 1
    assert pdfs[0].read_bytes().startswith(b"%PDF")

    # Also test Quitar removes row immediately
    page.add_line()
    assert len(page.cart) == 1
    remove_btn = page.table.cellWidget(0, 4).findChildren(QPushButton)[2]
    assert remove_btn.text() == "Quitar"
    remove_btn.click()
    assert page.cart == []

    page.deleteLater()
    app.processEvents()
