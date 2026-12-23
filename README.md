# AquaConta Next

Sistema financiero y contable para la gestión de empresas piscícolas.

AquaConta Next es un proyecto nuevo, independiente de la implementación anterior. No reutiliza su código, esquema de base de datos ni despliegues.

## Principios del sistema

- AquaConta administra la información contable y financiera.
- Biofloc ERP es el sistema operativo/productivo de origen.
- La integración con Biofloc es unidireccional y de solo lectura.
- No se duplican inventarios ni procesos productivos de Biofloc ERP.
- No se incluyen módulos tributarios, DIAN ni facturación legal.
- Separación entre contabilidad por causación y movimientos de efectivo.
- Contabilidad de doble partida; comprobantes contabilizados inmutables y reversos auditables.
- Moneda COP, periodos calendario y zona horaria America/Bogota.
- Sin datos financieros ficticios ni transacciones de ejemplo en producción.

## Perspectivas financieras

Cada ciclo debe presentar:
1. Acumulado desde la siembra hasta la fecha de corte.
2. Resultado del mes seleccionado.
3. Proyección financiera desde la fecha de corte hasta la cosecha.

## Arquitectura prevista

- `backend/`: API y dominio financiero.
- `frontend/`: aplicación web y experiencia de usuario.
- `database/migrations/`: migraciones versionadas de PostgreSQL.
- `docs/`: decisiones de arquitectura, modelo contable e integración.
- `infra/`: configuración reproducible de despliegue, sin secretos.

## Propiedad de los datos

| Dominio | Sistema propietario |
|---|---|
| Ciclos, estanques, biometrías, mortalidad, alimentación, inventario y cosecha | Biofloc ERP |
| Comprobantes, cuentas, cartera, obligaciones, pagos, caja, bancos, préstamos y presupuestos | AquaConta Next |

La integración consulta Biofloc ERP y conserva una réplica de referencia para trazabilidad. AquaConta nunca escribe en Biofloc ERP.

## Desarrollo

El diseño técnico y funcional se documentará antes de introducir dependencias entre módulos. Las credenciales se administran exclusivamente mediante variables de entorno y gestores de secretos; nunca se versionan.
