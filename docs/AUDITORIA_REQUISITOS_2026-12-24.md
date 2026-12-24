# Auditoría exhaustiva de requisitos — AquaConta Next
**Fecha:** 2026-12-24  
**Repositorio:** `josefv12/aquaconta-next`  
**Rama revisada:** `main`  
**Commit de referencia:** `809151fdec76b280bd2f02103360c1fe4f013c70`  
**Base de datos:** Neon PostgreSQL 17, proyecto `aquaconta-next`, rama principal `main`  
**Despliegue revisado:** API Render `dep-dcmic6tckfvc73f7ltog`; web `dep-dcmickjtqb8s738fhc6g`

## 1. Alcance y método

Se comparó el documento de requisitos entregado por el propietario con:
- Código del backend FastAPI y frontend React/TypeScript.
- Rutas y formularios activos, componentes sin uso y navegación.
- Las 25 migraciones PostgreSQL, restricciones, índices y triggers relevantes.
- Datos de producción consultados en Neon en modo lectura.
- Integración Biofloc ERP, su API y la última sincronización registrada.
- Pruebas automatizadas, workflow CI, estado de Render, métricas y logs disponibles.
- Configuración de proyecto Neon y ramas.

**Límite de la auditoría:** no se ejecutaron flujos autenticados de extremo a extremo en staging ni pruebas de escritura en producción. No se pudo consultar la protección de la rama GitHub porque la API devolvió 403 por permisos. Las conclusiones distinguen el código inspeccionado de los comportamientos que no se pudieron probar en ejecución.

## 2. Dictamen ejecutivo

**AquaConta Next tiene una base técnica real y desplegada, pero todavía no cumple el SRS como producto financiero piscícola terminado.** Autenticación básica, movimientos, cobros/pagos parciales, caja/banco, préstamos, presupuestos, gastos compartidos, ciclos sincronizados y proyecciones por ciclo existen. CI está verde y los dos servicios de Render aparecen live.

Sin embargo, hay brechas de severidad alta en el núcleo de negocio:
1. Los costos productivos de Biofloc no se integran como costos financieros reconocidos por ciclo.
2. La interfaz presenta resultados de ciclos aun cuando Biofloc declara que los costos están incompletos.
3. Los estados financieros completos y los indicadores solicitados no están implementados en la interfaz activa.
4. La bitácora de auditoría no cubre las tablas del modelo financiero simplificado que realmente usa la aplicación.
5. No existe un flujo de cosecha/venta financiero completo.
6. La relación entre movimientos, terceros y ciclos no tiene integridad suficiente.
7. La integración carece de ejecución desatendida y de configuración de credenciales por empresa.
8. Hay inconsistencias de asignación de gastos compartidos en los datos actuales.

**Conclusión:** no recomiendo considerar el sistema listo para decisiones de rentabilidad por ciclo ni para operar como sistema financiero completo hasta resolver los hallazgos P0 y P1.

## 3. Matriz de requisitos funcionales

| Requisito | Estado | Evidencia y brecha |
|---|---|---|
| RF-01 Panel financiero general | Parcial | Muestra ingresos, egresos, dinero disponible y resultado. No muestra activos corrientes, deuda total, capital de trabajo, cuentas por cobrar/pagar, ciclos activos, costos acumulados ni rentabilidad consolidada. El gráfico mensual es un placeholder. |
| RF-02 Gestión financiera por ciclo | Parcial / no confiable | Existe ficha por ciclo con acumulado, mes y proyección. Los resultados no incluyen automáticamente costos directos de Biofloc y no se oculta el resultado cuando el costo está incompleto. |
| RF-03 Bitácora mensual | Parcial | Hay historial de ingresos/gastos y filtro por mes. No hay filtros completos por cuenta, tercero, categoría y ciclo en la interfaz activa. El dinero disponible que acompaña a un mes consultado es el saldo actual, no necesariamente el saldo al cierre de ese mes. |
| RF-04 Ingresos, egresos y medios de pago | Parcial / bastante avanzado | Registra causación y cobros/pagos separados; admite pagos parciales; caja/banco y transferencias existen. No hay control de tercero normalizado ni ciclo validado. Las transferencias no tienen clave de idempotencia. |
| RF-05 Cuentas por cobrar y pagar | Parcial | Se modelan como transacciones de ingreso/gasto con pendiente y pagos parciales. Fecha de vencimiento y tercero son opcionales, no hay antigüedad de cartera ni estado vencido. |
| RF-06 Préstamos y deudas | Parcial | Capital, tasa E.A., número de cuotas, gracia diferida, cronograma y pago por cuota existen. No contempla los tipos de gracia solicitados (gracia total, solo capital, interés capitalizado); no presenta estado vencido y permite solicitar cuotas fuera de secuencia. |
| RF-07 Costos productivos e integración Biofloc | No cumple completamente | Se sincronizan lotes, compras, ventas y snapshots analíticos. El costo directo informado no se integra al resultado financiero; el usuario queda obligado a registrar de nuevo costos para que afecten la rentabilidad. |
| RF-08 Gastos generales y distribución | Parcial | Hay reparto igualitario y manual, con control de suma. Los datos actuales tienen una asignación reemplazada sin sucesor y un gasto compartido sin distribución publicada. |
| RF-09 Cosechas y ventas | Parcial / insuficiente | Biofloc se consulta y se sincroniza la colección de ventas, pero no existe un flujo activo de venta en AquaConta con kg, precio/kg, comprador, pago parcial y saldo. Las ventas sincronizadas no se convierten en cartera/ingreso financiero. |
| RF-10 Historial de ciclos | Parcial | Los lotes sincronizados se conservan y se muestran con su estado. Falta una ficha histórica completa con conciliación financiera y costos completos para cada ciclo. |
| RF-11 Estados financieros | No cumple | La interfaz activa no ofrece balance general completo ni estado de flujo de efectivo por periodo. El informe activo es un resumen de ingresos/gastos y resultados por ciclo. |
| RF-12 Indicadores financieros | No cumple | No se encontraron indicadores implementados de liquidez corriente, capital de trabajo, endeudamiento, márgenes, ROI del ciclo ni punto de equilibrio. Se muestra FCA desde Biofloc, pero no el conjunto financiero solicitado. |

## 4. Matriz de módulos propuestos

La navegación activa contiene 11 opciones: Resumen, Ciclos productivos, Movimientos, Cuentas por cobrar, Cuentas por pagar, Terceros, Gastos compartidos, Caja y bancos, Préstamos, Informes financieros y Presupuestos.

| Módulo propuesto | Estado |
|---|---|
| Panel financiero general | Parcial |
| Gestión de ciclos | Parcial |
| Ingresos y egresos | Implementado en versión simplificada |
| Caja y bancos | Implementado en versión simplificada |
| Cuentas por cobrar | Parcial |
| Cuentas por pagar | Parcial |
| Deudas y préstamos | Parcial |
| Costos productivos | Parcial; no integrados al resultado financiero |
| Cosechas y ventas | No hay flujo financiero específico |
| Estados financieros | No implementado en la interfaz activa |
| Indicadores financieros | No implementado |
| Historial de ciclos | Parcial, dentro de Ciclos productivos |
| Usuarios y permisos | Autenticación y roles básicos; administración de usuarios no implementada |

## 5. Hallazgos críticos (P0)

### P0-01 — El costo directo de Biofloc no entra en el resultado financiero del ciclo

**Archivos:** `backend/app/main.py`, funciones `_sync_biofloc_impl`, `cycle_financial_summary`; `frontend/src/App.tsx`, `BioflocCyclesPage` y `SimpleReportsPage`.

La sincronización guarda un snapshot `cycle_costs` que contiene datos como alimentación, biometrías, mortalidades, FCA y finanzas. Sin embargo, `cycle_financial_summary` calcula `production_cost` desde `financial_transactions` y categorías de AquaConta, más asignaciones compartidas. El costo directo de Biofloc se extrae para mostrarlo y para determinar si el costo está completo, pero no se incorpora al cálculo de costos del ciclo.

La interfaz dice expresamente que el costo directo de Biofloc es informativo y que no se suma a contabilidad hasta que se registre manualmente en AquaConta. Eso contradice RF-07 y el principio de no duplicar registros: el costo de alimento/insumos consumidos debe reconocerse desde la fuente productiva sin pedir una segunda captura manual.

**Efecto:** un ciclo puede mostrar costos y resultado inferiores a los reales. El sistema todavía no puede contestar de forma confiable cuánto cuesta producir la tilapia.

**Corrección de arquitectura recomendada:** implementar un puente de costos productivos con identificador de origen, versión/fecha de origen, lote, categoría, importe, estado de completitud e idempotencia. Reconocer el consumo como costo del ciclo sin volver a registrar el desembolso de compra como otro gasto. Separar claramente costo devengado de salida de efectivo.

### P0-02 — La interfaz presenta resultados de ciclos incompletos como cifras normales

**Archivos:** `backend/app/main.py`, `cycle_financial_summary`; `frontend/src/App.tsx`, `SimpleReportsPage` y `BioflocCyclesPage.financeCard`.

El backend devuelve `result_complete=false` y `result_unavailable_reason` cuando Biofloc no tiene costos completos. La interfaz no usa ese indicador al pintar el resultado acumulado ni mensual: muestra el valor calculado con los registros que sí conoce, sin advertir claramente que faltan costos.

En la proyección, el backend devuelve `projected_operating_result=null` cuando los costos están incompletos, pero `SimpleReportsPage` pasa ese valor por una función monetaria que convierte valores nulos/ausentes en cero. Si se guarda una proyección en esas condiciones, el usuario podría ver COP 0 como resultado proyectado en vez de “no disponible por costos incompletos”.

**Corrección:** no mostrar utilidad/margen como cifra definitiva cuando `result_complete=false`. Mostrar “resultado incompleto” y la causa; distinguir cero real de dato desconocido.

### P0-03 — El registro de auditoría no cubre el modelo financiero activo

**Evidencia:** migración `database/migrations/0008_audit_trail.sql`; catálogo de triggers en Neon.

La migración 0008 conecta `write_audit_event()` a tablas del modelo anterior: `third_parties`, `chart_accounts`, `cash_accounts`, `vouchers`, `financial_documents`, `payments`, `loans`, `budgets` y `expense_allocation_batches`.

En Neon no hay triggers de auditoría para las tablas activas `financial_transactions`, `simple_cash_movements`, `simple_loans`, `simple_loan_payments` ni `simple_cash_accounts`. La cancelación de una transacción crea un evento manual, pero las inserciones y pagos normales no tienen esa cobertura.

La consulta de producción encontró eventos de auditoría para cuentas contables, cuentas de caja del modelo anterior y lotes de asignación; no encontró eventos para transacciones financieras simplificadas ni movimientos de caja simplificados.

**Efecto:** no se puede reconstruir de manera uniforme quién creó/cambió cada ingreso, gasto, pago, movimiento, préstamo o saldo inicial. Incumple RNF-06.

**Corrección:** añadir auditoría append-only a las tablas activas, establecer `app.user_id` y `app.request_id` en cada transacción de escritura y probar actor, antes/después y reversión. La auditoría de los detalles de asignación también debe quedar trazada.

### P0-04 — No están implementados el balance general ni los indicadores financieros requeridos

La interfaz activa `SimpleReportsPage` muestra ingresos reconocidos, egresos reconocidos, gastos compartidos, resultado y dinero disponible. No muestra activos corrientes, inventario/otros activos, patrimonio, pasivos completos, capital de trabajo ni balance general. Tampoco hay indicadores de liquidez, endeudamiento, margen bruto/neto, rentabilidad sobre inversión o punto de equilibrio.

Existen rutas y componentes del sistema contable anterior que calculan reportes desde comprobantes/partida doble, pero los componentes están marcados como no usados y la interfaz activa no consume esos reportes. No deben contarse como cumplimiento del SRS actual.

**Corrección:** diseñar el motor financiero simplificado para soportar activos, pasivos, patrimonio, resultados y flujos, manteniendo la interfaz cotidiana y sin exponer códigos contables al usuario.

## 6. Hallazgos altos (P1)

### P1-01 — El módulo de ventas no cierra el ciclo entre cosecha, venta y cartera

La sincronización solicita `/api/v1/ventas/` de Biofloc, pero la colección no aparece en los registros activos de la última sincronización. El código de AquaConta guarda las ventas sincronizadas, pero no las convierte en ingresos/cuentas por cobrar ni existe un formulario financiero con kilos, precio/kg, comprador, pago recibido y saldo pendiente.

En la base consultada no hay registros de ventas importados. La interfaz de movimientos solo permite capturar un importe y una descripción genérica.

### P1-02 — Gastos compartidos: anomalía histórica y distribución pendiente

Estado leído en Neon:
- Existe un gasto de energía de COP 50.000 del 2026-11-14 marcado como compartido, pero no tiene lote de asignación publicado.
- Existe un lote de asignación de COP 100.000 vinculado a un gasto del 2026-11-02 que está marcado `is_shared_expense=false`. Ese lote pasó de POSTED a REPLACED y no tiene sucesor. No existe actualmente una asignación POSTED asociada a ese gasto.

La consulta no permite determinar por qué se creó esa asignación histórica ni quién la reemplazó: los eventos de ese lote tienen `actor_user_id=NULL`.

**Acción recomendada:** revisar el gasto de COP 50.000 y decidir su distribución; investigar el historial del lote de COP 100.000. No borrar la fila ni reconstruir la distribución sin confirmación. La aplicación debe impedir que un gasto no marcado como compartido sea distribuido.

### P1-03 — Referencias a ciclos y terceros no normalizadas

`financial_transactions` almacena `cycle_external_id`, `tank_external_id` y `third_party_name` como texto. El formulario permite escribir el código de ciclo manualmente. No hay validación contra el último snapshot de Biofloc ni una relación normalizada con `third_parties`.

El módulo Terceros existe, pero el formulario activo de movimientos no selecciona un tercero registrado: guarda un nombre libre. Esto impide garantizar consistencia, agrupar cartera por cliente/proveedor y evitar variantes de escritura.

**Corrección:** selector de ciclo desde los lotes sincronizados, validación backend, referencia estable al ciclo externo y relación con tercero registrado. Mantener el nombre histórico como snapshot si se requiere conservar el texto original.

### P1-04 — Cuentas por cobrar/pagar carecen de vencimiento operativo

El modelo tiene `due_date`, pero el formulario lo deja opcional y no hay estado OVERDUE, antigüedad de cartera ni alertas. En los seis movimientos financieros existentes, ninguno tiene vencimiento ni tercero asociado.

**Corrección:** exigir vencimiento cuando la operación sea a crédito o permitir “sin vencimiento” de forma explícita; calcular vencido/no vencido sin alterar la fecha de origen y añadir reportes de antigüedad.

### P1-05 — Préstamos: falta estado vencido, tipos de gracia y control de secuencia

El modelo solo tiene una modalidad de gracia: no se paga durante la gracia y los intereses se difieren. No representa las modalidades solicitadas de gracia total, gracia de capital con intereses corrientes, interés acumulado o interés capitalizado. La tasa se captura como E.A.; no se modelan otras periodicidades.

El cronograma actual del préstamo de herramienta deja una segunda cuota con vencimiento 2026-12-14. A fecha de auditoría 2026-12-24, esa cuota está vencida, pero el estado del préstamo continúa ACTIVE y la UI muestra “Activo”.

El endpoint valida el importe exacto de la cuota seleccionada, pero no obliga a pagar la primera cuota pendiente antes de la siguiente. La interfaz permite pulsar pagar en cualquier cuota pendiente. Pagar fuera de orden puede cambiar el saldo y los intereses recalculados de forma no prevista.

**Corrección:** estados derivados VENCIDO/AL DÍA/PAGADO; tipos de gracia explícitos; periodicidad; política documentada para abonos extraordinarios y pagos anticipados; validación de secuencia o tratamiento formal de prepago y reamortización.

### P1-06 — Transferencias entre caja y banco no son idempotentes

`POST /api/v1/finance/cash-transfers` inserta dos movimientos (salida y entrada), pero no recibe ni persiste una clave de idempotencia ni un identificador común de transferencia. Si se reintenta la solicitud por timeout o doble clic, puede duplicarse el traslado.

Los movimientos se almacenan como INCOME/EXPENSE ordinarios y no tienen un `transfer_id` que los agrupe. Esto dificulta excluirlos de manera inequívoca de ingresos/gastos y de un futuro estado de flujo.

**Corrección:** identificador de transferencia, clave idempotente, dos lados atómicos y exclusión explícita de ingresos/egresos operativos.

### P1-07 — El resumen mensual muestra el saldo actual, no el saldo al cierre del mes

`SimpleReportsPage` llama a `/api/v1/finance/summary?month=AAAA-MM` sin `as_of`. El endpoint filtra ingresos/gastos por mes, pero calcula caja/banco con todos los movimientos hasta ahora. Al consultar un mes histórico, “Dinero disponible” sigue siendo el saldo actual, no el saldo de cierre de ese mes.

**Corrección:** definir claramente saldo actual versus saldo al cierre del periodo; para históricos enviar `as_of` como último día del mes seleccionado.

### P1-08 — Sincronización Biofloc: ejecución desatendida y reintento

No hay un Cron Job activo. El refresco automático ocurre al abrir Ciclos productivos cuando la última ejecución tiene más de seis horas. La API está en plan Free y el intento previo de crear un Cron Job en ese plan fue rechazado; la ejecución desatendida requiere scheduler externo o infraestructura compatible.

Además, el frontend calcula `stale` por antigüedad: una ejecución FAILED reciente no vuelve a intentarse hasta que transcurran seis horas. Un fallo debe permitir reintento controlado, con backoff y protección contra concurrencia.

La configuración Biofloc se lee de variables globales (`BIOFLOC_API_URL`, usuario y contraseña). El endpoint programado falla de forma segura si detecta más de una empresa propietaria activa. No habilitar multiempresa con conexiones distintas hasta implementar credenciales por tenant.

### P1-09 — El dashboard tiene controles sin acción y contenido fijo

En `App.tsx`:
- El selector de empresa no tiene `onClick`.
- Configuración y Centro de ayuda son botones sin acción.
- Buscar, Actividad y el filtro de fecha no ejecutan ninguna función.
- El gráfico “Movimiento de dinero” es un placeholder, no una gráfica histórica.
- La etiqueta “SIN MOVIMIENTOS REGISTRADOS” está escrita de forma fija, no depende de los datos.
- El panel solo tiene cuatro métricas, por debajo de RF-01.

**Corrección:** conectar los controles o retirarlos hasta que estén implementados; generar gráficas con datos reales; calcular estado del periodo dinámicamente.

### P1-10 — Administración de usuarios y selección de empresa no implementadas

La API tiene setup inicial, login y `/auth/me`; no se encontraron endpoints activos para crear usuarios, cambiar roles, desactivar usuarios, restablecer contraseña o administrar membresías. La base tiene una empresa, un usuario y un rol OWNER. El login elige una sola membresía (prioriza OWNER) y no hay selector funcional de empresa.

La autenticación y validación de membresía existen; la administración funcional solicitada por RF-13 no está terminada.

### P1-11 — Riesgo de recuperación y exposición de Neon

Metadatos de Neon consultados:
- `history_retention_seconds=21600` (6 horas).
- Rama principal `main`: `protected=false`.
- Lista de IP permitidas vacía; `block_public_connections=false`.
- Proyecto bajo suscripción Free.

No se encontró en el repositorio un procedimiento de backup/restauración ni evidencia de una prueba de restauración. No se debe asumir que el historial de seis horas sustituye una política de respaldo probada.

**Corrección:** verificar la retención y recuperación disponibles en el plan, establecer respaldos exportables y pruebas periódicas de restore; restringir acceso de red cuando la topología lo permita; proteger la rama productiva.

### P1-12 — Dos modelos financieros conviven en el mismo producto

El backend conserva rutas y tablas del modelo contable anterior (comprobantes, plan de cuentas, documentos, pagos, cuentas y periodos contables) además de las rutas simplificadas que usa la interfaz activa. En frontend hay componentes antiguos marcados con `void`, mientras que la navegación activa utiliza `SimpleFinancePage`, `SimpleCashPage`, `SimpleLoansPage` y `SimpleReportsPage`.

El modelo anterior no debe confundirse con cumplimiento de la interfaz simple. Mantener ambos modelos sin una política de deprecación crea riesgo de doble fuente de verdad, endpoints sobrantes y mantenimiento innecesario.

**Corrección:** documentar el modelo activo, bloquear o deprecar rutas antiguas no utilizadas tras verificar que no tengan consumidores, y mantener solo las estructuras necesarias para datos históricos/migraciones.

## 7. Estado de datos de producción consultados

La consulta de solo lectura encontró:
- 1 empresa, 1 usuario activo y 1 membresía OWNER.
- 6 transacciones financieras simplificadas: 2 ingresos y 4 gastos.
- 0 de esas 6 transacciones tiene ciclo asociado.
- 0 tiene fecha de vencimiento y 0 tiene tercero asociado.
- 7 movimientos de caja/banco.
- Saldos configurados desde cero el 2026-10-14: caja COP 50.000 y banco COP 48.055.
- 1 préstamo simplificado: capital original COP 100.000, capital pendiente COP 50.000, dos cuotas; la primera está registrada con COP 50.000 de capital y COP 1.945 de intereses.
- 1 ciclo sincronizado desde Biofloc; su snapshot financiero indica `costos_completos=false`, `gastos_directos_lote=0.00` y motivo `COSTOS_INCOMPLETOS_SIN_PRORRATEOS`.
- 3 compras sincronizadas; no hay registros activos de ventas en la última sincronización consultada.
- 0 proyecciones guardadas.
- 1 lote de asignación de gasto en estado REPLACED y sin sucesor; no hay lotes de asignación POSTED.
- Las 25 migraciones están registradas en Neon.

**Posible clasificación a confirmar:** existe un ingreso de COP 200.000 descrito como “capital de energia” y clasificado como “Otros ingresos”. Si representa aporte de capital del propietario y no ingreso operativo, está mal clasificado para el estado de resultados. No se modificó porque la descripción por sí sola no prueba la naturaleza de la operación.

## 8. Requisitos no funcionales

| Requisito | Estado | Observación |
|---|---|---|
| RNF-01 Autenticación | Parcial/implementado | Login JWT y validación de membresía por solicitud. |
| RNF-02 Hash seguro de contraseñas | Implementado | Bcrypt con factor 12. |
| RNF-03 Roles y permisos | Parcial | OWNER/ADMIN/ACCOUNTANT/VIEWER y protección de escritura; no hay administración de usuarios ni matriz de permisos en UI. |
| RNF-04 PostgreSQL | Implementado | Neon PostgreSQL 17. |
| RNF-05 Integridad financiera | Parcial | Hay constraints, idempotencia en cobros y reversos, triggers tenant. Faltan auditoría de modelo simple, idempotencia de transferencias y validaciones de ciclos. |
| RNF-06 Trazabilidad | No cumple | Triggers de auditoría no cubren las tablas financieras activas. |
| RNF-07 Responsive | Parcial | CSS responsive presente; no se ejecutó matriz de pruebas en dispositivos reales. |
| RNF-08 Sincronización confiable | Parcial | Upsert, bloqueo asesor y tombstones; no hay scheduler, reintento temprano de FAILED ni credenciales por empresa. |
| RNF-09 Copias y recuperación | No verificado / riesgo alto | Retención Neon reportada de 6h y sin restore drill documentado. |
| RNF-10 Consultas históricas | Parcial | Hay filtros mensuales, reversos y cancelación con fecha efectiva; saldo histórico del informe mensual no se calcula al cierre de mes. |
| RNF-11 Rendimiento | No verificado | No hay pruebas de carga. Las métricas HTTP de Render consultadas no devolvieron series suficientes para concluir rendimiento. |
| RNF-12 Saldos consistentes | Parcial | Saldos actuales conciliados; `cash_location` es texto y no una FK a cuenta; transferencias no idempotentes. |

## 9. Seguridad, infraestructura y pruebas

### Aspectos positivos verificados
- Passwords con bcrypt (12 rounds).
- JWT HS256 con secreto obligatorio de al menos 48 caracteres y TTL predeterminado de 12 horas.
- La API revalida usuario activo y membresía/rol en cada solicitud.
- CORS limitado al dominio frontend de Render.
- Nueve triggers de integridad multiempresa instalados.
- Migraciones 0001–0025 aplicadas.
- La sincronización Biofloc usa bloqueo asesor por empresa.
- CI 290 terminó SUCCESS: backend, compilación Python, pruebas PostgreSQL y build frontend aprobados.
- Los despliegues API y web aparecen LIVE y los eventos de deploy terminaron Succeeded.

### Riesgos y vacíos
- El token se guarda en `localStorage`; una vulnerabilidad XSS podría exponerlo. No se verificó CSP ni una política completa de cabeceras.
- No se encontró limitación de intentos de login/rate limiting.
- No hay endpoint de revocación de JWT ni recuperación/cambio de contraseña.
- Neon no tiene allowlist de IP configurada y las conexiones públicas no están bloqueadas.
- La rama Neon `main` no está protegida. La protección de GitHub no se pudo verificar por permisos.
- No se encontró `package-lock.json`, `pnpm-lock.yaml` ni `yarn.lock`; CI ejecuta `npm install`, no `npm ci`.
- El workflow ejecuta pruebas backend y build frontend, pero no pruebas de componentes frontend, Playwright/Cypress ni flujos HTTP E2E.
- Hay 37 funciones de prueba en `test_simple_finance_models.py`, además de pruebas de autenticación, reglas contables y migraciones. Muchas pruebas del modelo simple validan modelos/reglas o inspeccionan código fuente; no sustituyen pruebas de API con PostgreSQL y usuario autenticado.
- La consulta de logs de error/warning de Render en el intervalo disponible no devolvió filas; eso no equivale a una certificación de disponibilidad. Las métricas HTTP no aportaron series utilizables para un SLO.

## 10. Plan de corrección recomendado

### Fase 0 — Integridad y no mostrar resultados engañosos
1. Bloquear presentación de utilidad/margen cuando costos Biofloc estén incompletos.
2. Integrar costos consumidos desde Biofloc al motor financiero con trazabilidad e idempotencia, separando costo de consumo y salida de caja.
3. Conciliar el gasto compartido de COP 50.000 y conservar sin reactivar el lote histórico REPLACED de COP 100.000.
4. Añadir auditoría a todas las tablas del modelo financiero simplificado y a los detalles de distribución.
5. Confirmar clasificación del ingreso de COP 200.000 descrito como “capital de energia”.

### Fase 1 — Cerrar los flujos de negocio
6. Construir venta/cosecha con kg, precio/kg, cliente, fecha, cobro y cartera; integrar las ventas Biofloc sin duplicar.
7. Vincular transacciones a terceros registrados y ciclos seleccionados desde Biofloc.
8. Implementar vencimientos, cartera por antigüedad y alertas.
9. Completar préstamos: tipos de gracia, estados vencidos, prepago y orden de cuotas.
10. Implementar estados financieros e indicadores.
11. Completar panel general, gráficas y navegación; conectar o retirar controles inertes.
12. Implementar administración de usuarios y roles.

### Fase 2 — Integración y operación confiable
13. Programador externo para sincronización desatendida.
14. Reintentos seguros cuando una sincronización falla; comprobar completitud de cada colección antes de tombstones.
15. Credenciales y configuración Biofloc por empresa antes de habilitar multiempresa real.
16. Agregar identificador/idempotencia a transferencias.
17. Validar las referencias a ciclos y cuentas desde backend y base de datos.

### Fase 3 — Seguridad y calidad
18. Política de backup/restore con prueba de restauración.
19. Restringir acceso de Neon y proteger rama principal.
20. Agregar lockfile, npm ci, auditoría de dependencias y análisis estático.
21. Agregar pruebas de API, E2E autenticadas y pruebas financieras de extremo a extremo en staging.
22. Ejecutar pruebas responsive, accesibilidad y carga.

## 11. Qué se hizo durante esta auditoría

- Lectura del repositorio y comparación con el SRS.
- Consultas de solo lectura a Neon.
- Inspección de triggers, constraints, índices y migraciones.
- Inspección de la sincronización y endpoints de Biofloc ERP.
- Revisión de workflow CI y despliegues Render.
- Identificación y documentación de hallazgos.

Durante la auditoría inicial no se hicieron escrituras en Neon. En la fase de ejecución posterior sí se aplicaron migraciones de auditoría y se registró una distribución de gasto compartido documentada en el apartado 13. No se modificaron importes originales, pagos, saldos iniciales ni movimientos de caja.

## 12. Criterio de aceptación para declarar AquaConta terminada

AquaConta no debe declararse terminada hasta que:
- Costos productivos completos de Biofloc se integren una sola vez al ciclo y el sistema diferencie dato incompleto de cero.
- Los resultados por ciclo se concilien con transacciones, gastos compartidos y costos directos.
- Ventas, cartera y cobros se conecten sin duplicación.
- Caja, bancos, préstamos y movimientos tengan auditoría e idempotencia donde corresponde.
- Balance, flujo de efectivo e indicadores estén implementados y probados.
- Usuarios, roles, seguridad, backups y recuperación estén operativos.
- Los flujos críticos pasen pruebas E2E autenticadas en staging y el despliegue de producción se valide.

**Dictamen final:** AquaConta Next es una base funcional en desarrollo, no un sistema financiero completo todavía. La prioridad no es agregar más pantallas: es cerrar el motor de costos, integridad, auditoría y resultados para que las cifras que muestra sean confiables.


## 13. Ejecución de correcciones — 24 de diciembre de 2026

### 13.1 Correcciones aplicadas y verificadas en Neon
- Migración `0026_simple_finance_audit_coverage` aplicada: triggers de auditoría en `financial_transactions`, `simple_cash_movements`, `simple_cash_accounts`, `simple_loans` y `simple_loan_payments`.
- Migración `0027_expense_allocation_detail_audit` aplicada: auditoría también sobre `expense_allocations`, resolviendo el negocio mediante el lote de distribución.
- Las operaciones simplificadas principales establecen `app.user_id` y `app.request_id`; la reversión de movimientos también conserva contexto de actor.
- La interfaz distingue «Resultado de movimientos registrados» de rentabilidad productiva y muestra «Pendiente» cuando el costo del ciclo no está completo.
- El gasto compartido `pago energia` de COP 50.000 (14/11/2026) quedó distribuido y contabilizado como asignación: 100% al ciclo `LT-0000-20261014`, único ciclo activo en la fecha del gasto. Se conservó el movimiento original y se generó trazabilidad de INSERT/UPDATE del lote y del detalle.
- El análisis de gastos productivos sin asignar se amplió: son COP 130.000 en total (COP 30.000 de mano de obra del 30/10 y COP 100.000 de energía del 02/11). Ambos permanecen sin ciclo; el gasto de COP 100.000 no está marcado como compartido y no se reactivó su lote histórico REPLACED.
- La comprobación de integridad separa el acumulado histórico del mes seleccionado: los gastos no asignados de octubre/noviembre bloquean el acumulado, pero no bloquean por sí solos el resultado mensual de diciembre si el detalle de costos de ese mes concilia.
- El lote anterior de COP 100.000 para `pago recibo` sigue `REPLACED`; la transacción ya no está marcada como compartida. No se reactivó ni se duplicó.

### 13.2 Integración de costo consumido Biofloc
- Se identificó que AquaConta consultaba el endpoint analítico de Biofloc, pero no consultaba el endpoint dedicado `/api/v1/lotes/{id}/costos`. Se actualizó la sincronización para traer ambos y conservar el detalle de consumo.
- El motor financiero ahora valida que la suma del detalle coincida con `costo_directo_lote`, que las conciliaciones de inventario estén en cero, que alimento y alevinos tengan costo y que no existan costos manuales de producción potencialmente duplicados en AquaConta.
- Solo si las comprobaciones pasan se suma el costo Biofloc al acumulado y al mes correspondiente. La salida de caja no se inventa: el consumo se reconoce como costo productivo, separado del pago de compras.
- Consulta directa de la base Biofloc de producción para el lote 2:
  - Alimento consumido: COP 402.286,50 (114,939 kg).
  - Alevinos: COP 330.000,00.
  - Insumos Biofloc: COP 404.551,40.
  - Otros costos directos registrados: COP 0,00.
  - Costo directo calculado: COP 1.136.837,90.
  - Octubre: COP 449.465,50; noviembre: COP 285.421,20; diciembre: COP 401.951,20.
  - Conciliación de consumos Biofloc: bicarbonato 20,9400; melaza 151,2500; probiótico 0,3957; sal marina 29,6900. Las salidas de inventario coinciden con las aplicaciones (diferencia 0,0000 en los cuatro productos).
- Estos importes provienen de consumo/salidas de inventario, no del total de compras. La nueva lógica aún requiere CI, despliegue y una sincronización real posterior para confirmar que el snapshot llega a AquaConta y que el resultado se calcula con la respuesta del endpoint.

### 13.3 Ventas, cartera e indicadores de gestión
- Migración `0028_structured_fish_sale_quantity_price` aplicada: `financial_transactions` guarda `quantity_kg` y `unit_price_per_kg`, con restricción para que ambos sean positivos y el importe coincida con kilos × precio/kg.
- Se añadió la vista **Ventas**. Para la categoría `Venta de pescado`, el total se calcula en backend a partir de kilos y precio/kg; se conserva el vínculo al ciclo y al tercero, y la venta puede quedar pendiente para cobrarla después.
- Las vistas de cuentas por cobrar y pagar ahora muestran solo saldos abiertos/parciales, con vencimiento y marca de vencida. Los cobros parciales continúan registrándose como movimientos de caja/banco.
- Los informes consultan el resumen con `as_of` al último día del mes, de modo que caja y bancos históricos se calculen a la fecha del periodo, no con el saldo actual.
- Se agregó el indicador de capital de trabajo financiero: caja + bancos + cuentas por cobrar − cuentas por pagar. Se identifica expresamente que no incluye inventarios ni activos fijos.
- El resumen de préstamos calcula vencimientos y cuotas vencidas sin alterar el estado histórico almacenado; el pago ahora exige comenzar por la cuota pendiente más antigua.
- El informe lista los gastos productivos sin asignar y no los reparte automáticamente. El total identificado para la empresa es COP 130.000.

### 13.4 Estado de validación y pendientes
- La ejecución CI 337 terminó correctamente: build frontend, pruebas backend, migraciones PostgreSQL y compilación del backend. Incluye la captura estructurada de ventas, la vista de cartera, el resumen de préstamos y los controles de costos.
- El despliegue de Render todavía no refleja el código validado: la API continúa en el commit `750170e43014217dd766697ee055a064ee678fac` y la web en `d81794f06981bea34c6999501acdaa0dac6abdb2`. Aunque el servicio informa auto-deploy habilitado, no apareció un despliegue nuevo para los commits recientes. Por tanto, aún no se ha podido ejecutar una sincronización real de costos con la nueva lógica.
- La captura financiera de ventas ya permite kilos y precio/kg, y la cartera usa los movimientos simples. Sigue pendiente importar automáticamente las ventas operativas de Biofloc; el origen tenía 0 ventas sincronizadas y no informa si cada venta fue de contado o crédito.
- No se reclasificó el ingreso de COP 200.000 «capital de energia»: falta confirmar si fue aporte de capital o ingreso operativo.
- Los estados financieros completos y los indicadores adicionales (liquidez, endeudamiento, márgenes y punto de equilibrio) siguen pendientes. Ya se muestra vencimiento y estado vencido, pero faltan reportes de antigüedad por rangos. También siguen pendientes la idempotencia de traslados, administración de usuarios, backups/restore y pruebas E2E.

**Estado de esta ejecución:** se corrigió la protección de resultados incompletos, se amplió la auditoría, se distribuyó el gasto compartido confirmado y se incorporó la fuente de costos consumidos. AquaConta todavía no se declara terminado: falta desplegar la versión validada, ejecutar una sincronización real, conciliar los COP 130.000 sin asignar y cerrar los estados financieros y pruebas enumerados.


### 13.5 Conciliación confirmada de gastos compartidos (2026-12-24)
- El usuario confirmó que los gastos de COP 30.000 (mano de obra, 2026-10-30) y COP 100.000 (energía, 2026-11-02) son generales y deben distribuirse.
- La consulta de lotes Biofloc mostró un solo lote activo en ambas fechas: `LT-0000-20261014`, estanque `2`. Por la regla de reparto igualitario, la asignación histórica es 100% a ese lote en ambos casos.
- Se actualizaron ambos movimientos para marcar `is_shared_expense=true`, sin cambiar importe, fecha, categoría ni estado de pago.
- Se creó y contabilizó un lote de distribución EQUAL para COP 30.000 y otro para COP 100.000. El segundo enlaza con `supersedes_batch_id` al lote histórico `REPLACED`, preservándolo sin reactivarlo ni borrarlo.
- El gasto de energía de COP 50.000 del 2026-11-14 ya tenía distribución POSTED del 100% al mismo lote.
- Verificación posterior: los tres gastos están marcados como compartidos, sus asignaciones POSTED suman COP 180.000 y la consulta de gastos productivos sin asignar devuelve 0 movimientos / COP 0. Se generaron eventos de auditoría para las actualizaciones de movimientos, inserciones de lotes/detalles y contabilización, con actor y request_id.
- La distribución resuelve la conciliación de gastos compartidos; no certifica por sí sola la rentabilidad completa del ciclo.

### 13.6 Despliegue y sincronización de costos
- CI 340 (commit `5f56857e1ab99d93292179a9f7be86fa50067a91`) terminó correctamente.
- Render API y web AquaConta muestran deploy `LIVE` en ese commit. El backend de Biofloc también muestra deploy `LIVE` en `0a21ac73061e30e5238477ae54453e476a11dd1a`.
- La última sincronización registrada en Neon sigue siendo 2026-12-24 12:04 UTC, anterior a la confirmación de despliegue de la ruta de costos de Biofloc. El snapshot actual de `cycle_costs` no contiene `cost_detail`. Por tanto, falta ejecutar una sincronización posterior y validar el detalle de costos consumidos y su conciliación antes de habilitar rentabilidad definitiva.
- Se corrigió la página de ciclos para forzar una sincronización cuando falta `cost_detail`, aunque la última sincronización tenga menos de seis horas. También se añadió la vista de consumos valorizados y conciliación de inventario.
- CI 344 terminó correctamente en el commit `4f538deac516642bcaeba00d6000142b12e5afef` (backend y frontend). La ejecución 343 había fallado por tipos faltantes en el detalle; esos tipos se corrigieron y 344 pasó.
- A la última comprobación, Render API/web seguían en el deploy `5f56857e1ab99d93292179a9f7be86fa50067a91`, anterior al commit 4f538de. No se declara desplegada la nueva sincronización automática ni la tabla de costos hasta que Render publique ese commit.


### 13.7 Revalidación posterior — 24/12/2026 (CI 345 y producción)
- GitHub Actions CI 345 terminó `SUCCESS` en `5960b2d249f938a496e075eec176a59fe44b86cd`. Este commit actualiza documentación; la validación de código de la sincronización y la vista de costos corresponde a CI 344, `4f538deac516642bcaeba00d6000142b12e5afef`, también `SUCCESS`.
- La configuración consultada de Render confirma `autoDeploy=yes`, rama `main`, disparador `commit` para API y web. Sin embargo, al 24/12/2026, los despliegues LIVE más recientes siguen en `5f56857e1ab99d93292179a9f7be86fa50067a91`. No se ejecutó un despliegue manual: los servicios tienen auto-deploy habilitado y el push debe producirlo; hay que investigar por qué el webhook/auto-deploy no ha publicado los commits posteriores.
- La última ejecución de sincronización en Neon sigue siendo `2026-12-24 12:04:39 UTC`, estado `SUCCEEDED`, con 13 registros leídos/escritos. No existe una ejecución posterior. El registro `BIOFLOC_ERP/cycle_costs` sigue fechado `12:05:20 UTC`; su payload no contiene `cost_detail` y reporta `costos_completos=false`, `gastos_directos_lote=0.00` y motivo `COSTOS_INCOMPLETOS_SIN_PRORRATEOS`. Por ello, el costo consumido calculado en Biofloc no está aún verificado dentro de AquaConta y no se debe presentar utilidad productiva definitiva.
- La tabla productiva actual en Neon conserva los registros de origen en `integration_source_records`; el detalle no se almacena en una tabla `cycle_costs` independiente. La última consulta encontró registros BIOFLOC_ERP de `lots`, `expense_categories`, `purchases` y `cycle_costs`.
- Los gastos compartidos confirmados ya están conciliados: COP 30.000 + COP 100.000 + COP 50.000 = COP 180.000 asignados y POSTED al único ciclo activo de las fechas respectivas. La consulta previa de gastos productivos sin asignar devolvió cero movimientos y COP 0.
- La revalidación no cierra el producto. Bloqueantes actuales: (1) publicar en Render el commit validado, (2) ejecutar sincronización autenticada posterior al despliegue y verificar `cost_detail` e importes conciliados, (3) cerrar balance/flujo/indicadores y ventas Biofloc con cobros, (4) pruebas E2E autenticadas, (5) respaldo y prueba de restauración, (6) resolver decisiones de negocio pendientes sin inferirlas, incluida la naturaleza del movimiento de COP 200.000 «capital de energia».


---

## Continuación de auditoría — 24/12/2026 (11:50 COT)

### Cambios implementados en esta continuación

- **Selección multiempresa en autenticación:** el login ya no toma silenciosamente la primera membresía. Si un usuario pertenece a varias empresas, exige seleccionar una.
- **Cambio de empresa:** se añadió el endpoint autenticado `POST /api/v1/auth/switch-business`; `/auth/me` y el login devuelven las empresas a las que pertenece el usuario.
- **Creación de empresa adicional:** se añadió `POST /api/v1/businesses`, restringido al propietario. Crea la empresa y la membresía OWNER dentro de la misma transacción y registra eventos de auditoría para ambas entidades.
- **Traslados de caja/banco idempotentes:** ahora exigen `idempotency_key`, generan claves distintas y deterministas para las dos piernas del traslado, serializan reintentos concurrentes con advisory lock y devuelven el traslado existente si se repite la misma solicitud. Reutilizar la clave con datos distintos responde 409.
- **Alcance de Biofloc por empresa:** la sincronización manual y programada quedan limitadas a una empresa. Se puede fijar `BIOFLOC_AQUACONTA_BUSINESS_ID`; si no se configura, el sistema solo permite la integración cuando existe una única empresa propietaria activa. Así se evita copiar el mismo ERP productivo a empresas distintas por usar credenciales globales.
- **Corrección en Biofloc ERP:** el servicio de costos separa `biofloc_insumos` de `otros_costos_directos` para que el desglose no muestre dos veces los insumos Biofloc. El indicador de gastos del estanque no asignados ahora excluye los gastos ya vinculados a un lote. Commit `dcb9858cfded60b162f865133207dd14033fb41b`, despliegue Render LIVE.

### Validación multiempresa y datos reales

- Neon mantiene aplicadas las migraciones hasta `0028`; esta continuación no requiere una migración adicional.
- En producción existe una empresa y una membresía propietaria. Por tanto, el aislamiento entre dos empresas no puede declararse probado con dos empresas reales de producción.
- La migración smoke test de CI crea dos empresas de prueba y comprueba que referencias cruzadas entre empresas en documentos, préstamos, sincronizaciones y reversiones de caja sean rechazadas. También existen triggers de integridad de tenant para las tablas financieras críticas.
- El nuevo flujo de selección/cambio/creación de empresa está implementado en código, pero aún necesita despliegue y prueba E2E autenticada con una segunda empresa real o de prueba.
- La sincronización programada de Biofloc usa credenciales globales; por eso permanece deliberadamente cerrada para varias empresas si no se define `BIOFLOC_AQUACONTA_BUSINESS_ID`. La integración multiempresa con credenciales independientes por empresa todavía no existe.

### Conciliación financiera consultada en Neon

- Caja: **$50.000**.
- Banco: **$48.055**.
- Disponible combinado por movimientos: **$98.055**.
- Hay una cuenta por cobrar parcial de $30.000 con $10.000 recibidos y $20.000 pendientes.
- Hay mano de obra de $30.000 con $10.000 pagados y $20.000 pendientes.
- El movimiento de **$200.000 «capital de energia»** permanece registrado como ingreso de otra categoría. No se reclasificó: falta confirmar si fue aporte de capital, ingreso operativo u otra naturaleza.
- No hay comprobantes de partida doble POSTED en la base actual; por tanto, el motor de comprobantes no es la fuente de los saldos operativos y no debe presentarse como balance general completo.

### Despliegue y CI al corte de esta revisión

- La API de AquaConta está desplegada en el commit `f6a126a`; incluye la sincronización forzada de detalle de costos.
- El despliegue web de ese commit falló por un error TypeScript en el nuevo selector multiempresa. Se corrigió en `030e9df`; falta que el CI y el build de Render validen esa corrección y los commits posteriores.
- El CI del commit `f6a126a` tuvo backend exitoso, pero frontend fallido. No se debe marcar la versión multiempresa como desplegada hasta que el CI y ambos servicios estén LIVE en el mismo commit.
- El último registro de sincronización anterior al despliegue nuevo seguía sin `cost_detail`. Falta abrir AquaConta con sesión autenticada y entrar a **Ciclos productivos** para disparar la sincronización forzada y comprobar que el detalle recibido concilie con inventario.

### Respaldo y recuperación

- El proyecto Neon está en el plan Free y tiene una ventana de recuperación PITR de **6 horas**.
- No hay snapshots manuales ni calendario de snapshots configurado.
- No se ha ejecutado una restauración de prueba. No se puede declarar probado el plan de recuperación.
- La política de retención y el destino de respaldos externos siguen pendientes de aprobación; no se modificó la configuración de retención sin una decisión explícita.

### Bloqueos que permanecen

1. Validar el CI y desplegar API y web en el mismo commit corregido.
2. Ejecutar la sincronización autenticada de Biofloc y comprobar `cost_detail`, detalle por categoría y conciliación con inventario.
3. Confirmar la naturaleza del movimiento de $200.000 antes de reclasificarlo.
4. Probar selección, cambio y creación de empresa con una segunda empresa sin mezclar datos.
5. Definir credenciales Biofloc por empresa o fijar el negocio autorizado mediante `BIOFLOC_AQUACONTA_BUSINESS_ID`.
6. Aprobar una política de respaldos y completar una restauración de prueba.
7. Completar pruebas E2E autenticadas; el CI actual cubre pruebas backend, migraciones y compilación frontend, no un recorrido E2E de usuario completo.


---

## Cierre de despliegue — 24/12/2026 (11:55 COT)

### CI y producción

- CI **365**: SUCCESS. Backend: **64 pruebas aprobadas**; compilación Python aprobada. Frontend: `tsc -b` y `vite build` aprobados.
- AquaConta API y Web están **LIVE** en Render, ambos en el commit `0ed7d8d`.
- La API respondió `GET /api/v1/health` con HTTP 200 después del despliegue.
- La variable `BIOFLOC_AQUACONTA_BUSINESS_ID` quedó configurada en el servicio API para vincular las credenciales globales de Biofloc con la empresa productiva actual.
- Biofloc ERP está LIVE con el commit `dcb9858`, que corrige el desglose de costos para no duplicar insumos Biofloc y excluye del indicador de gastos no asignados los gastos ya vinculados a lotes.
- Neon conserva las migraciones `0026`, `0027` y `0028`; no hubo cambios de esquema ni escrituras sobre movimientos históricos en esta continuación.

### Validación que aún depende de una sesión autenticada

El despliegue no equivale a una sincronización de negocio. El último registro de integración anterior al despliegue de esta versión seguía sin `cost_detail`. La nueva API ya está publicada y la vista de Ciclos productivos fuerza una sincronización cuando detecta que falta el detalle. Falta abrir la aplicación con una sesión válida y entrar a **Ciclos productivos**; después se debe comprobar el detalle recibido, su suma contra el costo directo y la conciliación de inventario.

### Dictamen actualizado

El código y los dos despliegues de AquaConta quedaron publicados y el CI está aprobado. La integridad de movimientos, la selección de empresa, la creación de empresas y la idempotencia de traslados cuentan con pruebas backend o de compilación. No se declara cerrada la auditoría integral hasta completar la sincronización autenticada, confirmar el movimiento de $200.000, ejecutar una restauración de respaldo y probar la gestión de usuarios/E2E con una segunda empresa.


### Addendum — respaldo y restauración verificados (24/12/2026, 11:56 COT)

- Se creó el snapshot manual `aquaconta-restore-validation-2026-12-24` desde la rama productiva.
- Se restauró en una rama separada de prueba, sin reemplazar ni modificar la rama productiva.
- La comparación entre producción y restauración coincidió en: 1 empresa, 1 membresía, 6 movimientos financieros, 7 movimientos de caja/banco, 1 préstamo, 1 pago de préstamo, 16 registros de integración, 52 eventos de auditoría y 28 migraciones.
- La restauración se considera **probada** para esta copia.
- El snapshot temporal vence el **31/12/2026 a las 17:00 UTC**.
- Sigue sin existir una programación automática de snapshots y PITR permanece en 6 horas. La copia manual no sustituye una política continua de respaldos.
