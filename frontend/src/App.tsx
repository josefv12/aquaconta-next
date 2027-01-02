import {
  Activity,
  ArrowDownLeft,
  ArrowUpRight,
  BadgeDollarSign,
  BarChart3,
  Building2,
  ChevronDown,
  CircleHelp,
  CreditCard,
  Fish,
  LayoutDashboard,
  Landmark,
  Menu,
  Info,
  Package,
  LoaderCircle,
  RotateCcw,
  Wallet,
  Users,
} from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

function normalizeMoneyInput(input: string): string {
  const cleaned = input.replace(/[^0-9,]/g, "");
  const comma = cleaned.indexOf(",");
  if (comma < 0) return cleaned;
  const integer = cleaned.slice(0, comma);
  const decimals = cleaned.slice(comma + 1).replace(/,/g, "").slice(0, 2);
  return integer + (decimals.length || cleaned.endsWith(",") ? "." + decimals : "");
}

function formatMoneyInput(value: string): string {
  if (!value) return "";
  const [integerPart, decimalPart] = value.split(".");
  const grouped = integerPart.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return decimalPart !== undefined ? grouped + "," + decimalPart : grouped;
}

function MoneyInput({ value, onChange, min, max, required, readOnly, placeholder, className }: {
  value: string;
  onChange: (value: string) => void;
  min?: string;
  max?: string;
  required?: boolean;
  readOnly?: boolean;
  placeholder?: string;
  className?: string;
}) {
  return <input
    type="text"
    inputMode="decimal"
    autoComplete="off"
    className={className}
    value={formatMoneyInput(value)}
    onChange={event => onChange(normalizeMoneyInput(event.target.value))}
    min={min}
    max={max}
    required={required}
    readOnly={readOnly}
    placeholder={placeholder}
    aria-label="Valor en pesos colombianos"
  />;
}

function todayInBogota(): string {
  const parts = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Bogota", year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(new Date());
  const values = Object.fromEntries(parts.map(part => [part.type, part.value]));
  return `${values.year}-${values.month}-${values.day}`;
}

const navigation = [
  {
    label: "GENERAL",
    items: [{ name: "Resumen", icon: LayoutDashboard }, { name: "Ciclos activos", icon: Fish }, { name: "Ciclos productivos", icon: Fish }, { name: "Inventario", icon: Package }, { name: "Ventas", icon: Fish }],
  },
  {
    label: "FINANZAS",
    items: [
      { name: "Movimientos", icon: Activity },
      { name: "Cuentas por cobrar", icon: ArrowDownLeft },
      { name: "Cuentas por pagar", icon: ArrowUpRight },
      { name: "Terceros", icon: Users },
      { name: "Gastos compartidos", icon: Wallet },
      { name: "Caja y bancos", icon: Wallet },
      { name: "Préstamos", icon: CreditCard },
      { name: "Activos fijos", icon: Building2 },
    ],
  },
  {
    label: "ANÁLISIS",
    items: [{ name: "Informes financieros", icon: BarChart3 }, { name: "Presupuestos", icon: BadgeDollarSign }],
  },
];


type DashboardData = {
  income_recognized: string;
  expenses_recognized: string;
  receivable: string;
  payable: string;
  cash_balances: { cash_location: string; balance: string }[];
  period_cash_balances?: { cash_location: string; balance: string }[];
  cash?: { current_available: string; current_as_of: string; period_closing: string; period_as_of: string };
  assets?: { cash_and_banks: string; accounts_receivable: string; inventory_value: string | null; inventory_valuation_complete: boolean; known_current_assets: string | null };
  liabilities?: { accounts_payable: string; outstanding_loans: string; total_debt: string; current_loan_principal_due_12_months: string; current_liabilities: string };
  working_capital?: string | null;
  cycles?: { active_count: number; active: { code: string; tank_external_id?: number | null; sowing_date?: string | null; estimated_harvest_date?: string | null; state: string }[] };
  production?: { active_cycles_accumulated_cost: string; accumulated_costs_complete: boolean; monthly_biofloc_cost: string; monthly_costs_complete: boolean; unassigned_production_costs?: { id:string; transaction_date:string; description:string; amount:string; category_name:string; status:string; third_party_name:string|null }[] };
  period?: { month: string; cutoff: string; is_closed: boolean };
  current_as_of?: string;
  monthly_total_expenses?: string | null;
  monthly_operating_result?: string | null;
  monthly_costs_complete?: boolean;
  has_activity?: boolean;
  income?: string;
  production_cost?: string;
  operating_expenses?: string;
  financial_expenses?: string;
  operating_result?: string;
  net_result_after_financing?: string;
  cash_collections?: string;
  cash_owner_contributions?: string;
  cash_disbursements?: string;
  net_cash_flow?: string;
};

type AuthSession = {
  access_token: string;
  token_type: "bearer";
  user: { id: string; full_name: string; email: string; role: string };
  business: { id: string; name: string; currency: string; timezone: string };
};

function AuthPage({ onAuthenticated }: { onAuthenticated: (session: AuthSession) => void }) {
  const [mode, setMode] = useState<"login" | "setup">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [businessName, setBusinessName] = useState("");
  const [bootstrapToken, setBootstrapToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [setupAvailable, setSetupAvailable] = useState(false);

  useEffect(() => {
    fetch(`${import.meta.env.VITE_API_URL}/api/v1/auth/setup-status`)
      .then(response => response.json())
      .then(data => setSetupAvailable(Boolean(data.setup_required)))
      .catch(() => setSetupAvailable(false));
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const apiUrl = import.meta.env.VITE_API_URL;
      const response = await fetch(`${apiUrl}/api/v1/auth/${mode}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(mode === "login"
          ? { email, password }
          : { email, password, full_name: fullName, business_name: businessName, bootstrap_token: bootstrapToken }),
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(typeof data.detail === "string" ? data.detail : "No fue posible iniciar sesión.");
      }
      onAuthenticated(data as AuthSession);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Error de conexión.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-shell">
      <section className="auth-card">
        <div className="auth-brand"><div className="brand-mark"><Fish size={22} /></div><div><strong>aqua<span>conta</span></strong><small>FINANZAS PISCÍCOLAS</small></div></div>
        <div className="auth-heading">
          <div className="eyebrow"><span className="live-dot" /> ESPACIO FINANCIERO</div>
          <h1>{mode === "login" ? "Bienvenido de nuevo" : "Configura tu empresa"}</h1>
          <p>{mode === "login" ? "Ingresa para administrar las finanzas de tu operación." : "Crea el espacio empresarial y el usuario propietario de AquaConta."}</p>
        </div>
        <form className="auth-form" onSubmit={submit}>
          {mode === "setup" && <>
            <label>Nombre de la empresa<input value={businessName} onChange={e => setBusinessName(e.target.value)} placeholder="Nombre de tu empresa piscícola" minLength={2} maxLength={160} required /></label>
            <label>Nombre del propietario<input value={fullName} onChange={e => setFullName(e.target.value)} placeholder="Nombre completo" minLength={2} maxLength={120} required /></label>
            <label>Clave inicial de configuración<input value={bootstrapToken} onChange={e => setBootstrapToken(e.target.value)} placeholder="Clave de configuración de un solo uso" minLength={20} required /></label>
          </>}
          <label>Correo electrónico<input type="email" value={email} onChange={e => setEmail(e.target.value)} placeholder="correo@empresa.com" autoComplete="email" required /></label>
          <label>Contraseña<input type="password" value={password} onChange={e => setPassword(e.target.value)} placeholder={mode === "setup" ? "Mínimo 12 caracteres" : "Tu contraseña"} minLength={mode === "setup" ? 12 : 1} maxLength={72} autoComplete={mode === "setup" ? "new-password" : "current-password"} required /></label>
          {error && <div className="auth-error">{error}</div>}
          <button className="auth-submit" type="submit" disabled={busy}>{busy ? "Procesando…" : mode === "login" ? "Iniciar sesión" : "Crear empresa y propietario"}</button>
        </form>
        {setupAvailable && <button className="auth-switch" onClick={() => { setMode(mode === "login" ? "setup" : "login"); setError(""); }}>
          {mode === "login" ? "¿Primera vez? Configurar empresa" : "Ya tengo una cuenta · Iniciar sesión"}
        </button>}
        <div className="auth-security">Conexión protegida · COP · America/Bogota</div>
      </section>
    </main>
  );
}


type ThirdPartyRow = { id: string; party_type: string; legal_name: string; document_type: string | null; document_number: string | null; email: string | null; phone: string | null };

function ThirdPartiesPage({ token }: { token: string }) {
  const [rows,setRows]=useState<ThirdPartyRow[]>([]);
  const [showForm,setShowForm]=useState(false);
  const [partyType,setPartyType]=useState("BOTH");
  const [name,setName]=useState("");
  const [documentType,setDocumentType]=useState("");
  const [documentNumber,setDocumentNumber]=useState("");
  const [email,setEmail]=useState("");
  const [phone,setPhone]=useState("");
  const [error,setError]=useState("");
  const [saving,setSaving]=useState(false);
  const [loading,setLoading]=useState(true);
  async function load(){
    try{
      const response=await fetch(`${import.meta.env.VITE_API_URL}/api/v1/third-parties`,{headers:{Authorization:`Bearer ${token}`}});
      if(!response.ok)throw new Error("No fue posible cargar los terceros.");
      const data=await response.json();setRows(data.third_parties);
    }catch(reason){
      const message=reason instanceof Error?reason.message:"Error de conexión.";
      setError(message);
      throw reason instanceof Error?reason:new Error(message);
    }
    finally{setLoading(false);}
  }
  useEffect(()=>{void load().catch(()=>{});},[token]);
  async function save(event:FormEvent<HTMLFormElement>){
    event.preventDefault();setSaving(true);setError("");
    try{
      const response=await fetch(`${import.meta.env.VITE_API_URL}/api/v1/third-parties`,{
        method:"POST",headers:{Authorization:`Bearer ${token}`,"Content-Type":"application/json"},
        body:JSON.stringify({party_type:partyType,legal_name:name,document_type:documentType||null,document_number:documentNumber||null,email:email||null,phone:phone||null})
      });
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible guardar el tercero.");
      setName("");setDocumentType("");setDocumentNumber("");setEmail("");setPhone("");setShowForm(false);await load();
    }catch(reason){setError(reason instanceof Error?reason.message:"Error al guardar.");}
    finally{setSaving(false);}
  }
  return <section className="vouchers-page">
    <div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> DIRECTORIO</div><h1>Terceros</h1><p className="subtitle">Clientes, proveedores y contactos relacionados con las operaciones financieras.</p></div><button className="primary-action" onClick={()=>setShowForm(!showForm)}>{showForm?"Cancelar":"+ Nuevo tercero"}</button></div>
    {error&&<div className="inline-error">{error}</div>}
    {showForm&&<section className="panel voucher-form-panel"><div className="panel-heading"><div><h2>Registrar tercero</h2><p>La información queda asociada a tu empresa.</p></div></div><form className="voucher-form" onSubmit={save}>
      <div className="voucher-meta third-party-meta">
        <label>Tipo<select value={partyType} onChange={e=>setPartyType(e.target.value)}><option value="CUSTOMER">Cliente</option><option value="SUPPLIER">Proveedor</option><option value="BOTH">Cliente y proveedor</option><option value="OTHER">Otro</option></select></label>
        <label>Nombre o razón social<input value={name} onChange={e=>setName(e.target.value)} minLength={2} required placeholder="Nombre completo"/></label>
        <label>Tipo de documento<input value={documentType} onChange={e=>setDocumentType(e.target.value)} placeholder="CC, NIT, etc."/></label>
        <label>Número de documento<input value={documentNumber} onChange={e=>setDocumentNumber(e.target.value)} placeholder="Opcional"/></label>
        <label>Correo<input type="email" value={email} onChange={e=>setEmail(e.target.value)} placeholder="Opcional"/></label>
        <label>Teléfono<input value={phone} onChange={e=>setPhone(e.target.value)} placeholder="Opcional"/></label>
      </div><div className="voucher-form-actions"><button className="primary-action" disabled={saving}>{saving?"Guardando…":"Guardar tercero"}</button></div>
    </form></section>}
    <section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Directorio de terceros</h2><p>Personas y organizaciones registradas</p></div><span className="period-label">{rows.length} REGISTROS</span></div>
      {loading?<div className="table-empty">Cargando directorio…</div>:rows.length===0?<div className="table-empty"><strong>Aún no hay terceros</strong><p>Registra clientes y proveedores para documentar tus operaciones.</p></div>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Nombre</th><th>Tipo</th><th>Documento</th><th>Correo</th><th>Teléfono</th></tr></thead><tbody>{rows.map(row=><tr key={row.id}><td>{row.legal_name}</td><td>{row.party_type}</td><td>{[row.document_type,row.document_number].filter(Boolean).join(" ")||"—"}</td><td>{row.email||"—"}</td><td>{row.phone||"—"}</td></tr>)}</tbody></table></div>}
    </section>
  </section>;
}

type CycleFinancialView = {
  cycle_external_id:string;
  biofloc_direct_cost?:string;
  biofloc_cost_detail_reconciled?:boolean;
  biofloc_cost_detail_rows?:number;
  accumulated:{income:string;production_cost:string;operating_expenses:string;operating_result:string;allocated_shared_expenses:string;result_after_shared_allocations:string;result_complete?:boolean;result_unavailable_reason?:string|null;unassigned_production_cost?:string};
  monthly:{income:string;production_cost:string;operating_expenses:string;operating_result:string;allocated_shared_expenses:string;result_after_shared_allocations:string;result_complete?:boolean;result_unavailable_reason?:string|null;unassigned_production_cost?:string};
  financial_reconciliation?:{expenses:{recognized:string;paid:string;pending:string};income:{recognized:string;collected:string;receivable:string};scope:string};
  shared_expense_details?:{period_month:string|null;category:string;description:string;amount:string}[];
};
type BioflocCycle = {
  source_id:string;
  lot:{id:number;codigo:string;estanque_id:number;fecha_siembra:string;fecha_cierre?:string|null;fecha_estimada_cosecha?:string;cantidad_sembrada:number;estado?:{nombre?:string}|string;especie?:{nombre_comun?:string}};
  costs:{finanzas?:{gastos_directos_lote?:string;ingresos_lote?:string;utilidad?:string|null;costos_completos?:boolean;costos_completos_motivo?:string|null;gastos_registrados?:number;ventas_registradas?:number};eficiencia?:{costo_alimentacion?:string|null;costo_por_kg?:string|null};productividad?:{peso_cosechado_kg?:string|null};cost_detail?:{costo_directo_lote?:string;alimento?:string;alevinos?:string;biofloc_insumos?:string;otros_costos_directos?:string;costos_estanque_no_asignados?:string;kg_alimento_suministrado?:string;peces_sembrados?:number;detalle?:{fecha:string;categoria:string;concepto:string;cantidad?:string|null;unidad?:string|null;costo_unitario?:string|null;costo_total:string;referencia_tipo?:string|null;referencia_id?:number|null}[];conciliacion_biofloc?:{producto:string;cantidad_consumida:string;cantidad_salida:string;diferencia:string;conciliado:boolean}[]}|null}|null;
  finance?:CycleFinancialView;
  synced_at:string;
};
type BioflocSyncRun = {id:string;started_at:string;finished_at:string|null;status:string;records_read:number;records_written:number;error_summary:string|null};


function InventoryPage({token}:{token:string}){
  type InventoryItem={source_id:string;codigo:string;nombre:string;unidad:string;unidad_comercial:string;stock_actual:string|number;stock_minimo:string|number;financial_inventory_value:string|null;financial_unit_value:string|null;synced_at:string};
  type BioflocPurchase={source_external_id:string;payload:{fecha:string;proveedor?:string|null;total:string|number;detalles?:{id:number;producto_id:number;cantidad:string|number;precio_unitario:string|number;subtotal:string|number}[]};financial_transaction_id:string|null;financial_description:string|null;financial_amount:string|number|null;financial_date:string|null;financial_status:string|null;financial_category:string|null};
  type Expense={id:string;description:string;amount:string|number;transaction_date:string;status:string;category_name:string};
  type FinancialPurchase={id:string;description:string;amount:string;transaction_date:string;status:string;paid_amount:string;third_party_name:string|null;category_name:string;items:{source_product_id:string;product_code:string;product_name:string;unit:string;quantity:string;unit_cost:string;line_total:string;source_purchase_id:string|null}[]};
  type PurchaseLine={source_product_id:string;quantity:string;unit_cost:string};
  const [items,setItems]=useState<InventoryItem[]>([]);
  const [bioflocPurchases,setBioflocPurchases]=useState<BioflocPurchase[]>([]);
  const [financialPurchases,setFinancialPurchases]=useState<FinancialPurchase[]>([]);
  const [expenses,setExpenses]=useState<Expense[]>([]);
  const [purchaseCategories,setPurchaseCategories]=useState<{id:string;name:string}[]>([]);
  const [selected,setSelected]=useState<Record<string,string>>({});
  const [linking,setLinking]=useState("");
  const [linkNotice,setLinkNotice]=useState("");
  const [linkError,setLinkError]=useState("");
  const [valuation,setValuation]=useState<{complete:boolean;value:string|null;movement_count:number}>({complete:false,value:null,movement_count:0});
  const [purchaseReconciliation,setPurchaseReconciliation]=useState<any[]>([]);
  const [purchaseReconciliationComplete,setPurchaseReconciliationComplete]=useState(false);
  const [syncedAt,setSyncedAt]=useState<string|null>(null);
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState("");
  const [optionalLoadWarnings,setOptionalLoadWarnings]=useState<string[]>([]);
  const [formOpen,setFormOpen]=useState(false);
  const [saving,setSaving]=useState(false);
  const [purchaseError,setPurchaseError]=useState("");
  const [purchaseNotice,setPurchaseNotice]=useState("");
  const [categoryId,setCategoryId]=useState("");
  const [description,setDescription]=useState("");
  const [transactionDate,setTransactionDate]=useState(todayInBogota());
  const [dueDate,setDueDate]=useState("");
  const [thirdParty,setThirdParty]=useState("");
  const [recordImmediately,setRecordImmediately]=useState(true);
  const [cashLocation,setCashLocation]=useState<"CASH"|"BANK">("BANK");
  const [lines,setLines]=useState<PurchaseLine[]>([{source_product_id:"",quantity:"",unit_cost:""}]);
  const money=(value:string|number|null|undefined)=>value==null?"Pendiente":new Intl.NumberFormat("es-CO",{style:"currency",currency:"COP",maximumFractionDigits:2}).format(Number(value));
  const headers={Authorization:"Bearer "+token};
  async function load(){
    setLoading(true);setError("");setOptionalLoadWarnings([]);
    try{
      const inventoryResponse=await fetch(import.meta.env.VITE_API_URL+"/api/v1/integrations/biofloc/inventory",{headers});
      const data=await inventoryResponse.json();
      if(!inventoryResponse.ok)throw new Error(data?.detail??"No fue posible cargar las existencias del inventario.");
      setItems(Array.isArray(data.items)?data.items:[]);
      setValuation({complete:data.valuation_complete===true,value:data.inventory_value??null,movement_count:Number(data.movement_count??0)});
      setPurchaseReconciliation(Array.isArray(data.purchase_reconciliation)?data.purchase_reconciliation:[]);
      setPurchaseReconciliationComplete(data.purchase_reconciliation_complete===true);
      setSyncedAt(data.last_successful_sync??null);
      const optionalDefinitions=[
        {label:"Compras históricas de Biofloc",url:import.meta.env.VITE_API_URL+"/api/v1/integrations/biofloc/purchases",key:"purchases"},
        {label:"Gastos financieros para conciliación",url:import.meta.env.VITE_API_URL+"/api/v1/finance/transactions?transaction_type=EXPENSE",key:"transactions"},
        {label:"Compras detalladas de AquaConta",url:import.meta.env.VITE_API_URL+"/api/v1/finance/inventory-purchases",key:"purchases"},
        {label:"Categorías de inventario",url:import.meta.env.VITE_API_URL+"/api/v1/finance/categories",key:"categories"}
      ];
      const optionalResults=await Promise.allSettled(optionalDefinitions.map(item=>fetch(item.url,{headers})));
      const optionalPayloads=await Promise.all(optionalResults.map(async result=>{
        if(result.status!=="fulfilled")return null;
        if(!result.value.ok)return null;
        try{return await result.value.json();}catch{return null;}
      }));
      const warnings=optionalDefinitions.filter((item,index)=>{
        const result=optionalResults[index];
        const payload=optionalPayloads[index];
        return result.status!=="fulfilled"||!result.value.ok||!payload||!Array.isArray(payload[item.key]);
      }).map(item=>item.label);
      setOptionalLoadWarnings(warnings);
      const [bioflocData,expenseData,financialPurchaseData,categoryData]=optionalPayloads;
      setBioflocPurchases(Array.isArray(bioflocData?.purchases)?bioflocData.purchases:[]);
      setExpenses(Array.isArray(expenseData?.transactions)?expenseData.transactions:[]);
      setFinancialPurchases(Array.isArray(financialPurchaseData?.purchases)?financialPurchaseData.purchases:[]);
      const availableCategories=(Array.isArray(categoryData?.categories)?categoryData.categories:[]).filter((item:any)=>["Alimento","Alevinos","Insumos de biofloc"].includes(item.name));
      setPurchaseCategories(availableCategories);
      if(!categoryId&&availableCategories.length){
        const preferred=availableCategories.find((item:any)=>item.name==="Alimento");
        setCategoryId((preferred??availableCategories[0]).id);
      }
    }catch(reason){
      setItems([]);setBioflocPurchases([]);setExpenses([]);setFinancialPurchases([]);
      setError(reason instanceof Error?reason.message:"Error de conexión al consultar inventario y compras.");
    }
    finally{setLoading(false);}
  }
  async function linkPurchase(purchase:BioflocPurchase){
    const transactionId=selected[purchase.source_external_id];
    if(!transactionId)return;
    setLinking(purchase.source_external_id);setLinkError("");setLinkNotice("");
    try{
      const response=await fetch(import.meta.env.VITE_API_URL+"/api/v1/integrations/biofloc/purchases/"+encodeURIComponent(purchase.source_external_id)+"/link",{method:"POST",headers:{...headers,"Content-Type":"application/json"},body:JSON.stringify({financial_transaction_id:transactionId})});
      const data=await response.json();
      if(!response.ok)throw new Error(data.detail??"No fue posible relacionar la compra.");
      setLinkNotice("Compra de Biofloc relacionada con su movimiento financiero. No se creó otro gasto ni se modificó el inventario físico.");
      await load();
    }catch(reason){setLinkError(reason instanceof Error?reason.message:"No fue posible guardar la relación.");}
    finally{setLinking("");}
  }
  function resetPurchase(){
    setDescription("");setThirdParty("");setTransactionDate(todayInBogota());setDueDate("");
    setRecordImmediately(true);setCashLocation("BANK");setLines([{source_product_id:"",quantity:"",unit_cost:""}]);
    setPurchaseError("");setFormOpen(false);
  }
  async function savePurchase(event:FormEvent<HTMLFormElement>){
    event.preventDefault();setSaving(true);setPurchaseError("");setPurchaseNotice("");
    try{
      const purchaseItems=lines.map(line=>{
        const product=items.find(item=>String(item.source_id)===line.source_product_id);
        if(!product)throw new Error("Selecciona un producto válido en cada línea.");
        return {source_product_id:line.source_product_id,product_code:product.codigo,product_name:product.nombre,
          unit:product.unidad_comercial||product.unidad,quantity:line.quantity,unit_cost:line.unit_cost};
      });
      const response=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/inventory-purchases",{
        method:"POST",headers:{...headers,"Content-Type":"application/json"},
        body:JSON.stringify({category_id:categoryId,description,transaction_date:transactionDate,due_date:dueDate||null,
          third_party_name:thirdParty.trim()||null,items:purchaseItems,record_immediately:recordImmediately,
          cash_location:recordImmediately?cashLocation:null})
      });
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible registrar la compra.");
      resetPurchase();
      setPurchaseNotice("Compra financiera registrada por "+money(data.total)+". Registra manualmente la entrada física en Biofloc; AquaConta no modificó existencias.");
      await load();
    }catch(reason){setPurchaseError(reason instanceof Error?reason.message:"Error al registrar la compra.");}
    finally{setSaving(false);}
  }
  const totalProducts=items.length;
  const lowStock=items.filter(item=>Number(item.stock_actual)<Number(item.stock_minimo)).length;
  const productsWithStock=items.filter(item=>Number(item.stock_actual)>0).length;
  const categoryName=purchaseCategories.find(item=>item.id===categoryId)?.name??"Alimento";
  const prefix=categoryName==="Alimento"?"AL-":categoryName==="Alevinos"?"A-":"BF-";
  const availableProducts=items.filter(item=>(item.codigo??"").toUpperCase().startsWith(prefix));
  const purchaseTotal=lines.reduce((sum,line)=>sum+Math.round(Number(line.quantity||0)*Number(line.unit_cost||0)*100)/100,0);
  return <section className="vouchers-page">
    <div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> INVENTARIO · CONTROL FINANCIERO</div><h1>Inventario</h1><p className="subtitle">AquaConta registra compras y valores; Biofloc administra las existencias físicas y los consumos.</p></div><div className="welcome-actions"><button className="secondary-action" onClick={()=>void load()} disabled={loading}>{loading?"Consultando…":"↻ Actualizar vista"}</button><button className="primary-action" onClick={()=>{setPurchaseError("");setFormOpen(true);}}>+ Registrar compra</button></div></div>
    {error&&<div className="inline-error">{error}</div>}{optionalLoadWarnings.length>0&&<div className="inline-error" role="status">El inventario físico cargó, pero hay información auxiliar que no se pudo consultar: {optionalLoadWarnings.join("; ")}. Actualiza la vista para volver a intentar. No interpretes esas secciones vacías como ausencia confirmada de registros.</div>}{purchaseNotice&&<div className="success-message">{purchaseNotice}</div>}
    <section className="panel sync-status-panel"><div className="panel-heading"><div><h2>Inventario de Biofloc · solo lectura</h2><p>Biofloc conserva el catálogo, las cantidades físicas y los suministros a ciclos. AquaConta valora las existencias y reconoce financieramente los consumos conciliados.</p></div><span className="period-label">{totalProducts} PRODUCTOS</span></div>
      <p className="template-footnote">Última sincronización correcta: {syncedAt?new Date(syncedAt).toLocaleString("es-CO"):"Sin sincronización registrada"}. «Actualizar vista» consulta el espejo; no ejecuta movimientos ni modifica existencias.</p>
      <div className="cycle-overview-grid">
        <article className="cycle-kpi"><span>Productos recibidos</span><strong>{loading?"—":totalProducts}</strong><small>Referencias del inventario de Biofloc</small></article>
        <article className="cycle-kpi"><span>Productos con existencias</span><strong>{loading?"—":productsWithStock}</strong><small>Referencias con stock mayor que cero</small></article>
        <article className="cycle-kpi"><span>Productos bajo mínimo</span><strong>{loading?"—":lowStock}</strong><small>Según el mínimo informado por Biofloc</small></article>
        <article className="cycle-kpi"><span>Valor financiero restante</span><strong>{loading?"—":valuation.complete&&valuation.value!==null?money(valuation.value):"Pendiente"}</strong><small>{valuation.complete?"Valor conciliado":"Pendiente de conciliación"} · {valuation.movement_count} movimientos</small></article>
      </div>
      {loading?<div className="table-empty">Consultando existencias…</div>:items.length===0?<div className="table-empty">No hay existencias sincronizadas desde Biofloc.</div>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Código</th><th>Producto</th><th>Unidad</th><th>Existencia física</th><th>Costo unitario promedio</th><th>Valor restante</th><th>Stock mínimo</th><th>Estado</th></tr></thead><tbody>{items.map(item=><tr key={item.source_id}><td className="account-code">{item.codigo||"—"}</td><td>{item.nombre||"—"}</td><td>{item.unidad_comercial||item.unidad||"—"}</td><td>{Number(item.stock_actual).toLocaleString("es-CO",{maximumFractionDigits:3})}</td><td>{money(item.financial_unit_value)}</td><td>{money(item.financial_inventory_value)}</td><td>{Number(item.stock_minimo).toLocaleString("es-CO",{maximumFractionDigits:3})}</td><td>{Number(item.stock_actual)<Number(item.stock_minimo)?<span className="nature-tag">Bajo mínimo</span>:<span className="posted-tag">Disponible</span>}</td></tr>)}</tbody></table></div>}
    </section>
    <section className="panel sync-status-panel"><div className="panel-heading"><div><h2>Compras registradas en AquaConta</h2><p>Detalle de producto, cantidad, precio y valor. Registrar una compra no crea entradas ni modifica existencias en Biofloc.</p></div><span className="period-label">{financialPurchases.length} COMPRAS</span></div>
      {financialPurchases.length===0?<div className="table-empty">No hay compras detalladas registradas en AquaConta.</div>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Fecha</th><th>Compra</th><th>Productos y cantidades</th><th>Valor</th><th>Estado</th></tr></thead><tbody>{financialPurchases.map(purchase=><tr key={purchase.id}><td>{String(purchase.transaction_date).slice(0,10)}</td><td><strong>{purchase.description}</strong><small>{purchase.category_name} · {purchase.third_party_name||"Sin proveedor"}</small></td><td>{purchase.items.map(item=><div key={item.source_product_id}>{item.product_name}: {Number(item.quantity).toLocaleString("es-CO",{maximumFractionDigits:4})} {item.unit} × {money(item.unit_cost)}</div>)}</td><td>{money(purchase.amount)}</td><td>{purchase.status==="PAID"?<span className="posted-tag">Pagada</span>:<span className="nature-tag">Pendiente</span>}</td></tr>)}</tbody></table></div>}
    </section>
    <section className="panel sync-status-panel"><div className="panel-heading"><div><h2>Conciliación de compras y entradas físicas</h2><p>Compara cantidades y valores registrados financieramente con las entradas físicas de Biofloc.</p></div><span className={purchaseReconciliationComplete?"posted-tag":"nature-tag"}>{purchaseReconciliationComplete?"Conciliado":"Pendiente"}</span></div>
      {purchaseReconciliation.length===0?<p className="template-footnote">Todavía no hay detalle de compras para conciliar.</p>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Producto ID</th><th>Cantidad comprada</th><th>Entrada Biofloc</th><th>Diferencia</th><th>Valor compra</th><th>Valor entrada Biofloc</th><th>Estado</th></tr></thead><tbody>{purchaseReconciliation.map(row=><tr key={row.source_product_id}><td>{row.source_product_id}</td><td>{row.purchased_quantity}</td><td>{row.biofloc_entry_quantity}</td><td>{row.quantity_difference}</td><td>{money(row.purchased_value)}</td><td>{money(row.biofloc_entry_value)}</td><td>{row.reconciled?<span className="posted-tag">Conciliado</span>:<span className="nature-tag">Revisar</span>}</td></tr>)}</tbody></table></div>}
    </section>
    <section className="panel sync-status-panel"><div className="panel-heading"><div><h2>Compras históricas de Biofloc</h2><p>Relaciona los registros antiguos de compra de Biofloc con los gastos que ya existen en AquaConta. No crea pagos ni duplica gastos.</p></div><span className="period-label">{bioflocPurchases.filter(p=>!p.financial_transaction_id).length} POR RELACIONAR</span></div>
      {linkNotice&&<div className="inline-success">{linkNotice}</div>}{linkError&&<div className="inline-error">{linkError}</div>}
      {loading?<div className="table-empty">Consultando compras históricas…</div>:bioflocPurchases.length===0?<div className="table-empty">No hay compras históricas sincronizadas desde Biofloc.</div>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Fecha</th><th>Proveedor</th><th>Productos y cantidades</th><th>Total Biofloc</th><th>Movimiento AquaConta</th><th>Acción</th></tr></thead><tbody>{bioflocPurchases.map(purchase=>{
        const candidates=expenses.filter(expense=>expense.status!=="CANCELLED"&&String(expense.transaction_date).slice(0,10)===String(purchase.payload.fecha).slice(0,10)&&Math.round(Number(expense.amount)*100)===Math.round(Number(purchase.payload.total)*100));
        return <tr key={purchase.source_external_id}><td>{String(purchase.payload.fecha).slice(0,10)}</td><td>{purchase.payload.proveedor||"—"}</td><td>{(purchase.payload.detalles??[]).map((detail,index)=><div key={index}>{detail.cantidad} {items.find(item=>item.source_id===String(detail.producto_id))?.unidad_comercial||items.find(item=>item.source_id===String(detail.producto_id))?.unidad||"unid."} · {items.find(item=>item.source_id===String(detail.producto_id))?.nombre||"Producto #"+detail.producto_id}</div>)}</td><td>{money(purchase.payload.total)}</td><td>{purchase.financial_transaction_id?<><span className="posted-tag">Relacionado</span><div>{purchase.financial_description}</div><small>{purchase.financial_category} · {purchase.financial_status}</small></>:<select value={selected[purchase.source_external_id]??""} onChange={event=>setSelected(current=>({...current,[purchase.source_external_id]:event.target.value}))}><option value="">Seleccionar gasto existente…</option>{candidates.map(expense=><option key={expense.id} value={expense.id}>{expense.description} · {expense.category_name} · {money(expense.amount)}</option>)}</select>}{!purchase.financial_transaction_id&&candidates.length===0&&<small>No hay gasto con la misma fecha y valor.</small>}</td><td>{purchase.financial_transaction_id?"—":<button className="primary-action" disabled={!selected[purchase.source_external_id]||linking===purchase.source_external_id} onClick={()=>void linkPurchase(purchase)}>{linking===purchase.source_external_id?"Relacionando…":"Relacionar"}</button>}</td></tr>;
      })}</tbody></table></div>}
    </section>
    <p className="template-footnote">AquaConta conserva el valor financiero y el detalle de compras. Biofloc administra las cantidades físicas y los suministros. Las compras históricas se relacionan con los gastos ya existentes; no se registran nuevamente.</p>
    {formOpen&&<div className="fixed-assets-modal-backdrop" role="presentation" onMouseDown={event=>{if(event.target===event.currentTarget&&!saving)resetPurchase();}}><div className="fixed-assets-modal" role="dialog" aria-modal="true" aria-labelledby="inventory-purchase-title"><div className="fixed-assets-modal-head"><div><span>INVENTARIO FINANCIERO</span><h2 id="inventory-purchase-title">Registrar compra</h2><p>Registra el valor y detalle en AquaConta. Después registra manualmente la entrada física en Biofloc.</p></div><button type="button" aria-label="Cerrar" onClick={resetPurchase}>×</button></div>
      <form onSubmit={savePurchase}><div className="fixed-assets-fields">
        <label>Tipo de compra<select required value={categoryId} onChange={event=>{setCategoryId(event.target.value);setLines([{source_product_id:"",quantity:"",unit_cost:""}]);}}>{purchaseCategories.map(category=><option key={category.id} value={category.id}>{category.name}</option>)}</select></label>
        <label>Descripción<input required minLength={3} maxLength={240} value={description} onChange={event=>setDescription(event.target.value)} placeholder="Ej. Compra de alimento"/></label>
        <label>Fecha de compra<input required type="date" value={transactionDate} onChange={event=>setTransactionDate(event.target.value)}/></label>
        <label>Proveedor<input maxLength={180} value={thirdParty} onChange={event=>setThirdParty(event.target.value)} placeholder="Proveedor (opcional)"/></label>
      </div><div className="report-section-heading"><h3>Detalle de productos</h3></div>
      {lines.map((line,index)=><div className="fixed-assets-fields" key={index}>
        <label>Producto<select required value={line.source_product_id} onChange={event=>setLines(current=>current.map((item,i)=>i===index?{...item,source_product_id:event.target.value}:item))}><option value="">Seleccionar producto</option>{availableProducts.filter(product=>!lines.some((item,i)=>i!==index&&item.source_product_id===String(product.source_id))).map(product=><option key={product.source_id} value={String(product.source_id)}>{product.nombre} · {product.unidad_comercial||product.unidad}</option>)}</select></label>
        <label>Cantidad<input required type="number" min="0.0001" step="0.0001" value={line.quantity} onChange={event=>setLines(current=>current.map((item,i)=>i===index?{...item,quantity:event.target.value}:item))}/></label>
        <label>Precio unitario (COP)<input required type="number" min="0" step="0.0001" value={line.unit_cost} onChange={event=>setLines(current=>current.map((item,i)=>i===index?{...item,unit_cost:event.target.value}:item))}/></label>
        <div className="fixed-assets-actions"><strong>{money(Number(line.quantity||0)*Number(line.unit_cost||0))}</strong>{lines.length>1&&<button type="button" className="retire" onClick={()=>setLines(current=>current.filter((_,i)=>i!==index))}>Quitar</button>}</div>
      </div>)}
      <button type="button" className="secondary-action" onClick={()=>setLines(current=>[...current,{source_product_id:"",quantity:"",unit_cost:""}])}>+ Agregar producto</button>
      <div className="notice"><div><strong>Total de la compra: {money(purchaseTotal)}</strong><p>El total se calcula con los productos. No se crean entradas físicas en Biofloc.</p></div></div>
      <label className="inline-checkbox"><input type="checkbox" checked={recordImmediately} onChange={event=>{setRecordImmediately(event.target.checked);if(event.target.checked)setDueDate("");}}/> La compra ya fue pagada</label>
      {recordImmediately?<label>Cuenta de pago<select value={cashLocation} onChange={event=>setCashLocation(event.target.value as "CASH"|"BANK")}><option value="BANK">Banco</option><option value="CASH">Caja</option></select></label>:<label>Fecha de vencimiento<input type="date" min={transactionDate} value={dueDate} onChange={event=>setDueDate(event.target.value)}/></label>}
      {purchaseError&&<p className="form-error" role="alert">{purchaseError}</p>}
      <div className="fixed-assets-modal-actions"><button type="button" className="fixed-assets-cancel" disabled={saving} onClick={resetPurchase}>Cancelar</button><button type="submit" className="fixed-assets-save" disabled={saving||!categoryId||purchaseTotal<=0}>{saving?"Guardando…":"Registrar compra"}</button></div>
      </form></div></div>}
  </section>;
}

function BioflocCyclesPage({token,activeOnly=false}:{token:string;activeOnly?:boolean}){
  const [cycles,setCycles]=useState<BioflocCycle[]>([]);
  const [runs,setRuns]=useState<BioflocSyncRun[]>([]);
  const [entities,setEntities]=useState<{source_entity:string;records:number;last_synced_at:string}[]>([]);
  const [inventory,setInventory]=useState<{source_id:string;codigo:string;nombre:string;unidad:string;unidad_comercial:string;stock_actual:string|number;stock_minimo:string|number;financial_inventory_value:string|null;financial_unit_value:string|null;synced_at:string}[]>([]);
  const [unassignedCosts,setUnassignedCosts]=useState<{id:number;transaction_date:string;description:string;amount:string;category_name:string;status:string;third_party_name:string|null}[]>([]);
  const [selectedCode,setSelectedCode]=useState("");
  const [cycleTab,setCycleTab]=useState<"resumen"|"produccion"|"costos"|"finanzas"|"conciliacion">("resumen");
  const [costCategoryFilter,setCostCategoryFilter]=useState("TODOS");
  const [loading,setLoading]=useState(true);
  const [syncing,setSyncing]=useState(false);
  const [error,setError]=useState("");
  const [financeWarning,setFinanceWarning]=useState("");
  const [notice,setNotice]=useState("");
  const money=(value:string|number|null|undefined)=>value==null?"—":new Intl.NumberFormat("es-CO",{style:"currency",currency:"COP",maximumFractionDigits:2}).format(Number(value));
  const cycleStatusName=(item:BioflocCycle)=>typeof item.lot.estado==="string"?item.lot.estado:item.lot.estado?.nombre??"—";
  const visibleCycles=activeOnly?cycles.filter(item=>{
    const rawStatus=typeof item.lot.estado==="string"?item.lot.estado:item.lot.estado?.nombre??"";
    const normalizedStatus=String(rawStatus).normalize("NFD").replace(/[\u0300-\u036f]/g,"").toUpperCase().replace(/[^A-Z0-9]+/g," ").trim();
    return normalizedStatus==="ACTIVO"||normalizedStatus==="PRODUCCION"||normalizedStatus==="EN PRODUCCION"||normalizedStatus==="PRODUCTION";
  }):cycles;
  const selectedCycle=(activeOnly?visibleCycles:cycles).find(c=>c.lot.codigo===selectedCode);
  const selectedCostDetail=selectedCycle?.costs?.cost_detail;
  const costBreakdown=[
    {label:"Insumos Biofloc",value:Number(selectedCostDetail?.biofloc_insumos??0),color:"#24579a"},
    {label:"Alimento",value:Number(selectedCostDetail?.alimento??0),color:"#398448"},
    {label:"Alevinos",value:Number(selectedCostDetail?.alevinos??0),color:"#b65325"},
    {label:"Otros costos directos",value:Number(selectedCostDetail?.otros_costos_directos??0),color:"#9a7a35"},
  ].filter(item=>item.value>0);
  const costBreakdownTotal=costBreakdown.reduce((sum,item)=>sum+item.value,0);
  let costChartCursor=0;
  const costChartGradient=costBreakdown.length? "conic-gradient("+costBreakdown.map(item=>{const start=costChartCursor;costChartCursor+=item.value/costBreakdownTotal*100;return item.color+" "+start+"% "+costChartCursor+"%";}).join(", ")+")":"conic-gradient(#34443a 0% 100%)";
  const costRows=(selectedCostDetail?.detalle??[]).filter(item=>costCategoryFilter==="TODOS"||item.categoria===costCategoryFilter);
  const costCategories=Array.from(new Set((selectedCostDetail?.detalle??[]).map(item=>item.categoria).filter(Boolean)));
  const monthlyCostTrend=Object.entries((selectedCostDetail?.detalle??[]).reduce<Record<string,number>>((acc,item)=>{const key=(item.fecha??"").slice(0,7);if(key)acc[key]=(acc[key]??0)+Number(item.costo_total??0);return acc;},{})).sort(([a],[b])=>a.localeCompare(b));
  const costPerFish=Number(selectedCycle?.lot.cantidad_sembrada??0)>0?Number(selectedCostDetail?.costo_directo_lote??0)/Number(selectedCycle?.lot.cantidad_sembrada):null;
  const tabButton=(key:typeof cycleTab,label:string)=><button type="button" className={cycleTab===key?"cycle-tab active":"cycle-tab"} onClick={()=>setCycleTab(key)}>{label}</button>;

  async function load(){
    try{
      const headers={Authorization:"Bearer "+token};
      const yearMonth=new Intl.DateTimeFormat("en-US",{month:"2-digit",year:"numeric",timeZone:"America/Bogota"}).formatToParts(new Date());
      const year=yearMonth.find(p=>p.type==="year")?.value;
      const month=yearMonth.find(p=>p.type==="month")?.value;
      setFinanceWarning("");
      const [cycleResult,financeResult]=await Promise.allSettled([
        fetch(import.meta.env.VITE_API_URL+"/api/v1/integrations/biofloc/cycles",{headers}),
        fetch(import.meta.env.VITE_API_URL+"/api/v1/cycles/financial-summary?year="+year+"&month="+month,{headers})
      ]);
      if(cycleResult.status!=="fulfilled")throw new Error("No fue posible conectar con los ciclos de Biofloc.");
      const cycleRes=cycleResult.value;
      if(!cycleRes.ok)throw new Error("No fue posible cargar los ciclos de Biofloc.");
      const cycleData=await cycleRes.json();
      let financeData:{cycles:CycleFinancialView[];unassigned_production_costs?:{id:number;transaction_date:string;description:string;amount:string;category_name:string;status:string;third_party_name:string|null}[]}={cycles:[]};
      if(financeResult.status==="fulfilled"&&financeResult.value.ok){
        try{financeData=await financeResult.value.json();}
        catch{setFinanceWarning("Los ciclos cargaron, pero el resumen financiero devolvió una respuesta inválida. Los datos financieros se mostrarán como pendientes.");}
      }else{
        setFinanceWarning("Los ciclos productivos cargaron correctamente, pero no fue posible consultar el resumen financiero. Los datos de finanzas y conciliación pueden aparecer incompletos; vuelve a actualizar cuando la API financiera esté disponible.");
      }
      if(!activeOnly){
        const [statusResult,inventoryResult]=await Promise.allSettled([
          fetch(import.meta.env.VITE_API_URL+"/api/v1/integrations/biofloc/status",{headers}),
          fetch(import.meta.env.VITE_API_URL+"/api/v1/integrations/biofloc/inventory",{headers})
        ]);
        if(statusResult.status==="fulfilled"&&statusResult.value.ok){
          const statusData=await statusResult.value.json();
          setRuns(statusData?.runs??[]);setEntities(statusData?.entities??[]);
        }
        if(inventoryResult.status==="fulfilled"&&inventoryResult.value.ok){
          const inventoryData=await inventoryResult.value.json();
          setInventory(inventoryData?.items??[]);
        }
      }
      const financeMap:Record<string,CycleFinancialView>={};
      for(const item of financeData.cycles as CycleFinancialView[])financeMap[item.cycle_external_id]=item;
      const nextCycles=(cycleData.cycles as BioflocCycle[]).map(item=>({...item,finance:financeMap[item.lot.codigo]}));
      setCycles(nextCycles);setUnassignedCosts(cycleData.unassigned_production_costs??[]);
      if(selectedCode&&!nextCycles.some(c=>c.lot.codigo===selectedCode)){setSelectedCode("");}


    }catch(reason){setError(reason instanceof Error?reason.message:"Error de conexión.");}
    finally{setLoading(false);}
  }
  useEffect(()=>{void load();},[token]);
  async function sync(){
    setSyncing(true);setError("");setNotice("");
    try{
      const response=await fetch(import.meta.env.VITE_API_URL+"/api/v1/integrations/biofloc/sync",{method:"POST",headers:{Authorization:"Bearer "+token}});
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible sincronizar Biofloc.");
      setNotice(data.status==="PARTIAL"?"Sincronización parcial: "+(data.warning??"Hay información de costos que no pudo actualizarse; se conservó el último registro conocido."):"Sincronización completada: "+data.records_read+" registros leídos y "+data.records_written+" actualizados.");
      await load();
    }catch(reason){setError(reason instanceof Error?reason.message:"Error durante la sincronización.");}
    finally{setSyncing(false);}
  }
  const latest=runs[0];
  const latestStatusClass=latest?.status==="SUCCEEDED"?"posted-tag":"nature-tag";
  const latestStatusLabel=latest?.status==="SUCCEEDED"?"Sincronización correcta":latest?.status==="PARTIAL"?"Sincronización parcial":latest?.status==="FAILED"?"Sincronización fallida":latest?.status??"Sin sincronizar";
  const entityNames:Record<string,string>={lots:"Ciclos",cycle_costs:"Costos por ciclo",inventory_stock:"Inventario (espejo)",purchases:"Compras de inventario",inventory_movement_types:"Tipos de movimiento",inventory_movements:"Movimientos de inventario"};
  const costWarning=(reason?:string|null)=>{const warnings:Record<string,string>={BIOFLOC_SOURCE_REPORTS_INCOMPLETE:"Biofloc todavía marca el cálculo global de costos como incompleto; revisa prorrateos o costos pendientes en el origen.",BIOFLOC_COST_DETAIL_MISSING:"Biofloc todavía no entregó el detalle de costos consumidos.",BIOFLOC_COST_DETAIL_RECONCILIATION_MISMATCH:"El detalle de costos no coincide con el total informado por Biofloc.",BIOFLOC_INVENTORY_RECONCILIATION_PENDING:"Hay consumos de Biofloc que no concilian con las salidas de inventario.",BIOFLOC_FEED_COST_MISSING:"Hay alimento suministrado sin costo de consumo registrado.",BIOFLOC_FINGERLING_COST_MISSING:"Hay alevinos sembrados sin costo registrado.",AQUACONTA_MANUAL_PRODUCTION_COST_REVIEW:"Hay costos productivos manuales que pueden duplicar costos de Biofloc.",AQUACONTA_UNASSIGNED_PRODUCTION_COST_REVIEW:"Hay gastos productivos sin asociar a un ciclo ni distribuir.",BIOFLOC_DIRECT_COST_NOT_RECORDED:"Biofloc todavía no registra costos directos para este ciclo.",BIOFLOC_COST_DETAIL_INVALID_DATE_OR_AMOUNT:"El detalle de costos contiene fechas o importes inválidos."};return warnings[reason??""]??"Faltan costos productivos por conciliar.";};
  const financeCard=(title:string,values:{income:string;production_cost:string;operating_expenses:string;operating_result:string;allocated_shared_expenses?:string;result_after_shared_allocations?:string;result_complete?:boolean;result_unavailable_reason?:string|null;unassigned_production_cost?:string}|null)=>{
    if(!values||[values.income,values.production_cost,values.operating_expenses,values.operating_result,values.allocated_shared_expenses??"0"].every(value=>Number(value)===0))return <article className="cycle-finance-card"><strong>{title}</strong><p>No hay movimientos contables asignados a este ciclo en este periodo.</p>{values?.result_complete===false&&<p className="template-footnote">La rentabilidad sigue pendiente porque Biofloc reporta costos productivos incompletos ({costWarning(values.result_unavailable_reason)}).</p>}</article>;
    return <article className="cycle-finance-card"><strong>{title}</strong><div><span>Ingresos reconocidos</span><b>{money(values.income)}</b></div><div><span>Costos de producción registrados</span><b>{money(values.production_cost)}</b></div><div><span>Gastos operativos registrados</span><b>{money(values.operating_expenses)}</b></div><div><span>Gastos compartidos asignados</span><b>{money(values.allocated_shared_expenses??"0")}</b></div><div className="cycle-result"><span>Resultado después de asignaciones</span><b>{values.result_complete===false?"Pendiente":money(values.result_after_shared_allocations??values.operating_result)}</b></div>{values.result_complete===false&&<p className="template-footnote">No se calcula rentabilidad definitiva. {costWarning(values.result_unavailable_reason)} {Number(values.unassigned_production_cost??0)>0&&`Gastos productivos sin asignar: ${money(values.unassigned_production_cost??"0")}.`}</p>}</article>;
  };
  return <section className="vouchers-page">
    <div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> {activeOnly?"PRODUCCIÓN EN CURSO":"INTEGRACIÓN OPERATIVA"}</div><h1>{activeOnly?"Ciclos activos":"Ciclos productivos"}</h1><p className="subtitle">{activeOnly?"Consulta visual de los ciclos que están en producción. Selecciona una tarjeta para conocer sus datos, costos y evolución.":"Consulta costos productivos de Biofloc y el resultado financiero por ciclo."}</p></div>{!activeOnly&&<button className="primary-action" onClick={sync} disabled={syncing||loading} title="Traer manualmente los ciclos y costos productivos desde Biofloc ERP">{syncing?"Sincronizando ciclos y costos…":"↻ Sincronizar ciclos y costos"}</button>}</div>
    {notice&&<div className="success-message">{notice}</div>}{error&&<div className="inline-error">{error}</div>}{financeWarning&&<div className="notice">{financeWarning}</div>}
    {!activeOnly&&<section className="panel sync-status-panel"><div className="panel-heading"><div><h2>Conexión con Biofloc ERP</h2><p>Integración unidireccional y credenciales de solo lectura</p></div><span className={latestStatusClass}>{latestStatusLabel}</span></div>
      <div className="sync-summary"><div><span>Última ejecución</span><strong>{latest?.finished_at?new Date(latest.finished_at).toLocaleString("es-CO"):"—"}</strong></div><div><span>Registros leídos</span><strong>{latest?.records_read??"—"}</strong></div><div><span>Registros actualizados</span><strong>{latest?.records_written??"—"}</strong></div></div>
      {latest?.error_summary&&<p className="template-footnote">{latest.error_summary}</p>}
      <div className="sync-entities">{entities.map(entity=><span key={entity.source_entity}>{entityNames[entity.source_entity]??entity.source_entity}<strong>{entity.records}</strong></span>)}</div>
    </section>}
    <section className={activeOnly?"active-cycles-section":"panel vouchers-list-panel"}><div className="panel-heading"><div><h2>{activeOnly?"Ciclos en producción":"Ciclos recibidos"}</h2><p>{activeOnly?"Cada tarjeta representa un ciclo activo. Haz clic para abrir su información completa.":"Ciclos, costos consumidos, cantidad de registros y estado de integridad recibidos desde Biofloc. Los costos incompletos se identifican sin convertirlos en rentabilidad definitiva."}</p></div><span className="period-label">{visibleCycles.length} {activeOnly?"ACTIVOS":"CICLOS"}</span></div>
      {loading?<div className="table-empty">Consultando ciclos…</div> :visibleCycles.length===0?<div className="table-empty active-cycle-empty"><Fish size={28}/><strong>{activeOnly?"No hay ciclos en producción":"Aún no hay ciclos sincronizados"}</strong><p>{activeOnly?"Cuando exista un lote activo, su tarjeta aparecerá aquí con la información disponible.":"Ejecuta la sincronización para traer los lotes y sus costos."}</p></div>:activeOnly?<div className="active-cycle-grid">{visibleCycles.map(item=><button type="button" className={"active-cycle-card "+(selectedCode===item.lot.codigo?"selected":"")} key={item.source_id} onClick={()=>{setSelectedCode(item.lot.codigo);setCycleTab("resumen");}}><div className="active-cycle-card-top"><span className="active-cycle-icon"><Fish size={20}/></span><span className="posted-tag">{cycleStatusName(item)}</span></div><div className="active-cycle-card-title"><strong>{item.lot.codigo}</strong><span>Estanque {item.lot.estanque_id}</span></div><div className="active-cycle-card-species">{item.lot.especie?.nombre_comun??"Especie no informada"}</div><div className="active-cycle-card-stats"><div><span>Peces sembrados</span><strong>{Number(item.lot.cantidad_sembrada??0).toLocaleString("es-CO")}</strong></div><div><span>Costo directo</span><strong>{money(item.costs?.cost_detail?.costo_directo_lote??item.finance?.biofloc_direct_cost)}</strong></div></div><div className="active-cycle-card-bottom"><span>Siembra: {item.lot.fecha_siembra?new Date(item.lot.fecha_siembra+"T12:00:00").toLocaleDateString("es-CO"):"—"}</span><span className="active-cycle-open">Ver información →</span></div></button>)}</div>:<div className="voucher-table-wrap"><table className="template-table voucher-table cycle-table"><thead><tr><th>Ciclo</th><th>Estanque</th><th>Estado</th><th>Siembra</th><th>Cosecha estimada</th><th>Costo directo</th><th>Detalle de costos</th><th>Integridad</th><th>Finanzas</th></tr></thead><tbody>{visibleCycles.map(item=><tr key={item.source_id}><td className="account-code">{item.lot.codigo}</td><td>{item.lot.estanque_id}</td><td>{cycleStatusName(item)}</td><td>{new Date(item.lot.fecha_siembra+"T12:00:00").toLocaleDateString("es-CO")}</td><td>{item.lot.fecha_estimada_cosecha?new Date(item.lot.fecha_estimada_cosecha+"T12:00:00").toLocaleDateString("es-CO"):"—"}</td><td><div className="cycle-cost-summary"><strong>{money(item.costs?.cost_detail?.costo_directo_lote??item.finance?.biofloc_direct_cost)}</strong><small>Alimento: {money(item.costs?.cost_detail?.alimento)}</small><small>Alevinos: {money(item.costs?.cost_detail?.alevinos)}</small><small>Insumos Biofloc: {money(item.costs?.cost_detail?.biofloc_insumos)}</small>{Number(item.costs?.cost_detail?.otros_costos_directos??0)>0&&<small>Otros: {money(item.costs?.cost_detail?.otros_costos_directos)}</small>}</div></td><td>{item.costs?.cost_detail?.detalle?.length??0} registros</td><td>{item.costs?.finanzas?.costos_completos===true?<span className="posted-tag">Completo</span>:<span className="nature-tag" title={item.costs?.finanzas?.costos_completos_motivo??"Requiere revisión"}>Incompleto</span>}</td><td><button className="secondary-action" onClick={()=>setSelectedCode(item.lot.codigo)}>Ver detalle</button></td></tr>)}</tbody></table></div>}
    </section>
    {!activeOnly&&unassignedCosts.length>0&&<section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Costos productivos pendientes de asignar</h2><p>Gastos registrados en AquaConta que todavía no están vinculados a un ciclo ni distribuidos.</p></div><span className="nature-tag">{unassignedCosts.length} PENDIENTES</span></div><div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Fecha</th><th>Concepto</th><th>Categoría</th><th>Tercero</th><th>Valor</th></tr></thead><tbody>{unassignedCosts.map(item=><tr key={item.id}><td>{new Date(item.transaction_date+"T12:00:00").toLocaleDateString("es-CO")}</td><td>{item.description}</td><td>{item.category_name}</td><td>{item.third_party_name??"—"}</td><td>{money(item.amount)}</td></tr>)}</tbody></table></div><p className="template-footnote">Estos valores no se asignan automáticamente para evitar atribuirlos al ciclo equivocado o duplicar costos de Biofloc. Revísalos en Movimientos y asígnalos al ciclo correspondiente o a gastos compartidos.</p></section>}
    {selectedCycle&&<section className="panel cycle-detail-panel"><div className="panel-heading cycle-finance-heading"><div><h2>{activeOnly?"Información del ciclo":"Finanzas del ciclo"} {selectedCycle.lot.codigo}</h2><p>Consulta los datos productivos, costos, resultados y conciliación de este ciclo.</p></div><button type="button" className="secondary-action" onClick={()=>setSelectedCode("")}>Cerrar detalle</button></div>
      <nav className="cycle-tabs" aria-label="Secciones del ciclo">{tabButton("resumen","Resumen")}{tabButton("produccion","Producción")}{tabButton("costos","Costos Biofloc")}{tabButton("finanzas","Finanzas")}{tabButton("conciliacion","Conciliación")}</nav>
      {cycleTab==="resumen"&&<section className="cycle-overview-grid"><article className="cycle-kpi"><span>Costo directo Biofloc</span><strong>{money(selectedCostDetail?.costo_directo_lote??selectedCycle.finance?.biofloc_direct_cost)}</strong><small>Valor informado por el origen</small></article><article className="cycle-kpi"><span>Peces sembrados</span><strong>{Number(selectedCycle.lot.cantidad_sembrada??0).toLocaleString("es-CO")}</strong><small>Siembra registrada</small></article><article className="cycle-kpi"><span>Costo por pez sembrado</span><strong>{costPerFish==null?"—":money(costPerFish)}</strong><small>Indicador descriptivo, no costo final</small></article><article className="cycle-kpi"><span>Registros de costo</span><strong>{selectedCostDetail?.detalle?.length??0}</strong><small>Detalle recibido de Biofloc</small></article></section>}
      {cycleTab==="produccion"&&<section className="cycle-overview-grid"><article className="cycle-kpi"><span>Estanque</span><strong>{selectedCycle.lot.estanque_id}</strong></article><article className="cycle-kpi"><span>Especie</span><strong>{selectedCycle.lot.especie?.nombre_comun??"—"}</strong></article><article className="cycle-kpi"><span>Fecha de siembra</span><strong>{new Date(selectedCycle.lot.fecha_siembra+"T12:00:00").toLocaleDateString("es-CO")}</strong></article><article className="cycle-kpi"><span>Cosecha estimada</span><strong>{selectedCycle.lot.fecha_estimada_cosecha?new Date(selectedCycle.lot.fecha_estimada_cosecha+"T12:00:00").toLocaleDateString("es-CO"):"—"}</strong></article><article className="cycle-kpi"><span>Peces sembrados</span><strong>{Number(selectedCycle.lot.cantidad_sembrada??0).toLocaleString("es-CO")}</strong></article><article className="cycle-kpi"><span>Alimento suministrado</span><strong>{Number(selectedCostDetail?.kg_alimento_suministrado??0).toLocaleString("es-CO")} kg</strong><small>Consumo reportado por Biofloc</small></article><article className="cycle-kpi"><span>Biomasa cosechada</span><strong>{selectedCycle.costs?.productividad?.peso_cosechado_kg?`${Number(selectedCycle.costs.productividad.peso_cosechado_kg).toLocaleString("es-CO")} kg`:"—"}</strong><small>Dato reportado por el origen</small></article><article className="cycle-kpi"><span>Costo de alimentación</span><strong>{selectedCycle.costs?.eficiencia?.costo_alimentacion?money(selectedCycle.costs.eficiencia.costo_alimentacion):"—"}</strong></article><article className="cycle-kpi"><span>Costo por kilogramo</span><strong>{selectedCycle.costs?.eficiencia?.costo_por_kg?money(selectedCycle.costs.eficiencia.costo_por_kg):"—"}</strong><small>Según costos y biomasa disponibles</small></article></section>}
            {(cycleTab==="resumen"||cycleTab==="finanzas")&&<><div className="cycle-finance-context"><span className="cycle-finance-context-dot"/> <span>Comparación de resultados</span><small>Valores en pesos colombianos (COP)</small></div>
      <div className="cycle-finance-grid cycle-finance-comparison">
        {financeCard("Acumulado del ciclo",selectedCycle.finance?.accumulated??null)}
        {financeCard("Mes seleccionado",selectedCycle.finance?.monthly??null)}
      </div></>}
      {cycleTab==="finanzas"&&<section className="panel cycle-cost-detail cycle-reconciliation-panel">
        <div className="panel-heading"><div><h2>Conciliación financiera</h2><p>Compara los valores registrados con los movimientos que ya pasaron por caja o banco.</p></div></div>
        <div className="cycle-finance-grid">
          <article className="cycle-finance-card"><strong>Gastos del ciclo</strong><div><span>Gasto reconocido</span><b>{money(selectedCycle.finance?.financial_reconciliation?.expenses.recognized??0)}</b></div><div><span>Pagado</span><b>{money(selectedCycle.finance?.financial_reconciliation?.expenses.paid??0)}</b></div><div className="cycle-result"><span>Pendiente por pagar</span><b>{money(selectedCycle.finance?.financial_reconciliation?.expenses.pending??0)}</b></div></article>
          <article className="cycle-finance-card"><strong>Ingresos del ciclo</strong><div><span>Ingreso reconocido</span><b>{money(selectedCycle.finance?.financial_reconciliation?.income.recognized??0)}</b></div><div><span>Recaudado</span><b>{money(selectedCycle.finance?.financial_reconciliation?.income.collected??0)}</b></div><div className="cycle-result"><span>Pendiente por cobrar</span><b>{money(selectedCycle.finance?.financial_reconciliation?.income.receivable??0)}</b></div></article>
        </div>
        <p className="template-footnote cycle-reconciliation-note">Los costos recibidos de Biofloc y los gastos compartidos distribuidos se muestran en el costo del ciclo, pero no se cuentan como pagos de caja o banco. Así evitamos duplicar movimientos. {selectedCycle.finance?.financial_reconciliation?.scope??""}</p>
      </section>}
      {cycleTab==="resumen"&&<p className="template-footnote">Costo directo consumido informado por Biofloc: {money(selectedCycle.finance?.biofloc_direct_cost)}. AquaConta lo incorpora automáticamente al costo del ciclo cuando el detalle concilia y no hay costos manuales duplicados ni gastos productivos sin asignar. Biofloc administra las existencias físicas y sus movimientos. AquaConta conserva el registro financiero de las compras, valoriza las existencias y refleja los consumos conciliados como costos del ciclo.</p>}
      {(cycleTab==="resumen"||cycleTab==="costos"||cycleTab==="conciliacion")&&selectedCycle.costs?.cost_detail&&<section className="panel cycle-cost-detail">
        <div className="panel-heading"><div><h2>Desglose del costo directo</h2><p>Distribución de los costos detallados recibidos de Biofloc, en COP.</p></div><strong className="cycle-cost-total">{money(selectedCostDetail?.costo_directo_lote??selectedCycle.finance?.biofloc_direct_cost)}</strong></div>
        {cycleTab!=="conciliacion"&&<><div className="cycle-cost-chart-layout">
          <div className="cycle-cost-donut-wrap"><div className="cycle-cost-donut" style={{background:costChartGradient}}><div className="cycle-cost-donut-hole"><strong>{money(costBreakdownTotal)}</strong><span>Costos detallados</span></div></div></div>
          <div className="cycle-cost-legend">{costBreakdown.map(item=><div key={item.label}><span><i style={{background:item.color}}/>{item.label}</span><strong>{money(item.value)}</strong><small>{costBreakdownTotal>0?(item.value/costBreakdownTotal*100).toLocaleString("es-CO",{maximumFractionDigits:1})+"%":"0%"}</small></div>)}</div>
        </div>
        <div className="cycle-cost-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Concepto</th><th>Valor</th></tr></thead><tbody>
          <tr><td>Insumos Biofloc</td><td>{money(selectedCostDetail?.biofloc_insumos)}</td></tr>
          <tr><td>Alimento</td><td>{money(selectedCostDetail?.alimento)}</td></tr>
          <tr><td>Alevinos</td><td>{money(selectedCostDetail?.alevinos)}</td></tr>
          {Number(selectedCostDetail?.otros_costos_directos??0)>0&&<tr><td>Otros costos directos</td><td>{money(selectedCostDetail?.otros_costos_directos)}</td></tr>}
          <tr className="cycle-cost-total-row"><td>Total</td><td>{money(selectedCostDetail?.costo_directo_lote)}</td></tr>
        </tbody></table></div>
        </>}{(cycleTab==="resumen"||cycleTab==="conciliacion")&&<p className="cycle-cost-reconciliation">La suma de los conceptos detallados {Math.abs(costBreakdownTotal-Number(selectedCostDetail?.costo_directo_lote??0))<0.01?"coincide":"no coincide"} con el costo directo informado por Biofloc.</p>}
        {cycleTab==="conciliacion"&&<section className="cycle-reconciliation-detail"><div className="panel-heading"><div><h3>Conciliación de consumos e inventario</h3><p>Contraste entre los consumos atribuidos al ciclo y las salidas informadas por Biofloc.</p></div></div><div className="cycle-finance-grid"><article className="cycle-finance-card"><strong>Control de valores</strong><div><span>Costo directo detallado</span><b>{money(selectedCostDetail?.costo_directo_lote)}</b></div><div><span>Costo directo financiero</span><b>{money(selectedCycle.finance?.biofloc_direct_cost)}</b></div><div><span>Costos de estanque sin asignar</span><b>{money(selectedCostDetail?.costos_estanque_no_asignados)}</b></div><div className="cycle-result"><span>Diferencia entre fuentes</span><b>{money(Number(selectedCostDetail?.costo_directo_lote??0)-Number(selectedCycle.finance?.biofloc_direct_cost??0))}</b></div></article><article className="cycle-finance-card"><strong>Resultado del detalle</strong><div><span>Registros recibidos</span><b>{selectedCostDetail?.detalle?.length??0}</b></div><div><span>Consumos conciliados</span><b>{(selectedCostDetail?.conciliacion_biofloc??[]).filter(item=>item.conciliado).length}</b></div><div><span>Consumos por revisar</span><b>{(selectedCostDetail?.conciliacion_biofloc??[]).filter(item=>!item.conciliado).length}</b></div></article></div>{(selectedCostDetail?.conciliacion_biofloc?.length??0)>0?<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Producto</th><th>Consumido</th><th>Salida inventario</th><th>Diferencia</th><th>Estado</th></tr></thead><tbody>{selectedCostDetail?.conciliacion_biofloc?.map(item=><tr key={item.producto}><td>{item.producto}</td><td>{item.cantidad_consumida}</td><td>{item.cantidad_salida}</td><td>{item.diferencia}</td><td>{item.conciliado?<span className="posted-tag">Conciliado</span>:<span className="nature-tag">Revisar</span>}</td></tr>)}</tbody></table></div>:<p className="template-footnote">Biofloc no ha entregado filas de conciliación de consumos e inventario para este ciclo.</p>}</section>}{(cycleTab==="resumen"||cycleTab==="conciliacion")&&<div className="cycle-cost-integrity"><div><strong>Integridad de costos</strong><span className={selectedCycle.costs?.finanzas?.costos_completos===true?"posted-tag":"nature-tag"}>{selectedCycle.costs?.finanzas?.costos_completos===true?"Completo":"Incompletos"}</span></div><p>Biofloc informa <code>{selectedCycle.costs?.finanzas?.costos_completos_motivo??"Estado de integridad no informado"}</code>. Aunque el detalle suma {money(selectedCostDetail?.costo_directo_lote)} y los costos de estanque sin asignar aparecen en {money(selectedCostDetail?.costos_estanque_no_asignados)}, el origen no autoriza a declarar completa la rentabilidad.</p></div>}
        {!activeOnly&&(cycleTab==="resumen"||cycleTab==="conciliacion")&&<p className="cycle-cost-inventory-note">También se reciben {inventory.length} referencias de inventario: {inventory.map(item=>item.nombre).filter(Boolean).join(", ")}. Las existencias físicas se modifican en Biofloc; AquaConta muestra su valorización financiera y la conciliación de los movimientos sincronizados.</p>}
        {(cycleTab==="costos"||cycleTab==="resumen")&&<details className="cycle-cost-raw-details"><summary>Ver los {selectedCostDetail?.detalle?.length??0} registros individuales y conciliación</summary>
          <div className="cycle-cost-metrics"><div><span>Alimento suministrado</span><strong>{Number(selectedCostDetail?.kg_alimento_suministrado??0).toLocaleString("es-CO")} kg</strong></div><div><span>Peces sembrados</span><strong>{selectedCostDetail?.peces_sembrados??"—"}</strong></div><div><span>Costos de estanque sin asignar</span><strong>{money(selectedCostDetail?.costos_estanque_no_asignados)}</strong></div></div>
          <div className="cycle-cost-filter"><label>Filtrar categoría <select value={costCategoryFilter} onChange={e=>setCostCategoryFilter(e.target.value)}><option value="TODOS">Todas las categorías</option>{costCategories.map(category=><option key={category} value={category}>{category}</option>)}</select></label></div>{costRows.length>0&&<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Fecha</th><th>Categoría</th><th>Concepto</th><th>Cantidad</th><th>Valor</th></tr></thead><tbody>{costRows.map((item,index)=><tr key={item.referencia_tipo+"-"+item.referencia_id+"-"+index}><td>{item.fecha.slice(0,10)}</td><td>{item.categoria}</td><td>{item.concepto}</td><td>{item.cantidad??"—"} {item.unidad??""}</td><td>{money(item.costo_total)}</td></tr>)}</tbody></table></div>}
          {(selectedCostDetail?.conciliacion_biofloc?.length??0)>0&&<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Producto</th><th>Consumido</th><th>Salida inventario</th><th>Diferencia</th><th>Estado</th></tr></thead><tbody>{selectedCostDetail?.conciliacion_biofloc?.map(item=><tr key={item.producto}><td>{item.producto}</td><td>{item.cantidad_consumida}</td><td>{item.cantidad_salida}</td><td>{item.diferencia}</td><td>{item.conciliado?"Conciliado":"Revisar"}</td></tr>)}</tbody></table></div>}
        </details>}
        {cycleTab==="costos"&&monthlyCostTrend.length>0&&<section className="cycle-monthly-trend"><h3>Evolución mensual de costos detallados</h3>{monthlyCostTrend.map(([month,value])=><div className="cycle-month-row" key={month}><span>{month}</span><div><i style={{width:`${Math.max(2,value/Math.max(...monthlyCostTrend.map(([,v])=>v))*100)}%`}}/></div><strong>{money(value)}</strong></div>)}</section>}
      </section>}
      {!selectedCycle.costs?.cost_detail&&<p className="template-footnote">{activeOnly?"Biofloc todavía no ha entregado el detalle de costos de este ciclo. Los datos productivos disponibles se mantienen visibles; el desglose aparecerá cuando el origen lo proporcione.":"El detalle de costos de Biofloc todavía no está sincronizado. Pulsa «Sincronizar ciclos y costos» para actualizarlo manualmente."}</p>}
    </section>}
    {!activeOnly&&<p className="template-footnote">Las cifras acumuladas y mensuales se calculan con ingresos y gastos registrados en AquaConta. Los resultados se muestran como pendientes cuando la conciliación productiva no está completa.</p>}
  </section>;
}



type BioflocExpenseRow = {
  source_external_id:string;
  payload:{fecha:string;descripcion:string;valor:string;proveedor?:string|null;lote_id?:number|null;estanque_id?:number|string|null;origen?:string;categoria?:string;cash_location?:"CASH"|"BANK"|null;cash_location_label?:string|null};
  allocation_status:string|null;allocation_method:string|null;allocated_total:string|null;
  allocations:{cycle_external_id:string;amount:string;percentage:string}[];
};
type AllocationDraft={cycle_external_id:string;amount:string};
function SharedExpensesPage({token,onRegister}:{token:string;onRegister:()=>void}){
  const [expenses,setExpenses]=useState<BioflocExpenseRow[]>([]);
  const [cycles,setCycles]=useState<{code:string;tank:number|null;startDate:string;closeDate:string|null;status:string}[]>([]);
  const [categories,setCategories]=useState<SimpleCategory[]>([]);
  const [loading,setLoading]=useState(true);const [allocating,setAllocating]=useState("");
  const [editingId,setEditingId]=useState("");const [manualRows,setManualRows]=useState<AllocationDraft[]>([]);
  const [correcting,setCorrecting]=useState<BioflocExpenseRow|null>(null);
  const [correction,setCorrection]=useState({category_id:"",description:"",amount:"",transaction_date:"",third_party_name:"",cash_location:"BANK" as "CASH"|"BANK"});
  const [error,setError]=useState("");const [notice,setNotice]=useState("");
  const currentDate=todayInBogota();
  const [selectedYear,setSelectedYear]=useState(currentDate.slice(0,4));
  const [selectedMonth,setSelectedMonth]=useState(currentDate.slice(5,7));
  const monthNames=["Enero","Febrero","Marzo","Abril","Mayo","Junio","Julio","Agosto","Septiembre","Octubre","Noviembre","Diciembre"];
  const yearOptions=Array.from(new Set([currentDate.slice(0,4),...expenses.map(expense=>String(expense.payload.fecha).slice(0,4)),selectedYear])).filter(Boolean).sort((a,b)=>Number(b)-Number(a));
  const yearExpenses=expenses.filter(expense=>String(expense.payload.fecha).slice(0,4)===selectedYear);
  const monthSummaries=monthNames.map((name,index)=>{
    const key=String(index+1).padStart(2,"0");
    const records=yearExpenses.filter(expense=>String(expense.payload.fecha).slice(5,7)===key);
    return {key,name,records,total:records.reduce((sum,expense)=>sum+Number(expense.payload.valor||0),0)};
  });
  const selectedSummary=monthSummaries.find(month=>month.key===selectedMonth)??monthSummaries[0];
  const annualTotal=yearExpenses.reduce((sum,expense)=>sum+Number(expense.payload.valor||0),0);
  const annualDistributed=yearExpenses.filter(expense=>expense.allocation_status==="POSTED").reduce((sum,expense)=>sum+Number(expense.allocated_total||0),0);
  const selectedExpenses=[...(selectedSummary?.records??[])].sort((a,b)=>String(b.payload.fecha).localeCompare(String(a.payload.fecha)));
  const money=(value:string|number|undefined)=>new Intl.NumberFormat("es-CO",{style:"currency",currency:"COP",maximumFractionDigits:2}).format(Number(value||0));
  async function load(){
    setLoading(true);setError("");setExpenses([]);setCycles([]);
    try{
      const headers={Authorization:"Bearer "+token};
      const expenseResponse=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/shared-expenses",{headers});
      if(!expenseResponse.ok)throw new Error("No fue posible cargar los gastos compartidos.");
      const expenseData=await expenseResponse.json();
      setExpenses(Array.isArray(expenseData.expenses)?expenseData.expenses:[]);
      // Categories are only needed for editing/correcting an expense; they must
      // never prevent the expense history itself from rendering.
      try{
        const categoryResponse=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/categories",{headers});
        if(!categoryResponse.ok)throw new Error("No fue posible cargar las categorías de gastos.");
        const categoryData=await categoryResponse.json();
        setCategories((Array.isArray(categoryData.categories)?categoryData.categories:[]).filter((item:SimpleCategory)=>item.category_type==="EXPENSE"));
      }catch{
        setCategories([]);
      }
      const cycleResponse=await fetch(import.meta.env.VITE_API_URL+"/api/v1/integrations/biofloc/cycles",{headers});
      if(cycleResponse.ok){
        const cycleData=await cycleResponse.json();
        setCycles((cycleData.cycles??[]).map((c:BioflocCycle)=>({code:c.lot.codigo,tank:c.lot.estanque_id,startDate:String(c.lot.fecha_siembra??"").slice(0,10),closeDate:c.lot.fecha_cierre?String(c.lot.fecha_cierre).slice(0,10):null,status:String(typeof c.lot.estado==="string"?c.lot.estado:c.lot.estado?.nombre??"").trim().toUpperCase()})));
      }else{
        setCycles([]);
      }
    }catch(reason){setError(reason instanceof Error?reason.message:"Error de conexión.");}
    finally{setLoading(false);}
  }
  useEffect(()=>{void load();},[token]);
  async function allocate(id:string){
    setAllocating(id);setError("");setNotice("");
    try{
      const response=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/shared-expenses/"+encodeURIComponent(id)+"/allocations/equal",{method:"POST",headers:{Authorization:"Bearer "+token}});
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible distribuir el gasto.");
      setNotice("Gasto distribuido en "+data.allocations.length+" ciclos por un total de "+money(data.total_amount)+".");
      await load();
    }catch(reason){setError(reason instanceof Error?reason.message:"Error al distribuir.");}
    finally{setAllocating("");}
  }
  function startCorrection(expense:BioflocExpenseRow){
    setCorrecting(expense);
    setCorrection({
      category_id:categories.find(item=>item.name===expense.payload.categoria)?.id??categories[0]?.id??"",
      description:expense.payload.descripcion,amount:expense.payload.valor,
      transaction_date:String(expense.payload.fecha).slice(0,10),
      third_party_name:expense.payload.proveedor??"",
      cash_location:expense.payload.cash_location==="CASH"?"CASH":"BANK"
    });
    setEditingId("");setError("");setNotice("");
  }
  async function saveCorrection(event:FormEvent<HTMLFormElement>){
    event.preventDefault();if(!correcting)return;
    setAllocating(correcting.source_external_id);setError("");setNotice("");
    try{
      const response=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/shared-expenses/"+encodeURIComponent(correcting.source_external_id),{
        method:"PUT",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},
        body:JSON.stringify({...correction,third_party_name:correction.third_party_name.trim()||null})
      });
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible corregir el gasto compartido.");
      setCorrecting(null);
      setNotice("Gasto corregido. Se revirtió el pago anterior y se registró el pago corregido. La distribución anterior quedó revertida; vuelve a distribuir el gasto.");
      await load();
    }catch(reason){setError(reason instanceof Error?reason.message:"Error al corregir el gasto compartido.");}
    finally{setAllocating("");}
  }
  function startManual(expense:BioflocExpenseRow){
    setEditingId(expense.source_external_id);
    setManualRows(expense.allocations.length?expense.allocations.map(a=>({cycle_external_id:a.cycle_external_id,amount:a.amount})):[{cycle_external_id:"",amount:expense.payload.valor}]);
    setError("");
  }
  async function saveManual(event:FormEvent<HTMLFormElement>,expense:BioflocExpenseRow){
    event.preventDefault();setAllocating(expense.source_external_id);setError("");setNotice("");
    try{
      const response=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/shared-expenses/"+encodeURIComponent(expense.source_external_id)+"/allocations",{
        method:"PUT",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},
        body:JSON.stringify({allocations:manualRows})
      });
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible guardar la distribución manual.");
      setEditingId("");setNotice("Distribución manual guardada y versión anterior conservada en el historial.");await load();
    }catch(reason){setError(reason instanceof Error?reason.message:"Error al guardar la distribución.");}
    finally{setAllocating("");}
  }
  const manualTotal=manualRows.reduce((sum,row)=>sum+Number(row.amount||0),0);
  return <section className="vouchers-page">
    <div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> COSTOS INDIRECTOS</div><h1>Gastos compartidos</h1><p className="subtitle">Registra un gasto en AquaConta, márcalo como compartido y después distribúyelo entre los ciclos.</p></div><button className="primary-action" onClick={onRegister}>+ Registrar gasto compartido</button></div>
    {notice&&<div className="success-message">{notice}</div>}{error&&<div className="inline-error">{error}</div>}
    <div className="notice"><div className="notice-icon"><Wallet size={18}/></div><div><strong>Distribución igual y trazable</strong><p>Los gastos generales se reparten entre ciclos activos. Los gastos de estanque se limitan a ciclos del mismo estanque. Los centavos se concilian exactamente. Los ajustes manuales conservan las versiones anteriores.</p></div></div>
    <section className="panel vouchers-list-panel shared-expenses-year-panel">
      <div className="shared-expenses-year-heading">
        <div><h2>Resumen anual de gastos</h2><p>Consulta los gastos compartidos por mes. Selecciona un mes para ver sus registros y administrar sus distribuciones.</p></div>
        <label className="shared-expenses-year-select">Año<select value={selectedYear} onChange={event=>setSelectedYear(event.target.value)}>{yearOptions.map(year=><option key={year} value={year}>{year}</option>)}</select></label>
      </div>
      {loading?<div className="table-empty">Cargando gastos…</div>:expenses.length===0?<div className="table-empty"><strong>No hay gastos compartidos</strong><p>Cuando registres un gasto y marques «Es un gasto compartido», aparecerá aquí. Los gastos normales y los costos directos no se incluyen.</p></div>:<>
        <div className="shared-expenses-annual-metrics">
          <div><span>Total de gastos registrados en {selectedYear}</span><strong>{money(annualTotal)}</strong></div>
          <div><span>Gastos registrados</span><strong>{yearExpenses.length}</strong></div>
          <div><span>Total distribuido</span><strong>{money(annualDistributed)}</strong></div>
        </div>
        <div className="shared-expenses-month-grid" aria-label="Seleccionar mes">
          {monthSummaries.map(month=><button type="button" key={month.key} className={selectedMonth===month.key?"shared-expenses-month-card selected":"shared-expenses-month-card"} onClick={()=>{setSelectedMonth(month.key);setCorrecting(null);setEditingId("");}}>
            <span className="shared-expenses-month-name">{month.name}</span>
            <strong>{money(month.total)}</strong>
            <span className="shared-expenses-month-count">{month.records.length} {month.records.length===1?"gasto":"gastos"}</span>
            <span className={month.records.length?"shared-expenses-month-indicator has-records":"shared-expenses-month-indicator"} />
          </button>)}
        </div>
        <div className="shared-expenses-month-detail">
          <div className="shared-expenses-detail-heading">
            <div><span className="eyebrow">DETALLE MENSUAL</span><h2>{selectedSummary?.name} {selectedYear}</h2><p>{selectedExpenses.length} {selectedExpenses.length===1?"registro":"registros"} · Total {money(selectedSummary?.total??0)}</p></div>
            <span className="period-label">{selectedExpenses.length} REGISTROS</span>
          </div>
          {selectedExpenses.length===0?<div className="shared-expenses-empty-month"><strong>Sin gastos en {selectedSummary?.name.toLowerCase()}</strong><p>Este mes no tiene gastos compartidos registrados. Puedes seleccionar otro mes en el resumen anual.</p></div>:<div className="shared-expense-list">{selectedExpenses.map(expense=><article className="shared-expense-row" key={expense.source_external_id}>
            <div className="shared-expense-main"><div><strong>{expense.payload.descripcion}</strong><span>{new Date(expense.payload.fecha+"T12:00:00").toLocaleDateString("es-CO")} · {"AquaConta · "+(expense.payload.categoria||"Gasto general")} · {expense.payload.proveedor||"Sin proveedor"} · {expense.payload.cash_location_label??(expense.payload.cash_location==="CASH"?"Caja":"Banco")} · {expense.payload.estanque_id?"Estanque "+expense.payload.estanque_id:expense.payload.lote_id?"Costo directo de lote":"Gasto general"}</span></div><b>{money(expense.payload.valor)}</b></div><div className="expense-allocation-actions"><button className="secondary-action" onClick={()=>startCorrection(expense)}>Editar gasto</button></div>
            {correcting?.source_external_id===expense.source_external_id&&<form className="manual-allocation-form shared-expense-correction-form" onSubmit={saveCorrection}>
               <div className="manual-allocation-heading"><div><strong>Editar gasto compartido</strong><span>Actualiza los datos del gasto y su pago. El historial se conservará.</span></div><span className="correction-audit-note">Corrección auditada</span></div>
               <div className="form-grid shared-expense-correction-grid">
                 <label>Concepto<select value={correction.category_id} onChange={e=>setCorrection(v=>({...v,category_id:e.target.value}))} required>{categories.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
                 <label>Descripción<input value={correction.description} onChange={e=>setCorrection(v=>({...v,description:e.target.value}))} minLength={3} maxLength={240} required/></label>
                 <label>Valor total (COP)<MoneyInput min="0.01" value={correction.amount} onChange={value=>setCorrection(v=>({...v,amount:value}))} required/></label>
                 <label>Fecha<input type="date" value={correction.transaction_date} onChange={e=>setCorrection(v=>({...v,transaction_date:e.target.value}))} required/></label>
                 <label>Proveedor<input value={correction.third_party_name} onChange={e=>setCorrection(v=>({...v,third_party_name:e.target.value}))} maxLength={180} placeholder="Proveedor (opcional)"/></label>
                 <label>Cuenta de pago<select value={correction.cash_location} onChange={e=>setCorrection(v=>({...v,cash_location:e.target.value as "CASH"|"BANK"}))}><option value="CASH">Caja</option><option value="BANK">Banco</option></select></label>
               </div>
               <div className="manual-allocation-footer"><button className="primary-action" disabled={allocating===expense.source_external_id||!correction.category_id}>{allocating===expense.source_external_id?"Guardando…":"Guardar corrección"}</button><button type="button" className="secondary-action" onClick={()=>setCorrecting(null)}>Cancelar</button></div>
             </form>}{expense.payload.lote_id?<div className="expense-allocation-note">Costo asociado directamente al lote; no requiere distribución.</div>:expense.allocation_status==="POSTED"?<div className="expense-allocation-detail"><span className="posted-tag">{expense.allocation_method==="MANUAL"?"Distribución manual":"Distribuido por partes iguales"}</span><span>Total asignado {money(expense.allocated_total??"0")}</span><div>{expense.allocations.map(a=><span key={a.cycle_external_id}>{a.cycle_external_id}: <b>{money(a.amount)}</b> ({Number(a.percentage).toFixed(2)}%)</span>)}</div><button className="secondary-action" onClick={()=>startManual(expense)}>Ajustar distribución</button></div>:<div className="expense-allocation-actions"><span>Sin distribuir</span><div><button className="secondary-action" onClick={()=>allocate(expense.source_external_id)} disabled={allocating===expense.source_external_id}>{allocating===expense.source_external_id?"Distribuyendo…":"Distribuir por partes iguales"}</button><button className="secondary-action" onClick={()=>startManual(expense)}>Distribución manual</button></div></div>}
            {editingId===expense.source_external_id&&<form className="manual-allocation-form" onSubmit={event=>saveManual(event,expense)}><div className="manual-allocation-heading"><strong>Distribución manual</strong><span>La suma debe ser {money(expense.payload.valor)}</span></div>{manualRows.map((row,index)=><div className="manual-allocation-row" key={index}><label>Ciclo<select value={row.cycle_external_id} onChange={e=>setManualRows(current=>current.map((item,i)=>i===index?{...item,cycle_external_id:e.target.value}:item))} required><option value="">Seleccionar ciclo</option>{cycles.filter(c=>(expense.payload.estanque_id==null||String(c.tank)===String(expense.payload.estanque_id))&&Boolean(c.startDate)&&c.startDate<=String(expense.payload.fecha).slice(0,10)&&(c.closeDate?c.closeDate>=String(expense.payload.fecha).slice(0,10):c.status==="ACTIVO")).map(c=><option key={c.code} value={c.code}>{c.code} · Estanque {c.tank??"—"}</option>)}</select></label><label>Valor asignado<MoneyInput min="0.01" value={row.amount} onChange={value=>setManualRows(current=>current.map((item,i)=>i===index?{...item,amount:value}:item))} required/></label>{manualRows.length>1&&<button type="button" className="remove-line" onClick={()=>setManualRows(current=>current.filter((_,i)=>i!==index))}>×</button>}</div>)}<div className="manual-allocation-footer"><button type="button" className="secondary-action" onClick={()=>setManualRows(current=>[...current,{cycle_external_id:"",amount:""}])}>+ Agregar ciclo</button><span className={Math.round(manualTotal*100)===Math.round(Number(expense.payload.valor)*100)?"balanced":"unbalanced"}>Distribuido: {money(manualTotal)}</span><button className="primary-action" disabled={allocating===expense.source_external_id||Math.round(manualTotal*100)!==Math.round(Number(expense.payload.valor)*100)||manualRows.some(row=>!row.cycle_external_id||Number(row.amount)<=0)}>{allocating===expense.source_external_id?"Guardando…":"Guardar distribución"}</button><button type="button" className="secondary-action" onClick={()=>setEditingId("")}>Cancelar</button></div></form>}
          </article>)}</div>}
        </div>
      </>}
    </section>
  </section>;
}


type SimpleCategory = { id: string; name: string; category_type: "INCOME" | "EXPENSE" };
type SimpleCashMovement = { id:string; transaction_id?:string|null; movement_type:"INCOME"|"EXPENSE"; cash_location:"CASH"|"BANK"; amount:string; movement_date:string; description:string; reversal_of_movement_id?:string|null };
type SimpleTransaction = {
  id: string; transaction_type: "INCOME" | "EXPENSE"; description: string; amount: string;
  transaction_date: string; due_date: string | null; cycle_external_id: string | null;
  third_party_name: string | null; status: string; paid_amount: string; pending_amount: string;
  category_name: string; category_id: string; quantity_kg?: string|null; unit_price_per_kg?: string|null; is_shared_expense?: boolean; tank_external_id?: string|null; simple_loan_id?: string|null;
};
function SimpleFinancePage({ token, filter, openSharedExpense = false, salesOnly = false }: { token: string; filter?: "INCOME" | "EXPENSE"; openSharedExpense?: boolean; salesOnly?: boolean }) {
  const [categories,setCategories]=useState<SimpleCategory[]>([]);
  const [transactions,setTransactions]=useState<SimpleTransaction[]>([]);
  const [cashMovements,setCashMovements]=useState<SimpleCashMovement[]>([]);
  const [aging,setAging]=useState<Record<string,{document_count:number;balance:string}>|null>(null);
  const [showForm,setShowForm]=useState(false);
  const [type,setType]=useState<"INCOME"|"EXPENSE">(filter??(salesOnly?"INCOME":"EXPENSE"));
  const [category,setCategory]=useState("");
  const [description,setDescription]=useState("");
  const [amount,setAmount]=useState("");
  const [quantityKg,setQuantityKg]=useState("");
  const [unitPricePerKg,setUnitPricePerKg]=useState("");
  const [transactionDate,setTransactionDate]=useState(todayInBogota());
  const [dueDate,setDueDate]=useState("");
  const [cycle,setCycle]=useState("");
  const [thirdParty,setThirdParty]=useState("");
  const [isSharedExpense,setIsSharedExpense]=useState(false);
  const [registerFixedAsset,setRegisterFixedAsset]=useState(false);
  const [fixedAssetName,setFixedAssetName]=useState("");
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [loading,setLoading]=useState(true);
  const [saving,setSaving]=useState(false);
  const [settling,setSettling]=useState<SimpleTransaction|null>(null);
  const [editing,setEditing]=useState<SimpleTransaction|null>(null);
  const [settlementAmount,setSettlementAmount]=useState("");
  const [cashLocation,setCashLocation]=useState<"CASH"|"BANK">("BANK");
  const [movementDate,setMovementDate]=useState(todayInBogota());
  const [settlementKey,setSettlementKey]=useState("");
  const [month,setMonth]=useState("");
  const api=import.meta.env.VITE_API_URL;
  const headers={Authorization:"Bearer "+token,"Content-Type":"application/json"};
  const cop=(value:string|number)=>new Intl.NumberFormat("es-CO",{style:"currency",currency:"COP",maximumFractionDigits:0}).format(Number(value||0));
  async function load(){
    setLoading(true);setError("");setNotice("");
    // Nunca conservar resultados de otra vista mientras se solicita el nuevo filtro.
    setTransactions([]);
    setCashMovements([]);
    setAging(null);
    const params=new URLSearchParams();
    if(month)params.set("month",month);
    if(filter){params.set("transaction_type",filter);params.set("open_only","true");}
    if(filter==="INCOME")params.set("exclude_owner_contributions","true");
    if(salesOnly){params.set("transaction_type","INCOME");params.set("category_name","Venta de pescado");}
    const query=params.toString();
    try{
      if(!filter&&!salesOnly){
        const movementResponse=await fetch(api+"/api/v1/finance/cash-movements"+(month?"?month="+month:""),{headers});
        if(!movementResponse.ok)throw new Error("No fue posible cargar los movimientos de dinero.");
        const movementData=await movementResponse.json();
        setCashMovements(Array.isArray(movementData.movements)?movementData.movements:[]);
      }else{
        const transactionResponse=await fetch(api+"/api/v1/finance/transactions"+(query?"?"+query:""),{headers});
        if(!transactionResponse.ok)throw new Error("No fue posible cargar las cuentas pendientes.");
        const transactionData=await transactionResponse.json();
        setTransactions(Array.isArray(transactionData.transactions)?transactionData.transactions:[]);
      }
    }catch(e){
      setTransactions([]);setCashMovements([]);
      setError(e instanceof Error?e.message:"Error al cargar los movimientos");
    }
    const [categoryResult,agingResult]=await Promise.allSettled([
      fetch(api+"/api/v1/finance/categories",{headers}),
      filter?fetch(api+"/api/v1/financial-documents/aging",{headers}):Promise.resolve(null)
    ]);
    if(categoryResult.status==="fulfilled"&&categoryResult.value.ok){
      try{
        const categoryData=await categoryResult.value.json();
        const loadedCategories=Array.isArray(categoryData.categories)?categoryData.categories:[];
        const selectableCategories=loadedCategories.filter((item:SimpleCategory)=>!(item.category_type==="EXPENSE"&&["Alimento","Alevinos","Insumos de biofloc"].includes(item.name)));
        setCategories(selectableCategories);
        if(!category&&selectableCategories.length)setCategory(selectableCategories.find((x:SimpleCategory)=>x.category_type===type)?.id??selectableCategories[0].id);
      }catch{setError(current=>current||"No fue posible cargar las categorías.");}
    }else if(categoryResult.status==="rejected"||categoryResult.value?.ok===false){
      setError(current=>current||"Los movimientos cargaron, pero no fue posible cargar las categorías.");
    }
    if(agingResult.status==="fulfilled"&&agingResult.value&&agingResult.value.ok){
      try{
        const agingData=await agingResult.value.json();
        setAging(filter==="INCOME"?agingData.receivable:agingData.payable);
      }catch{setAging(null);}
    }else if(!filter){setAging(null);}
    setLoading(false);
  }
  useEffect(()=>{void load();},[token,month,filter,salesOnly]);
  useEffect(()=>{if(filter){setType(filter);setShowForm(false);setSettling(null);}else if(salesOnly){setType("INCOME");setShowForm(false);setSettling(null);}},[filter,salesOnly]);
  useEffect(()=>{if(openSharedExpense){setType("EXPENSE");setIsSharedExpense(true);setShowForm(true);setSettling(null);}},[openSharedExpense]);
  const selectedCategory=categories.find(c=>c.id===category);
  const isFishSale=type==="INCOME"&&selectedCategory?.name==="Venta de pescado";
  const isEquipmentPurchase=type==="EXPENSE"&&selectedCategory?.name==="Equipos";
  useEffect(()=>{const match=salesOnly?categories.find(c=>c.category_type==="INCOME"&&c.name==="Venta de pescado"):categories.find(c=>c.category_type===type);if(match)setCategory(match.id);},[type,categories,salesOnly]);
  async function save(e:FormEvent){
    e.preventDefault();setSaving(true);setError("");setNotice("");
    try{
      const response=await fetch(api+"/api/v1/finance/transactions"+(editing?"/"+editing.id:""),{method:editing?"PUT":"POST",headers,body:JSON.stringify({
        category_id:category,transaction_type:type,description,amount,transaction_date:transactionDate,
        quantity_kg:isFishSale?quantityKg:null,unit_price_per_kg:isFishSale?unitPricePerKg:null,
        due_date:dueDate||null,cycle_external_id:cycle.trim()||null,third_party_name:thirdParty.trim()||null,
        is_shared_expense:type==="EXPENSE"&&isSharedExpense,
        register_fixed_asset:!editing&&registerFixedAsset,
        fixed_asset_name:!editing&&registerFixedAsset?fixedAssetName.trim():null,
        record_immediately:!filter&&!salesOnly,cash_location:!filter&&!salesOnly?cashLocation:null
      })});
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible guardar.");
      const successMessage=editing?"Movimiento corregido. Se conservó el historial de cambios.":!filter&&!salesOnly?(openSharedExpense?"Gasto compartido registrado y pagado en ":"Movimiento de dinero registrado en ")+(cashLocation==="CASH"?"Caja":"Banco")+".":"Cuenta pendiente registrada correctamente.";
      setEditing(null);setDescription("");setAmount("");setQuantityKg("");setUnitPricePerKg("");setDueDate("");setCycle("");setThirdParty("");setIsSharedExpense(false);setRegisterFixedAsset(false);setFixedAssetName("");setShowForm(false);
      await load();setNotice(successMessage);
    }catch(e){setError(e instanceof Error?e.message:"Error al guardar");}
    finally{setSaving(false);}
  }
  function editTransaction(transaction:SimpleTransaction){
    if(Number(transaction.paid_amount)>0){setError("Esta operación ya tiene cobros o pagos. Revierte primero cada movimiento en Caja y Banco.");return;}
    setEditing(transaction);setType(transaction.transaction_type);setCategory(transaction.category_id);setDescription(transaction.description);
    setAmount(transaction.amount);setQuantityKg(transaction.quantity_kg??"");setUnitPricePerKg(transaction.unit_price_per_kg??"");
    setTransactionDate(transaction.transaction_date);setDueDate(transaction.due_date??"");setCycle(transaction.cycle_external_id??"");
    setThirdParty(transaction.third_party_name??"");setIsSharedExpense(Boolean(transaction.is_shared_expense));
    setShowForm(true);setSettling(null);setError("");setNotice("");
    window.scrollTo({top:0,behavior:"smooth"});
  }
  async function cancelTransaction(transaction:SimpleTransaction){
    if(!window.confirm("¿Cancelar esta operación? No se eliminará del historial. Si tiene una distribución compartida confirmada, se revertirá conservando su historial. Primero debes revertir cualquier pago o cobro."))return;
    setSaving(true);setError("");setNotice("");
    try{
      const response=await fetch(api+"/api/v1/finance/transactions/"+transaction.id+"/cancel",{method:"POST",headers});
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible cancelar la operación.");
      setNotice("Operación cancelada. El registro permanece en el historial.");await load();
    }catch(e){setError(e instanceof Error?e.message:"Error al cancelar");}
    finally{setSaving(false);}
  }
  async function settle(e:FormEvent){
    e.preventDefault();if(!settling)return;setSaving(true);setError("");
    try{
      const key=settlementKey||crypto.randomUUID();
      if(!settlementKey)setSettlementKey(key);
      const response=await fetch(api+"/api/v1/finance/transactions/"+settling.id+"/settlements",{method:"POST",headers,body:JSON.stringify({
        idempotency_key:key,amount:settlementAmount,movement_date:movementDate,cash_location:cashLocation
      })});
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible registrar el movimiento de dinero.");
      setNotice("Cobro o pago registrado correctamente.");setSettling(null);setSettlementAmount("");setSettlementKey("");await load();
    }catch(e){setError(e instanceof Error?e.message:"Error al registrar");}
    finally{setSaving(false);}
  }
  // Defensa en el cliente: cada vista aplica su propio criterio aunque la API
  // devuelva registros adicionales por una versión desactualizada o un filtro omitido.
  const visibleTransactions=salesOnly
    ? transactions.filter(t=>t.transaction_type==="INCOME"&&t.category_name==="Venta de pescado"&&Number(t.quantity_kg)>0&&Number(t.unit_price_per_kg)>0&&t.status!=="CANCELLED")
    : filter==="INCOME"
      ? transactions.filter(t=>t.transaction_type==="INCOME"&&t.category_name!=="Aportes del propietario"&&t.status!=="CANCELLED"&&Number(t.pending_amount)>0)
      : filter==="EXPENSE"
        ? transactions.filter(t=>t.transaction_type==="EXPENSE"&&t.status!=="CANCELLED"&&Number(t.pending_amount)>0)
        : transactions;
  const isTransferMovement=(m:SimpleCashMovement)=>m.description.startsWith("Traslado a ")||m.description.startsWith("Traslado desde ");
  const cashEffect=(m:SimpleCashMovement)=>(m.movement_type==="INCOME"?1:-1)*Number(m.amount||0);
  const operatingMovements=cashMovements.filter(m=>!isTransferMovement(m));
  const moneyCards=[
    {label:"Entradas de dinero",value:cop(operatingMovements.reduce((sum,m)=>sum+Math.max(0,cashEffect(m)),0))},
    {label:"Salidas de dinero",value:cop(operatingMovements.reduce((sum,m)=>sum+Math.max(0,-cashEffect(m)),0))},
    {label:"Balance neto",value:cop(operatingMovements.reduce((sum,m)=>sum+cashEffect(m),0))},
    {label:"Movimientos realizados",value:String(cashMovements.length)}
  ];
  const monthlyCashTrend = (() => {
    const totals = new Map<string,{income:number;expense:number}>();
    for (const movement of cashMovements) {
      if (isTransferMovement(movement)) continue;
      const key = String(movement.movement_date).slice(0,7);
      if (key.length !== 7 || key[4] !== "-") continue;
      const row = totals.get(key) ?? {income:0,expense:0};
      const amount = Number(movement.amount || 0);
      if (movement.movement_type === "INCOME") row.income += amount;
      else row.expense += amount;
      totals.set(key,row);
    }
    return [...totals.entries()].sort(([a],[b])=>a.localeCompare(b)).map(([key,row])=>({
      key,label:new Intl.DateTimeFormat("es-CO",{month:"short",year:"2-digit",timeZone:"UTC"}).format(new Date(key+"-01T12:00:00Z")),...row
    }));
  })();
  const activeSales=visibleTransactions.filter(t=>t.status!=="CANCELLED");
  const openAmount=visibleTransactions.reduce((sum,t)=>sum+Math.max(0,Number(t.pending_amount)),0);
  const originalAmount=visibleTransactions.reduce((sum,t)=>sum+Number(t.amount||0),0);
  const settledAmount=visibleTransactions.reduce((sum,t)=>sum+Number(t.paid_amount||0),0);
  const salesKg=activeSales.reduce((sum,t)=>sum+Number(t.quantity_kg||0),0);
  const pageMoneyCards=salesOnly?[
    {label:"Ventas registradas",value:cop(activeSales.reduce((sum,t)=>sum+Number(t.amount||0),0))},
    {label:"Kilos vendidos",value:salesKg.toLocaleString("es-CO",{maximumFractionDigits:3})+" kg"},
    {label:"Cobrado",value:cop(activeSales.reduce((sum,t)=>sum+Number(t.paid_amount||0),0))},
    {label:"Pendiente por cobrar",value:cop(activeSales.reduce((sum,t)=>sum+Math.max(0,Number(t.pending_amount)),0))}
  ]:filter==="INCOME"?[
    {label:"Total por cobrar",value:cop(openAmount)},
    {label:"Valor original",value:cop(originalAmount)},
    {label:"Ya cobrado",value:cop(settledAmount)},
    {label:"Documentos abiertos",value:String(visibleTransactions.length)}
  ]:filter==="EXPENSE"?[
    {label:"Total por pagar",value:cop(openAmount)},
    {label:"Valor original",value:cop(originalAmount)},
    {label:"Ya pagado",value:cop(settledAmount)},
    {label:"Documentos abiertos",value:String(visibleTransactions.length)}
  ]:moneyCards;
  const isOverdue=(t:SimpleTransaction)=>Boolean(t.due_date&&Number(t.pending_amount)>0&&t.due_date<todayInBogota());
  return <section className="vouchers-page">
    <div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> FINANZAS</div><h1>{salesOnly?"Ventas de pescado":openSharedExpense?"Registrar gasto compartido":filter==="INCOME"?"Cuentas por cobrar":filter==="EXPENSE"?"Cuentas por pagar":"Movimientos financieros"}</h1><p className="subtitle">{salesOnly?"Consulta exclusivamente las ventas de pescado registradas.":filter==="INCOME"?"Consulta únicamente los ingresos pendientes o parciales por cobrar.":filter==="EXPENSE"?"Consulta únicamente los gastos pendientes o parciales por pagar.":"Consulta todos los ingresos, gastos y movimientos financieros."}</p></div><button className="primary-action" onClick={()=>{setShowForm(v=>!v);setEditing(null);setSettling(null);}}> {showForm?"Cancelar":salesOnly?"+ Registrar venta":openSharedExpense?"+ Registrar gasto compartido":filter?"+ Registrar cuenta":" + Registrar movimiento realizado"}</button></div>
    <div className="notice"><div className="notice-icon"><Wallet size={19}/></div><div><strong>{filter==="INCOME"?"Aquí se registran únicamente las cuentas pendientes de cobro.":filter==="EXPENSE"?"Aquí se registran únicamente las cuentas pendientes de pago.":"Aquí solo aparecen movimientos de dinero que ya entró o salió."}</strong><p>{filter?"Cuando se realice el cobro o pago, el movimiento aparecerá automáticamente en Movimientos y actualizará Caja o Banco.":"Las obligaciones pendientes se registran en Cuentas por cobrar o Cuentas por pagar, no aquí."}</p></div><span className="notice-tag">GESTIÓN SIMPLE</span></div>
    {error&&<div className="inline-error">{error}</div>}{notice&&<div className="notice"><div className="notice-icon"><Activity size={18}/></div><div><strong>{notice}</strong></div></div>}
    <div className="metrics-grid">{pageMoneyCards.map(card=><article className="metric-card" key={card.label}><div className="metric-top"><span>{card.label}</span></div><strong className="metric-value">{card.value}</strong><p>{month||"Todos los periodos"}</p></article>)}</div>
    {!filter&&!salesOnly&&!openSharedExpense&&<section className="panel movement-chart-panel"><div className="panel-heading"><div><h2>Entradas y salidas mensuales</h2><p>Movimientos de dinero realizados · sin traslados entre caja y banco</p></div><span className="muted-select">{month?month:"Todo el historial"}</span></div>
      {loading?<div className="empty-chart">Cargando movimientos…</div>:monthlyCashTrend.length===0?<div className="empty-chart"><strong>Sin movimientos para graficar</strong><p>Cuando registres entradas o salidas, aparecerán aquí por mes.</p></div>:<div className="monthly-trend"><div className="trend-legend"><span><i className="trend-income"/>Entradas</span><span><i className="trend-expense"/>Salidas</span></div><div className="trend-bars">{monthlyCashTrend.map(item=>{const maximum=Math.max(1,...monthlyCashTrend.flatMap(row=>[row.income,row.expense]));return <div className="trend-month" key={item.key} title={item.label+": entradas "+cop(item.income)+" · salidas "+cop(item.expense)}><div className="trend-columns"><span className="trend-bar income" style={{height:item.income>0?Math.max(2,item.income/maximum*100)+"%":"0%",display:item.income>0?"block":"none"}}/><span className="trend-bar expense" style={{height:item.expense>0?Math.max(2,item.expense/maximum*100)+"%":"0%",display:item.expense>0?"block":"none"}}/></div><small>{item.label}</small></div>;})}</div><p className="trend-caption">Incluye cobros, ventas cobradas, aportes del propietario y pagos realizados. Los traslados entre Caja y Banco no se consideran entradas ni salidas consolidadas.</p></div>}
    </section>}
    {filter&&aging&&<section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Antigüedad de cartera</h2><p>Clasificación por días de vencimiento · corte de hoy</p></div><span className="period-label">{filter==="INCOME"?"POR COBRAR":"POR PAGAR"}</span></div><div className="metrics-grid">{([{key:"NOT_OVERDUE",label:"Sin vencer"},{key:"1_30",label:"1–30 días"},{key:"31_60",label:"31–60 días"},{key:"61_90",label:"61–90 días"},{key:"OVER_90",label:"Más de 90 días"},{key:"WITHOUT_DUE_DATE",label:"Sin vencimiento"}] as const).map(item=><article className="metric-card" key={item.key}><div className="metric-top"><span>{item.label}</span></div><strong className="metric-value">{cop(aging[item.key]?.balance??"0")}</strong><p>{aging[item.key]?.document_count??0} documentos</p></article>)}</div><p className="template-footnote">La antigüedad usa la fecha de vencimiento registrada en cada documento. Los documentos sin vencimiento se muestran por separado y no se consideran vencidos.</p></section>}
    {showForm&&<section className="panel voucher-form-panel"><div className="panel-heading"><div><h2>{editing?"Corregir movimiento":salesOnly?"Registrar venta de pescado":filter==="INCOME"?"Nueva cuenta por cobrar":filter==="EXPENSE"?"Nueva cuenta por pagar":"Nuevo movimiento de dinero"}</h2><p>{editing?"Actualiza los datos. El cambio quedará registrado en el historial de auditoría.":!filter&&!salesOnly?"Este ingreso o gasto ya se realizó. Se registrará directamente en Caja o Banco.":"Registra una obligación pendiente; aparecerá en esta cartera hasta que se cobre o pague."}</p></div></div>
      <form onSubmit={save} className="voucher-form">
        <div className="form-grid">
          <label>Tipo de movimiento<select value={type} disabled={!!filter||salesOnly} onChange={e=>{setType(e.target.value as "INCOME"|"EXPENSE");setQuantityKg("");setUnitPricePerKg("");setAmount("");setRegisterFixedAsset(false);setFixedAssetName("");}}><option value="EXPENSE">Gasto</option><option value="INCOME">Ingreso</option></select></label>
          {!filter&&!salesOnly&&<label>¿Dónde se movió el dinero?<select value={cashLocation} onChange={e=>setCashLocation(e.target.value as "CASH"|"BANK")}><option value="BANK">Banco</option><option value="CASH">Caja</option></select><small>El movimiento se registrará como realizado y actualizará el saldo de esta cuenta.</small></label>}
          <label>Concepto<select value={category} onChange={e=>{setCategory(e.target.value);setQuantityKg("");setUnitPricePerKg("");setAmount("");if(categories.find(item=>item.id===e.target.value)?.name!=="Equipos"){setRegisterFixedAsset(false);setFixedAssetName("");}}} required>{categories.filter(c=>c.category_type===type&&(!salesOnly||c.name==="Venta de pescado")).map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
          <label className="document-description">Descripción<input value={description} onChange={e=>setDescription(e.target.value)} minLength={3} required placeholder="Ej. Compra de alimento del ciclo"/></label>
          <label>Valor total (COP)<MoneyInput min="1" value={amount} onChange={setAmount} readOnly={isFishSale} required/>{isFishSale&&<small>Se calcula automáticamente con kilos × precio por kg.</small>}</label>
          {isFishSale&&<><label>Kilos vendidos<input type="number" min="0.001" step="0.001" value={quantityKg} onChange={e=>{const value=e.target.value;setQuantityKg(value);setAmount((Number(value)*Number(unitPricePerKg||0)).toFixed(2));}} required/></label><label>Precio por kilogramo (COP)<MoneyInput min="0.01" value={unitPricePerKg} onChange={value=>{setUnitPricePerKg(value);setAmount((Number(quantityKg||0)*Number(value||0)).toFixed(2));}} required/></label></>}
          <label>Fecha<input type="date" value={transactionDate} onChange={e=>setTransactionDate(e.target.value)} required/></label>
          {(!!filter||salesOnly)&&<label>Vencimiento (opcional)<input type="date" value={dueDate} onChange={e=>setDueDate(e.target.value)}/></label>}
          <label>Persona o empresa (opcional)<input value={thirdParty} onChange={e=>setThirdParty(e.target.value)} placeholder="Proveedor o cliente"/></label>
          <label>Ciclo productivo (opcional)<input value={cycle} disabled={isSharedExpense} onChange={e=>setCycle(e.target.value)} placeholder={isSharedExpense?"No aplica a gastos compartidos":"Código del ciclo en Biofloc"}/>{isSharedExpense&&<small>Un gasto compartido se distribuye después entre los ciclos; no lo asocies aquí a uno solo.</small>}</label>
          {type==="EXPENSE"&&<label className="shared-expense-checkbox"><input type="checkbox" checked={isSharedExpense} disabled={registerFixedAsset} onChange={e=>{setIsSharedExpense(e.target.checked);if(e.target.checked)setCycle("");}}/> Marcar como gasto compartido <small>Se mostrará en Gastos compartidos para distribuirlo entre ciclos.</small></label>}
          {!filter&&!salesOnly&&!editing&&isEquipmentPurchase&&<div className="fixed-asset-purchase-option"><label className="shared-expense-checkbox"><input type="checkbox" checked={registerFixedAsset} onChange={e=>{setRegisterFixedAsset(e.target.checked);if(e.target.checked)setIsSharedExpense(false);else setFixedAssetName("");}}/> Registrar esta compra como activo fijo <small>La compra se guardará como salida de dinero y el equipo se incorporará automáticamente al módulo Activos fijos, sin duplicar el pago.</small></label>{registerFixedAsset&&<label>Nombre del activo fijo<input value={fixedAssetName} onChange={e=>setFixedAssetName(e.target.value)} minLength={2} maxLength={160} required placeholder="Ej. Planta eléctrica"/></label>}</div>}
        </div><div className="voucher-form-actions"><button className="primary-action" disabled={saving||!category}>{saving?"Guardando…":editing?"Guardar corrección":"Guardar movimiento"}</button></div>
      </form></section>}
    {settling&&<section className="panel voucher-form-panel"><div className="panel-heading"><div><h2>{settling.transaction_type==="INCOME"?"Registrar cobro":"Registrar pago"}</h2><p>Saldo pendiente: {cop(settling.pending_amount)}</p></div></div>
      <form onSubmit={settle} className="voucher-form"><div className="form-grid">
        <label>Valor recibido o pagado<MoneyInput min="0.01" max={settling.pending_amount} value={settlementAmount} onChange={setSettlementAmount} required/></label>
        <label>Fecha del movimiento<input type="date" value={movementDate} onChange={e=>setMovementDate(e.target.value)} required/></label>
        <label>¿Dónde se movió el dinero?<select value={cashLocation} onChange={e=>setCashLocation(e.target.value as "CASH"|"BANK")}><option value="BANK">Banco</option><option value="CASH">Caja</option></select></label>
      </div><div className="voucher-form-actions"><button className="primary-action" disabled={saving}>{saving?"Guardando…":"Confirmar cobro o pago"}</button><button type="button" className="secondary-action" onClick={()=>setSettling(null)}>Cancelar</button></div></form>
    </section>}
    <section className="panel vouchers-list-panel movement-ledger-panel"><div className="movement-ledger-heading"><div><div className="movement-ledger-title"><h2>{salesOnly?"Historial de ventas":filter==="INCOME"?"Cuentas por cobrar abiertas":filter==="EXPENSE"?"Cuentas por pagar abiertas":"Movimientos de dinero realizados"}</h2><span className="movement-ledger-count">{filter||salesOnly?visibleTransactions.length:cashMovements.length} registros</span></div><p>{filter?"Solo se muestran obligaciones pendientes o parciales, con sus vencimientos.":salesOnly?"Consulta las ventas de pescado registradas.":"Aquí aparecen únicamente ingresos cobrados y gastos pagados. Las obligaciones pendientes están en sus respectivas secciones."}</p></div><div className="movement-month-control"><label htmlFor="movement-month">Consultar periodo</label><div className="movement-month-input"><span className="movement-calendar-icon">▦</span><input id="movement-month" type="month" value={month} onChange={e=>setMonth(e.target.value)} aria-label="Seleccionar mes y año"/><button type="button" onClick={()=>setMonth("")} className={!month?"selected":""}>Todos</button></div><small>{month?new Intl.DateTimeFormat("es-CO",{month:"long",year:"numeric",timeZone:"UTC"}).format(new Date(month+"-01T12:00:00Z")):"Mostrando todos los periodos"}</small></div></div>
      <div className="movement-ledger-summary"><article className="ledger-income"><span><i/>Entradas de dinero</span><strong>{cop(filter||salesOnly?visibleTransactions.filter(t=>t.transaction_type==="INCOME"&&t.status!=="CANCELLED").reduce((s,t)=>s+Number(t.amount||0),0):cashMovements.filter(m=>!isTransferMovement(m)).reduce((s,m)=>s+Math.max(0,cashEffect(m)),0))}</strong></article><article className="ledger-expense"><span><i/>Salidas de dinero</span><strong>{cop(filter||salesOnly?visibleTransactions.filter(t=>t.transaction_type==="EXPENSE"&&t.status!=="CANCELLED").reduce((s,t)=>s+Number(t.amount||0),0):cashMovements.filter(m=>!isTransferMovement(m)).reduce((s,m)=>s+Math.max(0,-cashEffect(m)),0))}</strong></article><article className="ledger-net"><span>{filter?"Saldo pendiente":salesOnly?"Ventas registradas":"Balance neto del dinero"}</span><strong>{cop(filter?openAmount:salesOnly?originalAmount:cashMovements.filter(m=>!isTransferMovement(m)).reduce((s,m)=>s+cashEffect(m),0))}</strong></article></div>
      {loading?<div className="table-empty">Cargando movimientos…</div>:filter||salesOnly?(visibleTransactions.length===0?<div className="table-empty"><strong>{salesOnly?"No hay ventas registradas":filter==="INCOME"?"No hay cuentas por cobrar pendientes":"No hay cuentas por pagar pendientes"}</strong><p>{salesOnly?"Las ventas registradas aparecerán aquí.":"Las obligaciones abiertas aparecerán aquí hasta que se cobren o paguen."}</p></div>:<div className="voucher-table-wrap movement-ledger-table-wrap"><table className="template-table voucher-table movement-ledger-table"><thead><tr><th>Fecha</th><th>Vencimiento</th><th>Tipo / concepto</th><th>Descripción</th><th>Valor</th><th>Pagado / cobrado</th><th>Pendiente</th><th>Estado</th><th>Acción</th></tr></thead><tbody>{visibleTransactions.map(t=>{const income=t.transaction_type==="INCOME";return <tr key={t.id} className={income?"ledger-row-income":"ledger-row-expense"}><td><time dateTime={t.transaction_date}>{new Date(t.transaction_date+"T12:00:00Z").toLocaleDateString("es-CO",{day:"2-digit",month:"short",year:"numeric",timeZone:"UTC"})}</time></td><td>{t.due_date??"—"}{isOverdue(t)&&<small className="ledger-overdue">VENCIDA</small>}</td><td><span className={income?"ledger-type ledger-type-income":"ledger-type ledger-type-expense"}>{income?"Ingreso":"Gasto"}</span><small className="ledger-category">{t.category_name}</small></td><td><strong className="ledger-description">{t.description}</strong><small>{t.third_party_name||t.cycle_external_id||""}</small></td><td><strong>{cop(t.amount)}</strong></td><td>{cop(t.paid_amount)}</td><td className="ledger-pending">{cop(t.pending_amount)}</td><td><span className={"ledger-status "+(t.status==="PAID"?"is-paid":"is-partial")}>{t.status==="PAID"?"Pagado":"Parcial"}</span></td><td>{Number(t.pending_amount)>0&&(t.simple_loan_id?<small className="ledger-category">Pagar desde el módulo Préstamos</small>:<button className="secondary-action" onClick={()=>{setSettling(t);setEditing(null);setSettlementAmount(t.pending_amount);setShowForm(false);}}>{income?"Cobrar":"Pagar"}</button>)}{Number(t.paid_amount)===0&&!t.simple_loan_id&&<><button className="secondary-action ledger-edit-action" disabled={saving} onClick={()=>editTransaction(t)}>Corregir</button><button className="secondary-action ledger-cancel-action" disabled={saving} onClick={()=>void cancelTransaction(t)}>Cancelar cuenta</button></>}</td></tr>})}</tbody></table></div>):cashMovements.length===0?<div className="table-empty"><strong>Aún no hay movimientos de dinero</strong><p>Registra un ingreso cobrado o un gasto pagado. Las cuentas pendientes se gestionan en sus secciones.</p></div>:<div className={"voucher-table-wrap movement-ledger-table-wrap"+(cashMovements.length>10?" has-vertical-scroll":"")}><table className="template-table voucher-table movement-ledger-table"><thead><tr><th>Fecha</th><th>Tipo</th><th>Descripción</th><th>Cuenta</th><th>Valor</th></tr></thead><tbody>{cashMovements.map(m=>{const transfer=isTransferMovement(m);const effect=cashEffect(m);const cashIn=effect>0;return <tr key={m.id} className={transfer?"ledger-row-transfer":cashIn?"ledger-row-income":"ledger-row-expense"}><td><time dateTime={m.movement_date}>{new Date(m.movement_date+"T12:00:00Z").toLocaleDateString("es-CO",{day:"2-digit",month:"short",year:"numeric",timeZone:"UTC"})}</time></td><td><span className={transfer?"ledger-type":cashIn?"ledger-type ledger-type-income":"ledger-type ledger-type-expense"}>{transfer?(m.movement_type==="INCOME"?"Traslado recibido":"Traslado enviado"):m.description.startsWith("Desembolso de préstamo:")?"Préstamo recibido":m.description.startsWith("Pago de préstamo")?"Pago de préstamo":m.description.toLowerCase().startsWith("aporte")?"Aporte del propietario":m.reversal_of_movement_id?(cashIn?"Reintegro recibido":"Devolución realizada"):cashIn?"Ingreso recibido":"Salida de dinero"}</span></td><td><strong className="ledger-description">{m.description}</strong></td><td>{m.cash_location==="CASH"?"Caja":"Banco"}</td><td><strong className={transfer?"ledger-money":cashIn?"ledger-money ledger-money-income":"ledger-money ledger-money-expense"}>{effect>0?"+ ":"− "}{cop(Math.abs(effect))}</strong></td></tr>})}</tbody></table></div>}
    </section>
  </section>;
}


function SimpleCashPage({token}:{token:string}){
  const [summary,setSummary]=useState<{income_recognized:string;expenses_recognized:string;receivable:string;payable:string}>({income_recognized:"0",expenses_recognized:"0",receivable:"0",payable:"0"});
  const [balances,setBalances]=useState<{cash_location:string;balance:string}[]>([]);
  const [movements,setMovements]=useState<SimpleCashMovement[]>([]);
  const [loading,setLoading]=useState(true);const [error,setError]=useState("");const [notice,setNotice]=useState("");
  const [month,setMonth]=useState("");const [movementFilter,setMovementFilter]=useState<"ALL"|"INCOME"|"EXPENSE">("ALL");const [saving,setSaving]=useState(false);
  const [transferOpen,setTransferOpen]=useState(false);const [transferSource,setTransferSource]=useState<"CASH"|"BANK">("BANK");const [transferDestination,setTransferDestination]=useState<"CASH"|"BANK">("CASH");const [transferAmount,setTransferAmount]=useState("");const [transferDate,setTransferDate]=useState(todayInBogota());const [transferDescription,setTransferDescription]=useState("Traslado entre cuentas");const [transferIdempotencyKey,setTransferIdempotencyKey]=useState(()=>crypto.randomUUID());
  const [opening,setOpening]=useState<Record<string,{name:string;opening_balance:string;opening_date:string;opening_balance_configured:boolean}>>({});
  const [openingDate,setOpeningDate]=useState("");
  const [reverseTarget,setReverseTarget]=useState<string|null>(null);const [reverseReason,setReverseReason]=useState("");const [reverseDate,setReverseDate]=useState(todayInBogota());
  const headers={Authorization:"Bearer "+token,"Content-Type":"application/json"};
  const cop=(v:string|number)=>new Intl.NumberFormat("es-CO",{style:"currency",currency:"COP",maximumFractionDigits:0}).format(Number(v||0));
  async function load(){setLoading(true);setError("");setSummary({income_recognized:"0",expenses_recognized:"0",receivable:"0",payable:"0"});setBalances([]);setMovements([]);setOpening({});try{const suffix=month?"?month="+month:"";
    const [s,m]=await Promise.all([fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/summary"+suffix,{headers}),fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/cash-movements"+suffix,{headers})]);
    if(!s.ok||!m.ok)throw new Error("No fue posible cargar los saldos o movimientos de caja y bancos.");
    const sd=await s.json(),md=await m.json();setSummary(sd.summary);setBalances(sd.cash_balances);setMovements(md.movements);
    try{
      const a=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/cash-accounts",{headers});
      if(!a.ok)throw new Error("No fue posible cargar la configuración de saldos iniciales.");
      const ad=await a.json();
      const accountRows=ad.accounts as {account_type:"CASH"|"BANK";name:string;opening_balance:string;opening_date:string;opening_balance_configured:boolean}[];
      setOpening(Object.fromEntries(accountRows.map(x=>[x.account_type,{name:x.name,opening_balance:x.opening_balance,opening_date:String(x.opening_date).slice(0,10),opening_balance_configured:x.opening_balance_configured}])));
      const configuredDates=accountRows.filter(x=>x.opening_balance_configured).map(x=>String(x.opening_date).slice(0,10)).sort();
      setOpeningDate(configuredDates[0]??(accountRows[0]?String(accountRows[0].opening_date).slice(0,10):todayInBogota()));
    }catch{setError("Los movimientos y saldos cargaron, pero no fue posible consultar la configuración de saldos iniciales.");}
  }catch(e){setError(e instanceof Error?e.message:"Error de conexión");}finally{setLoading(false);}}
  useEffect(()=>{void load();},[token,month]);
  async function saveOpening(type:"CASH"|"BANK"){setSaving(true);setError("");try{const value=opening[type];const response=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/cash-accounts/"+type,{method:"PUT",headers,body:JSON.stringify({...value,opening_date:openingDate})});const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible guardar.");setNotice("Saldo inicial de "+(type==="CASH"?"caja":"banco")+" actualizado.");await load();}catch(e){setError(e instanceof Error?e.message:"Error al guardar");}finally{setSaving(false);}}
  async function reverseMovement(id:string){
    if(!reverseReason.trim()||reverseReason.trim().length<5)return;
    setSaving(true);setError("");setNotice("");
    try{
      const response=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/cash-movements/"+id+"/reverse",{method:"POST",headers,body:JSON.stringify({idempotency_key:crypto.randomUUID(),reversal_date:reverseDate,reason:reverseReason.trim()})});
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible revertir el movimiento.");
      setNotice("Movimiento revertido. El original permanece en el historial y el saldo fue ajustado.");setReverseTarget(null);setReverseReason("");await load();
    }catch(e){setError(e instanceof Error?e.message:"Error al revertir");}
    finally{setSaving(false);}
  }
  async function saveTransfer(e:FormEvent){e.preventDefault();setSaving(true);setError("");setNotice("");try{const response=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/cash-transfers",{method:"POST",headers,body:JSON.stringify({source:transferSource,destination:transferDestination,amount:transferAmount,movement_date:transferDate,description:transferDescription,idempotency_key:transferIdempotencyKey})});const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible registrar el traslado.");setNotice("Traslado registrado. No se contabilizó como ingreso ni como gasto.");setTransferAmount("");setTransferIdempotencyKey(crypto.randomUUID());setTransferOpen(false);await load();}catch(e){setError(e instanceof Error?e.message:"Error al trasladar");}finally{setSaving(false);}}
  const cash=Number(balances.find(x=>x.cash_location==="CASH")?.balance||0),bank=Number(balances.find(x=>x.cash_location==="BANK")?.balance||0);
  const isTransferMovement=(m:SimpleCashMovement)=>m.description.startsWith("Traslado a ")||m.description.startsWith("Traslado desde ");
  const movementCashEffect=(m:SimpleCashMovement)=>(m.movement_type==="INCOME"?1:-1)*Number(m.amount||0);
  const visibleMovements=movements.filter(m=>{
    if(movementFilter==="ALL")return true;
    if(isTransferMovement(m))return false;
    return movementFilter==="INCOME"?movementCashEffect(m)>0:movementCashEffect(m)<0;
  });
  const businessMovements=movements.filter(m=>!isTransferMovement(m));
  const periodIncome=businessMovements.reduce((sum,m)=>sum+Math.max(0,movementCashEffect(m)),0);
  const periodExpenses=businessMovements.reduce((sum,m)=>sum+Math.max(0,-movementCashEffect(m)),0);
  const periodNet=businessMovements.reduce((sum,m)=>sum+movementCashEffect(m),0);
  const monthLabel=month?new Intl.DateTimeFormat("es-CO",{month:"long",year:"numeric",timeZone:"UTC"}).format(new Date(month+"-01T12:00:00Z")):"Todos los periodos";
  return <section className="vouchers-page"><div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> TESORERÍA</div><h1>Caja y bancos</h1><p className="subtitle">Consulta el dinero real y configura el saldo con el que comenzaste.</p></div><button className="primary-action" onClick={()=>setTransferOpen(v=>!v)}>{transferOpen?"Cancelar":"Trasladar entre cuentas"}</button></div>
    <div className="notice"><div className="notice-icon"><Wallet size={19}/></div><div><strong>El saldo disponible parte de tu saldo inicial más las entradas y salidas registradas.</strong><p>No se inventan saldos. Ingresa el efectivo y saldo bancario real para iniciar.</p></div></div>
    {error&&<div className="inline-error">{error}</div>}{notice&&<div className="notice"><div className="notice-icon"><Activity size={18}/></div><div><strong>{notice}</strong></div></div>}
    <div className="metrics-grid">{[{label:"Total disponible",value:cash+bank},{label:"Caja",value:cash},{label:"Banco",value:bank},{label:"Por cobrar",value:Number(summary.receivable)}].map(x=><article className="metric-card" key={x.label}><div className="metric-top"><span>{x.label}</span></div><strong className="metric-value">{cop(x.value)}</strong><p>Saldo registrado</p></article>)}</div>
    {transferOpen&&<section className="panel voucher-form-panel"><div className="panel-heading"><div><h2>Traslado entre caja y banco</h2><p>Este movimiento solo cambia la ubicación del dinero; no crea ingresos ni gastos.</p></div></div><form onSubmit={saveTransfer} className="voucher-form"><div className="form-grid"><label>Cuenta de origen<select value={transferSource} onChange={e=>{const v=e.target.value as "CASH"|"BANK";setTransferSource(v);setTransferDestination(v==="CASH"?"BANK":"CASH");}}><option value="CASH">Caja</option><option value="BANK">Banco</option></select></label><label>Cuenta de destino<select value={transferDestination} onChange={e=>setTransferDestination(e.target.value as "CASH"|"BANK")}><option value="CASH" disabled={transferSource==="CASH"}>Caja</option><option value="BANK" disabled={transferSource==="BANK"}>Banco</option></select></label><label>Valor (COP)<MoneyInput min="0.01" value={transferAmount} onChange={setTransferAmount} required/></label><label>Fecha<input type="date" value={transferDate} onChange={e=>setTransferDate(e.target.value)} required/></label><label className="document-description">Descripción<input value={transferDescription} onChange={e=>setTransferDescription(e.target.value)} minLength={3} maxLength={240} required/></label></div><div className="voucher-form-actions"><button className="primary-action" disabled={saving||!transferAmount||transferSource===transferDestination}>{saving?"Registrando…":"Confirmar traslado"}</button></div></form></section>}
    <section className="panel voucher-form-panel cash-opening-panel"><div className="panel-heading"><div><h2>Saldos iniciales</h2><p>Registra el dinero que tenías en efectivo y en tu cuenta bancaria al comenzar.</p></div><span className="cash-opening-currency">COP · 2 CUENTAS</span></div>
      <div className="cash-opening-date-setting"><label>Fecha de inicio para Caja y Banco<input type="date" value={openingDate} onChange={e=>setOpeningDate(e.target.value)} required/></label><p>Una sola fecha para ambas cuentas. Los movimientos anteriores a esta fecha no se incluyen en los saldos.</p></div>
      <div className="cash-opening-grid">{(["CASH","BANK"] as const).map(type=><article className={`cash-opening-card ${type==="CASH"?"cash-opening-card-cash":"cash-opening-card-bank"}`} key={type}>
        <div className="cash-opening-card-head"><div className="cash-opening-icon">{type==="CASH"?<Wallet size={19}/>:<Landmark size={19}/>}</div><div><h3>{type==="CASH"?"Caja":"Banco"}</h3><p>{type==="CASH"?"Efectivo físico":"Cuenta bancaria principal"}</p></div><span className={`cash-opening-status ${opening[type]?.opening_balance_configured?"is-configured":"is-pending"}`}>{opening[type]?.opening_balance_configured?"Configurado":"Pendiente"}</span></div>
        <div className="cash-opening-fields">
          <label>Nombre<input value={opening[type]?.name??""} onChange={e=>setOpening(v=>({...v,[type]:{...v[type],name:e.target.value}}))} placeholder={type==="CASH"?"Caja principal":"Cuenta bancaria principal"}/></label>
          <label>Saldo inicial <span>(COP)</span><MoneyInput min="0" value={opening[type]?.opening_balance??"0"} onChange={value=>setOpening(v=>({...v,[type]:{...v[type],opening_balance:value}}))}/></label>
        </div>
        <div className="cash-opening-card-foot"><p>{opening[type]?.opening_balance_configured?"El saldo inicial se suma a los movimientos desde esta fecha.":"Sin saldo inicial configurado: se contabilizan todos los movimientos registrados."}</p><button className="primary-action" disabled={saving||!opening[type]?.name?.trim()||!opening[type]?.opening_date} onClick={()=>void saveOpening(type)}>{saving?"Guardando…":"Guardar "+(type==="CASH"?"caja":"banco")}</button></div>
      </article>)}</div>
    </section>
    {reverseTarget&&<section className="panel cash-reversal-panel"><div className="cash-reversal-heading"><div className="cash-reversal-symbol"><RotateCcw size={20}/></div><div><span className="cash-reversal-eyebrow">AJUSTE DE CAJA Y BANCO</span><h2>Revertir movimiento</h2><p>Se registrará una salida o entrada compensatoria. El movimiento original se conserva.</p></div><button type="button" className="cash-reversal-close" onClick={()=>setReverseTarget(null)} aria-label="Cerrar reversión">×</button></div>{(()=>{const target=movements.find(m=>m.id===reverseTarget);return target?<div className="cash-reversal-original"><div><span>Movimiento original</span><strong>{target.description}</strong></div><div><span>Cuenta</span><strong>{target.cash_location==="CASH"?"Caja":"Banco"}</strong></div><div><span>Fecha original</span><strong>{target.movement_date}</strong></div><div><span>Valor que se revertirá</span><strong className={target.movement_type==="INCOME"?"is-income":"is-expense"}>{cop(Math.abs(Number(target.amount)))}</strong></div></div>:null;})()}<div className="cash-reversal-fields"><label>Fecha de reversión<input type="date" value={reverseDate} min={movements.find(m=>m.id===reverseTarget)?.movement_date} max={todayInBogota()} onChange={e=>setReverseDate(e.target.value)} required/><small>No puede ser anterior al movimiento original ni posterior a hoy.</small></label><label>Motivo de la reversión<textarea value={reverseReason} onChange={e=>setReverseReason(e.target.value)} minLength={5} maxLength={240} rows={3} placeholder="Ej. Pago duplicado, valor incorrecto o devolución del dinero." required/><small>Describe brevemente por qué debe anularse este movimiento (mínimo 5 caracteres).</small></label></div><div className="cash-reversal-warning"><Info size={16}/><span>Esta acción ajustará el saldo de {movements.find(m=>m.id===reverseTarget)?.cash_location==="CASH"?"Caja":"Banco"} y restaurará el valor pendiente de la operación relacionada.</span></div><div className="voucher-form-actions cash-reversal-actions"><button className="primary-action" disabled={saving||reverseReason.trim().length<5||reverseDate<(movements.find(m=>m.id===reverseTarget)?.movement_date??"")||reverseDate>todayInBogota()} onClick={()=>void reverseMovement(reverseTarget!)}>{saving?<><LoaderCircle size={16} className="spin"/> Revirtiendo…</>:"Confirmar reversión"}</button><button type="button" className="secondary-action" disabled={saving} onClick={()=>setReverseTarget(null)}>Volver sin revertir</button></div></section>}\n    <section className="panel vouchers-list-panel cash-history-panel"><div className="cash-history-heading"><div><div className="cash-history-title"><h2>Historial de ingresos y gastos</h2><span className="cash-history-count">{visibleMovements.length} movimientos</span></div><p>Consulta lo que entró y salió de tu dinero, por periodo y tipo de operación.</p></div><div className="cash-period-picker"><label htmlFor="cash-month-filter">Periodo que deseas consultar</label><div className="cash-period-controls"><input id="cash-month-filter" type="month" value={month} onChange={e=>setMonth(e.target.value)} aria-label="Seleccionar mes y año"/><button type="button" className={month?"cash-period-clear":"cash-period-clear is-active"} onClick={()=>setMonth("")}>Todos</button></div><small>Mostrando: {monthLabel}</small></div></div>
      <div className="cash-period-summary"><article className="cash-period-income"><span><i/> Total de entradas</span><strong>{cop(periodIncome)}</strong></article><article className="cash-period-expense"><span><i/> Total de salidas</span><strong>{cop(periodExpenses)}</strong></article><article className={periodNet>=0?"cash-period-net is-positive":"cash-period-net is-negative"}><span>Balance del periodo</span><strong>{periodNet<0?"− ":""}{cop(Math.abs(periodNet))}</strong></article></div>
      <div className="cash-history-toolbar"><div className="cash-movement-filters" role="group" aria-label="Filtrar movimientos"><button type="button" className={movementFilter==="ALL"?"active":""} onClick={()=>setMovementFilter("ALL")}>Todos <span>{movements.length}</span></button><button type="button" className={movementFilter==="INCOME"?"active income":""} onClick={()=>setMovementFilter("INCOME")}>Entradas <span>{movements.filter(m=>!isTransferMovement(m)&&movementCashEffect(m)>0).length}</span></button><button type="button" className={movementFilter==="EXPENSE"?"active expense":""} onClick={()=>setMovementFilter("EXPENSE")}>Salidas <span>{movements.filter(m=>!isTransferMovement(m)&&movementCashEffect(m)<0).length}</span></button></div><span className="cash-history-hint">Valores en pesos colombianos (COP)</span></div>
    {loading?<div className="table-empty">Cargando movimientos…</div>:visibleMovements.length===0?<div className="table-empty"><strong>{movements.length===0?"No hay movimientos en este periodo":"No hay movimientos de este tipo"}</strong><p>{movements.length===0?"Cuando registres una entrada o salida de dinero, aparecerá aquí.":"Prueba con otro filtro para consultar los movimientos disponibles."}</p></div>:<div className={"voucher-table-wrap cash-history-table-wrap"+(visibleMovements.length>=10?" is-scrollable":"")}><table className="template-table voucher-table cash-history-table"><thead><tr><th>Fecha</th><th>Tipo</th><th>Concepto / descripción</th><th>Cuenta</th><th className="cash-value-heading">Valor</th><th>Acción</th></tr></thead><tbody>{visibleMovements.map(m=>{const transfer=isTransferMovement(m);const effect=movementCashEffect(m);const cashIn=effect>0;const label=transfer?(m.movement_type==="INCOME"?"Traslado recibido":"Traslado enviado"):m.description.startsWith("Desembolso de préstamo:")?"Préstamo recibido":m.description.startsWith("Pago de préstamo")?"Pago de préstamo":m.description.toLowerCase().startsWith("aporte")?"Aporte del propietario":m.reversal_of_movement_id?(cashIn?"Reintegro recibido":"Devolución realizada"):(cashIn?"Entrada de dinero":"Salida de dinero");return <tr key={m.id} className={transfer?"cash-movement-row":cashIn?"cash-movement-row cash-movement-income":"cash-movement-row cash-movement-expense"}><td><time dateTime={m.movement_date}>{new Intl.DateTimeFormat("es-CO",{day:"2-digit",month:"short",year:"numeric",timeZone:"UTC"}).format(new Date(m.movement_date+"T12:00:00Z"))}</time></td><td><span className={transfer?"cash-movement-type":cashIn?"cash-movement-type is-income":"cash-movement-type is-expense"}>{label}</span></td><td><span className="cash-movement-description">{m.description}</span></td><td><span className="cash-account-label">{m.cash_location==="CASH"?"Caja":"Banco"}</span></td><td className="cash-value-cell"><strong className={transfer?"cash-movement-amount":cashIn?"cash-movement-amount is-income":"cash-movement-amount is-expense"}>{effect>0?"+ ":"− "}{cop(Math.abs(effect))}</strong></td><td>{!transfer&&!m.reversal_of_movement_id&&Number(m.amount)>0&&<button className="secondary-action" disabled={saving} onClick={()=>{setReverseTarget(m.id);setReverseReason("");}}>Revertir</button>}</td></tr>})}</tbody></table></div>}</section>
  </section>;
}


function SimpleLoansPage({token}:{token:string}){
  type Loan={id:string;lender_name:string;description:string;principal_amount:string;annual_interest_rate:string;start_date:string;installments_count:number;has_grace_period:boolean;grace_period_months:number;first_payment_date:string;grace_interest_pending:string;outstanding_balance:string;status:string;display_status?:string;next_due_date?:string|null;overdue_installments_count?:number;overdue_amount?:string;monthly_interest_rate?:string;estimated_total_to_pay?:string};
  type Schedule={installment_number:number;due_date:string;opening_balance:string;principal_amount:string;interest_amount:string;grace_interest_amount:string;installment_amount:string;closing_balance:string};
  type Payment={id:string;amount:string;principal_amount:string;interest_amount:string;grace_interest_amount:string;installment_number:number|null;payment_date:string;cash_location:string;description:string;reversed_at?:string|null;reversal_reason?:string|null};
  const [loans,setLoans]=useState<Loan[]>([]);const [show,setShow]=useState(false);const [lender,setLender]=useState("");const [description,setDescription]=useState("");const [principal,setPrincipal]=useState("");const [rate,setRate]=useState("0");const [start,setStart]=useState(new Date().toLocaleDateString("en-CA",{timeZone:"America/Bogota"}));const [installments,setInstallments]=useState("12");const [hasGrace,setHasGrace]=useState(false);const [graceMonths,setGraceMonths]=useState("0");const [loanLocation,setLoanLocation]=useState<"CASH"|"BANK">("BANK");
  const [selected,setSelected]=useState<Loan|null>(null);const [schedule,setSchedule]=useState<Schedule[]>([]);const [history,setHistory]=useState<Payment[]>([]);const [payment,setPayment]=useState("");const [interestPayment,setInterestPayment]=useState("0");const [graceInterestPayment,setGraceInterestPayment]=useState("0");const [selectedInstallment,setSelectedInstallment]=useState<number|undefined>(undefined);const [paymentMode,setPaymentMode]=useState<"INSTALLMENT"|"EXTRA">("INSTALLMENT");const [location,setLocation]=useState<"CASH"|"BANK">("BANK");const [date,setDate]=useState(new Date().toLocaleDateString("en-CA",{timeZone:"America/Bogota"}));const [paymentDescription,setPaymentDescription]=useState("");const [paymentIdempotencyKey,setPaymentIdempotencyKey]=useState(()=>crypto.randomUUID());
  const [error,setError]=useState("");const [loading,setLoading]=useState(true);const [saving,setSaving]=useState(false);const [summary,setSummary]=useState<{principal_amount:string;grace_interest_pending:string;monthly_interest_rate:string;scheduled_total:string;total_to_pay:string}|null>(null);const [reversingPayment,setReversingPayment]=useState<Payment|null>(null);const [reverseReason,setReverseReason]=useState("");const [reverseDate,setReverseDate]=useState(new Date().toLocaleDateString("en-CA",{timeZone:"America/Bogota"}));
  const headers={Authorization:"Bearer "+token,"Content-Type":"application/json"};
  const cop=(v:string|number)=>new Intl.NumberFormat("es-CO",{style:"currency",currency:"COP",maximumFractionDigits:0}).format(Number(v||0));
  const monthlyRate=Math.pow(1+Number(rate||0)/100,1/12)-1;
  const principalValue=Number(principal||0), periods=Math.max(1,Number(installments||1));
  const grace=hasGrace?Math.max(0,Number(graceMonths||0)):0;
  const monthlyInterest=principalValue*monthlyRate;
  const regularInstallment=monthlyRate?principalValue*monthlyRate*Math.pow(1+monthlyRate,periods)/(Math.pow(1+monthlyRate,periods)-1):principalValue/periods;
  const graceInterest=monthlyInterest*grace;
  const estimatedTotal=regularInstallment*periods+graceInterest;
  async function load(){setLoading(true);setError("");setLoans([]);try{const r=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/loans",{headers});if(!r.ok)throw new Error("No fue posible cargar los préstamos.");const d=await r.json();setLoans(d.loans);}catch(e){setError(e instanceof Error?e.message:"Error");}finally{setLoading(false);}}
  useEffect(()=>{void load();},[token]);
  async function openLoan(l:Loan){setSelected(l);setError("");setSchedule([]);setHistory([]);setSummary(null);setPayment("0");setInterestPayment("0");setGraceInterestPayment("0");setSelectedInstallment(undefined);setPaymentMode("INSTALLMENT");try{const r=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/loans/"+l.id,{headers});const d=await r.json();if(!r.ok)throw new Error(d.detail??"No fue posible consultar el préstamo.");setSelected(d.loan);setSchedule(d.schedule);setHistory(d.payments);setSummary(d.summary);setPayment(d.schedule[0]?.principal_amount??"0");setInterestPayment(d.schedule[0]?.interest_amount??"0");setGraceInterestPayment(d.schedule[0]?.grace_interest_amount??"0");setSelectedInstallment(d.schedule[0]?.installment_number);}catch(e){setError(e instanceof Error?e.message:"Error");}}
  async function create(e:FormEvent){e.preventDefault();setSaving(true);setError("");try{const r=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/loans",{method:"POST",headers,body:JSON.stringify({lender_name:lender,description,principal_amount:principal,annual_interest_rate:rate,start_date:start,installments_count:Number(installments),has_grace_period:hasGrace,grace_period_months:hasGrace?Number(graceMonths):0,cash_location:loanLocation})});const d=await r.json();if(!r.ok)throw new Error(d.detail??"No fue posible guardar.");setShow(false);setLender("");setDescription("");setPrincipal("");setSelected(d.loan);await load();await openLoan(d.loan);}catch(e){setError(e instanceof Error?e.message:"Error");}finally{setSaving(false);}}
  async function pay(e:FormEvent){e.preventDefault();if(!selected||(paymentMode==="INSTALLMENT"&&selectedInstallment===undefined))return;setSaving(true);setError("");try{const r=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/loans/"+selected.id+"/payments",{method:"POST",headers,body:JSON.stringify({idempotency_key:paymentIdempotencyKey,principal_amount:payment,installment_number:paymentMode==="INSTALLMENT"?selectedInstallment:null,interest_amount:paymentMode==="INSTALLMENT"?interestPayment:"0",grace_interest_amount:paymentMode==="INSTALLMENT"?graceInterestPayment:"0",payment_date:date,cash_location:location,description:paymentDescription||(paymentMode==="EXTRA"?"Abono extraordinario a capital":"Pago de préstamo")})});const d=await r.json();if(!r.ok)throw new Error(d.detail??"No fue posible registrar el pago.");setPayment("");setInterestPayment("0");setGraceInterestPayment("0");setPaymentDescription("");setPaymentIdempotencyKey(crypto.randomUUID());setSelectedInstallment(undefined);setPaymentMode("INSTALLMENT");const refreshed={...selected,outstanding_balance:d.outstanding_balance,grace_interest_pending:d.grace_interest_pending,status:d.status};await load();await openLoan(refreshed);}catch(e){setError(e instanceof Error?e.message:"Error");}finally{setSaving(false);}}
  async function reversePayment(){if(!selected||!reversingPayment)return;setSaving(true);setError("");try{const r=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/loans/"+selected.id+"/payments/"+reversingPayment.id+"/reverse",{method:"POST",headers,body:JSON.stringify({idempotency_key:crypto.randomUUID(),reversal_date:reverseDate,reason:reverseReason.trim()})});const d=await r.json();if(!r.ok)throw new Error(d.detail??"No fue posible revertir la cuota.");setReversingPayment(null);setReverseReason("");await load();await openLoan(selected);}catch(e){setError(e instanceof Error?e.message:"Error");}finally{setSaving(false);}}
  return <section className="vouchers-page"><div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> FINANCIACIÓN</div><h1>Préstamos</h1><p className="subtitle">Define el plazo en cuotas, períodos de gracia y conoce el costo total de cada crédito.</p></div><button className="primary-action" onClick={()=>setShow(v=>!v)}>{show?"Cancelar":"+ Registrar préstamo"}</button></div>
    {error&&<div className="inline-error">{error}</div>}
    {show&&<section className="panel voucher-form-panel loan-create-panel"><div className="panel-heading"><div><h2>Nuevo préstamo</h2><p>El capital no aumenta durante la gracia. Los intereses de esos meses se difieren y se muestran por separado.</p></div></div><form className="voucher-form" onSubmit={create}><div className="form-grid loan-create-grid">
      <label>Entidad o persona<input value={lender} onChange={e=>setLender(e.target.value)} required minLength={2}/></label>
      <label>Concepto<input value={description} onChange={e=>setDescription(e.target.value)} required minLength={3}/></label>
      <label>Capital recibido (COP)<MoneyInput min="0.01" value={principal} onChange={setPrincipal} required/></label>
      <label>Interés anual efectivo (E.A. %)<input type="number" min="0" max="100" step="0.001" value={rate} onChange={e=>setRate(e.target.value)} required/></label>
      <label>Fecha del préstamo<input type="date" value={start} onChange={e=>setStart(e.target.value)} required/></label>
      <label>Número de cuotas<input type="number" min="1" max="360" step="1" value={installments} onChange={e=>setInstallments(e.target.value)} required/><small>Cuotas mensuales después del período de gracia.</small></label>
      <label className="loan-grace-toggle">¿Tiene período de gracia?<select value={hasGrace?"yes":"no"} onChange={e=>{const yes=e.target.value==="yes";setHasGrace(yes);if(!yes)setGraceMonths("0");else if(Number(graceMonths)===0)setGraceMonths("1");}}><option value="no">No</option><option value="yes">Sí</option></select></label>
      {hasGrace&&<label>Meses de gracia<input type="number" min="1" max="120" step="1" value={graceMonths} onChange={e=>setGraceMonths(e.target.value)} required/><small>Durante estos meses no se realizan pagos.</small></label>}
      <label>Recibido en<select value={loanLocation} onChange={e=>setLoanLocation(e.target.value as "CASH"|"BANK")}><option value="BANK">Banco</option><option value="CASH">Caja</option></select></label>
    </div>
    <div className="loan-estimate-grid">
      <article><span>Tasa mensual equivalente</span><strong>{(monthlyRate*100).toFixed(4)}%</strong></article>
      <article><span>Cuota ordinaria estimada</span><strong>{cop(regularInstallment)}</strong></article>
      <article><span>Intereses diferidos de gracia</span><strong>{cop(graceInterest)}</strong></article>
      <article className="loan-estimate-total"><span>Total estimado a pagar</span><strong>{cop(estimatedTotal)}</strong></article>
    </div>
    <p className="loan-estimate-note">Estimación con tasa mensual equivalente a la E.A. Los intereses de gracia se calculan sobre el capital original y se mantienen separados, sin sumarse al capital. Se cobran en la primera cuota.</p>
    <button className="primary-action" disabled={saving||!principal||Number(installments)<1||(hasGrace&&(Number(graceMonths)<1||Number(graceMonths)>120))}>{saving?"Guardando…":"Guardar préstamo y generar cronograma"}</button></form></section>}
    <section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Obligaciones</h2><p>El capital pendiente y los intereses diferidos se controlan por separado.</p></div></div>{loading?<div className="table-empty">Cargando…</div>:loans.length===0?<div className="table-empty">No hay préstamos registrados.</div>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Entidad</th><th>Concepto</th><th>Capital inicial</th><th>Cuotas</th><th>Gracia</th><th>Capital pendiente</th><th>Interés de gracia pendiente</th><th>Próximo vencimiento</th><th>Cuotas vencidas</th><th>Estado</th><th>Detalle</th></tr></thead><tbody>{loans.map(l=><tr key={l.id}><td>{l.lender_name}</td><td>{l.description}</td><td>{cop(l.principal_amount)}</td><td>{l.installments_count}</td><td>{l.has_grace_period?l.grace_period_months+" meses":"No"}</td><td>{cop(l.outstanding_balance)}</td><td>{cop(l.grace_interest_pending)}</td><td>{l.next_due_date?new Date(l.next_due_date+"T12:00:00").toLocaleDateString("es-CO"):"—"}</td><td>{l.overdue_installments_count??0}</td><td>{l.display_status==="OVERDUE"?"Vencido":l.status==="PAID"?"Pagado":"Activo"}</td><td><button className="secondary-action" onClick={()=>void openLoan(l)}>Ver detalle</button></td></tr>)}</tbody></table></div>}</section>
    {selected&&<section className="panel vouchers-list-panel loan-detail-panel"><div className="panel-heading"><div><h2>Préstamo · {selected.lender_name}</h2><p>{selected.description} · {selected.display_status==="OVERDUE"?"Vencido":selected.status==="PAID"?"Pagado en su totalidad":"Activo"} · Primera cuota: {selected.first_payment_date}</p></div><button className="secondary-action" onClick={()=>setSelected(null)}>Cerrar</button></div>
      <div className="metrics-grid"><article className="metric-card"><span>Capital inicial</span><strong className="metric-value">{cop(selected.principal_amount)}</strong></article><article className="metric-card"><span>Saldo de capital</span><strong className="metric-value">{cop(selected.outstanding_balance)}</strong></article><article className="metric-card"><span>Intereses de gracia pendientes</span><strong className="metric-value">{cop(selected.grace_interest_pending)}</strong></article><article className="metric-card"><span>Total estimado del préstamo</span><strong className="metric-value">{summary?cop(summary.total_to_pay):"—"}</strong></article></div>
      {selected.status==="ACTIVE"&&<form className="manual-allocation-form loan-payment-form" onSubmit={pay}><div className="manual-allocation-heading"><strong>Registrar abono o pago</strong><span>Las cuotas siguen el cronograma; los abonos extraordinarios reducen capital y recalculan las cuotas pendientes.</span></div><div className="form-grid"><label>Tipo de registro<select value={paymentMode} onChange={e=>{const mode=e.target.value as "INSTALLMENT"|"EXTRA";setPaymentMode(mode);if(mode==="INSTALLMENT"){const item=schedule[0];setSelectedInstallment(item?.installment_number);setPayment(item?.principal_amount??"0");setInterestPayment(item?.interest_amount??"0");setGraceInterestPayment(item?.grace_interest_amount??"0");}else{setSelectedInstallment(undefined);setPayment("0");setInterestPayment("0");setGraceInterestPayment("0");}}}><option value="INSTALLMENT">Cuota programada</option><option value="EXTRA">Abono extraordinario a capital</option></select></label>{paymentMode==="INSTALLMENT"?<label>Cuota a pagar<select value={selectedInstallment??""} onChange={e=>{const item=schedule.find(x=>x.installment_number===Number(e.target.value));setSelectedInstallment(item?.installment_number);setPayment(item?.principal_amount??"0");setInterestPayment(item?.interest_amount??"0");setGraceInterestPayment(item?.grace_interest_amount??"0");}}>{schedule.map(x=><option key={x.installment_number} value={x.installment_number}>Cuota {x.installment_number} · {x.due_date}</option>)}</select></label>:<label>Abono a capital<MoneyInput min="0.01" max={selected.outstanding_balance} value={payment} onChange={setPayment} required/><small>Solo capital. Disponible desde el primer vencimiento; las cuotas restantes se recalculan.</small></label>}{paymentMode==="INSTALLMENT"&&<><label>Capital de la cuota<MoneyInput min="0" max={selected.outstanding_balance} value={payment} onChange={setPayment} required/></label><label>Intereses de la cuota<MoneyInput min="0" value={interestPayment} onChange={setInterestPayment} required/></label><label>Intereses de gracia pagados<MoneyInput min="0" max={selected.grace_interest_pending} value={graceInterestPayment} onChange={setGraceInterestPayment} required/></label></>}<label>Fecha<input type="date" value={date} max={todayInBogota()} onChange={e=>setDate(e.target.value)} required/><small>No se pueden registrar pagos con fecha futura.</small></label><label>Sale de<select value={location} onChange={e=>setLocation(e.target.value as "CASH"|"BANK")}><option value="BANK">Banco</option><option value="CASH">Caja</option></select></label><label>Descripción<input value={paymentDescription} onChange={e=>setPaymentDescription(e.target.value)} placeholder={paymentMode==="EXTRA"?"Abono extraordinario a capital":"Pago de cuota mensual"}/></label></div><button className="primary-action" disabled={saving||(paymentMode==="INSTALLMENT"&&selectedInstallment===undefined)||Number(payment||0)+Number(paymentMode==="INSTALLMENT"?interestPayment:0)+Number(paymentMode==="INSTALLMENT"?graceInterestPayment:0)<=0}>{saving?"Guardando…":paymentMode==="EXTRA"?"Registrar abono a capital":"Registrar pago de cuota"}</button></form>}
      <div className="panel-heading loan-schedule-heading"><div><h2>Cronograma de cuotas</h2><p>La gracia no consume cuotas. Los intereses diferidos aparecen separados en la primera cuota.</p></div></div>{schedule.length===0?<div className="table-empty">No hay cuotas pendientes.</div>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Cuota</th><th>Fecha</th><th>Saldo inicial</th><th>Capital</th><th>Interés del mes</th><th>Interés de gracia</th><th>Total de cuota</th><th>Saldo final</th></tr></thead><tbody>{schedule.map(x=><tr key={x.installment_number}><td>{x.installment_number}</td><td>{x.due_date}</td><td>{cop(x.opening_balance)}</td><td>{cop(x.principal_amount)}</td><td>{cop(x.interest_amount)}</td><td>{cop(x.grace_interest_amount)}</td><td>{cop(x.installment_amount)}</td><td>{cop(x.closing_balance)}</td></tr>)}</tbody></table></div>}
      <div className="panel-heading"><div><h2>Historial de pagos y abonos</h2><p>Capital e intereses quedan separados en cada registro. Solo se puede revertir la última cuota vigente.</p></div></div>{history.length===0?<div className="table-empty">Aún no hay pagos registrados.</div>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Fecha</th><th>Cuota</th><th>Descripción</th><th>Capital</th><th>Intereses corrientes</th><th>Intereses de gracia</th><th>Total pagado</th><th>Origen</th><th>Estado / acción</th></tr></thead><tbody>{history.map(p=><tr key={p.id}><td>{p.payment_date}</td><td>{p.installment_number??"Abono"}</td><td>{p.description}{p.reversal_reason&&<small>Motivo: {p.reversal_reason}</small>}</td><td>{cop(p.principal_amount)}</td><td>{cop(p.interest_amount)}</td><td>{cop(p.grace_interest_amount)}</td><td>{cop(p.amount)}</td><td>{p.cash_location==="BANK"?"Banco":"Caja"}</td><td>{p.reversed_at?<span className="cash-movement-type is-expense">Revertida</span>:<button className="secondary-action" disabled={saving} onClick={()=>{setReversingPayment(p);setReverseReason("");setReverseDate(new Date().toLocaleDateString("en-CA",{timeZone:"America/Bogota"}));}}>Revertir pago</button>}</td></tr>)}</tbody></table></div>}{reversingPayment&&<section className="panel voucher-form-panel"><div className="panel-heading"><div><h3>Revertir {reversingPayment.installment_number===null?"abono extraordinario":"cuota "+reversingPayment.installment_number}</h3><p>Se conservará el registro original y se agregará un movimiento compensatorio. El capital y los intereses de gracia pendientes se restaurarán.</p></div></div><div className="form-grid"><label>Fecha de reversión<input type="date" value={reverseDate} onChange={e=>setReverseDate(e.target.value)} min={reversingPayment.payment_date} max={todayInBogota()} required/><small>No puede ser anterior al pago ni posterior a hoy.</small></label><label>Motivo de la reversión<input value={reverseReason} onChange={e=>setReverseReason(e.target.value)} minLength={5} maxLength={240} placeholder="Explica por qué se revierte" required/></label></div><div className="voucher-form-actions"><button className="primary-action" disabled={saving||reverseReason.trim().length<5||reverseDate<reversingPayment.payment_date||reverseDate>todayInBogota()} onClick={()=>void reversePayment()}>{saving?"Revirtiendo…":"Confirmar reversión"}</button><button className="secondary-action" disabled={saving} onClick={()=>setReversingPayment(null)}>Cancelar</button></div></section>}
    </section>}
  </section>;
}

function SimpleBudgetsPage({token}:{token:string}){
  const [categories,setCategories]=useState<{id:string;name:string}[]>([]);
  const [budgets,setBudgets]=useState<{id:string;name:string;year:number;lines:{category_name:string;month:number;amount:string;cycle_external_id:string|null}[]}[]>([]);
  const [name,setName]=useState("Presupuesto anual");const [year,setYear]=useState(String(new Date().getFullYear()));const [category,setCategory]=useState("");const [month,setMonth]=useState("1");const [amount,setAmount]=useState("");const [cycle,setCycle]=useState("");
  const [selected,setSelected]=useState("");const [performance,setPerformance]=useState<{category_name:string;month:number;cycle_external_id:string|null;budget_amount:string;actual_amount:string;remaining_amount:string}[]>([]);
  const [error,setError]=useState("");const [loading,setLoading]=useState(true);const [saving,setSaving]=useState(false);
  const headers={Authorization:"Bearer "+token,"Content-Type":"application/json"};const cop=(v:string)=>new Intl.NumberFormat("es-CO",{style:"currency",currency:"COP",maximumFractionDigits:0}).format(Number(v||0));
  async function load(){setLoading(true);setError("");setCategories([]);setBudgets([]);setPerformance([]);try{
    const [c,b]=await Promise.allSettled([fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/categories",{headers}),fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/budgets",{headers})]);
    if(b.status!=="fulfilled"||!b.value.ok)throw new Error("No fue posible cargar los presupuestos guardados.");
    const bd=await b.value.json();setBudgets(bd.budgets);
    if(c.status==="fulfilled"&&c.value.ok){const cd=await c.value.json();const expenseCategories=cd.categories.filter((x:{category_type:string})=>x.category_type==="EXPENSE");setCategories(expenseCategories);if(!category)setCategory(expenseCategories[0]?.id??"");}
    else setError("Los presupuestos guardados cargaron, pero no fue posible consultar las categorías de gasto.");
  }catch(e){setError(e instanceof Error?e.message:"Error");}finally{setLoading(false);}}
  useEffect(()=>{void load();},[token]);
  async function create(e:FormEvent){e.preventDefault();setSaving(true);setError("");try{const r=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/budgets",{method:"POST",headers,body:JSON.stringify({name,year:Number(year),lines:[{category_id:category,month:Number(month),amount,cycle_external_id:cycle||null}]})});const d=await r.json();if(!r.ok)throw new Error(d.detail??"No fue posible guardar.");setSelected(d.budget.id);setAmount("");setCycle("");await load();await showPerformance(d.budget.id);}catch(e){setError(e instanceof Error?e.message:"Error");}finally{setSaving(false);}}
  async function showPerformance(id:string){setSelected(id);setError("");setPerformance([]);try{const r=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/budgets/"+id+"/performance",{headers});const d=await r.json();if(!r.ok)throw new Error(d.detail??"No fue posible consultar la ejecución.");setPerformance(d.performance);}catch(e){setError(e instanceof Error?e.message:"Error");}}
  return <section className="vouchers-page"><div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> PLANIFICACIÓN</div><h1>Presupuestos</h1><p className="subtitle">Planea cuánto gastar por concepto, mes y ciclo. Puedes agregar varias líneas al mismo presupuesto.</p></div></div>{error&&<div className="inline-error">{error}</div>}
    <section className="panel voucher-form-panel"><div className="panel-heading"><div><h2>Agregar valor al presupuesto</h2><p>Usa el mismo nombre y año para completar el presupuesto con más conceptos y meses.</p></div></div><form className="voucher-form" onSubmit={create}><div className="form-grid"><label>Nombre<input value={name} onChange={e=>setName(e.target.value)} required/></label><label>Año<input type="number" min="2000" max="2200" value={year} onChange={e=>setYear(e.target.value)}/></label><label>Concepto<select value={category} onChange={e=>setCategory(e.target.value)}>{categories.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label><label>Mes<select value={month} onChange={e=>setMonth(e.target.value)}>{Array.from({length:12},(_,i)=><option key={i+1} value={i+1}>{new Date(2026,i,1).toLocaleString("es-CO",{month:"long"})}</option>)}</select></label><label>Valor previsto<MoneyInput min="0" value={amount} onChange={setAmount} required/></label><label>Ciclo (opcional)<input value={cycle} onChange={e=>setCycle(e.target.value)}/></label></div><button className="primary-action" disabled={saving||!category}>{saving?"Guardando…":"Guardar línea de presupuesto"}</button></form></section>
    <section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Presupuestos guardados</h2><p>Selecciona uno para ver cuánto llevas gastado frente a lo planeado.</p></div></div>{loading?<div className="table-empty">Cargando…</div>:budgets.length===0?<div className="table-empty">Aún no hay presupuestos.</div>:budgets.map(b=><div key={b.id} className="budget-simple-row"><strong>{b.name} · {b.year}</strong><span>{b.lines.length} líneas</span><button className="secondary-action" onClick={()=>void showPerformance(b.id)}>Ver ejecución</button></div>)}</section>
    {selected&&<section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Ejecución del presupuesto</h2><p>Gasto registrado frente al valor planeado.</p></div></div>{performance.length===0?<div className="table-empty">No hay líneas para mostrar.</div>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Mes</th><th>Concepto</th><th>Ciclo</th><th>Presupuestado</th><th>Gastado</th><th>Disponible</th></tr></thead><tbody>{performance.map((p,i)=><tr key={i}><td>{new Date(2026,p.month-1,1).toLocaleString("es-CO",{month:"long"})}</td><td>{p.category_name}</td><td>{p.cycle_external_id||"General"}</td><td>{cop(p.budget_amount)}</td><td>{cop(p.actual_amount)}</td><td>{cop(p.remaining_amount)}</td></tr>)}</tbody></table></div>}</section>}
  </section>;
}
function SimpleReportsPage({token}:{token:string}){
  const [month,setMonth]=useState(todayInBogota().slice(0,7));
  const [refreshKey,setRefreshKey]=useState(0);
  const [data,setData]=useState<{income_recognized:string;expenses_recognized:string;receivable:string;payable:string;shared_expenses?:string;cash_collections?:string;cash_owner_contributions?:string;cash_financing_inflows?:string;cash_disbursements?:string;net_cash_flow?:string}|null>(null);
  const [dashboardSnapshot,setDashboardSnapshot]=useState<any>(null);
  const [statements,setStatements]=useState<any>(null);
  const [cash,setCash]=useState<{cash_location:string;balance:string}[]>([]);
  const [cycles,setCycles]=useState<any[]>([]);
  const [unassignedCosts,setUnassignedCosts]=useState<{id:string;transaction_date:string;description:string;amount:string;category_name:string;status:string;third_party_name:string|null}[]>([]);
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState("");
  const cop=(v:string|number|null|undefined)=>v==null?"Pendiente":new Intl.NumberFormat("es-CO",{style:"currency",currency:"COP",maximumFractionDigits:0}).format(Number(v));
  const today=todayInBogota();
  const reportMonth=month==="all"?today.slice(0,7):month;
  const [year,monthNumber]=reportMonth.split("-").map(Number);
  const monthEndDay=new Date(Date.UTC(year,monthNumber,0)).getUTCDate();
  const monthEnd=String(year)+"-"+String(monthNumber).padStart(2,"0")+"-"+String(monthEndDay).padStart(2,"0");
  const asOfDate=reportMonth===today.slice(0,7)?today:monthEnd;
  const periodLabel=month==="all"?"Todo el historial":new Intl.DateTimeFormat("es-CO",{month:"long",year:"numeric",timeZone:"UTC"}).format(new Date(Date.UTC(year,monthNumber-1,1)));
  useEffect(()=>{
    let cancelled=false;
    let requestInFlight=false;
    async function load(){
      if(requestInFlight)return;
      requestInFlight=true;
      setLoading(true);setError("");setData(null);setDashboardSnapshot(null);setStatements(null);setCash([]);setCycles([]);setUnassignedCosts([]);
      try{
        const headers={Authorization:"Bearer "+token};
        const [dashboardResponse,cycleResponse,statementsResponse]=await Promise.all([
          fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/dashboard?month="+month,{headers}),
          fetch(import.meta.env.VITE_API_URL+"/api/v1/cycles/financial-summary?year="+year+"&month="+monthNumber+"&as_of="+asOfDate,{headers}),
          fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/statements?month="+month+"&as_of="+asOfDate,{headers})
        ]);
        if(!dashboardResponse.ok)throw new Error("No fue posible cargar el resumen financiero unificado.");
        if(!cycleResponse.ok)throw new Error("No fue posible cargar los resultados por ciclo.");
        if(!statementsResponse.ok)throw new Error("No fue posible cargar los estados financieros.");
        const [dashboard,cycleData,statementData]=await Promise.all([dashboardResponse.json(),cycleResponse.json(),statementsResponse.json()]);
        if(!cancelled){setDashboardSnapshot(dashboard);setData(dashboard.period_summary??{});setCash(dashboard.period_cash_balances??[]);setCycles(cycleData.cycles??[]);setUnassignedCosts(cycleData.unassigned_production_costs??[]);setStatements(statementData);}
      }catch(reason){if(!cancelled)setError(reason instanceof Error?reason.message:"Error de conexión.");}
      finally{requestInFlight=false;if(!cancelled)setLoading(false);}
    }
    void load();
    // Refresh report data in place only after a successful financial mutation.
    // No polling, tab-focus refresh, or page reload.
    const refreshAfterFinancialChange=()=>void load();
    window.addEventListener("aquaconta:financial-data-changed",refreshAfterFinancialChange);
    return ()=>{
      cancelled=true;
      window.removeEventListener("aquaconta:financial-data-changed",refreshAfterFinancialChange);
    };
  },[token,month,year,monthNumber,asOfDate,refreshKey]);
  const income=Number(data?.income_recognized||0),financialExpense=Number(data?.expenses_recognized||0);
  const bioflocCostsComplete=Boolean(data)&&dashboardSnapshot?.period_summary?.monthly_costs_complete===true;
  const bioflocProductionCost=Number(dashboardSnapshot?.period_summary?.monthly_biofloc_production_cost??0);
  const expense=financialExpense+bioflocProductionCost;
  const balance=cash.reduce((sum,item)=>sum+Number(item.balance),0);
  return <section className="vouchers-page">
    <div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> ANÁLISIS</div><h1>Informes financieros</h1><p className="subtitle">Resultados reales mensuales, acumulados e históricos de la operación piscícola.</p></div><div className="report-header-actions"><button type="button" className="secondary-action" onClick={()=>setRefreshKey(value=>value+1)} disabled={loading}>↻ Actualizar informe</button><label className="report-period-control">Periodo de consulta <select value={month==="all"?"all":"month"} onChange={e=>setMonth(e.target.value==="all"?"all":today.slice(0,7))}><option value="month">Elegir mes</option><option value="all">Todo el historial</option></select>{month!=="all"&&<input type="month" value={month} onChange={e=>setMonth(e.target.value)}/>}</label></div></div>
    {error&&<div className="inline-error">{error}</div>}
    <p className="template-footnote">El informe se recalcula al consultarlo y al actualizarlo. Los costos de Biofloc corresponden al último corte sincronizado desde Ciclos productivos.</p>
    {loading?<div className="table-empty">Calculando informes con los movimientos registrados…</div>:<>
      <div className="report-section-heading"><h2>Resumen de la empresa · {periodLabel}</h2><span className="period-label">VALORES REALES</span></div>
      <div className="metrics-grid">
        {[{label:"Ingresos reconocidos",value:income},{label:"Costos y gastos",value:bioflocCostsComplete?expense:null},{label:"Costo directo de producción Biofloc",value:bioflocCostsComplete?bioflocProductionCost:null},{label:"Gastos compartidos distribuidos",value:Number(data?.shared_expenses||0)},{label:"Resultado neto del periodo",value:bioflocCostsComplete?income-expense:null},{label:"Por cobrar",value:Number(data?.receivable||0)},{label:"Por pagar",value:Number(data?.payable||0)},{label:"Saldo de caja al cierre",value:balance},{label:"Disponible actual",value:dashboardSnapshot?.cash?.current_available==null?null:Number(dashboardSnapshot.cash.current_available)},{label:month==="all"?"Recaudos históricos":"Recaudos del mes",value:Number(data?.cash_collections||0)},{label:"Aportes del propietario",value:Number(data?.cash_owner_contributions||0)},{label:"Desembolsos de préstamos",value:Number(data?.cash_financing_inflows||0)},{label:month==="all"?"Pagos históricos":"Pagos del mes",value:Number(data?.cash_disbursements||0)},{label:"Flujo neto de caja",value:Number(data?.net_cash_flow||0)},{label:"Capital de trabajo conocido",value:statements?.indicators?.working_capital??null}].map(item=><article className="metric-card" key={item.label}><div className="metric-top"><span>{item.label}</span></div><strong className="metric-value">{cop(item.value)}</strong><p>{periodLabel}</p></article>)}
      </div>
      <div className="notice"><div className="notice-icon"><CircleHelp size={18}/></div><div><strong>Cómo leer estos valores</strong><p>Costos y gastos combina los gastos reconocidos en AquaConta con los costos directos consumidos en Biofloc, siempre que la conciliación productiva esté completa. Si faltan costos o asignaciones, el total y el resultado se muestran como Pendiente. Los gastos compartidos distribuidos son un desglose de gastos ya reconocidos y no se suman nuevamente. El saldo de caja al cierre corresponde al corte del mes seleccionado; el disponible actual es el saldo de caja y bancos a la fecha de hoy. Ninguno de los dos es el resultado contable. Los recaudos, pagos y flujo neto reflejan movimientos efectivos de caja del periodo consultado, incluidas las reversiones registradas; no se confunden con ingresos y gastos reconocidos por devengo. Los pagos de préstamos incluyen capital e intereses en la salida de caja, pero solo los intereses se reconocen como gasto; el abono a capital reduce la deuda. El capital de trabajo conocido usa los activos corrientes identificados (incluido inventario cuando está conciliado) menos las cuentas por pagar. No incorpora activos fijos ni clasifica aún la porción corriente de préstamos.</p></div></div>
      {unassignedCosts.length>0&&<section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Gastos productivos sin asignar</h2><p>Estos movimientos no tienen ciclo ni distribución compartida confirmada; por eso bloquean el acumulado.</p></div><span className="period-label">{cop(unassignedCosts.reduce((sum,item)=>sum+Number(item.amount),0))}</span></div><div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Fecha</th><th>Categoría</th><th>Descripción</th><th>Tercero</th><th>Valor</th><th>Estado</th></tr></thead><tbody>{unassignedCosts.map(item=><tr key={item.id}><td>{item.transaction_date}</td><td>{item.category_name}</td><td>{item.description}</td><td>{item.third_party_name??"—"}</td><td>{cop(item.amount)}</td><td>{item.status==="PAID"?"Pagado":item.status==="PARTIAL"?"Parcial":"Pendiente"}</td></tr>)}</tbody></table></div><p className="template-footnote">Clasifica cada gasto asociándolo a un ciclo o marcándolo como compartido y distribuyéndolo. No se modifica automáticamente.</p></section>}
      {statements&&<section className="panel vouchers-list-panel financial-statements-panel">
        <div className="panel-heading"><div><h2>Estados financieros</h2><p>Información real del periodo, con base en causación y movimientos de dinero.</p></div><span className="period-label">{statements.period?.month}</span></div>
        <div className="statement-color-guide"><span><i className="guide-dot guide-green"/> Entradas y activos</span><span><i className="guide-dot guide-red"/> Egresos y obligaciones</span><span><i className="guide-dot guide-neutral"/> Valores por revisar</span></div>
        <div className="statement-group-card income-statement-card">
        <div className="report-section-heading statement-section-heading"><div><h3>Estado de resultados</h3><p className="statement-section-hint">Muestra cuánto vendiste, cuánto costó producir y qué resultado quedó.</p></div><span className={statements.income_statement?.costs_complete?"posted-tag":"nature-tag"}>{statements.income_statement?.costs_complete?"Costos conciliados":"Resultado pendiente"}</span></div>
        <div className="voucher-table-wrap"><table className="template-table voucher-table statement-table income-statement-table"><tbody>
          <tr className="statement-positive-row"><td>Ingresos reconocidos <small>Ventas de pescado</small></td><td>{cop(statements.income_statement?.revenue)}</td></tr>
          <tr className="statement-negative-row"><td>Costos de producción · Biofloc y manuales</td><td>{cop(statements.income_statement?.production_cost)}</td></tr>
          <tr className="statement-subtotal-row"><td>Utilidad bruta</td><td>{cop(statements.income_statement?.gross_profit)}</td></tr>
          <tr className="statement-negative-row"><td>Gastos <small>Incluye gastos generales y compartidos: {cop(statements.income_statement?.shared_expenses??"0")}</small></td><td>{cop(statements.income_statement?.operating_expenses)}</td></tr>
          <tr className="statement-subtotal-row"><td>Resultado operativo</td><td>{cop(statements.income_statement?.operating_profit)}</td></tr>
          <tr className="statement-negative-row"><td>Gastos financieros</td><td>{cop(statements.income_statement?.financial_expenses)}</td></tr>
          <tr className={"statement-grand-total "+(Number(statements.income_statement?.net_profit??0)>=0?"statement-positive-row":"statement-negative-row")}><td><strong>Resultado neto</strong></td><td><strong>{cop(statements.income_statement?.net_profit)}</strong></td></tr>
        </tbody></table></div>
        {!statements.income_statement?.costs_complete&&<p className="template-footnote">El resultado no se presenta como definitivo: {statements.income_statement?.incomplete_reason??"faltan costos productivos conciliados."}</p>}
        </div>
        <div className="statement-group-card balance-statement-card">
        <div className="report-section-heading statement-section-heading"><div><h3>Balance de situación financiera</h3><p className="statement-section-hint">Lo que tienes, lo que debes y el patrimonio identificado.</p></div><span className={statements.balance_sheet?.status==="COMPLETE"?"posted-tag":"nature-tag"}>{statements.balance_sheet?.status==="COMPLETE"?"Balance completo":"Balance parcial"}</span></div>
        <div className="voucher-table-wrap"><table className="template-table voucher-table statement-table balance-sheet-table"><tbody>
          <tr className="statement-group-row"><td>ACTIVOS</td><td></td></tr>
          <tr className="statement-positive-row"><td>Efectivo y bancos</td><td>{cop(statements.balance_sheet?.cash_and_banks)}</td></tr>
          <tr className="statement-positive-row"><td>Cuentas por cobrar</td><td>{cop(statements.balance_sheet?.accounts_receivable)}</td></tr>
          <tr className="statement-positive-row"><td>Inventario</td><td>{cop(statements.balance_sheet?.inventory_value)}</td></tr>
          <tr className="statement-positive-row"><td>Activos fijos</td><td>{cop(statements.balance_sheet?.fixed_assets_value)}</td></tr>
          <tr className="statement-grand-total statement-positive-row"><td><strong>TOTAL ACTIVOS</strong></td><td><strong>{cop(statements.balance_sheet?.total_assets)}</strong></td></tr>
          <tr className="statement-group-row"><td>PASIVOS</td><td></td></tr>
          <tr className="statement-negative-row"><td>Cuentas por pagar</td><td>{cop(statements.balance_sheet?.accounts_payable)}</td></tr>
          <tr className="statement-negative-row"><td>Préstamos pendientes</td><td>{cop(statements.balance_sheet?.outstanding_loans)}</td></tr>
          <tr className="statement-subtotal-row statement-subtotal-liabilities statement-negative-row"><td><strong>TOTAL PASIVOS</strong></td><td><strong>{cop(statements.balance_sheet?.total_liabilities)}</strong></td></tr>
          <tr className="statement-group-row"><td>PATRIMONIO</td><td></td></tr>
          <tr className="statement-equity-component-row"><td>Saldos iniciales</td><td>{cop(statements.balance_sheet?.opening_balances)}</td></tr>
          <tr className="statement-equity-component-row statement-positive-row"><td>Aportes del propietario</td><td>{cop(statements.balance_sheet?.owner_contributions)}</td></tr>
          <tr className={"statement-equity-component-row "+(Number(statements.balance_sheet?.retained_earnings??0)>=0?"statement-positive-row":"statement-negative-row")}><td>Resultados acumulados</td><td>{cop(statements.balance_sheet?.retained_earnings)}</td></tr>
          <tr className="statement-subtotal-row statement-subtotal-equity statement-positive-row"><td><strong>TOTAL PATRIMONIO</strong></td><td><strong>{cop(statements.balance_sheet?.total_equity)}</strong></td></tr>
          <tr className="statement-review-row"><td>Diferencia · Activos − Pasivos − Patrimonio</td><td>{cop(statements.balance_sheet?.balance_difference)}</td></tr>
          <tr className="statement-review-row"><td>Productos con existencias sin valoración</td><td>{statements.balance_sheet?.products_with_stock_without_financial_valuation??0}</td></tr>
        </tbody></table></div>
        {statements.balance_sheet?.status!=="COMPLETE"&&<p className="template-footnote">Componentes pendientes: {statements.balance_sheet?.missing_components?.join(" ")}</p>}<p className="template-footnote">{statements.balance_sheet?.note}</p>
        </div>
        <div className="statement-group-card cash-flow-statement-card">
        <div className="report-section-heading statement-section-heading"><div><h3>Flujo de efectivo</h3><p className="statement-section-hint">El dinero que entró y salió realmente de caja y bancos.</p></div><span className={statements.cash_flow?.reconciled?"posted-tag":"nature-tag"}>{statements.cash_flow?.reconciled?"Conciliado":"Revisar conciliación"}</span></div>
        <div className="voucher-table-wrap"><table className="template-table voucher-table statement-table cash-flow-table"><tbody>
          <tr><td>Saldo inicial de caja y bancos</td><td>{cop(statements.cash_flow?.opening_cash_and_banks)}</td></tr>
          <tr className="statement-positive-row"><td>Cobros recibidos <small>Incluye recaudos por ventas</small></td><td>{cop(statements.cash_flow?.collections)}</td></tr>
          <tr className="statement-positive-row"><td>Aportes del propietario</td><td>{cop(statements.cash_flow?.owner_contributions)}</td></tr>
          <tr className="statement-positive-row"><td>Desembolsos de préstamos</td><td>{cop(statements.cash_flow?.loan_disbursements)}</td></tr>
          <tr className="statement-negative-row"><td>Pagos realizados</td><td>{cop(statements.cash_flow?.cash_disbursements)}</td></tr>
          <tr className={"statement-subtotal-row "+(Number(statements.cash_flow?.net_cash_flow??0)>=0?"statement-positive-row":"statement-negative-row")}><td>Flujo neto</td><td>{cop(statements.cash_flow?.net_cash_flow)}</td></tr>
          <tr className="statement-grand-total statement-positive-row"><td>Saldo final de caja y bancos</td><td>{cop(statements.cash_flow?.closing_cash_and_banks)}</td></tr>
          <tr className="statement-review-row"><td>Diferencia de conciliación</td><td>{cop(statements.cash_flow?.reconciliation_difference)}</td></tr>
        </tbody></table></div>
        </div>
        <div className="statement-group-card indicators-statement-card">
        <div className="report-section-heading statement-section-heading"><div><h3>Indicadores financieros disponibles</h3><p className="statement-section-hint">Señales rápidas para entender liquidez y nivel de deuda.</p></div></div>
        <div className="report-metric-grid statement-indicators-grid">
          <article className={Number(statements.indicators?.working_capital??0)>=0?"statement-indicator-positive":"statement-indicator-negative"}><span>Capital de trabajo conocido</span><strong>{cop(statements.indicators?.working_capital)}</strong><p>Lo que queda al restar las obligaciones corrientes de los activos corrientes identificados.</p></article>
          <article><span>Liquidez corriente conocida</span><strong>{statements.indicators?.current_ratio??"No disponible"}</strong><p>Pesos de activos corrientes identificados por cada peso de obligación corriente.</p></article>
          <article className="statement-indicator-negative"><span>Deuda identificada</span><strong>{cop(statements.indicators?.total_known_debt)}</strong><p>Capital pendiente de préstamos y cuentas por pagar.</p></article>
        </div>
        <div className="statement-group-card indicator-breakdown-card">
          <div className="report-section-heading statement-section-heading"><div><h3>Desglose de capital de trabajo</h3><p className="statement-section-hint">Así se obtiene el valor mostrado arriba.</p></div></div>
          <div className="voucher-table-wrap"><table className="template-table voucher-table statement-table"><tbody>
            <tr className="statement-group-row"><td>ACTIVOS CORRIENTES</td><td></td></tr>
            <tr className="statement-positive-row"><td>Dinero en caja y bancos</td><td>{cop(statements.indicators?.current_assets_cash_and_banks)}</td></tr>
            <tr className="statement-positive-row"><td>Cuentas por cobrar</td><td>{cop(statements.indicators?.current_assets_receivable)}</td></tr>
            <tr className="statement-positive-row"><td>Inventario conciliado de Biofloc</td><td>{cop(statements.indicators?.current_assets_inventory)}</td></tr>
            <tr className="statement-subtotal-row"><td><strong>Total activos corrientes identificados</strong></td><td><strong>{cop(statements.indicators?.current_assets_known)}</strong></td></tr>
            <tr className="statement-group-row"><td>OBLIGACIONES CORRIENTES</td><td></td></tr>
            <tr className="statement-negative-row"><td>Cuentas por pagar</td><td>{cop(statements.indicators?.current_liabilities_payable)}</td></tr>
            <tr className="statement-negative-row"><td>Capital de préstamos exigible en los próximos 12 meses</td><td>{cop(statements.indicators?.current_loan_principal_due_12_months)}</td></tr>
            <tr className="statement-subtotal-row statement-negative-row"><td><strong>Total obligaciones corrientes</strong></td><td><strong>{cop(statements.indicators?.current_liabilities_known)}</strong></td></tr>
            <tr className={"statement-grand-total "+(Number(statements.indicators?.working_capital??0)>=0?"statement-positive-row":"statement-negative-row")}><td><strong>Capital de trabajo = activos corrientes − obligaciones corrientes</strong></td><td><strong>{cop(statements.indicators?.working_capital)}</strong></td></tr>
          </tbody></table></div>
          <div className="report-section-heading statement-section-heading"><div><h3>Desglose de liquidez corriente</h3><p className="statement-section-hint">La misma base de activos y obligaciones, expresada como una proporción.</p></div></div>
          <div className="voucher-table-wrap"><table className="template-table voucher-table statement-table"><tbody>
            <tr><td>Total activos corrientes identificados</td><td>{cop(statements.indicators?.current_assets_known)}</td></tr>
            <tr><td>÷ Total obligaciones corrientes</td><td>{cop(statements.indicators?.current_liabilities_known)}</td></tr>
            <tr className="statement-grand-total"><td><strong>Liquidez corriente</strong><small>Pesos de activos por cada peso de obligación</small></td><td><strong>{statements.indicators?.current_ratio??"No disponible"}</strong></td></tr>
          </tbody></table></div>
          <p className="template-footnote">El inventario tiene valor financiero, pero no es efectivo inmediato. Para saber cuánto dinero puedes usar hoy, consulta «Disponible actual» en este informe. Si el inventario no está conciliado, sus valores no deben interpretarse como definitivos.</p>
        </div>
        </div>
        {(statements.indicators?.fca_by_cycle??[]).length>0&&<><div className="report-section-heading"><h3>Indicadores productivos informados por Biofloc</h3></div><div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Ciclo</th><th>FCA</th><th>Alimento suministrado</th><th>Ganancia de biomasa</th><th>Biomasa actual</th><th>Kg cosechados</th><th>Costo por kg de biomasa</th><th>Actualizado</th></tr></thead><tbody>{statements.indicators.fca_by_cycle.map((item:any)=>{const cycle=cycles.find((row:any)=>row.cycle_external_id===item.cycle_external_id);const harvestedKg=item.harvested_kg!==null&&item.harvested_kg!==undefined?Number(item.harvested_kg):0;const currentBiomassKg=item.current_biomass_kg!==null&&item.current_biomass_kg!==undefined?Number(item.current_biomass_kg):0;const accumulated=cycle?.accumulated;const costsComplete=accumulated?.result_complete===true;const totalCycleCost=Number(accumulated?.production_cost??0)+Number(accumulated?.operating_expenses??0)+Number(accumulated?.allocated_shared_expenses??0);const calculatedCostPerKg=costsComplete&&currentBiomassKg>0?totalCycleCost/currentBiomassKg:null;return <tr key={item.cycle_external_id}><td>{item.cycle_external_id}</td><td>{item.fca??"—"}</td><td>{item.feed_supplied_kg!==null&&item.feed_supplied_kg!==undefined?Number(item.feed_supplied_kg).toLocaleString("es-CO",{maximumFractionDigits:3})+" kg":"—"}</td><td>{item.biomass_gain_kg!==null&&item.biomass_gain_kg!==undefined?Number(item.biomass_gain_kg).toLocaleString("es-CO",{maximumFractionDigits:3})+" kg":"—"}</td><td>{currentBiomassKg>0?currentBiomassKg.toLocaleString("es-CO",{maximumFractionDigits:3})+" kg":"—"}</td><td>{harvestedKg>0?harvestedKg.toLocaleString("es-CO",{maximumFractionDigits:3})+" kg":"—"}</td><td>{calculatedCostPerKg!==null?cop(calculatedCostPerKg):"Pendiente"}</td><td>{item.synced_at?new Date(item.synced_at).toLocaleString("es-CO"):"—"}</td></tr>;})}</tbody></table></div></>}
      </section>}
    </>}

  </section>;
}


function FixedAssetsPage({ token }: { token: string }) {
  const formatCOP = (amount: string | number) => new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 }).format(Number(amount || 0));
  type Asset = { id:string; name:string; purchase_value:string; purchase_date:string };
  const [assets,setAssets]=useState<Asset[]>([]);
  const [name,setName]=useState("");
  const [value,setValue]=useState("");
  const [purchaseDate,setPurchaseDate]=useState(todayInBogota());
  const [editing,setEditing]=useState<string|null>(null);
  const [formOpen,setFormOpen]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [reload,setReload]=useState(0);
  const api=import.meta.env.VITE_API_URL;
  const headers={Authorization:`Bearer ${token}`,"Content-Type":"application/json"};
  useEffect(()=>{let alive=true;fetch(`${api}/api/v1/finance/fixed-assets`,{headers:{Authorization:`Bearer ${token}`}})
    .then(async response=>{if(!response.ok)throw new Error("No fue posible cargar los activos fijos");return response.json();})
    .then(data=>{if(alive)setAssets(data.assets??[]);})
    .catch(err=>{if(alive)setError(err.message);});return()=>{alive=false;};},[api,token,reload]);
  function reset(){setName("");setValue("");setPurchaseDate(todayInBogota());setEditing(null);}
  async function save(event:FormEvent<HTMLFormElement>){event.preventDefault();setBusy(true);setError("");setNotice("");
    try{const response=await fetch(`${api}/api/v1/finance/fixed-assets${editing?`/${editing}`:""}`,{method:editing?"PATCH":"POST",headers,body:JSON.stringify({name:name.trim(),purchase_value:value,purchase_date:purchaseDate})});
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible guardar el activo");
      reset();setFormOpen(false);setReload(v=>v+1);setNotice(editing?"Activo actualizado.":"Activo registrado.");
    }catch(err){setError(err instanceof Error?err.message:"Error al guardar");}finally{setBusy(false);}}
  function edit(asset:Asset){setEditing(asset.id);setName(asset.name);setValue(String(asset.purchase_value));setPurchaseDate(asset.purchase_date);}
  async function archive(id:string){if(!window.confirm("¿Retirar este activo del balance? El registro quedará en el historial."))return;
    setError("");try{const response=await fetch(`${api}/api/v1/finance/fixed-assets/${id}`,{method:"DELETE",headers:{Authorization:`Bearer ${token}`}});const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible retirar el activo");setReload(v=>v+1);setNotice("Activo retirado del balance.");}catch(err){setError(err instanceof Error?err.message:"Error al retirar");}}
  const total=assets.reduce((sum,asset)=>sum+Number(asset.purchase_value),0);
  return <section className="fixed-assets-page">
    <div className="fixed-assets-header">
      <div><div className="eyebrow"><span className="live-dot"/> FINANZAS / PATRIMONIO</div><h1>Activos fijos</h1><p className="subtitle">Control de bienes registrados y su valor de adquisición.</p></div>
      <button type="button" className="fixed-assets-add" onClick={()=>{reset();setError("");setNotice("");setFormOpen(true);}}><span>＋</span> Agregar activo</button>
    </div>
    <div className="fixed-assets-summary">
      <div className="fixed-assets-summary-card"><span>BIENES REGISTRADOS</span><strong>{assets.length}</strong><small>Activos en el registro</small></div>
      <div className="fixed-assets-summary-card fixed-assets-summary-total"><span>VALOR DE ADQUISICIÓN</span><strong>{formatCOP(total)}</strong><small>Valor acumulado de compra</small></div>
    </div>
    {error&&!formOpen&&<p className="form-error" role="alert">{error}</p>}{notice&&!formOpen&&<p className="form-success" role="status">{notice}</p>}
    <div className="fixed-assets-list">
      <div className="fixed-assets-list-head"><div><h2>Registro de activos</h2><p>Los bienes registrados se incorporan automáticamente al balance general.</p></div><span>{assets.length} {assets.length===1?"registro":"registros"}</span></div>
      {assets.length===0?<div className="fixed-assets-empty"><div className="fixed-assets-empty-icon"><Building2 size={23}/></div><h3>Aún no hay activos registrados</h3><p>Agrega el primer bien para que su valor de compra aparezca en el balance general.</p><button type="button" className="fixed-assets-empty-action" onClick={()=>{reset();setError("");setFormOpen(true);}}>Agregar primer activo</button></div>:<div className="fixed-assets-table-wrap"><table className="fixed-assets-table"><thead><tr><th>Nombre del activo</th><th>Fecha de compra</th><th>Valor de compra</th><th></th></tr></thead><tbody>{assets.map(asset=><tr key={asset.id}><td><div className="fixed-assets-name"><span><Building2 size={16}/></span><strong>{asset.name}</strong></div></td><td>{asset.purchase_date}</td><td className="fixed-assets-money">{formatCOP(asset.purchase_value)}</td><td><div className="fixed-assets-actions"><button type="button" onClick={()=>{edit(asset);setError("");setNotice("");setFormOpen(true);}}>Editar</button><button type="button" className="retire" onClick={()=>archive(asset.id)}>Retirar</button></div></td></tr>)}</tbody></table></div>}
    </div>
    <p className="fixed-assets-footnote"><Info size={14}/> El balance presenta el valor de adquisición de los activos registrados. No se aplica depreciación ni se estima el valor comercial actual.</p>
    {formOpen&&<div className="fixed-assets-modal-backdrop" role="presentation" onMouseDown={event=>{if(event.target===event.currentTarget&&!busy){reset();setFormOpen(false);}}}><div className="fixed-assets-modal" role="dialog" aria-modal="true" aria-labelledby="fixed-assets-modal-title"><div className="fixed-assets-modal-head"><div><span>{editing?"ACTUALIZAR REGISTRO":"NUEVO REGISTRO"}</span><h2 id="fixed-assets-modal-title">{editing?"Editar activo":"Agregar activo fijo"}</h2><p>Completa la información de adquisición del bien.</p></div><button type="button" aria-label="Cerrar" onClick={()=>{reset();setFormOpen(false);}}>×</button></div><form onSubmit={async event=>{await save(event);}}><div className="fixed-assets-fields"><label>Nombre del activo<input required minLength={2} maxLength={160} value={name} onChange={e=>setName(e.target.value)} placeholder="Ej. Estanque de geomembrana"/></label><label>Valor de compra (COP)<MoneyInput required value={value} onChange={setValue} placeholder="0"/></label><label>Fecha de compra<input required type="date" value={purchaseDate} onChange={e=>setPurchaseDate(e.target.value)}/></label></div>{error&&<p className="form-error" role="alert">{error}</p>}<div className="fixed-assets-modal-actions"><button type="button" className="fixed-assets-cancel" disabled={busy} onClick={()=>{reset();setError("");setFormOpen(false);}}>Cancelar</button><button type="submit" className="fixed-assets-save" disabled={busy}>{busy?"Guardando…":editing?"Guardar cambios":"Registrar activo"}</button></div></form></div></div>}
  </section>;
}


function App() {
  const [active, setActive] = useState("Resumen");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [apiStatus, setApiStatus] = useState<"loading" | "online" | "offline">("loading");
  const [token, setToken] = useState<string | null>(() => window.localStorage.getItem("aquaconta_token"));
  const [session, setSession] = useState<AuthSession | null>(null);
  const [dashboard, setDashboard] = useState<DashboardData | null>(null);
  const [monthlyTrend, setMonthlyTrend] = useState<{label:string;income:number;ownerContributions:number;expense:number;biofloc:number;bioflocComplete:boolean}[]>([]);
  const [monthlyBioflocCosts, setMonthlyBioflocCosts] = useState<{amount:number;complete:boolean;reason?:string}>({amount:0,complete:false});
  const [databaseName, setDatabaseName] = useState<string>("");

  useEffect(() => {
    const originalFetch = window.fetch.bind(window);
    const apiBase = import.meta.env.VITE_API_URL || "";
    window.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      const response = await originalFetch(input, init);
      const requestUrl = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
      const method = (init?.method || (typeof input !== "string" && !(input instanceof URL) ? input.method : "GET")).toUpperCase();
      const financialMutation = /\/api\/v1\/(finance|accounting|loans|receivables|payables|shared-expenses|cash|movements|integrations\/biofloc)(\/|\?|$)/.test(requestUrl.slice(apiBase.length));
      if (response.ok && method !== "GET" && method !== "HEAD" && apiBase && requestUrl.startsWith(apiBase + "/api/v1/") && financialMutation) {
        window.dispatchEvent(new Event("aquaconta:financial-data-changed"));
      }
      return response;
    }) as typeof window.fetch;
    return () => { window.fetch = originalFetch; };
  }, []);

  useEffect(() => {
    const apiUrl = import.meta.env.VITE_API_URL;
    if (!apiUrl) { setApiStatus("offline"); return; }
    fetch(`${apiUrl}/api/v1/health`)
      .then(async (response) => {
        if (!response.ok) throw new Error("API unavailable");
        return response.json() as Promise<{ status: string; database: string }>;
      })
      .then((data) => { setDatabaseName(data.database); setApiStatus("online"); })
      .catch(() => setApiStatus("offline"));
  }, []);

  useEffect(() => {
    if (!token) { setSession(null); return; }
    const apiUrl = import.meta.env.VITE_API_URL;
    fetch(`${apiUrl}/api/v1/auth/me`, { headers: { Authorization: `Bearer ${token}` } })
      .then(async response => {
        if (!response.ok) throw new Error("Session expired");
        return response.json();
      })
      .then(data => setSession({ access_token: token, token_type: "bearer", ...data }))
      .catch(() => {
        window.localStorage.removeItem("aquaconta_token");
        setToken(null);
        setSession(null);
      });
  }, [token]);

  function handleAuthenticated(nextSession: AuthSession) {
    window.localStorage.setItem("aquaconta_token", nextSession.access_token);
    setSession(nextSession);
    setToken(nextSession.access_token);
  }

  function logout() {
    window.localStorage.removeItem("aquaconta_token");
    setToken(null);
    setSession(null);
  }

  const [reportMonthSelection, setReportMonthSelection] = useState(todayInBogota().slice(0,7));
  const [financialRefreshKey, setFinancialRefreshKey] = useState(0);
  useEffect(() => {
    const refresh = () => setFinancialRefreshKey(value => value + 1);
    window.addEventListener("aquaconta:financial-data-changed", refresh);
    return () => window.removeEventListener("aquaconta:financial-data-changed", refresh);
  }, []);
  const [reportYear, reportMonth] = (reportMonthSelection === "all" ? todayInBogota().slice(0,7) : reportMonthSelection).split("-").map(Number);
  const currentMonthLimit = todayInBogota().slice(0,7);
  const formatCOP = (value: string | number) => new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 2 }).format(Number(value || 0));
  const dashboardIncome = Number(dashboard?.income_recognized ?? 0);
  const dashboardExpenses = Number(dashboard?.expenses_recognized ?? 0) + monthlyBioflocCosts.amount;

  useEffect(() => {
    if (!token) { setDashboard(null); setMonthlyBioflocCosts({amount:0,complete:false}); return; }
    let cancelled = false;
    setDashboard(null);
    setMonthlyBioflocCosts({amount:0,complete:false});
    const month = reportMonthSelection === "all" ? "all" : `${reportYear}-${String(reportMonth).padStart(2,"0")}`;
    fetch(`${import.meta.env.VITE_API_URL}/api/v1/finance/dashboard?month=${month}`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then(async response => {
        if (!response.ok) throw new Error("No fue posible cargar el resumen financiero.");
        return response.json();
      })
      .then(data => {
        if (cancelled) return;
        const period = data.period_summary ?? {};
        setDashboard({
          ...period,
          cash_balances: data.current_cash_balances ?? [],
          period_cash_balances: data.period_cash_balances ?? [],
          cash: data.cash,
          assets: data.assets,
          liabilities: data.liabilities,
          working_capital: data.working_capital,
          cycles: data.cycles,
          production: data.production,
          period: data.period,
          current_as_of: data.current_as_of,
          monthly_total_expenses: period.monthly_total_expenses,
          monthly_operating_result: period.monthly_operating_result,
          monthly_costs_complete: period.monthly_costs_complete,
        });
        setMonthlyBioflocCosts({
          amount: Number(period.monthly_biofloc_production_cost ?? 0),
          complete: period.monthly_costs_complete === true,
          reason: period.monthly_costs_complete === true ? undefined : "Hay costos productivos o asignaciones pendientes de conciliación.",
        });
      })
      .catch(reason => {
        if (!cancelled) {
          setDashboard(null);
          setMonthlyBioflocCosts({amount:0,complete:false,reason:reason instanceof Error?reason.message:"No fue posible cargar el resumen financiero."});
        }
      });
    return () => { cancelled = true; };
  }, [token, reportMonthSelection, financialRefreshKey]);

  useEffect(() => {
    if (!token) { setMonthlyTrend([]); return; }
    setMonthlyTrend([]);
    let cancelled = false;
    const endMonth = todayInBogota().slice(0,7);
    fetch(`${import.meta.env.VITE_API_URL}/api/v1/finance/trend?end_month=${endMonth}`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then(async response => {
        if (!response.ok) throw new Error("No fue posible cargar el historial mensual.");
        return response.json() as Promise<{periods:{month:string;income:string;owner_contributions?:string;expense:string;biofloc_expense?:string;biofloc_source_complete?:boolean}[]}>;
      })
      .then(data => {
        const rows = data.periods.map(period => {
          const [year, month] = period.month.split("-").map(Number);
          const monthDate = new Date(Date.UTC(year, month - 1, 1));
          return {
            label: new Intl.DateTimeFormat("es-CO", { month: "short", timeZone: "UTC" }).format(monthDate),
            income: Number(period.income),
            ownerContributions: Number(period.owner_contributions ?? 0),
            expense: Number(period.expense),
            biofloc: Number(period.biofloc_expense ?? 0),
            bioflocComplete: period.biofloc_source_complete !== false,
          };
        });
        if (!cancelled) setMonthlyTrend(rows);
      })
      .catch(() => { if (!cancelled) setMonthlyTrend([]); });
    return () => { cancelled = true; };
  }, [token]);

  if (!session) return <AuthPage onAuthenticated={handleAuthenticated} />;

  return (
    <div className="app-shell">
      <aside className={`sidebar ${sidebarOpen ? "sidebar-open" : ""}`}>
        <div className="brand">
          <div className="brand-mark"><Fish size={21} strokeWidth={2.2} /></div>
          <div><strong>aqua<span>conta</span></strong><small>FINANZAS PISCÍCOLAS</small></div>
        </div>
        <div className="business-switcher">
          <div className="business-switch" aria-label="Empresa actual">
            <span className="business-avatar">{session.business.name.trim().split(/\\s+/).slice(0,2).map(x => x[0]).join("").toUpperCase()}</span>
            <span className="business-copy"><strong>{session.business.name}</strong><small>Empresa actual</small></span>
          </div>
        </div>
        <nav>
          {navigation.map((group) => (
            <section className="nav-group" key={group.label}>
              <p>{group.label}</p>
              {group.items.map(({ name, icon: Icon }) => (
                <button key={name} className={`nav-item ${active === name ? "active" : ""}`} onClick={() => { setActive(name); setSidebarOpen(false); }}>
                  <Icon size={17} strokeWidth={1.8} /><span>{name}</span>
                </button>
              ))}
            </section>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="profile">
            <div className="profile-avatar">{session.user.full_name.split(" ").slice(0,2).map(x => x[0]).join("").toUpperCase()}</div>
            <div><strong>{session.user.full_name}</strong><small>{session.user.role === "OWNER" ? "Propietario" : session.user.role}</small></div>
            <ChevronDown size={15} />
          </div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <button className="mobile-menu" onClick={() => setSidebarOpen(!sidebarOpen)} aria-label="Abrir menú"><Menu size={20} /></button>
          <div className="breadcrumb">AquaConta <span>/</span> <strong>{active}</strong></div>
          <div className="topbar-right">\n            <div className={`connection-status ${apiStatus}`}><span />{apiStatus === "online" ? `Conectado · ${databaseName}` : apiStatus === "loading" ? "Conectando..." : "API sin conexión"}</div>
            <button className="top-avatar" onClick={logout} title="Cerrar sesión"> {session.user.full_name.split(" ").slice(0,2).map(x => x[0]).join("").toUpperCase()} </button>
          </div>
        </header>

        <div className="content">
          {active === "Ciclos activos" ? <BioflocCyclesPage token={token ?? ""} activeOnly /> : active === "Ciclos productivos" ? <BioflocCyclesPage token={token ?? ""} /> : active === "Inventario" ? <InventoryPage token={token ?? ""} /> : active === "Ventas" ? <SimpleFinancePage token={token ?? ""} salesOnly /> : active === "Movimientos" ? <SimpleFinancePage token={token ?? ""} /> : active === "Registrar gasto compartido" ? <SimpleFinancePage token={token ?? ""} openSharedExpense /> : active === "Cuentas por cobrar" ? <SimpleFinancePage token={token ?? ""} filter="INCOME" /> : active === "Cuentas por pagar" ? <SimpleFinancePage token={token ?? ""} filter="EXPENSE" /> : active === "Caja y bancos" ? <SimpleCashPage token={token ?? ""} /> : active === "Gastos compartidos" ? <SharedExpensesPage token={token ?? ""} onRegister={()=>setActive("Registrar gasto compartido")} /> : active === "Terceros" ? <ThirdPartiesPage token={token ?? ""} /> : active === "Presupuestos" ? <SimpleBudgetsPage token={token ?? ""} /> : active === "Préstamos" ? <SimpleLoansPage token={token ?? ""} /> : active === "Activos fijos" ? <FixedAssetsPage token={token ?? ""} /> : active === "Informes financieros" ? <SimpleReportsPage token={token ?? ""} /> : active !== "Resumen" ? (
            <section className="module-placeholder">
              <div className="eyebrow"><span className="live-dot" /> AQUACONTA</div>
              <h1>{active}</h1>
              <p>Este módulo forma parte de la nueva arquitectura. Se habilitará conectado a los registros financieros reales, sin datos de demostración.</p>
              <span className="template-version">EN DESARROLLO</span>
            </section>
          ) : <>
          <div className="welcome-row">
            <div>
              <div className="eyebrow"><span className="live-dot" /> PANEL FINANCIERO</div>
              <h1>Resumen financiero</h1>
              <p className="subtitle">{reportMonthSelection==="all"?"Ingresos y egresos acumulados de todo el historial, junto con la situación financiera actual.":"Ingresos y gastos del periodo seleccionado, junto con la situación financiera actual."}</p>
            </div>
            <label className="date-filter">Periodo
              <select value={reportMonthSelection} onChange={event=>setReportMonthSelection(event.target.value)} aria-label="Seleccionar periodo del resumen financiero">
                <option value="all">Todo el historial</option>
                {Array.from({length:120},(_,index)=>{const date=new Date(Number(currentMonthLimit.slice(0,4)),Number(currentMonthLimit.slice(5,7))-1-index,1);const value=date.getFullYear()+"-"+String(date.getMonth()+1).padStart(2,"0");return <option key={value} value={value}>{date.toLocaleDateString("es-CO",{month:"long",year:"numeric"})}</option>;})}
              </select>
            </label>
          </div>

          <div className="notice">
            <div className="notice-icon"><Fish size={19} /></div>
            <div><strong>{apiStatus === "online" ? "La plataforma está conectada a su base de datos." : "Estamos preparando tu espacio financiero."}</strong><p>{apiStatus === "online" ? "La API y Neon responden correctamente. No se han creado movimientos ni saldos ficticios." : "La conexión con la API todavía no está disponible. Tus datos financieros se mostrarán cuando se registren en el sistema."}</p></div>
            <span className="notice-tag">CONFIGURACIÓN INICIAL</span>
          </div>

          <div className="section-heading"><div><h2>Vista general</h2><p>{reportMonthSelection==="all"?"Indicadores acumulados de todo el historial":"Indicadores del periodo seleccionado"}</p></div><span className="period-label">{dashboard && (Number(dashboard.income_recognized)>0 || Number(dashboard.expenses_recognized)>0 || monthlyBioflocCosts.amount>0 || dashboard.cash_balances.some(account=>Number(account.balance)!==0)) ? "ACTIVIDAD REGISTRADA" : "SIN ACTIVIDAD EN EL PERIODO"}</span></div>

          <div className="metrics-grid">
            {[
              { title: "Ingresos operacionales", value: dashboard ? formatCOP(dashboard.income_recognized) : "—", hint: "Ingresos causados; excluye aportes del propietario", icon: ArrowDownLeft, kind: "mint" },
              { title: "Aportes del propietario", value: dashboard ? formatCOP(dashboard.cash_owner_contributions ?? 0) : "—", hint: "Aportes recibidos; no son ventas ni ingresos operacionales", icon: Landmark, kind: "blue" },
              { title: "Egresos del periodo", value: dashboard ? monthlyBioflocCosts.complete ? formatCOP(dashboardExpenses) : "Pendiente" : "—", hint: monthlyBioflocCosts.complete ? "AquaConta + consumo Biofloc conciliado" : "Costos productivos pendientes de conciliación", icon: ArrowUpRight, kind: "rose" },
              { title: "Resultado del periodo", value: dashboard ? monthlyBioflocCosts.complete ? formatCOP(dashboardIncome-dashboardExpenses) : "Pendiente" : "—", hint: monthlyBioflocCosts.complete ? "Ingresos menos costos y gastos" : (monthlyBioflocCosts.reason ?? "Pendiente de conciliar costos productivos"), icon: BarChart3, kind: "gold" },
              { title: "Disponible hoy", value: dashboard ? formatCOP(dashboard.assets?.cash_and_banks ?? 0) : "—", hint: dashboard?.current_as_of ? `Caja y bancos al ${dashboard.current_as_of}` : "Saldo actual", icon: Wallet, kind: "blue" },
              { title: "Cierre del periodo", value: dashboard ? formatCOP(dashboard.cash?.period_closing ?? dashboard.cash_balances.reduce((sum,account) => sum + Number(account.balance),0)) : "—", hint: dashboard?.period?.cutoff ? `Saldo al ${dashboard.period.cutoff}` : "Saldo histórico", icon: Wallet, kind: "blue" },
              { title: "Activos corrientes conocidos", value: dashboard ? dashboard.assets?.known_current_assets == null ? "Pendiente" : formatCOP(dashboard.assets.known_current_assets) : "—", hint: dashboard?.assets?.inventory_valuation_complete ? "Caja + cartera + inventario conciliado" : "Pendiente de conciliar inventario", icon: Landmark, kind: "mint" },
              { title: "Deuda total", value: dashboard ? formatCOP(dashboard.liabilities?.total_debt ?? 0) : "—", hint: "Cuentas por pagar + capital de préstamos", icon: ArrowUpRight, kind: "rose" },
              { title: "Capital de trabajo conocido", value: dashboard ? dashboard.working_capital == null ? "Pendiente" : formatCOP(dashboard.working_capital) : "—", hint: "Activos corrientes − cuentas por pagar", icon: BadgeDollarSign, kind: "gold" },
              { title: "Ciclos activos", value: dashboard ? String(dashboard.cycles?.active_count ?? 0) : "—", hint: "Lotes en producción en Biofloc", icon: Fish, kind: "blue" },
              { title: "Costo acumulado de producción", value: dashboard ? dashboard.production?.accumulated_costs_complete ? formatCOP(dashboard.production.active_cycles_accumulated_cost) : "Pendiente" : "—", hint: "Ciclos activos · costos reconocidos a la fecha", icon: Wallet, kind: "gold" },
            ].map(({ title, value, hint, icon: Icon, kind }) => (
              <article className="metric-card" key={title}>
                <div className="metric-top"><span>{title}</span><div className={`metric-icon ${kind}`}><Icon size={18} /></div></div>
                <strong className="metric-value">{value}</strong>
                <p>{hint}</p>
              </article>
            ))}
          </div>

          <div className="lower-grid">
            <section className="panel chart-panel">
              <div className="panel-heading"><div><h2>Registro financiero mensual</h2><p>Ingresos operacionales y egresos · AquaConta + costos directos Biofloc</p></div><span className="muted-select">Últimos 12 meses</span></div>
              <div className="monthly-trend" aria-label="Ingresos y egresos de los últimos doce meses">
                {monthlyTrend.length===0 ? <div className="empty-chart"><div className="chart-art"><BarChart3 size={27}/></div><strong>Sin historial mensual disponible</strong><p>El gráfico aparecerá cuando la API pueda consultar los periodos financieros del rango seleccionado.</p></div> : <>
                  <div className="trend-legend"><span><i className="trend-income"/>Ingresos</span><span><i className="trend-expense"/>Egresos</span></div>
                  <div className="trend-bars">{monthlyTrend.map((item,index)=>{
                    const maximum=Math.max(1,...monthlyTrend.flatMap(row=>[row.income,row.expense]));
                    const incomeHeight=item.income>0?Math.max(2,item.income/maximum*100):0;
                    const expenseHeight=item.expense>0?Math.max(2,item.expense/maximum*100):0;
                    return <div className="trend-month" key={index} title={`${item.label}: ingresos operacionales ${formatCOP(item.income)} · egresos totales ${formatCOP(item.expense)} · Biofloc ${formatCOP(item.biofloc)}${item.bioflocComplete ? "" : " · advertencia en origen Biofloc"}`}>
                      <div className="trend-columns"><span className="trend-bar income" style={{height:`${incomeHeight}%`,display:item.income>0?"block":"none"}}/><span className="trend-bar expense" style={{height:`${expenseHeight}%`,display:item.expense>0?"block":"none"}}/></div>
                      <small>{item.label}</small>
                    </div>;
                  })}</div>
                  <p className="trend-caption">Los egresos suman los costos directos de consumo Biofloc por fecha de aplicación, evitando duplicar costos manuales asociados al mismo ciclo. El resultado del periodo solo se habilita cuando la conciliación financiera del ciclo está completa.</p>
                </>}
              </div>
            </section>
            <section className="panel balance-panel">
              <div className="panel-heading"><div><h2>Disponibilidad</h2><p>Saldo actual y cierre histórico</p></div><Wallet size={18} className="panel-icon" /></div>
              <div className="balance-total"><span>Disponible</span><strong>{dashboard?.cash_balances.length ? formatCOP(dashboard.cash_balances.reduce((sum,account) => sum + Number(account.balance),0)) : formatCOP(0)} <small>COP</small></strong></div>
              <div className="balance-row"><span><i className="balance-dot cash" />Caja</span><strong>{dashboard?.cash_balances.filter(a => a.cash_location === "CASH").map(a => formatCOP(a.balance)).join(" · ") || formatCOP(0)}</strong></div>
              <div className="balance-row"><span><i className="balance-dot bank" />Bancos</span><strong>{dashboard?.cash_balances.filter(a => a.cash_location === "BANK").map(a => formatCOP(a.balance)).join(" · ") || formatCOP(0)}</strong></div>
              <div className="balance-row"><span><i className="balance-dot bank" />Cierre del periodo</span><strong>{dashboard ? formatCOP(dashboard.cash?.period_closing ?? 0) : "—"}</strong></div>
              <div className="balance-foot">Disponible hoy y saldo histórico se calculan con sus respectivas fechas de corte.</div>
            </section>
          </div>

          {Boolean(dashboard?.production?.unassigned_production_costs?.length) && <section className="panel vouchers-list-panel" style={{marginTop:"18px"}}>
            <div className="panel-heading"><div><h2>Costos productivos sin asignar</h2><p>Estos movimientos bloquean la presentación de un resultado definitivo.</p></div><span className="period-label">{dashboard?.production?.unassigned_production_costs?.length ?? 0} PENDIENTES</span></div>
            {dashboard?.production?.unassigned_production_costs?.map(item=><div className="balance-row" key={item.id}>
              <span>{item.transaction_date} · {item.category_name} · {item.description}</span>
              <strong>{formatCOP(item.amount)}</strong>
            </div>)}
            <p className="template-footnote">Asocia cada gasto a un ciclo o regístralo como gasto compartido y distribúyelo. No se ha cambiado ningún movimiento automáticamente.</p>
          </section>}

          <section className="panel balance-panel" style={{marginTop:"18px"}}>
            <div className="panel-heading">
              <div><h2>Ciclos productivos activos</h2><p>Producción que actualmente mantiene actividad financiera</p></div>
              <span className="period-label">{dashboard?.cycles?.active_count ?? 0} ACTIVOS</span>
            </div>
            {!dashboard?.cycles?.active.length ? <p className="template-footnote">No hay ciclos activos sincronizados desde Biofloc.</p> : dashboard.cycles.active.map(cycle => (
              <div className="balance-row" key={cycle.code}>
                <span><i className="balance-dot cash" />{cycle.code}{cycle.tank_external_id ? ` · Estanque ${cycle.tank_external_id}` : ""}</span>
                <strong>{cycle.estimated_harvest_date ? `Cosecha ${cycle.estimated_harvest_date}` : cycle.sowing_date ?? "En producción"}</strong>
              </div>
            ))}
            <div className="balance-foot">Los ciclos se identifican por su estado ACTIVO en el inventario espejo de Biofloc. Los costos acumulados se muestran por separado.</div>
          </section>

          <div className="lower-grid" style={{marginTop:"18px"}}>
            <section className="panel balance-panel">
              <div className="panel-heading"><div><h2>Activos identificados</h2><p>Componentes del activo corriente disponible</p></div><Landmark size={18} className="panel-icon"/></div>
              <div className="balance-row"><span>Efectivo y bancos</span><strong>{dashboard ? formatCOP(dashboard.assets?.cash_and_banks ?? 0) : "—"}</strong></div>
              <div className="balance-row"><span>Cuentas por cobrar</span><strong>{dashboard ? formatCOP(dashboard.assets?.accounts_receivable ?? 0) : "—"}</strong></div>
              <div className="balance-row"><span>Inventario valorizado</span><strong>{dashboard ? dashboard.assets?.inventory_value == null ? "Pendiente" : formatCOP(dashboard.assets.inventory_value) : "—"}</strong></div>
              <div className="balance-foot">El total solo se presenta cuando el inventario puede conciliarse con el historial de movimientos de Biofloc.</div>
            </section>
            <section className="panel balance-panel">
              <div className="panel-heading"><div><h2>Obligaciones identificadas</h2><p>Deuda y vencimientos conocidos</p></div><ArrowUpRight size={18} className="panel-icon"/></div>
              <div className="balance-row"><span>Cuentas por pagar</span><strong>{dashboard ? formatCOP(dashboard.liabilities?.accounts_payable ?? 0) : "—"}</strong></div>
              <div className="balance-row"><span>Capital pendiente de préstamos</span><strong>{dashboard ? formatCOP(dashboard.liabilities?.outstanding_loans ?? 0) : "—"}</strong></div>
              <div className="balance-row"><span>Capital de préstamos con vencimiento en 12 meses</span><strong>{dashboard ? formatCOP(dashboard.liabilities?.current_loan_principal_due_12_months ?? 0) : "—"}</strong></div>
              <div className="balance-foot">La deuda total incluye cuentas por pagar y capital pendiente de préstamos. La porción corriente se informa por separado; la clasificación completa de pasivos sigue pendiente.</div>
            </section>
          </div>

          <div className="footer-note"><span>© 2026 AquaConta</span><span>Gestión financiera piscícola · COP · America/Bogota</span></div>
          </>}
        </div>
      </main>
    </div>
  );
}

export default App;
