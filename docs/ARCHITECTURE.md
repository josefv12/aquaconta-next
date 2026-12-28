# Arquitectura de AquaConta Next

## Propósito

AquaConta Next es una herramienta de gestión financiera sencilla para una piscícola. El usuario no necesita conocimientos contables y no trabaja con códigos de cuentas, débitos, créditos ni comprobantes contables.

## Modelo de empresa y acceso

- Una instalación corresponde a una sola empresa.
- Se permiten varios usuarios de esa empresa con roles y permisos distintos.
- No existe selector ni creación de empresas adicionales desde la aplicación.
- `business_id` se conserva internamente como límite de integridad y propiedad de datos; no representa una funcionalidad multiempresa expuesta.
- Los endpoints financieros de la implementación anterior están retirados (HTTP 410) y ocultos del esquema público; sus tablas y registros históricos se conservan.

## Límites de dominio

### Biofloc ERP
Es propietario de estanques, lotes/ciclos productivos, alimentación, biometrías, mortalidad, inventario, cosechas y ventas operativas.

### AquaConta Next
Es propietario de ingresos, gastos, categorías financieras, terceros, cuentas por cobrar y pagar, cobros, pagos, caja, bancos, préstamos, presupuestos, distribuciones y reportes financieros.

## Integración

- Sentido único: Biofloc ERP → AquaConta Next.
- Identidades externas estables y trazabilidad de sincronización.
- Las credenciales de AquaConta en Biofloc tienen permisos de lectura.
- Ninguna operación de AquaConta escribe en endpoints de Biofloc.
- La sincronización no convierte automáticamente cada evento operativo en efectivo ni duplica compras de inventario.
- Los costos de inventario se reconocen al consumirse, según los datos operativos que Biofloc informa.
- El inventario se consulta mediante `/api/v1/productos/stock`; las compras, los tipos de movimiento y los movimientos inmutables también se sincronizan como snapshots de solo lectura.
- AquaConta muestra existencias y stock mínimo, y calcula su valor a partir de costos de entrada/salida solo cuando la cantidad reconstruida concilia con el stock actual.
- AquaConta no crea, edita ni elimina productos o movimientos de inventario.
- Cada colección se actualiza mediante upsert de identificadores estables. Los registros ausentes se marcan como eliminados solo cuando la colección se recuperó completa; si faltan análisis de costos de lotes, se conserva el último snapshot conocido y la ejecución se marca parcial.
- La fecha de sincronización se muestra para que el usuario identifique la antigüedad de las existencias.

## Reglas financieras

- Ingresos y gastos se registran por categoría y concepto.
- Registrar una operación no cambia automáticamente el saldo de caja o banco.
- Los cobros y pagos registran movimientos reales de dinero.
- Los pagos y cobros parciales reducen el saldo pendiente.
- El saldo disponible es saldo inicial más entradas menos salidas.
- El saldo inicial queda protegido después del primer movimiento.
- Los gastos generales se distribuyen en partes iguales entre ciclos activos en la fecha de asignación.
- Las distribuciones históricas se conservan y no se recalculan por cambios posteriores en ciclos activos.
- Las proyecciones financieras están fuera del alcance funcional actual; cualquier registro histórico se conserva, pero no se consulta ni se expone en la API.

## Informes financieros

- Estado de resultados por causación: ingresos, costos productivos, gastos operativos y financieros.
- Balance de situación: muestra efectivo, bancos, cartera, inventario valorizado cuando los movimientos concilian, cuentas por pagar, préstamos y patrimonio registrado. Se marca como incompleto cuando faltan activos fijos u otros componentes patrimoniales o no se puede conciliar el inventario.
- Flujo de efectivo: concilia saldo inicial, cobros, aportes, desembolsos de préstamos, pagos y saldo final; las transferencias entre cuentas propias no se cuentan como ingreso ni gasto.
- Indicadores disponibles se calculan únicamente con datos reales y se identifican cuando su base está incompleta.

## Perspectivas por ciclo

- Acumulado: desde siembra hasta fecha de corte.
- Mensual: actividad del mes calendario elegido.
- No se calculan ni muestran proyecciones en la versión actual.

## Simplicidad

La interfaz no expone códigos contables, planes de cuentas, débitos, créditos, libros mayores, periodos contables ni términos técnicos que el usuario no necesita para administrar su piscícola.
