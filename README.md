# AquaConta Next

Gestión financiera sencilla para empresas piscícolas. Diseñado para administrar ingresos, gastos, cartera, caja, bancos, préstamos y presupuestos sin conocimientos de contabilidad.

## Principios

- La interfaz utiliza conceptos cotidianos: ingresos, gastos, por cobrar, por pagar, caja, banco y saldo pendiente.
- No hay códigos contables, planes de cuentas, débitos, créditos ni comprobantes contables para el usuario.
- Registrar un ingreso o gasto no significa que el dinero ya entró o salió.
- Los cobros y pagos actualizan la disponibilidad real de caja o banco.
- Los movimientos pueden asociarse a un ciclo productivo y estanque.
- Los gastos generales se distribuyen por partes iguales entre ciclos activos.
- Biofloc ERP es propietario de los datos productivos y AquaConta los consulta mediante API de solo lectura.
- No se duplican inventarios ni procesos productivos de Biofloc ERP.
- No se incluyen módulos tributarios, DIAN ni facturación legal.
- Una sola empresa por instalación; varios usuarios pueden tener permisos sobre esa empresa.
- Moneda COP y zona horaria America/Bogota.
- No se crean saldos ni transacciones ficticias en producción.

## Perspectivas por ciclo

Cada ciclo presenta únicamente resultados reales:
1. **Acumulado:** desde la siembra hasta la fecha de corte.
2. **Mensual:** ingresos y gastos del mes calendario seleccionado.

Las proyecciones financieras están fuera del alcance funcional actual. Los datos históricos que pudieran existir se conservan en la base de datos, pero no se consultan ni se muestran en la aplicación.

## Módulos

- Resumen financiero.
- Ingresos y gastos.
- Cuentas por cobrar y por pagar.
- Caja y bancos.
- Terceros.
- Gastos compartidos.
- Préstamos.
- Presupuestos.
- Informes financieros: resultados por causación, balance de situación con componentes pendientes identificados y flujo de efectivo conciliado.
- Ciclos productivos sincronizados desde Biofloc ERP.

## Arquitectura

- `backend/`: API y reglas financieras.
- `frontend/`: aplicación web.
- `database/migrations/`: migraciones versionadas de PostgreSQL.
- `docs/`: arquitectura y decisiones del modelo financiero.

## Propiedad de los datos

| Dominio | Sistema propietario |
|---|---|
| Ciclos, estanques, biometrías, mortalidad, alimentación, inventario y cosecha | Biofloc ERP |
| Ingresos, gastos, cartera, caja, bancos, préstamos y presupuestos | AquaConta Next |

AquaConta consulta Biofloc ERP y conserva referencias de sincronización. Nunca escribe en Biofloc ERP.

## Operación y respaldos

Consulta [la guía de respaldos y recuperación](docs/OPERACION_RESPALDOS_RECUPERACION.md). El script manual de respaldo está en `scripts/backup-aquaconta.ps1`.

## Desarrollo y seguridad

Las credenciales se administran mediante variables de entorno y gestores de secretos; nunca se versionan.
