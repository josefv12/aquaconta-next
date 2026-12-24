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


## Actualización de verificación — 2026-12-24 (continuación)

### Cambios implementados después del primer corte
- El resumen por ciclo expone explícitamente si los costos de Biofloc están completos y evita presentar una utilidad proyectada como definitiva cuando el origen informa costos incompletos.
- Se incorporó transferencia entre caja y banco. La operación genera una salida y una entrada vinculadas por descripción, sin crear ingreso ni gasto del negocio. El saldo disponible de la cuenta origen se valida para la fecha del traslado.
- La interfaz de caja incluye el formulario de traslado.
- La autenticación vuelve a comprobar en cada solicitud que el usuario siga activo y pertenezca a la empresa; el rol se toma de la membresía vigente en base de datos.
- CI del commit de seguridad `cbeea6c926898da60208395393a4673199d70cc0`: backend y frontend completados con éxito.
- Render API y frontend están ambos en estado `live` con ese mismo commit.

### Verificación adicional en Neon
- La base de datos `aquaconta`, branch `br-bitter-rice-bm9lr63f`, registra migraciones aplicadas hasta `0019).
- No se encontraron movimientos de caja huérfanos respecto de `financial_transactions`.
- No se encontraron transacciones con `paid_amount` negativo o superior al importe.
- Los movimientos sin `transaction_id` existentes no están identificados como traslados; por tanto, no se ha inventado ni reclasificado historial.
- Los saldos iniciales de caja y banco siguen sin configurar (ambos en cero y `opening_balance_configured=false`). Esto es un estado de configuración pendiente, no evidencia de que el saldo real del negocio sea cero. No se alteraron esos valores.

### Pendientes que siguen bloqueando el cierre
1. Informe histórico a fecha de corte: reconstruir CxC/CxP desde pagos fechados, y caja/banco desde movimientos fechados; no usar el `paid_amount` actual como si fuera el histórico.
2. Idempotencia persistida en base de datos para evitar cobros/pagos duplicados al reintentar una petición.
3. Anulación/reversión segura de transacciones y liquidaciones, sin borrar movimientos históricos.
4. Sincronización automática programada con Biofloc y tratamiento explícito de registros eliminados en origen.
5. Pruebas PostgreSQL de integración para los flujos anteriores y aislamiento multiempresa.
6. Configurar y comprobar los saldos iniciales reales con el usuario antes de considerarlos conciliados.

No se considera cerrada la auditoría: los cambios desplegados y los checks de integridad descritos arriba no sustituyen los pendientes de esta sección.


### Idempotencia de cobros y pagos — implementación
- Se agregó la migración `0020_simple_cash_settlement_idempotency.sql`: clave UUID opcional por movimiento y unicidad por empresa.
- La migración `0020` quedó aplicada y verificada en Neon.
- El endpoint de liquidaciones serializa los reintentos por empresa/clave y devuelve el movimiento previo cuando el contenido coincide; reutilizar la clave con datos distintos responde conflicto.
- La interfaz conserva la misma clave cuando el intento falla y la limpia después de una respuesta exitosa.
- CI del commit de reparación `c66299114c615211ba6342b229ae8382239b7c7e`: backend (pytest + compileall) y frontend (build) completados con éxito.
- La publicación de este commit en Render todavía no aparece confirmada; no usar la función hasta que API y frontend estén desplegados con el mismo commit.


### Resumen financiero con fecha de corte
- El endpoint `GET /api/v1/finance/summary` admite ahora `as_of=AAAA-MM-DD`.
- Para ese corte, reconstruye CxC/CxP a partir de liquidaciones registradas hasta la fecha, no del `paid_amount` actual.
- Caja/banco excluye movimientos posteriores al corte y respeta la fecha de vigencia del saldo inicial.
- Las asignaciones compartidas también se filtran por fecha del gasto.
- El endpoint devuelve una nota explícita: las transacciones canceladas se excluyen según su estado actual porque todavía no se guarda fecha de cancelación; por ello no se debe interpretar el reporte histórico como reconstrucción íntegra de cancelaciones retroactivas.
- Pruebas CI del commit `9bbfc3ba192edd2fca85a8eb233ca2819f2de23d`: backend (pytest y compileall) y frontend (build) exitosos.
- La API y el frontend todavía no muestran despliegues Render del nuevo commit en la última verificación; el cambio está en main y aprobado por CI, no certificado en producción.
