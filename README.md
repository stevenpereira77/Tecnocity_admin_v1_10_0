# Tecnocity Admin v1.10.0

Software de escritorio para el control de ventas, compras, inventario y finanzas de Tecnocity. La versión 1.10.0 añade un catálogo visual con fotos optimizadas por producto, vista ampliada y creación de artículos con imagen directamente desde Compras, manteniendo el flujo comercial y los respaldos locales existentes.

## Funciones incluidas

- Dashboard ejecutivo con filtros por período, KPIs, comparación con período anterior, tendencia de ventas/utilidad/gastos, métodos de pago, productos más vendidos/más rentables y alertas de inventario.
- Productos: alta, edición, activación/desactivación, búsqueda global y filtros avanzados por ID, SKU, nombre, categoría, marca, estado, stock, precio y fecha; ordenamiento ascendente/descendente.
- Catálogo visual v1.10.0: cada producto puede tener una foto; la imagen aparece en Productos e Inventario, se puede ampliar y queda guardada en SQLite.
- Compras: se puede crear un producto nuevo desde la pantalla de Compras, adjuntar su imagen y registrarlo en la compra sin navegar fuera del flujo.
- Imágenes optimizadas: las fotos se reducen a un máximo de 1400 px por lado, se guardan comprimidas y se generan miniaturas para las listas; la foto completa solo se carga al abrir la vista ampliada.
- Respaldo de imágenes: al almacenarse en la base de datos, las imágenes se incluyen automáticamente en los respaldos locales y en Google Drive, sin carpetas de fotos externas.
- Compras: detalle de varios productos, proveedor, transporte y otros costos; actualiza stock y crea capas FIFO.
- Inventario: existencia, valor FIFO, ajustes positivos/negativos y movimientos auditables.
- Ventas: varios productos, descuentos, comisión, otros gastos, cliente opcional, teléfono/dirección, método de pago y estado de entrega.
- Domicilios en ventas con tres modalidades explícitas:
  - Tecnocity paga el domicilio.
  - Cliente paga el domicilio dentro de la venta.
  - Cliente paga directamente al domiciliario.
- Separación entre `costo real del domicilio` y `cobro de domicilio al cliente`.
- Costo FIFO congelado por venta mediante asignaciones de capas.
- Historial de ventas con total original, total neto, ganancia actual, estado y entrega.
- Detalle de venta con líneas y devoluciones.
- Devoluciones parciales o completas con restitución del stock y reconstrucción del costo FIFO.
- Cancelación de ventas con restauración del inventario pendiente y conservación del historial.
- Actualización de estado de entrega: PENDIENTE, PREPARANDO, ENVIADA, ENTREGADA.
- Gastos generales y gastos directamente ligados a ventas.
- Auditoría de operaciones críticas.
- Centro de reportes profesional con Ventas, Compras, Inventario, Utilidades, Gastos, Devoluciones, Cancelaciones y Auditoría.
- Vista previa filtrable con exportación Excel, CSV, PDF e impresión nativa.
- Persistencia SQLite + SQLAlchemy.
- Transacciones completas para operaciones que modifican inventario y finanzas.
- `Decimal` centralizado para dinero y redondeo determinista.
- Migración aditiva de bases v1.1 para conservar datos existentes.
- Interfaz corregida para evitar desajustes de layout, mejorar legibilidad y mantener formularios manejables.
- Capa de servicios separada por dominio: productos, inventario, compras, ventas, devoluciones, gastos y reportes.

## Regla de domicilio

`shipping_cost` representa el costo real conocido del servicio de domicilio.

`shipping_charge` representa lo que Tecnocity cobra al cliente por el domicilio.

`shipping_payer` determina el tratamiento financiero:

- `TIENDA`: el costo de domicilio es un gasto de la venta; no se cobra domicilio adicional.
- `CLIENTE`: el cobro entra en el total de la venta y el costo real del domicilio se registra como gasto de la venta.
- `DOMICILIARIO`: el cliente paga directamente al domiciliario; no se registra ingreso ni gasto de domicilio para Tecnocity.

No se borra ni se altera silenciosamente una venta al devolverla o cancelarla. Se crea un registro de devolución y se restituyen unidades mediante nuevas capas FIFO con el costo histórico asignado originalmente.

## Compatibilidad v1.1

Al abrir una base existente, el inicializador agrega las nuevas columnas y tablas sin eliminar las tablas anteriores. Las ventas v1.1 se migran como `CONFIRMADA`, con `TIENDA` como pagador de domicilio para conservar la semántica de su `shipping_cost` original.

Las ventas creadas antes de v1.2 no tienen asignaciones FIFO históricas de cada línea. Por integridad, la aplicación no permite devolver/cancelar exactamente esas ventas si no es posible reconstruir su costo por capas.

## Ejecutar en Windows

```powershell
python -m venv .venv
.venv\\Scripts\\Activate.ps1
python -m pip install -r requirements.txt
python run.py
```

## Pruebas

```powershell
pytest -q
```

La suite cubre FIFO, compra/venta, domicilios, gastos, devoluciones, cancelaciones, estados de entrega, auditoría, validación de stock, Decimal y migración desde v1.1.

## Arquitectura de servicios v1.4.0

`StoreService` queda como fachada de compatibilidad. La lógica real vive en servicios pequeños y especializados:

```text
app/services/
├── product_service.py
├── inventory_service.py
├── purchase_service.py
├── sale_service.py
├── return_service.py
├── expense_service.py
├── reporting_service.py
├── constants.py
└── store_service.py      # fachada compatible
```

Los servicios comparten únicamente la fábrica de sesiones y coordinan transacciones sin depender de PySide6.



## Dashboard ejecutivo v1.4.0

El dashboard usa `ReportingService` como única capa para cálculos financieros. La interfaz solo presenta `Decimal` ya calculados y agrega filtros por período, rango personalizado, indicadores comparativos, gráficos y tablas de desempeño. Para períodos de más de 45 días, la tendencia se agrupa por mes para mantener una lectura limpia.


## Catálogo visual v1.10.0

- En el formulario de producto se puede seleccionar, previsualizar, ampliar y quitar una imagen.
- La imagen es opcional para mantener compatibilidad con el catálogo existente.
- En Compras existe el botón **+ Nuevo producto** para crear un artículo con foto y seleccionarlo inmediatamente en la operación de compra. El costo de compra se introduce por separado del precio de venta.
- Productos e Inventario muestran miniaturas con proporciones conservadas; al hacer clic se abre la vista ampliada.
- Los archivos se validan por formato y tamaño, se redimensionan y se comprimen antes de guardarse. Se rechazan archivos no reconocidos, vacíos o mayores de 20 MB.
- La foto optimizada se almacena dentro de SQLite junto con una miniatura; así las copias de seguridad y restauraciones siguen incluyendo las imágenes.
- La migración agrega las columnas de imagen de forma aditiva, sin borrar filas de productos existentes.

## Rendimiento y escalabilidad v1.9.0

- Las páginas secundarias se crean bajo demanda; el arranque solo instancia el shell y el Dashboard.
- `MainWindow.refresh_all()` mantiene compatibilidad pero solo toca páginas ya abiertas.
- El Dashboard calcula métricas con agregaciones SQL y no carga todo el historial de ventas, devoluciones y gastos en memoria.
- SQLite usa WAL, `busy_timeout`, claves foráneas y caché temporal apropiada para escritorio.
- Se añadieron índices compuestos para fechas, devoluciones, líneas de venta, inventario, movimientos y auditoría.
- Productos e Inventario muestran tablas paginadas para evitar cargar decenas de miles de filas en `QTableWidget`.

En una base de estrés local de 100.000 productos, 150.000 ventas, 345.829 líneas de venta, 300.000 gastos y 400.000 auditorías, el Dashboard ejecuta el período mensual en aproximadamente 0,5 segundos y el historial completo en aproximadamente 3,2 segundos en el entorno de validación. Estos tiempos son referencias de laboratorio y dependen del hardware.

## Pendiente para siguientes versiones

- Backups y restauración desde Configuración.
- Clientes/proveedores como entidades completas.
- Galería con varias fotos por producto (la v1.10.0 admite una foto principal por producto).
- Roles/usuarios, sincronización y PostgreSQL.
- Empaquetado `.exe` e instalador.

## Corrección del rango personalizado del Dashboard v1.6.0

Los selectores de fecha personalizada del Dashboard se mantienen mutuamente limitados para impedir rangos invertidos. La inicialización es atómica y la actualización del dashboard maneja explícitamente los errores de rango sin lanzar excepciones no controladas.

## Centro de reportes v1.6.0

El módulo `app/reports` mantiene la generación de datos, presentación Qt y exportadores separados. Los reportes se construyen desde `ReportService` sin depender de PySide6, y la interfaz usa un `QAbstractTableModel`/`QSortFilterProxyModel` para mantener el preview, búsqueda y ordenamiento fuera de la lógica financiera.

Exportadores disponibles:

- Excel (`openpyxl`) con hoja formateada, resumen, filtros, congelación de encabezados y formatos numéricos.
- CSV UTF-8 con BOM para compatibilidad con Excel y otras herramientas.
- PDF (`reportlab`) en orientación automática según el ancho del reporte, con resumen, tabla multipágina y numeración.
- Impresión nativa mediante Qt Print Support.

Las exportaciones respetan la búsqueda activa del reporte. El inventario se reporta como fotografía actual, mientras que ventas, compras, gastos, utilidades, devoluciones, cancelaciones y auditoría aceptan rango de fechas.


## Configuración y backups v1.9.0

La aplicación incorpora un centro de configuración extensible con respaldo local, Google Drive, verificación de copia, historial y restauración. La integración de Google Drive se realiza mediante OAuth 2.0 desde la interfaz; no es necesario editar código para seleccionar la cuenta conectada ni el correo destino.

Consulta `docs/GOOGLE_DRIVE_SETUP.md` para la configuración inicial de Google Cloud y el flujo de autorización.

## Apariencia configurable v1.9.0

Desde Configuración → Apariencia se puede elegir entre:

- Modo claro.
- Modo oscuro.
- Futurista morado.

La selección se guarda en `data/config/settings.json` y se aplica inmediatamente a toda la aplicación. Los temas usan una paleta semántica centralizada en `app/theme/manager.py` + `app/theme/palette.py` y una única hoja QSS tokenizada en `assets/app.qss`; esto evita colores heredados y facilita agregar nuevos estilos sin romper medidas o componentes.
