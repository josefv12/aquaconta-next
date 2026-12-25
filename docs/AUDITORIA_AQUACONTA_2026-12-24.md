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


## Cierre de verificación de despliegue — 2026-12-24 08:35 COT

Esta sección actualiza los estados anteriores cuando exista contradicción. No elimina las limitaciones funcionales documentadas.

### CI y producción
- Commit verificado: `a58743a7a6ac350dbd66d3e2661615f084aa8817`.
- GitHub Actions run `51595173182` (run 243): **success**. Backend: pytest y compileall exitosos. Frontend: npm install y build exitosos.
- Render API `aquaconta-next-api-v2`: deploy `dep-dcmht87lot8c739rvr0g`, estado `live`, commit `a58743a...`.
- Render frontend `aquaconta-next-web-v2`: deploy `dep-dcmht8u1egvs73ehaqd0`, estado `live`, mismo commit.
- Los logs de Render confirman arranque de API y respuestas HTTP 200 repetidas en `/api/v1/health`.

### Reversiones de movimientos de caja
- Migración `0021_simple_cash_movement_reversals.sql` aplicada en Neon.
- Se verificaron la FK `reversal_of_movement_id`, el CHECK que exige importes negativos solo para reversiones, y el índice único parcial por empresa y movimiento original.
- El endpoint crea un movimiento contrario, mantiene el original, actualiza el importe liquidado y registra evento de auditoría. Usa bloqueo de fila y clave de idempotencia.
- La interfaz permite iniciar la reversión desde el historial, exige motivo y fecha, y etiqueta el movimiento contrario.
- El historial de movimientos devuelve ahora `reversal_of_movement_id`.
- No se han ejecutado reversiones sobre datos reales. Neon reporta 0 movimientos de reversión; esto es correcto y evita inventar actividad.

### Estado de sincronización Biofloc
- La sincronización disponible sigue siendo manual y autenticada por usuario en `POST /api/v1/integrations/biofloc/sync`.
- Render tiene configuradas las variables de conexión Biofloc, pero no existe aún un proceso programado verificado.
- No se creó un Cron Job: la sincronización actual está ligada a identidad y membresía de una empresa, y una tarea global no debe reutilizar credenciales de una empresa en otras sin resolver primero el vínculo empresa-AquaConta / cuenta-Biofloc y su aislamiento.
- En el corte de Neon existen 3 ejecuciones de sincronización históricas y 1 empresa. No se alteraron esos datos.

### Pendientes de cierre funcional
1. Diseñar y probar sincronización programada segura por empresa, con mapeo explícito de credenciales/tenant y tratamiento de registros borrados en origen.
2. Añadir pruebas de integración reales contra PostgreSQL para pagos, reversiones, transferencias, fecha de corte y aislamiento multiempresa; el CI actual valida pytest, compilación y build, pero no acredita por sí solo esos escenarios end-to-end.
3. Completar pruebas autenticadas de humo sobre flujos financieros en producción. El health check HTTP 200 no sustituye pruebas de negocio.
4. Configurar y conciliar saldos iniciales reales de caja y banco con el usuario. Los importes no deben inventarse ni cambiarse automáticamente.
5. Resolver la limitación del informe histórico respecto de transacciones canceladas: se excluyen por estado actual porque aún no se conserva fecha efectiva de cancelación.

**Conclusión:** el commit actual está aprobado por CI y desplegado en ambos servicios; las reversiones están implementadas, pero no probadas con una operación real. AquaConta no se declara completamente cerrada mientras sigan pendientes los puntos anteriores.


### Sincronización Biofloc — trazabilidad de registros eliminados
- Se añadió la migración `0022_biofloc_source_record_tombstones.sql`, aplicada en Neon.
- Cada registro sincronizado guarda el identificador de la ejecución que lo vio por última vez. Tras completar correctamente las colecciones completas del origen, los registros ausentes se marcan con `source_deleted_at`; no se eliminan físicamente.
- Si la sincronización falla antes de completar la carga, no se marcan registros como eliminados.
- Los ciclos y costos de origen marcados como eliminados dejan de aparecer en las consultas operativas y reportes actuales; el historial queda preservado.
- Se añadió prueba unitaria de la política de tombstones y una prueba PostgreSQL que aplica las migraciones a una base limpia.
- CI run `51597207085` (run 257) aprobó backend, migraciones PostgreSQL 17 y frontend.
- La sincronización automática programada continúa sin activarse. Las credenciales actuales son globales en Render y no existe aún una asociación de conexión Biofloc por empresa; programarla con esa configuración podría asignar datos del origen a la empresa equivocada. Se mantiene la sincronización manual autenticada hasta resolver el vínculo por tenant.


## Verificación y corrección adicional — 2026-12-25

### Hallazgo corregido: intereses de préstamos en informes históricos
- Se detectó que el pago de un préstamo registraba el gasto por intereses como una transacción financiera pagada, pero el movimiento de caja se guardaba por el total de capital + intereses sin vínculo a esa transacción.
- El resumen histórico a fecha de corte reconstruía CxP únicamente con movimientos vinculados a la transacción. Por eso, el gasto de intereses podía aparecer como pendiente en un corte histórico aunque el pago del préstamo ya se hubiera efectuado.
- Se agregó la migración `0029_link_loan_interest_financial_transaction.sql`, que incorpora un vínculo explícito desde el pago del préstamo a su transacción de intereses y hace backfill solo cuando existe una coincidencia única por empresa, descripción, fecha e importe.
- El endpoint de nuevos pagos ahora guarda ese vínculo. El resumen histórico usa el pago de intereses vinculado como respaldo cuando no existe un movimiento de caja directamente relacionado con la transacción de intereses. El movimiento de caja continúa registrando una sola salida por el total de capital + intereses, evitando duplicar el efectivo.
- La migración `0029` fue aplicada en Neon el 2026-12-25. El pago histórico de 2026-11-14 quedó enlazado a su gasto de intereses de COP 1.945; no se modificó el movimiento de caja por COP 51.945 ni el saldo del préstamo.
- Verificación SQL: 0 pagos de intereses sin vínculo; 0 fuentes con más de un lote de gastos compartidos en estado POSTED.

### Conciliación de caja y banco observada en Neon
- Caja: saldo inicial configurado COP 0, movimientos netos COP 50.000, saldo calculado COP 50.000.
- Banco: saldo inicial configurado COP 0, movimientos netos COP 48.055, saldo calculado COP 48.055.
- Los indicadores `opening_balance_configured` están en TRUE. Esto confirma la configuración técnica de saldo inicial cero, pero no certifica que COP 0 fuera el efectivo/banco real al 2026-10-14. La conciliación con extracto bancario y conteo de caja sigue pendiente de confirmación del propietario.
- No se alteraron saldos iniciales ni movimientos históricos.

### Estado de publicación y pruebas
- Se añadió prueba de esquema para la migración 0029 al smoke test PostgreSQL.
- El workflow CI del commit `31ed440777dbe21b98d611b8722e4a5ddeeb3f63` estaba en ejecución en el momento de esta nota; no se declara aprobado hasta verificar su resultado.
- Render debe confirmar el despliegue del commit que contiene la corrección antes de considerar disponible el arreglo para pagos futuros.
