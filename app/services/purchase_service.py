"""Purchase business operations."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Iterable

from sqlalchemy import select

from app.calculations.financial import money, pct
from app.core.exceptions import ValidationError
from app.models import InventoryMovement, Product, Purchase, PurchaseItem
from app.services.base_service import BaseService
from app.services.inventory_service import InventoryService


class PurchaseService(BaseService):
    """Creates purchases and corresponding FIFO inventory layers."""

    def __init__(self, session_factory, inventory_service: InventoryService) -> None:
        super().__init__(session_factory)
        self.inventory = inventory_service

    def register_purchase(
        self,
        *,
        supplier: str,
        items: Iterable[dict],
        shipping_cost=0,
        other_cost=0,
        notes: str = "",
        purchase_date: datetime | None = None,
    ) -> Purchase:
        items = list(items)
        if not items:
            raise ValidationError("La compra debe tener al menos un producto.")
        shipping = money(shipping_cost)
        other = money(other_cost)
        if shipping < 0 or other < 0:
            raise ValidationError("Los gastos de compra no pueden ser negativos.")

        with self._session() as session:
            normalized = []
            subtotal = Decimal("0.00")
            for item in items:
                product = session.get(Product, int(item["product_id"]))
                if not product:
                    raise ValidationError("Uno de los productos seleccionados no existe.")
                qty = int(item["quantity"])
                unit = money(item["unit_cost"])
                if qty <= 0 or unit < 0:
                    raise ValidationError("Cantidad y costo unitario deben ser válidos.")
                active_override = item.get("active") if "active" in item else None
                total = money(unit * qty)
                normalized.append((product, qty, unit, total, active_override))
                subtotal += total

            subtotal = money(subtotal)
            total = money(subtotal + shipping + other)
            number = self._next_document_number(session, "C")
            purchase = Purchase(
                number=number,
                supplier=supplier.strip(),
                purchase_date=purchase_date or datetime.now(),
                shipping_cost=shipping,
                other_cost=other,
                subtotal=subtotal,
                total=total,
                notes=notes.strip(),
            )
            session.add(purchase)
            session.flush()

            burden = money(shipping + other)
            allocated = Decimal("0.00")
            for index, (product, qty, unit, total_line, active_override) in enumerate(normalized):
                if index == len(normalized) - 1:
                    allocated_line = money(burden - allocated)
                elif subtotal == 0:
                    allocated_line = Decimal("0.00")
                else:
                    allocated_line = money(burden * (total_line / subtotal))
                allocated += allocated_line

                effective_unit = money((total_line + allocated_line) / qty)
                if active_override is not None and bool(active_override) != bool(product.active):
                    product.active = bool(active_override)
                    self._audit(session, "CAMBIAR_ESTADO", "PRODUCTO", product.id, f"activo={product.active}; origen=compra")
                purchase_item = PurchaseItem(
                    purchase_id=purchase.id,
                    product_id=product.id,
                    quantity=qty,
                    unit_cost=unit,
                    line_total=total_line,
                )
                session.add(purchase_item)
                session.flush()

                self.inventory.add_layer(
                    session,
                    product_id=product.id,
                    purchase_item_id=purchase_item.id,
                    received_at=purchase.purchase_date,
                    quantity=qty,
                    unit_cost=effective_unit,
                )
                product.stock_current += qty
                session.add(
                    InventoryMovement(
                        product_id=product.id,
                        movement_type="COMPRA",
                        quantity=qty,
                        occurred_at=purchase.purchase_date,
                        document_type="COMPRA",
                        document_id=purchase.id,
                        reason="Entrada por compra",
                        user_name="admin",
                        notes=purchase.number,
                    )
                )

            self._audit(session, "CREAR", "COMPRA", purchase.id, f"{purchase.number}; total={purchase.total}")
            session.commit()
            session.refresh(purchase)
            return purchase

    def preview_purchase(self, *, items: Iterable[dict], shipping_cost=0, other_cost=0) -> dict:
        items = list(items)
        shipping = money(shipping_cost)
        other = money(other_cost)
        if shipping < 0 or other < 0:
            raise ValidationError("Los gastos de compra no pueden ser negativos.")
        subtotal = Decimal("0.00")
        line_totals = []
        product_ids: list[int] = []
        parsed_items: list[tuple[int | None, int, Decimal]] = []
        for item in items:
            qty = int(item["quantity"])
            unit = money(item["unit_cost"])
            if qty <= 0 or unit < 0:
                raise ValidationError("Cantidad y costo unitario deben ser válidos.")
            total = money(unit * qty)
            subtotal += total
            line_totals.append(total)
            raw_pid = item.get("product_id")
            pid = int(raw_pid) if raw_pid is not None else None
            if pid is not None:
                product_ids.append(pid)
            parsed_items.append((pid, qty, total))

        subtotal = money(subtotal)
        burden = money(shipping + other)
        total_purchase = money(subtotal + burden)

        sale_prices_by_id: dict[int, Decimal] = {}
        if product_ids:
            with self._session() as session:
                rows = session.execute(
                    select(Product.id, Product.sale_price).where(Product.id.in_(set(product_ids)))
                ).all()
                sale_prices_by_id = {int(pid): money(price) for pid, price in rows}

        effective_unit_costs: list[Decimal] = []
        sale_prices: list[Decimal] = []
        projected_revenue = Decimal("0.00")
        allocated = Decimal("0.00")
        for index, (pid, qty, total_line) in enumerate(parsed_items):
            if index == len(parsed_items) - 1:
                allocated_line = money(burden - allocated)
            elif subtotal == 0:
                allocated_line = Decimal("0.00")
            else:
                allocated_line = money(burden * (total_line / subtotal))
            allocated += allocated_line
            effective_unit_costs.append(money((total_line + allocated_line) / qty))
            catalog_price = sale_prices_by_id.get(pid, Decimal("0.00")) if pid is not None else Decimal("0.00")
            sale_prices.append(catalog_price)
            projected_revenue = money(projected_revenue + money(catalog_price * qty))

        projected_profit = money(projected_revenue - total_purchase) if parsed_items else Decimal("0.00")
        return {
            "line_totals": line_totals,
            "effective_unit_costs": effective_unit_costs,
            "sale_prices": sale_prices,
            "subtotal": subtotal,
            "total": total_purchase,
            "projected_revenue": money(projected_revenue),
            "projected_profit": projected_profit,
            "projected_margin": pct(projected_profit, projected_revenue) if parsed_items else Decimal("0.00"),
        }
