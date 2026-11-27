from __future__ import annotations

import importlib.util
from datetime import datetime
from decimal import Decimal

import pytest

from app.database import create_database_engine, create_session_factory, initialize_database
from app.services import StoreService


def _service():
    engine = create_database_engine("sqlite+pysqlite:///:memory:")
    initialize_database(engine)
    return StoreService(create_session_factory(engine))


def test_purchase_can_toggle_product_active_and_project_profit():
    svc = _service()
    product = svc.create_product(sku="CMP-1", name="Mouse Inalámbrico", sale_price="50000", active=False)
    assert svc.get_product(product.id).active is False

    preview = svc.preview_purchase(
        items=[{"product_id": product.id, "quantity": 10, "unit_cost": "25000"}],
        shipping_cost="20000",
    )
    assert preview["total"] == Decimal("270000.00")
    assert preview["projected_revenue"] == Decimal("500000.00")
    assert preview["projected_profit"] == Decimal("230000.00")
    assert preview["projected_margin"] == Decimal("46.00")

    svc.register_purchase(
        supplier="Mayorista",
        items=[{"product_id": product.id, "quantity": 10, "unit_cost": "25000", "active": True}],
        shipping_cost="20000",
    )
    refreshed = svc.get_product(product.id)
    assert refreshed.active is True
    assert refreshed.stock_current == 10


def test_inventory_and_dashboard_keep_historical_investment_when_stock_is_sold():
    svc = _service()
    product = svc.create_product(sku="INV-1", name="SSD 1TB", sale_price="450000")
    svc.register_purchase(
        supplier="Distribuidor",
        items=[{"product_id": product.id, "quantity": 10, "unit_cost": "300000"}],
        purchase_date=datetime(2026, 11, 10, 10, 0),
    )
    # 3.000.000 invested; now sell 4 units (1.200.000 cost)
    svc.register_sale(
        items=[{"product_id": product.id, "quantity": 4, "unit_sale_price": "450000"}],
        sale_date=datetime(2026, 11, 12, 14, 0),
    )

    summary = svc.inventory_summary()
    assert summary["inventory_value"] == Decimal("1800000.00")
    assert summary["total_invested"] == Decimal("3000000.00")
    assert summary["total_cogs_sold"] == Decimal("1200000.00")
    assert summary["potential_sale_value"] == Decimal("2700000.00")
    assert summary["projected_profit_in_stock"] == Decimal("900000.00")

    report = svc.dashboard_report(
        period="custom",
        start=datetime(2026, 11, 1),
        end=datetime(2026, 11, 30, 23, 59, 59),
        now=datetime(2026, 11, 20),
    )
    assert report["inventory"]["value"] == Decimal("1800000.00")
    assert report["inventory"]["invested"] == Decimal("3000000.00")
    assert report["inventory"]["invested_period"] == Decimal("3000000.00")
    assert report["inventory"]["cogs_sold_all"] == Decimal("1200000.00")
    assert sum(row["purchases"] for row in report["trend"]) == Decimal("3000000.00")


@pytest.mark.skipif(importlib.util.find_spec("PySide6") is None, reason="PySide6 no está instalado.")
def test_purchases_inventory_and_dashboard_pages_render_new_accounting_and_charts(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtCharts import QValueAxis
    from PySide6.QtWidgets import QApplication
    from app.widgets import transaction_pages
    from app.widgets.dashboard_page import DashboardPage
    from app.widgets.inventory_page import InventoryPage
    from app.widgets.transaction_pages import PurchasesPage

    app = QApplication.instance() or QApplication([])
    svc = _service()
    p = svc.create_product(sku="P-INACT", name="Router Pro", sale_price="120000", active=False)

    purchases = PurchasesPage(svc)
    assert purchases.product.count() == 1
    assert "INACTIVO" in purchases.product.itemText(0)
    assert not purchases.product_active.isChecked()

    purchases.product_active.setChecked(True)
    purchases.qty.setValue(5)
    purchases.price.setText("80000")
    purchases.add_line()
    assert "Venta proyectada: $ 600.000" in purchases.purchase_sale_value_label.text()
    assert "Ganancia proyectada al vender: $ 200.000" in purchases.purchase_profit_label.text()

    monkeypatch.setattr(transaction_pages, "confirm", lambda *_args: True)
    monkeypatch.setattr(transaction_pages, "show_info", lambda *_args: None)
    purchases.save()
    assert svc.get_product(p.id).active is True

    svc.register_sale(items=[{"product_id": p.id, "quantity": 2, "unit_sale_price": "120000"}])

    inventory = InventoryPage(svc)
    assert inventory.summary_cards["inventory_value"]["value"].text() == "$ 240.000"
    assert inventory.summary_cards["total_invested"]["value"].text() == "$ 400.000"
    assert inventory.summary_cards["total_cogs_sold"]["value"].text() == "$ 160.000"

    dashboard = DashboardPage(svc)
    assert "Invertido histórico: $ 400.000" in dashboard.cards["inventory"]["trend"].text()
    trend_chart = dashboard.trend_chart.chart()
    assert len(trend_chart.series()) == 4
    y_axes = [ax for ax in trend_chart.axes(Qt.Orientation.Vertical) if isinstance(ax, QValueAxis)]
    assert y_axes and y_axes[0].min() == 0.0
    assert dashboard.payment_chart.chart().legend().isVisible()

    purchases.deleteLater()
    inventory.deleteLater()
    dashboard.deleteLater()
    app.processEvents()
