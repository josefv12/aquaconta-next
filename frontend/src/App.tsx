import {
  Activity,
  ArrowDownLeft,
  ArrowUpRight,
  BadgeDollarSign,
  BarChart3,
  BookOpen,
  ChevronDown,
  CircleHelp,
  Command,
  CreditCard,
  Fish,
  LayoutDashboard,
  Menu,
  Search,
  Settings,
  Wallet,
} from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

const navigation = [
  {
    label: "GENERAL",
    items: [{ name: "Resumen", icon: LayoutDashboard }, { name: "Ciclos productivos", icon: Fish }],
  },
  {
    label: "FINANZAS",
    items: [
      { name: "Movimientos", icon: Activity },
      { name: "Cuentas por cobrar", icon: ArrowDownLeft },
      { name: "Cuentas por pagar", icon: ArrowUpRight },
      { name: "Caja y bancos", icon: Wallet },
      { name: "Préstamos", icon: CreditCard },
    ],
  },
  {
    label: "CONTABILIDAD",
    items: [{ name: "Comprobantes", icon: BookOpen }, { name: "Plan de cuentas", icon: Command }],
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

function AccountTemplatePage() {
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
      if (!response.ok) throw new Error(data.detail ?? "No fue posible iniciar sesión.");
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
            <label>Código de configuración<input value={bootstrapToken} onChange={e => setBootstrapToken(e.target.value)} placeholder="Código inicial de un solo uso" minLength={20} required /></label>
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


type LedgerAccount = { id: string; code: string; name: string; nature: string; allow_posting: boolean };
type VoucherRow = {
  id: string; voucher_number: number; voucher_type: string; voucher_date: string;
  description: string; status: string; total_amount: string; line_count: number;
};
type VoucherLineDraft = { account_id: string; debit: string; credit: string; description: string };

function VouchersPage({ token }: { token: string }) {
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
    { account_id: "", debit: "", credit: "0", description: "" },
    { account_id: "", debit: "0", credit: "", description: "" },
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
          })),
        }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail ?? "No fue posible guardar el comprobante.");
      setSuccess(`Comprobante No. ${data.voucher.voucher_number} contabilizado correctamente.`);
      setDescription("");
      setLines([
        { account_id: "", debit: "", credit: "0", description: "" },
        { account_id: "", debit: "0", credit: "", description: "" },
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
              {lines.length > 2 && <button type="button" className="remove-line" onClick={() => setLines(current => current.filter((_,i) => i !== index))} aria-label="Quitar línea">×</button>}
            </div>)}
          </div>
          <div className="voucher-form-actions">
            <button type="button" className="secondary-action" onClick={() => setLines(current => [...current,{account_id:"",debit:"0",credit:"",description:""}])}>+ Agregar línea</button>
            <div className="voucher-totals"><span>Débitos <strong>{currency(totalDebit)}</strong></span><span>Créditos <strong>{currency(totalCredit)}</strong></span><span className={balanced ? "balanced" : "unbalanced"}>{balanced ? "Cuadrado" : "Sin cuadrar"}</span></div>
            <button className="primary-action" type="submit" disabled={saving || !balanced || lines.some(line => !line.account_id)}>{saving ? "Guardando…" : "Contabilizar comprobante"}</button>
          </div>
        </form>
      </section>}
      <section className="panel vouchers-list-panel">
        <div className="panel-heading"><div><h2>Historial de comprobantes</h2><p>Movimientos contabilizados en tu empresa</p></div><span className="period-label">{vouchers.length} REGISTROS</span></div>
        {loading ? <div className="table-empty">Cargando comprobantes…</div> : vouchers.length === 0 ? <div className="table-empty"><BookOpen size={24}/><strong>No hay comprobantes registrados</strong><p>Al registrar tu primera operación aparecerá aquí.</p></div> : <div className="voucher-table-wrap"><table className="template-table voucher-table"><thead><tr><th>Número</th><th>Fecha</th><th>Tipo</th><th>Concepto</th><th>Líneas</th><th>Valor</th><th>Estado</th></tr></thead><tbody>{vouchers.map(voucher => <tr key={voucher.id}><td className="account-code">#{voucher.voucher_number}</td><td>{new Date(`${voucher.voucher_date}T12:00:00`).toLocaleDateString("es-CO")}</td><td>{voucher.voucher_type}</td><td>{voucher.description}</td><td>{voucher.line_count}</td><td>{currency(voucher.total_amount)}</td><td><span className="posted-tag">Contabilizado</span></td></tr>)}</tbody></table></div>}
      </section>
    </section>
  );
}

function App() {
  const [active, setActive] = useState("Resumen");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [apiStatus, setApiStatus] = useState<"loading" | "online" | "offline">("loading");
  const [token, setToken] = useState<string | null>(() => window.localStorage.getItem("aquaconta_token"));
  const [session, setSession] = useState<AuthSession | null>(null);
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

  if (!session) return <AuthPage onAuthenticated={handleAuthenticated} />;

  const periodLabel = new Intl.DateTimeFormat("es-CO", { month: "long", year: "numeric", timeZone: "America/Bogota" }).format(new Date());

  return (
    <div className="app-shell">
      <aside className={`sidebar ${sidebarOpen ? "sidebar-open" : ""}`}>
        <div className="brand">
          <div className="brand-mark"><Fish size={21} strokeWidth={2.2} /></div>
          <div><strong>aqua<span>conta</span></strong><small>FINANZAS PISCÍCOLAS</small></div>
        </div>
        <button className="business-switch">
          <span className="business-avatar">{session.business.name.trim().split(/\\s+/).slice(0,2).map(x => x[0]).join("").toUpperCase()}</span>
          <span className="business-copy"><strong>{session.business.name}</strong><small>Cuenta empresarial</small></span>
          <ChevronDown size={15} />
        </button>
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
          <button className="nav-item"><Settings size={17} /> <span>Configuración</span></button>
          <button className="nav-item"><CircleHelp size={17} /> <span>Centro de ayuda</span></button>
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
            <div className="search"><Search size={16} /><span>Buscar en AquaConta</span><kbd>⌘ K</kbd></div>
            <button className="icon-button" aria-label="Actividad"><Activity size={18} /></button>
            <button className="top-avatar" onClick={logout} title="Cerrar sesión"> {session.user.full_name.split(" ").slice(0,2).map(x => x[0]).join("").toUpperCase()} </button>
          </div>
        </header>

        <div className="content">
          {active === "Plan de cuentas" ? <AccountTemplatePage /> : (active === "Comprobantes" || active === "Movimientos") ? <VouchersPage token={token ?? ""} /> : active !== "Resumen" ? (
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
            <button className="date-filter">{periodLabel} <ChevronDown size={15} /></button>
          </div>

          <div className="notice">
            <div className="notice-icon"><Fish size={19} /></div>
            <div><strong>{apiStatus === "online" ? "La plataforma está conectada a su base de datos." : "Estamos preparando tu espacio financiero."}</strong><p>{apiStatus === "online" ? "La API y Neon responden correctamente. No se han creado movimientos ni saldos ficticios." : "La conexión con la API todavía no está disponible. Tus datos financieros se mostrarán cuando se registren en el sistema."}</p></div>
            <span className="notice-tag">CONFIGURACIÓN INICIAL</span>
          </div>

          <div className="section-heading"><div><h2>Vista general</h2><p>Indicadores del periodo seleccionado</p></div><span className="period-label">SIN MOVIMIENTOS REGISTRADOS</span></div>

          <div className="metrics-grid">
            {[
              { title: "Ingresos del periodo", value: "—", hint: "Sin datos registrados", icon: ArrowDownLeft, kind: "mint" },
              { title: "Egresos del periodo", value: "—", hint: "Sin datos registrados", icon: ArrowUpRight, kind: "rose" },
              { title: "Flujo neto de caja", value: "—", hint: "Se calcula con movimientos reales", icon: Wallet, kind: "blue" },
              { title: "Resultado del periodo", value: "—", hint: "Se calcula con causación contable", icon: BarChart3, kind: "gold" },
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
              <div className="panel-heading"><div><h2>Movimiento de dinero</h2><p>Comportamiento mensual de ingresos y egresos</p></div><button className="muted-select">Este año <ChevronDown size={14} /></button></div>
              <div className="empty-chart">
                <div className="chart-art"><BarChart3 size={27} /></div>
                <strong>Aún no hay movimientos</strong>
                <p>Cuando registres ingresos y egresos, aquí verás su evolución.</p>
              </div>
            </section>
            <section className="panel balance-panel">
              <div className="panel-heading"><div><h2>Disponibilidad</h2><p>Saldos de efectivo y bancos</p></div><Wallet size={18} className="panel-icon" /></div>
              <div className="balance-total"><span>Disponible</span><strong>— <small>COP</small></strong></div>
              <div className="balance-row"><span><i className="balance-dot cash" />Caja</span><strong>—</strong></div>
              <div className="balance-row"><span><i className="balance-dot bank" />Bancos</span><strong>—</strong></div>
              <div className="balance-foot">Los saldos aparecerán al configurar tus cuentas financieras.</div>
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
