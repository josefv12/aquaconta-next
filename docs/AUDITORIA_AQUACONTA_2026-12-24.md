# Auditoría de AquaConta Next — 2026-12-24

## Alcance
Revisión del repositorio, backend, frontend, migraciones, Neon y despliegues Render. Esta auditoría no sustituye pruebas funcionales con datos de aceptación ni certifica saldos históricos que no estén respaldados por registros.

## Decisiones de arquitectura que deben conservarse
- AquaConta es el sistema financiero y Biofloc ERP es el sistema operativo/productivo.
- AquaConta no importa gastos de Biofloc ni los distribuye automáticamente.
- Los costos directos de producción se consultan desde Biofloc y se reconocen con control de integridad/completitud.
- Solo los gastos registrados en AquaConta y marcados explícitamente como compartidos se distribuyen entre ciclos.
- Los gastos asociados directamente a un ciclo no se distribuyen.
- Contabilidad por devengo, periodos calendario, caja y una cuenta bancaria.
- No agregar módulos legales ni tributarios.

## Correcciones aplicadas durante esta continuación
1. El endpoint de saldos iniciales ahora persiste `opening_balance_configured=TRUE` al crear o actualizar el saldo inicial y devuelve el indicador.
2. La ejecución de presupuestos ahora suma distribuciones publicadas cuyo origen es AQUACONTA y relaciona la categoría mediante el nombre almacenado en el registro fuente.
3. La distribución manual de gastos compartidos ahora valida que cada ciclo estuviera activo en la fecha del gasto, además de validar existencia y estanque.

## Hallazgos pendientes de corrección
### P0 — Integridad financiera
- Integrar costos directos de Biofloc en el resultado por ciclo, pero solo cuando el snapshot indique costos completos. Cuando no estén completos, mostrar estado incompleto y no presentar una utilidad como definitiva.
- Revisar saldos iniciales con pruebas de caja y banco antes/después de la fecha inicial, incluyendo saldo inicial cero.
- Separar indicadores de actividad mensual de saldos actuales; para informes históricos se necesita cálculo por fecha de corte.
- Construir el acumulado general de la empresa sin sumar dos veces las asignaciones compartidas.

### P1 — Operación y control
- Añadir transferencias entre caja y banco sin reconocer ingreso ni gasto.
- Añadir anulación/reversión controlada de transacciones y liquidaciones, con historial inmutable.
- Añadir idempotencia a cobros, pagos y registros que puedan reintentarse.
- Programar sincronización de Biofloc y mostrar antigüedad/estado de los datos.
- Definir tratamiento de registros eliminados o desactivados en el origen.
- Consolidar la arquitectura activa en el modelo financiero simple sin borrar datos antiguos antes de analizar dependencias.

### P1 — Pruebas
- Pruebas de integración con PostgreSQL para apertura de caja/banco, pagos parciales, reversiones, presupuestos, gastos compartidos y aislamiento por empresa.
- Pruebas de integración de costos Biofloc completos/incompletos y su impacto en resultado.
- Pruebas de informes mensuales e históricos con fechas de corte.
- Pruebas de sincronización repetida y de fallos parciales.

### P2 — Seguridad y UX
- Revocación de sesiones y comprobación de membresía activa en operaciones protegidas.
- Limitación de intentos de login.
- Registro de auditoría de cambios financieros.
- Revisar pantallas para diferenciar saldo actual, flujo del periodo, cuentas pendientes y resultado por devengo.

## Consultas de integridad realizadas
- No se detectaron lotes POSTED con importes que no conciliaran con sus asignaciones.
- No se detectaron más de un lote POSTED por registro fuente.
- No se detectaron transacciones con estados y paid_amount incompatibles en la consulta ejecutada.
- No se detectaron saldos negativos en caja/banco según movimientos registrados.
- Se detectó un ciclo activo sin proyección configurada.

## Criterio de cierre
No marcar AquaConta como terminado hasta que cada P0 tenga prueba automatizada y verificación en Neon/Render, los flujos P1 estén implementados o explícitamente descartados por decisión de producto, y la versión desplegada coincida con el commit aprobado de main.
