# Continuación de auditoría AquaConta Next — 2026-12-24 08:52 COT

## Verificación de código, CI, Render y Neon

### Revisión de repositorio
- Repositorio: `josefv12/aquaconta-next`, rama `main`.
- Último commit revisado: `7298e1060d1c43e8d4d9a44d85f8b8bcb2b6ec66` — `test: verify cross-tenant financial document isolation`.
- GitHub Actions: run `51597743835`, ejecución 260, conclusión `success`.
- El cambio de prueba agrega dos empresas y un tercero asociado a la empresa B; intenta insertar un documento financiero de la empresa A que referencia al tercero de B y espera que PostgreSQL lo rechace.
- Alcance real de esta prueba: comprueba una restricción concreta de integridad entre empresas para `financial_documents.third_party_id`. No demuestra por sí sola aislamiento completo de todas las tablas, endpoints, listados, exportaciones o tareas de integración.

### Despliegue confirmado en Render
- API `aquaconta-next-api-v2`: deploy `dep-dcmi6f942hec73emfevg`, estado `live`, commit `7298e1060d1c43e8d4d9a44d85f8b8bcb2b6ec66`.
- Frontend `aquaconta-next-web-v2`: deploy `dep-dcmi6g6q1p3s73dcos90`, estado `live`, mismo commit.
- Ambos servicios están configurados para seguir la rama `main` y desplegar al recibir commits.
- El commit anterior `a58743a` quedó desactivado al reemplazarse por el nuevo despliegue.

### Estado real de Neon
Proyecto `aquaconta-next`, rama predeterminada `main`, base `aquaconta`.
Consulta de solo lectura ejecutada:
- Última migración: `0022`.
- Migraciones registradas: 22.
- Empresas: 1.
- Ejecuciones de sincronización Biofloc: 3.
- Registros de origen: 14.
- Documentos financieros: 0.
- Movimientos de caja: 7.
- Movimientos de reversión: 0.

No se crearon documentos, pagos, reversiones ni movimientos de prueba en la base de producción. La prueba de aislamiento se ejecutó en PostgreSQL efímero de CI, no en Neon.

## Hallazgos que siguen abiertos

1. **Aislamiento multiempresa:** ampliar pruebas PostgreSQL para relaciones de pagos, aplicaciones de pago, préstamos, movimientos de caja, presupuestos, asignaciones, ciclos/proyecciones, auditoría y registros de integración. La prueba actual solo cubre una relación de tercero-documento.
2. **Sincronización Biofloc programada:** no activar un cron global mientras la configuración de conexión sea global y no exista asociación inequívoca por empresa. Diseñar un registro de conexión por tenant, con credenciales protegidas, autorización de ejecución, bloqueo por empresa, idempotencia, límites de concurrencia y auditoría.
3. **Sincronización y tombstones:** probar sincronizaciones repetidas, cargas parciales/fallidas, colecciones vacías, paginación y eliminación de registros en origen. Nunca marcar todo como eliminado si una colección no se completó.
4. **Pruebas de negocio:** faltan pruebas integrales de pagos parciales, reversión, transferencia caja/banco, fecha de corte, presupuesto y gastos compartidos. CI exitoso y despliegue live no sustituyen estas pruebas.
5. **Pruebas autenticadas de producción:** no ejecutar escrituras sobre la información financiera real. Se requiere un usuario y datos de prueba aislados o un entorno staging con credenciales propias.
6. **Saldos iniciales reales:** siguen pendientes de conciliación con los importes reales aportados por el usuario. No inferirlos a partir de que el valor almacenado sea cero.
7. **Histórico de cancelaciones:** conservar fecha efectiva y actor de cancelación para que un informe `as_of` no cambie retrospectivamente según el estado actual.
8. **Cierre de auditoría:** el sistema no se declara terminado hasta cerrar las pruebas P0/P1 y verificar flujos de punta a punta.

## Próximo orden de trabajo
- Auditar las restricciones multiempresa de todas las claves foráneas compuestas y triggers de validación.
- Añadir pruebas PostgreSQL de aislamiento para las relaciones financieras restantes.
- Definir y probar la asociación empresa AquaConta ↔ conexión Biofloc antes de programar sincronización.
- Añadir pruebas de idempotencia, tombstones y recuperación ante fallos.
- Validar flujos financieros en entorno de pruebas y conciliar saldos iniciales reales con el usuario.

## Actualización posterior: protección de referencias multiempresa

La inspección de catálogo en Neon encontró referencias entre tablas con claves foráneas simples que no verificaban por sí mismas que ambos registros pertenecieran a la misma empresa. Se ejecutaron consultas de solo lectura para seis relaciones prioritarias; las seis devolvieron cero inconsistencias en los datos existentes.

Se creó la migración `0023_financial_tenant_reference_integrity.sql` para agregar validación de pertenencia a la misma empresa en:
- Reversiones y transacciones asociadas a movimientos de caja.
- Categorías de líneas presupuestarias y presupuestos.
- Ejecuciones de sincronización y registros de origen.
- Terceros asociados a préstamos.
- Pagos aplicados a documentos financieros.
- Cuentas contables de presupuestos y cuentas de caja.
- Relaciones padre-hijo del plan de cuentas.
- Categorías de transacciones financieras.
- Cuotas de préstamos y comprobantes referenciados por pagos.

Se amplió `backend/tests/test_postgres_migrations.py` para exigir las nuevas protecciones y probar intentos de cruce entre empresas en préstamos, registros de sincronización y reversiones de caja, además de la prueba anterior de documentos financieros.

### Estado de la migración 0023 al registrar esta actualización
- Commit de migración: `eaad45c6eac0b0f96966b74ed00c71a22a44d7cb`.
- Commit de pruebas: `3c808c393e17c47d941051dff6a821e3c087245e`.
- CI 262 (migración) y CI 263 (pruebas ampliadas): en ejecución en la última consulta.
- Neon producción: continúa en migración `0022`; la migración `0023` **no se ha aplicado**.
- Render producción: continúa desplegado en `7298e10`; los nuevos commits todavía no se han certificado ni desplegado.
- No se han alterado saldos, movimientos, préstamos ni documentos reales.

No aplicar la migración 0023 a Neon ni considerar desplegada la protección hasta que CI 263 termine correctamente. Si falla, corregir la causa y repetir CI antes de tocar producción.
