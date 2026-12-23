# Arquitectura de AquaConta Next

## Contexto

AquaConta Next es un producto nuevo. Su repositorio y base de datos no comparten código ni esquema con la implementación previa de AquaConta.

## Límites de dominio

### Biofloc ERP
Es propietario de estanques, lotes/ciclos productivos, alimentación, biometrías, mortalidad, inventario, cosechas y ventas operativas.

### AquaConta Next
Es propietario de comprobantes, cuentas contables, terceros financieros, cuentas por cobrar y pagar, pagos, caja, bancos, préstamos, presupuestos, asignaciones y reportes financieros.

## Integración

- Sentido único: Biofloc ERP → AquaConta Next.
- Identidades externas estables y trazabilidad de sincronización.
- Las credenciales de AquaConta en Biofloc tendrán permisos de lectura.
- Ninguna operación de AquaConta escribe en endpoints de Biofloc.
- La sincronización no convierte automáticamente cada evento operativo en efectivo.

## Principios contables

- Partida doble.
- Contabilidad por causación y flujo de efectivo como perspectivas separadas.
- Una venta a crédito crea ingreso y cuenta por cobrar; el efectivo solo cambia al aplicar el recaudo.
- Comprar inventario no equivale a consumirlo. El costo de producción se reconoce cuando el inventario se aplica/consume.
- Asientos contabilizados inmutables; las correcciones se realizan mediante reversos.
- No se crean transacciones ficticias en producción.

## Costos indirectos

Los gastos generales se asignan en partes iguales a los ciclos activos en la fecha de asignación, con ajuste de centavos y distribución histórica inmutable. Los costos directos asociados a un ciclo no vuelven a distribuirse. Los gastos de estanque se limitan a los ciclos activos de ese estanque.

## Perspectivas por ciclo

- Acumulado: desde siembra hasta fecha de corte.
- Mensual: actividad del mes calendario elegido.
- Proyectado: desde fecha de corte hasta cosecha, con supuestos visibles y separados de los valores reales.
