# Modelo financiero simple de AquaConta

AquaConta es una herramienta de gestión financiera para una piscícola. No requiere conocimientos de contabilidad y no expone códigos, plan de cuentas, débitos, créditos ni comprobantes contables al usuario.

## Conceptos visibles
- Ingresos y gastos por concepto/categoría.
- Cuentas por cobrar y por pagar mediante el estado de cada operación.
- Caja y banco como ubicaciones reales del dinero.
- Movimientos de dinero separados de ingresos y gastos reconocidos.
- Asociación opcional a ciclo y estanque.
- Categorías con nombres comprensibles y editables.

## Reglas
- Registrar un ingreso o gasto no cambia automáticamente el saldo de caja o banco.
- Al recibir o pagar dinero se registra un movimiento real de caja/banco.
- El saldo pendiente se calcula como importe original menos importe pagado/cobrado.
- Un movimiento parcial conserva el saldo restante.
- Las compras de inventario sincronizadas desde Biofloc no se convierten automáticamente en gastos: el consumo productivo debe seguir siendo informado por Biofloc.
- Los gastos generales se distribuyen entre ciclos activos por partes iguales y se conserva la distribución histórica.
- Los reportes separan resultado (ingresos menos costos/gastos reconocidos) y dinero disponible (caja/banco).
- Las perspectivas por ciclo son acumulada y mensual; no se muestran proyecciones.
- Los datos productivos siguen perteneciendo a Biofloc ERP.

## Compras e inventario de Biofloc
- Las compras de alimento, alevinos e insumos que se reflejan desde Biofloc no se reconocen como gasto de producción por el solo hecho de comprarse.
- La sincronización conserva el registro de compras y lo concilia por fecha, producto y subtotal con la transacción de AquaConta.
- El desembolso real permanece en el flujo de efectivo; el costo se reconoce en resultados cuando Biofloc informa el consumo conciliado por ciclo.
- El inventario físico sigue siendo propiedad y responsabilidad operativa de Biofloc. AquaConta sincroniza el historial inmutable de movimientos y tipos de movimiento; calcula su valor con los costos de entrada/salida y solo lo incorpora al balance cuando las cantidades reconstruidas concilian con el stock actual y todos los movimientos tienen costo. Si falta historial o costo, la valoración queda pendiente.

## Informes y límites de integridad
- El estado de resultados utiliza causación y no confunde ventas con recaudos ni gastos reconocidos con pagos.
- El flujo de efectivo se reconstruye con movimientos fechados y excluye transferencias internas del ingreso y gasto consolidado.
- El balance de situación muestra efectivo, cartera, inventario valorizado cuando concilia, cuentas por pagar, préstamos y patrimonio registrado. No se presenta como completo mientras falten valoraciones de inventario, activos fijos u otros componentes patrimoniales.
- Los resultados de rentabilidad quedan pendientes cuando los costos productivos de Biofloc no están conciliados.
- Las perspectivas por ciclo son acumulada y mensual; las proyecciones están fuera del alcance funcional actual.

## No incluido
No hay códigos contables, planes de cuentas, débitos/créditos, libros mayores ni obligaciones tributarias.
