# Arquitectura de AquaConta Next

## Propósito

AquaConta Next es una herramienta de gestión financiera sencilla para una piscícola. El usuario no necesita conocimientos contables y no trabaja con códigos de cuentas, débitos, créditos ni comprobantes contables.

## Modelo de empresa y acceso

- Una instalación corresponde a una sola empresa.
- Se permiten varios usuarios de esa empresa con roles y permisos distintos.
- No existe selector ni creación de empresas adicionales desde la aplicación.
- `business_id` se conserva internamente como límite de integridad y propiedad de datos; no representa una funcionalidad multiempresa expuesta.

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
- El inventario se consulta mediante `/api/v1/productos/stock` y se conserva en AquaConta como snapshot de solo lectura (`inventory_stock`).
- AquaConta muestra existencias y stock mínimo, pero no crea, edita ni elimina productos o movimientos de inventario.
- Cada sincronización completa reemplaza lógicamente el snapshot por upsert de identificadores estables; los productos ausentes quedan marcados como eliminados en la fuente, sin borrar el historial.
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
- Balance de situación: muestra efectivo, bancos, cartera, cuentas por pagar y préstamos identificados. Se marca como incompleto mientras no exista valoración financiera de inventarios, activos fijos y patrimonio inicial.
- Flujo de efectivo: concilia saldo inicial, cobros, aportes, desembolsos de préstamos, pagos y saldo final; las transferencias entre cuentas propias no se cuentan como ingreso ni gasto.
- Indicadores disponibles se calculan únicamente con datos reales y se identifican cuando su base está incompleta.

## Perspectivas por ciclo

- Acumulado: desde siembra hasta fecha de corte.
- Mensual: actividad del mes calendario elegido.
- No se calculan ni muestran proyecciones en la versión actual.

## Simplicidad

La interfaz no expone códigos contables, planes de cuentas, débitos, créditos, libros mayores, periodos contables ni términos técnicos que el usuario no necesita para administrar su piscícola.
