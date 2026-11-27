from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from PySide6.QtCore import QDate, QSignalBlocker, Qt
from PySide6.QtGui import QColor, QCursor, QPainter, QBrush, QPen
from PySide6.QtCharts import (
    QBarCategoryAxis,
    QBarSet,
    QCategoryAxis,
    QChart,
    QChartView,
    QHorizontalBarSeries,
    QLineSeries,
    QPieSeries,
    QValueAxis,
)
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from app.calculations.financial import pct
from app.services import StoreService
from app.theme.palette import ThemePalette
from app.theme.themes import THEMES
from .ui_helpers import fit_table, fmt_money





class DashboardPage(QWidget):
    """Executive dashboard with period filters, KPIs, trends and inventory alerts."""

    PERIODS = {
        "Hoy": "today",
        "Este mes": "month",
        "Últimos 7 días": "7d",
        "Últimos 30 días": "30d",
        "Últimos 90 días": "90d",
        "Este año": "year",
        "Mes anterior": "previous_month",
        "Todo el historial": "all",
    }

    def __init__(self, service: StoreService) -> None:
        super().__init__()
        self.service = service
        self._theme_palette = THEMES[0].palette
        self._build_ui()
        self.refresh()

    def on_theme_changed(self, theme_or_palette) -> None:
        """Refresh chart rendering to match the active application theme."""
        palette = getattr(theme_or_palette, "palette", theme_or_palette)
        if not isinstance(palette, ThemePalette):
            return
        self._theme_palette = palette
        for view in (self.trend_chart, self.payment_chart, self.products_chart, self.expenses_chart):
            self._style_chart(view.chart())
        # Repaint existing series without forcing a data reload.
        self._restyle_chart_series()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("pageContent")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(28, 24, 28, 30)
        layout.setSpacing(16)
        scroll.setWidget(content)
        root.addWidget(scroll)

        header = QHBoxLayout()
        header.setSpacing(12)
        title_wrap = QVBoxLayout()
        title_wrap.setSpacing(3)
        title = QLabel("Dashboard ejecutivo")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Lectura rápida de ventas, rentabilidad, gastos, inventario y desempeño operativo.")
        subtitle.setObjectName("pageSubtitle")
        title_wrap.addWidget(title)
        title_wrap.addWidget(subtitle)
        header.addLayout(title_wrap, 1)

        filters = QHBoxLayout()
        filters.setSpacing(8)
        self.period_combo = QComboBox()
        self.period_combo.setObjectName("dashboardFilter")
        for label, key in self.PERIODS.items():
            self.period_combo.addItem(label, key)
        self.period_combo.addItem("Personalizado", "custom")
        self.period_combo.setCurrentText("Este mes")
        self._custom_initialized = False
        self.period_combo.currentIndexChanged.connect(self._period_changed)
        filters.addWidget(self.period_combo)

        self.start_edit = QDateEdit()
        self.start_edit.setCalendarPopup(True)
        self.start_edit.setObjectName("dateFilter")
        self.start_edit.dateChanged.connect(self._on_custom_date_changed)
        self.start_edit.setVisible(False)
        filters.addWidget(self.start_edit)

        self.end_edit = QDateEdit()
        self.end_edit.setCalendarPopup(True)
        self.end_edit.setObjectName("dateFilter")
        self.end_edit.dateChanged.connect(self._on_custom_date_changed)
        self.end_edit.setVisible(False)
        filters.addWidget(self.end_edit)

        refresh = QPushButton("Actualizar")
        refresh.setObjectName("secondaryButton")
        refresh.setCursor(Qt.PointingHandCursor)
        refresh.clicked.connect(self.refresh)
        filters.addWidget(refresh)
        header.addLayout(filters)
        layout.addLayout(header)

        self.range_label = QLabel()
        self.range_label.setObjectName("dashboardRange")
        self.range_label.setProperty("state", "ok")
        layout.addWidget(self.range_label)

        self.cards: dict[str, dict[str, QLabel]] = {}
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        cards = [
            ("Ventas netas", "sales", "metricCardBlue"),
            ("Ganancia neta", "profit", "metricCardGreen"),
            ("Gastos", "expenses", "metricCardRed"),
            ("Margen neto", "margin", "metricCardPurple"),
            ("Ticket promedio", "average_ticket", "metricCardTeal"),
            ("Operaciones", "operations", "metricCard"),
            ("Inventario actual", "inventory", "metricCardAmber"),
            ("Productos activos", "products_count", "metricCardBlue"),
        ]
        for index, (label, key, style_name) in enumerate(cards):
            card = QGroupBox()
            card.setObjectName(style_name)
            box = QVBoxLayout(card)
            box.setContentsMargins(14, 12, 14, 13)
            label_widget = QLabel(label)
            label_widget.setObjectName("metricLabel")
            value_widget = QLabel("0")
            value_widget.setObjectName("metricValue")
            trend_widget = QLabel("Sin comparación")
            trend_widget.setObjectName("metricTrend")
            box.addWidget(label_widget)
            box.addWidget(value_widget)
            box.addWidget(trend_widget)
            self.cards[key] = {"value": value_widget, "trend": trend_widget}
            grid.addWidget(card, index // 4, index % 4)
        layout.addLayout(grid)

        charts_title = QLabel("Comportamiento del negocio")
        charts_title.setObjectName("sectionLabel")
        layout.addWidget(charts_title)

        charts_grid = QGridLayout()
        charts_grid.setHorizontalSpacing(14)
        charts_grid.setVerticalSpacing(14)

        self.trend_chart = self._chart_view("Tendencia de ventas, utilidad, gastos e inversión")
        self.payment_chart = self._chart_view("Ventas por método de pago")
        self.products_chart = self._chart_view("Productos más vendidos por valor")
        self.expenses_chart = self._chart_view("Gastos por categoría")
        charts_grid.addWidget(self._chart_card("Tendencia", self.trend_chart), 0, 0)
        charts_grid.addWidget(self._chart_card("Métodos de pago", self.payment_chart), 0, 1)
        charts_grid.addWidget(self._chart_card("Productos", self.products_chart), 1, 0)
        charts_grid.addWidget(self._chart_card("Gastos", self.expenses_chart), 1, 1)
        layout.addLayout(charts_grid)

        # Bloque inferior: dos paneles simétricos.
        # El diseño anterior usaba una cuadrícula de 3 columnas con un panel
        # que ocupaba 2 columnas y otro que ocupaba 1; Qt terminaba asignando
        # casi todo el ancho al panel de alertas. La fila horizontal mantiene
        # ambos módulos con la misma jerarquía visual y evita el descuadre.
        lower_layout = QHBoxLayout()
        lower_layout.setSpacing(14)

        performance = QGroupBox("Productos más rentables")
        performance.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        performance_box = QVBoxLayout(performance)
        performance_box.setContentsMargins(10, 12, 10, 10)
        self.products_table = QTableWidget()
        self.products_table.setMinimumHeight(260)
        self.products_table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.products_table.setColumnCount(5)
        self.products_table.setHorizontalHeaderLabels(["Producto", "Unid.", "Ventas", "Ganancia", "Margen"])
        fit_table(self.products_table, stretch_column=0)
        performance_box.addWidget(self.products_table)

        alerts = QGroupBox("Alertas y operación")
        alerts.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        alerts_box = QVBoxLayout(alerts)
        alerts_box.setContentsMargins(10, 12, 10, 10)
        self.stock_alert = QLabel()
        self.stock_alert.setObjectName("alertText")
        self.stock_alert.setWordWrap(True)
        alerts_box.addWidget(self.stock_alert)
        self.operation_summary = QLabel()
        self.operation_summary.setObjectName("mutedText")
        self.operation_summary.setWordWrap(True)
        alerts_box.addWidget(self.operation_summary)
        self.alert_table = QTableWidget()
        self.alert_table.setColumnCount(4)
        self.alert_table.setHorizontalHeaderLabels(["SKU", "Producto", "Stock", "Mínimo"])
        self.alert_table.setMinimumHeight(220)
        self.alert_table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        fit_table(self.alert_table, stretch_column=1)
        alerts_box.addWidget(self.alert_table)

        lower_layout.addWidget(performance, 1)
        lower_layout.addWidget(alerts, 1)
        layout.addLayout(lower_layout)

        summary = QGroupBox("Lectura financiera")
        summary_box = QVBoxLayout(summary)
        self.history = QLabel()
        self.history.setObjectName("mutedText")
        self.history.setWordWrap(True)
        self.history.setTextInteractionFlags(Qt.TextSelectableByMouse)
        summary_box.addWidget(self.history)
        layout.addWidget(summary)
        layout.addStretch(1)

    def _chart_view(self, title: str) -> QChartView:
        chart = QChart()
        chart.setAnimationOptions(QChart.AnimationOption.SeriesAnimations)
        chart.legend().setVisible(True)
        chart.legend().setAlignment(Qt.AlignmentFlag.AlignBottom)
        view = QChartView(chart)
        view.setRenderHint(QPainter.RenderHint.Antialiasing)
        view.setMinimumHeight(330)
        view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._style_chart(chart)
        return view

    def _style_chart(self, chart: QChart) -> None:
        p = self._theme_palette
        chart.setBackgroundBrush(QBrush(QColor(p.chart_bg)))
        chart.setPlotAreaBackgroundVisible(True)
        chart.setPlotAreaBackgroundBrush(QBrush(QColor(p.chart_plot_bg)))
        chart.setTitleBrush(QBrush(QColor(p.chart_text)))
        chart.setBackgroundRoundness(12)
        legend = chart.legend()
        legend.setLabelColor(QColor(p.chart_text))
        legend.setLabelBrush(QBrush(QColor(p.chart_text)))
        legend.setBrush(QBrush(QColor(p.chart_bg)))
        legend.setPen(QPen(QColor(p.chart_bg)))
        for axis in chart.axes():
            self._style_axis(axis)

    def _style_axis(self, axis) -> None:
        p = self._theme_palette
        axis.setLabelsBrush(QBrush(QColor(p.chart_text)))
        axis.setLinePen(QPen(QColor(p.chart_axis)))
        axis.setGridLinePen(QPen(QColor(p.chart_grid)))
        if hasattr(axis, "setMinorGridLinePen"):
            axis.setMinorGridLinePen(QPen(QColor(p.chart_grid)))

    def _restyle_chart_series(self) -> None:
        p = self._theme_palette
        for view in (self.trend_chart, self.payment_chart, self.products_chart, self.expenses_chart):
            chart = view.chart()
            self._style_chart(chart)
            for series_index, series in enumerate(chart.series()):
                color = p.chart_series[series_index % len(p.chart_series)]
                if isinstance(series, QLineSeries):
                    pen = QPen(QColor(color), 2.2)
                    pen.setStyle(series.pen().style())
                    series.setPen(pen)
                if isinstance(series, QHorizontalBarSeries):
                    for bar_set in series.barSets():
                        bar_set.setColor(QColor(color))
                        bar_set.setBorderColor(QColor(color))
                if isinstance(series, QPieSeries):
                    for slice_index, slice_ in enumerate(series.slices()):
                        slice_color = p.chart_series[slice_index % len(p.chart_series)]
                        slice_.setColor(QColor(slice_color))
                        slice_.setBorderColor(QColor(p.chart_bg))
                        slice_.setBorderWidth(1)
                        slice_.setLabelColor(QColor(p.chart_text))
            for axis in chart.axes():
                self._style_axis(axis)

    @staticmethod
    def _chart_card(title: str, chart_view: QChartView) -> QGroupBox:
        card = QGroupBox(title)
        card.setObjectName("chartCard")
        box = QVBoxLayout(card)
        box.setContentsMargins(9, 12, 9, 9)
        box.addWidget(chart_view)
        return card

    def _period_changed(self) -> None:
        custom = self.period_combo.currentData() == "custom"
        self.start_edit.setVisible(custom)
        self.end_edit.setVisible(custom)
        if custom and not self._custom_initialized:
            self._set_default_custom_dates()
            self._custom_initialized = True
        elif custom:
            self._sync_custom_date_limits()
        self.refresh()

    def _set_default_custom_dates(self) -> None:
        """Initialize the custom range atomically so dateChanged cannot refresh halfway."""
        today = QDate.currentDate()
        start = today.addDays(-29)
        end = today
        start_blocker = QSignalBlocker(self.start_edit)
        end_blocker = QSignalBlocker(self.end_edit)
        self.start_edit.setDate(start)
        self.end_edit.setDate(end)
        self.start_edit.setMaximumDate(end)
        self.end_edit.setMinimumDate(start)
        del start_blocker, end_blocker

    def _sync_custom_date_limits(self) -> None:
        """Keep the two date editors mutually constrained to a valid range."""
        start = self.start_edit.date()
        end = self.end_edit.date()
        if start > end:
            return
        start_blocker = QSignalBlocker(self.start_edit)
        end_blocker = QSignalBlocker(self.end_edit)
        self.start_edit.setMaximumDate(end)
        self.end_edit.setMinimumDate(start)
        del start_blocker, end_blocker

    def _on_custom_date_changed(self) -> None:
        if self.period_combo.currentData() != "custom":
            return
        start = self.start_edit.date()
        end = self.end_edit.date()
        if start > end:
            self.range_label.setProperty("state", "error")
            self.range_label.setText("Rango inválido: la fecha inicial no puede ser posterior a la fecha final.")
            self.range_label.style().unpolish(self.range_label)
            self.range_label.style().polish(self.range_label)
            return
        self._sync_custom_date_limits()
        self.refresh()

    def _selected_period(self) -> str:
        return str(self.period_combo.currentData() or "30d")

    def _report_kwargs(self) -> dict:
        period = self._selected_period()
        if period != "custom":
            return {"period": period}
        start_date = self.start_edit.date()
        end_date = self.end_edit.date()
        start = datetime(start_date.year(), start_date.month(), start_date.day())
        end = datetime(end_date.year(), end_date.month(), end_date.day(), 23, 59, 59, 999999)
        return {"period": "custom", "start": start, "end": end}

    @staticmethod
    def _date_text(value: datetime) -> str:
        return value.strftime("%d/%m/%Y")

    @staticmethod
    def _change_text(value: Decimal | None, *, inverse: bool = False) -> str:
        if value is None:
            return "• Sin base comparable"
        if value == 0:
            return "• Sin cambio vs. período anterior"
        arrow = "▲" if value > 0 else "▼"
        return f"{arrow} {abs(value):.2f}% vs. período anterior"

    def _set_card(self, key: str, value: str, change: Decimal | None, *, mode: str = "percent", inverse: bool = False) -> None:
        self.cards[key]["value"].setText(value)
        if mode == "points":
            if change == 0:
                text = "• Sin cambio vs. período anterior"
            else:
                arrow = "▲" if change > 0 else "▼"
                text = f"{arrow} {abs(change):.2f} pp vs. período anterior"
        else:
            text = self._change_text(change, inverse=inverse)
        self.cards[key]["trend"].setText(text)
        if change is None:
            direction = "neutral"
        elif change > 0:
            direction = "down" if inverse else "up"
        elif change < 0:
            direction = "up" if inverse else "down"
        else:
            direction = "neutral"
        self.cards[key]["trend"].setProperty("direction", direction)
        self.cards[key]["trend"].style().unpolish(self.cards[key]["trend"])
        self.cards[key]["trend"].style().polish(self.cards[key]["trend"])

    @staticmethod
    def _clear_chart(view: QChartView, title: str = "") -> QChart:
        chart = view.chart()
        chart.removeAllSeries()
        for axis in list(chart.axes()):
            chart.removeAxis(axis)
        chart.setTitle(title)
        chart.legend().setVisible(False)
        return chart

    def _draw_trend(self, rows: list[dict]) -> None:
        chart = self._clear_chart(self.trend_chart, "Ventas, ganancia, gastos e inversión")
        p = self._theme_palette
        if not rows:
            chart.setTitle("Tendencia · sin datos en el período")
            self._style_chart(chart)
            return

        labels = [row["label"] for row in rows]
        specs = [
            ("Ventas", "sales", p.chart_series[0], Qt.PenStyle.SolidLine),
            ("Ganancia", "profit", p.chart_series[1], Qt.PenStyle.SolidLine),
            ("Gastos", "expenses", p.chart_series[2], Qt.PenStyle.SolidLine),
            ("Inversión", "purchases", p.chart_series[3], Qt.PenStyle.DashLine),
        ]
        series_list: list[QLineSeries] = []
        all_values: list[float] = []
        for title, key, color, pen_style in specs:
            line = QLineSeries()
            line.setName(title)
            pen = QPen(QColor(color), 2.2)
            pen.setStyle(pen_style)
            line.setPen(pen)
            line.setPointsVisible(len(rows) <= 35)
            for index, row in enumerate(rows):
                val = float(row.get(key, 0))
                line.append(index, val)
                all_values.append(val)
            line.hovered.connect(
                lambda point, state, series_name=title, value_key=key, bucket_rows=rows: self._show_trend_tooltip(
                    point, state, series_name, value_key, bucket_rows
                )
            )
            chart.addSeries(line)
            series_list.append(line)

        if len(rows) <= 14:
            axis_x = QBarCategoryAxis()
            axis_x.append(labels)
        else:
            axis_x = QCategoryAxis()
            axis_x.setLabelsPosition(QCategoryAxis.AxisLabelsPosition.AxisLabelsPositionOnValue)
            axis_x.setRange(-0.5, len(rows) - 0.5)
            step = max(1, (len(rows) - 1) // 7)
            tick_indices = list(range(0, len(rows), step))
            if tick_indices[-1] != len(rows) - 1:
                tick_indices.append(len(rows) - 1)
            for idx in tick_indices:
                axis_x.append(labels[idx], idx)

        axis_y = QValueAxis()
        axis_y.setLabelFormat("%.0f")
        axis_y.setTickCount(6)
        min_val = min([0.0] + all_values)
        max_val = max([1.0] + all_values)
        lower = min_val * 1.15 if min_val < 0 else 0.0
        upper = max_val * 1.15
        axis_y.setRange(lower, upper)
        chart.addAxis(axis_x, Qt.AlignmentFlag.AlignBottom)
        chart.addAxis(axis_y, Qt.AlignmentFlag.AlignLeft)
        for series in series_list:
            series.attachAxis(axis_x)
            series.attachAxis(axis_y)
        chart.legend().setVisible(True)
        chart.legend().setAlignment(Qt.AlignmentFlag.AlignBottom)
        self._style_chart(chart)

    @staticmethod
    def _show_trend_tooltip(point, state: bool, series_name: str, value_key: str, rows: list[dict]) -> None:
        if not state or not rows:
            QToolTip.hideText()
            return
        idx = max(0, min(len(rows) - 1, round(point.x())))
        row = rows[idx]
        amount = row.get(value_key, Decimal("0.00"))
        QToolTip.showText(
            QCursor.pos(),
            f"{row['label']} · {series_name}: {fmt_money(amount)}",
        )

    def _draw_payment_chart(self, rows: list[dict]) -> None:
        chart = self._clear_chart(self.payment_chart, "Distribución de ventas")
        p = self._theme_palette
        if not rows:
            chart.setTitle("No hay ventas en el período seleccionado")
            chart.legend().setVisible(False)
            self._style_chart(chart)
            return

        series = QPieSeries()
        series.setHoleSize(0.42)
        total = sum((Decimal(str(row["value"])) for row in rows), Decimal("0"))
        slice_meta: dict[object, tuple[str, Decimal, Decimal]] = {}
        for row in rows[:7]:
            value = Decimal(str(row["value"]))
            percent = pct(value, total)
            legend_text = f"{row['name']} · {fmt_money(value)} ({percent}%)"
            slice_ = series.append(legend_text, float(value))
            slice_.setLabel(f"{percent}%")
            slice_.setLabelVisible(percent >= Decimal("8"))
            slice_color = p.chart_series[(len(series.slices()) - 1) % len(p.chart_series)]
            slice_.setColor(QColor(slice_color))
            slice_.setBorderColor(QColor(p.chart_bg))
            slice_.setBorderWidth(1)
            slice_.setLabelColor(QColor(p.chart_text))
            slice_meta[slice_] = (str(row["name"]), value, percent)

        series.hovered.connect(
            lambda slc, state, meta=slice_meta: (
                QToolTip.showText(
                    QCursor.pos(),
                    f"{meta[slc][0]}\n{fmt_money(meta[slc][1])} ({meta[slc][2]}%)",
                )
                if state and slc in meta
                else QToolTip.hideText()
            )
        )
        chart.addSeries(series)
        chart.legend().setVisible(True)
        chart.legend().setAlignment(Qt.AlignmentFlag.AlignBottom)
        self._style_chart(chart)

    def _draw_horizontal_bar(self, view: QChartView, title: str, rows: list[dict], value_key: str) -> None:
        chart = self._clear_chart(view, title)
        p = self._theme_palette
        limited = rows[:6]
        if not limited:
            chart.setTitle(f"{title} · sin datos")
            chart.legend().setVisible(False)
            self._style_chart(chart)
            return

        bar = QHorizontalBarSeries()
        value_set = QBarSet("Valor")
        bar_color = p.chart_series[0] if value_key == "revenue" else p.chart_series[2]
        value_set.setColor(QColor(bar_color))
        value_set.setBorderColor(QColor(bar_color))
        labels = []
        ordered = list(reversed(limited))
        for row in ordered:
            labels.append(str(row["name"])[:24])
            value_set.append(float(row[value_key]))
        bar.append(value_set)
        bar.hovered.connect(
            lambda status, index, _barset, data=ordered, key=value_key: self._show_bar_tooltip(
                status, index, data, key
            )
        )
        chart.addSeries(bar)

        axis_y = QBarCategoryAxis()
        axis_y.append(labels)
        axis_x = QValueAxis()
        axis_x.setLabelFormat("%.0f")
        axis_x.setTickCount(5)
        maximum = max(float(row[value_key]) for row in limited) or 1.0
        axis_x.setRange(0, maximum * 1.18)
        chart.addAxis(axis_y, Qt.AlignmentFlag.AlignLeft)
        chart.addAxis(axis_x, Qt.AlignmentFlag.AlignBottom)
        bar.attachAxis(axis_y)
        bar.attachAxis(axis_x)
        chart.legend().setVisible(False)
        self._style_chart(chart)

    @staticmethod
    def _show_bar_tooltip(status: bool, index: int, rows: list[dict], value_key: str) -> None:
        if not status or not (0 <= index < len(rows)):
            QToolTip.hideText()
            return
        row = rows[index]
        text = f"{row['name']}\n{fmt_money(row[value_key])}"
        if value_key == "revenue" and "units" in row and "profit" in row:
            text += f"\nUnidades: {row['units']} · Ganancia: {fmt_money(row['profit'])}"
        QToolTip.showText(QCursor.pos(), text)

    def _fill_products_table(self, rows: list[dict]) -> None:
        self.products_table.setRowCount(0)
        for row in rows[:8]:
            r = self.products_table.rowCount()
            self.products_table.insertRow(r)
            values = [
                str(row["name"]),
                str(row["units"]),
                fmt_money(row["revenue"]),
                fmt_money(row["profit"]),
                f"{row['margin']}%",
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col > 0:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.products_table.setItem(r, col, item)
        fit_table(self.products_table, stretch_column=0)

    def _fill_alert_table(self, low_products: list[dict], out_products: list[dict]) -> None:
        self.alert_table.setRowCount(0)
        rows = [("BAJO", row) for row in low_products] + [("AGOTADO", row) for row in out_products]
        for status, row in rows[:10]:
            r = self.alert_table.rowCount()
            self.alert_table.insertRow(r)
            values = [str(row["sku"]), str(row["name"]), str(row["stock"]), str(row["minimum"])]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                self.alert_table.setItem(r, col, item)
            self.alert_table.item(r, 0).setToolTip(status)
            if status == "AGOTADO":
                self.alert_table.item(r, 2).setText("AGOTADO")
        fit_table(self.alert_table, stretch_column=1)

    def refresh(self) -> None:
        try:
            data = self.service.dashboard_report(**self._report_kwargs())
        except ValueError as exc:
            self.range_label.setProperty("state", "error")
            self.range_label.setText(f"Rango inválido: {exc}")
            self.range_label.style().unpolish(self.range_label)
            self.range_label.style().polish(self.range_label)
            return

        current = data["current"]
        changes = data["changes"]
        inventory = data["inventory"]
        shipping = data["shipping"]

        self.range_label.setProperty("state", "ok")
        self.range_label.setText(
            f"Período analizado: <b>{self._date_text(data['start'])}</b> → <b>{self._date_text(data['end'])}</b> · "
            f"Comparación automática contra el período anterior"
        )
        self.range_label.style().unpolish(self.range_label)
        self.range_label.style().polish(self.range_label)

        self._set_card("sales", fmt_money(current["sales"]), changes["sales"])
        self._set_card("profit", fmt_money(current["profit"]), changes["profit"])
        self._set_card("expenses", fmt_money(current["expenses"]), changes["expenses"], inverse=True)
        self._set_card("margin", f"{current['margin']}%", changes["margin"], mode="points")
        self._set_card("average_ticket", fmt_money(current["average_ticket"]), changes["average_ticket"])
        self._set_card("operations", str(current["operations"]), Decimal("0"))
        self._set_card("inventory", fmt_money(inventory["value"]), Decimal("0"))
        invested_total = inventory.get("invested", Decimal("0.00"))
        invested_period = inventory.get("invested_period", Decimal("0.00"))
        cogs_sold_all = inventory.get("cogs_sold_all", Decimal("0.00"))
        self.cards["inventory"]["trend"].setText(
            f"Invertido histórico: {fmt_money(invested_total)}"
        )
        self._set_card("products_count", str(inventory["products_count"]), Decimal("0"))

        self._draw_trend(data["trend"])
        self._draw_payment_chart(data["payment_methods"])
        self._draw_horizontal_bar(self.products_chart, "Productos más vendidos por valor", data["top_products"], "revenue")
        self._draw_horizontal_bar(self.expenses_chart, "Gastos por categoría", data["expense_categories"], "value")
        self._fill_products_table(data["top_profitable_products"])
        self._fill_alert_table(data["low_products"], data["out_products"])

        low = inventory["low_stock"]
        out = inventory["out_of_stock"]
        if out or low:
            self.stock_alert.setText(f"⚠ {out} agotados · {low} con stock bajo")
        else:
            self.stock_alert.setText("✓ Inventario sin alertas de stock")

        self.operation_summary.setText(
            f"Inventario actual en bodega (costo FIFO): <b>{fmt_money(inventory['value'])}</b><br>"
            f"Inversión histórica total en compras: <b>{fmt_money(invested_total)}</b> "
            f"(en este período: <b>{fmt_money(invested_period)}</b>)<br>"
            f"Costo de mercancía ya vendida (COGS histórico): <b>{fmt_money(cogs_sold_all)}</b><br>"
            f"Domicilios pagados por Tecnocity: <b>{fmt_money(shipping['store_cost'])}</b> · "
            f"cobrados al cliente: <b>{fmt_money(shipping['customer_charged'])}</b>"
        )

        gross = current["gross_profit"]
        self.history.setText(
            f"Ventas netas del período: <b>{fmt_money(current['sales'])}</b> · "
            f"Ganancia bruta: <b>{fmt_money(gross)}</b> · "
            f"Ganancia neta: <b>{fmt_money(current['profit'])}</b> · "
            f"Gastos totales: <b>{fmt_money(current['expenses'])}</b> · "
            f"Margen neto: <b>{current['margin']}%</b>.<br>"
            f"La métrica de ventas ya descuenta devoluciones/cancelaciones registradas. "
            f"Los gastos directos asociados a una venta permanecen integrados en su utilidad para evitar doble descuento."
        )
