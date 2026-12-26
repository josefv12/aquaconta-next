import {
  Activity,
  ArrowDownLeft,
  ArrowUpRight,
  BadgeDollarSign,
  BarChart3,
  BookOpen,
  ChevronDown,
  CircleHelp,
  CreditCard,
  Fish,
  LayoutDashboard,
  Landmark,
  Menu,
  Wallet,
  Users,
} from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

function todayInBogota(): string {
  const parts = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Bogota", year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(new Date());
  const values = Object.fromEntries(parts.map(part => [part.type, part.value]));
  return `${values.year}-${values.month}-${values.day}`;
}

const navigation = [
  {
    label: "GENERAL",
    items: [{ name: "Resumen", icon: LayoutDashboard }, { name: "Ciclos productivos", icon: Fish }, { name: "Ventas", icon: Fish }],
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
    ],
  },
  {
    label: "ANÁLISIS",
    items: [{ name: "Informes financieros", icon: BarChart3 }, { name: "Presupuestos", icon: BadgeDollarSign }],
  },
];


type AccountTemplate = {
  code: string;
  name: string;
  nature: string;
  parent_code: string | null;
  allow_posting: boolean;
  display_order: number;
};

export function AccountTemplatePage() {
  const [accounts, setAccounts] = useState<AccountTemplate[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const apiUrl = import.meta.env.VITE_API_URL;
    if (!apiUrl) {
      setError("No se configuró la dirección de la API.");
      setLoading(false);
      return;
    }
    fetch(`${apiUrl}/api/v1/account-templates?version=AQUA-1`)
      .then(async (response) => {
        if (!response.ok) throw new Error("No fue posible consultar la plantilla.");
        return response.json() as Promise<{ accounts: AccountTemplate[] }>;
      })
      .then((data) => setAccounts(data.accounts))
      .catch((reason: Error) => setError(reason.message))
      .finally(() => setLoading(false));
  }, []);

  const natureNames: Record<string, string> = {
    ASSET: "Activo",
    LIABILITY: "Pasivo",
    EQUITY: "Patrimonio",
    INCOME: "Ingreso",
    COST: "Costo",
    EXPENSE: "Gasto",
  };

  return (
    <section className="account-template-page">
      <div className="welcome-row">
        <div>
          <div className="eyebrow"><span className="live-dot" /> CONTABILIDAD</div>
          <h1>Plan de cuentas</h1>
          <p className="subtitle">Estructura contable de gestión diseñada para una operación piscícola.</p>
        </div>
        <span className="template-version">PLANTILLA AQUA-1</span>
      </div>
      <div className="notice">
        <div className="notice-icon"><BookOpen size={19} /></div>
        <div><strong>Catálogo base de cuentas</strong><p>Esta es una plantilla administrativa editable al configurar la empresa. No corresponde a un plan oficial tributario ni crea movimientos contables.</p></div>
        <span className="notice-tag">36 CUENTAS</span>
      </div>
      <section className="panel template-panel">
        <div className="panel-heading">
          <div><h2>Estructura contable recomendada</h2><p>Clasificación por naturaleza y nivel de contabilización</p></div>
          <span className="period-label">{loading ? "CARGANDO..." : `${accounts.length} CUENTAS`}</span>
        </div>
        {error && <div className="inline-error">{error}</div>}
        {loading ? (
          <div className="table-empty">Consultando la plantilla en Neon…</div>
        ) : (
          <div className="template-table-wrap">
            <table className="template-table">
              <thead><tr><th>Código</th><th>Nombre de cuenta</th><th>Naturaleza</th><th>Registro</th></tr></thead>
              <tbody>
                {accounts.map((account) => (
                  <tr key={account.code} className={account.allow_posting ? "" : "account-parent"}>
                    <td className="account-code">{account.code}</td>
                    <td>{account.name}</td>
                    <td><span className={`nature-tag nature-${account.nature.toLowerCase()}`}>{natureNames[account.nature] ?? account.nature}</span></td>
                    <td>{account.allow_posting ? "Permite movimientos" : "Cuenta agrupadora"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <p className="template-footnote">La plantilla se copia a las cuentas de la empresa durante su configuración inicial. Los movimientos reales siempre se registran en cuentas propias de esa empresa.</p>
    </section>
  );
}


type DashboardData = {
  income_recognized: string;
  expenses_recognized: string;
  receivable: string;
  payable: string;
  cash_balances: { cash_location: string; balance: string }[];
  has_activity?: boolean;
  income?: string;
  production_cost?: string;
  operating_expenses?: string;
  financial_expenses?: string;
  operating_result?: string;
  net_result_after_financing?: string;
  cash_collections?: string;
  cash_disbursements?: string;
  net_cash_flow?: string;
};

type AuthSession = {
  access_token: string;
  token_type: "bearer";
  user: { id: string; full_name: string; email: string; role: string };
  business: { id: string; name: string; currency: string; timezone: string };
  businesses?: { id: string; name: string; role: string }[];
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
  const [businessOptions, setBusinessOptions] = useState<{id:string;name:string;role:string}[]>([]);
  const [selectedBusinessId, setSelectedBusinessId] = useState("");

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
          ? { email, password, business_id: selectedBusinessId || undefined }
          : { email, password, full_name: fullName, business_name: businessName, bootstrap_token: bootstrapToken }),
      });
      const data = await response.json();
      if (!response.ok) {
        if (mode === "login" && response.status === 409 && data.detail?.code === "BUSINESS_SELECTION_REQUIRED") {
          const options = Array.isArray(data.detail.businesses) ? data.detail.businesses : [];
          setBusinessOptions(options);
          setSelectedBusinessId(options[0]?.id ?? "");
          return;
        }
        throw new Error(typeof data.detail === "string" ? data.detail : "No fue posible iniciar sesión.");
      }
      setBusinessOptions([]);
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
          <label>Correo electrónico<input type="email" value={email} onChange={e => { setEmail(e.target.value); setBusinessOptions([]); setSelectedBusinessId(""); }} placeholder="correo@empresa.com" autoComplete="email" required /></label>
          <label>Contraseña<input type="password" value={password} onChange={e => setPassword(e.target.value)} placeholder={mode === "setup" ? "Mínimo 12 caracteres" : "Tu contraseña"} minLength={mode === "setup" ? 12 : 1} maxLength={72} autoComplete={mode === "setup" ? "new-password" : "current-password"} required /></label>
          {mode === "login" && businessOptions.length > 1 && <label>Empresa<select value={selectedBusinessId} onChange={e => setSelectedBusinessId(e.target.value)} required><option value="">Selecciona una empresa</option>{businessOptions.map(item => <option key={item.id} value={item.id}>{item.name} · {item.role}</option>)}</select></label>}
          {error && <div className="auth-error">{error}</div>}
          <button className="auth-submit" type="submit" disabled={busy || (mode === "login" && businessOptions.length > 1 && !selectedBusinessId)}>{busy ? "Procesando…" : mode === "login" ? businessOptions.length > 1 ? "Ingresar a la empresa" : "Iniciar sesión" : "Crear empresa y propietario"}</button>
        </form>
        {setupAvailable && <button className="auth-switch" onClick={() => { setMode(mode === "login" ? "setup" : "login"); setError(""); }}>
          {mode === "login" ? "¿Primera vez? Configurar empresa" : "Ya tengo una cuenta · Iniciar sesión"}
        </button>}
        <div className="auth-security">Conexión protegida · COP · America/Bogota</div>
      </section>
    </main>
  );
}


type LedgerAccount = { id: string; code: string; name: string; nature: string; allow_posting: boolean };
type VoucherRow = {
  id: string; voucher_number: number; voucher_type: string; voucher_date: string;
  description: string; status: string; total_amount: string; line_count: number; is_reversed?: boolean;
};
type VoucherLineDraft = { account_id: string; debit: string; credit: string; description: string; cycle_external_id: string };

export function VouchersPage({ token }: { token: string }) {
  const [accounts, setAccounts] = useState<LedgerAccount[]>([]);
  const [vouchers, setVouchers] = useState<VoucherRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [voucherDate, setVoucherDate] = useState(new Date().toLocaleDateString("en-CA", { timeZone: "America/Bogota" }));
  const [description, setDescription] = useState("");
  const [voucherType, setVoucherType] = useState("GENERAL");
  const [lines, setLines] = useState<VoucherLineDraft[]>([
    { account_id: "", debit: "", credit: "0", description: "", cycle_external_id: "" },
    { account_id: "", debit: "0", credit: "", description: "", cycle_external_id: "" },
  ]);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const apiUrl = import.meta.env.VITE_API_URL;
      const headers = { Authorization: `Bearer ${token}` };
      const [accountResponse, voucherResponse] = await Promise.all([
        fetch(`${apiUrl}/api/v1/accounts`, { headers }),
        fetch(`${apiUrl}/api/v1/vouchers`, { headers }),
      ]);
      if (!accountResponse.ok || !voucherResponse.ok) throw new Error("No fue posible cargar la información contable.");
      const accountData = await accountResponse.json() as { accounts: LedgerAccount[] };
      const voucherData = await voucherResponse.json() as { vouchers: VoucherRow[] };
      setAccounts(accountData.accounts.filter(account => account.allow_posting));
      setVouchers(voucherData.vouchers);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Error de conexión.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [token]);

  function updateLine(index: number, field: keyof VoucherLineDraft, value: string) {
    setLines(current => current.map((line, i) => i === index ? { ...line, [field]: value } : line));
  }

  async function reverseVoucher(id:string){
    if(!window.confirm("¿Deseas crear un comprobante de reversión? El original permanecerá intacto."))return;
    setError("");setSuccess("");
    try{
      const response=await fetch(import.meta.env.VITE_API_URL+"/api/v1/vouchers/"+id+"/reverse",{method:"POST",headers:{Authorization:"Bearer "+token}});
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible revertir el comprobante.");
      setSuccess("Se creó el comprobante de reversión No. "+data.voucher_number+".");
      await load();
    }catch(reason){setError(reason instanceof Error?reason.message:"Error al revertir.");}
  }

  async function saveVoucher(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setSuccess("");
    try {
      const response = await fetch(`${import.meta.env.VITE_API_URL}/api/v1/vouchers`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify({
          voucher_type: voucherType,
          voucher_date: voucherDate,
          description,
          lines: lines.map(line => ({
            account_id: line.account_id,
            debit: line.debit || "0",
            credit: line.credit || "0",
            description: line.description || null,
            cycle_external_id: line.cycle_external_id || null,
          })),
        }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail ?? "No fue posible guardar el comprobante.");
      setSuccess(`Comprobante No. ${data.voucher.voucher_number} contabilizado correctamente.`);
      setDescription("");
      setLines([
        { account_id: "", debit: "", credit: "0", description: "", cycle_external_id: "" },
        { account_id: "", debit: "0", credit: "", description: "", cycle_external_id: "" },
      ]);
      setShowForm(false);
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Error al guardar el comprobante.");
    } finally {
      setSaving(false);
    }
  }

  const currency = (value: string | number) => new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 2 }).format(Number(value || 0));
  const totalDebit = lines.reduce((sum, line) => sum + Number(line.debit || 0), 0);
  const totalCredit = lines.reduce((sum, line) => sum + Number(line.credit || 0), 0);
  const balanced = totalDebit > 0 && Math.abs(totalDebit - totalCredit) < 0.005;

  return (
    <section className="vouchers-page">
      <div className="welcome-row">
        <div><div className="eyebrow"><span className="live-dot" /> CONTABILIDAD</div><h1>Comprobantes</h1><p className="subtitle">Registra operaciones mediante partida doble y conserva su trazabilidad.</p></div>
        <button className="primary-action" onClick={() => { setShowForm(!showForm); setError(""); setSuccess(""); }}> {showForm ? "Cancelar" : "+ Nuevo comprobante"} </button>
      </div>
      {success && <div className="success-message">{success}</div>}
      {error && <div className="inline-error">{error}</div>}
      {showForm && <section className="panel voucher-form-panel">
        <div className="panel-heading"><div><h2>Nuevo comprobante</h2><p>El comprobante se contabiliza cuando sus débitos y créditos cuadran.</p></div><span className="period-label">COP</span></div>
        <form className="voucher-form" onSubmit={saveVoucher}>
          <div className="voucher-meta">
            <label>Tipo<select value={voucherType} onChange={e => setVoucherType(e.target.value)}><option value="GENERAL">General</option><option value="INCOME">Ingreso</option><option value="EXPENSE">Gasto</option><option value="RECEIPT">Recaudo</option><option value="PAYMENT">Pago</option><option value="TRANSFER">Traslado</option></select></label>
            <label>Fecha<input type="date" value={voucherDate} onChange={e => setVoucherDate(e.target.value)} required /></label>
            <label className="voucher-description">Concepto<input value={description} onChange={e => setDescription(e.target.value)} placeholder="Describe la operación" minLength={3} maxLength={240} required /></label>
          </div>
          <div className="voucher-lines-heading"><strong>Detalle contable</strong><span>Los importes deben cuadrar</span></div>
          <div className="voucher-lines">
            {lines.map((line,index) => <div className="voucher-line" key={index}>
              <label>Cuenta<select value={line.account_id} onChange={e => updateLine(index,"account_id",e.target.value)} required><option value="">Seleccionar cuenta</option>{accounts.map(account => <option key={account.id} value={account.id}>{account.code} · {account.name}</option>)}</select></label>
              <label>Débito<input inputMode="decimal" type="number" min="0" step="0.01" value={line.debit} onChange={e => updateLine(index,"debit",e.target.value)} /></label>
              <label>Crédito<input inputMode="decimal" type="number" min="0" step="0.01" value={line.credit} onChange={e => updateLine(index,"credit",e.target.value)} /></label>
              <label>Detalle<input value={line.description} onChange={e => updateLine(index,"description",e.target.value)} placeholder="Opcional" /></label>
              <label>Ciclo Biofloc<input value={line.cycle_external_id} onChange={e => updateLine(index,"cycle_external_id",e.target.value)} placeholder="LT-0001" /></label>
              {lines.length > 2 && <button type="button" className="remove-line" onClick={() => setLines(current => current.filter((_,i) => i !== index))} aria-label="Quitar línea">×</button>}
            </div>)}
          </div>
          <div className="voucher-form-actions">
            <button type="button" className="secondary-action" onClick={() => setLines(current => [...current,{account_id:"",debit:"0",credit:"",description:"",cycle_external_id:""}])}>+ Agregar línea</button>
            <div className="voucher-totals"><span>Débitos <strong>{currency(totalDebit)}</strong></span><span>Créditos <strong>{currency(totalCredit)}</strong></span><span className={balanced ? "balanced" : "unbalanced"}>{balanced ? "Cuadrado" : "Sin cuadrar"}</span></div>
            <button className="primary-action" type="submit" disabled={saving || !balanced || lines.some(line => !line.account_id)}>{saving ? "Guardando…" : "Contabilizar comprobante"}</button>
          </div>
        </form>
      </section>}
      <section className="panel vouchers-list-panel">
        <div className="panel-heading"><div><h2>Historial de comprobantes</h2><p>Movimientos contabilizados en tu empresa</p></div><span className="period-label">{vouchers.length} REGISTROS</span></div>
        {loading ? <div className="table-empty">Cargando comprobantes…</div> : vouchers.length === 0 ? <div className="table-empty"><BookOpen size={24}/><strong>No hay comprobantes registrados</strong><p>Al registrar tu primera operación aparecerá aquí.</p></div> : <div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Número</th><th>Fecha</th><th>Tipo</th><th>Concepto</th><th>Líneas</th><th>Valor</th><th>Estado</th><th>Acción</th></tr></thead><tbody>{vouchers.map(voucher => <tr key={voucher.id}><td className="account-code">#{voucher.voucher_number}</td><td>{new Date(`${voucher.voucher_date}T12:00:00`).toLocaleDateString("es-CO")}</td><td>{voucher.voucher_type}</td><td>{voucher.description}</td><td>{voucher.line_count}</td><td>{currency(voucher.total_amount)}</td><td><span className="posted-tag">{voucher.is_reversed?"Revertido":"Contabilizado"}</span></td><td>{voucher.voucher_type!=="REVERSAL"&&!voucher.is_reversed&&<button className="secondary-action" onClick={()=>reverseVoucher(voucher.id)}>Revertir</button>}</td></tr>)}</tbody></table></div>}
      </section>
    </section>
  );
}


type ThirdPartyRow = { id: string; party_type: string; legal_name: string; document_type: string | null; document_number: string | null; email: string | null; phone: string | null };
type FinancialDocumentRow = { id: string; document_type: string; document_number: string | null; issue_date: string; due_date: string | null; description: string; original_amount: string; balance_amount: string; status: string; third_party_name: string };
type CashAccountRow = { id: string; account_type: string; name: string; ledger_account_id: string };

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

export function FinancialDocumentsPage({token,type}:{token:string;type:"RECEIVABLE"|"PAYABLE"}){
  const [documents,setDocuments]=useState<FinancialDocumentRow[]>([]);
  const [parties,setParties]=useState<ThirdPartyRow[]>([]);
  const [accounts,setAccounts]=useState<LedgerAccount[]>([]);
  const [showForm,setShowForm]=useState(false);
  const [party,setParty]=useState("");const [account,setAccount]=useState("");
  const [issueDate,setIssueDate]=useState(new Date().toLocaleDateString("en-CA",{timeZone:"America/Bogota"}));
  const [dueDate,setDueDate]=useState("");const [number,setNumber]=useState("");const [description,setDescription]=useState("");const [amount,setAmount]=useState("");const [cycleCode,setCycleCode]=useState("");
  const [error,setError]=useState("");const [saving,setSaving]=useState(false);const [loading,setLoading]=useState(true);
  const title=type==="RECEIVABLE"?"Cuentas por cobrar":"Cuentas por pagar";
  const money=(value:string)=>new Intl.NumberFormat("es-CO",{style:"currency",currency:"COP",maximumFractionDigits:2}).format(Number(value||0));
  async function load(){
    try{
      const headers={Authorization:`Bearer ${token}`};
      const [docsRes,partiesRes,accountsRes]=await Promise.all([
        fetch(`${import.meta.env.VITE_API_URL}/api/v1/financial-documents?document_type=${type}`,{headers}),
        fetch(`${import.meta.env.VITE_API_URL}/api/v1/third-parties`,{headers}),
        fetch(`${import.meta.env.VITE_API_URL}/api/v1/accounts`,{headers})
      ]);
      if(!docsRes.ok||!partiesRes.ok||!accountsRes.ok)throw new Error("No fue posible cargar la cartera.");
      const [docs,partyData,accountData]=await Promise.all([docsRes.json(),partiesRes.json(),accountsRes.json()]);
      setDocuments(docs.documents);setParties(partyData.third_parties);setAccounts(accountData.accounts.filter((a:LedgerAccount)=>a.allow_posting&& (type==="RECEIVABLE"?a.nature==="INCOME":["COST","EXPENSE","ASSET"].includes(a.nature))));
    }catch(reason){setError(reason instanceof Error?reason.message:"Error de conexión.");}
    finally{setLoading(false);}
  }
  useEffect(()=>{void load();},[token,type]);
  async function save(event:FormEvent<HTMLFormElement>){
    event.preventDefault();setSaving(true);setError("");
    try{
      const response=await fetch(`${import.meta.env.VITE_API_URL}/api/v1/financial-documents`,{
        method:"POST",headers:{Authorization:`Bearer ${token}`,"Content-Type":"application/json"},
        body:JSON.stringify({document_type:type,third_party_id:party,counterpart_account_id:account,issue_date:issueDate,due_date:dueDate||null,document_number:number||null,description,amount,cycle_external_id:cycleCode||null})
      });
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible guardar el documento.");
      setShowForm(false);setAmount("");setDescription("");setNumber("");setDueDate("");setCycleCode("");await load();
    }catch(reason){setError(reason instanceof Error?reason.message:"Error al guardar.");}
    finally{setSaving(false);}
  }
  const openBalance=documents.filter(d=>d.status==="OPEN"||d.status==="PARTIAL").reduce((sum,d)=>sum+Number(d.balance_amount),0);
  return <section className="vouchers-page">
    <div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> CARTERA</div><h1>{title}</h1><p className="subtitle">{type==="RECEIVABLE"?"Ventas y valores pendientes de recaudo.":"Obligaciones con proveedores y otros acreedores."}</p></div><button className="primary-action" onClick={()=>setShowForm(!showForm)}>{showForm?"Cancelar":type==="RECEIVABLE"?"+ Registrar venta":" + Registrar obligación"}</button></div>
    <div className="metrics-grid single-metric"><article className="metric-card"><div className="metric-top"><span>Saldo pendiente</span><div className="metric-icon blue"><Wallet size={18}/></div></div><strong className="metric-value">{money(String(openBalance))}</strong><p>{documents.filter(d=>d.status==="OPEN"||d.status==="PARTIAL").length} documentos abiertos</p></article></div>
    {error&&<div className="inline-error">{error}</div>}
    {showForm&&<section className="panel voucher-form-panel"><div className="panel-heading"><div><h2>{type==="RECEIVABLE"?"Registrar ingreso por cobrar":"Registrar cuenta por pagar"}</h2><p>Se crea el documento y su comprobante contable de causación.</p></div></div>
      {parties.length===0?<div className="table-empty">Primero registra un cliente o proveedor en el módulo Terceros.</div>:<form className="voucher-form" onSubmit={save}>
        <div className="voucher-meta document-meta">
          <label>Tercero<select value={party} onChange={e=>setParty(e.target.value)} required><option value="">Seleccionar tercero</option>{parties.map(p=><option key={p.id} value={p.id}>{p.legal_name}</option>)}</select></label>
          <label>Cuenta de contrapartida<select value={account} onChange={e=>setAccount(e.target.value)} required><option value="">Seleccionar cuenta</option>{accounts.map(a=><option key={a.id} value={a.id}>{a.code} · {a.name}</option>)}</select></label>
          <label>Fecha de emisión<input type="date" value={issueDate} onChange={e=>setIssueDate(e.target.value)} required/></label>
          <label>Fecha de vencimiento<input type="date" value={dueDate} onChange={e=>setDueDate(e.target.value)}/></label>
          <label>Número de documento<input value={number} onChange={e=>setNumber(e.target.value)} placeholder="Opcional"/></label>
          <label>Valor (COP)<input type="number" min="0.01" step="0.01" value={amount} onChange={e=>setAmount(e.target.value)} required/></label>
          <label>Ciclo Biofloc<input value={cycleCode} onChange={e=>setCycleCode(e.target.value)} placeholder="Código del lote (opcional)"/></label><label className="document-description">Concepto<input value={description} onChange={e=>setDescription(e.target.value)} minLength={3} required placeholder="Describe la operación"/></label>
        </div>
        <div className="voucher-form-actions"><button className="primary-action" disabled={saving||!party||!account}>{saving?"Guardando…":"Guardar y contabilizar"}</button></div>
      </form>}
    </section>}
    <section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Documentos</h2><p>Estado de la cartera por tercero</p></div><span className="period-label">{documents.length} REGISTROS</span></div>
      {loading?<div className="table-empty">Cargando documentos…</div>:documents.length===0?<div className="table-empty"><strong>No hay documentos registrados</strong><p>Los documentos nuevos aparecerán aquí.</p></div>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Documento</th><th>Tercero</th><th>Emisión</th><th>Vencimiento</th><th>Valor original</th><th>Saldo</th><th>Estado</th></tr></thead><tbody>{documents.map(d=><tr key={d.id}><td>{d.document_number||d.description}</td><td>{d.third_party_name}</td><td>{new Date(`${d.issue_date}T12:00:00`).toLocaleDateString("es-CO")}</td><td>{d.due_date?new Date(`${d.due_date}T12:00:00`).toLocaleDateString("es-CO"):"—"}</td><td>{money(d.original_amount)}</td><td>{money(d.balance_amount)}</td><td><span className={d.status==="PAID"?"posted-tag":"nature-tag"}>{d.status==="PAID"?"Pagado":d.status==="PARTIAL"?"Parcial":d.status==="VOID"?"Anulado":"Pendiente"}</span></td></tr>)}</tbody></table></div>}
    </section>
  </section>;
}

export function PaymentsPage({token}:{token:string}){
  const [payments,setPayments]=useState<any[]>([]);const [cash,setCash]=useState<CashAccountRow[]>([]);const [docs,setDocs]=useState<FinancialDocumentRow[]>([]);
  const [type,setType]=useState<"COLLECTION"|"DISBURSEMENT">("COLLECTION");const [cashId,setCashId]=useState("");const [docId,setDocId]=useState("");const [amount,setAmount]=useState("");const [date,setDate]=useState(new Date().toLocaleDateString("en-CA",{timeZone:"America/Bogota"}));const [reference,setReference]=useState("");const [description,setDescription]=useState("");
  const [showForm,setShowForm]=useState(false);const [error,setError]=useState("");const [saving,setSaving]=useState(false);const [loading,setLoading]=useState(true);
  const money=(value:string|number|undefined)=>new Intl.NumberFormat("es-CO",{style:"currency",currency:"COP",maximumFractionDigits:2}).format(Number(value||0));
  async function load(){
    try{
      const headers={Authorization:`Bearer ${token}`};
      const [p,c,d]=await Promise.all([
        fetch(`${import.meta.env.VITE_API_URL}/api/v1/payments`,{headers}),
        fetch(`${import.meta.env.VITE_API_URL}/api/v1/cash-accounts`,{headers}),
        fetch(`${import.meta.env.VITE_API_URL}/api/v1/financial-documents`,{headers})
      ]);
      if(!p.ok||!c.ok||!d.ok)throw new Error("No fue posible cargar tesorería.");
      const [pd,cd,dd]=await Promise.all([p.json(),c.json(),d.json()]);
      setPayments(pd.payments);setCash(cd.cash_accounts);setDocs(dd.documents);
    }catch(reason){setError(reason instanceof Error?reason.message:"Error de conexión.");}
    finally{setLoading(false);}
  }
  useEffect(()=>{void load();},[token]);
  const eligibleDocs=docs.filter(d=>d.document_type===(type==="COLLECTION"?"RECEIVABLE":"PAYABLE")&&(d.status==="OPEN"||d.status==="PARTIAL"));
  const selectedDoc=eligibleDocs.find(d=>d.id===docId);
  async function save(event:FormEvent<HTMLFormElement>){
    event.preventDefault();setSaving(true);setError("");
    try{
      const response=await fetch(`${import.meta.env.VITE_API_URL}/api/v1/payments`,{
        method:"POST",headers:{Authorization:`Bearer ${token}`,"Content-Type":"application/json"},
        body:JSON.stringify({payment_type:type,cash_account_id:cashId,payment_date:date,amount,reference:reference||null,description:description||null,applications:[{financial_document_id:docId,applied_amount:amount}]})
      });
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible registrar el movimiento.");
      setShowForm(false);setAmount("");setReference("");setDescription("");setDocId("");await load();
    }catch(reason){setError(reason instanceof Error?reason.message:"Error al guardar.");}
    finally{setSaving(false);}
  }
  return <section className="vouchers-page">
    <div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> TESORERÍA</div><h1>Caja y bancos</h1><p className="subtitle">Registra recaudos y pagos, separados de la causación contable.</p></div><button className="primary-action" onClick={()=>setShowForm(!showForm)}>{showForm?"Cancelar":"+ Registrar movimiento"}</button></div>
    {error&&<div className="inline-error">{error}</div>}
    {showForm&&<section className="panel voucher-form-panel"><div className="panel-heading"><div><h2>Nuevo movimiento de tesorería</h2><p>El pago se aplica a un documento abierto y genera su comprobante.</p></div></div>
      <form className="voucher-form" onSubmit={save}><div className="voucher-meta document-meta">
        <label>Movimiento<select value={type} onChange={e=>{setType(e.target.value as "COLLECTION"|"DISBURSEMENT");setDocId("");setAmount("");}}><option value="COLLECTION">Recaudo de cliente</option><option value="DISBURSEMENT">Pago a proveedor</option></select></label>
        <label>Caja o banco<select value={cashId} onChange={e=>setCashId(e.target.value)} required><option value="">Seleccionar cuenta</option>{cash.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
        <label>Documento<select value={docId} onChange={e=>{setDocId(e.target.value);const found=eligibleDocs.find(d=>d.id===e.target.value);setAmount(found?.balance_amount??"");}} required><option value="">Seleccionar documento</option>{eligibleDocs.map(d=><option key={d.id} value={d.id}>{d.third_party_name} · {d.description} · saldo {money(d.balance_amount)}</option>)}</select></label>
        <label>Fecha<input type="date" value={date} onChange={e=>setDate(e.target.value)} required/></label>
        <label>Valor aplicado<input type="number" min="0.01" step="0.01" max={selectedDoc?.balance_amount} value={amount} onChange={e=>setAmount(e.target.value)} required/></label>
        <label>Referencia<input value={reference} onChange={e=>setReference(e.target.value)} placeholder="Comprobante o transferencia"/></label>
        <label className="document-description">Descripción<input value={description} onChange={e=>setDescription(e.target.value)} placeholder="Opcional"/></label>
      </div>
      {selectedDoc&&<p className="payment-balance-note">Saldo pendiente del documento: <strong>{money(selectedDoc.balance_amount)}</strong></p>}
      <div className="voucher-form-actions"><button className="primary-action" disabled={saving||!cashId||!docId||Number(amount)<=0||Number(amount)>Number(selectedDoc?.balance_amount??0)}>{saving?"Guardando…":"Registrar movimiento"}</button></div></form>
    </section>}
    <section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Movimientos registrados</h2><p>Recaudos y desembolsos aplicados</p></div><span className="period-label">{payments.length} REGISTROS</span></div>
      {loading?<div className="table-empty">Cargando tesorería…</div>:payments.length===0?<div className="table-empty"><strong>No hay movimientos de tesorería</strong><p>Los cobros y pagos aparecerán aquí cuando se registren.</p></div>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Fecha</th><th>Tipo</th><th>Tercero</th><th>Cuenta</th><th>Referencia</th><th>Valor</th><th>Comprobante</th></tr></thead><tbody>{payments.map(p=><tr key={p.id}><td>{new Date(`${p.payment_date}T12:00:00`).toLocaleDateString("es-CO")}</td><td>{p.payment_type==="COLLECTION"?"Recaudo":"Pago"}</td><td>{p.third_party_name||"—"}</td><td>{p.cash_account_name}</td><td>{p.reference||"—"}</td><td>{money(p.amount)}</td><td>#{p.voucher_number}</td></tr>)}</tbody></table></div>}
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
  projected:{projected_harvest_date:string|null;expected_harvest_kg:string;expected_sale_price_kg:string;expected_revenue:string;future_revenue:string;remaining_costs:string;remaining_feed_cost:string;remaining_biofloc_cost:string;remaining_labor_cost:string;remaining_other_cost:string;projected_operating_result:string|null;result_complete?:boolean;result_unavailable_reason?:string|null;notes:string|null}|null;
  financial_reconciliation?:{expenses:{recognized:string;paid:string;pending:string};income:{recognized:string;collected:string;receivable:string};scope:string};
};
type BioflocCycle = {
  source_id:string;
  lot:{id:number;codigo:string;estanque_id:number;fecha_siembra:string;fecha_estimada_cosecha?:string;cantidad_sembrada:number;estado?:{nombre?:string};especie?:{nombre_comun?:string}};
  costs:{finanzas?:{gastos_directos_lote?:string;ingresos_lote?:string;utilidad?:string|null;costos_completos?:boolean;costos_completos_motivo?:string|null;gastos_registrados?:number;ventas_registradas?:number};eficiencia?:{costo_alimentacion?:string|null;costo_por_kg?:string|null};productividad?:{peso_cosechado_kg?:string|null};cost_detail?:{costo_directo_lote?:string;alimento?:string;alevinos?:string;biofloc_insumos?:string;otros_costos_directos?:string;costos_estanque_no_asignados?:string;kg_alimento_suministrado?:string;peces_sembrados?:number;detalle?:{fecha:string;categoria:string;concepto:string;cantidad?:string|null;unidad?:string|null;costo_unitario?:string|null;costo_total:string;referencia_tipo?:string|null;referencia_id?:number|null}[];conciliacion_biofloc?:{producto:string;cantidad_consumida:string;cantidad_salida:string;diferencia:string;conciliado:boolean}[]}|null}|null;
  finance?:CycleFinancialView;
  synced_at:string;
};
type BioflocSyncRun = {id:string;started_at:string;finished_at:string|null;status:string;records_read:number;records_written:number;error_summary:string|null};

function BioflocCyclesPage({token}:{token:string}){
  const [cycles,setCycles]=useState<BioflocCycle[]>([]);
  const [runs,setRuns]=useState<BioflocSyncRun[]>([]);
  const [entities,setEntities]=useState<{source_entity:string;records:number;last_synced_at:string}[]>([]);
  const [inventory,setInventory]=useState<{source_id:string;codigo:string;nombre:string;unidad:string;unidad_comercial:string;stock_actual:string|number;stock_minimo:string|number;synced_at:string}[]>([]);
  const [unassignedCosts,setUnassignedCosts]=useState<{id:number;transaction_date:string;description:string;amount:string;category_name:string;status:string;third_party_name:string|null}[]>([]);
  const [inventorySyncAt,setInventorySyncAt]=useState<string|null>(null);
  const [selectedCode,setSelectedCode]=useState("");
  const [cycleTab,setCycleTab]=useState<"resumen"|"produccion"|"costos"|"finanzas"|"proyeccion"|"conciliacion">("resumen");
  const [costCategoryFilter,setCostCategoryFilter]=useState("TODOS");
  const [projectionOpen,setProjectionOpen]=useState(false);
  const [harvestDate,setHarvestDate]=useState("");
  const [harvestKg,setHarvestKg]=useState("");
  const [salePrice,setSalePrice]=useState("");
  const [feedCost,setFeedCost]=useState("0");
  const [bioflocCost,setBioflocCost]=useState("0");
  const [laborCost,setLaborCost]=useState("0");
  const [otherCost,setOtherCost]=useState("0");
  const [projectionNotes,setProjectionNotes]=useState("");
  const [loading,setLoading]=useState(true);
  const [syncing,setSyncing]=useState(false);
  const [savingProjection,setSavingProjection]=useState(false);
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const money=(value:string|number|null|undefined)=>value==null?"—":new Intl.NumberFormat("es-CO",{style:"currency",currency:"COP",maximumFractionDigits:2}).format(Number(value));
  const selectedCycle=cycles.find(c=>c.lot.codigo===selectedCode);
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
      const [cycleRes,statusRes,financeRes,inventoryRes]=await Promise.all([
        fetch(import.meta.env.VITE_API_URL+"/api/v1/integrations/biofloc/cycles",{headers}),
        fetch(import.meta.env.VITE_API_URL+"/api/v1/integrations/biofloc/status",{headers}),
        fetch(import.meta.env.VITE_API_URL+"/api/v1/cycles/financial-summary?year="+year+"&month="+month,{headers}),
        fetch(import.meta.env.VITE_API_URL+"/api/v1/integrations/biofloc/inventory",{headers})
      ]);
      if(!cycleRes.ok||!statusRes.ok||!financeRes.ok||!inventoryRes.ok)throw new Error("No fue posible consultar la integración de Biofloc.");
      const [cycleData,statusData,financeData,inventoryData]=await Promise.all([cycleRes.json(),statusRes.json(),financeRes.json(),inventoryRes.json()]);
      setInventory(inventoryData.items??[]);setInventorySyncAt(inventoryData.last_successful_sync??null);
      const financeMap:Record<string,CycleFinancialView>={};
      for(const item of financeData.cycles as CycleFinancialView[])financeMap[item.cycle_external_id]=item;
      const nextCycles=(cycleData.cycles as BioflocCycle[]).map(item=>({...item,finance:financeMap[item.lot.codigo]}));
      setCycles(nextCycles);setRuns(statusData.runs);setEntities(statusData.entities);setUnassignedCosts(cycleData.unassigned_production_costs??[]);
      if(selectedCode&&!nextCycles.some(c=>c.lot.codigo===selectedCode)){setSelectedCode("");setProjectionOpen(false);}


    }catch(reason){setError(reason instanceof Error?reason.message:"Error de conexión.");}
    finally{setLoading(false);}
  }
  useEffect(()=>{void load();},[token]);
  async function sync(){
    setSyncing(true);setError("");setNotice("");
    try{
      const response=await fetch(import.meta.env.VITE_API_URL+"/api/v1/integrations/biofloc/sync",{method:"POST",headers:{Authorization:"Bearer "+token}});
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible sincronizar Biofloc.");
      setNotice("Sincronización completada: "+data.records_read+" registros leídos y "+data.records_written+" actualizados.");
      await load();
    }catch(reason){setError(reason instanceof Error?reason.message:"Error durante la sincronización.");}
    finally{setSyncing(false);}
  }
  function openProjection(cycle:BioflocCycle){
    setSelectedCode(cycle.lot.codigo);
    const p=cycle.finance?.projected;
    setHarvestDate(p?.projected_harvest_date??cycle.lot.fecha_estimada_cosecha??"");
    setHarvestKg(p?.expected_harvest_kg??"");
    setSalePrice(p?.expected_sale_price_kg??"");
    setFeedCost(p?.remaining_feed_cost??"0");
    setBioflocCost(p?.remaining_biofloc_cost??"0");
    setLaborCost(p?.remaining_labor_cost??"0");
    setOtherCost(p?.remaining_other_cost??"0");
    setProjectionNotes(p?.notes??"");
    setProjectionOpen(true);
    setNotice("");
    setError("");
  }
  async function saveProjection(event:FormEvent<HTMLFormElement>){
    event.preventDefault();if(!selectedCode)return;
    setSavingProjection(true);setError("");
    try{
      const response=await fetch(import.meta.env.VITE_API_URL+"/api/v1/cycles/"+encodeURIComponent(selectedCode)+"/projection",{
        method:"PUT",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},
        body:JSON.stringify({
          projected_harvest_date:harvestDate||null,
          expected_harvest_kg:harvestKg,
          expected_sale_price_kg:salePrice,
          remaining_feed_cost:feedCost,
          remaining_biofloc_cost:bioflocCost,
          remaining_labor_cost:laborCost,
          remaining_other_cost:otherCost,
          notes:projectionNotes||null
        })
      });
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible guardar la proyección.");
      setProjectionOpen(false);setNotice("Proyección financiera guardada para "+selectedCode+".");await load();
    }catch(reason){setError(reason instanceof Error?reason.message:"Error al guardar proyección.");}
    finally{setSavingProjection(false);}
  }
  const latest=runs[0];
  const entityNames:Record<string,string>={lots:"Ciclos",cycle_costs:"Costos por ciclo",inventory_stock:"Inventario (espejo)"};
  const costWarning=(reason?:string|null)=>{const warnings:Record<string,string>={BIOFLOC_SOURCE_REPORTS_INCOMPLETE:"Biofloc todavía marca el cálculo global de costos como incompleto; revisa prorrateos o costos pendientes en el origen.",BIOFLOC_COST_DETAIL_MISSING:"Biofloc todavía no entregó el detalle de costos consumidos.",BIOFLOC_COST_DETAIL_RECONCILIATION_MISMATCH:"El detalle de costos no coincide con el total informado por Biofloc.",BIOFLOC_INVENTORY_RECONCILIATION_PENDING:"Hay consumos de Biofloc que no concilian con las salidas de inventario.",BIOFLOC_FEED_COST_MISSING:"Hay alimento suministrado sin costo de consumo registrado.",BIOFLOC_FINGERLING_COST_MISSING:"Hay alevinos sembrados sin costo registrado.",AQUACONTA_MANUAL_PRODUCTION_COST_REVIEW:"Hay costos productivos manuales que pueden duplicar costos de Biofloc.",AQUACONTA_UNASSIGNED_PRODUCTION_COST_REVIEW:"Hay gastos productivos sin asociar a un ciclo ni distribuir.",BIOFLOC_DIRECT_COST_NOT_RECORDED:"Biofloc todavía no registra costos directos para este ciclo.",BIOFLOC_COST_DETAIL_INVALID_DATE_OR_AMOUNT:"El detalle de costos contiene fechas o importes inválidos."};return warnings[reason??""]??"Faltan costos productivos por conciliar.";};
  const financeCard=(title:string,values:{income:string;production_cost:string;operating_expenses:string;operating_result:string;allocated_shared_expenses?:string;result_after_shared_allocations?:string;result_complete?:boolean;result_unavailable_reason?:string|null;unassigned_production_cost?:string}|null)=>{
    if(!values||[values.income,values.production_cost,values.operating_expenses,values.operating_result,values.allocated_shared_expenses??"0"].every(value=>Number(value)===0))return <article className="cycle-finance-card"><strong>{title}</strong><p>No hay movimientos contables asignados a este ciclo en este periodo.</p>{values?.result_complete===false&&<p className="template-footnote">La rentabilidad sigue pendiente porque Biofloc reporta costos productivos incompletos ({costWarning(values.result_unavailable_reason)}).</p>}</article>;
    return <article className="cycle-finance-card"><strong>{title}</strong><div><span>Ingresos reconocidos</span><b>{money(values.income)}</b></div><div><span>Costos de producción registrados</span><b>{money(values.production_cost)}</b></div><div><span>Gastos operativos registrados</span><b>{money(values.operating_expenses)}</b></div><div><span>Gastos compartidos asignados</span><b>{money(values.allocated_shared_expenses??"0")}</b></div><div className="cycle-result"><span>Resultado después de asignaciones</span><b>{values.result_complete===false?"Pendiente":money(values.result_after_shared_allocations??values.operating_result)}</b></div>{values.result_complete===false&&<p className="template-footnote">No se calcula rentabilidad definitiva. {costWarning(values.result_unavailable_reason)} {Number(values.unassigned_production_cost??0)>0&&`Gastos productivos sin asignar: ${money(values.unassigned_production_cost??"0")}.`}</p>}</article>;
  };
  return <section className="vouchers-page">
    <div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> INTEGRACIÓN OPERATIVA</div><h1>Ciclos productivos</h1><p className="subtitle">Consulta costos productivos de Biofloc y el resultado financiero por ciclo.</p></div><button className="primary-action" onClick={sync} disabled={syncing||loading} title="Traer manualmente los ciclos y costos productivos desde Biofloc ERP">{syncing?"Sincronizando ciclos y costos…":"↻ Sincronizar ciclos y costos"}</button></div>
    {notice&&<div className="success-message">{notice}</div>}{error&&<div className="inline-error">{error}</div>}
    <section className="panel sync-status-panel"><div className="panel-heading"><div><h2>Conexión con Biofloc ERP</h2><p>Integración unidireccional y credenciales de solo lectura</p></div><span className={latest?.status==="SUCCEEDED"?"posted-tag":"nature-tag"}>{latest?.status==="SUCCEEDED"?"Sincronización correcta":latest?.status??"Sin sincronizar"}</span></div>
      <div className="sync-summary"><div><span>Última ejecución</span><strong>{latest?.finished_at?new Date(latest.finished_at).toLocaleString("es-CO"):"—"}</strong></div><div><span>Registros leídos</span><strong>{latest?.records_read??"—"}</strong></div><div><span>Registros actualizados</span><strong>{latest?.records_written??"—"}</strong></div></div>
      <div className="sync-entities">{entities.map(entity=><span key={entity.source_entity}>{entityNames[entity.source_entity]??entity.source_entity}<strong>{entity.records}</strong></span>)}</div>
    </section>
    <section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Inventario de Biofloc · solo lectura</h2><p>Existencias físicas informadas por Biofloc. No se pueden editar desde AquaConta.</p></div><span className="period-label">{inventory.length} PRODUCTOS</span></div>
      <p className="template-footnote">Última sincronización correcta: {inventorySyncAt?new Date(inventorySyncAt).toLocaleString("es-CO"):"Sin sincronización registrada"}. Si el dato está desactualizado, sincroniza los ciclos y costos para actualizar el espejo.</p>
      {inventory.length===0?<div className="table-empty">No hay existencias sincronizadas desde Biofloc.</div>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Código</th><th>Producto</th><th>Unidad</th><th>Existencia</th><th>Stock mínimo</th><th>Estado</th></tr></thead><tbody>{inventory.map(item=><tr key={item.source_id}><td className="account-code">{item.codigo||"—"}</td><td>{item.nombre||"—"}</td><td>{item.unidad_comercial||item.unidad||"—"}</td><td>{Number(item.stock_actual).toLocaleString("es-CO",{maximumFractionDigits:3})}</td><td>{Number(item.stock_minimo).toLocaleString("es-CO",{maximumFractionDigits:3})}</td><td>{Number(item.stock_actual)<Number(item.stock_minimo)?<span className="nature-tag">Bajo mínimo</span>:<span className="posted-tag">Disponible</span>}</td></tr>)}</tbody></table></div>}
    </section>
    <section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Ciclos recibidos</h2><p>Ciclos, costos consumidos, cantidad de registros y estado de integridad recibidos desde Biofloc. Los costos incompletos se identifican sin convertirlos en rentabilidad definitiva.</p></div><span className="period-label">{cycles.length} CICLOS</span></div>
      {loading?<div className="table-empty">Consultando ciclos…</div>:cycles.length===0?<div className="table-empty"><Fish size={24}/><strong>Aún no hay ciclos sincronizados</strong><p>Ejecuta la sincronización para traer los lotes y sus costos.</p></div>:<div className="voucher-table-wrap"><table className="template-table voucher-table cycle-table"><thead><tr><th>Ciclo</th><th>Estanque</th><th>Estado</th><th>Siembra</th><th>Cosecha estimada</th><th>Costo directo</th><th>Detalle de costos</th><th>Integridad</th><th>Finanzas</th></tr></thead><tbody>{cycles.map(item=><tr key={item.source_id}><td className="account-code">{item.lot.codigo}</td><td>{item.lot.estanque_id}</td><td>{item.lot.estado?.nombre??"—"}</td><td>{new Date(item.lot.fecha_siembra+"T12:00:00").toLocaleDateString("es-CO")}</td><td>{item.lot.fecha_estimada_cosecha?new Date(item.lot.fecha_estimada_cosecha+"T12:00:00").toLocaleDateString("es-CO"):"—"}</td><td><div className="cycle-cost-summary"><strong>{money(item.costs?.cost_detail?.costo_directo_lote??item.finance?.biofloc_direct_cost)}</strong><small>Alimento: {money(item.costs?.cost_detail?.alimento)}</small><small>Alevinos: {money(item.costs?.cost_detail?.alevinos)}</small><small>Insumos Biofloc: {money(item.costs?.cost_detail?.biofloc_insumos)}</small>{Number(item.costs?.cost_detail?.otros_costos_directos??0)>0&&<small>Otros: {money(item.costs?.cost_detail?.otros_costos_directos)}</small>}</div></td><td>{item.costs?.cost_detail?.detalle?.length??0} registros</td><td>{item.costs?.finanzas?.costos_completos===true?<span className="posted-tag">Completo</span>:<span className="nature-tag" title={item.costs?.finanzas?.costos_completos_motivo??"Requiere revisión"}>Incompleto</span>}</td><td><button className="secondary-action" onClick={()=>setSelectedCode(item.lot.codigo)}>Ver detalle</button><button className="secondary-action" onClick={()=>openProjection(item)}>Proyectar</button></td></tr>)}</tbody></table></div>}
    </section>
    {unassignedCosts.length>0&&<section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Costos productivos pendientes de asignar</h2><p>Gastos registrados en AquaConta que todavía no están vinculados a un ciclo ni distribuidos.</p></div><span className="nature-tag">{unassignedCosts.length} PENDIENTES</span></div><div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Fecha</th><th>Concepto</th><th>Categoría</th><th>Tercero</th><th>Valor</th></tr></thead><tbody>{unassignedCosts.map(item=><tr key={item.id}><td>{new Date(item.transaction_date+"T12:00:00").toLocaleDateString("es-CO")}</td><td>{item.description}</td><td>{item.category_name}</td><td>{item.third_party_name??"—"}</td><td>{money(item.amount)}</td></tr>)}</tbody></table></div><p className="template-footnote">Estos valores no se asignan automáticamente para evitar atribuirlos al ciclo equivocado o duplicar costos de Biofloc. Revísalos en Movimientos y asígnalos al ciclo correspondiente o a gastos compartidos.</p></section>}
    {selectedCycle&&<section className="panel cycle-detail-panel"><div className="panel-heading cycle-finance-heading"><div><h2>Finanzas del ciclo {selectedCycle.lot.codigo}</h2><p>Compara el comportamiento financiero del ciclo y revisa cuánto está reconocido, pagado y pendiente.</p></div></div>
      <nav className="cycle-tabs" aria-label="Secciones del ciclo">{tabButton("resumen","Resumen")}{tabButton("produccion","Producción")}{tabButton("costos","Costos Biofloc")}{tabButton("finanzas","Finanzas")}{tabButton("conciliacion","Conciliación")}</nav>
      {cycleTab==="resumen"&&<section className="cycle-overview-grid"><article className="cycle-kpi"><span>Costo directo Biofloc</span><strong>{money(selectedCostDetail?.costo_directo_lote??selectedCycle.finance?.biofloc_direct_cost)}</strong><small>Valor informado por el origen</small></article><article className="cycle-kpi"><span>Peces sembrados</span><strong>{Number(selectedCycle.lot.cantidad_sembrada??0).toLocaleString("es-CO")}</strong><small>Siembra registrada</small></article><article className="cycle-kpi"><span>Costo por pez sembrado</span><strong>{costPerFish==null?"—":money(costPerFish)}</strong><small>Indicador descriptivo, no costo final</small></article><article className="cycle-kpi"><span>Registros de costo</span><strong>{selectedCostDetail?.detalle?.length??0}</strong><small>Detalle recibido de Biofloc</small></article></section>}
      {cycleTab==="produccion"&&<section className="cycle-overview-grid"><article className="cycle-kpi"><span>Estanque</span><strong>{selectedCycle.lot.estanque_id}</strong></article><article className="cycle-kpi"><span>Especie</span><strong>{selectedCycle.lot.especie?.nombre_comun??"—"}</strong></article><article className="cycle-kpi"><span>Fecha de siembra</span><strong>{new Date(selectedCycle.lot.fecha_siembra+"T12:00:00").toLocaleDateString("es-CO")}</strong></article><article className="cycle-kpi"><span>Cosecha estimada</span><strong>{selectedCycle.lot.fecha_estimada_cosecha?new Date(selectedCycle.lot.fecha_estimada_cosecha+"T12:00:00").toLocaleDateString("es-CO"):"—"}</strong></article><article className="cycle-kpi"><span>Peces sembrados</span><strong>{Number(selectedCycle.lot.cantidad_sembrada??0).toLocaleString("es-CO")}</strong></article><article className="cycle-kpi"><span>Alimento suministrado</span><strong>{Number(selectedCostDetail?.kg_alimento_suministrado??0).toLocaleString("es-CO")} kg</strong></article></section>}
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
      {cycleTab==="resumen"&&<p className="template-footnote">Costo directo consumido informado por Biofloc: {money(selectedCycle.finance?.biofloc_direct_cost)}. AquaConta lo incorpora automáticamente al costo del ciclo cuando el detalle concilia y no hay costos manuales duplicados ni gastos productivos sin asignar. El inventario y sus movimientos siguen siendo administrados exclusivamente en Biofloc.</p>}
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
        {(cycleTab==="resumen"||cycleTab==="conciliacion")&&<div className="cycle-cost-integrity"><div><strong>Integridad de costos</strong><span className={selectedCycle.costs?.finanzas?.costos_completos===true?"posted-tag":"nature-tag"}>{selectedCycle.costs?.finanzas?.costos_completos===true?"Completo":"Incompletos"}</span></div><p>Biofloc informa <code>{selectedCycle.costs?.finanzas?.costos_completos_motivo??"Estado de integridad no informado"}</code>. Aunque el detalle suma {money(selectedCostDetail?.costo_directo_lote)} y los costos de estanque sin asignar aparecen en {money(selectedCostDetail?.costos_estanque_no_asignados)}, el origen no autoriza a declarar completa la rentabilidad.</p></div>}
        {(cycleTab==="resumen"||cycleTab==="conciliacion")&&<p className="cycle-cost-inventory-note">También se reciben {inventory.length} referencias de inventario: {inventory.map(item=>item.nombre).filter(Boolean).join(", ")}. Ese inventario seguirá siendo exclusivamente de consulta en AquaConta.</p>}
        {(cycleTab==="costos"||cycleTab==="resumen")&&<details className="cycle-cost-raw-details"><summary>Ver los {selectedCostDetail?.detalle?.length??0} registros individuales y conciliación</summary>
          <div className="cycle-cost-metrics"><div><span>Alimento suministrado</span><strong>{Number(selectedCostDetail?.kg_alimento_suministrado??0).toLocaleString("es-CO")} kg</strong></div><div><span>Peces sembrados</span><strong>{selectedCostDetail?.peces_sembrados??"—"}</strong></div><div><span>Costos de estanque sin asignar</span><strong>{money(selectedCostDetail?.costos_estanque_no_asignados)}</strong></div></div>
          <div className="cycle-cost-filter"><label>Filtrar categoría <select value={costCategoryFilter} onChange={e=>setCostCategoryFilter(e.target.value)}><option value="TODOS">Todas las categorías</option>{costCategories.map(category=><option key={category} value={category}>{category}</option>)}</select></label></div>{costRows.length>0&&<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Fecha</th><th>Categoría</th><th>Concepto</th><th>Cantidad</th><th>Valor</th></tr></thead><tbody>{costRows.map((item,index)=><tr key={item.referencia_tipo+"-"+item.referencia_id+"-"+index}><td>{item.fecha.slice(0,10)}</td><td>{item.categoria}</td><td>{item.concepto}</td><td>{item.cantidad??"—"} {item.unidad??""}</td><td>{money(item.costo_total)}</td></tr>)}</tbody></table></div>}
          {(selectedCostDetail?.conciliacion_biofloc?.length??0)>0&&<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Producto</th><th>Consumido</th><th>Salida inventario</th><th>Diferencia</th><th>Estado</th></tr></thead><tbody>{selectedCostDetail?.conciliacion_biofloc?.map(item=><tr key={item.producto}><td>{item.producto}</td><td>{item.cantidad_consumida}</td><td>{item.cantidad_salida}</td><td>{item.diferencia}</td><td>{item.conciliado?"Conciliado":"Revisar"}</td></tr>)}</tbody></table></div>}
        </details>}
        {cycleTab==="costos"&&monthlyCostTrend.length>0&&<section className="cycle-monthly-trend"><h3>Evolución mensual de costos detallados</h3>{monthlyCostTrend.map(([month,value])=><div className="cycle-month-row" key={month}><span>{month}</span><div><i style={{width:`${Math.max(2,value/Math.max(...monthlyCostTrend.map(([,v])=>v))*100)}%`}}/></div><strong>{money(value)}</strong></div>)}</section>}
      </section>}
      {cycleTab==="proyeccion"&&<section className="cycle-finance-grid"><article className="cycle-finance-card projection-card"><strong>Proyección financiera hasta cosecha</strong>{selectedCycle.finance?.projected?<><div><span>Biomasa esperada</span><b>{Number(selectedCycle.finance.projected.expected_harvest_kg).toLocaleString("es-CO")} kg</b></div><div><span>Precio esperado por kg</span><b>{money(selectedCycle.finance.projected.expected_sale_price_kg)}</b></div><div><span>Ingresos estimados</span><b>{money(selectedCycle.finance.projected.expected_revenue)}</b></div><div><span>Ingresos futuros</span><b>{money(selectedCycle.finance.projected.future_revenue)}</b></div><div><span>Costos restantes</span><b>{money(selectedCycle.finance.projected.remaining_costs)}</b></div><div className="cycle-result"><span>Resultado proyectado</span><b>{selectedCycle.finance.projected.result_complete===false?"Pendiente":money(selectedCycle.finance.projected.projected_operating_result)}</b></div><p className="template-footnote">Cosecha estimada: {selectedCycle.finance.projected.projected_harvest_date??"Sin fecha"}. {selectedCycle.finance.projected.result_complete===false?"La rentabilidad permanece pendiente hasta completar los costos productivos.":""}</p></>:<p>No hay una proyección configurada para este ciclo.</p>}<button className="secondary-action" onClick={()=>openProjection(selectedCycle)}>Configurar o editar proyección</button></article></section>}
      {!selectedCycle.costs?.cost_detail&&<p className="template-footnote">El detalle de costos de Biofloc todavía no está sincronizado. Pulsa «Sincronizar ciclos y costos» para actualizarlo manualmente.</p>}
    </section>}
    {projectionOpen&&selectedCycle&&<section className="panel voucher-form-panel"><div className="panel-heading"><div><h2>Proyección financiera · {selectedCode}</h2><p>Supuestos restantes hasta la cosecha. No modifican la contabilidad real.</p></div><button className="secondary-action" onClick={()=>setProjectionOpen(false)}>Cerrar</button></div>
      <form className="voucher-form" onSubmit={saveProjection}><div className="voucher-meta document-meta">
        <label>Fecha estimada de cosecha<input type="date" value={harvestDate} onChange={e=>setHarvestDate(e.target.value)}/></label>
        <label>Biomasa esperada (kg)<input type="number" min="0.001" step="0.001" value={harvestKg} onChange={e=>setHarvestKg(e.target.value)} required/></label>
        <label>Precio esperado por kg<input type="number" min="0" step="0.01" value={salePrice} onChange={e=>setSalePrice(e.target.value)} required/></label>
        <label>Alimento restante (COP)<input type="number" min="0" step="0.01" value={feedCost} onChange={e=>setFeedCost(e.target.value)}/></label>
        <label>Insumos Biofloc restantes (COP)<input type="number" min="0" step="0.01" value={bioflocCost} onChange={e=>setBioflocCost(e.target.value)}/></label>
        <label>Mano de obra restante (COP)<input type="number" min="0" step="0.01" value={laborCost} onChange={e=>setLaborCost(e.target.value)}/></label>
        <label>Otros costos restantes (COP)<input type="number" min="0" step="0.01" value={otherCost} onChange={e=>setOtherCost(e.target.value)}/></label>
        <label className="document-description">Notas de la proyección<input value={projectionNotes} onChange={e=>setProjectionNotes(e.target.value)} placeholder="Supuestos o aclaraciones"/></label>
      </div><div className="voucher-form-actions"><button className="primary-action" disabled={savingProjection||!harvestKg||!salePrice}>{savingProjection?"Guardando…":"Guardar proyección"}</button></div></form>
    </section>}
    <p className="template-footnote">Las cifras acumuladas y mensuales se calculan con ingresos y gastos registrados en AquaConta. Las proyecciones son supuestos editables y permanecen separadas de los valores reales.</p>
  </section>;
}



type BioflocExpenseRow = {
  source_external_id:string;
  payload:{fecha:string;descripcion:string;valor:string;proveedor?:string|null;lote_id?:number|null;estanque_id?:number|string|null;origen?:string;categoria?:string};
  allocation_status:string|null;allocation_method:string|null;allocated_total:string|null;
  allocations:{cycle_external_id:string;amount:string;percentage:string}[];
};
type AllocationDraft={cycle_external_id:string;amount:string};
function SharedExpensesPage({token,onRegister}:{token:string;onRegister:()=>void}){
  const [expenses,setExpenses]=useState<BioflocExpenseRow[]>([]);
  const [cycles,setCycles]=useState<{code:string;tank:number|null}[]>([]);
  const [loading,setLoading]=useState(true);const [allocating,setAllocating]=useState("");
  const [editingId,setEditingId]=useState("");const [manualRows,setManualRows]=useState<AllocationDraft[]>([]);
  const [error,setError]=useState("");const [notice,setNotice]=useState("");
  const money=(value:string|number|undefined)=>new Intl.NumberFormat("es-CO",{style:"currency",currency:"COP",maximumFractionDigits:2}).format(Number(value||0));
  async function load(){
    setLoading(true);setError("");setExpenses([]);setCycles([]);
    try{
      const headers={Authorization:"Bearer "+token};
      const [expenseResponse,cycleResponse]=await Promise.all([
        fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/shared-expenses",{headers}),
        fetch(import.meta.env.VITE_API_URL+"/api/v1/integrations/biofloc/cycles",{headers})
      ]);
      if(!expenseResponse.ok||!cycleResponse.ok)throw new Error("No fue posible cargar los gastos compartidos.");
      const [expenseData,cycleData]=await Promise.all([expenseResponse.json(),cycleResponse.json()]);
      setExpenses(expenseData.expenses);
      setCycles(cycleData.cycles.map((c:BioflocCycle)=>({code:c.lot.codigo,tank:c.lot.estanque_id})));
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
    <section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Gastos disponibles para distribuir</h2><p>Solo gastos registrados en AquaConta y marcados expresamente como compartidos. Distribuir no registra un pago.</p></div><span className="period-label">{expenses.length} REGISTROS</span></div>
      {loading?<div className="table-empty">Cargando gastos…</div>:expenses.length===0?<div className="table-empty"><strong>No hay gastos compartidos</strong><p>Cuando registres un gasto y marques «Es un gasto compartido», aparecerá aquí. Los gastos normales y los costos directos no se incluyen.</p></div>:<div className="shared-expense-list">{expenses.map(expense=><article className="shared-expense-row" key={expense.source_external_id}>
        <div className="shared-expense-main"><div><strong>{expense.payload.descripcion}</strong><span>{new Date(expense.payload.fecha+"T12:00:00").toLocaleDateString("es-CO")} · {"AquaConta · "+(expense.payload.categoria||"Gasto general")} · {expense.payload.proveedor||"Sin proveedor"} · {expense.payload.estanque_id?"Estanque "+expense.payload.estanque_id:expense.payload.lote_id?"Costo directo de lote":"Gasto general"}</span></div><b>{money(expense.payload.valor)}</b></div>
        {expense.payload.lote_id?<div className="expense-allocation-note">Costo asociado directamente al lote; no requiere distribución.</div>:expense.allocation_status==="POSTED"?<div className="expense-allocation-detail"><span className="posted-tag">{expense.allocation_method==="MANUAL"?"Distribución manual":"Distribuido por partes iguales"}</span><span>Total asignado {money(expense.allocated_total??"0")}</span><div>{expense.allocations.map(a=><span key={a.cycle_external_id}>{a.cycle_external_id}: <b>{money(a.amount)}</b> ({Number(a.percentage).toFixed(2)}%)</span>)}</div><button className="secondary-action" onClick={()=>startManual(expense)}>Ajustar distribución</button></div>:<div className="expense-allocation-actions"><span>Sin distribuir</span><div><button className="secondary-action" onClick={()=>allocate(expense.source_external_id)} disabled={allocating===expense.source_external_id}>{allocating===expense.source_external_id?"Distribuyendo…":"Distribuir por partes iguales"}</button><button className="secondary-action" onClick={()=>startManual(expense)}>Distribución manual</button></div></div>}
        {editingId===expense.source_external_id&&<form className="manual-allocation-form" onSubmit={event=>saveManual(event,expense)}><div className="manual-allocation-heading"><strong>Distribución manual</strong><span>La suma debe ser {money(expense.payload.valor)}</span></div>{manualRows.map((row,index)=><div className="manual-allocation-row" key={index}><label>Ciclo<select value={row.cycle_external_id} onChange={e=>setManualRows(current=>current.map((item,i)=>i===index?{...item,cycle_external_id:e.target.value}:item))} required><option value="">Seleccionar ciclo</option>{cycles.filter(c=>expense.payload.estanque_id==null||String(c.tank)===String(expense.payload.estanque_id)).map(c=><option key={c.code} value={c.code}>{c.code} · Estanque {c.tank??"—"}</option>)}</select></label><label>Valor asignado<input type="number" min="0.01" step="0.01" value={row.amount} onChange={e=>setManualRows(current=>current.map((item,i)=>i===index?{...item,amount:e.target.value}:item))} required/></label>{manualRows.length>1&&<button type="button" className="remove-line" onClick={()=>setManualRows(current=>current.filter((_,i)=>i!==index))}>×</button>}</div>)}<div className="manual-allocation-footer"><button type="button" className="secondary-action" onClick={()=>setManualRows(current=>[...current,{cycle_external_id:"",amount:""}])}>+ Agregar ciclo</button><span className={Math.round(manualTotal*100)===Math.round(Number(expense.payload.valor)*100)?"balanced":"unbalanced"}>Distribuido: {money(manualTotal)}</span><button className="primary-action" disabled={allocating===expense.source_external_id||Math.round(manualTotal*100)!==Math.round(Number(expense.payload.valor)*100)||manualRows.some(row=>!row.cycle_external_id||Number(row.amount)<=0)}>{allocating===expense.source_external_id?"Guardando…":"Guardar distribución"}</button><button type="button" className="secondary-action" onClick={()=>setEditingId("")}>Cancelar</button></div></form>}
      </article>)}</div>}
    </section>
  </section>;
}


type BudgetRow={id:string;name:string;year:number;status:string;line_count:number;annual_budget:string};
type BudgetDraftLine={account_id:string;month:string;amount:string;cycle_external_id:string};

type BudgetPerformanceLine={id:string;month:number;account_code:string;account_name:string;nature:string;cycle_external_id:string|null;budget_amount:string;actual_amount:string;variance:string};
export function BudgetsPage({token}:{token:string}){
  const [budgets,setBudgets]=useState<BudgetRow[]>([]);const [accounts,setAccounts]=useState<LedgerAccount[]>([]);
  const [showForm,setShowForm]=useState(false);const [name,setName]=useState("Presupuesto anual");const [year,setYear]=useState(String(new Date().getFullYear()));
  const [lines,setLines]=useState<BudgetDraftLine[]>([{account_id:"",month:"1",amount:"",cycle_external_id:""}]);
  const [selectedBudget,setSelectedBudget]=useState("");const [performance,setPerformance]=useState<BudgetPerformanceLine[]>([]);const [performanceName,setPerformanceName]=useState("");
  const [loading,setLoading]=useState(true);const [saving,setSaving]=useState(false);const [error,setError]=useState("");const [notice,setNotice]=useState("");
  const money=(value:string|number|undefined)=>new Intl.NumberFormat("es-CO",{style:"currency",currency:"COP",maximumFractionDigits:2}).format(Number(value||0));
  const monthNames=["Enero","Febrero","Marzo","Abril","Mayo","Junio","Julio","Agosto","Septiembre","Octubre","Noviembre","Diciembre"];
  async function load(){
    try{
      const headers={Authorization:"Bearer "+token};
      const [b,a]=await Promise.all([
        fetch(import.meta.env.VITE_API_URL+"/api/v1/budgets",{headers}),
        fetch(import.meta.env.VITE_API_URL+"/api/v1/accounts",{headers})
      ]);
      if(!b.ok||!a.ok)throw new Error("No fue posible cargar presupuestos.");
      const [bd,ad]=await Promise.all([b.json(),a.json()]);
      setBudgets(bd.budgets);setAccounts(ad.accounts.filter((x:LedgerAccount)=>x.allow_posting));
    }catch(reason){setError(reason instanceof Error?reason.message:"Error de conexión.");}
    finally{setLoading(false);}
  }
  useEffect(()=>{void load();},[token]);
  function updateLine(index:number,field:keyof BudgetDraftLine,value:string){setLines(current=>current.map((line,i)=>i===index?{...line,[field]:value}:line));}
  async function save(event:FormEvent<HTMLFormElement>){
    event.preventDefault();setSaving(true);setError("");setNotice("");
    try{
      const response=await fetch(import.meta.env.VITE_API_URL+"/api/v1/budgets",{
        method:"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},
        body:JSON.stringify({name,year:Number(year),lines:lines.map(line=>({...line,month:Number(line.month),cycle_external_id:line.cycle_external_id||null}))})
      });
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible guardar el presupuesto.");
      setNotice("Presupuesto creado como borrador. Actívalo cuando termines de revisarlo.");
      setShowForm(false);setLines([{account_id:"",month:"1",amount:"",cycle_external_id:""}]);await load();
    }catch(reason){setError(reason instanceof Error?reason.message:"Error al guardar presupuesto.");}
    finally{setSaving(false);}
  }
  async function activate(id:string){
    setError("");setNotice("");
    try{
      const response=await fetch(import.meta.env.VITE_API_URL+"/api/v1/budgets/"+id+"/activate",{method:"POST",headers:{Authorization:"Bearer "+token}});
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible activar el presupuesto.");
      setNotice("Presupuesto activado.");await load();
    }catch(reason){setError(reason instanceof Error?reason.message:"Error al activar.");}
  }
  async function openPerformance(budget:BudgetRow){
    setError("");setSelectedBudget(budget.id);setPerformanceName(budget.name);
    try{
      const response=await fetch(import.meta.env.VITE_API_URL+"/api/v1/budgets/"+budget.id+"/performance",{headers:{Authorization:"Bearer "+token}});
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible calcular la ejecución.");
      setPerformance(data.lines);
    }catch(reason){setError(reason instanceof Error?reason.message:"Error al calcular ejecución.");}
  }
  return <section className="vouchers-page">
    <div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> PLANIFICACIÓN</div><h1>Presupuestos</h1><p className="subtitle">Planea ingresos, costos y gastos por mes y, cuando corresponda, por ciclo.</p></div><button className="primary-action" onClick={()=>setShowForm(!showForm)}>{showForm?"Cancelar":"+ Nuevo presupuesto"}</button></div>
    {notice&&<div className="success-message">{notice}</div>}{error&&<div className="inline-error">{error}</div>}
    {showForm&&<section className="panel voucher-form-panel"><div className="panel-heading"><div><h2>Crear presupuesto</h2><p>El borrador no afecta la contabilidad real.</p></div></div>
      <form className="voucher-form" onSubmit={save}><div className="voucher-meta"><label>Nombre<input value={name} onChange={e=>setName(e.target.value)} required minLength={2}/></label><label>Año<input type="number" min="2000" max="2200" value={year} onChange={e=>setYear(e.target.value)} required/></label></div>
        <div className="voucher-lines-heading"><strong>Asignaciones mensuales</strong><span>Valores presupuestados en COP</span></div>
        <div className="budget-lines">{lines.map((line,index)=><div className="budget-line" key={index}>
          <label>Cuenta<select value={line.account_id} onChange={e=>updateLine(index,"account_id",e.target.value)} required><option value="">Seleccionar cuenta</option>{accounts.map(a=><option key={a.id} value={a.id}>{a.code} · {a.name}</option>)}</select></label>
          <label>Mes<select value={line.month} onChange={e=>updateLine(index,"month",e.target.value)}>{monthNames.map((m,i)=><option key={m} value={i+1}>{m}</option>)}</select></label>
          <label>Valor<input type="number" min="0" step="0.01" value={line.amount} onChange={e=>updateLine(index,"amount",e.target.value)} required/></label>
          <label>Ciclo (opcional)<input value={line.cycle_external_id} onChange={e=>updateLine(index,"cycle_external_id",e.target.value)} placeholder="LT-0001"/></label>
          {lines.length>1&&<button type="button" className="remove-line" onClick={()=>setLines(current=>current.filter((_,i)=>i!==index))}>×</button>}
        </div>)}</div>
        <div className="voucher-form-actions"><button type="button" className="secondary-action" onClick={()=>setLines(current=>[...current,{account_id:"",month:"1",amount:"",cycle_external_id:""}])}>+ Agregar mes/cuenta</button><button className="primary-action" disabled={saving||lines.some(line=>!line.account_id||!line.amount)}>{saving?"Guardando…":"Guardar borrador"}</button></div>
      </form>
    </section>}
    <section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Presupuestos registrados</h2><p>Planificación anual y mensual</p></div><span className="period-label">{budgets.length} REGISTROS</span></div>
      {loading?<div className="table-empty">Cargando presupuestos…</div>:budgets.length===0?<div className="table-empty"><strong>No hay presupuestos creados</strong><p>Registra tu primer presupuesto para comenzar a comparar lo planeado con lo ejecutado.</p></div>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Nombre</th><th>Año</th><th>Líneas</th><th>Valor presupuestado</th><th>Estado</th><th>Acción</th></tr></thead><tbody>{budgets.map(b=><tr key={b.id}><td>{b.name}</td><td>{b.year}</td><td>{b.line_count}</td><td>{money(b.annual_budget)}</td><td><span className={b.status==="ACTIVE"?"posted-tag":"nature-tag"}>{b.status==="ACTIVE"?"Activo":b.status==="DRAFT"?"Borrador":"Cerrado"}</span></td><td><button className="secondary-action" onClick={()=>openPerformance(b)}>Ejecución</button> {b.status==="DRAFT"&&<button className="secondary-action" onClick={()=>activate(b.id)}>Activar</button>}</td></tr>)}</tbody></table></div>}
    </section>
    {selectedBudget&&<section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Ejecución · {performanceName}</h2><p>Presupuesto frente a valores contabilizados</p></div><button className="secondary-action" onClick={()=>setSelectedBudget("")}>Cerrar</button></div>
      {performance.length===0?<div className="table-empty">No hay líneas presupuestadas.</div>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Mes</th><th>Cuenta</th><th>Ciclo</th><th>Presupuesto</th><th>Real contabilizado</th><th>Variación</th></tr></thead><tbody>{performance.map(line=><tr key={line.id}><td>{monthNames[line.month-1]}</td><td>{line.account_code} · {line.account_name}</td><td>{line.cycle_external_id??"General"}</td><td>{money(line.budget_amount)}</td><td>{money(line.actual_amount)}</td><td className={Number(line.variance)<0?"unbalanced":"balanced"}>{money(line.variance)}</td></tr>)}</tbody></table></div>}
    </section>}
  </section>;
}


type LoanRow={id:string;lender_name:string;description:string;principal_amount:string;annual_interest_rate:string;start_date:string;maturity_date:string;status:string;third_party_name:string|null;installment_count:number;outstanding_balance:string;next_due_date:string|null};
type LoanInstallment={id:string;installment_number:number;due_date:string;principal_amount:string;interest_amount:string;paid_amount:string;status:string;remaining_amount:string};
type LoanDetail={id:string;lender_name:string;description:string;principal_amount:string;annual_interest_rate:string;start_date:string;maturity_date:string;status:string;third_party_id:string|null};
export function LoansPage({token}:{token:string}){
  const [loans,setLoans]=useState<LoanRow[]>([]);const [cash,setCash]=useState<CashAccountRow[]>([]);const [parties,setParties]=useState<ThirdPartyRow[]>([]);
  const [showForm,setShowForm]=useState(false);const [lender,setLender]=useState("");const [description,setDescription]=useState("");const [principal,setPrincipal]=useState("");const [rate,setRate]=useState("0");const [startDate,setStartDate]=useState(new Date().toLocaleDateString("en-CA",{timeZone:"America/Bogota"}));const [term,setTerm]=useState("12");const [cashId,setCashId]=useState("");const [partyId,setPartyId]=useState("");
  const [selectedId,setSelectedId]=useState("");const [detail,setDetail]=useState<LoanDetail|null>(null);const [installments,setInstallments]=useState<LoanInstallment[]>([]);
  const [paying,setPaying]=useState<number|null>(null);const [paymentAmount,setPaymentAmount]=useState("");const [paymentCash,setPaymentCash]=useState("");const [paymentDate,setPaymentDate]=useState(new Date().toLocaleDateString("en-CA",{timeZone:"America/Bogota"}));const [paymentReference,setPaymentReference]=useState("");
  const [loading,setLoading]=useState(true);const [saving,setSaving]=useState(false);const [error,setError]=useState("");const [notice,setNotice]=useState("");
  const money=(value:string|number|undefined)=>new Intl.NumberFormat("es-CO",{style:"currency",currency:"COP",maximumFractionDigits:2}).format(Number(value||0));
  async function load(){
    try{
      const headers={Authorization:"Bearer "+token};
      const [l,c,p]=await Promise.all([
        fetch(import.meta.env.VITE_API_URL+"/api/v1/loans",{headers}),
        fetch(import.meta.env.VITE_API_URL+"/api/v1/cash-accounts",{headers}),
        fetch(import.meta.env.VITE_API_URL+"/api/v1/third-parties",{headers})
      ]);
      if(!l.ok||!c.ok||!p.ok)throw new Error("No fue posible cargar préstamos.");
      const [ld,cd,pd]=await Promise.all([l.json(),c.json(),p.json()]);
      setLoans(ld.loans);setCash(cd.cash_accounts);setParties(pd.third_parties);
    }catch(reason){setError(reason instanceof Error?reason.message:"Error de conexión.");}
    finally{setLoading(false);}
  }
  useEffect(()=>{void load();},[token]);
  async function openLoan(id:string){
    setSelectedId(id);setPaying(null);setError("");
    try{
      const response=await fetch(import.meta.env.VITE_API_URL+"/api/v1/loans/"+id,{headers:{Authorization:"Bearer "+token}});
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible abrir el préstamo.");
      setDetail(data.loan);setInstallments(data.installments);
    }catch(reason){setError(reason instanceof Error?reason.message:"Error al consultar.");}
  }
  async function createLoan(event:FormEvent<HTMLFormElement>){
    event.preventDefault();setSaving(true);setError("");setNotice("");
    try{
      const response=await fetch(import.meta.env.VITE_API_URL+"/api/v1/loans",{
        method:"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},
        body:JSON.stringify({lender_name:lender,description,principal_amount:principal,annual_interest_rate:rate,start_date:startDate,term_months:Number(term),cash_account_id:cashId,third_party_id:partyId||null})
      });
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible crear el préstamo.");
      setNotice("Préstamo creado con "+data.term_months+" cuotas y comprobante No. "+data.voucher_number+".");
      setShowForm(false);setLender("");setDescription("");setPrincipal("");await load();await openLoan(data.id);
    }catch(reason){setError(reason instanceof Error?reason.message:"Error al guardar préstamo.");}
    finally{setSaving(false);}
  }
  async function payInstallment(event:FormEvent<HTMLFormElement>,installment:LoanInstallment){
    event.preventDefault();if(!selectedId)return;setSaving(true);setError("");setNotice("");
    try{
      const response=await fetch(import.meta.env.VITE_API_URL+"/api/v1/loans/"+selectedId+"/installments/"+installment.installment_number+"/pay",{
        method:"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},
        body:JSON.stringify({cash_account_id:paymentCash,payment_date:paymentDate,amount:paymentAmount,reference:paymentReference||null,description:"Pago cuota "+installment.installment_number})
      });
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible registrar el pago.");
      setNotice("Pago registrado. Capital: "+money(data.principal_paid)+" · Intereses: "+money(data.interest_paid)+".");
      setPaying(null);setPaymentAmount("");setPaymentReference("");await load();await openLoan(selectedId);
    }catch(reason){setError(reason instanceof Error?reason.message:"Error al pagar cuota.");}
    finally{setSaving(false);}
  }
  return <section className="vouchers-page">
    <div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> OBLIGACIONES FINANCIERAS</div><h1>Préstamos</h1><p className="subtitle">Controla saldos, intereses, vencimientos y pagos de tus obligaciones.</p></div><button className="primary-action" onClick={()=>setShowForm(!showForm)}>{showForm?"Cancelar":"+ Registrar préstamo"}</button></div>
    {notice&&<div className="success-message">{notice}</div>}{error&&<div className="inline-error">{error}</div>}
    {showForm&&<section className="panel voucher-form-panel"><div className="panel-heading"><div><h2>Nuevo préstamo</h2><p>El desembolso genera un comprobante y un cronograma de capital e intereses.</p></div></div>
      <form className="voucher-form" onSubmit={createLoan}><div className="voucher-meta document-meta">
        <label>Entidad prestamista<input value={lender} onChange={e=>setLender(e.target.value)} required minLength={2}/></label>
        <label>Tercero registrado<select value={partyId} onChange={e=>setPartyId(e.target.value)}><option value="">Sin vincular</option>{parties.map(p=><option key={p.id} value={p.id}>{p.legal_name}</option>)}</select></label>
        <label>Capital recibido (COP)<input type="number" min="0.01" step="0.01" value={principal} onChange={e=>setPrincipal(e.target.value)} required/></label>
        <label>Tasa anual pactada (%)<input type="number" min="0" max="100" step="0.00001" value={rate} onChange={e=>setRate(e.target.value)} required/></label>
        <label>Fecha de desembolso<input type="date" value={startDate} onChange={e=>setStartDate(e.target.value)} required/></label>
        <label>Plazo (meses)<input type="number" min="1" max="360" value={term} onChange={e=>setTerm(e.target.value)} required/></label>
        <label>Cuenta donde ingresó<select value={cashId} onChange={e=>setCashId(e.target.value)} required><option value="">Seleccionar caja o banco</option>{cash.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
        <label className="document-description">Concepto<input value={description} onChange={e=>setDescription(e.target.value)} minLength={3} required placeholder="Destino o condiciones del préstamo"/></label>
      </div><div className="voucher-form-actions"><button className="primary-action" disabled={saving||!cashId}>{saving?"Guardando…":"Crear préstamo y cronograma"}</button></div></form>
    </section>}
    <section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Obligaciones registradas</h2><p>Capital pendiente más intereses programados</p></div><span className="period-label">{loans.length} PRÉSTAMOS</span></div>
      {loading?<div className="table-empty">Cargando préstamos…</div>:loans.length===0?<div className="table-empty"><strong>No hay préstamos registrados</strong><p>Cuando registres un desembolso aparecerá aquí su cronograma.</p></div>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Prestamista</th><th>Capital</th><th>Tasa anual</th><th>Vencimiento</th><th>Próxima cuota</th><th>Saldo total</th><th>Estado</th><th>Detalle</th></tr></thead><tbody>{loans.map(l=><tr key={l.id}><td>{l.lender_name}</td><td>{money(l.principal_amount)}</td><td>{Number(l.annual_interest_rate).toFixed(3)}%</td><td>{new Date(l.maturity_date+"T12:00:00").toLocaleDateString("es-CO")}</td><td>{l.next_due_date?new Date(l.next_due_date+"T12:00:00").toLocaleDateString("es-CO"):"—"}</td><td>{money(l.outstanding_balance)}</td><td><span className={l.status==="PAID"?"posted-tag":"nature-tag"}>{l.status==="PAID"?"Pagado":"Activo"}</span></td><td><button className="secondary-action" onClick={()=>openLoan(l.id)}>Ver cuotas</button></td></tr>)}</tbody></table></div>}
    </section>
    {detail&&<section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Cronograma · {detail.lender_name}</h2><p>{detail.description} · {Number(detail.annual_interest_rate).toFixed(3)}% anual</p></div><button className="secondary-action" onClick={()=>{setDetail(null);setSelectedId("");}}>Cerrar</button></div>
      <div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Cuota</th><th>Vencimiento</th><th>Capital</th><th>Intereses</th><th>Pagado</th><th>Pendiente</th><th>Estado</th><th>Acción</th></tr></thead><tbody>{installments.map(item=><tr key={item.id}><td>{item.installment_number}</td><td>{new Date(item.due_date+"T12:00:00").toLocaleDateString("es-CO")}</td><td>{money(item.principal_amount)}</td><td>{money(item.interest_amount)}</td><td>{money(item.paid_amount)}</td><td>{money(item.remaining_amount)}</td><td>{item.status}</td><td>{item.status!=="PAID"&&<button className="secondary-action" onClick={()=>{setPaying(item.installment_number);setPaymentAmount(item.remaining_amount);setPaymentCash(cash[0]?.id??"");}}>Pagar</button>}</td></tr>)}</tbody></table></div>
      {paying!==null&&<form className="manual-allocation-form loan-payment-form" onSubmit={event=>payInstallment(event,installments.find(i=>i.installment_number===paying)!)}><div className="manual-allocation-heading"><strong>Registrar pago de cuota {paying}</strong><span>Se aplica primero a intereses y luego a capital.</span></div><div className="voucher-meta"><label>Cuenta de salida<select value={paymentCash} onChange={e=>setPaymentCash(e.target.value)} required><option value="">Seleccionar</option>{cash.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label><label>Fecha de pago<input type="date" value={paymentDate} onChange={e=>setPaymentDate(e.target.value)} required/></label><label>Valor pagado<input type="number" min="0.01" step="0.01" value={paymentAmount} onChange={e=>setPaymentAmount(e.target.value)} required/></label><label>Referencia<input value={paymentReference} onChange={e=>setPaymentReference(e.target.value)} placeholder="Opcional"/></label></div><div className="voucher-form-actions"><button className="primary-action" disabled={saving||!paymentCash}>{saving?"Guardando…":"Registrar pago"}</button><button type="button" className="secondary-action" onClick={()=>setPaying(null)}>Cancelar</button></div></form>}
    </section>}
  </section>;
}


export function FinancialReportsPage({token}:{token:string}){
  const now=new Date();
  const [year,setYear]=useState(String(now.getFullYear()));
  const [month,setMonth]=useState(String(Number(new Intl.DateTimeFormat("en-US",{month:"2-digit",timeZone:"America/Bogota"}).format(now))));
  const [data,setData]=useState<DashboardData|null>(null);
  const [cycles,setCycles]=useState<CycleFinancialView[]>([]);
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState("");
  const money=(value:string|number|undefined)=>new Intl.NumberFormat("es-CO",{style:"currency",currency:"COP",maximumFractionDigits:2}).format(Number(value||0));
  async function load(){
    setLoading(true);setError("");
    try{
      const headers={Authorization:"Bearer "+token};
      const [d,c]=await Promise.all([
        fetch(import.meta.env.VITE_API_URL+"/api/v1/reports/dashboard?year="+year+"&month="+month,{headers}),
        fetch(import.meta.env.VITE_API_URL+"/api/v1/cycles/financial-summary?year="+year+"&month="+month,{headers})
      ]);
      if(!d.ok||!c.ok)throw new Error("No fue posible generar el informe.");
      const [dashboardData,cycleData]=await Promise.all([d.json(),c.json()]);
      setData(dashboardData);setCycles(cycleData.cycles.map((item:any)=>({cycle_external_id:item.cycle_external_id,accumulated:item.accumulated,monthly:item.monthly,projected:item.projected})));
    }catch(reason){setError(reason instanceof Error?reason.message:"Error de conexión.");}
    finally{setLoading(false);}
  }
  useEffect(()=>{void load();},[token,year,month]);
  const monthNames=["Enero","Febrero","Marzo","Abril","Mayo","Junio","Julio","Agosto","Septiembre","Octubre","Noviembre","Diciembre"];
  return <section className="vouchers-page">
    <div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> ANÁLISIS</div><h1>Informes financieros</h1><p className="subtitle">Resultados por causación, flujo de efectivo y rentabilidad por ciclo.</p></div></div>
    <section className="panel report-filter-panel"><div className="report-filter"><label>Mes<select value={month} onChange={e=>setMonth(e.target.value)}>{monthNames.map((m,i)=><option key={m} value={i+1}>{m}</option>)}</select></label><label>Año<input type="number" min="2000" max="2200" value={year} onChange={e=>setYear(e.target.value)}/></label></div><span className="period-label">COP · AMERICA/BOGOTA</span></section>
    {error&&<div className="inline-error">{error}</div>}
    {loading?<div className="table-empty">Calculando informe…</div>:data&&<>
      <div className="report-section-heading"><h2>Estado de resultados</h2><span>{monthNames[Number(month)-1]} {year}</span></div>
      <div className="report-metric-grid">
        <article><span>Ingresos causados</span><strong>{money(data.income)}</strong></article>
        <article><span>Costos de producción</span><strong>{money(data.production_cost)}</strong></article>
        <article><span>Gastos operativos</span><strong>{money(data.operating_expenses)}</strong></article>
        <article><span>Gastos financieros</span><strong>{money(data.financial_expenses)}</strong></article>
        <article className="report-result"><span>Resultado operativo</span><strong>{money(data.operating_result)}</strong><small>Antes de financiación</small></article>
        <article className="report-result"><span>Resultado después de financiación</span><strong>{money(data.net_result_after_financing)}</strong></article>
      </div>
      <div className="report-section-heading"><h2>Flujo de efectivo</h2><span>Movimientos cobrados y pagados</span></div>
      <div className="report-metric-grid cash-report-grid">
        <article><span>Recaudos</span><strong>{money(data.cash_collections)}</strong></article>
        <article><span>Desembolsos</span><strong>{money(data.cash_disbursements)}</strong></article>
        <article className="report-result"><span>Flujo neto</span><strong>{money(data.net_cash_flow)}</strong></article>
      </div>
      <section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Resultado por ciclo</h2><p>Ingresos, costos y gastos registrados, incluidos los gastos compartidos asignados</p></div><span className="period-label">{cycles.length} CICLOS</span></div>
        {cycles.length===0?<div className="table-empty"><strong>No hay resultados por ciclo</strong><p>Sincroniza Biofloc y asocia tus ingresos y gastos a cada ciclo productivo.</p></div>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Ciclo</th><th>Ingresos</th><th>Costos</th><th>Gastos</th><th>Compartidos</th><th>Resultado ajustado</th></tr></thead><tbody>{cycles.map(c=><tr key={c.cycle_external_id}><td className="account-code">{c.cycle_external_id}</td><td>{money(c.monthly.income)}</td><td>{money(c.monthly.production_cost)}</td><td>{money(c.monthly.operating_expenses)}</td><td>{money(c.monthly.allocated_shared_expenses)}</td><td>{money(c.monthly.result_after_shared_allocations)}</td></tr>)}</tbody></table></div>}
      </section>
      <p className="template-footnote">Los indicadores generales se calculan con los movimientos financieros registrados en AquaConta. Los costos directos de Biofloc se consultan en los resultados por ciclo y no se suman aquí para evitar mezclar fuentes o duplicar costos. Cuando Biofloc no confirma todos los costos, la rentabilidad del ciclo y sus proyecciones se muestran como pendientes. El flujo de efectivo se calcula con cobros, pagos y movimientos de financiación reales.</p>
    </>}
  </section>;
}


type AccountingPeriodRow={id:string;year:number;month:number;status:string;opened_at:string;closed_at:string|null;voucher_count:number};
export function AccountingPeriodsPage({token}:{token:string}){
  const [periods,setPeriods]=useState<AccountingPeriodRow[]>([]);
  const [loading,setLoading]=useState(true);const [closing,setClosing]=useState("");const [error,setError]=useState("");const [notice,setNotice]=useState("");
  const monthNames=["Enero","Febrero","Marzo","Abril","Mayo","Junio","Julio","Agosto","Septiembre","Octubre","Noviembre","Diciembre"];
  async function load(){
    try{
      const response=await fetch(import.meta.env.VITE_API_URL+"/api/v1/accounting-periods",{headers:{Authorization:"Bearer "+token}});
      if(!response.ok)throw new Error("No fue posible cargar los periodos.");
      const data=await response.json();setPeriods(data.periods);
    }catch(reason){setError(reason instanceof Error?reason.message:"Error de conexión.");}
    finally{setLoading(false);}
  }
  useEffect(()=>{void load();},[token]);
  async function close(period:AccountingPeriodRow){
    if(!window.confirm("¿Cerrar "+monthNames[period.month-1]+" "+period.year+"? No se podrán contabilizar nuevos comprobantes en ese periodo."))return;
    setClosing(period.id);setError("");setNotice("");
    try{
      const response=await fetch(import.meta.env.VITE_API_URL+"/api/v1/accounting-periods/"+period.year+"/"+period.month+"/close",{method:"POST",headers:{Authorization:"Bearer "+token}});
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible cerrar el periodo.");
      setNotice("Periodo cerrado correctamente.");await load();
    }catch(reason){setError(reason instanceof Error?reason.message:"Error al cerrar periodo.");}
    finally{setClosing("");}
  }
  return <section className="vouchers-page">
    <div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> CONTROL CONTABLE</div><h1>Periodos contables</h1><p className="subtitle">Consulta y cierra periodos para proteger los registros contabilizados.</p></div></div>
    {notice&&<div className="success-message">{notice}</div>}{error&&<div className="inline-error">{error}</div>}
    <section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Calendario contable</h2><p>Los periodos se crean al registrar el primer movimiento del mes.</p></div><span className="period-label">{periods.length} PERIODOS</span></div>
      {loading?<div className="table-empty">Cargando periodos…</div>:periods.length===0?<div className="table-empty"><strong>No hay periodos registrados</strong><p>El primer comprobante abrirá automáticamente su periodo contable.</p></div>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Periodo</th><th>Comprobantes</th><th>Estado</th><th>Cierre</th><th>Acción</th></tr></thead><tbody>{periods.map(p=><tr key={p.id}><td>{monthNames[p.month-1]} {p.year}</td><td>{p.voucher_count}</td><td><span className={p.status==="OPEN"?"posted-tag":"nature-tag"}>{p.status==="OPEN"?"Abierto":"Cerrado"}</span></td><td>{p.closed_at?new Date(p.closed_at).toLocaleDateString("es-CO"):"—"}</td><td>{p.status==="OPEN"&&<button className="secondary-action" onClick={()=>close(p)} disabled={closing===p.id}>{closing===p.id?"Cerrando…":"Cerrar periodo"}</button>}</td></tr>)}</tbody></table></div>}
    </section>
  </section>;
}


type SimpleCategory = { id: string; name: string; category_type: "INCOME" | "EXPENSE" };
type SimpleTransaction = {
  id: string; transaction_type: "INCOME" | "EXPENSE"; description: string; amount: string;
  transaction_date: string; due_date: string | null; cycle_external_id: string | null;
  third_party_name: string | null; status: string; paid_amount: string; pending_amount: string;
  category_name: string; category_id: string; quantity_kg?: string|null; unit_price_per_kg?: string|null;
};
function SimpleFinancePage({ token, filter, openSharedExpense = false, salesOnly = false }: { token: string; filter?: "INCOME" | "EXPENSE"; openSharedExpense?: boolean; salesOnly?: boolean }) {
  const [categories,setCategories]=useState<SimpleCategory[]>([]);
  const [transactions,setTransactions]=useState<SimpleTransaction[]>([]);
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
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [loading,setLoading]=useState(true);
  const [saving,setSaving]=useState(false);
  const [settling,setSettling]=useState<SimpleTransaction|null>(null);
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
    setAging(null);
    const params=new URLSearchParams();
    if(month)params.set("month",month);
    if(filter){params.set("transaction_type",filter);params.set("open_only","true");}
    if(filter==="INCOME")params.set("exclude_owner_contributions","true");
    if(salesOnly){params.set("transaction_type","INCOME");params.set("category_name","Venta de pescado");}
    const query=params.toString();
    try{
      // La lista es la fuente principal de esta pantalla. Su carga no depende
      // de categorías, antigüedad de cartera ni del resumen agregado.
      const transactionResponse=await fetch(api+"/api/v1/finance/transactions"+(query?"?"+query:""),{headers});
      if(!transactionResponse.ok)throw new Error("No fue posible cargar los movimientos financieros.");
      const transactionData=await transactionResponse.json();
      setTransactions(Array.isArray(transactionData.transactions)?transactionData.transactions:[]);
    }catch(e){
      setTransactions([]);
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
        setCategories(loadedCategories);
        if(!category&&loadedCategories.length)setCategory(loadedCategories.find((x:SimpleCategory)=>x.category_type===type)?.id??loadedCategories[0].id);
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
  useEffect(()=>{const match=salesOnly?categories.find(c=>c.category_type==="INCOME"&&c.name==="Venta de pescado"):categories.find(c=>c.category_type===type);if(match)setCategory(match.id);},[type,categories,salesOnly]);
  async function save(e:FormEvent){
    e.preventDefault();setSaving(true);setError("");setNotice("");
    try{
      const response=await fetch(api+"/api/v1/finance/transactions",{method:"POST",headers,body:JSON.stringify({
        category_id:category,transaction_type:type,description,amount,transaction_date:transactionDate,
        quantity_kg:isFishSale?quantityKg:null,unit_price_per_kg:isFishSale?unitPricePerKg:null,
        due_date:dueDate||null,cycle_external_id:cycle.trim()||null,third_party_name:thirdParty.trim()||null,
        is_shared_expense:type==="EXPENSE"&&isSharedExpense
      })});
      const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible guardar.");
      setNotice("Movimiento guardado. Registra el cobro o pago cuando el dinero realmente entre o salga.");
      setDescription("");setAmount("");setQuantityKg("");setUnitPricePerKg("");setDueDate("");setCycle("");setThirdParty("");setIsSharedExpense(false);setShowForm(false);await load();
    }catch(e){setError(e instanceof Error?e.message:"Error al guardar");}
    finally{setSaving(false);}
  }
  async function cancelTransaction(transaction:SimpleTransaction){
    if(!window.confirm("¿Cancelar esta operación? No se eliminará del historial. Solo se permite si no tiene pagos, cobros ni distribuciones confirmadas."))return;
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
  const movementRows=visibleTransactions.filter(t=>t.status!=="CANCELLED");
  const moneyCards=[
    {label:"Ingresos registrados",value:cop(movementRows.filter(t=>t.transaction_type==="INCOME"&&t.category_name!=="Aportes del propietario").reduce((sum,t)=>sum+Number(t.amount||0),0))},
    {label:"Aportes del propietario",value:cop(movementRows.filter(t=>t.transaction_type==="INCOME"&&t.category_name==="Aportes del propietario").reduce((sum,t)=>sum+Number(t.amount||0),0))},
    {label:"Gastos registrados",value:cop(movementRows.filter(t=>t.transaction_type==="EXPENSE").reduce((sum,t)=>sum+Number(t.amount||0),0))},
    {label:"Por cobrar",value:cop(movementRows.filter(t=>t.transaction_type==="INCOME"&&t.category_name!=="Aportes del propietario").reduce((sum,t)=>sum+Math.max(0,Number(t.pending_amount)),0))},
    {label:"Por pagar",value:cop(movementRows.filter(t=>t.transaction_type==="EXPENSE").reduce((sum,t)=>sum+Math.max(0,Number(t.pending_amount)),0))}
  ];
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
    <div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> FINANZAS</div><h1>{salesOnly?"Ventas de pescado":filter==="INCOME"?"Cuentas por cobrar":filter==="EXPENSE"?"Cuentas por pagar":"Movimientos financieros"}</h1><p className="subtitle">{salesOnly?"Consulta exclusivamente las ventas de pescado registradas.":filter==="INCOME"?"Consulta únicamente los ingresos pendientes o parciales por cobrar.":filter==="EXPENSE"?"Consulta únicamente los gastos pendientes o parciales por pagar.":"Consulta todos los ingresos, gastos y movimientos financieros."}</p></div><button className="primary-action" onClick={()=>{setShowForm(v=>!v);setSettling(null);}}> {showForm?"Cancelar":salesOnly?"+ Registrar venta":"+ Registrar movimiento"}</button></div>
    <div className="notice"><div className="notice-icon"><Wallet size={19}/></div><div><strong>Una cosa es registrar el ingreso o gasto y otra recibir o pagar el dinero.</strong><p>El registro muestra el resultado financiero. Cuando cobres o pagues, registra ese movimiento para actualizar caja o banco.</p></div><span className="notice-tag">GESTIÓN SIMPLE</span></div>
    {error&&<div className="inline-error">{error}</div>}{notice&&<div className="notice"><div className="notice-icon"><Activity size={18}/></div><div><strong>{notice}</strong></div></div>}
    <div className="metrics-grid">{pageMoneyCards.map(card=><article className="metric-card" key={card.label}><div className="metric-top"><span>{card.label}</span></div><strong className="metric-value">{card.value}</strong><p>{month||"Todos los periodos"}</p></article>)}</div>
    {filter&&aging&&<section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Antigüedad de cartera</h2><p>Clasificación por días de vencimiento · corte de hoy</p></div><span className="period-label">{filter==="INCOME"?"POR COBRAR":"POR PAGAR"}</span></div><div className="metrics-grid">{([{key:"NOT_OVERDUE",label:"Sin vencer"},{key:"1_30",label:"1–30 días"},{key:"31_60",label:"31–60 días"},{key:"61_90",label:"61–90 días"},{key:"OVER_90",label:"Más de 90 días"},{key:"WITHOUT_DUE_DATE",label:"Sin vencimiento"}] as const).map(item=><article className="metric-card" key={item.key}><div className="metric-top"><span>{item.label}</span></div><strong className="metric-value">{cop(aging[item.key]?.balance??"0")}</strong><p>{aging[item.key]?.document_count??0} documentos</p></article>)}</div><p className="template-footnote">La antigüedad usa la fecha de vencimiento registrada en cada documento. Los documentos sin vencimiento se muestran por separado y no se consideran vencidos.</p></section>}
    {showForm&&<section className="panel voucher-form-panel"><div className="panel-heading"><div><h2>{salesOnly?"Registrar venta de pescado":"Nuevo ingreso o gasto"}</h2><p>Los campos marcados son necesarios para guardar la operación.</p></div></div>
      <form onSubmit={save} className="voucher-form">
        <div className="form-grid">
          <label>Tipo de movimiento<select value={type} disabled={!!filter||salesOnly} onChange={e=>{setType(e.target.value as "INCOME"|"EXPENSE");setQuantityKg("");setUnitPricePerKg("");setAmount("");}}><option value="EXPENSE">Gasto</option><option value="INCOME">Ingreso</option></select></label>
          <label>Concepto<select value={category} onChange={e=>{setCategory(e.target.value);setQuantityKg("");setUnitPricePerKg("");setAmount("");}} required>{categories.filter(c=>c.category_type===type&&(!salesOnly||c.name==="Venta de pescado")).map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
          <label className="document-description">Descripción<input value={description} onChange={e=>setDescription(e.target.value)} minLength={3} required placeholder="Ej. Compra de alimento del ciclo"/></label>
          <label>Valor total (COP)<input type="number" min="1" step="0.01" value={amount} onChange={e=>setAmount(e.target.value)} readOnly={isFishSale} required/>{isFishSale&&<small>Se calcula automáticamente con kilos × precio por kg.</small>}</label>
          {isFishSale&&<><label>Kilos vendidos<input type="number" min="0.001" step="0.001" value={quantityKg} onChange={e=>{const value=e.target.value;setQuantityKg(value);setAmount((Number(value)*Number(unitPricePerKg||0)).toFixed(2));}} required/></label><label>Precio por kilogramo (COP)<input type="number" min="0.01" step="0.01" value={unitPricePerKg} onChange={e=>{const value=e.target.value;setUnitPricePerKg(value);setAmount((Number(quantityKg||0)*Number(value)).toFixed(2));}} required/></label></>}
          <label>Fecha<input type="date" value={transactionDate} onChange={e=>setTransactionDate(e.target.value)} required/></label>
          <label>Vencimiento (opcional)<input type="date" value={dueDate} onChange={e=>setDueDate(e.target.value)}/></label>
          <label>Persona o empresa (opcional)<input value={thirdParty} onChange={e=>setThirdParty(e.target.value)} placeholder="Proveedor o cliente"/></label>
          <label>Ciclo productivo (opcional)<input value={cycle} disabled={isSharedExpense} onChange={e=>setCycle(e.target.value)} placeholder={isSharedExpense?"No aplica a gastos compartidos":"Código del ciclo en Biofloc"}/>{isSharedExpense&&<small>Un gasto compartido se distribuye después entre los ciclos; no lo asocies aquí a uno solo.</small>}</label>
          {type==="EXPENSE"&&<label className="shared-expense-checkbox"><input type="checkbox" checked={isSharedExpense} onChange={e=>{setIsSharedExpense(e.target.checked);if(e.target.checked)setCycle("");}}/> Marcar como gasto compartido <small>Se mostrará en Gastos compartidos para distribuirlo entre ciclos.</small></label>}
        </div><div className="voucher-form-actions"><button className="primary-action" disabled={saving||!category}>{saving?"Guardando…":"Guardar movimiento"}</button></div>
      </form></section>}
    {settling&&<section className="panel voucher-form-panel"><div className="panel-heading"><div><h2>{settling.transaction_type==="INCOME"?"Registrar cobro":"Registrar pago"}</h2><p>Saldo pendiente: {cop(settling.pending_amount)}</p></div></div>
      <form onSubmit={settle} className="voucher-form"><div className="form-grid">
        <label>Valor recibido o pagado<input type="number" min="0.01" max={settling.pending_amount} step="0.01" value={settlementAmount} onChange={e=>setSettlementAmount(e.target.value)} required/></label>
        <label>Fecha del movimiento<input type="date" value={movementDate} onChange={e=>setMovementDate(e.target.value)} required/></label>
        <label>¿Dónde se movió el dinero?<select value={cashLocation} onChange={e=>setCashLocation(e.target.value as "CASH"|"BANK")}><option value="BANK">Banco</option><option value="CASH">Caja</option></select></label>
      </div><div className="voucher-form-actions"><button className="primary-action" disabled={saving}>{saving?"Guardando…":"Confirmar cobro o pago"}</button><button type="button" className="secondary-action" onClick={()=>setSettling(null)}>Cancelar</button></div></form>
    </section>}
    <section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>{salesOnly?"Historial de ventas":filter==="INCOME"?"Cuentas por cobrar abiertas":filter==="EXPENSE"?"Cuentas por pagar abiertas":"Historial de ingresos y gastos"}</h2><p>{filter?"Solo se muestran saldos pendientes o parciales, con sus vencimientos.":"Consulta operaciones pendientes, parciales y pagadas."}</p></div><label>Mes <input type="month" value={month} onChange={e=>setMonth(e.target.value)}/></label></div>
      {loading?<div className="table-empty">Cargando movimientos…</div>:visibleTransactions.length===0?<div className="table-empty"><strong>{salesOnly?"No hay ventas registradas":filter?"No hay saldos pendientes":"Aún no hay movimientos"}</strong><p>{salesOnly?"Las ventas de pescado registradas aparecerán aquí.":filter?"Las operaciones pagadas o canceladas no aparecen en esta cartera.":"Registra tu primer ingreso o gasto para comenzar."}</p></div>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Fecha</th><th>Vencimiento</th><th>Tipo / concepto</th><th>Descripción</th><th>Valor</th><th>Pagado / cobrado</th><th>Pendiente</th><th>Estado</th><th>Acción</th></tr></thead><tbody>{visibleTransactions.map(t=><tr key={t.id}><td>{t.transaction_date}</td><td>{t.due_date??"—"}{isOverdue(t)&&<small>VENCIDA</small>}</td><td><strong>{t.transaction_type==="INCOME"?"Ingreso":"Gasto"}</strong><small>{t.category_name}</small></td><td>{t.description}<small>{t.third_party_name||t.cycle_external_id||""}</small>{t.quantity_kg&&<small>{Number(t.quantity_kg).toLocaleString("es-CO")} kg × {cop(t.unit_price_per_kg??0)}/kg</small>}</td><td>{cop(t.amount)}</td><td>{cop(t.paid_amount)}</td><td>{cop(t.pending_amount)}</td><td>{t.status==="CANCELLED"?"Cancelado":t.status==="PAID"?"Pagado":t.status==="PARTIAL"?"Parcial":"Pendiente"}</td><td>{t.status!=="CANCELLED"&&Number(t.pending_amount)>0&&<button className="secondary-action" onClick={()=>{setSettling(t);setSettlementAmount(t.pending_amount);setShowForm(false);}}> {t.transaction_type==="INCOME"?"Cobrar":"Pagar"} </button>}{t.status!=="CANCELLED"&&Number(t.paid_amount)===0&&<button className="secondary-action" disabled={saving} onClick={()=>void cancelTransaction(t)}>Cancelar operación</button>}</td></tr>)}</tbody></table></div>}
    </section>
  </section>;
}


function SimpleCashPage({token}:{token:string}){
  const [summary,setSummary]=useState<{income_recognized:string;expenses_recognized:string;receivable:string;payable:string}>({income_recognized:"0",expenses_recognized:"0",receivable:"0",payable:"0"});
  const [balances,setBalances]=useState<{cash_location:string;balance:string}[]>([]);
  const [movements,setMovements]=useState<{id:string;movement_type:string;cash_location:string;amount:string;movement_date:string;description:string;reversal_of_movement_id?:string|null}[]>([]);
  const [loading,setLoading]=useState(true);const [error,setError]=useState("");const [notice,setNotice]=useState("");
  const [month,setMonth]=useState("");const [saving,setSaving]=useState(false);
  const [transferOpen,setTransferOpen]=useState(false);const [transferSource,setTransferSource]=useState<"CASH"|"BANK">("BANK");const [transferDestination,setTransferDestination]=useState<"CASH"|"BANK">("CASH");const [transferAmount,setTransferAmount]=useState("");const [transferDate,setTransferDate]=useState(todayInBogota());const [transferDescription,setTransferDescription]=useState("Traslado entre cuentas");const [transferIdempotencyKey,setTransferIdempotencyKey]=useState(()=>crypto.randomUUID());
  const [opening,setOpening]=useState<Record<string,{name:string;opening_balance:string;opening_date:string;opening_balance_configured:boolean}>>({});
  const [reverseTarget,setReverseTarget]=useState<string|null>(null);const [reverseReason,setReverseReason]=useState("");const [reverseDate,setReverseDate]=useState(todayInBogota());
  const headers={Authorization:"Bearer "+token,"Content-Type":"application/json"};
  const cop=(v:string|number)=>new Intl.NumberFormat("es-CO",{style:"currency",currency:"COP",maximumFractionDigits:0}).format(Number(v||0));
  async function load(){setLoading(true);setError("");setSummary({income_recognized:"0",expenses_recognized:"0",receivable:"0",payable:"0"});setBalances([]);setMovements([]);setOpening({});try{const suffix=month?"?month="+month:"";
    const [s,m,a]=await Promise.all([fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/summary",{headers}),fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/cash-movements"+suffix,{headers}),fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/cash-accounts",{headers})]);
    for(const x of [s,m,a])if(!x.ok)throw new Error("No fue posible cargar caja y bancos.");
    const sd=await s.json(),md=await m.json(),ad=await a.json();setSummary(sd.summary);setBalances(sd.cash_balances);setMovements(md.movements);
    setOpening(Object.fromEntries(ad.accounts.map((x:{account_type:"CASH"|"BANK";name:string;opening_balance:string;opening_date:string;opening_balance_configured:boolean})=>[x.account_type,{name:x.name,opening_balance:x.opening_balance,opening_date:String(x.opening_date).slice(0,10),opening_balance_configured:x.opening_balance_configured}])));
  }catch(e){setError(e instanceof Error?e.message:"Error de conexión");}finally{setLoading(false);}}
  useEffect(()=>{void load();},[token,month]);
  async function saveOpening(type:"CASH"|"BANK"){setSaving(true);setError("");try{const value=opening[type];const response=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/cash-accounts/"+type,{method:"PUT",headers,body:JSON.stringify(value)});const data=await response.json();if(!response.ok)throw new Error(data.detail??"No fue posible guardar.");setNotice("Saldo inicial de "+(type==="CASH"?"caja":"banco")+" actualizado.");await load();}catch(e){setError(e instanceof Error?e.message:"Error al guardar");}finally{setSaving(false);}}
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
  return <section className="vouchers-page"><div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> TESORERÍA</div><h1>Caja y bancos</h1><p className="subtitle">Consulta el dinero real y configura el saldo con el que comenzaste.</p></div><button className="primary-action" onClick={()=>setTransferOpen(v=>!v)}>{transferOpen?"Cancelar":"Trasladar entre cuentas"}</button></div>
    <div className="notice"><div className="notice-icon"><Wallet size={19}/></div><div><strong>El saldo disponible parte de tu saldo inicial más las entradas y salidas registradas.</strong><p>No se inventan saldos. Ingresa el efectivo y saldo bancario real para iniciar.</p></div></div>
    {error&&<div className="inline-error">{error}</div>}{notice&&<div className="notice"><div className="notice-icon"><Activity size={18}/></div><div><strong>{notice}</strong></div></div>}
    <div className="metrics-grid">{[{label:"Total disponible",value:cash+bank},{label:"Caja",value:cash},{label:"Banco",value:bank},{label:"Por cobrar",value:Number(summary.receivable)}].map(x=><article className="metric-card" key={x.label}><div className="metric-top"><span>{x.label}</span></div><strong className="metric-value">{cop(x.value)}</strong><p>Saldo registrado</p></article>)}</div>
    {transferOpen&&<section className="panel voucher-form-panel"><div className="panel-heading"><div><h2>Traslado entre caja y banco</h2><p>Este movimiento solo cambia la ubicación del dinero; no crea ingresos ni gastos.</p></div></div><form onSubmit={saveTransfer} className="voucher-form"><div className="form-grid"><label>Cuenta de origen<select value={transferSource} onChange={e=>{const v=e.target.value as "CASH"|"BANK";setTransferSource(v);setTransferDestination(v==="CASH"?"BANK":"CASH");}}><option value="CASH">Caja</option><option value="BANK">Banco</option></select></label><label>Cuenta de destino<select value={transferDestination} onChange={e=>setTransferDestination(e.target.value as "CASH"|"BANK")}><option value="CASH" disabled={transferSource==="CASH"}>Caja</option><option value="BANK" disabled={transferSource==="BANK"}>Banco</option></select></label><label>Valor (COP)<input type="number" min="0.01" step="0.01" value={transferAmount} onChange={e=>setTransferAmount(e.target.value)} required/></label><label>Fecha<input type="date" value={transferDate} onChange={e=>setTransferDate(e.target.value)} required/></label><label className="document-description">Descripción<input value={transferDescription} onChange={e=>setTransferDescription(e.target.value)} minLength={3} maxLength={240} required/></label></div><div className="voucher-form-actions"><button className="primary-action" disabled={saving||!transferAmount||transferSource===transferDestination}>{saving?"Registrando…":"Confirmar traslado"}</button></div></form></section>}
    <section className="panel voucher-form-panel cash-opening-panel"><div className="panel-heading"><div><h2>Saldos iniciales</h2><p>Registra el dinero que tenías en efectivo y en tu cuenta bancaria al comenzar.</p></div><span className="cash-opening-currency">COP · 2 CUENTAS</span></div>
      <div className="cash-opening-grid">{(["CASH","BANK"] as const).map(type=><article className={`cash-opening-card ${type==="CASH"?"cash-opening-card-cash":"cash-opening-card-bank"}`} key={type}>
        <div className="cash-opening-card-head"><div className="cash-opening-icon">{type==="CASH"?<Wallet size={19}/>:<Landmark size={19}/>}</div><div><h3>{type==="CASH"?"Caja":"Banco"}</h3><p>{type==="CASH"?"Efectivo físico":"Cuenta bancaria principal"}</p></div><span className={`cash-opening-status ${opening[type]?.opening_balance_configured?"is-configured":"is-pending"}`}>{opening[type]?.opening_balance_configured?"Configurado":"Pendiente"}</span></div>
        <div className="cash-opening-fields">
          <label>Nombre<input value={opening[type]?.name??""} onChange={e=>setOpening(v=>({...v,[type]:{...v[type],name:e.target.value}}))} placeholder={type==="CASH"?"Caja principal":"Cuenta bancaria principal"}/></label>
          <label>Saldo inicial <span>(COP)</span><input type="number" min="0" step="0.01" value={opening[type]?.opening_balance??"0"} onChange={e=>setOpening(v=>({...v,[type]:{...v[type],opening_balance:e.target.value}}))}/></label>
          <label>Fecha de inicio<input type="date" value={opening[type]?.opening_date??""} onChange={e=>setOpening(v=>({...v,[type]:{...v[type],opening_date:e.target.value}}))}/></label>
        </div>
        <div className="cash-opening-card-foot"><p>{opening[type]?.opening_balance_configured?"El saldo inicial se suma a los movimientos desde esta fecha.":"Sin saldo inicial configurado: se contabilizan todos los movimientos registrados."}</p><button className="primary-action" disabled={saving||!opening[type]?.name?.trim()||!opening[type]?.opening_date} onClick={()=>void saveOpening(type)}>{saving?"Guardando…":"Guardar "+(type==="CASH"?"caja":"banco")}</button></div>
      </article>)}</div>
    </section>
    {reverseTarget&&<section className="panel voucher-form-panel"><div className="panel-heading"><div><h2>Reversión de movimiento</h2><p>Se registra un movimiento contrario; el original no se elimina.</p></div></div><div className="form-grid"><label>Fecha de reversión<input type="date" value={reverseDate} onChange={e=>setReverseDate(e.target.value)}/></label><label className="document-description">Motivo<input value={reverseReason} onChange={e=>setReverseReason(e.target.value)} minLength={5} maxLength={240} placeholder="Explica por qué se revierte"/></label></div><div className="voucher-form-actions"><button className="primary-action" disabled={saving||reverseReason.trim().length<5} onClick={()=>void reverseMovement(reverseTarget!)}>{saving?"Revirtiendo…":"Confirmar reversión"}</button><button className="secondary-action" onClick={()=>setReverseTarget(null)}>Cancelar</button></div></section>}\n    <section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Movimientos de dinero</h2><p>Entradas y salidas registradas en caja o banco.</p></div><label>Mes <input type="month" value={month} onChange={e=>setMonth(e.target.value)}/></label></div>
    {loading?<div className="table-empty">Cargando…</div>:movements.length===0?<div className="table-empty"><strong>No hay entradas ni salidas registradas</strong><p>Cuando cobres o pagues una operación, aparecerá aquí.</p></div>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Fecha</th><th>Movimiento</th><th>Descripción</th><th>Ubicación</th><th>Valor</th><th>Acción</th></tr></thead><tbody>{movements.map(m=>{const isIncome=m.movement_type==="INCOME";return <tr key={m.id} className={isIncome?"cash-movement-row cash-movement-income":"cash-movement-row cash-movement-expense"}><td>{m.movement_date}</td><td><span className={isIncome?"cash-movement-type is-income":"cash-movement-type is-expense"}>{m.reversal_of_movement_id?"Reversión":isIncome?"Entrada":"Salida"}</span></td><td>{m.description}</td><td>{m.cash_location==="CASH"?"Caja":"Banco"}</td><td><strong className={isIncome?"cash-movement-amount is-income":"cash-movement-amount is-expense"}>{Number(m.amount)<0?"− ":isIncome?"+ ":"− "}{cop(Math.abs(Number(m.amount)))}</strong></td><td>{!m.reversal_of_movement_id&&Number(m.amount)>0&&<button className="secondary-action" disabled={saving} onClick={()=>{setReverseTarget(m.id);setReverseReason("");}}>Revertir</button>}</td></tr>})}</tbody></table></div>}</section>
  </section>;
}


function SimpleLoansPage({token}:{token:string}){
  type Loan={id:string;lender_name:string;description:string;principal_amount:string;annual_interest_rate:string;start_date:string;installments_count:number;has_grace_period:boolean;grace_period_months:number;first_payment_date:string;grace_interest_pending:string;outstanding_balance:string;status:string;display_status?:string;next_due_date?:string|null;overdue_installments_count?:number;overdue_amount?:string;monthly_interest_rate?:string;estimated_total_to_pay?:string};
  type Schedule={installment_number:number;due_date:string;opening_balance:string;principal_amount:string;interest_amount:string;grace_interest_amount:string;installment_amount:string;closing_balance:string};
  type Payment={id:string;amount:string;principal_amount:string;interest_amount:string;grace_interest_amount:string;installment_number:number|null;payment_date:string;cash_location:string;description:string;reversed_at?:string|null;reversal_reason?:string|null};
  const [loans,setLoans]=useState<Loan[]>([]);const [show,setShow]=useState(false);const [lender,setLender]=useState("");const [description,setDescription]=useState("");const [principal,setPrincipal]=useState("");const [rate,setRate]=useState("0");const [start,setStart]=useState(new Date().toLocaleDateString("en-CA",{timeZone:"America/Bogota"}));const [installments,setInstallments]=useState("12");const [hasGrace,setHasGrace]=useState(false);const [graceMonths,setGraceMonths]=useState("0");const [loanLocation,setLoanLocation]=useState<"CASH"|"BANK">("BANK");
  const [selected,setSelected]=useState<Loan|null>(null);const [schedule,setSchedule]=useState<Schedule[]>([]);const [history,setHistory]=useState<Payment[]>([]);const [payment,setPayment]=useState("");const [interestPayment,setInterestPayment]=useState("0");const [graceInterestPayment,setGraceInterestPayment]=useState("0");const [selectedInstallment,setSelectedInstallment]=useState<number|undefined>(undefined);const [location,setLocation]=useState<"CASH"|"BANK">("BANK");const [date,setDate]=useState(new Date().toLocaleDateString("en-CA",{timeZone:"America/Bogota"}));const [paymentDescription,setPaymentDescription]=useState("");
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
  async function openLoan(l:Loan){setSelected(l);setError("");setSchedule([]);setHistory([]);setSummary(null);setPayment("0");setInterestPayment("0");setGraceInterestPayment("0");setSelectedInstallment(undefined);try{const r=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/loans/"+l.id,{headers});const d=await r.json();if(!r.ok)throw new Error(d.detail??"No fue posible consultar el préstamo.");setSelected(d.loan);setSchedule(d.schedule);setHistory(d.payments);setSummary(d.summary);setPayment(d.schedule[0]?.principal_amount??"0");setInterestPayment(d.schedule[0]?.interest_amount??"0");setGraceInterestPayment(d.schedule[0]?.grace_interest_amount??"0");setSelectedInstallment(d.schedule[0]?.installment_number);}catch(e){setError(e instanceof Error?e.message:"Error");}}
  async function create(e:FormEvent){e.preventDefault();setSaving(true);setError("");try{const r=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/loans",{method:"POST",headers,body:JSON.stringify({lender_name:lender,description,principal_amount:principal,annual_interest_rate:rate,start_date:start,installments_count:Number(installments),has_grace_period:hasGrace,grace_period_months:hasGrace?Number(graceMonths):0,cash_location:loanLocation})});const d=await r.json();if(!r.ok)throw new Error(d.detail??"No fue posible guardar.");setShow(false);setLender("");setDescription("");setPrincipal("");setSelected(d.loan);await load();await openLoan(d.loan);}catch(e){setError(e instanceof Error?e.message:"Error");}finally{setSaving(false);}}
  async function pay(e:FormEvent){e.preventDefault();if(!selected||selectedInstallment===undefined)return;setSaving(true);setError("");try{const r=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/loans/"+selected.id+"/payments",{method:"POST",headers,body:JSON.stringify({principal_amount:payment,installment_number:selectedInstallment,interest_amount:interestPayment,grace_interest_amount:graceInterestPayment,payment_date:date,cash_location:location,description:paymentDescription||"Pago de préstamo"})});const d=await r.json();if(!r.ok)throw new Error(d.detail??"No fue posible registrar el pago.");setPayment("");setInterestPayment("0");setGraceInterestPayment("0");setPaymentDescription("");setSelectedInstallment(undefined);const refreshed={...selected,outstanding_balance:d.outstanding_balance,grace_interest_pending:d.grace_interest_pending,status:d.status};await load();await openLoan(refreshed);setSelected(refreshed);}catch(e){setError(e instanceof Error?e.message:"Error");}finally{setSaving(false);}}
  async function reversePayment(){if(!selected||!reversingPayment)return;setSaving(true);setError("");try{const r=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/loans/"+selected.id+"/payments/"+reversingPayment.id+"/reverse",{method:"POST",headers,body:JSON.stringify({idempotency_key:crypto.randomUUID(),reversal_date:reverseDate,reason:reverseReason.trim()})});const d=await r.json();if(!r.ok)throw new Error(d.detail??"No fue posible revertir la cuota.");setReversingPayment(null);setReverseReason("");await load();await openLoan(selected);}catch(e){setError(e instanceof Error?e.message:"Error");}finally{setSaving(false);}}
  return <section className="vouchers-page"><div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> FINANCIACIÓN</div><h1>Préstamos</h1><p className="subtitle">Define el plazo en cuotas, períodos de gracia y conoce el costo total de cada crédito.</p></div><button className="primary-action" onClick={()=>setShow(v=>!v)}>{show?"Cancelar":"+ Registrar préstamo"}</button></div>
    {error&&<div className="inline-error">{error}</div>}
    {show&&<section className="panel voucher-form-panel loan-create-panel"><div className="panel-heading"><div><h2>Nuevo préstamo</h2><p>El capital no aumenta durante la gracia. Los intereses de esos meses se difieren y se muestran por separado.</p></div></div><form className="voucher-form" onSubmit={create}><div className="form-grid loan-create-grid">
      <label>Entidad o persona<input value={lender} onChange={e=>setLender(e.target.value)} required minLength={2}/></label>
      <label>Concepto<input value={description} onChange={e=>setDescription(e.target.value)} required minLength={3}/></label>
      <label>Capital recibido (COP)<input type="number" min="0.01" step="0.01" value={principal} onChange={e=>setPrincipal(e.target.value)} required/></label>
      <label>Interés anual efectivo (E.A. %)<input type="number" min="0" max="100" step="0.001" value={rate} onChange={e=>setRate(e.target.value)} required/></label>
      <label>Fecha del préstamo<input type="date" value={start} onChange={e=>setStart(e.target.value)} required/></label>
      <label>Número de cuotas<input type="number" min="1" max="360" step="1" value={installments} onChange={e=>setInstallments(e.target.value)} required/><small>Cuotas mensuales después del período de gracia.</small></label>
      <label className="loan-grace-toggle">¿Tiene período de gracia?<select value={hasGrace?"yes":"no"} onChange={e=>{const yes=e.target.value==="yes";setHasGrace(yes);if(!yes)setGraceMonths("0");else if(Number(graceMonths)===0)setGraceMonths("1");}}><option value="no">No</option><option value="yes">Sí</option></select></label>
      {hasGrace&&<label>Meses de gracia<input type="number" min="1" max={Math.max(1,Number(installments)-1)} step="1" value={graceMonths} onChange={e=>setGraceMonths(e.target.value)} required/><small>Durante estos meses no se realizan pagos.</small></label>}
      <label>Recibido en<select value={loanLocation} onChange={e=>setLoanLocation(e.target.value as "CASH"|"BANK")}><option value="BANK">Banco</option><option value="CASH">Caja</option></select></label>
    </div>
    <div className="loan-estimate-grid">
      <article><span>Tasa mensual equivalente</span><strong>{(monthlyRate*100).toFixed(4)}%</strong></article>
      <article><span>Cuota ordinaria estimada</span><strong>{cop(regularInstallment)}</strong></article>
      <article><span>Intereses diferidos de gracia</span><strong>{cop(graceInterest)}</strong></article>
      <article className="loan-estimate-total"><span>Total estimado a pagar</span><strong>{cop(estimatedTotal)}</strong></article>
    </div>
    <p className="loan-estimate-note">Estimación con tasa mensual equivalente a la E.A. Los intereses de gracia se calculan sobre el capital original y se mantienen separados, sin sumarse al capital. Se cobran en la primera cuota.</p>
    <button className="primary-action" disabled={saving||!principal||Number(installments)<1||(hasGrace&&(Number(graceMonths)<1||Number(graceMonths)>=Number(installments)))}>{saving?"Guardando…":"Guardar préstamo y generar cronograma"}</button></form></section>}
    <section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Obligaciones</h2><p>El capital pendiente y los intereses diferidos se controlan por separado.</p></div></div>{loading?<div className="table-empty">Cargando…</div>:loans.length===0?<div className="table-empty">No hay préstamos registrados.</div>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Entidad</th><th>Concepto</th><th>Capital inicial</th><th>Cuotas</th><th>Gracia</th><th>Capital pendiente</th><th>Interés de gracia pendiente</th><th>Próximo vencimiento</th><th>Cuotas vencidas</th><th>Estado</th><th>Detalle</th></tr></thead><tbody>{loans.map(l=><tr key={l.id}><td>{l.lender_name}</td><td>{l.description}</td><td>{cop(l.principal_amount)}</td><td>{l.installments_count}</td><td>{l.has_grace_period?l.grace_period_months+" meses":"No"}</td><td>{cop(l.outstanding_balance)}</td><td>{cop(l.grace_interest_pending)}</td><td>{l.next_due_date?new Date(l.next_due_date+"T12:00:00").toLocaleDateString("es-CO"):"—"}</td><td>{l.overdue_installments_count??0}</td><td>{l.display_status==="OVERDUE"?"Vencido":l.status==="PAID"?"Pagado":"Activo"}</td><td><button className="secondary-action" onClick={()=>void openLoan(l)}>Ver detalle</button></td></tr>)}</tbody></table></div>}</section>
    {selected&&<section className="panel vouchers-list-panel loan-detail-panel"><div className="panel-heading"><div><h2>Préstamo · {selected.lender_name}</h2><p>{selected.description} · {selected.display_status==="OVERDUE"?"Vencido":selected.status==="PAID"?"Pagado en su totalidad":"Activo"} · Primera cuota: {selected.first_payment_date}</p></div><button className="secondary-action" onClick={()=>setSelected(null)}>Cerrar</button></div>
      <div className="metrics-grid"><article className="metric-card"><span>Capital inicial</span><strong className="metric-value">{cop(selected.principal_amount)}</strong></article><article className="metric-card"><span>Saldo de capital</span><strong className="metric-value">{cop(selected.outstanding_balance)}</strong></article><article className="metric-card"><span>Intereses de gracia pendientes</span><strong className="metric-value">{cop(selected.grace_interest_pending)}</strong></article><article className="metric-card"><span>Total estimado del préstamo</span><strong className="metric-value">{summary?cop(summary.total_to_pay):"—"}</strong></article></div>
      {selected.status==="ACTIVE"&&<form className="manual-allocation-form loan-payment-form" onSubmit={pay}><div className="manual-allocation-heading"><strong>Registrar abono o pago</strong><span>Capital, intereses corrientes e intereses de gracia se mantienen separados.</span></div><div className="form-grid"><label>Cuota a pagar<select value={selectedInstallment??""} onChange={e=>{const item=schedule.find(x=>x.installment_number===Number(e.target.value));setSelectedInstallment(item?.installment_number);setPayment(item?.principal_amount??"0");setInterestPayment(item?.interest_amount??"0");setGraceInterestPayment(item?.grace_interest_amount??"0");}}>{schedule.map(x=><option key={x.installment_number} value={x.installment_number}>Cuota {x.installment_number} · {x.due_date}</option>)}</select></label><label>Abono a capital<input type="number" min="0" max={selected.outstanding_balance} step="0.01" value={payment} onChange={e=>setPayment(e.target.value)} required/></label><label>Intereses de la cuota<input type="number" min="0" step="0.01" value={interestPayment} onChange={e=>setInterestPayment(e.target.value)} required/></label><label>Intereses de gracia pagados<input type="number" min="0" max={selected.grace_interest_pending} step="0.01" value={graceInterestPayment} onChange={e=>setGraceInterestPayment(e.target.value)} required/></label><label>Fecha<input type="date" value={date} onChange={e=>setDate(e.target.value)} required/></label><label>Sale de<select value={location} onChange={e=>setLocation(e.target.value as "CASH"|"BANK")}><option value="BANK">Banco</option><option value="CASH">Caja</option></select></label><label>Descripción<input value={paymentDescription} onChange={e=>setPaymentDescription(e.target.value)} placeholder="Cuota mensual o abono extraordinario"/></label></div><button className="primary-action" disabled={saving||selectedInstallment===undefined||Number(payment||0)+Number(interestPayment||0)+Number(graceInterestPayment||0)<=0}>{saving?"Guardando…":"Registrar pago"}</button></form>}
      <div className="panel-heading loan-schedule-heading"><div><h2>Cronograma de cuotas</h2><p>La gracia no consume cuotas. Los intereses diferidos aparecen separados en la primera cuota.</p></div></div>{schedule.length===0?<div className="table-empty">No hay cuotas pendientes.</div>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Cuota</th><th>Fecha</th><th>Saldo inicial</th><th>Capital</th><th>Interés del mes</th><th>Interés de gracia</th><th>Total de cuota</th><th>Saldo final</th></tr></thead><tbody>{schedule.map(x=><tr key={x.installment_number}><td>{x.installment_number}</td><td>{x.due_date}</td><td>{cop(x.opening_balance)}</td><td>{cop(x.principal_amount)}</td><td>{cop(x.interest_amount)}</td><td>{cop(x.grace_interest_amount)}</td><td>{cop(x.installment_amount)}</td><td>{cop(x.closing_balance)}</td></tr>)}</tbody></table></div>}
      <div className="panel-heading"><div><h2>Historial de pagos y abonos</h2><p>Capital e intereses quedan separados en cada registro. Solo se puede revertir la última cuota vigente.</p></div></div>{history.length===0?<div className="table-empty">Aún no hay pagos registrados.</div>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Fecha</th><th>Cuota</th><th>Descripción</th><th>Capital</th><th>Intereses corrientes</th><th>Intereses de gracia</th><th>Total pagado</th><th>Origen</th><th>Estado / acción</th></tr></thead><tbody>{history.map(p=><tr key={p.id}><td>{p.payment_date}</td><td>{p.installment_number??"Abono"}</td><td>{p.description}{p.reversal_reason&&<small>Motivo: {p.reversal_reason}</small>}</td><td>{cop(p.principal_amount)}</td><td>{cop(p.interest_amount)}</td><td>{cop(p.grace_interest_amount)}</td><td>{cop(p.amount)}</td><td>{p.cash_location==="BANK"?"Banco":"Caja"}</td><td>{p.reversed_at?<span className="cash-movement-type is-expense">Revertida</span>:p.installment_number!==null?<button className="secondary-action" disabled={saving} onClick={()=>{setReversingPayment(p);setReverseReason("");setReverseDate(new Date().toLocaleDateString("en-CA",{timeZone:"America/Bogota"}));}}>Revertir cuota</button>:"No reversible"}</td></tr>)}</tbody></table></div>}{reversingPayment&&<section className="panel voucher-form-panel"><div className="panel-heading"><div><h3>Revertir cuota {reversingPayment.installment_number}</h3><p>Se conservará el pago original y se registrará un movimiento compensatorio. El capital y los intereses de gracia pendientes se restaurarán.</p></div></div><div className="form-grid"><label>Fecha de reversión<input type="date" value={reverseDate} onChange={e=>setReverseDate(e.target.value)} min={reversingPayment.payment_date} required/></label><label>Motivo de la reversión<input value={reverseReason} onChange={e=>setReverseReason(e.target.value)} minLength={5} maxLength={240} placeholder="Explica por qué se revierte" required/></label></div><div className="voucher-form-actions"><button className="primary-action" disabled={saving||reverseReason.trim().length<5} onClick={()=>void reversePayment()}>{saving?"Revirtiendo…":"Confirmar reversión"}</button><button className="secondary-action" disabled={saving} onClick={()=>setReversingPayment(null)}>Cancelar</button></div></section>}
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
  async function load(){setLoading(true);setError("");setCategories([]);setBudgets([]);setPerformance([]);try{const [c,b]=await Promise.all([fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/categories",{headers}),fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/budgets",{headers})]);if(!c.ok||!b.ok)throw new Error("No fue posible cargar presupuestos.");const cd=await c.json(),bd=await b.json();setCategories(cd.categories.filter((x:{category_type:string})=>x.category_type==="EXPENSE"));setBudgets(bd.budgets);if(!category)setCategory(cd.categories.find((x:{category_type:string})=>x.category_type==="EXPENSE")?.id??"");}catch(e){setError(e instanceof Error?e.message:"Error");}finally{setLoading(false);}}
  useEffect(()=>{void load();},[token]);
  async function create(e:FormEvent){e.preventDefault();setSaving(true);setError("");try{const r=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/budgets",{method:"POST",headers,body:JSON.stringify({name,year:Number(year),lines:[{category_id:category,month:Number(month),amount,cycle_external_id:cycle||null}]})});const d=await r.json();if(!r.ok)throw new Error(d.detail??"No fue posible guardar.");setSelected(d.budget.id);setAmount("");setCycle("");await load();await showPerformance(d.budget.id);}catch(e){setError(e instanceof Error?e.message:"Error");}finally{setSaving(false);}}
  async function showPerformance(id:string){setSelected(id);setError("");setPerformance([]);try{const r=await fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/budgets/"+id+"/performance",{headers});const d=await r.json();if(!r.ok)throw new Error(d.detail??"No fue posible consultar la ejecución.");setPerformance(d.performance);}catch(e){setError(e instanceof Error?e.message:"Error");}}
  return <section className="vouchers-page"><div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> PLANIFICACIÓN</div><h1>Presupuestos</h1><p className="subtitle">Planea cuánto gastar por concepto, mes y ciclo. Puedes agregar varias líneas al mismo presupuesto.</p></div></div>{error&&<div className="inline-error">{error}</div>}
    <section className="panel voucher-form-panel"><div className="panel-heading"><div><h2>Agregar valor al presupuesto</h2><p>Usa el mismo nombre y año para completar el presupuesto con más conceptos y meses.</p></div></div><form className="voucher-form" onSubmit={create}><div className="form-grid"><label>Nombre<input value={name} onChange={e=>setName(e.target.value)} required/></label><label>Año<input type="number" min="2000" max="2200" value={year} onChange={e=>setYear(e.target.value)}/></label><label>Concepto<select value={category} onChange={e=>setCategory(e.target.value)}>{categories.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label><label>Mes<select value={month} onChange={e=>setMonth(e.target.value)}>{Array.from({length:12},(_,i)=><option key={i+1} value={i+1}>{new Date(2026,i,1).toLocaleString("es-CO",{month:"long"})}</option>)}</select></label><label>Valor previsto<input type="number" min="0" step="0.01" value={amount} onChange={e=>setAmount(e.target.value)} required/></label><label>Ciclo (opcional)<input value={cycle} onChange={e=>setCycle(e.target.value)}/></label></div><button className="primary-action" disabled={saving||!category}>{saving?"Guardando…":"Guardar línea de presupuesto"}</button></form></section>
    <section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Presupuestos guardados</h2><p>Selecciona uno para ver cuánto llevas gastado frente a lo planeado.</p></div></div>{loading?<div className="table-empty">Cargando…</div>:budgets.length===0?<div className="table-empty">Aún no hay presupuestos.</div>:budgets.map(b=><div key={b.id} className="budget-simple-row"><strong>{b.name} · {b.year}</strong><span>{b.lines.length} líneas</span><button className="secondary-action" onClick={()=>void showPerformance(b.id)}>Ver ejecución</button></div>)}</section>
    {selected&&<section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Ejecución del presupuesto</h2><p>Gasto registrado frente al valor planeado.</p></div></div>{performance.length===0?<div className="table-empty">No hay líneas para mostrar.</div>:<div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Mes</th><th>Concepto</th><th>Ciclo</th><th>Presupuestado</th><th>Gastado</th><th>Disponible</th></tr></thead><tbody>{performance.map((p,i)=><tr key={i}><td>{new Date(2026,p.month-1,1).toLocaleString("es-CO",{month:"long"})}</td><td>{p.category_name}</td><td>{p.cycle_external_id||"General"}</td><td>{cop(p.budget_amount)}</td><td>{cop(p.actual_amount)}</td><td>{cop(p.remaining_amount)}</td></tr>)}</tbody></table></div>}</section>}
  </section>;
}
function SimpleReportsPage({token}:{token:string}){
  const [month,setMonth]=useState(todayInBogota().slice(0,7));
  const [data,setData]=useState<{income_recognized:string;expenses_recognized:string;receivable:string;payable:string;shared_expenses?:string;cash_collections?:string;cash_owner_contributions?:string;cash_financing_inflows?:string;cash_disbursements?:string;net_cash_flow?:string}|null>(null);
  const [cash,setCash]=useState<{cash_location:string;balance:string}[]>([]);
  const [cycles,setCycles]=useState<any[]>([]);
  const [unassignedCosts,setUnassignedCosts]=useState<{id:string;transaction_date:string;description:string;amount:string;category_name:string;status:string;third_party_name:string|null}[]>([]);
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState("");
  const cop=(v:string|number|null|undefined)=>v==null?"Pendiente":new Intl.NumberFormat("es-CO",{style:"currency",currency:"COP",maximumFractionDigits:0}).format(Number(v));
  const [year,monthNumber]=month.split("-").map(Number);
  const monthEndDay=new Date(Date.UTC(year,monthNumber,0)).getUTCDate();
  const asOfDate=String(year)+"-"+String(monthNumber).padStart(2,"0")+"-"+String(monthEndDay).padStart(2,"0");
  useEffect(()=>{
    let cancelled=false;
    async function load(){
      setLoading(true);setError("");setData(null);setCash([]);setCycles([]);setUnassignedCosts([]);
      try{
        const headers={Authorization:"Bearer "+token};
        const [financeResponse,cycleResponse]=await Promise.all([
          fetch(import.meta.env.VITE_API_URL+"/api/v1/finance/summary?month="+month+"&as_of="+asOfDate,{headers}),
          fetch(import.meta.env.VITE_API_URL+"/api/v1/cycles/financial-summary?year="+year+"&month="+monthNumber,{headers})
        ]);
        if(!financeResponse.ok)throw new Error("No fue posible cargar el resumen financiero.");
        if(!cycleResponse.ok)throw new Error("No fue posible cargar los resultados por ciclo.");
        const [finance,cycleData]=await Promise.all([financeResponse.json(),cycleResponse.json()]);
        if(!cancelled){setData(finance.summary);setCash(finance.cash_balances);setCycles(cycleData.cycles??[]);setUnassignedCosts(cycleData.unassigned_production_costs??[]);}
      }catch(reason){if(!cancelled)setError(reason instanceof Error?reason.message:"Error de conexión.");}
      finally{if(!cancelled)setLoading(false);}
    }
    void load();
    return ()=>{cancelled=true;};
  },[token,month,year,monthNumber]);
  const income=Number(data?.income_recognized||0),financialExpense=Number(data?.expenses_recognized||0);
  const relevantCycles=cycles.filter((cycle:any)=>cycle.biofloc_cost_detail_valid===true||(cycle.lot?.fecha_siembra&&cycle.lot.fecha_siembra<=asOfDate));
  const bioflocCostsComplete=Boolean(data)&&unassignedCosts.length===0&&relevantCycles.every((cycle:any)=>typeof cycle.biofloc_cost_to_month==="string"&&cycle.monthly?.result_complete===true);
  const bioflocProductionCost=relevantCycles.reduce((sum:number,cycle:any)=>sum+Number(cycle.biofloc_cost_to_month??0),0);
  const expense=financialExpense+bioflocProductionCost;
  const balance=cash.reduce((sum,item)=>sum+Number(item.balance),0);
  return <section className="vouchers-page">
    <div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> ANÁLISIS</div><h1>Informes financieros</h1><p className="subtitle">Resultados mensuales, acumulados y proyectados de la operación piscícola.</p></div><label>Mes de corte <input type="month" value={month} onChange={e=>setMonth(e.target.value)}/></label></div>
    {error&&<div className="inline-error">{error}</div>}
    {loading?<div className="table-empty">Calculando informes con los movimientos registrados…</div>:<>
      <div className="report-section-heading"><h2>Resumen de la empresa · {month}</h2><span className="period-label">VALORES REALES</span></div>
      <div className="metrics-grid">
        {[{label:"Ingresos reconocidos",value:income},{label:"Costos y gastos",value:bioflocCostsComplete?expense:null},{label:"Costo directo de producción Biofloc",value:bioflocCostsComplete?bioflocProductionCost:null},{label:"Gastos compartidos distribuidos",value:Number(data?.shared_expenses||0)},{label:"Resultado operativo del periodo",value:bioflocCostsComplete?income-expense:null},{label:"Por cobrar",value:Number(data?.receivable||0)},{label:"Por pagar",value:Number(data?.payable||0)},{label:"Dinero disponible",value:balance},{label:"Recaudos del mes",value:Number(data?.cash_collections||0)},{label:"Aportes del propietario",value:Number(data?.cash_owner_contributions||0)},{label:"Desembolsos de préstamos",value:Number(data?.cash_financing_inflows||0)},{label:"Pagos del mes",value:Number(data?.cash_disbursements||0)},{label:"Flujo neto de caja",value:Number(data?.net_cash_flow||0)},{label:"Capital de trabajo (sin inventarios)",value:balance+Number(data?.receivable||0)-Number(data?.payable||0)}].map(item=><article className="metric-card" key={item.label}><div className="metric-top"><span>{item.label}</span></div><strong className="metric-value">{cop(item.value)}</strong><p>{month}</p></article>)}
      </div>
      <div className="notice"><div className="notice-icon"><CircleHelp size={18}/></div><div><strong>Cómo leer estos valores</strong><p>Costos y gastos combina los gastos reconocidos en AquaConta con los costos directos consumidos en Biofloc, siempre que la conciliación productiva esté completa. Si faltan costos o asignaciones, el total y el resultado se muestran como Pendiente. Los gastos compartidos distribuidos son un desglose de gastos ya reconocidos y no se suman nuevamente. El dinero disponible corresponde a caja y bancos; no es el resultado contable. Los recaudos, pagos y flujo neto reflejan movimientos efectivos de caja del mes, incluidas las reversiones registradas; no se confunden con ingresos y gastos reconocidos por devengo. Los pagos de préstamos incluyen capital e intereses en la salida de caja, pero solo los intereses se reconocen como gasto; el abono a capital reduce la deuda. El capital de trabajo mostrado se calcula como caja + bancos + cartera por cobrar − cuentas por pagar; no incluye inventarios ni activos fijos.</p></div></div>
      {unassignedCosts.length>0&&<section className="panel vouchers-list-panel"><div className="panel-heading"><div><h2>Gastos productivos sin asignar</h2><p>Estos movimientos no tienen ciclo ni distribución compartida confirmada; por eso bloquean el acumulado.</p></div><span className="period-label">{cop(unassignedCosts.reduce((sum,item)=>sum+Number(item.amount),0))}</span></div><div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Fecha</th><th>Categoría</th><th>Descripción</th><th>Tercero</th><th>Valor</th><th>Estado</th></tr></thead><tbody>{unassignedCosts.map(item=><tr key={item.id}><td>{item.transaction_date}</td><td>{item.category_name}</td><td>{item.description}</td><td>{item.third_party_name??"—"}</td><td>{cop(item.amount)}</td><td>{item.status==="PAID"?"Pagado":item.status==="PARTIAL"?"Parcial":"Pendiente"}</td></tr>)}</tbody></table></div><p className="template-footnote">Clasifica cada gasto asociándolo a un ciclo o marcándolo como compartido y distribuyéndolo. No se modifica automáticamente.</p></section>}
      <div className="report-section-heading"><h2>Resultados por ciclo productivo</h2><span className="period-label">{cycles.length} CICLOS</span></div>
      {cycles.length===0?<div className="table-empty"><strong>No hay ciclos sincronizados para consultar.</strong><p>Los informes por ciclo aparecerán cuando Biofloc tenga lotes disponibles y sincronizados.</p></div>:cycles.map((cycle:any)=><section className="panel vouchers-list-panel" key={cycle.cycle_external_id}>
        <div className="panel-heading"><div><h2>{cycle.cycle_external_id}</h2><p>Perspectivas financieras al cierre de {month}</p></div><span className="period-label">CICLO PRODUCTIVO</span></div>
        <div className="report-metric-grid">
          <article><span>Acumulado · resultado después de compartidos</span><strong>{cycle.accumulated?.result_complete===false?"Pendiente":cop(cycle.accumulated?.result_after_shared_allocations)}</strong><p>{cycle.accumulated?.result_complete===false?"Faltan costos productivos conciliados.":"Desde el inicio del ciclo hasta el mes seleccionado"}</p></article>
          <article><span>Mes · resultado después de compartidos</span><strong>{cycle.monthly?.result_complete===false?"Pendiente":cop(cycle.monthly?.result_after_shared_allocations)}</strong><p>{cycle.monthly?.result_complete===false?"Faltan costos productivos conciliados.":"Solo movimientos del mes seleccionado"}</p></article>
          <article className="report-result"><span>Proyectado hasta cosecha</span><strong>{!cycle.projected?"Sin proyección":cycle.projected.result_complete===false?"Pendiente":cop(cycle.projected.projected_operating_result)}</strong><p>{cycle.projected?.result_complete===false?(cycle.projected.result_unavailable_reason??"Faltan costos productivos conciliados."):cycle.projected?.projected_harvest_date?"Cosecha estimada: "+cycle.projected.projected_harvest_date:"Configura los kilos, precio y costos restantes para calcularlo."}</p></article>
        </div>
        <div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Perspectiva</th><th>Ingresos</th><th>Costos de producción</th><th>Gastos operativos</th><th>Gastos compartidos</th><th>Resultado</th></tr></thead><tbody>
          <tr><td>Acumulado</td><td>{cop(cycle.accumulated?.income)}</td><td>{cop(cycle.accumulated?.production_cost)}</td><td>{cop(cycle.accumulated?.operating_expenses)}</td><td>{cop(cycle.accumulated?.allocated_shared_expenses)}</td><td>{cycle.accumulated?.result_complete===false?"Pendiente":cop(cycle.accumulated?.result_after_shared_allocations)}</td></tr>
          <tr><td>Mensual</td><td>{cop(cycle.monthly?.income)}</td><td>{cop(cycle.monthly?.production_cost)}</td><td>{cop(cycle.monthly?.operating_expenses)}</td><td>{cop(cycle.monthly?.allocated_shared_expenses)}</td><td>{cycle.monthly?.result_complete===false?"Pendiente":cop(cycle.monthly?.result_after_shared_allocations)}</td></tr>
          {cycle.projected&&<tr><td>Proyección desde hoy</td><td>{cop(cycle.projected?.future_revenue)}</td><td>{cop(cycle.projected?.remaining_costs)}</td><td>—</td><td>Sin nuevas asignaciones estimadas</td><td>{cycle.projected?.result_complete===false?"Pendiente":cop(cycle.projected?.projected_operating_result)}</td></tr>}
        </tbody></table></div>
        <p className="template-footnote">Costo directo consumido de Biofloc: {cop(cycle.biofloc_direct_cost)}. Se incorpora al costo del ciclo únicamente cuando el detalle de consumo concilia con el total y no hay costos productivos manuales pendientes de revisar.</p>
      </section>)}
      <p className="template-footnote">El acumulado incluye registros desde el inicio del ciclo hasta el mes seleccionado. El mensual contiene solo ese mes. La proyección se muestra únicamente cuando se ha configurado y no se mezcla con resultados reales.</p>
    </>}
  </section>;
}


function App() {
  const [active, setActive] = useState("Resumen");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [apiStatus, setApiStatus] = useState<"loading" | "online" | "offline">("loading");
  const [token, setToken] = useState<string | null>(() => window.localStorage.getItem("aquaconta_token"));
  const [session, setSession] = useState<AuthSession | null>(null);
  const [dashboard, setDashboard] = useState<DashboardData | null>(null);
  const [monthlyTrend, setMonthlyTrend] = useState<{label:string;income:number;expense:number}[]>([]);
  const [monthlyBioflocCosts, setMonthlyBioflocCosts] = useState<{amount:number;complete:boolean;reason?:string}>({amount:0,complete:false});
  const [databaseName, setDatabaseName] = useState<string>("");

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

  const periodLabel = new Intl.DateTimeFormat("es-CO", { month: "long", year: "numeric", timeZone: "America/Bogota" }).format(new Date());
  const periodParts = new Intl.DateTimeFormat("en-US", { month: "2-digit", year: "numeric", timeZone: "America/Bogota" }).formatToParts(new Date());
  const reportYear = Number(periodParts.find(part => part.type === "year")?.value);
  const reportMonth = Number(periodParts.find(part => part.type === "month")?.value);
  const formatCOP = (value: string | number) => new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 2 }).format(Number(value || 0));
  const dashboardIncome = Number(dashboard?.income_recognized ?? 0);
  const dashboardExpenses = Number(dashboard?.expenses_recognized ?? 0) + monthlyBioflocCosts.amount;

  useEffect(() => {
    if (!token) { setDashboard(null); return; }
    let cancelled = false;
    setDashboard(null);
    fetch(`${import.meta.env.VITE_API_URL}/api/v1/finance/summary?month=${reportYear}-${String(reportMonth).padStart(2,"0")}`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then(async response => {
        if (!response.ok) throw new Error("No fue posible cargar el resumen financiero.");
        return response.json() as Promise<{summary: Omit<DashboardData,"cash_balances">; cash_balances: DashboardData["cash_balances"]}>;
      })
      .then(data => { if (!cancelled) setDashboard({...data.summary,cash_balances:data.cash_balances}); })
      .catch(() => { if (!cancelled) setDashboard(null); });
    return () => { cancelled = true; };
  }, [token, reportYear, reportMonth]);

  useEffect(() => {
    if (!token) { setMonthlyBioflocCosts({amount:0,complete:false}); return; }
    setMonthlyBioflocCosts({amount:0,complete:false});
    let cancelled = false;
    const headers = { Authorization: `Bearer ${token}` };
    fetch(`${import.meta.env.VITE_API_URL}/api/v1/cycles/financial-summary?year=${reportYear}&month=${reportMonth}`, {headers})
      .then(async response => {
        if (!response.ok) throw new Error("No fue posible conciliar los costos de producción.");
        return response.json();
      })
      .then(data => {
        const cycles = data.cycles ?? [];
        const unassigned = data.unassigned_production_costs ?? [];
        const periodEnd = new Date(Date.UTC(reportYear,reportMonth,0)).toISOString().slice(0,10);
        const relevantCycles = cycles.filter((cycle:any) => cycle.biofloc_cost_detail_valid === true || (cycle.lot?.fecha_siembra && cycle.lot.fecha_siembra <= periodEnd));
        const hasMonthlyCosts = relevantCycles.every((cycle:any) => typeof cycle.biofloc_cost_to_month === "string");
        const complete = hasMonthlyCosts && unassigned.length === 0 && relevantCycles.every((cycle:any) => cycle.monthly?.result_complete === true);
        const amount = relevantCycles.reduce((sum:number,cycle:any) => sum + Number(cycle.biofloc_cost_to_month ?? 0),0);
        const reason = unassigned.length ? "Hay gastos productivos sin asignar." : relevantCycles.find((cycle:any)=>cycle.monthly?.result_complete===false)?.monthly?.result_unavailable_reason;
        if (!cancelled) setMonthlyBioflocCosts({amount,complete,reason});
      })
      .catch(reason => {
        if (!cancelled) setMonthlyBioflocCosts({amount:0,complete:false,reason:reason instanceof Error?reason.message:"No fue posible conciliar los costos de producción."});
      });
    return () => { cancelled = true; };
  }, [token, reportYear, reportMonth]);

  useEffect(() => {
    if (!token) { setMonthlyTrend([]); return; }
    setMonthlyTrend([]);
    let cancelled = false;
    const endMonth = `${reportYear}-${String(reportMonth).padStart(2,"0")}`;
    fetch(`${import.meta.env.VITE_API_URL}/api/v1/finance/trend?end_month=${endMonth}`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then(async response => {
        if (!response.ok) throw new Error("No fue posible cargar el historial mensual.");
        return response.json() as Promise<{periods:{month:string;income:string;expense:string}[]}>;
      })
      .then(data => {
        const rows = data.periods.map(period => {
          const [year, month] = period.month.split("-").map(Number);
          const monthDate = new Date(Date.UTC(year, month - 1, 1));
          return {
            label: new Intl.DateTimeFormat("es-CO", { month: "short", timeZone: "UTC" }).format(monthDate),
            income: Number(period.income),
            expense: Number(period.expense),
          };
        });
        if (!cancelled) setMonthlyTrend(rows);
      })
      .catch(() => { if (!cancelled) setMonthlyTrend([]); });
    return () => { cancelled = true; };
  }, [token, reportYear, reportMonth]);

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
          {active === "Ciclos productivos" ? <BioflocCyclesPage token={token ?? ""} /> : active === "Ventas" ? <SimpleFinancePage token={token ?? ""} salesOnly /> : active === "Movimientos" ? <SimpleFinancePage token={token ?? ""} /> : active === "Registrar gasto compartido" ? <SimpleFinancePage token={token ?? ""} openSharedExpense /> : active === "Cuentas por cobrar" ? <SimpleFinancePage token={token ?? ""} filter="INCOME" /> : active === "Cuentas por pagar" ? <SimpleFinancePage token={token ?? ""} filter="EXPENSE" /> : active === "Caja y bancos" ? <SimpleCashPage token={token ?? ""} /> : active === "Gastos compartidos" ? <SharedExpensesPage token={token ?? ""} onRegister={()=>setActive("Registrar gasto compartido")} /> : active === "Terceros" ? <ThirdPartiesPage token={token ?? ""} /> : active === "Presupuestos" ? <SimpleBudgetsPage token={token ?? ""} /> : active === "Préstamos" ? <SimpleLoansPage token={token ?? ""} /> : active === "Informes financieros" ? <SimpleReportsPage token={token ?? ""} /> : active !== "Resumen" ? (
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
              <p className="subtitle">Una visión clara del dinero y el rendimiento de tu operación piscícola.</p>
            </div>
            <span className="date-filter">{periodLabel}</span>
          </div>

          <div className="notice">
            <div className="notice-icon"><Fish size={19} /></div>
            <div><strong>{apiStatus === "online" ? "La plataforma está conectada a su base de datos." : "Estamos preparando tu espacio financiero."}</strong><p>{apiStatus === "online" ? "La API y Neon responden correctamente. No se han creado movimientos ni saldos ficticios." : "La conexión con la API todavía no está disponible. Tus datos financieros se mostrarán cuando se registren en el sistema."}</p></div>
            <span className="notice-tag">CONFIGURACIÓN INICIAL</span>
          </div>

          <div className="section-heading"><div><h2>Vista general</h2><p>Indicadores del periodo seleccionado</p></div><span className="period-label">{dashboard && (Number(dashboard.income_recognized)>0 || Number(dashboard.expenses_recognized)>0 || monthlyBioflocCosts.amount>0 || dashboard.cash_balances.some(account=>Number(account.balance)!==0)) ? "ACTIVIDAD REGISTRADA" : "SIN ACTIVIDAD EN EL PERIODO"}</span></div>

          <div className="metrics-grid">
            {[
              { title: "Ingresos del periodo", value: dashboard ? formatCOP(dashboard.income_recognized) : "—", hint: "Ingresos registrados", icon: ArrowDownLeft, kind: "mint" },
              { title: "Egresos del periodo", value: dashboard ? monthlyBioflocCosts.complete ? formatCOP(dashboardExpenses) : "Pendiente" : "—", hint: monthlyBioflocCosts.complete ? "Gastos AquaConta + consumo Biofloc conciliado" : "Pendiente de conciliar costos productivos", icon: ArrowUpRight, kind: "rose" },
              { title: "Dinero disponible", value: dashboard ? formatCOP(dashboard.cash_balances.reduce((sum,account) => sum + Number(account.balance),0)) : "—", hint: "Saldo real de caja y banco", icon: Wallet, kind: "blue" },
              { title: "Resultado del periodo", value: dashboard ? monthlyBioflocCosts.complete ? formatCOP(dashboardIncome-dashboardExpenses) : "Pendiente" : "—", hint: monthlyBioflocCosts.complete ? "Ingresos menos costos y gastos conciliados" : (monthlyBioflocCosts.reason ?? "Pendiente de conciliar costos productivos"), icon: BarChart3, kind: "gold" },
              { title: "Por cobrar", value: dashboard ? formatCOP(dashboard.receivable) : "—", hint: "Cartera pendiente de recaudo", icon: ArrowDownLeft, kind: "blue" },
              { title: "Por pagar", value: dashboard ? formatCOP(dashboard.payable) : "—", hint: "Obligaciones pendientes de pago", icon: ArrowUpRight, kind: "rose" },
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
              <div className="panel-heading"><div><h2>Registro financiero mensual</h2><p>Ingresos y gastos registrados en AquaConta</p></div><span className="muted-select">Últimos 12 meses</span></div>
              <div className="monthly-trend" aria-label="Ingresos y egresos de los últimos doce meses">
                {monthlyTrend.length===0 ? <div className="empty-chart"><div className="chart-art"><BarChart3 size={27}/></div><strong>Sin historial mensual disponible</strong><p>El gráfico aparecerá cuando la API pueda consultar los periodos financieros.</p></div> : <>
                  <div className="trend-legend"><span><i className="trend-income"/>Ingresos</span><span><i className="trend-expense"/>Egresos</span></div>
                  <div className="trend-bars">{monthlyTrend.map((item,index)=>{
                    const maximum=Math.max(1,...monthlyTrend.flatMap(row=>[row.income,row.expense]));
                    const incomeHeight=Math.max(2,item.income/maximum*100);
                    const expenseHeight=Math.max(2,item.expense/maximum*100);
                    return <div className="trend-month" key={index} title={`${item.label}: ingresos ${formatCOP(item.income)} · egresos ${formatCOP(item.expense)}`}>
                      <div className="trend-columns"><span className="trend-bar income" style={{height:`${incomeHeight}%`}}/><span className="trend-bar expense" style={{height:`${expenseHeight}%`}}/></div>
                      <small>{item.label}</small>
                    </div>;
                  })}</div>
                  <p className="trend-caption">Ingresos y gastos registrados en AquaConta; los costos directos Biofloc se incorporan al resultado del periodo.</p>
                </>}
              </div>
            </section>
            <section className="panel balance-panel">
              <div className="panel-heading"><div><h2>Disponibilidad</h2><p>Saldos de efectivo y bancos</p></div><Wallet size={18} className="panel-icon" /></div>
              <div className="balance-total"><span>Disponible</span><strong>{dashboard?.cash_balances.length ? formatCOP(dashboard.cash_balances.reduce((sum,account) => sum + Number(account.balance),0)) : formatCOP(0)} <small>COP</small></strong></div>
              <div className="balance-row"><span><i className="balance-dot cash" />Caja</span><strong>{dashboard?.cash_balances.filter(a => a.cash_location === "CASH").map(a => formatCOP(a.balance)).join(" · ") || formatCOP(0)}</strong></div>
              <div className="balance-row"><span><i className="balance-dot bank" />Bancos</span><strong>{dashboard?.cash_balances.filter(a => a.cash_location === "BANK").map(a => formatCOP(a.balance)).join(" · ") || formatCOP(0)}</strong></div>
              <div className="balance-foot">Saldos iniciales más movimientos reales registrados.</div>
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