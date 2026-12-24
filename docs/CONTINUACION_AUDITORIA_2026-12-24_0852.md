# Continuación de auditoría AquaConta Next — 2026-12-24 08:52 COT

## Verificación de código, CI, Render y Neon

### Revisión de repositorio
- Repositorio: `josefv12/aquaconta-next`, rama `main`.
- Commit de referencia de producción antes de esta ronda: `7298e1060d1c43e8d4d9a44d85f8b8bcb2b6ec66`.
- GitHub Actions run 260: éxito; validó una referencia cruzada de tercero/documento entre dos empresas.
- El test del run 260 por sí solo no demuestra aislamiento completo de todas las tablas y operaciones.

### Despliegue confirmado en Render
- API `aquaconta-next-api-v2`: deploy `dep-dcmi6f942hec73emfevg`, estado `live`, commit `7298e1060d1c43e8d4d9a44d85f8b8bcb2b6ec66`.
- Frontend `aquaconta-next-web-v2`: deploy `dep-dcmi6g6q1p3s73dcos90`, estado `live`, mismo commit.
- Ambos servicios siguen la rama `main`. Los cambios recientes de migración y pruebas no modifican la aplicación web; la protección adicional reside en PostgreSQL.

### Estado real de Neon
Proyecto `aquaconta-next`, rama predeterminada `main`, base `aquaconta`.
Consulta de solo lectura anterior a la nueva migración:
- 1 empresa.
- 3 ejecuciones históricas de sincronización Biofloc.
- 14 registros de origen.
- 0 documentos financieros.
- 7 movimientos de caja.
- 0 movimientos de reversión.

No se crearon documentos, pagos, reversiones ni movimientos de prueba en la base de producción.

## Hallazgos y trabajo realizado

La inspección del catálogo detectó relaciones con claves foráneas simples que no garantizaban por sí solas que ambos registros pertenecieran a la misma empresa. Se ejecutaron consultas de solo lectura para las relaciones afectadas; todas devolvieron cero inconsistencias existentes.

Se creó `database/migrations/0023_financial_tenant_reference_integrity.sql` para reforzar:
- Reversiones y transacciones asociadas a movimientos de caja.
- Categorías y presupuestos en líneas presupuestarias nuevas y heredadas.
- Ejecuciones de sincronización y registros de origen.
- Terceros asociados a préstamos.
- Pagos aplicados a documentos financieros.
- Cuentas contables de presupuestos y cuentas de caja.
- Relaciones padre-hijo del plan de cuentas.
- Categorías de transacciones financieras.
- Cuotas de préstamos y comprobantes referenciados por pagos.

Se amplió `backend/tests/test_postgres_migrations.py` para ejecutar las 23 migraciones desde una base PostgreSQL vacía, comprobar la presencia de los nueve triggers y probar intentos de cruce entre empresas en documentos, préstamos, registros de sincronización y reversiones de caja.

### Verificación de CI
- CI 262 falló porque el commit de migración se ejecutó antes del commit que actualizaba el test de conteo de migraciones. El fallo fue exactamente el esperado: encontró 23 migraciones mientras el test aún exigía 22.
- CI 263, con el test actualizado, terminó **success**. Backend: pytest, PostgreSQL 17 desde cero y compileall aprobados. Frontend: build aprobado.
- No se ocultó ni se ignoró el fallo del run 262; se corrigió en el commit posterior y se volvió a ejecutar todo el CI.

### Aplicación y verificación en Neon
- Migración `0023` aplicada a la rama principal de Neon en una transacción.
- Consulta posterior confirmó `latest_migration=0023`, `migration_count=23` y nueve triggers `trg_tenant_*`.
- La migración no modifica importes, saldos, pagos, préstamos ni movimientos existentes; añade validaciones para futuras inserciones y actualizaciones.
- Los datos de producción no se usaron para pruebas negativas; esas pruebas corrieron en el PostgreSQL efímero de CI.

### Estado de Render tras la migración
- La versión de aplicación desplegada continúa siendo `7298e10` en API y frontend.
- No se necesita un cambio de frontend para activar los triggers SQL. La protección de base de datos ya está activa en Neon.
- No se afirma que Render esté desplegado con los commits documentales/migración mientras el registro de deploy no lo confirme.

## Pendientes de cierre

1. **Aislamiento multiempresa:** ampliar las pruebas a todas las rutas, listados, exportaciones, presupuestos, asignaciones, auditoría y operaciones de integración. Los triggers cubren referencias de base de datos seleccionadas; no sustituyen pruebas de autorización API.
2. **Sincronización Biofloc programada:** no activar un cron global mientras la configuración de conexión sea global y no exista asociación inequívoca por empresa. Diseñar un registro de conexión por tenant, con credenciales protegidas, autorización, bloqueo por empresa, idempotencia, límites de concurrencia y auditoría.
3. **Tombstones:** probar sincronizaciones repetidas, cargas parciales/fallidas, colecciones vacías, paginación y eliminación de registros en origen. Nunca marcar todo como eliminado si una colección no se completó.
4. **Pruebas de negocio:** pagos parciales, reversión, transferencia caja/banco, fecha de corte, presupuesto y gastos compartidos con datos de prueba aislados.
5. **Pruebas autenticadas:** completar pruebas funcionales sin escribir sobre los datos financieros reales.
6. **Saldos iniciales:** conciliar caja y banco con importes reales aportados por el usuario; no inferirlos a partir de un cero almacenado.
7. **Histórico de cancelaciones:** conservar fecha efectiva y actor para que los informes `as_of` no cambien retrospectivamente según el estado actual.
8. **Cierre:** no declarar AquaConta terminada hasta completar pruebas de negocio y sincronización de extremo a extremo.

La sincronización automática por empresa sigue siendo el siguiente bloque crítico. No se activará hasta resolver el mapeo seguro de credenciales y tenants.


## Actualización de cierre — 2026-12-24

### Migración 0024: historial de cancelaciones
- CI 278 terminó **success**: backend, pruebas PostgreSQL desde cero y frontend aprobados para el commit `750170e`.
- Migración `0024_financial_transaction_cancellation_history` aplicada en Neon mediante transacción.
- Neon verificado: última migración `0024`, 24 migraciones registradas.
- `financial_transactions` ahora conserva `cancelled_at` y `cancelled_by`.
- `audit_events_action_check` acepta `CANCELLED`, necesario para que el endpoint de cancelación pueda guardar el evento.
- Los informes por fecha de corte incluyen operaciones canceladas después de la fecha consultada y excluyen las canceladas antes o en esa fecha.
- En producción no había operaciones canceladas, por lo que no hubo registros históricos que reconstruir.

### Sincronización Biofloc
- Se agregó bloqueo asesor de PostgreSQL por empresa para impedir que dos snapshots concurrentes se marquen mutuamente registros como eliminados.
- Los registros con tombstone se excluyen de los conteos de estado.
- El frontend actualiza Biofloc automáticamente al abrir el módulo cuando la última sincronización tiene más de seis horas; si hay una ejecución activa reciente, espera. La acción manual permanece disponible.
- Se añadió una ruta interna protegida y un script para un futuro servicio programado.
- Se intentó crear un Render Cron en plan gratuito, pero Render rechazó el plan: los cron jobs requieren un plan pago. No se creó ningún servicio de pago ni se generó ningún cargo.
- La sincronización automática de fondo, sin que nadie abra la aplicación, queda pendiente de aprobación de un plan pago o de otra infraestructura programada. El refresco automático al abrir el módulo sí está implementado.

### Saldos iniciales
- Se corrigió la regla de backend: permite configurar por primera vez el saldo inicial después de movimientos existentes si la fecha inicial es igual o anterior al primer movimiento.
- Una vez configurado, no permite reescribir el saldo inicial si existen movimientos posteriores.
- Se verificó que las dos cuentas ya tenían `opening_balance=0.00` en Neon, pero `opening_balance_configured=false` y una fecha predeterminada posterior a los movimientos; por eso la aplicación no trataba el cero como saldo inicial confirmado.
- Siguiendo la aclaración del usuario, se confirmó el saldo inicial de caja y banco en COP 0.00, con fecha 2026-10-14 (primer día de movimientos), y `opening_balance_configured=true`.
- Verificación posterior en Neon: caja COP 50.000 y banco COP 48.055, calculados desde cero con los movimientos históricos existentes. No se modificó, duplicó ni eliminó ningún movimiento.

### Despliegues
- API Render: deploy `dep-dcmic6tckfvc73f7ltog`, commit `750170e`, estado `live`.
- Frontend Render: deploy `dep-dcmickjtqb8s738fhc6g`, commit `d81794f`, estado `live`.
- CI 279 terminó **success**: pruebas backend, migraciones PostgreSQL, compileall y build frontend aprobados.

### Pendientes que requieren decisión o infraestructura
1. La sincronización Biofloc desatendida cada seis horas requiere un programador externo; el plan gratuito de Render no admite Cron Jobs. El refresco al abrir el módulo ya está implementado.
2. Antes de habilitar varias empresas con conexiones Biofloc distintas, implementar credenciales y configuración por empresa. La ruta programada falla de forma segura si detecta más de una empresa propietaria activa.
3. Ejecutar pruebas autenticadas completas en staging con credenciales aisladas para pagos, préstamos, transferencias y reversos. No se hicieron escrituras de prueba sobre los datos reales de Neon.
4. Los saldos iniciales ya están configurados en cero desde 2026-10-14; no requieren más intervención.

No se añadieron módulos tributarios ni legales. No se alteraron importes, pagos, préstamos ni movimientos de producción durante esta ronda.


### Verificación final de despliegue
- CI 279: **success** para el commit `d81794f06981bea34c6999501acdaa0dac6abdb2`.
- API Render: deploy `dep-dcmic6tckfvc73f7ltog`, commit `750170e`, estado `live`.
- Frontend Render: deploy `dep-dcmickjtqb8s738fhc6g`, commit `d81794f`, estado `live`.
- Ambos servicios registraron eventos `deploy_ended` con resultado `succeeded`.


### Cierre de saldos iniciales — verificado en Neon
- Caja: saldo inicial COP 0.00, fecha 2026-10-14, configurado.
- Banco: saldo inicial COP 0.00, fecha 2026-10-14, configurado.
- La fecha corresponde al primer movimiento registrado de cada cuenta.
- Saldos reconstruidos tras la actualización: caja COP 50.000; banco COP 48.055.
- La actualización fue una transacción SQL sobre las dos cuentas, sin cambios a los siete movimientos históricos.


### Migración 0025 — conciliación de primera cuota del préstamo
- Se detectó que el pago histórico del préstamo de herramienta estaba guardado sin `installment_number`, aunque su fecha coincide exactamente con la primera fecha de pago.
- La fila se contrastó con el préstamo, el movimiento bancario de COP 51.945 y el gasto de intereses de COP 1.945. El capital pagado de COP 50.000 coincide con la reducción del saldo original de COP 100.000 a COP 50.000.
- Se creó y aplicó `0025_reconcile_legacy_simple_loan_payment_installment.sql`. La migración asignó `installment_number=1` y conservó el importe total, el capital, los intereses, la fecha y el movimiento bancario.
- Neon verificado: migración máxima `0025`, 25 migraciones; ningún pago de préstamo quedó sin número de cuota.
- El préstamo conserva capital pendiente COP 50.000 y dos cuotas originales; la primera queda identificada como pagada y solo resta la cuota 2, con vencimiento 2026-12-14.
- Se añadió una prueba para garantizar que, al reconocer la cuota 1 pagada, el cronograma reconstruya únicamente la cuota 2.
- CI 285 terminó **success**: backend pytest, PostgreSQL 17 con las 25 migraciones desde cero, compileall y frontend build aprobados.

### Conciliación de movimientos y datos
- Caja y banco siguen conciliando con COP 50.000 y COP 48.055 respectivamente, a partir de saldo inicial cero y siete movimientos.
- Las seis transacciones financieras conciliables con movimientos vinculados coinciden en su importe pagado. El gasto de intereses del préstamo se reconoce aparte como gasto financiero; su salida de caja está incluida en el movimiento único del pago total del préstamo, para no duplicar el efectivo.
- Consultas de integridad en Neon devolvieron cero movimientos huérfanos o cruzados entre empresas, cero reversos inválidos, cero claves de idempotencia duplicadas y cero inconsistencias de importes pagados.
- Los nueve triggers de integridad multiempresa siguen instalados.
- La sincronización Biofloc conserva 13 registros activos, cero tombstones y tres ejecuciones exitosas históricas.

### Pendientes reales al cierre
1. La sincronización desatendida cada seis horas requiere un programador externo. Render rechazó Cron Jobs en plan gratuito; no se contrató un plan ni se generó gasto. El refresco automático al abrir el módulo está disponible.
2. La ruta de sincronización programada está protegida y falla de forma segura si hay más de una empresa activa, porque las credenciales Biofloc todavía son globales. Si se habilita una segunda empresa, primero hay que separar credenciales y configuración por empresa.
3. Las pruebas autenticadas completas de pagos, préstamos, transferencias y reversos deben ejecutarse en staging con credenciales y datos aislados; no se hicieron escrituras de prueba en Neon producción.
4. No quedan saldos iniciales pendientes: caja y banco están configurados en cero desde 2026-10-14.

No se cambiaron importes de movimientos ni el saldo pendiente del préstamo durante la conciliación. No se desplegó código de aplicación nuevo en Render en esta última corrección; se aplicó la migración de datos en Neon y CI valida la historia completa de migraciones.


### Nota de conciliación del préstamo — importe real frente a cuota teórica
- Pago registrado: COP 51.945; desglose persistido: COP 50.000 de capital y COP 1.945 de intereses; saldo de capital posterior: COP 50.000.
- Con la tasa efectiva anual del 26% y dos cuotas fijas, la cuota matemática inicial teórica es aproximadamente COP 51.463,13. El pago histórico supera esa referencia en COP 481,87.
- No se modificó el pago real ni el saldo del préstamo para forzar la igualdad. El registro bancario y el movimiento de efectivo respaldan COP 51.945.
- Falta confirmar si la diferencia fue un abono extraordinario a capital o si COP 51.945 era el importe pactado de la primera cuota. Hasta aclararlo, se conserva el dato real y no se reescribe el cronograma histórico.


### Confirmación final del usuario — préstamo de herramienta
- El usuario confirmó expresamente la opción A: el pago total de COP 51.945 se desglosa en COP 50.000 de capital y COP 1.945 de intereses.
- Por tanto, el pago histórico y el saldo de capital en Neon ya son correctos; no se registra abono extraordinario adicional ni se altera el movimiento bancario.
- La diferencia de COP 481,87 respecto de la cuota matemática teórica no se incorpora al capital: la confirmación del usuario valida el desglose real A. El importe contractual teórico no reemplaza el valor efectivamente pagado.
- Verificación posterior de Neon: pago #1 COP 51.945, capital COP 50.000, interés COP 1.945, saldo pendiente COP 50.000; migración máxima 0025.
- Se cierra esta conciliación sin nueva migración ni cambios de datos.

### Estado de cierre de esta ronda
- Repositorio: rama main, commit documental de referencia anterior a esta nota `32b9c8713fbb7f7559dce35c99fb73ce99b66640`.
- CI 287: success para el commit `8488512805a8cb41bf1db58503902d00be0dfc62`; backend, PostgreSQL 17 y frontend ya quedaron validados en esa ejecución. CI 285 validó el conjunto de 25 migraciones y la prueba de cronograma del préstamo.
- Render: API deploy `dep-dcmic6tckfvc73f7ltog` live y frontend deploy `dep-dcmickjtqb8s738fhc6g` live; los dos eventos `deploy_ended` informan `succeeded`. Ambos servicios están en plan Free; no se ha contratado infraestructura adicional.
- Neon: migraciones 0021–0025 presentes; cuota y saldos verificados. No hay cambios de producción pendientes por esta conciliación.
- Limitaciones externas que no se pueden declarar resueltas por código solamente: (1) ejecución Biofloc desatendida cada seis horas requiere un scheduler externo/plan compatible; (2) credenciales Biofloc por empresa antes de activar múltiples tenants; (3) pruebas E2E autenticadas en staging requieren entorno y credenciales aisladas. Se mantienen explícitamente como dependencias, no como fallos ocultos ni como tareas completadas.
- No se ejecutaron escrituras ficticias en producción ni se añadieron módulos tributarios/legales.
