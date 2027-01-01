from __future__ import annotations

import calendar
import hmac
import logging
import math
import httpx
import os
import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Literal
from uuid import UUID, uuid4, uuid5
from zoneinfo import ZoneInfo

import bcrypt
import jwt
import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, model_validator
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from app.domain.accounting import cycles_active_for_expense, split_amount_equally

logger = logging.getLogger(__name__)

app = FastAPI(
    title="AquaConta Next API",
    version="0.3.0",
    description="API de gestión financiera simple para empresas piscícolas.",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://aquaconta-next-web-v2.onrender.com"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    response.headers.setdefault("X-Permitted-Cross-Domain-Policies", "none")
    # Financial and authentication responses must not be cached by browsers or proxies.
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
    return response


bearer = HTTPBearer(auto_error=False)


class SetupRequest(BaseModel):
    bootstrap_token: str = Field(min_length=20, max_length=200)
    business_name: str = Field(min_length=2, max_length=160)
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=12, max_length=72)


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=1, max_length=72)


def _biofloc_detail_local_date(value: Any) -> date:
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    bogota = ZoneInfo("America/Bogota")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=bogota)
    return parsed.astimezone(bogota).date()


def database_url() -> str:
    value = os.getenv("DATABASE_URL")
    if not value:
        raise HTTPException(status_code=503, detail="Database is not configured")
    return value


def jwt_secret() -> str:
    value = os.getenv("JWT_SECRET")
    if not value or len(value) < 48:
        raise HTTPException(status_code=503, detail="Authentication is not configured")
    return value


def issue_token(user_id: UUID, business_id: UUID, role: str) -> str:
    now = datetime.now(ZoneInfo("UTC"))
    ttl = int(os.getenv("AUTH_TOKEN_TTL_MINUTES", "720"))
    payload = {
        "sub": str(user_id),
        "business_id": str(business_id),
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=ttl),
    }
    return jwt.encode(payload, jwt_secret(), algorithm="HS256")


def current_identity(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> dict[str, str]:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        payload = jwt.decode(credentials.credentials, jwt_secret(), algorithms=["HS256"])
        user_id = str(UUID(payload["sub"]))
        business_id = str(UUID(payload["business_id"]))
    except (jwt.InvalidTokenError, KeyError, ValueError) as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired session") from exc
    # Re-check membership and current role on every request so disabled users
    # or changed memberships do not retain access until the JWT expires.
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """SELECT m.role
                       FROM app_users u
                       JOIN business_memberships m ON m.user_id=u.id
                       JOIN businesses b ON b.id=m.business_id
                       WHERE u.id=%s AND b.id=%s AND u.is_active=TRUE""",
                    (user_id,business_id),
                )
                membership=cursor.fetchone()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="Could not validate active business membership") from exc
    if not membership:
        raise HTTPException(status_code=401,detail="User is not an active member of this business")
    return {"user_id":user_id,"business_id":business_id,"role":str(membership["role"])}


def validate_email(email: str) -> str:
    normalized = email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized):
        raise HTTPException(status_code=422, detail="Enter a valid email address")
    return normalized


def select_business_membership(memberships: list[dict[str, Any]]) -> dict[str, Any]:
    if not memberships:
        raise HTTPException(status_code=401, detail="Email or password is incorrect")
    if len(memberships)>1:
        raise HTTPException(
            status_code=409,
            detail="AquaConta está configurada para una sola empresa por instalación. Revisa las membresías antes de iniciar sesión.",
        )
    return memberships[0]


@app.get("/", tags=["system"])
def root() -> dict[str, str]:
    return {"name": "AquaConta Next API", "docs": "/api/docs", "health": "/api/v1/health"}


@app.get("/api/v1/health", tags=["system"])
def health() -> dict[str, str]:
    try:
        with psycopg.connect(database_url(), connect_timeout=8) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT current_database()")
                database_name = cursor.fetchone()[0]
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Database connection unavailable") from exc
    return {
        "status": "ok",
        "service": "aquaconta-next-api",
        "version": "0.3.0",
        "database": database_name,
    }


@app.get("/api/v1/auth/setup-status", tags=["authentication"])
def setup_status() -> dict[str, bool]:
    try:
        with psycopg.connect(database_url(), connect_timeout=8) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT EXISTS(SELECT 1 FROM businesses)")
                configured = cursor.fetchone()[0]
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Could not read initial setup status") from exc
    return {"setup_required": not configured}


@app.post("/api/v1/auth/setup", tags=["authentication"])
def setup_owner(request: SetupRequest) -> dict[str, Any]:
    expected_token = os.getenv("AQUACONTA_BOOTSTRAP_TOKEN", "")
    if not expected_token or not hmac.compare_digest(request.bootstrap_token, expected_token):
        raise HTTPException(status_code=403, detail="Invalid initial setup code")

    email = validate_email(request.email)
    password_bytes = request.password.encode("utf-8")
    if len(password_bytes) > 72:
        raise HTTPException(status_code=422, detail="Password is too long")

    password_hash = bcrypt.hashpw(password_bytes, bcrypt.gensalt(rounds=12)).decode("utf-8")
    business_name = request.business_name.strip()
    full_name = request.full_name.strip()
    if not business_name or not full_name:
        raise HTTPException(status_code=422, detail="Business and owner names are required")

    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(hashtext('aquaconta-initial-owner'))")
                cursor.execute("SELECT EXISTS(SELECT 1 FROM businesses)")
                if cursor.fetchone()["exists"]:
                    raise HTTPException(status_code=409, detail="Initial setup has already been completed")

                cursor.execute(
                    """
                    INSERT INTO app_users(external_auth_id,email,full_name,password_hash)
                    VALUES (%s,%s,%s,%s) RETURNING id
                    """,
                    (f"local:{email}", email, full_name, password_hash),
                )
                user_id = cursor.fetchone()["id"]
                cursor.execute("SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)", (str(user_id),str(uuid4())))

                cursor.execute(
                    "INSERT INTO businesses(name,currency,timezone) VALUES (%s,'COP','America/Bogota') RETURNING id",
                    (business_name,),
                )
                business_id = cursor.fetchone()["id"]

                cursor.execute(
                    "INSERT INTO business_memberships(business_id,user_id,role) VALUES (%s,%s,'OWNER')",
                    (business_id, user_id),
                )

                # The simple financial model creates no accounting chart, account codes or double-entry setup.

    except psycopg.errors.UniqueViolation as exc:
        raise HTTPException(status_code=409, detail="Ya existe un usuario con ese correo electrónico") from exc
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Could not complete initial setup") from exc

    token = issue_token(user_id, business_id, "OWNER")
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": str(user_id), "full_name": full_name, "email": email, "role": "OWNER"},
        "business": {"id": str(business_id), "name": business_name, "currency": "COP", "timezone": "America/Bogota"},
    }


@app.post("/api/v1/auth/login", tags=["authentication"])
def login(request: LoginRequest, http_request: Request) -> dict[str, Any]:
    email = validate_email(request.email)
    client_ip = http_request.client.host if http_request.client else "unknown"
    secret = jwt_secret().encode("utf-8")
    email_hash = hmac.new(secret, f"login-email:{email}".encode("utf-8"), "sha256").hexdigest()
    client_hash = hmac.new(secret, f"login-client:{client_ip}".encode("utf-8"), "sha256").hexdigest()
    password_bytes = request.password.encode("utf-8")
    memberships: list[dict[str, Any]] = []
    invalid_credentials = False
    retry_after: int | None = None

    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                # Serialize attempts for one account so parallel requests cannot
                # race past the threshold. The limiter is shared by all API instances.
                cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (email_hash,))
                cursor.execute("DELETE FROM auth_login_attempts WHERE attempted_at < NOW() - INTERVAL '1 day'")
                cursor.execute(
                    """
                    SELECT
                        COUNT(*) FILTER (
                            WHERE attempted_at > NOW() - INTERVAL '15 minutes'
                        ) AS email_failures,
                        COUNT(*) FILTER (
                            WHERE client_hash=%s
                              AND attempted_at > NOW() - INTERVAL '15 minutes'
                        ) AS client_failures,
                        EXTRACT(EPOCH FROM (
                            NOW() - MIN(attempted_at) FILTER (
                                WHERE attempted_at > NOW() - INTERVAL '15 minutes'
                            )
                        )) AS oldest_email_age,
                        EXTRACT(EPOCH FROM (
                            NOW() - MIN(attempted_at) FILTER (
                                WHERE client_hash=%s
                                  AND attempted_at > NOW() - INTERVAL '15 minutes'
                            )
                        )) AS oldest_client_age
                    FROM auth_login_attempts
                    WHERE email_hash=%s
                    """,
                    (client_hash, client_hash, email_hash),
                )
                rate = cursor.fetchone()
                email_failures = int(rate["email_failures"] or 0)
                client_failures = int(rate["client_failures"] or 0)
                if email_failures >= 10 or client_failures >= 5:
                    age = rate["oldest_email_age"] if email_failures >= 10 else rate["oldest_client_age"]
                    retry_after = max(1, math.ceil(900 - float(age or 0)))
                else:
                    cursor.execute(
                        """
                        SELECT u.id,u.full_name,u.email,u.password_hash,u.is_active,
                               m.business_id,m.role,b.name AS business_name
                        FROM app_users u
                        JOIN business_memberships m ON m.user_id=u.id
                        JOIN businesses b ON b.id=m.business_id
                        WHERE lower(u.email)=%s
                        ORDER BY CASE WHEN m.role='OWNER' THEN 0 ELSE 1 END,b.name
                        """,
                        (email,),
                    )
                    memberships = cursor.fetchall()

                    user = memberships[0] if memberships else None
                    password_matches = False
                    if user and user["password_hash"] and len(password_bytes) <= 72:
                        password_matches = bcrypt.checkpw(
                            password_bytes, user["password_hash"].encode("utf-8")
                        )
                    invalid_credentials = (
                        not user
                        or not user["is_active"]
                        or not user["password_hash"]
                        or not password_matches
                    )
                    if invalid_credentials:
                        cursor.execute(
                            """
                            INSERT INTO auth_login_attempts(email_hash,client_hash)
                            VALUES (%s,%s)
                            """,
                            (email_hash, client_hash),
                        )
                    else:
                        # A successful password verification resets the account's
                        # failed-attempt window, including attempts from other clients.
                        cursor.execute(
                            "DELETE FROM auth_login_attempts WHERE email_hash=%s",
                            (email_hash,),
                        )
    except psycopg.Error as exc:
        logger.exception("Login authentication storage failed")
        raise HTTPException(status_code=503, detail="Could not access account records") from exc

    if retry_after is not None:
        raise HTTPException(
            status_code=429,
            detail="Demasiados intentos de acceso. Intenta nuevamente más tarde.",
            headers={"Retry-After": str(retry_after)},
        )
    if invalid_credentials:
        raise HTTPException(status_code=401, detail="Email or password is incorrect")

    user = select_business_membership(memberships)

    token = issue_token(user["id"], user["business_id"], user["role"])
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": str(user["id"]), "full_name": user["full_name"], "email": user["email"], "role": user["role"]},
        "business": {"id": str(user["business_id"]), "name": user["business_name"], "currency": "COP", "timezone": "America/Bogota"},
    }

@app.get("/api/v1/auth/me", tags=["authentication"])
def get_me(identity: dict[str, str] = Depends(current_identity)) -> dict[str, Any]:
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT u.id,u.full_name,u.email,m.role,b.id AS business_id,b.name AS business_name
                    FROM app_users u
                    JOIN business_memberships m ON m.user_id=u.id
                    JOIN businesses b ON b.id=m.business_id
                    WHERE u.id=%s AND b.id=%s AND u.is_active=TRUE
                    """,
                    (identity["user_id"], identity["business_id"]),
                )
                row = cursor.fetchone()

    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Could not access account records") from exc
    if not row:
        raise HTTPException(status_code=401, detail="User is not an active member of this business")
    return {
        "user": {"id": str(row["id"]), "full_name": row["full_name"], "email": row["email"], "role": row["role"]},
        "business": {"id": str(row["business_id"]), "name": row["business_name"], "currency": "COP", "timezone": "America/Bogota"},
    }


class ThirdPartyRequest(BaseModel):
    party_type: Literal["CUSTOMER", "SUPPLIER", "BOTH", "OTHER"]
    legal_name: str = Field(min_length=2, max_length=180)
    document_type: str | None = Field(default=None, max_length=20)
    document_number: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=40)


class FinancialDocumentRequest(BaseModel):
    document_type: Literal["RECEIVABLE", "PAYABLE"]
    third_party_id: UUID
    counterpart_account_id: UUID
    issue_date: date
    due_date: date | None = None
    description: str = Field(min_length=3, max_length=240)
    amount: Decimal
    document_number: str | None = Field(default=None, max_length=80)
    cycle_external_id: str | None = Field(default=None, max_length=100)


class PaymentApplicationRequest(BaseModel):
    financial_document_id: UUID
    applied_amount: Decimal






class LoanRequest(BaseModel):
    lender_name: str = Field(min_length=2,max_length=180)
    description: str = Field(min_length=3,max_length=240)
    principal_amount: Decimal = Field(gt=0)
    annual_interest_rate: Decimal = Field(default=Decimal("0"),ge=0,le=100)
    start_date: date
    term_months: int = Field(ge=1,le=360)
    cash_account_id: UUID
    third_party_id: UUID | None = None


class LoanInstallmentPaymentRequest(BaseModel):
    cash_account_id: UUID
    payment_date: date
    amount: Decimal = Field(gt=0)
    reference: str | None = Field(default=None,max_length=100)
    description: str | None = Field(default=None,max_length=240)


def add_calendar_months(value:date,months:int)->date:
    index=value.month-1+months
    year=value.year+index//12
    month=index%12+1
    day=min(value.day,calendar.monthrange(year,month)[1])
    return date(year,month,day)


class BudgetLineRequest(BaseModel):
    account_id: UUID
    month: int = Field(ge=1,le=12)
    amount: Decimal = Field(ge=0)
    cycle_external_id: str | None = Field(default=None,max_length=100)


class BudgetRequest(BaseModel):
    name: str = Field(min_length=2,max_length=160)
    year: int = Field(ge=2000,le=2200)
    lines: list[BudgetLineRequest] = Field(min_length=1,max_length=500)


class ManualExpenseAllocationItem(BaseModel):
    cycle_external_id: str = Field(min_length=1,max_length=100)
    amount: Decimal = Field(gt=0)


class ManualExpenseAllocationRequest(BaseModel):
    allocations: list[ManualExpenseAllocationItem] = Field(min_length=1,max_length=100)


class SharedExpenseCorrectionRequest(BaseModel):
    category_id: UUID
    description: str = Field(min_length=3, max_length=240)
    amount: Decimal = Field(gt=0, le=Decimal("9999999999999999"))
    transaction_date: date
    third_party_name: str | None = Field(default=None, max_length=180)
    cash_location: Literal["CASH", "BANK"]


class PaymentRequest(BaseModel):
    payment_type: Literal["COLLECTION", "DISBURSEMENT"]
    cash_account_id: UUID
    payment_date: date
    amount: Decimal
    applications: list[PaymentApplicationRequest] = Field(min_length=1, max_length=100)
    third_party_id: UUID | None = None
    reference: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=240)


def require_write_role(identity: dict[str, str]) -> None:
    if identity["role"] not in {"OWNER", "ADMIN", "ACCOUNTANT"}:
        raise HTTPException(status_code=403, detail="Your role cannot create financial records")


def legacy_finance_disabled(identity: dict[str,str] = Depends(current_identity)) -> None:
    raise HTTPException(
        status_code=410,
        detail="Este endpoint financiero anterior fue retirado. Utiliza los endpoints /api/v1/finance actuales.",
    )


def quantized_money(value: Decimal) -> Decimal:
    try:
        amount = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, AttributeError) as exc:
        raise HTTPException(status_code=422, detail="Invalid monetary amount") from exc
    if amount < 0:
        raise HTTPException(status_code=422, detail="Amounts cannot be negative")
    return amount


@app.get("/api/v1/third-parties", tags=["finance"])
def list_third_parties(identity: dict[str, str] = Depends(current_identity)) -> dict[str, Any]:
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id,party_type,legal_name,document_type,document_number,email,phone,is_active
                    FROM third_parties WHERE business_id=%s
                    ORDER BY legal_name
                    """,
                    (identity["business_id"],),
                )
                rows = cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Could not load third parties") from exc
    return {"third_parties": rows}


@app.post("/api/v1/third-parties", tags=["finance"], status_code=201)
def create_third_party(
    request: ThirdPartyRequest,
    identity: dict[str, str] = Depends(current_identity),
) -> dict[str, Any]:
    require_write_role(identity)
    name = request.legal_name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Third-party name is required")
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)", (identity["user_id"],str(uuid4())))
                cursor.execute(
                    """
                    INSERT INTO third_parties(
                      business_id,party_type,legal_name,document_type,document_number,email,phone
                    )
                    VALUES (%s,%s,%s,%s,%s,%s,%s)
                    RETURNING id,party_type,legal_name,document_type,document_number,email,phone,is_active
                    """,
                    (
                        identity["business_id"], request.party_type, name,
                        request.document_type, request.document_number,
                        request.email.strip().lower() if request.email else None,
                        request.phone.strip() if request.phone else None,
                    ),
                )
                row = cursor.fetchone()
    except psycopg.errors.UniqueViolation as exc:
        raise HTTPException(status_code=409, detail="A third party with this document already exists") from exc
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Could not create third party") from exc
    return {"third_party": row}


@app.get("/api/v1/financial-documents", tags=["finance"],include_in_schema=False,deprecated=True,dependencies=[Depends(legacy_finance_disabled)])
def list_financial_documents(
    document_type: Literal["RECEIVABLE", "PAYABLE"] | None = None,
    status: Literal["OPEN", "PARTIAL", "PAID", "VOID"] | None = None,
    identity: dict[str, str] = Depends(current_identity),
) -> dict[str, Any]:
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT d.id,d.document_type,d.document_number,d.issue_date,d.due_date,
                           d.description,d.original_amount,d.balance_amount,d.status,
                           d.cycle_external_id,t.legal_name AS third_party_name
                    FROM financial_documents d
                    JOIN third_parties t ON t.id=d.third_party_id
                    WHERE d.business_id=%s
                      AND (%s IS NULL OR d.document_type=%s)
                      AND (%s IS NULL OR d.status=%s)
                    ORDER BY d.due_date NULLS LAST,d.issue_date DESC
                    LIMIT 500
                    """,
                    (identity["business_id"],document_type,document_type,status,status),
                )
                rows = cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Could not load financial documents") from exc
    return {"documents": rows}


@app.get("/api/v1/financial-documents/aging", tags=["finance"])
def financial_documents_aging(
    as_of: date | None = None,
    identity: dict[str, str] = Depends(current_identity),
) -> dict[str, Any]:
    """Age open simple-finance receivables/payables using actual dated settlements."""
    cutoff = as_of or datetime.now(ZoneInfo("America/Bogota")).date()
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    WITH open_items AS (
                      SELECT t.id,t.transaction_type,t.due_date,
                             GREATEST(t.amount-COALESCE((
                               SELECT SUM(m.amount)
                               FROM simple_cash_movements m
                               WHERE m.business_id=t.business_id
                                 AND m.transaction_id=t.id
                                 AND m.movement_type=t.transaction_type
                                 AND m.movement_date<=%s
                             ),(
                               SELECT SUM(lp.interest_amount+lp.grace_interest_amount)
                               FROM simple_loan_payments lp
                               JOIN simple_loans l ON l.id=lp.loan_id
                               LEFT JOIN simple_cash_movements reversal
                                 ON reversal.id=lp.reversal_cash_movement_id
                               WHERE l.business_id=t.business_id
                                 AND lp.financial_transaction_id=t.id
                                 AND lp.payment_date<=%s
                                 AND (lp.reversal_cash_movement_id IS NULL OR reversal.movement_date>%s)
                             ),0),0)::numeric(18,2) AS balance
                      FROM financial_transactions t
                      JOIN financial_categories c ON c.id=t.category_id
                      WHERE t.business_id=%s
                        AND t.transaction_type IN ('INCOME','EXPENSE')
                        AND (t.transaction_type<>'INCOME' OR c.name<>'Aportes del propietario')
                        AND t.transaction_date<=%s
                        AND (t.status<>'CANCELLED' OR t.cancelled_at::date>%s)
                    )
                    SELECT transaction_type,
                           CASE
                             WHEN due_date IS NULL THEN 'WITHOUT_DUE_DATE'
                             WHEN due_date >= %s THEN 'NOT_OVERDUE'
                             WHEN due_date >= %s - INTERVAL '30 days' THEN '1_30'
                             WHEN due_date >= %s - INTERVAL '60 days' THEN '31_60'
                             WHEN due_date >= %s - INTERVAL '90 days' THEN '61_90'
                             ELSE 'OVER_90'
                           END AS aging_bucket,
                           COUNT(*)::integer AS document_count,
                           COALESCE(SUM(balance),0)::numeric(18,2) AS balance
                    FROM open_items
                    WHERE balance>0
                    GROUP BY transaction_type,aging_bucket
                    ORDER BY transaction_type,aging_bucket
                    """,
                    (cutoff, cutoff, cutoff, identity["business_id"], cutoff, cutoff, cutoff, cutoff, cutoff, cutoff),
                )
                rows = cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Could not calculate receivables/payables aging") from exc

    buckets = ("NOT_OVERDUE", "1_30", "31_60", "61_90", "OVER_90", "WITHOUT_DUE_DATE")
    result: dict[str, Any] = {}
    for transaction_type, key in (("INCOME", "receivable"), ("EXPENSE", "payable")):
        indexed = {row["aging_bucket"]: row for row in rows if row["transaction_type"] == transaction_type}
        result[key] = {
            bucket: {
                "document_count": int(indexed[bucket]["document_count"]) if bucket in indexed else 0,
                "balance": str(indexed[bucket]["balance"]) if bucket in indexed else "0.00",
            }
            for bucket in buckets
        }
        result[key]["total_balance"] = str(sum(
            (indexed[bucket]["balance"] for bucket in buckets if bucket in indexed),
            Decimal("0.00"),
        ).quantize(Decimal("0.01")))
    return {"as_of": cutoff.isoformat(), **result}


@app.post("/api/v1/financial-documents", tags=["finance"], status_code=201,include_in_schema=False,deprecated=True,dependencies=[Depends(legacy_finance_disabled)])
def create_financial_document(
    request: FinancialDocumentRequest,
    identity: dict[str, str] = Depends(current_identity),
) -> dict[str, Any]:
    require_write_role(identity)
    amount = quantized_money(request.amount)
    if amount <= 0:
        raise HTTPException(status_code=422, detail="Document amount must be greater than zero")
    description = request.description.strip()
    if not description:
        raise HTTPException(status_code=422, detail="Document description is required")
    if request.due_date and request.due_date < request.issue_date:
        raise HTTPException(status_code=422, detail="Due date cannot be earlier than issue date")
    control_code = "1205" if request.document_type == "RECEIVABLE" else "2105"
    voucher_type = "INCOME" if request.document_type == "RECEIVABLE" else "EXPENSE"
    expected_natures = {"INCOME"} if request.document_type == "RECEIVABLE" else {"COST","EXPENSE","ASSET"}

    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)", (identity["user_id"],str(uuid4())))
                cursor.execute(
                    "SELECT id FROM third_parties WHERE id=%s AND business_id=%s AND is_active=TRUE",
                    (request.third_party_id,identity["business_id"]),
                )
                if not cursor.fetchone():
                    raise HTTPException(status_code=422, detail="Third party is inactive or outside this business")
                cursor.execute(
                    """
                    SELECT id,code,nature FROM chart_accounts
                    WHERE business_id=%s AND (code IN ('1205','2105') OR id=%s)
                      AND is_active=TRUE AND allow_posting=TRUE
                    """,
                    (identity["business_id"],request.counterpart_account_id),
                )
                account_rows = cursor.fetchall()
                accounts_by_code = {row["code"]: row for row in account_rows}
                control_account = accounts_by_code.get(control_code)
                counterpart = next((row for row in account_rows if row["id"] == request.counterpart_account_id), None)
                if not control_account or not counterpart or counterpart["code"] in {"1205","2105"}:
                    raise HTTPException(status_code=422, detail="Required financial or counterpart account is unavailable")
                if counterpart["nature"] not in expected_natures:
                    raise HTTPException(status_code=422, detail="Counterpart account has an incompatible accounting nature")

                cursor.execute(
                    """
                    INSERT INTO accounting_periods(business_id,year,month,status)
                    VALUES (%s,%s,%s,'OPEN') ON CONFLICT (business_id,year,month) DO NOTHING
                    """,
                    (identity["business_id"],request.issue_date.year,request.issue_date.month),
                )
                cursor.execute(
                    "SELECT id,status FROM accounting_periods WHERE business_id=%s AND year=%s AND month=%s",
                    (identity["business_id"],request.issue_date.year,request.issue_date.month),
                )
                period = cursor.fetchone()
                if not period or period["status"] != "OPEN":
                    raise HTTPException(status_code=409, detail="The accounting period for this date is closed")

                cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (identity["business_id"],))
                cursor.execute(
                    "SELECT COALESCE(MAX(voucher_number),0)+1 AS next_number FROM vouchers WHERE business_id=%s",
                    (identity["business_id"],),
                )
                voucher_number = cursor.fetchone()["next_number"]
                cursor.execute(
                    """
                    INSERT INTO vouchers(business_id,period_id,voucher_number,voucher_type,voucher_date,
                                         description,status,external_reference,created_by)
                    VALUES (%s,%s,%s,%s,%s,%s,'DRAFT',%s,%s) RETURNING id
                    """,
                    (
                        identity["business_id"],period["id"],voucher_number,voucher_type,
                        request.issue_date,description,request.document_number,identity["user_id"],
                    ),
                )
                voucher_id = cursor.fetchone()["id"]
                debit_account_id = control_account["id"] if request.document_type == "RECEIVABLE" else counterpart["id"]
                credit_account_id = counterpart["id"] if request.document_type == "RECEIVABLE" else control_account["id"]
                cursor.execute(
                    """
                    INSERT INTO journal_lines(voucher_id,line_number,account_id,third_party_id,description,debit,credit,cycle_external_id)
                    VALUES (%s,1,%s,%s,%s,%s,0,%s),(%s,2,%s,%s,%s,0,%s,%s)
                    """,
                    (
                        voucher_id,debit_account_id,request.third_party_id,description,amount,request.cycle_external_id,
                        voucher_id,credit_account_id,request.third_party_id,description,amount,request.cycle_external_id,
                    ),
                )
                cursor.execute("UPDATE vouchers SET status='POSTED' WHERE id=%s", (voucher_id,))
                cursor.execute(
                    """
                    INSERT INTO financial_documents(
                      business_id,document_type,third_party_id,document_number,issue_date,due_date,
                      description,original_amount,balance_amount,status,cycle_external_id
                    )
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'OPEN',%s)
                    RETURNING id
                    """,
                    (
                        identity["business_id"],request.document_type,request.third_party_id,
                        request.document_number,request.issue_date,request.due_date,description,
                        amount,amount,request.cycle_external_id,
                    ),
                )
                document_id = cursor.fetchone()["id"]
    except psycopg.errors.UniqueViolation as exc:
        raise HTTPException(status_code=409, detail="This financial document already exists") from exc
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Could not create financial document") from exc

    return {
        "document": {
            "id": str(document_id),
            "document_type": request.document_type,
            "document_number": request.document_number,
            "issue_date": request.issue_date.isoformat(),
            "description": description,
            "original_amount": str(amount),
            "balance_amount": str(amount),
            "status": "OPEN",
            "voucher_number": voucher_number,
        }
    }


@app.post("/api/v1/payments", tags=["finance"], status_code=201,include_in_schema=False,deprecated=True,dependencies=[Depends(legacy_finance_disabled)])
def create_payment(
    request: PaymentRequest,
    identity: dict[str, str] = Depends(current_identity),
) -> dict[str, Any]:
    require_write_role(identity)
    amount = quantized_money(request.amount)
    if amount <= 0:
        raise HTTPException(status_code=422, detail="Payment amount must be greater than zero")
    if len({item.financial_document_id for item in request.applications}) != len(request.applications):
        raise HTTPException(status_code=422, detail="Each document can only be applied once per payment")
    applications = [(item.financial_document_id,quantized_money(item.applied_amount)) for item in request.applications]
    if any(applied <= 0 for _,applied in applications):
        raise HTTPException(status_code=422, detail="Applied amounts must be greater than zero")
    if sum((applied for _,applied in applications),Decimal("0.00")) != amount:
        raise HTTPException(status_code=422, detail="Applied amounts must equal the payment amount")

    expected_document_type = "RECEIVABLE" if request.payment_type == "COLLECTION" else "PAYABLE"
    voucher_type = "RECEIPT" if request.payment_type == "COLLECTION" else "PAYMENT"

    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)", (identity["user_id"],str(uuid4())))
                cursor.execute(
                    """
                    SELECT id,ledger_account_id FROM cash_accounts
                    WHERE id=%s AND business_id=%s AND is_active=TRUE
                    """,
                    (request.cash_account_id,identity["business_id"]),
                )
                cash_account = cursor.fetchone()
                if not cash_account or not cash_account["ledger_account_id"]:
                    raise HTTPException(status_code=422, detail="Cash or bank account is unavailable")
                cursor.execute(
                    """
                    SELECT id,document_type,third_party_id,balance_amount,status,cycle_external_id
                    FROM financial_documents
                    WHERE business_id=%s AND id=ANY(%s::uuid[])
                    ORDER BY id FOR UPDATE
                    """,
                    (identity["business_id"],[str(doc_id) for doc_id,_ in applications]),
                )
                documents = {row["id"]:row for row in cursor.fetchall()}
                if set(documents) != {doc_id for doc_id,_ in applications}:
                    raise HTTPException(status_code=422, detail="A selected financial document was not found")
                for doc_id,applied in applications:
                    document = documents[doc_id]
                    if document["document_type"] != expected_document_type or document["status"] in {"PAID","VOID"}:
                        raise HTTPException(status_code=422, detail="Payment type does not match an open financial document")
                    if applied > document["balance_amount"]:
                        raise HTTPException(status_code=422, detail="Applied amount exceeds the document balance")

                cursor.execute(
                    """
                    INSERT INTO accounting_periods(business_id,year,month,status)
                    VALUES (%s,%s,%s,'OPEN') ON CONFLICT (business_id,year,month) DO NOTHING
                    """,
                    (identity["business_id"],request.payment_date.year,request.payment_date.month),
                )
                cursor.execute(
                    "SELECT id,status FROM accounting_periods WHERE business_id=%s AND year=%s AND month=%s",
                    (identity["business_id"],request.payment_date.year,request.payment_date.month),
                )
                period = cursor.fetchone()
                if not period or period["status"] != "OPEN":
                    raise HTTPException(status_code=409, detail="The accounting period for this date is closed")

                cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (identity["business_id"],))
                cursor.execute(
                    "SELECT COALESCE(MAX(voucher_number),0)+1 AS next_number FROM vouchers WHERE business_id=%s",
                    (identity["business_id"],),
                )
                voucher_number = cursor.fetchone()["next_number"]
                cursor.execute(
                    """
                    INSERT INTO vouchers(business_id,period_id,voucher_number,voucher_type,voucher_date,
                                         description,status,external_reference,created_by)
                    VALUES (%s,%s,%s,%s,%s,%s,'DRAFT',%s,%s) RETURNING id
                    """,
                    (
                        identity["business_id"],period["id"],voucher_number,voucher_type,
                        request.payment_date,request.description or voucher_type,
                        request.reference,identity["user_id"],
                    ),
                )
                voucher_id = cursor.fetchone()["id"]
                cash_line_number = 1 if request.payment_type == "COLLECTION" else len(applications)+1
                if request.payment_type == "COLLECTION":
                    cursor.execute(
                        """
                        INSERT INTO journal_lines(voucher_id,line_number,account_id,third_party_id,description,debit,credit)
                        VALUES (%s,%s,%s,%s,%s,%s,0)
                        """,
                        (voucher_id,cash_line_number,cash_account["ledger_account_id"],request.third_party_id,request.description,amount),
                    )
                    next_line = 2
                    for doc_id,applied in applications:
                        doc = documents[doc_id]
                        cursor.execute(
                            """
                            INSERT INTO journal_lines(voucher_id,line_number,account_id,third_party_id,description,debit,credit,cycle_external_id)
                            SELECT %s,%s,id,%s,%s,0,%s,%s FROM chart_accounts
                            WHERE business_id=%s AND code='1205' AND is_active=TRUE
                            """,
                            (voucher_id,next_line,doc["third_party_id"],request.description,applied,doc["cycle_external_id"],identity["business_id"]),
                        )
                        next_line += 1
                else:
                    next_line = 1
                    for doc_id,applied in applications:
                        doc = documents[doc_id]
                        cursor.execute(
                            """
                            INSERT INTO journal_lines(voucher_id,line_number,account_id,third_party_id,description,debit,credit,cycle_external_id)
                            SELECT %s,%s,id,%s,%s,%s,0,%s FROM chart_accounts
                            WHERE business_id=%s AND code='2105' AND is_active=TRUE
                            """,
                            (voucher_id,next_line,doc["third_party_id"],request.description,applied,doc["cycle_external_id"],identity["business_id"]),
                        )
                        next_line += 1
                    cursor.execute(
                        """
                        INSERT INTO journal_lines(voucher_id,line_number,account_id,third_party_id,description,debit,credit)
                        VALUES (%s,%s,%s,%s,%s,0,%s)
                        """,
                        (voucher_id,cash_line_number,cash_account["ledger_account_id"],request.third_party_id,request.description,amount),
                    )
                cursor.execute("UPDATE vouchers SET status='POSTED' WHERE id=%s", (voucher_id,))
                cursor.execute(
                    """
                    INSERT INTO payments(business_id,payment_type,cash_account_id,third_party_id,payment_date,amount,reference,description,voucher_id)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
                    """,
                    (
                        identity["business_id"],request.payment_type,request.cash_account_id,
                        request.third_party_id,request.payment_date,amount,request.reference,
                        request.description,voucher_id,
                    ),
                )
                payment_id = cursor.fetchone()["id"]
                for doc_id,applied in applications:
                    cursor.execute(
                        "INSERT INTO payment_applications(payment_id,financial_document_id,applied_amount) VALUES (%s,%s,%s)",
                        (payment_id,doc_id,applied),
                    )
                    cursor.execute(
                        """
                        UPDATE financial_documents
                        SET balance_amount=balance_amount-%s,
                            status=CASE WHEN balance_amount-%s=0 THEN 'PAID' ELSE 'PARTIAL' END,
                            updated_at=now()
                        WHERE id=%s
                        """,
                        (applied,applied,doc_id),
                    )
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Could not register payment") from exc

    return {
        "payment": {
            "id": str(payment_id),
            "payment_type": request.payment_type,
            "payment_date": request.payment_date.isoformat(),
            "amount": str(amount),
            "voucher_number": voucher_number,
            "status": "POSTED",
        }
    }



@app.get("/api/v1/cash-accounts", tags=["finance"],include_in_schema=False,deprecated=True,dependencies=[Depends(legacy_finance_disabled)])
def list_cash_accounts(identity: dict[str, str] = Depends(current_identity)) -> dict[str, Any]:
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id,account_type,name,bank_name,account_reference,currency,ledger_account_id
                    FROM cash_accounts WHERE business_id=%s AND is_active=TRUE
                    ORDER BY account_type,name
                    """,
                    (identity["business_id"],),
                )
                rows = cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Could not load cash and bank accounts") from exc
    return {"cash_accounts": rows}


@app.get("/api/v1/payments", tags=["finance"],include_in_schema=False,deprecated=True,dependencies=[Depends(legacy_finance_disabled)])
def list_payments(
    payment_type: Literal["COLLECTION", "DISBURSEMENT"] | None = None,
    identity: dict[str, str] = Depends(current_identity),
) -> dict[str, Any]:
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT p.id,p.payment_type,p.payment_date,p.amount,p.reference,p.description,
                           ca.name AS cash_account_name,t.legal_name AS third_party_name,
                           v.voucher_number
                    FROM payments p
                    JOIN cash_accounts ca ON ca.id=p.cash_account_id
                    LEFT JOIN third_parties t ON t.id=p.third_party_id
                    LEFT JOIN vouchers v ON v.id=p.voucher_id
                    WHERE p.business_id=%s AND (%s IS NULL OR p.payment_type=%s)
                    ORDER BY p.payment_date DESC,p.created_at DESC
                    LIMIT 500
                    """,
                    (identity["business_id"],payment_type,payment_type),
                )
                rows = cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Could not load payment history") from exc
    return {"payments": rows}



@app.get("/api/v1/reports/dashboard", tags=["reports"],include_in_schema=False,deprecated=True,dependencies=[Depends(legacy_finance_disabled)])
def dashboard_report(
    year: int,
    month: int,
    identity: dict[str, str] = Depends(current_identity),
) -> dict[str, Any]:
    """Summarize operational finance records, not the separate journal ledger."""
    if not 2000 <= year <= 2200 or not 1 <= month <= 12:
        raise HTTPException(status_code=422, detail="Invalid reporting period")
    period_month = date(year, month, 1)
    period_end = date(year, month, calendar.monthrange(year, month)[1])
    production_categories = (
        "Alimento", "Alevinos", "Insumos de biofloc",
        "Energía", "Mano de obra", "Sanidad y manejo",
    )
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                      COALESCE(SUM(t.amount) FILTER (
                        WHERE t.transaction_type='INCOME' AND c.name<>'Aportes del propietario'
                      ),0)::numeric(18,2) AS income,
                      COALESCE(SUM(t.amount) FILTER (
                        WHERE t.transaction_type='EXPENSE' AND c.name=ANY(%s)
                      ),0)::numeric(18,2) AS production_cost,
                      COALESCE(SUM(t.amount) FILTER (
                        WHERE t.transaction_type='EXPENSE' AND NOT (c.name=ANY(%s))
                          AND c.name<>'Intereses y financiación'
                      ),0)::numeric(18,2) AS operating_expenses,
                      COALESCE(SUM(t.amount) FILTER (
                        WHERE t.transaction_type='EXPENSE' AND c.name='Intereses y financiación'
                      ),0)::numeric(18,2) AS financial_expenses,
                      COUNT(*)::integer AS transaction_count
                    FROM financial_transactions t
                    JOIN financial_categories c ON c.id=t.category_id
                    WHERE t.business_id=%s
                      AND (t.status<>'CANCELLED' OR t.cancelled_at::date>%s::date)
                      AND t.transaction_date>=%s AND t.transaction_date<=%s
                    """,
                    (list(production_categories), list(production_categories),
                     identity["business_id"], period_end, period_month, period_end),
                )
                totals = cursor.fetchone()
                cursor.execute(
                    """
                    SELECT
                      COALESCE(SUM(m.amount) FILTER (
                        WHERE m.movement_type='INCOME' AND m.transaction_id IS NOT NULL
                          AND COALESCE(c.name,'')<>'Aportes del propietario'
                      ),0)::numeric(18,2) AS cash_collections,
                      COALESCE(SUM(m.amount) FILTER (
                        WHERE m.movement_type='INCOME' AND m.transaction_id IS NULL
                          AND m.description LIKE 'Desembolso de préstamo:%%'
                      ),0)::numeric(18,2) AS cash_financing_inflows,
                      COALESCE(SUM(m.amount) FILTER (
                        WHERE m.movement_type='EXPENSE'
                        AND COALESCE(m.description,'') NOT LIKE 'Traslado a %%'
                      ),0)::numeric(18,2) AS cash_disbursements,
                      COUNT(*)::integer AS movement_count
                    FROM simple_cash_movements m
                    LEFT JOIN financial_transactions t
                      ON t.id=m.transaction_id AND t.business_id=m.business_id
                    LEFT JOIN financial_categories c ON c.id=t.category_id
                    WHERE m.business_id=%s
                      AND m.movement_date>=%s AND m.movement_date<=%s
                      AND m.movement_type IN ('INCOME','EXPENSE')
                    """,
                    (identity["business_id"], period_month, period_end),
                )
                cash_flow = cursor.fetchone()
                cursor.execute(
                    """
                    SELECT a.account_type, a.name,
                      (CASE WHEN a.opening_balance_configured AND a.opening_date<=%s
                            THEN a.opening_balance ELSE 0 END
                       + COALESCE(SUM(CASE WHEN m.movement_type='INCOME' THEN m.amount
                                           WHEN m.movement_type='EXPENSE' THEN -m.amount ELSE 0 END),0)
                      )::numeric(18,2) AS balance
                    FROM simple_cash_accounts a
                    LEFT JOIN simple_cash_movements m
                      ON m.business_id=a.business_id AND m.cash_location=a.account_type
                     AND (a.opening_balance_configured=FALSE OR m.movement_date>=a.opening_date) AND m.movement_date<=%s
                    WHERE a.business_id=%s AND a.is_active=TRUE
                    GROUP BY a.id,a.account_type,a.name,a.opening_balance,
                             a.opening_balance_configured,a.opening_date
                    ORDER BY a.account_type,a.name
                    """,
                    (period_end, period_end, identity["business_id"]),
                )
                cash_accounts = cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Could not calculate financial dashboard") from exc

    operating_result = totals["income"] - totals["production_cost"] - totals["operating_expenses"]
    net_cash_flow = (
        cash_flow["cash_collections"] + cash_flow["cash_financing_inflows"]
        - cash_flow["cash_disbursements"]
    )
    return {
        "period": {"year": year, "month": month, "date": period_month.isoformat()},
        "has_activity": bool(totals["transaction_count"] or cash_flow["movement_count"]),
        "income": str(totals["income"]),
        "production_cost": str(totals["production_cost"]),
        "operating_expenses": str(totals["operating_expenses"]),
        "financial_expenses": str(totals["financial_expenses"]),
        "operating_result": str(operating_result),
        "net_result_after_financing": str(operating_result - totals["financial_expenses"]),
        "cash_collections": str(cash_flow["cash_collections"]),
        "cash_financing_inflows": str(cash_flow["cash_financing_inflows"]),
        "cash_disbursements": str(cash_flow["cash_disbursements"]),
        "net_cash_flow": str(net_cash_flow),
        "cash_accounts": [{**row, "balance": str(row["balance"])} for row in cash_accounts],
        "biofloc_direct_costs_included": False,
        "cost_scope_note": (
            "Los indicadores generales usan movimientos financieros registrados en AquaConta. "
            "Los costos directos de Biofloc se muestran en los resultados por ciclo y no se suman "
            "a estos totales generales para evitar mezclar fuentes o duplicar costos."
        ),
    }


@app.get("/api/v1/reports/cycles", tags=["reports"],include_in_schema=False,deprecated=True,dependencies=[Depends(legacy_finance_disabled)])
def cycle_results_report(
    year: int | None = None,
    month: int | None = None,
    identity: dict[str, str] = Depends(current_identity),
) -> dict[str, Any]:
    if month is not None and not 1 <= month <= 12:
        raise HTTPException(status_code=422, detail="Month must be between 1 and 12")
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT cycle_external_id,period_month,income,production_cost,operating_expenses,operating_result
                    FROM v_cycle_monthly_results
                    WHERE business_id=%s
                      AND (%s IS NULL OR EXTRACT(YEAR FROM period_month)=%s)
                      AND (%s IS NULL OR EXTRACT(MONTH FROM period_month)=%s)
                    ORDER BY period_month DESC,cycle_external_id
                    """,
                    (identity["business_id"],year,year,month,month),
                )
                rows=cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Could not load cycle financial results") from exc
    return {"cycle_results":rows}



def biofloc_settings() -> tuple[str,str,str]:
    base_url = os.getenv("BIOFLOC_API_URL", "").rstrip("/")
    email = os.getenv("BIOFLOC_INTEGRATION_EMAIL", "")
    password = os.getenv("BIOFLOC_INTEGRATION_PASSWORD", "")
    if not base_url or not email or len(password) < 32:
        raise HTTPException(status_code=503, detail="Biofloc read-only integration is not configured")
    return base_url,email,password


@app.get("/api/v1/integrations/biofloc/status", tags=["integrations"])
def biofloc_integration_status(identity: dict[str, str] = Depends(current_identity)) -> dict[str, Any]:
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id,source_system,started_at,finished_at,status,records_read,records_written,error_summary
                    FROM integration_sync_runs
                    WHERE business_id=%s AND source_system='BIOFLOC_ERP'
                    ORDER BY started_at DESC LIMIT 10
                    """,
                    (identity["business_id"],),
                )
                runs=cursor.fetchall()
                cursor.execute(
                    """
                    SELECT source_entity,COUNT(*)::integer AS records,MAX(synced_at) AS last_synced_at
                    FROM integration_source_records
                    WHERE business_id=%s AND source_system='BIOFLOC_ERP'
                      AND source_deleted_at IS NULL
                    GROUP BY source_entity ORDER BY source_entity
                    """,
                    (identity["business_id"],),
                )
                entities=cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="Could not load integration status") from exc
    return {"runs":runs,"entities":entities}


def _resolve_biofloc_integration_owner() -> dict[str, str]:
    configured_business = os.getenv("BIOFLOC_AQUACONTA_BUSINESS_ID", "").strip()
    if configured_business:
        try:
            configured_business = str(UUID(configured_business))
        except ValueError as exc:
            raise HTTPException(status_code=503, detail="BIOFLOC_AQUACONTA_BUSINESS_ID is not a valid UUID") from exc

    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                if configured_business:
                    cursor.execute(
                        """
                        SELECT m.business_id,u.id AS user_id
                        FROM business_memberships m
                        JOIN app_users u ON u.id=m.user_id
                        WHERE u.is_active=TRUE AND m.role='OWNER' AND m.business_id=%s
                        ORDER BY u.id
                        LIMIT 1
                        """,
                        (configured_business,),
                    )
                    owner = cursor.fetchone()
                    if not owner:
                        raise HTTPException(status_code=409, detail="The configured Biofloc business has no active owner")
                    return {"business_id": str(owner["business_id"]), "user_id": str(owner["user_id"])}

                cursor.execute(
                    """
                    SELECT DISTINCT m.business_id
                    FROM business_memberships m
                    JOIN app_users u ON u.id=m.user_id
                    WHERE u.is_active=TRUE AND m.role='OWNER'
                    ORDER BY m.business_id
                    """
                )
                businesses = cursor.fetchall()
                if len(businesses) != 1:
                    raise HTTPException(
                        status_code=409,
                        detail="Global Biofloc credentials must be assigned to one business. Configure BIOFLOC_AQUACONTA_BUSINESS_ID.",
                    )
                cursor.execute(
                    """
                    SELECT m.business_id,u.id AS user_id
                    FROM business_memberships m
                    JOIN app_users u ON u.id=m.user_id
                    WHERE u.is_active=TRUE AND m.role='OWNER' AND m.business_id=%s
                    ORDER BY u.id
                    LIMIT 1
                    """,
                    (businesses[0]["business_id"],),
                )
                owner = cursor.fetchone()
                if not owner:
                    raise HTTPException(status_code=409, detail="No active owner is configured for the Biofloc business")
                return {"business_id": str(owner["business_id"]), "user_id": str(owner["user_id"])}
    except HTTPException:
        raise
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Could not resolve the Biofloc integration business") from exc


@app.post("/api/v1/integrations/biofloc/sync", tags=["integrations"])
def sync_biofloc(identity: dict[str, str] = Depends(current_identity)) -> dict[str, Any]:
    require_write_role(identity)
    integration_owner = _resolve_biofloc_integration_owner()
    if identity["business_id"] != integration_owner["business_id"]:
        raise HTTPException(status_code=403, detail="Biofloc is connected to a different business")
    lock_key = f"aquaconta:biofloc-sync:{identity['business_id']}"
    try:
        # Hold a session-level lock while the remote snapshot is fetched and committed.
        # Concurrent snapshots for the same business could otherwise tombstone records
        # written by the other run. Different businesses remain independent.
        with psycopg.connect(database_url(), connect_timeout=8, autocommit=True) as lock_connection:
            with lock_connection.cursor() as lock_cursor:
                lock_cursor.execute(
                    "SELECT pg_try_advisory_lock(hashtextextended(%s, 0))",
                    (lock_key,),
                )
                acquired = lock_cursor.fetchone()[0]
            if not acquired:
                raise HTTPException(
                    status_code=409,
                    detail="A Biofloc synchronization is already running for this business",
                )
            try:
                return _sync_biofloc_impl(identity)
            finally:
                with lock_connection.cursor() as lock_cursor:
                    lock_cursor.execute(
                        "SELECT pg_advisory_unlock(hashtextextended(%s, 0))",
                        (lock_key,),
                    )
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Could not acquire the Biofloc synchronization lock") from exc


def _biofloc_sync_status(
    cycle_costs_snapshot_complete: bool,
    inventory_movement_snapshot_complete: bool = True,
) -> tuple[str,str | None]:
    warnings=[]
    if not cycle_costs_snapshot_complete:
        warnings.append(
            "No se pudo recuperar el análisis de costos de uno o más lotes; se conservó el último snapshot conocido."
        )
    if not inventory_movement_snapshot_complete:
        warnings.append(
            "El historial de movimientos de inventario no permite conciliar cantidades y costos; la valoración de existencias queda pendiente."
        )
    if warnings:
        return "PARTIAL"," ".join(warnings)
    return "SUCCEEDED",None


def _biofloc_source_record_id(entity: str, payload: dict[str, Any]) -> Any:
    """Resolve stable IDs from each Biofloc read-only source collection."""
    source_id = payload.get("id")
    if source_id is not None:
        return source_id
    if entity == "inventory_stock":
        return payload.get("producto_id")
    source_id = payload.get("lote_id")
    if source_id is not None:
        return source_id
    if entity == "cycle_costs":
        return (payload.get("lote") or {}).get("id")
    return None


def _biofloc_finances_from_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Read finance flags from current and legacy Biofloc cost snapshot shapes."""
    cost_detail = snapshot.get("cost_detail") or {}
    return cost_detail.get("finanzas") or snapshot.get("finanzas") or {}


def _biofloc_source_costs_complete(finances: dict[str, Any]) -> bool:
    """Respect an explicit incomplete-cost status reported by Biofloc."""
    return finances.get("costos_completos") is not False


def _biofloc_costs_complete_with_aquaconta_allocations(
    finances: dict[str, Any],
    allocated_shared_expenses: Decimal,
    shared_allocations_complete: bool,
    unassigned_production_cost: Decimal,
) -> bool:
    """Resolve Biofloc's missing-proration warning only when every shared expense is fully allocated."""
    if _biofloc_source_costs_complete(finances):
        return True
    return (
        finances.get("costos_completos_motivo") == "COSTOS_INCOMPLETOS_SIN_PRORRATEOS"
        and allocated_shared_expenses > Decimal("0.00")
        and shared_allocations_complete
        and unassigned_production_cost <= Decimal("0.00")
    )


def _started_cycle_costs_complete(cycles: list[dict[str, Any]], as_of: date) -> bool:
    """Require accumulated cost completeness for every cycle started by the reporting cutoff."""
    for cycle in cycles:
        lot = cycle.get("lot") or {}
        raw_sowing_date = lot.get("fecha_siembra")
        if not raw_sowing_date:
            return False
        try:
            sowing_date = date.fromisoformat(str(raw_sowing_date)[:10])
        except (TypeError, ValueError):
            return False
        if sowing_date > as_of:
            continue
        accumulated = cycle.get("accumulated") or {}
        if accumulated.get("result_complete") is not True:
            return False
    return True


def _validate_biofloc_inventory_snapshot(
    items: list[dict[str, Any]],
    existing_active_count: int,
    entity_name: str = "inventory",
) -> None:
    """Reject empty or malformed authoritative snapshots that could erase known records."""
    if not isinstance(items, list):
        raise ValueError(f"Biofloc {entity_name} snapshot must be a list")
    if not items and existing_active_count > 0:
        raise ValueError(
            f"Biofloc returned an empty {entity_name} snapshot while AquaConta still has active {entity_name} records"
        )

    seen_ids: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"Biofloc inventory record at index {index} is not an object")
        source_id = item.get("id")
        if source_id is None:
            source_id = item.get("producto_id")
        if source_id is None or not str(source_id).strip():
            raise ValueError(f"Biofloc inventory record at index {index} has no stable product identifier")
        normalized_id = str(source_id)
        if normalized_id in seen_ids:
            raise ValueError(f"Biofloc inventory snapshot contains duplicate product identifier: {normalized_id}")
        seen_ids.add(normalized_id)



def _sync_biofloc_impl(identity: dict[str, str]) -> dict[str, Any]:
    require_write_role(identity)
    run_id: UUID | None = None
    try:
        base_url,email,password=biofloc_settings()
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)",(identity["user_id"],str(uuid4())))
                cursor.execute(
                    """
                    INSERT INTO integration_sync_runs(business_id,source_system,status)
                    VALUES (%s,'BIOFLOC_ERP','RUNNING') RETURNING id
                    """,
                    (identity["business_id"],),
                )
                run_id=cursor.fetchone()["id"]

        with httpx.Client(base_url=base_url,timeout=httpx.Timeout(45.0,connect=10.0)) as client:
            auth_response=client.post(
                "/api/v1/auth/login",
                json={"correo":email,"password":password},
            )
            auth_response.raise_for_status()
            access_token=auth_response.json()["access_token"]
            headers={"Authorization":f"Bearer {access_token}"}

            def get_collection(path: str) -> list[dict[str,Any]]:
                response=client.get(path,headers=headers)
                response.raise_for_status()
                payload=response.json()
                if not isinstance(payload,list):
                    raise ValueError(f"Biofloc endpoint {path} did not return a list")
                return payload

            lots=get_collection("/api/v1/lotes/")
            purchases=get_collection("/api/v1/compras/")
            inventory_movement_types=get_collection("/api/v1/tipos-movimiento-inventario/")
            inventory_movements=get_collection("/api/v1/movimientos-inventario/")
            cycle_costs=[]
            cycle_costs_snapshot_complete=True
            for lot in lots:
                lot_id=lot.get("id")
                if lot_id is None:
                    cycle_costs_snapshot_complete=False
                    continue
                response=client.get(f"/api/v1/analisis/lotes/{lot_id}",headers=headers)
                if response.status_code == 404:
                    # A missing per-lot analysis is not proof that previously synced
                    # financial data was deleted; preserve the last known snapshot.
                    cycle_costs_snapshot_complete=False
                    continue
                response.raise_for_status()
                cycle_snapshot=response.json()
                # Fetch the dedicated cost ledger from Biofloc. The analysis endpoint
                # exposes operational indicators, while /lotes/{id}/costos exposes
                # inventory-consumption costs and their reconciliation evidence.
                cost_response=client.get(f"/api/v1/lotes/{lot_id}/costos",headers=headers)
                if cost_response.status_code == 404:
                    cycle_snapshot["cost_detail"]=None
                else:
                    cost_response.raise_for_status()
                    cycle_snapshot["cost_detail"]=cost_response.json()
                cycle_costs.append(cycle_snapshot)
            # Read stock last so it is the closest available point-in-time check
            # against the full movement history fetched above.
            inventory_stock=get_collection("/api/v1/productos/stock")

        inventory_snapshot_valuation=_calculate_inventory_valuation(
            inventory_stock,
            inventory_movement_types,
            inventory_movements,
            datetime.now(ZoneInfo("America/Bogota")).date(),
        )
        inventory_movement_snapshot_complete=inventory_snapshot_valuation["complete"]
        source_sets=[
            ("lots",lots),
            ("cycle_costs",cycle_costs),
            ("inventory_stock",inventory_stock),
            ("purchases",purchases),
            ("inventory_movement_types",inventory_movement_types),
            ("inventory_movements",inventory_movements),
        ]
        records_read=sum(len(items) for _,items in source_sets)
        records_written=0
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)",(identity["user_id"],str(uuid4())))
                cursor.execute(
                    """
                    SELECT source_entity,COUNT(*) AS active_count
                    FROM integration_source_records
                    WHERE business_id=%s AND source_system='BIOFLOC_ERP'
                      AND source_entity IN ('lots','inventory_stock','purchases','inventory_movement_types','inventory_movements')
                      AND source_deleted_at IS NULL
                    GROUP BY source_entity
                    """,
                    (identity["business_id"],),
                )
                active_counts = {row["source_entity"]: row["active_count"] for row in cursor.fetchall()}
                _validate_biofloc_inventory_snapshot(lots, active_counts.get("lots", 0), "lots")
                _validate_biofloc_inventory_snapshot(
                    inventory_stock, active_counts.get("inventory_stock", 0), "inventory"
                )
                _validate_biofloc_inventory_snapshot(
                    purchases, active_counts.get("purchases", 0), "purchases"
                )
                _validate_biofloc_inventory_snapshot(
                    inventory_movement_types, active_counts.get("inventory_movement_types", 0), "inventory movement types"
                )
                _validate_biofloc_inventory_snapshot(
                    inventory_movements, active_counts.get("inventory_movements", 0), "inventory movements"
                )

                for entity,items in source_sets:
                    for payload in items:
                        source_id=_biofloc_source_record_id(entity,payload)
                        if source_id is None:
                            raise ValueError(f"Biofloc {entity} record has no stable identifier")
                        source_updated_at=payload.get("updated_at")
                        if isinstance(source_updated_at,str):
                            source_updated_at=datetime.fromisoformat(source_updated_at.replace("Z","+00:00"))
                        cursor.execute(
                            """
                            INSERT INTO integration_source_records(
                              business_id,source_system,source_entity,source_external_id,payload,source_updated_at,
                              last_seen_sync_run_id,source_deleted_at
                            )
                            VALUES (%s,'BIOFLOC_ERP',%s,%s,%s,%s,%s,NULL)
                            ON CONFLICT (business_id,source_system,source_entity,source_external_id)
                            DO UPDATE SET payload=EXCLUDED.payload,
                              source_updated_at=COALESCE(EXCLUDED.source_updated_at,integration_source_records.source_updated_at),
                              last_seen_sync_run_id=EXCLUDED.last_seen_sync_run_id,
                              source_deleted_at=NULL,
                              synced_at=now()
                            """,
                            (
                                identity["business_id"],entity,str(source_id),Jsonb(payload),
                                source_updated_at,run_id,
                            ),
                        )
                        records_written+=1

                # Each entity collection is a complete snapshot. Mark absent records
                # only after all source collections were fetched and upserted successfully.
                for entity,_items in source_sets:
                    if entity == "cycle_costs" and not cycle_costs_snapshot_complete:
                        continue
                    if entity in {"inventory_movement_types","inventory_movements"} and not inventory_movement_snapshot_complete:
                        continue
                    cursor.execute(
                        """
                        UPDATE integration_source_records
                        SET source_deleted_at=now()
                        WHERE business_id=%s AND source_system='BIOFLOC_ERP'
                          AND source_entity=%s
                          AND last_seen_sync_run_id IS DISTINCT FROM %s
                          AND source_deleted_at IS NULL
                        """,
                        (identity["business_id"],entity,run_id),
                    )

                # AquaConta no importa ni distribuye gastos desde Biofloc.
                # inventory_stock is a read-only snapshot; it never creates payments,
                # inventory movements or production costs.
                sync_status,sync_warning=_biofloc_sync_status(cycle_costs_snapshot_complete,inventory_movement_snapshot_complete)
                cursor.execute(
                    """
                    UPDATE integration_sync_runs
                    SET status=%s,finished_at=now(),records_read=%s,records_written=%s,error_summary=%s
                    WHERE id=%s
                    """,
                    (sync_status,records_read,records_written,sync_warning,run_id),
                )
    except (httpx.HTTPError,KeyError,ValueError,psycopg.Error) as exc:
        if run_id:
            try:
                with psycopg.connect(database_url(),connect_timeout=8) as connection:
                    with connection.cursor() as cursor:
                        cursor.execute(
                            """
                            UPDATE integration_sync_runs
                            SET status='FAILED',finished_at=now(),error_summary=%s
                            WHERE id=%s
                            """,
                            (str(exc)[:1000],run_id),
                        )
            except psycopg.Error:
                pass
        raise HTTPException(status_code=502,detail="Biofloc synchronization failed; inspect the integration history") from exc

    sync_status,sync_warning=_biofloc_sync_status(
        cycle_costs_snapshot_complete,
        inventory_movement_snapshot_complete,
    )
    return {
        "status":sync_status,
        "warning":sync_warning,
        "records_read":records_read,
        "records_written":records_written,
        "entities":{entity:len(items) for entity,items in source_sets},
    }



@app.get("/api/v1/integrations/biofloc/cycles", tags=["integrations"])
def biofloc_cycles(identity: dict[str, str] = Depends(current_identity)) -> dict[str, Any]:
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT source_entity,source_external_id,payload,synced_at
                    FROM integration_source_records
                    WHERE business_id=%s AND source_system='BIOFLOC_ERP'
                      AND source_entity IN ('lots','cycle_costs')
                      AND source_deleted_at IS NULL
                    ORDER BY source_entity,source_external_id
                    """,
                    (identity["business_id"],),
                )
                rows=cursor.fetchall()
                cursor.execute(
                    """
                    SELECT t.id,t.transaction_date,t.description,t.amount,c.name AS category_name,
                           t.status,t.third_party_name
                    FROM financial_transactions t
                    JOIN financial_categories c ON c.id=t.category_id
                    WHERE t.business_id=%s AND t.transaction_type='EXPENSE'
                      AND t.cycle_external_id IS NULL
                      AND c.name IN ('Alimento','Alevinos','Insumos de biofloc','Energía','Mano de obra','Sanidad y manejo','Mantenimiento','Transporte','Administración','Otros gastos')
                      AND (t.status<>'CANCELLED' OR t.cancelled_at::date>=((CURRENT_DATE - INTERVAL '1 month')::date))
                      AND NOT EXISTS (
                        SELECT 1 FROM integration_source_records r
                        JOIN expense_allocation_batches b ON b.source_record_id=r.id
                          AND (
                            b.status='POSTED'
                            OR (
                              b.status='REVERSED' AND t.status='CANCELLED'
                              AND t.cancelled_at::date >=
                                (date_trunc('month',t.transaction_date)::date + INTERVAL '1 month')::date
                            )
                          )
                        WHERE r.business_id=t.business_id AND r.source_system='AQUACONTA'
                          AND r.source_entity='expenses' AND r.source_external_id=t.id::text
                      )
                      -- Biofloc purchase mirrors represent inventory acquisitions.
                      -- Recognize consumed costs from the reconciled Biofloc ledger,
                      -- not again as unassigned AquaConta production expenses.
                      AND NOT EXISTS (
                        SELECT 1
                        FROM integration_source_records purchase
                        CROSS JOIN LATERAL jsonb_array_elements(
                          COALESCE(purchase.payload->'detalles','[]'::jsonb)
                        ) detail
                        JOIN integration_source_records product
                          ON product.business_id=purchase.business_id
                         AND product.source_system='BIOFLOC_ERP'
                         AND product.source_entity='inventory_stock'
                         AND product.source_external_id=detail->>'producto_id'
                         AND product.source_deleted_at IS NULL
                        WHERE purchase.business_id=t.business_id
                          AND purchase.source_system='BIOFLOC_ERP'
                          AND purchase.source_entity='purchases'
                          AND purchase.source_deleted_at IS NULL
                          AND (purchase.payload->>'fecha')::date=t.transaction_date
                          AND CASE
                            WHEN upper(product.payload->>'codigo') LIKE 'AL-%%' THEN 'Alimento'
                            WHEN upper(product.payload->>'codigo') LIKE 'A-%%' THEN 'Alevinos'
                            WHEN upper(product.payload->>'codigo') LIKE 'BF-%%' THEN 'Insumos de biofloc'
                          END=c.name
                        GROUP BY purchase.source_external_id,purchase.payload->>'fecha'
                        HAVING SUM((detail->>'subtotal')::numeric)=t.amount
                      )
                      AND (
                        SELECT COUNT(*)
                        FROM financial_transactions matching
                        WHERE matching.business_id=t.business_id
                          AND matching.category_id=t.category_id
                          AND matching.transaction_type='EXPENSE'
                          AND matching.transaction_date=t.transaction_date
                          AND matching.amount=t.amount
                          AND matching.status<>'CANCELLED'
                      )=1
                      -- Biofloc purchase mirrors represent inventory acquisitions.
                      -- Recognize consumed costs from the reconciled Biofloc ledger,
                      -- not again as unassigned AquaConta production expenses.
                      AND NOT EXISTS (
                        SELECT 1
                        FROM integration_source_records purchase
                        CROSS JOIN LATERAL jsonb_array_elements(
                          COALESCE(purchase.payload->'detalles','[]'::jsonb)
                        ) detail
                        JOIN integration_source_records product
                          ON product.business_id=purchase.business_id
                         AND product.source_system='BIOFLOC_ERP'
                         AND product.source_entity='inventory_stock'
                         AND product.source_external_id=detail->>'producto_id'
                         AND product.source_deleted_at IS NULL
                        WHERE purchase.business_id=t.business_id
                          AND purchase.source_system='BIOFLOC_ERP'
                          AND purchase.source_entity='purchases'
                          AND purchase.source_deleted_at IS NULL
                          AND (purchase.payload->>'fecha')::date=t.transaction_date
                          AND CASE
                            WHEN upper(product.payload->>'codigo') LIKE 'AL-%%' THEN 'Alimento'
                            WHEN upper(product.payload->>'codigo') LIKE 'A-%%' THEN 'Alevinos'
                            WHEN upper(product.payload->>'codigo') LIKE 'BF-%%' THEN 'Insumos de biofloc'
                          END=c.name
                        GROUP BY purchase.source_external_id,purchase.payload->>'fecha'
                        HAVING SUM((detail->>'subtotal')::numeric)=t.amount
                      )
                      AND (
                        SELECT COUNT(*)
                        FROM financial_transactions matching
                        WHERE matching.business_id=t.business_id
                          AND matching.category_id=t.category_id
                          AND matching.transaction_type='EXPENSE'
                          AND matching.transaction_date=t.transaction_date
                          AND matching.amount=t.amount
                          AND matching.status<>'CANCELLED'
                      )=1
                    ORDER BY t.transaction_date,t.created_at
                    """,
                    (identity["business_id"],),
                )
                unassigned_production_cost_items=cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="Could not load Biofloc cycles") from exc
    lots: dict[str,dict[str,Any]]={}
    costs: dict[str,dict[str,Any]]={}
    for row in rows:
        if row["source_entity"]=="lots":
            lots[row["source_external_id"]]={"lot":row["payload"],"synced_at":row["synced_at"]}
        else:
            costs[row["source_external_id"]]=row["payload"]
    result=[]
    for external_id,item in lots.items():
        result.append({
            "source_id":external_id,
            "lot":item["lot"],
            "costs":costs.get(external_id),
            "synced_at":item["synced_at"],
        })
    result.sort(key=lambda item: item["lot"].get("fecha_siembra",""),reverse=True)
    return {"cycles":result,"count":len(result),"unassigned_production_costs":unassigned_production_cost_items}



@app.get("/api/v1/cycles/financial-summary", tags=["reports"])
def cycle_financial_summary(
    year: int,
    month: int,
    as_of: date | None = None,
    identity: dict[str, str] = Depends(current_identity),
) -> dict[str, Any]:
    if not 2000 <= year <= 2200 or not 1 <= month <= 12:
        raise HTTPException(status_code=422,detail="Invalid reporting period")
    period_month=date(year,month,1)
    month_end=date(year,month,calendar.monthrange(year,month)[1])
    period_end=min(month_end,as_of) if as_of is not None else month_end
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT source_external_id,payload
                    FROM integration_source_records
                    WHERE business_id=%s AND source_system='BIOFLOC_ERP' AND source_entity='lots'
                      AND source_deleted_at IS NULL
                    ORDER BY source_external_id
                    """,
                    (identity["business_id"],),
                )
                lots=cursor.fetchall()
                cycle_purchase_match=_biofloc_purchase_match_sql("t","c")
                cursor.execute(
                    f"""
                    SELECT t.cycle_external_id,date_trunc('month',t.transaction_date)::date AS period_month,
                           SUM(CASE WHEN t.transaction_type='INCOME' AND c.name IN ('Venta de pescado','Venta de tilapia') THEN t.amount ELSE 0 END)::numeric(18,2) AS income,
                           SUM(CASE WHEN t.transaction_type='EXPENSE' AND c.name IN
                             ('Alimento','Alevinos','Insumos de biofloc','Energía','Mano de obra','Sanidad y manejo')
                             THEN t.amount ELSE 0 END)::numeric(18,2) AS production_cost,
                           SUM(CASE WHEN t.transaction_type='EXPENSE' AND c.name NOT IN
                             ('Alimento','Alevinos','Insumos de biofloc','Energía','Mano de obra','Sanidad y manejo')
                             THEN t.amount ELSE 0 END)::numeric(18,2) AS operating_expenses,
                           (SUM(CASE WHEN t.transaction_type='INCOME' AND c.name IN ('Venta de pescado','Venta de tilapia') THEN t.amount ELSE 0 END)
                            -SUM(CASE WHEN t.transaction_type='EXPENSE' THEN t.amount ELSE 0 END))::numeric(18,2) AS operating_result,
                           COALESCE(ARRAY_AGG(DISTINCT c.name) FILTER (WHERE t.transaction_type='EXPENSE' AND c.name IN
                             ('Alimento','Alevinos','Insumos de biofloc','Energía','Mano de obra','Sanidad y manejo','Mantenimiento','Transporte','Administración','Otros gastos')),ARRAY[]::text[]) AS production_cost_categories
                    FROM financial_transactions t
                    JOIN financial_categories c ON c.id=t.category_id
                    WHERE t.business_id=%s AND t.cycle_external_id IS NOT NULL
                      AND NOT (t.transaction_type='EXPENSE' AND ({cycle_purchase_match}))
                      AND (t.status<>'CANCELLED' OR t.cancelled_at::date>%s)
                      AND date_trunc('month',t.transaction_date)::date<=%s
                      AND t.transaction_date<=%s
                    GROUP BY t.cycle_external_id,date_trunc('month',t.transaction_date)::date
                    ORDER BY t.cycle_external_id,period_month
                    """,
                    (identity["business_id"],period_end,period_month,period_end),
                )
                financial_rows=cursor.fetchall()
                cursor.execute(
                    """
                    SELECT
                      COALESCE(SUM(t.amount),0)::numeric(18,2) AS amount,
                      COALESCE(SUM(t.amount) FILTER (WHERE date_trunc('month',t.transaction_date)::date=%s),0)::numeric(18,2) AS month_amount
                    FROM financial_transactions t
                    JOIN financial_categories c ON c.id=t.category_id
                    WHERE t.business_id=%s AND t.transaction_type='EXPENSE'
                      AND t.cycle_external_id IS NULL
                      AND c.name IN ('Alimento','Alevinos','Insumos de biofloc','Energía','Mano de obra','Sanidad y manejo','Mantenimiento','Transporte','Administración','Otros gastos')
                      AND (t.status<>'CANCELLED' OR t.cancelled_at::date>%s)
                      AND date_trunc('month',t.transaction_date)::date<=%s
                      AND t.transaction_date<=%s
                      AND NOT EXISTS (
                        SELECT 1 FROM integration_source_records r
                        JOIN expense_allocation_batches b ON b.source_record_id=r.id
                          AND (
                            b.status='POSTED'
                            OR (
                              b.status='REVERSED' AND t.status='CANCELLED'
                              AND t.cancelled_at::date >=
                                (date_trunc('month',t.transaction_date)::date + INTERVAL '1 month')::date
                            )
                          )
                        WHERE r.business_id=t.business_id AND r.source_system='AQUACONTA'
                          AND r.source_entity='expenses' AND r.source_external_id=t.id::text
                      )
                      AND NOT EXISTS (
                        SELECT 1
                        FROM integration_source_records purchase
                        CROSS JOIN LATERAL jsonb_array_elements(COALESCE(purchase.payload->'detalles','[]'::jsonb)) detail
                        JOIN integration_source_records product
                          ON product.business_id=purchase.business_id
                         AND product.source_system='BIOFLOC_ERP'
                         AND product.source_entity='inventory_stock'
                         AND product.source_external_id=detail->>'producto_id'
                         AND product.source_deleted_at IS NULL
                        WHERE purchase.business_id=t.business_id
                          AND purchase.source_system='BIOFLOC_ERP'
                          AND purchase.source_entity='purchases'
                          AND purchase.source_deleted_at IS NULL
                          AND (purchase.payload->>'fecha')::date=t.transaction_date
                          AND CASE
                            WHEN upper(product.payload->>'codigo') LIKE 'AL-%%' THEN 'Alimento'
                            WHEN upper(product.payload->>'codigo') LIKE 'A-%%' THEN 'Alevinos'
                            WHEN upper(product.payload->>'codigo') LIKE 'BF-%%' THEN 'Insumos de biofloc'
                          END=c.name
                        GROUP BY purchase.source_external_id,purchase.payload->>'fecha'
                        HAVING SUM((detail->>'subtotal')::numeric)=t.amount
                      )
                      AND (SELECT COUNT(*) FROM financial_transactions matching
                           WHERE matching.business_id=t.business_id
                             AND matching.category_id=t.category_id
                             AND matching.transaction_type='EXPENSE'
                             AND matching.transaction_date=t.transaction_date
                             AND matching.amount=t.amount
                             AND matching.status<>'CANCELLED')=1
                    """,
                    (period_month,identity["business_id"],period_end,period_month,period_end),
                )
                unassigned_row=cursor.fetchone()
                unassigned_production_cost=unassigned_row["amount"]
                unassigned_production_cost_month=unassigned_row["month_amount"]
                cursor.execute(
                    """
                    SELECT t.id,t.transaction_date,t.description,t.amount,c.name AS category_name,
                           t.status,t.third_party_name
                    FROM financial_transactions t
                    JOIN financial_categories c ON c.id=t.category_id
                    WHERE t.business_id=%s AND t.transaction_type='EXPENSE'
                      AND t.cycle_external_id IS NULL
                      AND c.name IN ('Alimento','Alevinos','Insumos de biofloc','Energía','Mano de obra','Sanidad y manejo','Mantenimiento','Transporte','Administración','Otros gastos')
                      AND (t.status<>'CANCELLED' OR t.cancelled_at::date>%s)
                      AND date_trunc('month',t.transaction_date)::date<=%s
                      AND t.transaction_date<=%s
                      AND NOT EXISTS (
                        SELECT 1 FROM integration_source_records r
                        JOIN expense_allocation_batches b ON b.source_record_id=r.id
                          AND (
                            b.status='POSTED'
                            OR (
                              b.status='REVERSED' AND t.status='CANCELLED'
                              AND t.cancelled_at::date >=
                                (date_trunc('month',t.transaction_date)::date + INTERVAL '1 month')::date
                            )
                          )
                        WHERE r.business_id=t.business_id AND r.source_system='AQUACONTA'
                          AND r.source_entity='expenses' AND r.source_external_id=t.id::text
                      )
                      AND NOT EXISTS (
                        SELECT 1
                        FROM integration_source_records purchase
                        CROSS JOIN LATERAL jsonb_array_elements(COALESCE(purchase.payload->'detalles','[]'::jsonb)) detail
                        JOIN integration_source_records product
                          ON product.business_id=purchase.business_id
                         AND product.source_system='BIOFLOC_ERP'
                         AND product.source_entity='inventory_stock'
                         AND product.source_external_id=detail->>'producto_id'
                         AND product.source_deleted_at IS NULL
                        WHERE purchase.business_id=t.business_id
                          AND purchase.source_system='BIOFLOC_ERP'
                          AND purchase.source_entity='purchases'
                          AND purchase.source_deleted_at IS NULL
                          AND (purchase.payload->>'fecha')::date=t.transaction_date
                          AND CASE
                            WHEN upper(product.payload->>'codigo') LIKE 'AL-%%' THEN 'Alimento'
                            WHEN upper(product.payload->>'codigo') LIKE 'A-%%' THEN 'Alevinos'
                            WHEN upper(product.payload->>'codigo') LIKE 'BF-%%' THEN 'Insumos de biofloc'
                          END=c.name
                        GROUP BY purchase.source_external_id,purchase.payload->>'fecha'
                        HAVING SUM((detail->>'subtotal')::numeric)=t.amount
                      )
                      AND (SELECT COUNT(*) FROM financial_transactions matching
                           WHERE matching.business_id=t.business_id
                             AND matching.category_id=t.category_id
                             AND matching.transaction_type='EXPENSE'
                             AND matching.transaction_date=t.transaction_date
                             AND matching.amount=t.amount
                             AND matching.status<>'CANCELLED')=1
                    ORDER BY t.transaction_date,t.created_at
                    """,
                    (identity["business_id"],period_end,period_month,period_end),
                )
                unassigned_production_cost_items=cursor.fetchall()
                cursor.execute(
                    """
                    SELECT source_external_id,payload
                    FROM integration_source_records
                    WHERE business_id=%s AND source_system='BIOFLOC_ERP' AND source_entity='cycle_costs'
                      AND source_deleted_at IS NULL
                    """,
                    (identity["business_id"],),
                )
                cost_snapshots={row["source_external_id"]:row["payload"] for row in cursor.fetchall()}
                cursor.execute(
                    """
                    SELECT t.cycle_external_id,t.transaction_type,
                           COALESCE(SUM(t.amount),0)::numeric(18,2) AS recognized_amount,
                           COALESCE(SUM(COALESCE(payments.settled_amount,0)),0)::numeric(18,2) AS settled_amount,
                           COALESCE(SUM(GREATEST(t.amount-COALESCE(payments.settled_amount,0),0)),0)::numeric(18,2) AS pending_amount
                    FROM financial_transactions t
                    JOIN financial_categories c ON c.id=t.category_id
                    LEFT JOIN LATERAL (
                      SELECT COALESCE(
                        SUM(m.amount)::numeric(18,2),
                        (
                          SELECT SUM(lp.interest_amount+lp.grace_interest_amount)
                          FROM simple_loan_payments lp
                          JOIN simple_loans l ON l.id=lp.loan_id
                          LEFT JOIN simple_cash_movements reversal
                            ON reversal.id=lp.reversal_cash_movement_id
                          WHERE l.business_id=t.business_id
                            AND lp.financial_transaction_id=t.id
                            AND lp.payment_date<=%s
                            AND (lp.reversal_cash_movement_id IS NULL OR reversal.movement_date>%s)
                        ),
                        0
                      )::numeric(18,2) AS settled_amount
                      FROM simple_cash_movements m
                      WHERE m.business_id=t.business_id AND m.transaction_id=t.id
                        AND m.movement_type=t.transaction_type AND m.movement_date<=%s
                    ) payments ON TRUE
                    WHERE t.business_id=%s AND t.cycle_external_id IS NOT NULL
                      AND (t.transaction_type<>'INCOME' OR c.name IN ('Venta de pescado','Venta de tilapia'))
                      AND (t.status<>'CANCELLED' OR t.cancelled_at::date>%s)
                      AND t.transaction_date<=%s
                    GROUP BY t.cycle_external_id,t.transaction_type
                    """,
                    (period_end,period_end,period_end,identity["business_id"],period_end,period_end),
                )
                settlement_rows=cursor.fetchall()
                cursor.execute(
                    """
                    SELECT a.cycle_external_id,
                           date_trunc('month',(r.payload->>'fecha')::date)::date AS period_month,
                           SUM(a.amount)::numeric(18,2) AS allocated_amount
                    FROM expense_allocations a
                    JOIN expense_allocation_batches b ON b.id=a.batch_id
                    JOIN integration_source_records r ON r.id=b.source_record_id
                    JOIN financial_transactions source_transaction
                      ON source_transaction.business_id=b.business_id
                     AND source_transaction.id::text=r.source_external_id
                     AND source_transaction.transaction_type='EXPENSE'
                    WHERE b.business_id=%s
                      AND (
                        b.status='POSTED'
                        OR (
                          b.status='REVERSED' AND source_transaction.status='CANCELLED'
                          AND source_transaction.cancelled_at::date>%s
                        )
                      )
                      AND r.source_system='AQUACONTA' AND r.source_entity='expenses'
                      AND (source_transaction.status<>'CANCELLED' OR source_transaction.cancelled_at::date>%s)
                      AND date_trunc('month',(r.payload->>'fecha')::date)::date<=%s
                      AND (r.payload->>'fecha')::date<=%s
                    GROUP BY a.cycle_external_id,date_trunc('month',(r.payload->>'fecha')::date)::date
                    """,
                    (identity["business_id"],period_end,period_end,period_month,period_end),
                )
                allocation_rows=cursor.fetchall()
                cursor.execute(
                    """
                    SELECT COUNT(*) FILTER (
                             WHERE ABS(t.amount-COALESCE(alloc.allocated_amount,0))>0.01
                           ) AS incomplete_count,
                           COUNT(*) AS shared_expense_count
                    FROM financial_transactions t
                    LEFT JOIN LATERAL (
                      SELECT SUM(a.amount)::numeric(18,2) AS allocated_amount
                      FROM integration_source_records r
                      JOIN expense_allocation_batches b ON b.source_record_id=r.id
                      JOIN expense_allocations a ON a.batch_id=b.id
                      WHERE r.business_id=t.business_id
                        AND r.source_system='AQUACONTA' AND r.source_entity='expenses'
                        AND r.source_external_id=t.id::text
                        AND (
                          b.status='POSTED'
                          OR (
                            b.status='REVERSED' AND t.status='CANCELLED'
                            AND t.cancelled_at::date>%s
                          )
                        )
                    ) alloc ON TRUE
                    WHERE t.business_id=%s AND t.transaction_type='EXPENSE'
                      AND t.is_shared_expense=TRUE
                      AND (t.status<>'CANCELLED' OR t.cancelled_at::date>%s)
                      AND t.transaction_date<=%s
                    """,
                    (period_end,identity["business_id"],period_end,period_end),
                )
                shared_allocation_integrity=cursor.fetchone()
                cursor.execute(
                    """
                    SELECT a.cycle_external_id,
                           date_trunc('month',(r.payload->>'fecha')::date)::date AS period_month,
                           c.name AS category_name,
                           source_transaction.description,
                           SUM(a.amount)::numeric(18,2) AS allocated_amount
                    FROM expense_allocations a
                    JOIN expense_allocation_batches b ON b.id=a.batch_id
                    JOIN integration_source_records r ON r.id=b.source_record_id
                    JOIN financial_transactions source_transaction
                      ON source_transaction.business_id=b.business_id
                     AND source_transaction.id::text=r.source_external_id
                     AND source_transaction.transaction_type='EXPENSE'
                    JOIN financial_categories c ON c.id=source_transaction.category_id
                    WHERE b.business_id=%s
                      AND (b.status='POSTED' OR (
                        b.status='REVERSED' AND source_transaction.status='CANCELLED'
                        AND source_transaction.cancelled_at::date>%s
                      ))
                      AND r.source_system='AQUACONTA' AND r.source_entity='expenses'
                      AND (source_transaction.status<>'CANCELLED' OR source_transaction.cancelled_at::date>%s)
                      AND date_trunc('month',(r.payload->>'fecha')::date)::date<=%s
                      AND (r.payload->>'fecha')::date<=%s
                    GROUP BY a.cycle_external_id,
                             date_trunc('month',(r.payload->>'fecha')::date)::date,
                             c.name,source_transaction.description
                    ORDER BY a.cycle_external_id,period_month,c.name,source_transaction.description
                    """,
                    (identity["business_id"],period_end,period_end,period_month,period_end),
                )
                allocation_detail_rows=cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="Could not calculate cycle financial summaries") from exc

    actual_by_cycle:dict[str,dict[str,Decimal]]={}
    monthly_by_cycle:dict[str,dict[str,Decimal]]={}
    allocated_by_cycle:dict[str,Decimal]={}
    monthly_allocated_by_cycle:dict[str,Decimal]={}
    allocation_details_by_cycle:dict[str,list[dict[str,Any]]]={}
    manual_production_cost_categories_by_cycle:dict[str,set[str]]={}
    manual_production_cost_categories_by_cycle_month:dict[str,set[str]]={}
    settlement_by_cycle:dict[str,dict[str,dict[str,Decimal]]]={}
    for settlement in settlement_rows:
        code=settlement["cycle_external_id"]
        settlement_by_cycle.setdefault(code,{})[settlement["transaction_type"]]={
            "recognized":settlement["recognized_amount"],
            "settled":settlement["settled_amount"],
            "pending":settlement["pending_amount"],
        }
    for allocation in allocation_rows:
        code=allocation["cycle_external_id"]
        allocated_by_cycle[code]=allocated_by_cycle.get(code,Decimal("0.00"))+allocation["allocated_amount"]
        if allocation["period_month"]==period_month:
            monthly_allocated_by_cycle[code]=monthly_allocated_by_cycle.get(code,Decimal("0.00"))+allocation["allocated_amount"]
    for allocation in allocation_detail_rows:
        code=allocation["cycle_external_id"]
        allocation_details_by_cycle.setdefault(code,[]).append({
            "period_month":allocation["period_month"].isoformat() if allocation.get("period_month") else None,
            "category":allocation["category_name"],
            "description":allocation["description"],
            "amount":str(allocation["allocated_amount"]),
        })
    for row in financial_rows:
        code=row["cycle_external_id"]
        values=actual_by_cycle.setdefault(code,{"income":Decimal("0.00"),"production_cost":Decimal("0.00"),"operating_expenses":Decimal("0.00"),"operating_result":Decimal("0.00")})
        for key in values:
            values[key]+=row[key]
        row_categories=set(row["production_cost_categories"] or [])
        manual_production_cost_categories_by_cycle.setdefault(code,set()).update(row_categories)
        if row["period_month"]==period_month:
            monthly_by_cycle[code]={key:row[key] for key in values}
            manual_production_cost_categories_by_cycle_month[code]=row_categories

    result=[]
    for row in lots:
        lot=row["payload"]
        code=str(lot.get("codigo") or row["source_external_id"])
        accumulated=actual_by_cycle.get(code,{"income":Decimal("0.00"),"production_cost":Decimal("0.00"),"operating_expenses":Decimal("0.00"),"operating_result":Decimal("0.00")})
        monthly=monthly_by_cycle.get(code,{"income":Decimal("0.00"),"production_cost":Decimal("0.00"),"operating_expenses":Decimal("0.00"),"operating_result":Decimal("0.00")})
        accumulated_allocated=allocated_by_cycle.get(code,Decimal("0.00"))
        monthly_allocated=monthly_allocated_by_cycle.get(code,Decimal("0.00"))
        direct_cost=cost_snapshots.get(row["source_external_id"],{})
        cost_detail=direct_cost.get("cost_detail") or {}
        biofloc_finances=_biofloc_finances_from_snapshot(direct_cost)
        detail_rows=cost_detail.get("detalle") or []
        reconciliation_rows=cost_detail.get("conciliacion_biofloc") or []
        try:
            reported_direct_cost=Decimal(str(cost_detail.get("costo_directo_lote") or "0")).quantize(Decimal("0.01"))
            detail_total=sum((Decimal(str(item.get("costo_total") or "0")) for item in detail_rows),Decimal("0.00")).quantize(Decimal("0.01"))
            feed_quantity=Decimal(str(cost_detail.get("kg_alimento_suministrado") or "0"))
            feed_cost=Decimal(str(cost_detail.get("alimento") or "0"))
            seeded_fish=int(cost_detail.get("peces_sembrados") or 0)
            fingerling_cost=Decimal(str(cost_detail.get("alevinos") or "0"))
            detail_matches_total=bool(cost_detail) and detail_total==reported_direct_cost
            inventory_reconciled=all(bool(item.get("conciliado")) for item in reconciliation_rows)
            feed_cost_present=feed_quantity<=0 or feed_cost>0
            fingerling_cost_present=seeded_fish<=0 or fingerling_cost>0
        except (ValueError,TypeError,ArithmeticError):
            reported_direct_cost=Decimal("0.00")
            detail_matches_total=False
            inventory_reconciled=False
            feed_cost_present=False
            fingerling_cost_present=False
        def safe_cost_component(key: str, fallback_key: str | None = None) -> str | None:
            raw=cost_detail.get(key)
            if raw is None and fallback_key:
                raw=cost_detail.get(fallback_key)
            if raw is None:
                return None
            try:
                return str(Decimal(str(raw)).quantize(Decimal("0.01")))
            except (ValueError,TypeError,ArithmeticError):
                return None
        biofloc_other_cost=Decimal(str(cost_detail.get("otros",cost_detail.get("otros_costos_directos","0")) or "0"))
        source_cost_categories={"Alimento","Alevinos","Insumos de biofloc"}
        if biofloc_other_cost>0:
            source_cost_categories.update({"Energía","Mano de obra","Sanidad y manejo","Mantenimiento","Transporte","Administración","Otros gastos"})
        manual_cost_conflict=bool(manual_production_cost_categories_by_cycle.get(code,set()) & source_cost_categories)
        manual_month_cost_conflict=bool(manual_production_cost_categories_by_cycle_month.get(code,set()) & source_cost_categories)
        unassigned_cost_conflict=unassigned_production_cost>0
        unassigned_month_cost_conflict=unassigned_production_cost_month>0
        shared_allocations_complete=(
            int(shared_allocation_integrity["incomplete_count"] or 0)==0
        )
        biofloc_source_costs_complete=_biofloc_costs_complete_with_aquaconta_allocations(
            biofloc_finances,
            accumulated_allocated,
            shared_allocations_complete,
            unassigned_production_cost,
        )
        # Detail validity and source-level completeness are separate concepts.
        # A reconciled consumption ledger can be recognized as an available cost even
        # when Biofloc warns that other allocations or expenses are still incomplete.
        cost_detail_valid=bool(cost_detail) and reported_direct_cost>0 and detail_matches_total and inventory_reconciled and feed_cost_present and fingerling_cost_present
        source_cost_detail_complete=cost_detail_valid and biofloc_source_costs_complete
        biofloc_costs_complete=source_cost_detail_complete and not manual_cost_conflict and not unassigned_cost_conflict
        biofloc_month_complete=source_cost_detail_complete and not manual_month_cost_conflict and not unassigned_month_cost_conflict
        if not biofloc_source_costs_complete:
            biofloc_costs_reason="BIOFLOC_SOURCE_REPORTS_INCOMPLETE"
        elif not cost_detail:
            biofloc_costs_reason="BIOFLOC_COST_DETAIL_MISSING"
        elif not detail_matches_total:
            biofloc_costs_reason="BIOFLOC_COST_DETAIL_RECONCILIATION_MISMATCH"
        elif not inventory_reconciled:
            biofloc_costs_reason="BIOFLOC_INVENTORY_RECONCILIATION_PENDING"
        elif not feed_cost_present:
            biofloc_costs_reason="BIOFLOC_FEED_COST_MISSING"
        elif not fingerling_cost_present:
            biofloc_costs_reason="BIOFLOC_FINGERLING_COST_MISSING"
        elif manual_cost_conflict:
            biofloc_costs_reason="AQUACONTA_MANUAL_PRODUCTION_COST_REVIEW"
        elif unassigned_cost_conflict:
            biofloc_costs_reason="AQUACONTA_UNASSIGNED_PRODUCTION_COST_REVIEW"
        elif reported_direct_cost<=0:
            biofloc_costs_reason="BIOFLOC_DIRECT_COST_NOT_RECORDED"
        else:
            biofloc_costs_reason=None
        if not biofloc_source_costs_complete:
            biofloc_month_reason="BIOFLOC_SOURCE_REPORTS_INCOMPLETE"
        elif not cost_detail or not detail_matches_total or not inventory_reconciled or not feed_cost_present or not fingerling_cost_present:
            biofloc_month_reason=biofloc_costs_reason
        elif manual_month_cost_conflict:
            biofloc_month_reason="AQUACONTA_MANUAL_PRODUCTION_COST_REVIEW"
        elif unassigned_month_cost_conflict:
            biofloc_month_reason="AQUACONTA_UNASSIGNED_PRODUCTION_COST_REVIEW"
        else:
            biofloc_month_reason=None

        biofloc_cost_to_period=Decimal("0.00")
        biofloc_cost_to_month=Decimal("0.00")
        if cost_detail_valid:
            for detail_item in detail_rows:
                try:
                    detail_date=_biofloc_detail_local_date(detail_item.get("fecha",""))
                    detail_amount=Decimal(str(detail_item.get("costo_total") or "0")).quantize(Decimal("0.01"))
                except (ValueError,TypeError,ArithmeticError):
                    cost_detail_valid=False
                    source_cost_detail_complete=False
                    biofloc_costs_complete=False
                    biofloc_month_complete=False
                    biofloc_cost_to_period=Decimal("0.00")
                    biofloc_cost_to_month=Decimal("0.00")
                    biofloc_costs_reason="BIOFLOC_COST_DETAIL_INVALID_DATE_OR_AMOUNT"
                    biofloc_month_reason=biofloc_costs_reason
                    break
                if detail_date<=period_end:
                    biofloc_cost_to_period+=detail_amount
                if detail_date.year==year and detail_date.month==month and detail_date<=period_end:
                    biofloc_cost_to_month+=detail_amount
        # Recognize reconciled source costs in the cycle's cost totals even if
        # the source marks overall profitability incomplete. Never publish a final
        # profit figure until the source completeness flag and conflict checks pass.
        if cost_detail_valid and not manual_cost_conflict and not unassigned_cost_conflict:
            accumulated["production_cost"]+=biofloc_cost_to_period
            accumulated["operating_result"]-=biofloc_cost_to_period
        if cost_detail_valid and not manual_month_cost_conflict and not unassigned_month_cost_conflict:
            monthly["production_cost"]+=biofloc_cost_to_month
            monthly["operating_result"]-=biofloc_cost_to_month
        cycle_settlement=settlement_by_cycle.get(code,{})
        expense_settlement=cycle_settlement.get("EXPENSE",{"recognized":Decimal("0.00"),"settled":Decimal("0.00"),"pending":Decimal("0.00")})
        income_settlement=cycle_settlement.get("INCOME",{"recognized":Decimal("0.00"),"settled":Decimal("0.00"),"pending":Decimal("0.00")})
        reconciliation={
            "expenses":{"recognized":str(expense_settlement["recognized"]),"paid":str(expense_settlement["settled"]),"pending":str(expense_settlement["pending"])},
            "income":{"recognized":str(income_settlement["recognized"]),"collected":str(income_settlement["settled"]),"receivable":str(income_settlement["pending"])},
            "scope":"AquaConta transactions linked directly to this cycle; Biofloc source costs and shared allocations are excluded from cash settlement totals."
        }
        component_values=[safe_cost_component("alevinos"),safe_cost_component("alimento"),safe_cost_component("biofloc_insumos"),safe_cost_component("otros","otros_costos_directos")]
        components_total=None
        components_difference=None
        if all(value is not None for value in component_values):
            components_total=sum((Decimal(value) for value in component_values),Decimal("0.00")).quantize(Decimal("0.01"))
            components_difference=(reported_direct_cost-components_total).quantize(Decimal("0.01"))
        result.append({
            "cycle_external_id":code,
            "lot":lot,
            "financial_reconciliation":reconciliation,
            "shared_expense_details":allocation_details_by_cycle.get(code,[]),
            "accumulated":{**{key:str(value) for key,value in accumulated.items()},"allocated_shared_expenses":str(accumulated_allocated),"result_after_shared_allocations":str(accumulated["operating_result"]-accumulated_allocated),"result_complete":biofloc_costs_complete,"result_unavailable_reason":None if biofloc_costs_complete else biofloc_costs_reason or "BIOFLOC_COSTS_INCOMPLETE","unassigned_production_cost":str(unassigned_production_cost)},
            "monthly":{**{key:str(value) for key,value in monthly.items()},"allocated_shared_expenses":str(monthly_allocated),"result_after_shared_allocations":str(monthly["operating_result"]-monthly_allocated),"result_complete":biofloc_month_complete,"result_unavailable_reason":None if biofloc_month_complete else biofloc_month_reason or "BIOFLOC_COSTS_INCOMPLETE","unassigned_production_cost":str(unassigned_production_cost_month)},
            "biofloc_costs_complete":biofloc_costs_complete,
            "biofloc_cost_detail_valid":cost_detail_valid,
            "biofloc_costs_reason":biofloc_costs_reason,
            "biofloc_direct_cost":str(reported_direct_cost),
            "biofloc_cost_components":{
                "fingerlings":safe_cost_component("alevinos"),
                "feed":safe_cost_component("alimento"),
                "biofloc_supplies":safe_cost_component("biofloc_insumos"),
                "other_direct":safe_cost_component("otros","otros_costos_directos"),
            },
            "biofloc_cost_components_total":str(components_total) if components_total is not None else None,
            "biofloc_cost_components_difference":str(components_difference) if components_difference is not None else None,
            "harvested_kg":safe_cost_component("kg_cosechados"),
            "sold_kg":safe_cost_component("kg_vendidos"),
            "biofloc_cost_to_period":str(biofloc_cost_to_period),
            "biofloc_cost_to_month":str(biofloc_cost_to_month),
            "unassigned_production_cost":str(unassigned_production_cost),
            "biofloc_cost_detail_reconciled":detail_matches_total,
            "biofloc_cost_detail_rows":len(detail_rows),
            "biofloc_unallocated_tank_cost":str(cost_detail.get("costos_estanque_no_asignados",direct_cost.get("costos_estanque_no_asignados","0"))),
        })
    return {
        "period":{"year":year,"month":month,"as_of":period_end.isoformat()},
        "cycles":result,
        "count":len(result),
        "unassigned_production_cost":str(unassigned_production_cost),
        "unassigned_production_cost_month":str(unassigned_production_cost_month),
        "unassigned_production_costs":[
            {
                "id":str(item["id"]),
                "transaction_date":item["transaction_date"].isoformat(),
                "description":item["description"],
                "amount":str(item["amount"]),
                "category_name":item["category_name"],
                "status":item["status"],
                "third_party_name":item["third_party_name"],
            }
            for item in unassigned_production_cost_items
        ],
    }


@app.get("/api/v1/finance/shared-expenses",tags=["simple-finance"])
@app.get("/api/v1/integrations/biofloc/expenses",tags=["simple-finance"],include_in_schema=False,deprecated=True,dependencies=[Depends(legacy_finance_disabled)])
def shared_expenses(identity:dict[str,str]=Depends(current_identity))->dict[str,Any]:
    """Only expenses explicitly marked as shared inside AquaConta are listed here."""
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT t.id::text AS source_external_id,
                           jsonb_build_object(
                             'fecha',t.transaction_date::text,
                             'descripcion',t.description,
                             'valor',t.amount::text,
                             'proveedor',t.third_party_name,
                             'lote_id',NULL,
                             'estanque_id',NULLIF(t.tank_external_id,''),
                             'origen','AQUACONTA',
                             'categoria',c.name,
                              'cash_location',(
                                SELECT m.cash_location FROM simple_cash_movements m
                                WHERE m.business_id=t.business_id AND m.transaction_id=t.id
                                  AND m.movement_type='EXPENSE' AND m.amount>0
                                  AND m.reversal_of_movement_id IS NULL
                                  AND NOT EXISTS (
                                    SELECT 1 FROM simple_cash_movements reversal
                                    WHERE reversal.business_id=m.business_id
                                      AND reversal.reversal_of_movement_id=m.id
                                  )
                                ORDER BY m.created_at DESC LIMIT 1
                              ),
                             'cash_location_label',(
                                SELECT CASE
                                  WHEN COUNT(DISTINCT m.cash_location)>1 THEN 'Caja y Banco'
                                  WHEN MIN(m.cash_location)='CASH' THEN 'Caja'
                                  WHEN MIN(m.cash_location)='BANK' THEN 'Banco'
                                  ELSE 'Sin movimiento'
                                END
                                FROM simple_cash_movements m
                                WHERE m.business_id=t.business_id AND m.transaction_id=t.id
                                  AND m.movement_type='EXPENSE' AND m.amount>0
                                  AND m.reversal_of_movement_id IS NULL
                                  AND NOT EXISTS (
                                    SELECT 1 FROM simple_cash_movements reversal
                                    WHERE reversal.business_id=m.business_id
                                      AND reversal.reversal_of_movement_id=m.id
                                  )
                              )
                           ) AS payload,
                           t.created_at AS synced_at,
                           b.id AS allocation_batch_id,b.status AS allocation_status,
                           b.method AS allocation_method,b.total_amount
                    FROM financial_transactions t
                    JOIN financial_categories c ON c.id=t.category_id
                    LEFT JOIN integration_source_records r
                      ON r.business_id=t.business_id AND r.source_system='AQUACONTA'
                     AND r.source_entity='expenses' AND r.source_external_id=t.id::text
                    LEFT JOIN expense_allocation_batches b
                      ON b.source_record_id=r.id AND b.status='POSTED'
                    WHERE t.business_id=%s AND t.transaction_type='EXPENSE'
                      AND t.is_shared_expense=TRUE AND t.status<>'CANCELLED'
                    ORDER BY t.transaction_date DESC,t.created_at DESC
                    """,
                    (identity["business_id"],),
                )
                expenses=cursor.fetchall()
                cursor.execute(
                    """
                    SELECT a.cycle_external_id,a.amount,a.percentage,r.source_external_id
                    FROM expense_allocations a
                    JOIN expense_allocation_batches b ON b.id=a.batch_id
                    JOIN integration_source_records r ON r.id=b.source_record_id
                    WHERE b.business_id=%s AND b.status='POSTED'
                      AND r.source_system='AQUACONTA' AND r.source_entity='expenses'
                    ORDER BY r.source_external_id,a.cycle_external_id
                    """,
                    (identity["business_id"],),
                )
                allocations=cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="Could not load AquaConta shared expenses") from exc
    allocation_map:dict[str,list[dict[str,Any]]]={}
    for allocation in allocations:
        allocation_map.setdefault(allocation["source_external_id"],[]).append({
            "cycle_external_id":allocation["cycle_external_id"],
            "amount":str(allocation["amount"]),
            "percentage":str(allocation["percentage"]),
        })
    return {"expenses":[{
        "source_external_id":row["source_external_id"],"payload":row["payload"],
        "synced_at":row["synced_at"],"allocation_status":row["allocation_status"],
        "allocation_method":row["allocation_method"],
        "allocated_total":str(row["total_amount"]) if row["total_amount"] is not None else None,
        "allocations":allocation_map.get(row["source_external_id"],[]),
    } for row in expenses]}


@app.put("/api/v1/finance/shared-expenses/{transaction_id}", tags=["simple-finance"])
def correct_paid_shared_expense(
    transaction_id: UUID,
    request: SharedExpenseCorrectionRequest,
    identity: dict[str, str] = Depends(current_identity),
) -> dict[str, Any]:
    """Correct a paid shared expense by reversing its cash movement and appending the corrected payment."""
    require_write_role(identity)
    amount = quantized_money(request.amount)
    request_id = str(uuid4())
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)",
                    (identity["user_id"], request_id),
                )
                cursor.execute(
                    """SELECT t.id,t.category_id,t.description,t.amount,t.transaction_date,t.third_party_name,
                              t.paid_amount,t.status,t.is_shared_expense,t.cycle_external_id,
                              c.name AS category_name
                       FROM financial_transactions t
                       JOIN financial_categories c ON c.id=t.category_id
                       WHERE t.id=%s AND t.business_id=%s AND t.transaction_type='EXPENSE'
                       FOR UPDATE OF t""",
                    (transaction_id, identity["business_id"]),
                )
                current = cursor.fetchone()
                if not current or not current["is_shared_expense"] or current["cycle_external_id"] is not None:
                    raise HTTPException(status_code=404, detail="Gasto compartido no encontrado")
                if current["status"] == "CANCELLED":
                    raise HTTPException(status_code=409, detail="No se puede corregir un gasto cancelado")
                if current["status"] != "PAID" or current["paid_amount"] != current["amount"]:
                    raise HTTPException(status_code=409, detail="Solo se pueden corregir gastos compartidos pagados completamente")
                cursor.execute(
                    """SELECT id,cash_location,amount,movement_date,description
                       FROM simple_cash_movements
                       WHERE business_id=%s AND transaction_id=%s AND movement_type='EXPENSE'
                         AND amount>0 AND reversal_of_movement_id IS NULL
                         AND NOT EXISTS (
                           SELECT 1 FROM simple_cash_movements reversal
                           WHERE reversal.business_id=simple_cash_movements.business_id
                             AND reversal.reversal_of_movement_id=simple_cash_movements.id
                         )
                       ORDER BY created_at
                       FOR UPDATE""",
                    (identity["business_id"], transaction_id),
                )
                original_movements = cursor.fetchall()
                if not original_movements:
                    raise HTTPException(status_code=409, detail="No se encontraron pagos originales de Caja o Banco para este gasto. Revisa sus movimientos antes de corregirlo.")
                original_total = sum((Decimal(str(item["amount"])) for item in original_movements), Decimal("0.00"))
                if original_total != Decimal(str(current["paid_amount"])):
                    raise HTTPException(
                        status_code=409,
                        detail=(
                            "Los movimientos originales no coinciden con el valor pagado del gasto. "
                            f"Pagado registrado: {current['paid_amount']}; movimientos encontrados: {original_total}. "
                            "Se requiere conciliación antes de corregirlo."
                        ),
                    )
                original_ids = [item["id"] for item in original_movements]
                cursor.execute(
                    """SELECT reversal_of_movement_id FROM simple_cash_movements
                       WHERE business_id=%s AND reversal_of_movement_id=ANY(%s)""",
                    (identity["business_id"], original_ids),
                )
                if cursor.fetchone():
                    raise HTTPException(status_code=409, detail="Uno o más pagos originales ya fueron revertidos; no se puede repetir la corrección.")
                cursor.execute(
                    """SELECT id,name FROM financial_categories
                       WHERE id=%s AND business_id=%s AND category_type='EXPENSE' AND is_active=TRUE""",
                    (request.category_id, identity["business_id"]),
                )
                category = cursor.fetchone()
                if not category:
                    raise HTTPException(status_code=422, detail="Selecciona un concepto de gasto válido")
                # Lock every account touched by the original partial payments and the replacement.
                account_types = sorted({item["cash_location"] for item in original_movements} | {request.cash_location})
                cursor.execute(
                    """SELECT account_type FROM simple_cash_accounts
                       WHERE business_id=%s AND account_type=ANY(%s) AND is_active=TRUE
                       ORDER BY account_type FOR UPDATE""",
                    (identity["business_id"], account_types),
                )
                locked_accounts = {row["account_type"] for row in cursor.fetchall()}
                if locked_accounts != set(account_types):
                    raise HTTPException(status_code=409, detail="La cuenta de Caja o Banco seleccionada no está configurada o está inactiva.")
                for original in original_movements:
                    cursor.execute(
                        """INSERT INTO simple_cash_movements(
                             business_id,transaction_id,movement_type,cash_location,amount,movement_date,description,reversal_of_movement_id)
                           VALUES (%s,%s,'EXPENSE',%s,-%s,%s,%s,%s)
                           RETURNING id""",
                        (identity["business_id"], transaction_id, original["cash_location"], original["amount"],
                         original["movement_date"], "Reversión por corrección de gasto compartido", original["id"]),
                    )
                available = lock_and_get_cash_balance(
                    cursor, identity["business_id"], request.cash_location, request.transaction_date
                )
                if amount > available:
                    raise HTTPException(
                        status_code=409,
                        detail=f"Saldo insuficiente en {'Caja' if request.cash_location == 'CASH' else 'Banco'} después de revertir el pago anterior. Disponible: {available:,.2f} COP; nuevo gasto: {amount:,.2f} COP.",
                    )
                cursor.execute(
                    """INSERT INTO simple_cash_movements(
                         business_id,transaction_id,idempotency_key,movement_type,cash_location,amount,movement_date,description)
                       VALUES (%s,%s,%s,'EXPENSE',%s,%s,%s,%s)
                       RETURNING id""",
                    (identity["business_id"], transaction_id, uuid4(), request.cash_location, amount,
                     request.transaction_date, request.description.strip()),
                )
                cursor.execute(
                    """UPDATE financial_transactions
                       SET category_id=%s,description=%s,amount=%s,transaction_date=%s,third_party_name=%s,
                           paid_amount=%s,status='PAID',updated_at=now()
                       WHERE id=%s AND business_id=%s""",
                    (request.category_id, request.description.strip(), amount, request.transaction_date,
                     request.third_party_name, amount, transaction_id, identity["business_id"]),
                )
                # A prior distribution is reversed, never silently retained against the corrected amount.
                cursor.execute(
                    """UPDATE expense_allocation_batches b SET status='REVERSED'
                       FROM integration_source_records r
                       WHERE b.source_record_id=r.id AND b.business_id=%s AND b.status='POSTED'
                         AND r.business_id=%s AND r.source_system='AQUACONTA'
                         AND r.source_entity='expenses' AND r.source_external_id=%s""",
                    (identity["business_id"], identity["business_id"], str(transaction_id)),
                )
                payload = {
                    "fecha": request.transaction_date.isoformat(),
                    "descripcion": request.description.strip(),
                    "valor": str(amount),
                    "proveedor": request.third_party_name,
                    "lote_id": None,
                    "estanque_id": None,
                    "origen": "AQUACONTA",
                    "categoria": category["name"],
                    "cash_location": request.cash_location,
                }
                cursor.execute(
                    """INSERT INTO integration_source_records(
                         business_id,source_system,source_entity,source_external_id,payload)
                       VALUES (%s,'AQUACONTA','expenses',%s,%s)
                       ON CONFLICT (business_id,source_system,source_entity,source_external_id)
                       DO UPDATE SET payload=EXCLUDED.payload,synced_at=now()""",
                    (identity["business_id"], str(transaction_id), Jsonb(payload)),
                )
                before = {
                    "category_id": str(current["category_id"]),
                    "description": current["description"],
                    "amount": str(current["amount"]),
                    "transaction_date": current["transaction_date"].isoformat(),
                    "third_party_name": current["third_party_name"],
                    "cash_locations": sorted({item["cash_location"] for item in original_movements}),
                }
                after = {
                    "category_id": str(request.category_id),
                    "description": request.description.strip(),
                    "amount": str(amount),
                    "transaction_date": request.transaction_date.isoformat(),
                    "third_party_name": request.third_party_name,
                    "cash_location": request.cash_location,
                }
                cursor.execute(
                    """INSERT INTO audit_events(
                         business_id,actor_user_id,entity_type,entity_id,action,before_data,after_data,request_id)
                       VALUES (%s,%s,'financial_transaction',%s,'UPDATE',%s,%s,%s)""",
                    (identity["business_id"], identity["user_id"], transaction_id, Jsonb(before),
                     Jsonb({**after, "operation": "CORRECTED_PAID_SHARED_EXPENSE"}), request_id),
                )
    except HTTPException:
        raise
    except psycopg.Error as exc:
        logger.exception(
            "Error de base de datos al corregir gasto compartido; sqlstate=%s constraint=%s",
            exc.sqlstate,
            getattr(getattr(exc, "diag", None), "constraint_name", None),
        )
        raise HTTPException(status_code=503, detail="No fue posible corregir el gasto compartido y sus movimientos de caja o banco") from exc
    return {"status": "CORRECTED", "transaction_id": str(transaction_id), "allocation_status": "REVERSED"}


@app.post("/api/v1/finance/shared-expenses/{source_external_id}/allocations/equal",tags=["simple-finance"],status_code=201)
@app.post("/api/v1/integrations/biofloc/expenses/{source_external_id}/allocations/equal",tags=["integrations"],status_code=201,include_in_schema=False,deprecated=True,dependencies=[Depends(legacy_finance_disabled)])
def allocate_biofloc_expense_equally(
    source_external_id:str,
    identity:dict[str,str]=Depends(current_identity),
)->dict[str,Any]:
    require_write_role(identity)
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)",(identity["user_id"],str(uuid4())))
                cursor.execute(
                    """
                    SELECT id,payload FROM integration_source_records
                    WHERE business_id=%s AND source_system='AQUACONTA'
                      AND source_entity='expenses' AND source_external_id=%s
                      AND EXISTS (
                        SELECT 1 FROM financial_transactions t
                        WHERE t.business_id=integration_source_records.business_id
                          AND t.id::text=integration_source_records.source_external_id
                          AND t.transaction_type='EXPENSE' AND t.is_shared_expense=TRUE
                          AND t.status<>'CANCELLED' AND t.cycle_external_id IS NULL
                      )
                    FOR UPDATE
                    """,
                    (identity["business_id"],source_external_id),
                )
                source=cursor.fetchone()
                # Refresh the current transaction under row lock on every allocation update.
                cursor.execute(
                    """
                    SELECT t.id,t.transaction_date,t.description,t.amount,t.third_party_name,t.tank_external_id,
                           t.cycle_external_id,t.status,c.name AS category
                    FROM financial_transactions t JOIN financial_categories c ON c.id=t.category_id
                    WHERE t.business_id=%s AND t.id::text=%s AND t.transaction_type='EXPENSE'
                      AND t.is_shared_expense=TRUE AND lower(c.name) NOT LIKE '%%interes%%'
                      AND lower(c.name) NOT LIKE '%%financ%%'
                    FOR UPDATE OF t
                    """,
                    (identity["business_id"],source_external_id),
                )
                transaction=cursor.fetchone()
                if not transaction or transaction["cycle_external_id"] is not None or transaction["status"]=='CANCELLED':
                    raise HTTPException(status_code=404,detail="Expense not found in AquaConta or Biofloc")
                payload={
                    "fecha":transaction["transaction_date"].isoformat(),
                    "descripcion":transaction["description"],
                    "valor":str(transaction["amount"]),
                    "proveedor":transaction["third_party_name"],
                    "lote_id":None,
                    "estanque_id":transaction["tank_external_id"],
                    "origen":"AQUACONTA",
                    "categoria":transaction["category"],
                }
                cursor.execute(
                    """
                    INSERT INTO integration_source_records(
                      business_id,source_system,source_entity,source_external_id,payload
                    ) VALUES (%s,'AQUACONTA','expenses',%s,%s)
                    ON CONFLICT (business_id,source_system,source_entity,source_external_id)
                    DO UPDATE SET payload=EXCLUDED.payload,synced_at=now()
                    RETURNING id,payload
                    """,
                    (identity["business_id"],source_external_id,Jsonb(payload)),
                )
                source=cursor.fetchone()
                payload=source["payload"]
                if payload.get("lote_id") is not None:
                    raise HTTPException(status_code=409,detail="This expense is already directly associated with a production cycle")
                cursor.execute(
                    "SELECT id FROM expense_allocation_batches WHERE source_record_id=%s AND status='POSTED'",
                    (source["id"],),
                )
                if cursor.fetchone():
                    raise HTTPException(status_code=409,detail="This expense already has a posted allocation")
                amount=quantized_money(Decimal(str(payload.get("valor","0"))))
                if amount<=0:
                    raise HTTPException(status_code=422,detail="Source expense amount must be greater than zero")
                cursor.execute(
                    """
                    SELECT r.source_external_id,r.payload
                    FROM integration_source_records r
                    WHERE r.business_id=%s AND r.source_system='BIOFLOC_ERP'
                      AND r.source_entity='lots' AND r.source_deleted_at IS NULL
                    """,
                    (identity["business_id"],),
                )
                candidate_rows=cursor.fetchall()
                active_cycles=cycles_active_for_expense(
                    payload,
                    [{"source_external_id":row["source_external_id"],"payload":row["payload"]} for row in candidate_rows],
                )
                if not active_cycles:
                    raise HTTPException(status_code=409,detail="No active Biofloc cycles are available for this expense")
                shares=split_amount_equally(amount,len(active_cycles))
                cursor.execute(
                    """
                    INSERT INTO expense_allocation_batches(
                      business_id,source_record_id,total_amount,method,cycle_count,status,created_by
                    )
                    VALUES (%s,%s,%s,'EQUAL',%s,'DRAFT',%s) RETURNING id
                    """,
                    (identity["business_id"],source["id"],amount,len(active_cycles),identity["user_id"]),
                )
                batch_id=cursor.fetchone()["id"]
                allocated_percent=Decimal("0")
                for index,(cycle,share) in enumerate(zip(active_cycles,shares)):
                    if index==len(shares)-1:
                        percentage=Decimal("100")-allocated_percent
                    else:
                        percentage=(share/amount*Decimal("100")).quantize(Decimal("0.000001"),rounding=ROUND_HALF_UP)
                        allocated_percent+=percentage
                    cursor.execute(
                        """
                        INSERT INTO expense_allocations(batch_id,cycle_external_id,tank_external_id,amount,percentage)
                        VALUES (%s,%s,%s,%s,%s)
                        """,
                        (batch_id,cycle["cycle_external_id"],cycle["tank_external_id"],share,percentage),
                    )
                cursor.execute("UPDATE expense_allocation_batches SET status='POSTED' WHERE id=%s",(batch_id,))
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="Could not allocate Biofloc expense") from exc
    return {
        "status":"POSTED",
        "method":"EQUAL",
        "source_external_id":source_external_id,
        "total_amount":str(amount),
        "allocations":[
            {"cycle_external_id":cycle["cycle_external_id"],"amount":str(share)}
            for cycle,share in zip(active_cycles,shares)
        ],
    }



@app.put("/api/v1/finance/shared-expenses/{source_external_id}/allocations",tags=["simple-finance"])
@app.put("/api/v1/integrations/biofloc/expenses/{source_external_id}/allocations",tags=["integrations"],include_in_schema=False,deprecated=True,dependencies=[Depends(legacy_finance_disabled)])
def adjust_biofloc_expense_allocation(
    source_external_id:str,
    request:ManualExpenseAllocationRequest,
    identity:dict[str,str]=Depends(current_identity),
)->dict[str,Any]:
    require_write_role(identity)
    if len({item.cycle_external_id for item in request.allocations})!=len(request.allocations):
        raise HTTPException(status_code=422,detail="A cycle can only appear once in an allocation")
    amounts=[quantized_money(item.amount) for item in request.allocations]
    if any(amount<=0 for amount in amounts):
        raise HTTPException(status_code=422,detail="Every allocation must be greater than zero")
    total=sum(amounts,Decimal("0.00"))
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)",(identity["user_id"],str(uuid4())))
                cursor.execute(
                    """
                    SELECT t.id,t.transaction_date,t.description,t.amount,t.third_party_name,t.tank_external_id,
                           t.cycle_external_id,t.status,c.name AS category
                    FROM financial_transactions t
                    JOIN financial_categories c ON c.id=t.category_id
                    WHERE t.business_id=%s AND t.id::text=%s AND t.transaction_type='EXPENSE'
                      AND t.is_shared_expense=TRUE AND lower(c.name) NOT LIKE '%%interes%%'
                      AND lower(c.name) NOT LIKE '%%financ%%'
                    FOR UPDATE OF t
                    """,
                    (identity["business_id"],source_external_id),
                )
                transaction=cursor.fetchone()
                if not transaction or transaction["cycle_external_id"] is not None or transaction["status"]=="CANCELLED":
                    raise HTTPException(status_code=404,detail="Expense not found in AquaConta or Biofloc")
                payload={
                    "fecha":transaction["transaction_date"].isoformat(),
                    "descripcion":transaction["description"],
                    "valor":str(transaction["amount"]),
                    "proveedor":transaction["third_party_name"],
                    "lote_id":None,
                    "estanque_id":transaction["tank_external_id"],
                    "origen":"AQUACONTA",
                    "categoria":transaction["category"],
                }
                cursor.execute(
                    """
                    INSERT INTO integration_source_records(
                      business_id,source_system,source_entity,source_external_id,payload
                    ) VALUES (%s,'AQUACONTA','expenses',%s,%s)
                    ON CONFLICT (business_id,source_system,source_entity,source_external_id)
                    DO UPDATE SET payload=EXCLUDED.payload,synced_at=now()
                    RETURNING id,payload
                    """,
                    (identity["business_id"],source_external_id,Jsonb(payload)),
                )
                source=cursor.fetchone()
                if not source:
                    raise HTTPException(status_code=404,detail="Expense not found in AquaConta or Biofloc")
                payload=source["payload"]
                if payload.get("lote_id") is not None:
                    raise HTTPException(status_code=409,detail="A direct cycle cost cannot be redistributed")
                source_amount=quantized_money(Decimal(str(payload.get("valor","0"))))
                if total!=source_amount:
                    raise HTTPException(status_code=422,detail="Allocation amounts must reconcile exactly to the source expense")
                cursor.execute(
                    """
                    SELECT source_external_id,payload FROM integration_source_records
                    WHERE business_id=%s AND source_system='BIOFLOC_ERP' AND source_entity='lots' AND source_deleted_at IS NULL
                    """,
                    (identity["business_id"],),
                )
                lot_rows=cursor.fetchall()
                lots={str(row["payload"].get("codigo") or row["source_external_id"]):row["payload"] for row in lot_rows}
                eligible=cycles_active_for_expense(
                    payload,
                    [{"source_external_id":row["source_external_id"],"payload":row["payload"]} for row in lot_rows],
                )
                eligible_ids={cycle["cycle_external_id"] for cycle in eligible}
                for item in request.allocations:
                    lot=lots.get(item.cycle_external_id)
                    if not lot:
                        raise HTTPException(status_code=422,detail=f"Cycle {item.cycle_external_id} is not present in Biofloc")
                    if item.cycle_external_id not in eligible_ids:
                        raise HTTPException(status_code=422,detail=f"Cycle {item.cycle_external_id} was not active on the expense date")
                    if payload.get("estanque_id") is not None and str(lot.get("estanque_id"))!=str(payload.get("estanque_id")):
                        raise HTTPException(status_code=422,detail="Tank expense can only be assigned to cycles in the same tank")
                cursor.execute(
                    """
                    SELECT id,status FROM expense_allocation_batches
                    WHERE source_record_id=%s ORDER BY created_at DESC LIMIT 1 FOR UPDATE
                    """,
                    (source["id"],),
                )
                previous=cursor.fetchone()
                supersedes_id=None
                if previous:
                    supersedes_id=previous["id"]
                    if previous["status"]=="POSTED":
                        cursor.execute(
                            "UPDATE expense_allocation_batches SET status='REPLACED' WHERE id=%s",
                            (previous["id"],),
                        )
                cursor.execute(
                    """
                    INSERT INTO expense_allocation_batches(
                      business_id,source_record_id,total_amount,method,cycle_count,status,
                      supersedes_batch_id,created_by
                    )
                    VALUES (%s,%s,%s,'MANUAL',%s,'DRAFT',%s,%s) RETURNING id
                    """,
                    (identity["business_id"],source["id"],source_amount,len(request.allocations),supersedes_id,identity["user_id"]),
                )
                batch_id=cursor.fetchone()["id"]
                allocated_percent=Decimal("0")
                for index,(item,amount) in enumerate(zip(request.allocations,amounts)):
                    lot=lots[item.cycle_external_id]
                    if index==len(amounts)-1:
                        percentage=Decimal("100")-allocated_percent
                    else:
                        percentage=(amount/source_amount*Decimal("100")).quantize(Decimal("0.000001"),rounding=ROUND_HALF_UP)
                        allocated_percent+=percentage
                    cursor.execute(
                        """
                        INSERT INTO expense_allocations(batch_id,cycle_external_id,tank_external_id,amount,percentage)
                        VALUES (%s,%s,%s,%s,%s)
                        """,
                        (batch_id,item.cycle_external_id,str(lot.get("estanque_id")) if lot.get("estanque_id") is not None else None,amount,percentage),
                    )
                cursor.execute("UPDATE expense_allocation_batches SET status='POSTED' WHERE id=%s",(batch_id,))
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="Could not save manual expense allocation") from exc
    return {
        "status":"POSTED",
        "method":"MANUAL",
        "source_external_id":source_external_id,
        "total_amount":str(source_amount),
        "allocations":[{"cycle_external_id":item.cycle_external_id,"amount":str(amount)} for item,amount in zip(request.allocations,amounts)],
    }



@app.get("/api/v1/budgets",tags=["finance"],include_in_schema=False,deprecated=True,dependencies=[Depends(legacy_finance_disabled)])
def list_budgets(identity:dict[str,str]=Depends(current_identity))->dict[str,Any]:
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT b.id,b.name,b.year,b.status,b.created_at,
                           COUNT(bl.id)::integer AS line_count,
                           COALESCE(SUM(bl.amount),0)::numeric(18,2) AS annual_budget
                    FROM budgets b LEFT JOIN budget_lines bl ON bl.budget_id=b.id
                    WHERE b.business_id=%s
                    GROUP BY b.id ORDER BY b.year DESC,b.name
                    """,
                    (identity["business_id"],),
                )
                rows=cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="Could not load budgets") from exc
    return {"budgets":rows}


@app.get("/api/v1/budgets/{budget_id}",tags=["finance"],include_in_schema=False,deprecated=True,dependencies=[Depends(legacy_finance_disabled)])
def get_budget(budget_id:UUID,identity:dict[str,str]=Depends(current_identity))->dict[str,Any]:
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT id,name,year,status,created_at FROM budgets WHERE id=%s AND business_id=%s",(budget_id,identity["business_id"]))
                budget=cursor.fetchone()
                if not budget:
                    raise HTTPException(status_code=404,detail="Budget not found")
                cursor.execute(
                    """
                    SELECT bl.id,bl.account_id,ca.code AS account_code,ca.name AS account_name,
                           bl.month,bl.amount,bl.cycle_external_id
                    FROM budget_lines bl JOIN chart_accounts ca ON ca.id=bl.account_id
                    WHERE bl.budget_id=%s ORDER BY bl.month,ca.code
                    """,
                    (budget_id,),
                )
                lines=cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="Could not load budget details") from exc
    return {"budget":budget,"lines":lines}


@app.post("/api/v1/budgets",tags=["finance"],status_code=201,include_in_schema=False,deprecated=True,dependencies=[Depends(legacy_finance_disabled)])
def create_budget(request:BudgetRequest,identity:dict[str,str]=Depends(current_identity))->dict[str,Any]:
    require_write_role(identity)
    name=request.name.strip()
    if not name:
        raise HTTPException(status_code=422,detail="Budget name is required")
    keys=[(line.account_id,line.month,line.cycle_external_id or "") for line in request.lines]
    if len(set(keys))!=len(keys):
        raise HTTPException(status_code=422,detail="Budget contains duplicate account/month/cycle lines")
    normalized=[(line,quantized_money(line.amount)) for line in request.lines]
    account_ids={str(line.account_id) for line,_ in normalized}
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)",(identity["user_id"],str(uuid4())))
                cursor.execute(
                    """
                    SELECT id FROM chart_accounts WHERE business_id=%s
                      AND id=ANY(%s::uuid[]) AND is_active=TRUE AND allow_posting=TRUE
                    """,
                    (identity["business_id"],list(account_ids)),
                )
                valid={str(row["id"]) for row in cursor.fetchall()}
                if valid!=account_ids:
                    raise HTTPException(status_code=422,detail="A budget account is inactive or outside this business")
                cursor.execute(
                    "INSERT INTO budgets(business_id,name,year,status) VALUES (%s,%s,%s,'DRAFT') RETURNING id",
                    (identity["business_id"],name,request.year),
                )
                budget_id=cursor.fetchone()["id"]
                for line,amount in normalized:
                    cursor.execute(
                        """
                        INSERT INTO budget_lines(budget_id,account_id,month,amount,cycle_external_id)
                        VALUES (%s,%s,%s,%s,%s)
                        """,
                        (budget_id,line.account_id,line.month,amount,line.cycle_external_id),
                    )
    except psycopg.errors.UniqueViolation as exc:
        raise HTTPException(status_code=409,detail="A budget with this name and year already exists") from exc
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="Could not create budget") from exc
    return {"id":str(budget_id),"name":name,"year":request.year,"status":"DRAFT","line_count":len(normalized)}


@app.post("/api/v1/budgets/{budget_id}/activate",tags=["finance"],include_in_schema=False,deprecated=True,dependencies=[Depends(legacy_finance_disabled)])
def activate_budget(budget_id:UUID,identity:dict[str,str]=Depends(current_identity))->dict[str,str]:
    require_write_role(identity)
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)",(identity["user_id"],str(uuid4())))
                cursor.execute("SELECT COUNT(*) AS lines FROM budget_lines WHERE budget_id=%s",(budget_id,))
                count=cursor.fetchone()["lines"]
                if not count:
                    raise HTTPException(status_code=409,detail="Budget has no lines")
                cursor.execute(
                    "UPDATE budgets SET status='ACTIVE' WHERE id=%s AND business_id=%s AND status='DRAFT' RETURNING id",
                    (budget_id,identity["business_id"]),
                )
                row=cursor.fetchone()
                if not row:
                    raise HTTPException(status_code=404,detail="Draft budget not found")
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="Could not activate budget") from exc
    return {"id":str(budget_id),"status":"ACTIVE"}



@app.get("/api/v1/loans",tags=["finance"],include_in_schema=False,deprecated=True,dependencies=[Depends(legacy_finance_disabled)])
def list_loans(identity:dict[str,str]=Depends(current_identity))->dict[str,Any]:
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT l.id,l.lender_name,l.description,l.principal_amount,l.annual_interest_rate,
                           l.start_date,l.maturity_date,l.status,t.legal_name AS third_party_name,
                           COUNT(i.id)::integer AS installment_count,
                           COALESCE(SUM(i.principal_amount+i.interest_amount-i.paid_amount),0)::numeric(18,2) AS outstanding_balance,
                           MIN(i.due_date) FILTER (WHERE i.status<>'PAID') AS next_due_date
                    FROM loans l LEFT JOIN loan_installments i ON i.loan_id=l.id
                    LEFT JOIN third_parties t ON t.id=l.third_party_id
                    WHERE l.business_id=%s
                    GROUP BY l.id,t.legal_name ORDER BY l.start_date DESC
                    """,
                    (identity["business_id"],),
                )
                rows=cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="Could not load loans") from exc
    return {"loans":rows}


@app.get("/api/v1/loans/{loan_id}",tags=["finance"],include_in_schema=False,deprecated=True,dependencies=[Depends(legacy_finance_disabled)])
def get_loan(loan_id:UUID,identity:dict[str,str]=Depends(current_identity))->dict[str,Any]:
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT id,lender_name,description,principal_amount,annual_interest_rate,start_date,maturity_date,status,third_party_id FROM loans WHERE id=%s AND business_id=%s",
                    (loan_id,identity["business_id"]),
                )
                loan=cursor.fetchone()
                if not loan:
                    raise HTTPException(status_code=404,detail="Loan not found")
                cursor.execute(
                    """
                    SELECT id,installment_number,due_date,principal_amount,interest_amount,paid_amount,status,
                           (principal_amount+interest_amount-paid_amount)::numeric(18,2) AS remaining_amount
                    FROM loan_installments WHERE loan_id=%s ORDER BY installment_number
                    """,
                    (loan_id,),
                )
                installments=cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="Could not load loan details") from exc
    return {"loan":loan,"installments":installments}


@app.post("/api/v1/loans",tags=["finance"],status_code=201,include_in_schema=False,deprecated=True,dependencies=[Depends(legacy_finance_disabled)])
def create_loan(request:LoanRequest,identity:dict[str,str]=Depends(current_identity))->dict[str,Any]:
    require_write_role(identity)
    principal=quantized_money(request.principal_amount)
    if principal<=0:
        raise HTTPException(status_code=422,detail="Loan principal must be greater than zero")
    interest_rate=request.annual_interest_rate.quantize(Decimal("0.00001"),rounding=ROUND_HALF_UP)
    maturity_date=add_calendar_months(request.start_date,request.term_months)
    base_principal=(principal/Decimal(request.term_months)).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)",(identity["user_id"],str(uuid4())))
                cursor.execute(
                    "SELECT ledger_account_id FROM cash_accounts WHERE id=%s AND business_id=%s AND is_active=TRUE",
                    (request.cash_account_id,identity["business_id"]),
                )
                cash=cursor.fetchone()
                if not cash or not cash["ledger_account_id"]:
                    raise HTTPException(status_code=422,detail="Selected cash or bank account is unavailable")
                if request.third_party_id:
                    cursor.execute("SELECT id FROM third_parties WHERE id=%s AND business_id=%s AND is_active=TRUE",(request.third_party_id,identity["business_id"]))
                    if not cursor.fetchone():
                        raise HTTPException(status_code=422,detail="Lender is inactive or outside this business")
                cursor.execute(
                    "SELECT id FROM chart_accounts WHERE business_id=%s AND code='2205' AND is_active=TRUE AND allow_posting=TRUE",
                    (identity["business_id"],),
                )
                liability=cursor.fetchone()
                if not liability:
                    raise HTTPException(status_code=503,detail="Loan liability account 2205 is unavailable")
                cursor.execute(
                    "INSERT INTO accounting_periods(business_id,year,month,status) VALUES (%s,%s,%s,'OPEN') ON CONFLICT (business_id,year,month) DO NOTHING",
                    (identity["business_id"],request.start_date.year,request.start_date.month),
                )
                cursor.execute(
                    "SELECT id,status FROM accounting_periods WHERE business_id=%s AND year=%s AND month=%s",
                    (identity["business_id"],request.start_date.year,request.start_date.month),
                )
                period=cursor.fetchone()
                if not period or period["status"]!="OPEN":
                    raise HTTPException(status_code=409,detail="Loan start date falls in a closed accounting period")
                cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))",(identity["business_id"],))
                cursor.execute("SELECT COALESCE(MAX(voucher_number),0)+1 AS next_number FROM vouchers WHERE business_id=%s",(identity["business_id"],))
                voucher_number=cursor.fetchone()["next_number"]
                cursor.execute(
                    """
                    INSERT INTO vouchers(business_id,period_id,voucher_number,voucher_type,voucher_date,description,status,created_by)
                    VALUES (%s,%s,%s,'GENERAL',%s,%s,'DRAFT',%s) RETURNING id
                    """,
                    (identity["business_id"],period["id"],voucher_number,request.start_date,"Desembolso de préstamo: "+request.lender_name,identity["user_id"]),
                )
                voucher_id=cursor.fetchone()["id"]
                cursor.execute(
                    """
                    INSERT INTO journal_lines(voucher_id,line_number,account_id,third_party_id,description,debit,credit)
                    VALUES (%s,1,%s,%s,%s,%s,0),(%s,2,%s,%s,%s,0,%s)
                    """,
                    (voucher_id,cash["ledger_account_id"],request.third_party_id,request.description,principal,
                     voucher_id,liability["id"],request.third_party_id,request.description,principal),
                )
                cursor.execute("UPDATE vouchers SET status='POSTED' WHERE id=%s",(voucher_id,))
                cursor.execute(
                    """
                    INSERT INTO loans(business_id,third_party_id,lender_name,description,principal_amount,annual_interest_rate,start_date,maturity_date)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
                    """,
                    (identity["business_id"],request.third_party_id,request.lender_name.strip(),request.description.strip(),principal,interest_rate,request.start_date,maturity_date),
                )
                loan_id=cursor.fetchone()["id"]
                outstanding=principal
                for installment_number in range(1,request.term_months+1):
                    installment_principal=principal-base_principal*(request.term_months-1) if installment_number==request.term_months else base_principal
                    interest=(outstanding*interest_rate/Decimal("1200")).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)
                    due_date=add_calendar_months(request.start_date,installment_number)
                    cursor.execute(
                        """
                        INSERT INTO loan_installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
                        VALUES (%s,%s,%s,%s,%s)
                        """,
                        (loan_id,installment_number,due_date,installment_principal,interest),
                    )
                    outstanding-=installment_principal
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="Could not create loan and amortization schedule") from exc
    return {"id":str(loan_id),"lender_name":request.lender_name,"principal_amount":str(principal),"term_months":request.term_months,"maturity_date":maturity_date.isoformat(),"voucher_number":voucher_number,"status":"ACTIVE"}


@app.post("/api/v1/loans/{loan_id}/installments/{installment_number}/pay",tags=["finance"],status_code=201,include_in_schema=False,deprecated=True,dependencies=[Depends(legacy_finance_disabled)])
def pay_loan_installment(
    loan_id:UUID,
    installment_number:int,
    request:LoanInstallmentPaymentRequest,
    identity:dict[str,str]=Depends(current_identity),
)->dict[str,Any]:
    require_write_role(identity)
    amount=quantized_money(request.amount)
    if amount<=0:
        raise HTTPException(status_code=422,detail="Payment amount must be greater than zero")
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)",(identity["user_id"],str(uuid4())))
                cursor.execute(
                    """
                    SELECT l.id,l.business_id,l.third_party_id,i.id AS installment_id,i.principal_amount,
                           i.interest_amount,i.paid_amount,i.status
                    FROM loans l JOIN loan_installments i ON i.loan_id=l.id
                    WHERE l.id=%s AND l.business_id=%s AND i.installment_number=%s
                    FOR UPDATE OF i
                    """,
                    (loan_id,identity["business_id"],installment_number),
                )
                installment=cursor.fetchone()
                if not installment or installment["status"]=="PAID":
                    raise HTTPException(status_code=404,detail="Open loan installment not found")
                cursor.execute(
                    "SELECT ledger_account_id FROM cash_accounts WHERE id=%s AND business_id=%s AND is_active=TRUE",
                    (request.cash_account_id,identity["business_id"]),
                )
                cash=cursor.fetchone()
                if not cash or not cash["ledger_account_id"]:
                    raise HTTPException(status_code=422,detail="Selected cash or bank account is unavailable")
                interest_paid=min(installment["paid_amount"],installment["interest_amount"])
                principal_paid=max(installment["paid_amount"]-installment["interest_amount"],Decimal("0"))
                interest_remaining=installment["interest_amount"]-interest_paid
                principal_remaining=installment["principal_amount"]-principal_paid
                remaining=interest_remaining+principal_remaining
                if amount>remaining:
                    raise HTTPException(status_code=422,detail="Payment exceeds the remaining installment balance")
                interest_portion=min(amount,interest_remaining)
                principal_portion=amount-interest_portion

                cursor.execute(
                    "INSERT INTO accounting_periods(business_id,year,month,status) VALUES (%s,%s,%s,'OPEN') ON CONFLICT (business_id,year,month) DO NOTHING",
                    (identity["business_id"],request.payment_date.year,request.payment_date.month),
                )
                cursor.execute(
                    "SELECT id,status FROM accounting_periods WHERE business_id=%s AND year=%s AND month=%s",
                    (identity["business_id"],request.payment_date.year,request.payment_date.month),
                )
                period=cursor.fetchone()
                if not period or period["status"]!="OPEN":
                    raise HTTPException(status_code=409,detail="Payment date falls in a closed accounting period")
                cursor.execute(
                    "SELECT id,code FROM chart_accounts WHERE business_id=%s AND code IN ('2205','6120') AND is_active=TRUE AND allow_posting=TRUE",
                    (identity["business_id"],),
                )
                ledger={row["code"]:row["id"] for row in cursor.fetchall()}
                if "2205" not in ledger or (interest_portion>0 and "6120" not in ledger):
                    raise HTTPException(status_code=503,detail="Loan or interest ledger account is unavailable")
                cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))",(identity["business_id"],))
                cursor.execute("SELECT COALESCE(MAX(voucher_number),0)+1 AS next_number FROM vouchers WHERE business_id=%s",(identity["business_id"],))
                voucher_number=cursor.fetchone()["next_number"]
                cursor.execute(
                    """
                    INSERT INTO vouchers(business_id,period_id,voucher_number,voucher_type,voucher_date,description,status,created_by)
                    VALUES (%s,%s,%s,'PAYMENT',%s,%s,'DRAFT',%s) RETURNING id
                    """,
                    (identity["business_id"],period["id"],voucher_number,request.payment_date,request.description or "Pago de cuota de préstamo",identity["user_id"]),
                )
                voucher_id=cursor.fetchone()["id"]
                line_number=1
                if interest_portion>0:
                    cursor.execute(
                        "INSERT INTO journal_lines(voucher_id,line_number,account_id,third_party_id,description,debit,credit) VALUES (%s,%s,%s,%s,%s,%s,0)",
                        (voucher_id,line_number,ledger["6120"],installment["third_party_id"],"Intereses de préstamo",interest_portion),
                    )
                    line_number+=1
                if principal_portion>0:
                    cursor.execute(
                        "INSERT INTO journal_lines(voucher_id,line_number,account_id,third_party_id,description,debit,credit) VALUES (%s,%s,%s,%s,%s,%s,0)",
                        (voucher_id,line_number,ledger["2205"],installment["third_party_id"],"Abono a capital de préstamo",principal_portion),
                    )
                    line_number+=1
                cursor.execute(
                    "INSERT INTO journal_lines(voucher_id,line_number,account_id,third_party_id,description,debit,credit) VALUES (%s,%s,%s,%s,%s,0,%s)",
                    (voucher_id,line_number,cash["ledger_account_id"],installment["third_party_id"],request.description or "Pago de cuota de préstamo",amount),
                )
                cursor.execute("UPDATE vouchers SET status='POSTED' WHERE id=%s",(voucher_id,))
                cursor.execute(
                    """
                    INSERT INTO payments(business_id,payment_type,cash_account_id,third_party_id,payment_date,amount,reference,description,voucher_id,loan_installment_id)
                    VALUES (%s,'DISBURSEMENT',%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
                    """,
                    (identity["business_id"],request.cash_account_id,installment["third_party_id"],request.payment_date,amount,request.reference,request.description,voucher_id,installment["installment_id"]),
                )
                payment_id=cursor.fetchone()["id"]
                new_paid=installment["paid_amount"]+amount
                new_status="PAID" if new_paid==installment["principal_amount"]+installment["interest_amount"] else "PARTIAL"
                cursor.execute("UPDATE loan_installments SET paid_amount=%s,status=%s WHERE id=%s",(new_paid,new_status,installment["installment_id"]))
                cursor.execute(
                    "UPDATE loans SET status='PAID' WHERE id=%s AND NOT EXISTS (SELECT 1 FROM loan_installments WHERE loan_id=%s AND status<>'PAID')",
                    (loan_id,loan_id),
                )
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="Could not record loan installment payment") from exc
    return {"payment_id":str(payment_id),"voucher_number":voucher_number,"amount":str(amount),"principal_paid":str(principal_portion),"interest_paid":str(interest_portion),"installment_status":new_status}



@app.get("/api/v1/budgets/{budget_id}/performance",tags=["reports"],include_in_schema=False,deprecated=True,dependencies=[Depends(legacy_finance_disabled)])
def budget_performance(budget_id:UUID,identity:dict[str,str]=Depends(current_identity))->dict[str,Any]:
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT id,name,year,status FROM budgets WHERE id=%s AND business_id=%s",(budget_id,identity["business_id"]))
                budget=cursor.fetchone()
                if not budget:
                    raise HTTPException(status_code=404,detail="Budget not found")
                cursor.execute(
                    """
                    SELECT bl.id,bl.month,bl.amount,bl.cycle_external_id,
                           ca.code AS account_code,ca.name AS account_name,ca.nature,
                           COALESCE(SUM(CASE
                             WHEN ca.nature IN ('ASSET','COST','EXPENSE') THEN fl.debit-fl.credit
                             ELSE fl.credit-fl.debit
                           END),0)::numeric(18,2) AS actual_amount
                    FROM budget_lines bl
                    JOIN chart_accounts ca ON ca.id=bl.account_id
                    LEFT JOIN v_financial_ledger fl
                      ON fl.business_id=%s AND fl.account_id=bl.account_id
                     AND fl.period_month=make_date(%s,bl.month,1)
                     AND (bl.cycle_external_id IS NULL OR fl.cycle_external_id=bl.cycle_external_id)
                    WHERE bl.budget_id=%s
                    GROUP BY bl.id,ca.code,ca.name,ca.nature
                    ORDER BY bl.month,ca.code
                    """,
                    (identity["business_id"],budget["year"],budget_id),
                )
                rows=cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="Could not calculate budget performance") from exc
    lines=[]
    for row in rows:
        budget_amount=row["amount"]
        actual_amount=row["actual_amount"]
        lines.append({
            **row,
            "budget_amount":str(budget_amount),
            "actual_amount":str(actual_amount),
            "variance":str(budget_amount-actual_amount),
        })
    return {"budget":budget,"lines":lines}


# Simple financial management endpoints: no account codes or double-entry concepts.
class SimpleTransactionRequest(BaseModel):
    category_id: UUID
    transaction_type: Literal["INCOME", "EXPENSE"]
    description: str = Field(min_length=3, max_length=240)
    amount: Decimal = Field(gt=0, le=Decimal("9999999999999999"))
    transaction_date: date
    due_date: date | None = None
    cycle_external_id: str | None = Field(default=None, max_length=100)
    tank_external_id: str | None = Field(default=None, max_length=100)
    third_party_name: str | None = Field(default=None, max_length=180)
    is_shared_expense: bool = False
    quantity_kg: Decimal | None = Field(default=None, gt=0, le=Decimal("999999999"))
    unit_price_per_kg: Decimal | None = Field(default=None, gt=0, le=Decimal("999999999999"))
    record_immediately: bool = False
    cash_location: Literal["CASH","BANK"] | None = None
    register_fixed_asset: bool = False
    fixed_asset_name: str | None = Field(default=None, min_length=2, max_length=160)

    @model_validator(mode="after")
    def validate_recording_mode(self):
        if self.record_immediately and self.cash_location is None:
            raise ValueError("Selecciona Caja o Banco para registrar un movimiento realizado")
        if not self.record_immediately and self.cash_location is not None:
            raise ValueError("La cuenta solo se indica para movimientos ya realizados")
        return self


def validate_cash_movement_date(
    movement_date: date,
    opening_date: date,
    opening_balance_configured: bool,
    cash_location: str,
) -> None:
    """Prevent cash movements from silently falling outside the configured balance period."""
    if opening_balance_configured and movement_date < opening_date:
        account_label = "caja" if cash_location == "CASH" else "banco"
        raise HTTPException(
            status_code=409,
            detail=(
                f"La fecha del movimiento ({movement_date.isoformat()}) es anterior "
                f"a la fecha de inicio de {account_label} ({opening_date.isoformat()}). "
                "Corrige la fecha del movimiento o revisa la fecha del saldo inicial."
            ),
        )


def lock_and_get_cash_balance(cursor: Any, business_id: str, cash_location: str, movement_date: date | None = None) -> Decimal:
    """Lock one cash account and return its current available balance."""
    cursor.execute(
        """SELECT account_type,opening_balance,opening_date,opening_balance_configured
           FROM simple_cash_accounts
           WHERE business_id=%s AND account_type=%s AND is_active=TRUE
           FOR UPDATE""",
        (business_id,cash_location),
    )
    account=cursor.fetchone()
    if not account:
        raise HTTPException(status_code=409,detail="La cuenta seleccionada no está configurada o se encuentra inactiva.")
    if movement_date is not None:
        validate_cash_movement_date(movement_date,account["opening_date"],account["opening_balance_configured"],cash_location)
    cursor.execute(
        """SELECT (%s::numeric + COALESCE(SUM(
                 CASE WHEN movement_type='INCOME' THEN amount
                      WHEN movement_type='EXPENSE' THEN -amount ELSE 0 END
               ),0))::numeric(18,2) AS balance
           FROM simple_cash_movements
           WHERE business_id=%s AND cash_location=%s
             AND (%s::boolean=FALSE OR movement_date>=%s::date)""",
        (account["opening_balance"] if account["opening_balance_configured"] else Decimal("0"),
         business_id,cash_location,account["opening_balance_configured"],account["opening_date"]),
    )
    return quantized_money(cursor.fetchone()["balance"])


class InventoryPurchaseItemRequest(BaseModel):
    source_product_id: str = Field(min_length=1, max_length=100)
    product_code: str = Field(min_length=1, max_length=100)
    product_name: str = Field(min_length=1, max_length=180)
    unit: str = Field(min_length=1, max_length=30)
    quantity: Decimal = Field(gt=0, le=Decimal("999999999"))
    unit_cost: Decimal = Field(ge=0, le=Decimal("999999999999"))


class InventoryPurchaseRequest(BaseModel):
    category_id: UUID
    description: str = Field(min_length=3, max_length=240)
    transaction_date: date
    due_date: date | None = None
    third_party_name: str | None = Field(default=None, max_length=180)
    items: list[InventoryPurchaseItemRequest] = Field(min_length=1, max_length=100)
    record_immediately: bool = False
    cash_location: Literal["CASH", "BANK"] | None = None

    @model_validator(mode="after")
    def validate_payment_mode(self):
        if self.record_immediately and self.cash_location is None:
            raise ValueError("Selecciona Caja o Banco para registrar el pago realizado")
        if not self.record_immediately and self.cash_location is not None:
            raise ValueError("La cuenta solo se indica cuando la compra queda pendiente de pago")
        if self.due_date and self.due_date < self.transaction_date:
            raise ValueError("La fecha de vencimiento no puede ser anterior a la compra")
        product_ids=[item.source_product_id for item in self.items]
        if len(product_ids)!=len(set(product_ids)):
            raise ValueError("No repitas un mismo producto en el detalle de la compra")
        return self


class SimpleSettlementRequest(BaseModel):
    idempotency_key: UUID
    amount: Decimal = Field(gt=0)
    movement_date: date
    cash_location: Literal["CASH", "BANK"]
    description: str | None = Field(default=None, max_length=240)


class SimpleCategoryRequest(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    category_type: Literal["INCOME", "EXPENSE"]


@app.get("/api/v1/finance/categories", tags=["simple-finance"])
def simple_finance_categories(identity: dict[str, str] = Depends(current_identity)) -> dict[str, Any]:
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """SELECT id,name,category_type,is_default FROM financial_categories
                       WHERE business_id=%s AND is_active=TRUE ORDER BY category_type,name""",
                    (identity["business_id"],),
                )
                rows = cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="No fue posible cargar las categorías") from exc
    return {"categories": rows}


@app.post("/api/v1/finance/categories", tags=["simple-finance"], status_code=201)
def create_simple_finance_category(request: SimpleCategoryRequest, identity: dict[str, str] = Depends(current_identity)) -> dict[str, Any]:
    require_write_role(identity)
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """INSERT INTO financial_categories(business_id,name,category_type)
                       VALUES (%s,%s,%s) RETURNING id,name,category_type,is_default""",
                    (identity["business_id"], request.name.strip(), request.category_type),
                )
                row = cursor.fetchone()
    except psycopg.errors.UniqueViolation as exc:
        raise HTTPException(status_code=409, detail="Ya existe una categoría con ese nombre") from exc
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="No fue posible guardar la categoría") from exc
    return {"category": row}



@app.get("/api/v1/finance/inventory-purchases", tags=["simple-finance"])
def list_inventory_purchases(identity: dict[str,str] = Depends(current_identity)) -> dict[str,Any]:
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT t.id,t.description,t.amount,t.transaction_date,t.due_date,t.status,
                           t.paid_amount,t.third_party_name,c.name AS category_name,
                           COALESCE(jsonb_agg(jsonb_build_object(
                             'source_product_id',i.source_product_id,'product_code',i.product_code,
                             'product_name',i.product_name,'unit',i.unit,'quantity',i.quantity,
                             'unit_cost',i.unit_cost,'line_total',i.line_total,
                             'source_purchase_id',i.source_purchase_id
                           ) ORDER BY i.product_name) FILTER (WHERE i.id IS NOT NULL),'[]'::jsonb) AS items
                    FROM financial_transactions t
                    JOIN financial_categories c ON c.id=t.category_id
                    LEFT JOIN inventory_purchase_items i ON i.transaction_id=t.id AND i.business_id=t.business_id
                    WHERE t.business_id=%s AND t.transaction_type='EXPENSE'
                      AND t.status<>'CANCELLED'
                    GROUP BY t.id,c.name
                    HAVING COUNT(i.id)>0
                    ORDER BY t.transaction_date DESC,t.created_at DESC
                    """,
                    (identity["business_id"],),
                )
                rows=cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="No fue posible consultar las compras de inventario") from exc
    return {"purchases":rows}


@app.post("/api/v1/finance/inventory-purchases", tags=["simple-finance"], status_code=201)
def create_inventory_purchase(request: InventoryPurchaseRequest, identity: dict[str,str] = Depends(current_identity)) -> dict[str,Any]:
    require_write_role(identity)
    line_rows=[]
    total=Decimal("0.00")
    for item in request.items:
        line_total=quantized_money(item.quantity*item.unit_cost)
        total+=line_total
        line_rows.append((item,line_total))
    total=quantized_money(total)
    if total<=0:
        raise HTTPException(status_code=422,detail="El total de la compra debe ser mayor que cero")
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)",(identity["user_id"],str(uuid4())))
                cursor.execute(
                    """SELECT id,name FROM financial_categories
                       WHERE id=%s AND business_id=%s AND category_type='EXPENSE' AND is_active=TRUE""",
                    (request.category_id,identity["business_id"]),
                )
                category=cursor.fetchone()
                if not category or category["name"] not in {"Alimento","Alevinos","Insumos de biofloc"}:
                    raise HTTPException(status_code=422,detail="Selecciona una categoría de compra de inventario: Alimento, Alevinos o Insumos de biofloc")
                for item in request.items:
                    cursor.execute(
                        """SELECT payload FROM integration_source_records
                           WHERE business_id=%s AND source_system='BIOFLOC_ERP'
                             AND source_entity='inventory_stock' AND source_external_id=%s
                             AND source_deleted_at IS NULL""",
                        (identity["business_id"],item.source_product_id),
                    )
                    product_row=cursor.fetchone()
                    if not product_row:
                        raise HTTPException(status_code=422,detail=f"El producto {item.product_code} no existe en el catálogo sincronizado de Biofloc")
                    product=product_row["payload"] or {}
                    expected_category=(
                        "Alimento" if str(product.get("codigo") or "").upper().startswith("AL-")
                        else "Alevinos" if str(product.get("codigo") or "").upper().startswith("A-")
                        else "Insumos de biofloc" if str(product.get("codigo") or "").upper().startswith("BF-")
                        else None
                    )
                    expected_unit=str(product.get("unidad_comercial") or product.get("unidad") or "")
                    if str(product.get("producto_id"))!=item.source_product_id or str(product.get("codigo"))!=item.product_code or str(product.get("nombre"))!=item.product_name or expected_unit!=item.unit or expected_category!=category["name"]:
                        raise HTTPException(status_code=422,detail=f"El producto {item.product_code} no coincide con el catálogo o la categoría seleccionada")
                if request.record_immediately:
                    available=lock_and_get_cash_balance(cursor,identity["business_id"],request.cash_location,request.transaction_date)
                    if total>available:
                        raise HTTPException(status_code=409,detail=f"Saldo insuficiente en {'Caja' if request.cash_location=='CASH' else 'Banco'}. Disponible: {available:,.2f} COP; compra: {total:,.2f} COP.")
                cursor.execute(
                    """INSERT INTO financial_transactions(
                         business_id,category_id,transaction_type,description,amount,transaction_date,due_date,
                         third_party_name,paid_amount,status)
                       VALUES (%s,%s,'EXPENSE',%s,%s,%s,%s,%s,%s,%s)
                       RETURNING id,description,amount,transaction_date,due_date,status,paid_amount""",
                    (identity["business_id"],request.category_id,request.description.strip(),total,
                     request.transaction_date,request.due_date,request.third_party_name.strip() if request.third_party_name else None,
                     total if request.record_immediately else Decimal("0.00"),
                     "PAID" if request.record_immediately else "PENDING"),
                )
                transaction=cursor.fetchone()
                for item,line_total in line_rows:
                    cursor.execute(
                        """INSERT INTO inventory_purchase_items(
                             business_id,transaction_id,source_product_id,product_code,product_name,unit,
                             quantity,unit_cost,line_total)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (identity["business_id"],transaction["id"],item.source_product_id,item.product_code.strip(),
                         item.product_name.strip(),item.unit.strip(),item.quantity,item.unit_cost,line_total),
                    )
                if request.record_immediately:
                    cursor.execute(
                        """INSERT INTO simple_cash_movements(
                             business_id,transaction_id,movement_type,cash_location,amount,movement_date,description)
                           VALUES (%s,%s,'EXPENSE',%s,%s,%s,%s)""",
                        (identity["business_id"],transaction["id"],request.cash_location,total,
                         request.transaction_date,request.description.strip()),
                    )
    except HTTPException:
        raise
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="No fue posible registrar la compra de inventario") from exc
    return {"transaction":transaction,"items":[
        {"source_product_id":item.source_product_id,"product_code":item.product_code,
         "product_name":item.product_name,"unit":item.unit,"quantity":str(item.quantity),
         "unit_cost":str(item.unit_cost),"line_total":str(line_total)}
        for item,line_total in line_rows
    ],"total":str(total),"physical_inventory_updated":False}


@app.get("/api/v1/finance/transactions", tags=["simple-finance"])
def list_simple_finance_transactions(
    cycle_external_id: str | None = None,
    month: str | None = None,
    transaction_type: Literal["INCOME", "EXPENSE"] | None = None,
    category_name: str | None = None,
    open_only: bool = False,
    exclude_owner_contributions: bool = False,
    identity: dict[str, str] = Depends(current_identity),
) -> dict[str, Any]:
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """SELECT t.id,t.transaction_type,t.description,t.amount,t.quantity_kg,t.unit_price_per_kg,t.transaction_date,t.due_date,
                              t.cycle_external_id,t.tank_external_id,t.third_party_name,t.status,t.paid_amount,t.simple_loan_id,
                              (t.amount-t.paid_amount)::numeric(18,2) AS pending_amount,
                              c.name AS category_name,c.id AS category_id
                       FROM financial_transactions t JOIN financial_categories c ON c.id=t.category_id
                       WHERE t.business_id=%s
                         AND (%s::text IS NULL OR t.cycle_external_id=%s)
                         AND (%s::date IS NULL OR date_trunc('month',t.transaction_date)::date=%s::date)
                         AND (%s::text IS NULL OR t.transaction_type=%s)
                         AND (%s::text IS NULL OR c.name=%s)
                         AND (%s::boolean=FALSE OR (t.status NOT IN ('PAID','CANCELLED') AND t.amount>t.paid_amount))
                         AND (%s::boolean=FALSE OR c.name<>'Aportes del propietario')
                       ORDER BY t.transaction_date DESC,t.created_at DESC""",
                    (identity["business_id"], cycle_external_id, cycle_external_id,
                     f"{month}-01" if month else None, f"{month}-01" if month else None,
                     transaction_type, transaction_type, category_name, category_name, open_only, exclude_owner_contributions),
                )
                rows = cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="No fue posible consultar los movimientos") from exc
    return {"transactions": rows}


@app.post("/api/v1/finance/transactions", tags=["simple-finance"], status_code=201)
def create_simple_finance_transaction(request: SimpleTransactionRequest, identity: dict[str, str] = Depends(current_identity)) -> dict[str, Any]:
    require_write_role(identity)
    if request.due_date and request.due_date < request.transaction_date:
        raise HTTPException(status_code=422, detail="La fecha de vencimiento no puede ser anterior a la operación")
    if request.record_immediately and request.cash_location is None:
        raise HTTPException(status_code=422,detail="Selecciona si el dinero entró o salió por Caja o Banco")
    if not request.record_immediately and request.cash_location is not None:
        raise HTTPException(status_code=422,detail="La cuenta solo se indica cuando el movimiento se registra como realizado")
    if request.is_shared_expense and request.cycle_external_id:
        raise HTTPException(status_code=422, detail="Un gasto compartido no puede asociarse directamente a un ciclo; distribúyelo desde Gastos compartidos")
    if request.is_shared_expense and not request.record_immediately:
        raise HTTPException(status_code=422, detail="Los gastos compartidos se registran como pagados; las obligaciones pendientes deben registrarse en Cuentas por pagar")
    if request.register_fixed_asset:
        if request.transaction_type != "EXPENSE" or not request.record_immediately:
            raise HTTPException(status_code=422,detail="Una compra de activo fijo debe ser un gasto ya pagado desde Caja o Banco")
        if not request.fixed_asset_name or not request.fixed_asset_name.strip():
            raise HTTPException(status_code=422,detail="Indica el nombre del activo fijo")
        if request.is_shared_expense or request.cycle_external_id:
            raise HTTPException(status_code=422,detail="Una compra de activo fijo no puede marcarse como gasto compartido ni asociarse a un ciclo")
    elif request.fixed_asset_name:
        raise HTTPException(status_code=422,detail="El nombre del activo solo se envía al registrar un activo fijo")
    amount = quantized_money(request.amount)
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)",(identity["user_id"],str(uuid4())))
                cursor.execute(
                    """SELECT id,name FROM financial_categories
                       WHERE id=%s AND business_id=%s AND category_type=%s AND is_active=TRUE""",
                    (request.category_id, identity["business_id"], request.transaction_type),
                )
                category=cursor.fetchone()
                if not category:
                    raise HTTPException(status_code=422, detail="La categoría no corresponde al tipo de movimiento")
                if request.transaction_type=="EXPENSE" and category["name"] in {"Alimento","Alevinos","Insumos de biofloc"}:
                    raise HTTPException(status_code=422,detail="Registra las compras de alimento, alevinos e insumos desde el módulo Inventario para incluir el detalle por producto.")
                # Validate the selected category only after loading it from the database.
                if request.register_fixed_asset and category["name"] != "Equipos":
                    raise HTTPException(status_code=422,detail="Solo las compras con concepto Equipos pueden registrarse como activo fijo")
                if request.transaction_type == "INCOME" and category["name"] not in {"Venta de pescado", "Aportes del propietario"}:
                    raise HTTPException(status_code=422, detail="Los únicos ingresos permitidos son Venta de pescado o Aportes del propietario")
                is_fish_sale=request.transaction_type=="INCOME" and category["name"]=="Venta de pescado"
                has_sale_details=request.quantity_kg is not None or request.unit_price_per_kg is not None
                if is_fish_sale and (request.quantity_kg is None or request.unit_price_per_kg is None):
                    raise HTTPException(status_code=422,detail="Para registrar una venta de pescado indica los kilos y el precio por kilogramo")
                if has_sale_details and not is_fish_sale:
                    raise HTTPException(status_code=422,detail="Los kilos y el precio por kilogramo solo aplican a Venta de pescado")
                if is_fish_sale:
                    amount=quantized_money(request.quantity_kg*request.unit_price_per_kg)
                if request.record_immediately:
                    available=lock_and_get_cash_balance(cursor,identity["business_id"],request.cash_location,request.transaction_date)
                    if request.transaction_type=="EXPENSE" and amount>available:
                        raise HTTPException(status_code=409,detail=f"Saldo insuficiente en {'Caja' if request.cash_location=='CASH' else 'Banco'}. Disponible: {available:,.2f} COP; gasto: {amount:,.2f} COP.")
                cursor.execute(
                    """INSERT INTO financial_transactions(
                         business_id,category_id,transaction_type,description,amount,transaction_date,due_date,
                         cycle_external_id,tank_external_id,third_party_name,is_shared_expense,quantity_kg,unit_price_per_kg,
                         paid_amount,status)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                       RETURNING id,transaction_type,description,amount,quantity_kg,unit_price_per_kg,transaction_date,due_date,
                                 cycle_external_id,tank_external_id,third_party_name,status,paid_amount,is_shared_expense""",
                    (identity["business_id"], request.category_id, request.transaction_type, request.description.strip(),
                     amount, request.transaction_date, request.due_date, request.cycle_external_id,
                     request.tank_external_id, request.third_party_name, request.is_shared_expense if request.transaction_type == "EXPENSE" else False,
                     request.quantity_kg,request.unit_price_per_kg,amount if request.record_immediately else Decimal("0"),
                     "PAID" if request.record_immediately else "PENDING"),
                )
                row = cursor.fetchone()
                if request.record_immediately:
                    cursor.execute(
                        """INSERT INTO simple_cash_movements(business_id,transaction_id,movement_type,cash_location,amount,movement_date,description)
                           VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                        (identity["business_id"],row["id"],request.transaction_type,request.cash_location,amount,
                         request.transaction_date,request.description.strip()),
                    )
                if request.register_fixed_asset:
                    cursor.execute(
                        """INSERT INTO simple_fixed_assets(business_id,name,purchase_value,purchase_date,source_transaction_id)
                           VALUES (%s,%s,%s,%s,%s)
                           RETURNING id,name,purchase_value,purchase_date,source_transaction_id""",
                        (identity["business_id"],request.fixed_asset_name.strip(),amount,request.transaction_date,row["id"]),
                    )
                    row["fixed_asset"] = cursor.fetchone()
    except HTTPException:
        raise
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="No fue posible guardar el movimiento") from exc
    return {"transaction": row}


@app.put("/api/v1/finance/transactions/{transaction_id}", tags=["simple-finance"])
def update_simple_finance_transaction(
    transaction_id: UUID,
    request: SimpleTransactionRequest,
    identity: dict[str, str] = Depends(current_identity),
) -> dict[str, Any]:
    """Edit an unpaid transaction while preserving a before/after audit record."""
    require_write_role(identity)
    if request.due_date and request.due_date < request.transaction_date:
        raise HTTPException(status_code=422, detail="La fecha de vencimiento no puede ser anterior a la operación")
    if request.is_shared_expense and request.cycle_external_id:
        raise HTTPException(status_code=422, detail="Un gasto compartido no puede asociarse directamente a un ciclo")
    amount = quantized_money(request.amount)
    request_id = str(uuid4())
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)",(identity["user_id"],request_id))
                cursor.execute(
                    """SELECT t.id,t.category_id,t.transaction_type,t.description,t.amount,t.transaction_date,t.due_date,
                              t.cycle_external_id,t.tank_external_id,t.third_party_name,t.is_shared_expense,
                              t.quantity_kg,t.unit_price_per_kg,t.paid_amount,t.status,t.simple_loan_id,c.name AS category_name
                       FROM financial_transactions t JOIN financial_categories c ON c.id=t.category_id
                       WHERE t.id=%s AND t.business_id=%s FOR UPDATE""",
                    (transaction_id,identity["business_id"]))
                current=cursor.fetchone()
                if not current:
                    raise HTTPException(status_code=404,detail="Movimiento no encontrado")
                if current["status"]=="CANCELLED":
                    raise HTTPException(status_code=409,detail="No se puede corregir una operación cancelada")
                if current["category_name"] in {"Alimento","Alevinos","Insumos de biofloc"}:
                    raise HTTPException(status_code=409,detail="Las compras de inventario se administran desde el módulo Inventario para conservar su detalle por producto.")
                if current.get("simple_loan_id") is not None:
                    raise HTTPException(
                        status_code=409,
                        detail="Las obligaciones de intereses se administran desde el módulo Préstamos.",
                    )
                if current["paid_amount"] != Decimal("0"):
                    raise HTTPException(status_code=409,detail="Esta operación ya tiene cobros o pagos. Revierte primero los movimientos de caja o banco.")
                cursor.execute(
                    "SELECT EXISTS(SELECT 1 FROM simple_cash_movements WHERE business_id=%s AND transaction_id=%s) AS has_movements",
                    (identity["business_id"],transaction_id))
                if cursor.fetchone()["has_movements"]:
                    raise HTTPException(status_code=409,detail="La operación tiene movimientos de caja o banco asociados. Revierte primero esos movimientos.")
                cursor.execute(
                    """SELECT id,name FROM financial_categories
                       WHERE id=%s AND business_id=%s AND category_type=%s AND is_active=TRUE""",
                    (request.category_id,identity["business_id"],request.transaction_type))
                category=cursor.fetchone()
                if not category:
                    raise HTTPException(status_code=422,detail="La categoría no corresponde al tipo de movimiento")
                if request.transaction_type == "INCOME" and category["name"] not in {"Venta de pescado", "Aportes del propietario"}:
                    raise HTTPException(status_code=422,detail="Los únicos ingresos permitidos son Venta de pescado o Aportes del propietario")
                is_fish_sale=request.transaction_type=="INCOME" and category["name"]=="Venta de pescado"
                has_sale_details=request.quantity_kg is not None or request.unit_price_per_kg is not None
                if is_fish_sale and (request.quantity_kg is None or request.unit_price_per_kg is None):
                    raise HTTPException(status_code=422,detail="Para una venta de pescado indica kilos y precio por kilogramo")
                if has_sale_details and not is_fish_sale:
                    raise HTTPException(status_code=422,detail="Los kilos y el precio por kilogramo solo aplican a Venta de pescado")
                if is_fish_sale:
                    amount=quantized_money(request.quantity_kg*request.unit_price_per_kg)
                if current["is_shared_expense"]:
                    cursor.execute(
                        """SELECT EXISTS(
                             SELECT 1 FROM integration_source_records r
                             JOIN expense_allocation_batches b ON b.source_record_id=r.id
                             WHERE r.business_id=%s AND r.source_system='AQUACONTA'
                               AND r.source_entity='expenses' AND r.source_external_id=%s
                               AND b.status='POSTED') AS allocated""",
                        (identity["business_id"],str(transaction_id)))
                    if cursor.fetchone()["allocated"]:
                        raise HTTPException(status_code=409,detail="Este gasto compartido ya fue distribuido. Revierte primero su distribución.")
                before={key:(str(current[key]) if current[key] is not None else None) for key in (
                    "category_id","transaction_type","description","amount","transaction_date","due_date",
                    "cycle_external_id","tank_external_id","third_party_name","is_shared_expense","quantity_kg","unit_price_per_kg")}
                cursor.execute(
                    """UPDATE financial_transactions
                       SET category_id=%s,transaction_type=%s,description=%s,amount=%s,transaction_date=%s,due_date=%s,
                           cycle_external_id=%s,tank_external_id=%s,third_party_name=%s,
                           is_shared_expense=%s,quantity_kg=%s,unit_price_per_kg=%s,updated_at=now()
                       WHERE id=%s AND business_id=%s
                       RETURNING id,category_id,transaction_type,description,amount,transaction_date,due_date,
                                 cycle_external_id,tank_external_id,third_party_name,status,paid_amount,is_shared_expense,
                                 quantity_kg,unit_price_per_kg""",
                    (request.category_id,request.transaction_type,request.description.strip(),amount,request.transaction_date,
                     request.due_date,request.cycle_external_id,request.tank_external_id,request.third_party_name,
                     request.is_shared_expense if request.transaction_type=="EXPENSE" else False,
                     request.quantity_kg,request.unit_price_per_kg,transaction_id,identity["business_id"]))
                updated=cursor.fetchone()
                after={key:(str(updated[key]) if updated[key] is not None else None) for key in (
                    "category_id","transaction_type","description","amount","transaction_date","due_date",
                    "cycle_external_id","tank_external_id","third_party_name","is_shared_expense","quantity_kg","unit_price_per_kg")}
                cursor.execute(
                    """INSERT INTO audit_events(business_id,actor_user_id,entity_type,entity_id,action,before_data,after_data,request_id)
                       VALUES (%s,%s,'financial_transaction',%s,'UPDATED',%s,%s,%s)""",
                    (identity["business_id"],identity["user_id"],transaction_id,Jsonb(before),Jsonb(after),request_id))
    except HTTPException:
        raise
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="No fue posible corregir el movimiento") from exc
    return {"transaction":updated,"status":"UPDATED"}


@app.post("/api/v1/finance/transactions/{transaction_id}/cancel", tags=["simple-finance"])
def cancel_simple_finance_transaction(
    transaction_id: UUID,
    identity: dict[str, str] = Depends(current_identity),
) -> dict[str, Any]:
    """Cancel an unpaid transaction and reverse any posted shared-expense allocation while preserving its audit history."""
    require_write_role(identity)
    request_id = str(uuid4())
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)",
                    (identity["user_id"], request_id),
                )
                cursor.execute(
                    """SELECT id,transaction_type,description,amount,transaction_date,status,paid_amount,is_shared_expense,simple_loan_id
                       FROM financial_transactions
                       WHERE id=%s AND business_id=%s
                       FOR UPDATE""",
                    (transaction_id, identity["business_id"]),
                )
                transaction = cursor.fetchone()
                if not transaction:
                    raise HTTPException(status_code=404, detail="Movimiento no encontrado")
                if transaction["status"] == "CANCELLED":
                    return {"status": "CANCELLED", "already_cancelled": True}
                if transaction.get("simple_loan_id") is not None:
                    raise HTTPException(
                        status_code=409,
                        detail="Las obligaciones de intereses se administran desde el módulo Préstamos.",
                    )
                if transaction["paid_amount"] != Decimal("0"):
                    raise HTTPException(
                        status_code=409,
                        detail="La operación tiene pagos o cobros registrados. Debe revertirse cada movimiento de caja antes de cancelarla.",
                    )
                cursor.execute(
                    """SELECT EXISTS(
                         SELECT 1 FROM simple_cash_movements
                         WHERE business_id=%s AND transaction_id=%s
                       ) AS has_cash_movements""",
                    (identity["business_id"], transaction_id),
                )
                linked = cursor.fetchone()
                if linked["has_cash_movements"]:
                    raise HTTPException(
                        status_code=409,
                        detail="La operación tiene movimientos de caja; revierte primero cada pago o cobro registrado.",
                    )
                cursor.execute(
                    """SELECT b.id
                       FROM integration_source_records r
                       JOIN expense_allocation_batches b ON b.source_record_id=r.id
                       WHERE r.business_id=%s AND r.source_system='AQUACONTA'
                         AND r.source_entity='expenses' AND r.source_external_id=%s
                         AND b.status='POSTED'
                       FOR UPDATE OF b""",
                    (identity["business_id"],str(transaction_id)),
                )
                posted_batches=cursor.fetchall()
                for batch in posted_batches:
                    cursor.execute(
                        "UPDATE expense_allocation_batches SET status='REVERSED' WHERE id=%s",
                        (batch["id"],),
                    )
                before = {
                    "status": transaction["status"],
                    "amount": str(transaction["amount"]),
                    "paid_amount": str(transaction["paid_amount"]),
                }
                cursor.execute(
                    """UPDATE financial_transactions
                       SET status='CANCELLED',cancelled_at=now(),cancelled_by=%s,updated_at=now()
                       WHERE id=%s AND business_id=%s
                       RETURNING id,status,cancelled_at,cancelled_by,updated_at""",
                    (identity["user_id"],transaction_id, identity["business_id"]),
                )
                updated = cursor.fetchone()
                cursor.execute(
                    """INSERT INTO audit_events(
                         business_id,actor_user_id,entity_type,entity_id,action,before_data,after_data,request_id
                       ) VALUES (%s,%s,'financial_transaction',%s,'CANCELLED',%s,%s,%s)""",
                    (
                        identity["business_id"], identity["user_id"], transaction_id,
                        Jsonb(before), Jsonb({"status": "CANCELLED"}), request_id,
                    ),
                )
    except HTTPException:
        raise
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="No fue posible cancelar el movimiento") from exc
    return {
        "transaction": updated,
        "status": "CANCELLED",
        "already_cancelled": False,
        "reversed_allocation_batches": [str(batch["id"]) for batch in posted_batches],
    }


@app.post("/api/v1/finance/transactions/{transaction_id}/settlements", tags=["simple-finance"], status_code=201)
def settle_simple_finance_transaction(
    transaction_id: UUID,
    request: SimpleSettlementRequest,
    identity: dict[str, str] = Depends(current_identity),
) -> dict[str, Any]:
    require_write_role(identity)
    amount = quantized_money(request.amount)
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)",(identity["user_id"],str(uuid4())))
                # Serialize retries for this business/idempotency key before touching the balance.
                cursor.execute(
                    "SELECT pg_advisory_xact_lock(hashtext(%s))",
                    (str(identity["business_id"]) + ":" + str(request.idempotency_key),),
                )
                cursor.execute(
                    """SELECT m.id,m.transaction_id,m.movement_type,m.cash_location,m.amount,m.movement_date,m.description,
                              t.paid_amount,t.amount AS transaction_amount,t.status
                       FROM simple_cash_movements m
                       JOIN financial_transactions t ON t.id=m.transaction_id
                       WHERE m.business_id=%s AND m.idempotency_key=%s""",
                    (identity["business_id"], request.idempotency_key),
                )
                previous = cursor.fetchone()
                if previous:
                    same_request = (
                        previous["transaction_id"] == transaction_id
                        and previous["amount"] == amount
                        and previous["movement_date"] == request.movement_date
                        and previous["cash_location"] == request.cash_location
                    )
                    if not same_request:
                        raise HTTPException(status_code=409, detail="La clave de idempotencia ya fue utilizada para otro pago o cobro")
                    return {
                        "movement": {key: previous[key] for key in ("id","movement_type","cash_location","amount","movement_date","description")},
                        "paid_amount": str(previous["paid_amount"]),
                        "pending_amount": str(previous["transaction_amount"] - previous["paid_amount"]),
                        "status": previous["status"],
                        "replayed": True,
                    }
                cursor.execute(
                    """SELECT id,transaction_type,description,amount,paid_amount,status,simple_loan_id
                       FROM financial_transactions WHERE id=%s AND business_id=%s FOR UPDATE""",
                    (transaction_id, identity["business_id"]),
                )
                transaction = cursor.fetchone()
                if not transaction:
                    raise HTTPException(status_code=404, detail="Movimiento no encontrado")
                if transaction["status"] == "CANCELLED":
                    raise HTTPException(status_code=409, detail="No se puede pagar o cobrar una operación cancelada")
                if transaction.get("simple_loan_id") is not None:
                    raise HTTPException(
                        status_code=409,
                        detail="Esta obligación corresponde a una cuota de préstamo. Registra el pago desde el módulo Préstamos para conciliar capital, intereses y caja.",
                    )
                cursor.execute(
                    """SELECT opening_date,opening_balance_configured
                       FROM simple_cash_accounts
                       WHERE business_id=%s AND account_type=%s AND is_active=TRUE
                       FOR UPDATE""",
                    (identity["business_id"], request.cash_location),
                )
                cash_account = cursor.fetchone()
                if not cash_account:
                    raise HTTPException(
                        status_code=409,
                        detail="La cuenta seleccionada no está configurada o se encuentra inactiva.",
                    )
                validate_cash_movement_date(
                    request.movement_date,
                    cash_account["opening_date"],
                    cash_account["opening_balance_configured"],
                    request.cash_location,
                )
                pending = quantized_money(transaction["amount"] - transaction["paid_amount"])
                if amount > pending:
                    raise HTTPException(status_code=422, detail="El valor supera el saldo pendiente")
                if transaction["transaction_type"]=="EXPENSE":
                    available=lock_and_get_cash_balance(cursor,identity["business_id"],request.cash_location,request.movement_date)
                    if amount>available:
                        raise HTTPException(status_code=409,detail=f"Saldo insuficiente en {'Caja' if request.cash_location=='CASH' else 'Banco'}. Disponible: {available:,.2f} COP; pago: {amount:,.2f} COP.")
                new_paid = quantized_money(transaction["paid_amount"] + amount)
                new_status = "PAID" if new_paid == transaction["amount"] else "PARTIAL"
                cursor.execute(
                    """UPDATE financial_transactions SET paid_amount=%s,status=%s,updated_at=now()
                       WHERE id=%s""",
                    (new_paid, new_status, transaction_id),
                )
                movement_type = transaction["transaction_type"]
                movement_description = request.description or transaction["description"]
                cursor.execute(
                    """INSERT INTO simple_cash_movements(
                         business_id,transaction_id,idempotency_key,movement_type,cash_location,amount,movement_date,description)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                       RETURNING id,movement_type,cash_location,amount,movement_date,description""",
                    (identity["business_id"], transaction_id, request.idempotency_key, movement_type, request.cash_location,
                     amount, request.movement_date, movement_description),
                )
                movement = cursor.fetchone()
    except HTTPException:
        raise
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="No fue posible registrar el cobro o pago") from exc
    return {"movement": movement, "paid_amount": str(new_paid), "pending_amount": str(pending - amount), "status": new_status, "replayed": False}


class SimpleSettlementReversalRequest(BaseModel):
    idempotency_key: UUID
    reversal_date: date
    reason: str = Field(min_length=5, max_length=240)


@app.post("/api/v1/finance/cash-movements/{movement_id}/reverse", tags=["simple-finance"], status_code=201)
def reverse_simple_cash_movement(
    movement_id: UUID,
    request: SimpleSettlementReversalRequest,
    identity: dict[str, str] = Depends(current_identity),
) -> dict[str, Any]:
    """Append a negative counterpart; never delete or rewrite the original cash movement."""
    require_write_role(identity)
    request_id = str(uuid4())
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)",(identity["user_id"],request_id))
                cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))",
                    (str(identity["business_id"]) + ":" + str(request.idempotency_key),))
                cursor.execute(
                    """SELECT id,reversal_of_movement_id,movement_type,cash_location,amount,movement_date,description
                       FROM simple_cash_movements WHERE business_id=%s AND idempotency_key=%s""",
                    (identity["business_id"], request.idempotency_key))
                replay = cursor.fetchone()
                if replay:
                    if replay["reversal_of_movement_id"] != movement_id:
                        raise HTTPException(status_code=409, detail="La clave de idempotencia ya fue utilizada para otra reversión")
                    return {"reversal": replay, "replayed": True}
                cursor.execute(
                    """SELECT m.id,m.transaction_id,m.movement_type,m.cash_location,m.amount,m.movement_date,
                              m.reversal_of_movement_id
                       FROM simple_cash_movements m
                       WHERE m.id=%s AND m.business_id=%s FOR UPDATE""",
                    (movement_id, identity["business_id"]))
                original = cursor.fetchone()
                if not original:
                    raise HTTPException(status_code=404, detail="Movimiento de caja no encontrado")
                if original["transaction_id"] is None or original["reversal_of_movement_id"] is not None or original["amount"] <= 0:
                    raise HTTPException(status_code=409, detail="Solo se puede revertir un cobro o pago original")
                if request.reversal_date < original["movement_date"]:
                    raise HTTPException(status_code=422, detail="La fecha de reversión no puede ser anterior al movimiento original")
                if original["movement_type"]=="INCOME":
                    available=lock_and_get_cash_balance(cursor,identity["business_id"],original["cash_location"],request.reversal_date)
                    if original["amount"]>available:
                        raise HTTPException(status_code=409,detail=f"No se puede revertir este ingreso: saldo insuficiente en {'Caja' if original['cash_location']=='CASH' else 'Banco'}. Disponible: {available:,.2f} COP; devolución: {original['amount']:,.2f} COP.")
                cursor.execute(
                    "SELECT id FROM simple_cash_movements WHERE business_id=%s AND reversal_of_movement_id=%s",
                    (identity["business_id"], movement_id))
                if cursor.fetchone():
                    raise HTTPException(status_code=409, detail="Este movimiento ya fue revertido")
                cursor.execute(
                    """SELECT id,amount,paid_amount,status FROM financial_transactions
                       WHERE id=%s AND business_id=%s FOR UPDATE""",
                    (original["transaction_id"], identity["business_id"]))
                transaction = cursor.fetchone()
                if not transaction or transaction["status"] == "CANCELLED":
                    raise HTTPException(status_code=409, detail="La operación financiera no admite esta reversión")
                if original["amount"] > transaction["paid_amount"]:
                    raise HTTPException(status_code=409, detail="El importe original ya no coincide con el saldo liquidado")
                cursor.execute(
                    """INSERT INTO simple_cash_movements(
                         business_id,transaction_id,idempotency_key,movement_type,cash_location,amount,
                         movement_date,description,reversal_of_movement_id)
                       VALUES (%s,%s,%s,%s,%s,-%s,%s,%s,%s)
                       RETURNING id,movement_type,cash_location,amount,movement_date,description,reversal_of_movement_id""",
                    (identity["business_id"], original["transaction_id"], request.idempotency_key,
                     original["movement_type"], original["cash_location"], original["amount"],
                     request.reversal_date, "Reversión: " + request.reason.strip(), movement_id))
                reversal = cursor.fetchone()
                new_paid = quantized_money(transaction["paid_amount"] - original["amount"])
                new_status = "PENDING" if new_paid == 0 else "PARTIAL"
                cursor.execute(
                    """UPDATE financial_transactions SET paid_amount=%s,status=%s,updated_at=now()
                       WHERE id=%s AND business_id=%s""",
                    (new_paid, new_status, original["transaction_id"], identity["business_id"]))
                cursor.execute(
                    """INSERT INTO audit_events(
                         business_id,actor_user_id,entity_type,entity_id,action,before_data,after_data,request_id)
                       VALUES (%s,%s,'simple_cash_movements',%s,'CANCELLED',%s,%s,%s)""",
                    (identity["business_id"], identity["user_id"], movement_id,
                     Jsonb({"amount": str(original["amount"]), "paid_amount": str(transaction["paid_amount"])}),
                     Jsonb({"reversal_id": str(reversal["id"]), "paid_amount": str(new_paid), "reason": request.reason.strip()}),
                     request_id))
    except HTTPException:
        raise
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="No fue posible revertir el movimiento") from exc
    return {"reversal": reversal, "paid_amount": str(new_paid), "status": new_status, "replayed": False}


def _biofloc_purchase_match_sql(transaction_alias: str, category_alias: str) -> str:
    """Identify AquaConta inventory purchases and unambiguous legacy Biofloc purchase mirrors."""
    return f"""
        EXISTS (
          SELECT 1 FROM inventory_purchase_items inventory_item
          WHERE inventory_item.business_id={transaction_alias}.business_id
            AND inventory_item.transaction_id={transaction_alias}.id
        )
        OR (
          EXISTS (
            SELECT 1
            FROM integration_source_records purchase
            CROSS JOIN LATERAL jsonb_array_elements(COALESCE(purchase.payload->'detalles','[]'::jsonb)) detail
            JOIN integration_source_records product
              ON product.business_id=purchase.business_id
             AND product.source_system='BIOFLOC_ERP'
             AND product.source_entity='inventory_stock'
             AND product.source_external_id=detail->>'producto_id'
             AND product.source_deleted_at IS NULL
            WHERE purchase.business_id={transaction_alias}.business_id
              AND purchase.source_system='BIOFLOC_ERP'
              AND purchase.source_entity='purchases'
              AND purchase.source_deleted_at IS NULL
              AND (purchase.payload->>'fecha')::date={transaction_alias}.transaction_date
              AND CASE
                WHEN upper(product.payload->>'codigo') LIKE 'AL-%%' THEN 'Alimento'
                WHEN upper(product.payload->>'codigo') LIKE 'A-%%' THEN 'Alevinos'
                WHEN upper(product.payload->>'codigo') LIKE 'BF-%%' THEN 'Insumos de biofloc'
              END={category_alias}.name
            GROUP BY purchase.source_external_id,purchase.payload->>'fecha'
            HAVING SUM((detail->>'subtotal')::numeric)={transaction_alias}.amount
          )
          AND (
            SELECT COUNT(*)
            FROM financial_transactions matching
            WHERE matching.business_id={transaction_alias}.business_id
              AND matching.category_id={transaction_alias}.category_id
              AND matching.transaction_type='EXPENSE'
              AND matching.transaction_date={transaction_alias}.transaction_date
              AND matching.amount={transaction_alias}.amount
              AND matching.status<>'CANCELLED'
          )=1
        )
    """


def _fixed_asset_purchase_exclusion_sql(transaction_alias: str) -> str:
    """Exclude capitalized asset purchases from expenses even after an asset is archived."""
    if not transaction_alias.isidentifier():
        raise ValueError("Invalid SQL transaction alias")
    return f"""
        NOT EXISTS (
          SELECT 1 FROM simple_fixed_assets fa
          WHERE fa.business_id={transaction_alias}.business_id
            AND fa.source_transaction_id={transaction_alias}.id
        )
    """


@app.get("/api/v1/finance/trend", tags=["simple-finance"])
def simple_finance_trend(
    end_month: str | None = None,
    identity: dict[str, str] = Depends(current_identity),
) -> dict[str, Any]:
    """Return monthly accrual totals for the selected period or all available history."""
    all_history = end_month == "all"
    try:
        month_start = date.today().replace(day=1) if all_history else date.fromisoformat(f"{end_month or date.today().strftime('%Y-%m')}-01")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="El mes debe tener formato AAAA-MM o usar all") from exc
    window_start_sql = "date_trunc('month', %s::date)" if all_history else "date_trunc('month', %s::date) - interval '11 months'"
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                if all_history:
                    cursor.execute(
                        """SELECT LEAST(
                             (SELECT MIN(transaction_date)::date FROM financial_transactions WHERE business_id=%s),
                             (SELECT MIN(((detail->>'fecha')::timestamptz AT TIME ZONE 'America/Bogota')::date)
                              FROM integration_source_records r
                              CROSS JOIN LATERAL jsonb_array_elements(COALESCE(r.payload->'cost_detail'->'detalle','[]'::jsonb)) detail
                              WHERE r.business_id=%s AND r.source_system='BIOFLOC_ERP'
                                AND r.source_entity='cycle_costs' AND r.source_deleted_at IS NULL)
                           ) AS first_activity_date""",
                        (identity["business_id"], identity["business_id"]),
                    )
                    first_activity = cursor.fetchone()["first_activity_date"]
                    month_start = (first_activity or date.today()).replace(day=1)
                    window_start_sql = "date_trunc('month', %s::date)"
                purchase_match=_biofloc_purchase_match_sql("t","c")
                cursor.execute(
                    f"""WITH months AS (
                         SELECT generate_series(
                           {window_start_sql},
                           date_trunc('month', %s::date),
                           interval '1 month'
                         )::date AS month_start
                       ), totals AS (
                         SELECT date_trunc('month', t.transaction_date)::date AS month_start,
                           COALESCE(SUM(CASE
                             WHEN t.transaction_type='INCOME' AND c.name IN ('Venta de pescado','Venta de tilapia')
                             THEN t.amount ELSE 0 END),0)::numeric(18,2) AS income,
                           COALESCE(SUM(CASE
                             WHEN t.transaction_type='INCOME' AND c.name='Aportes del propietario' AND t.status='PAID'
                             THEN t.amount ELSE 0 END),0)::numeric(18,2) AS owner_contributions,
                           COALESCE(SUM(CASE
                             WHEN t.transaction_type='EXPENSE' AND {_fixed_asset_purchase_exclusion_sql("t")} THEN t.amount ELSE 0 END),0)::numeric(18,2) AS expense
                         FROM financial_transactions t
                         JOIN financial_categories c ON c.id=t.category_id
                         WHERE t.business_id=%s
                           AND NOT (t.transaction_type='EXPENSE' AND ({purchase_match}))
                           AND t.transaction_date >= {window_start_sql}
                           AND t.transaction_date < date_trunc('month', %s::date) + interval '1 month'
                           AND (t.status<>'CANCELLED' OR (
                             t.cancelled_at::date >=
                               (date_trunc('month',t.transaction_date)::date + interval '1 month')::date
                             AND (t.created_at AT TIME ZONE 'America/Bogota')::date <
                               (date_trunc('month',t.transaction_date)::date + interval '1 month')::date
                           ))
                         GROUP BY 1
                       ), biofloc_totals AS (
                         SELECT date_trunc('month', ((detail->>'fecha')::timestamptz AT TIME ZONE 'America/Bogota'))::date AS month_start,
                           COALESCE(SUM((detail->>'costo_total')::numeric),0)::numeric(18,2) AS biofloc_expense,
                           BOOL_AND(COALESCE((
                             COALESCE(
                               r.payload->'cost_detail'->'finanzas'->>'costos_completos',
                               r.payload->'finanzas'->>'costos_completos'
                             )
                           )::boolean,TRUE)) AS source_costs_complete
                         FROM integration_source_records r
                         CROSS JOIN LATERAL jsonb_array_elements(
                           COALESCE(r.payload->'cost_detail'->'detalle','[]'::jsonb)
                         ) detail
                         WHERE r.business_id=%s AND r.source_system='BIOFLOC_ERP'
                           AND r.source_entity='cycle_costs' AND r.source_deleted_at IS NULL
                           AND ((detail->>'fecha')::timestamptz AT TIME ZONE 'America/Bogota')::date
                             >= {window_start_sql}
                           AND ((detail->>'fecha')::timestamptz AT TIME ZONE 'America/Bogota')::date
                             < date_trunc('month', %s::date) + interval '1 month'
                           AND ((detail->>'fecha')::timestamptz AT TIME ZONE 'America/Bogota')::date <= CURRENT_DATE
                           AND NOT EXISTS (
                             SELECT 1
                             FROM financial_transactions manual
                             JOIN financial_categories manual_category ON manual_category.id=manual.category_id
                             WHERE manual.business_id=r.business_id
                               AND manual.cycle_external_id=r.payload->'lote'->>'codigo'
                               AND manual.transaction_type='EXPENSE'
                               AND manual_category.name IN ('Alimento','Alevinos','Insumos de biofloc')
                               AND date_trunc('month',manual.transaction_date)::date =
                                 date_trunc('month', ((detail->>'fecha')::timestamptz AT TIME ZONE 'America/Bogota'))::date
                               AND manual.transaction_date<=CURRENT_DATE
                               AND (manual.status<>'CANCELLED' OR manual.cancelled_at::date>CURRENT_DATE)
                           )
                         GROUP BY 1
                       )
                       SELECT to_char(m.month_start,'YYYY-MM') AS month,
                         COALESCE(t.income,0)::numeric(18,2) AS income,
                         COALESCE(t.owner_contributions,0)::numeric(18,2) AS owner_contributions,
                         (COALESCE(t.expense,0)+COALESCE(b.biofloc_expense,0))::numeric(18,2) AS expense,
                         COALESCE(b.biofloc_expense,0)::numeric(18,2) AS biofloc_expense,
                         COALESCE(b.source_costs_complete,TRUE) AS biofloc_source_complete
                       FROM months m
                       LEFT JOIN totals t USING(month_start)
                       LEFT JOIN biofloc_totals b USING(month_start)
                       ORDER BY m.month_start""",
                    (month_start, month_start, identity["business_id"], month_start, month_start,
                     identity["business_id"], month_start, month_start),
                )
                periods = cursor.fetchall()
    except psycopg.Error:
        logger.exception(
            "simple_finance_trend database failure business_id=%s end_month=%s",
            identity.get("business_id"), end_month,
        )
        raise HTTPException(status_code=503, detail="No fue posible calcular el historial financiero")
    return {"periods": [
        {
            "month": row["month"],
            "income": str(row["income"]),
            "owner_contributions": str(row.get("owner_contributions", Decimal("0.00"))),
            "expense": str(row["expense"]),
            "biofloc_expense": str(row.get("biofloc_expense", Decimal("0.00"))),
            "biofloc_source_complete": bool(row.get("biofloc_source_complete", True)),
        }
        for row in periods
    ]}


@app.get("/api/v1/finance/summary", tags=["simple-finance"])
def simple_finance_summary(
    month: str | None = None,
    cycle_external_id: str | None = None,
    as_of: date | None = None,
    identity: dict[str, str] = Depends(current_identity),
) -> dict[str, Any]:
    month_start = None
    if month:
        try:
            month_start = date.fromisoformat(f"{month}-01")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="El mes debe tener formato AAAA-MM") from exc
    purchase_match=_biofloc_purchase_match_sql("financial_transactions","c")
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"""SELECT
                         COALESCE(SUM(CASE WHEN transaction_type='INCOME' AND c.name IN ('Venta de pescado','Venta de tilapia') THEN amount ELSE 0 END),0) AS income_recognized,
                         COALESCE(SUM(CASE WHEN transaction_type='EXPENSE' AND NOT ({purchase_match}) AND {_fixed_asset_purchase_exclusion_sql("financial_transactions")} THEN amount ELSE 0 END),0) AS expenses_recognized,
                         COALESCE(SUM(CASE WHEN transaction_type='INCOME' AND c.name<>'Aportes del propietario' THEN
                           amount-CASE WHEN %s::date IS NULL THEN paid_amount ELSE COALESCE((
                             SELECT SUM(m.amount) FROM simple_cash_movements m
                             WHERE m.business_id=financial_transactions.business_id
                               AND m.transaction_id=financial_transactions.id
                               AND m.movement_type='INCOME' AND m.movement_date<=%s::date
                           ),0) END ELSE 0 END),0) AS receivable,
                         COALESCE(SUM(CASE WHEN transaction_type='EXPENSE' THEN
                           amount-CASE WHEN %s::date IS NULL THEN paid_amount ELSE COALESCE((
                             SELECT SUM(m.amount) FROM simple_cash_movements m
                             WHERE m.business_id=financial_transactions.business_id
                               AND m.transaction_id=financial_transactions.id
                               AND m.movement_type='EXPENSE' AND m.movement_date<=%s::date
                           ),(
                             SELECT SUM(lp.interest_amount+lp.grace_interest_amount)
                             FROM simple_loan_payments lp
                             JOIN simple_loans l ON l.id=lp.loan_id
                             LEFT JOIN simple_cash_movements reversal
                               ON reversal.id=lp.reversal_cash_movement_id
                             WHERE l.business_id=financial_transactions.business_id
                               AND lp.financial_transaction_id=financial_transactions.id
                               AND lp.payment_date<=%s::date
                               AND (lp.reversal_cash_movement_id IS NULL OR reversal.movement_date>%s::date)
                           ),0) END ELSE 0 END),0) AS payable
                       FROM financial_transactions
                       JOIN financial_categories c ON c.id=financial_transactions.category_id
                       WHERE financial_transactions.business_id=%s
                         AND (status<>'CANCELLED' OR (
                           %s::date IS NOT NULL AND cancelled_at::date>%s::date
                           AND (financial_transactions.created_at AT TIME ZONE 'America/Bogota')::date<=%s::date
                         ))
                         AND (%s::date IS NULL OR transaction_date<=%s::date)
                         AND (%s::date IS NULL OR date_trunc('month',transaction_date)::date=%s::date)
                         AND (simple_loan_id IS NULL OR %s::date IS NOT NULL OR %s::date IS NOT NULL
                              OR transaction_date<=CURRENT_DATE)
                         AND (%s::text IS NULL OR cycle_external_id=%s)""",
                    (as_of,as_of,as_of,as_of,as_of,as_of,identity["business_id"],as_of,as_of,as_of,as_of,as_of,
                     month_start,month_start,as_of,month_start,cycle_external_id,cycle_external_id),
                )
                totals = cursor.fetchone()
                cursor.execute(
                    """SELECT COALESCE(SUM(a.amount),0)::numeric(18,2) AS shared_expenses
                       FROM expense_allocations a
                       JOIN expense_allocation_batches b ON b.id=a.batch_id
                       JOIN integration_source_records r ON r.id=b.source_record_id
                       JOIN financial_transactions source_transaction
                         ON source_transaction.business_id=b.business_id
                        AND source_transaction.id::text=r.source_external_id
                        AND source_transaction.transaction_type='EXPENSE'
                       WHERE b.business_id=%s
                         AND r.source_system='AQUACONTA' AND r.source_entity='expenses'
                         AND (
                           b.status='POSTED'
                           OR (
                             b.status='REVERSED'
                             AND source_transaction.status='CANCELLED'
                             AND (
                               (%s::date IS NOT NULL AND source_transaction.cancelled_at::date>%s::date)
                               OR (
                                 %s::date IS NULL AND %s::date IS NOT NULL
                                 AND source_transaction.cancelled_at::date >= (%s::date + INTERVAL '1 month')::date
                               )
                             )
                           )
                         )
                         AND (
                           source_transaction.status<>'CANCELLED'
                           OR (
                             (%s::date IS NOT NULL AND source_transaction.cancelled_at::date>%s::date)
                             OR (
                               %s::date IS NULL AND %s::date IS NOT NULL
                               AND source_transaction.cancelled_at::date >= (%s::date + INTERVAL '1 month')::date
                             )
                           )
                         )
                         AND (%s::date IS NULL OR date_trunc('month',(r.payload->>'fecha')::date)::date=%s::date)
                         AND (%s::date IS NULL OR (r.payload->>'fecha')::date<=%s::date)
                         AND (%s::text IS NULL OR a.cycle_external_id=%s)""",
                    (
                        identity["business_id"],
                        as_of,as_of,as_of,month_start,month_start,
                        as_of,as_of,as_of,month_start,month_start,
                        month_start,month_start,as_of,as_of,cycle_external_id,cycle_external_id,
                    ),
                )
                totals["shared_expenses"]=cursor.fetchone()["shared_expenses"]
                cursor.execute(
                    """SELECT
                         COALESCE(SUM(m.amount) FILTER (
                           WHERE m.movement_type='INCOME' AND m.transaction_id IS NOT NULL
                             AND COALESCE(c.name,'')<>'Aportes del propietario'
                         ),0)::numeric(18,2) AS cash_collections,
                         COALESCE(SUM(m.amount) FILTER (
                           WHERE m.movement_type='INCOME' AND m.transaction_id IS NOT NULL
                             AND c.name='Aportes del propietario'
                         ),0)::numeric(18,2) AS cash_owner_contributions,
                         COALESCE(SUM(m.amount) FILTER (WHERE m.movement_type='INCOME' AND m.transaction_id IS NULL AND m.description LIKE 'Desembolso de préstamo:%%'),0)::numeric(18,2) AS cash_financing_inflows,
                         COALESCE(SUM(m.amount) FILTER (WHERE m.movement_type='EXPENSE' AND COALESCE(m.description,'') NOT LIKE 'Traslado a %%'),0)::numeric(18,2) AS cash_disbursements
                       FROM simple_cash_movements m
                       LEFT JOIN financial_transactions t
                         ON t.id=m.transaction_id AND t.business_id=m.business_id
                       LEFT JOIN financial_categories c ON c.id=t.category_id
                       WHERE m.business_id=%s
                         AND m.movement_type IN ('INCOME','EXPENSE')
                         AND COALESCE(m.description,'') NOT LIKE 'Traslado desde %%'
                         AND COALESCE(m.description,'') NOT LIKE 'Traslado a %%'
                         AND (%s::date IS NULL OR m.movement_date<=%s::date)
                         AND (%s::date IS NULL OR date_trunc('month',m.movement_date)::date=%s::date)
                         AND (%s::text IS NULL OR t.cycle_external_id=%s)""",
                    (identity["business_id"],as_of,as_of,month_start,month_start,cycle_external_id,cycle_external_id),
                )
                cash_flow=cursor.fetchone()
                totals["cash_collections"]=cash_flow["cash_collections"]
                totals["cash_owner_contributions"]=cash_flow["cash_owner_contributions"]
                totals["cash_financing_inflows"]=cash_flow["cash_financing_inflows"]
                totals["cash_disbursements"]=cash_flow["cash_disbursements"]
                totals["net_cash_flow"]=(
                    Decimal(str(cash_flow["cash_collections"]))+
                    Decimal(str(cash_flow["cash_owner_contributions"]))+
                    Decimal(str(cash_flow["cash_financing_inflows"]))-
                    Decimal(str(cash_flow["cash_disbursements"]))
                )
                balance_cutoff = as_of
                if balance_cutoff is None and month_start is not None:
                    balance_cutoff = date(month_start.year,month_start.month,calendar.monthrange(month_start.year,month_start.month)[1])
                cursor.execute(
                    """SELECT a.account_type AS cash_location,
                         (CASE WHEN a.opening_balance_configured=TRUE
                                    AND (%s::date IS NULL OR a.opening_date<=%s::date)
                               THEN a.opening_balance ELSE 0 END
                          + COALESCE(SUM(CASE WHEN m.movement_type='INCOME' THEN m.amount
                                              WHEN m.movement_type='EXPENSE' THEN -m.amount ELSE 0 END),0))::numeric(18,2) AS balance
                       FROM simple_cash_accounts a
                       LEFT JOIN simple_cash_movements m ON m.business_id=a.business_id
                         AND m.cash_location=a.account_type
                         AND (a.opening_balance_configured=FALSE OR m.movement_date>=a.opening_date)
                         AND (%s::date IS NULL OR m.movement_date<=%s::date)
                       WHERE a.business_id=%s AND a.is_active=TRUE
                       GROUP BY a.id,a.account_type,a.opening_balance,a.opening_balance_configured,a.opening_date
                       ORDER BY a.account_type""",
                    (balance_cutoff,balance_cutoff,balance_cutoff,balance_cutoff,identity["business_id"]),
                )
                cash = cursor.fetchall()
    except psycopg.Error as exc:
        # Keep the public response generic, but preserve the exact database
        # failure in Render logs so production incidents are diagnosable.
        logger.exception(
            "simple_finance_summary database failure business_id=%s month=%s as_of=%s cycle_external_id=%s",
            identity.get("business_id"), month, as_of, cycle_external_id,
        )
        raise HTTPException(status_code=503, detail="No fue posible calcular el resumen financiero") from exc
    return {
        "summary": totals,
        "cash_balances": cash,
        "as_of": as_of.isoformat() if as_of else None,
        "historical_note": (
            "Los saldos de caja y las obligaciones se reconstruyen con movimientos fechados hasta el corte. "
            "Las cancelaciones se aplican desde su fecha efectiva registrada en el historial."
            if as_of else None
        ),
    }




def _statement_money(value: Any) -> Decimal:
    return Decimal(str(value or "0")).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)


def _calculate_known_working_capital(
    current_assets: Decimal,
    accounts_payable: Decimal,
    current_loan_principal_due: Decimal,
) -> Decimal:
    """Current assets less trade payables and loan principal due within twelve months."""
    return (
        _statement_money(current_assets)
        - _statement_money(accounts_payable)
        - _statement_money(current_loan_principal_due)
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _calculate_inventory_valuation(
    stock_rows: list[dict[str,Any]],
    movement_type_rows: list[dict[str,Any]],
    movement_rows: list[dict[str,Any]],
    as_of: date,
    purchase_rows: list[dict[str,Any]] | None = None,
) -> dict[str,Any]:
    """Value inventory at a historical cutoff without comparing it to today's stock."""
    stock_by_product={
        str(row.get("producto_id")):Decimal(str(row.get("stock_actual") or "0"))
        for row in stock_rows if row.get("producto_id") is not None
    }
    affects_by_type={
        str(row.get("id")):int(row.get("afecta_stock"))
        for row in movement_type_rows
        if row.get("id") is not None and str(row.get("afecta_stock")) in {"-1","1"}
    }
    ordered=[]
    invalid_movement_dates:list[date|None]=[]
    for row in movement_rows:
        timestamp=None
        try:
            if row.get("fecha_hora"):
                timestamp=datetime.fromisoformat(str(row["fecha_hora"]).replace("Z","+00:00"))
            movement_type=affects_by_type.get(str(row.get("tipo_movimiento_id")))
            product_id=str(row.get("producto_id"))
            quantity=Decimal(str(row.get("cantidad")))
            if timestamp is None or movement_type is None or row.get("costo_total") is None:
                invalid_movement_dates.append(
                    timestamp.astimezone(ZoneInfo("America/Bogota")).date()
                    if timestamp is not None and timestamp.tzinfo else
                    timestamp.date() if timestamp is not None else None
                )
                continue
            cost_total=_statement_money(row.get("costo_total"))
            if quantity<=0 or cost_total<0:
                invalid_movement_dates.append(
                    timestamp.astimezone(ZoneInfo("America/Bogota")).date()
                    if timestamp.tzinfo else timestamp.date()
                )
                continue
            ordered.append((timestamp,int(row.get("id") or 0),product_id,quantity,movement_type,cost_total))
        except (ValueError,TypeError,ArithmeticError):
            invalid_movement_dates.append(
                timestamp.astimezone(ZoneInfo("America/Bogota")).date()
                if timestamp is not None and timestamp.tzinfo else
                timestamp.date() if timestamp is not None else None
            )
    ordered.sort(key=lambda item:(item[0],item[1]))
    if not stock_rows:
        invalid_movement_dates.append(None)

    def replay(events):
        quantities:dict[str,Decimal]={}
        values:dict[str,Decimal]={}
        valid=True
        for _timestamp,_movement_id,product_id,quantity,affects_stock,cost_total in events:
            previous_quantity=quantities.get(product_id,Decimal("0"))
            previous_value=values.get(product_id,Decimal("0.00"))
            if affects_stock==1:
                quantities[product_id]=previous_quantity+quantity
                values[product_id]=previous_value+cost_total
            else:
                if previous_quantity<=0 or quantity>previous_quantity:
                    valid=False
                    quantities[product_id]=previous_quantity-quantity
                    continue
                average_unit_cost=previous_value/previous_quantity
                salida_value=(average_unit_cost*quantity).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)
                if abs(salida_value-cost_total)>Decimal("0.01"):
                    valid=False
                quantities[product_id]=previous_quantity-quantity
                values[product_id]=max(Decimal("0.00"),previous_value-salida_value)
        return quantities,values,valid

    cutoff_events=[
        event for event in ordered
        if (event[0].astimezone(ZoneInfo("America/Bogota")).date() if event[0].tzinfo else event[0].date())<=as_of
    ]
    cutoff_quantity,cutoff_values,cutoff_valid=replay(cutoff_events)
    complete=all(invalid_date is not None and invalid_date>as_of for invalid_date in invalid_movement_dates) and cutoff_valid

    # The Biofloc stock snapshot is current-state data. It is only a valid
    # reconciliation target for a valuation made at today's date, never for
    # an earlier balance-sheet cutoff.
    today=datetime.now(ZoneInfo("America/Bogota")).date()
    if as_of==today:
        current_ledger_complete=all(invalid_date is not None and invalid_date>today for invalid_date in invalid_movement_dates)
        complete=complete and current_ledger_complete
        for product_id,stock in stock_by_product.items():
            if abs(cutoff_quantity.get(product_id,Decimal("0"))-stock)>Decimal("0.001"):
                complete=False
        for product_id,calculated in cutoff_quantity.items():
            if product_id not in stock_by_product and abs(calculated)>Decimal("0.001"):
                complete=False

    for product_id,quantity in cutoff_quantity.items():
        if quantity<0 or (quantity==0 and abs(cutoff_values.get(product_id,Decimal("0")))>Decimal("0.01")):
            complete=False

    purchase_reconciliation=[]
    purchase_reconciliation_complete=True
    if purchase_rows is not None:
        purchase_by_product={str(row.get("source_product_id")):row for row in purchase_rows}
        entries_by_product:dict[str,dict[str,Decimal]]={}
        for _timestamp,_movement_id,product_id,quantity,movement_type,cost_total in cutoff_events:
            if movement_type!=1:
                continue
            entry=entries_by_product.setdefault(product_id,{"quantity":Decimal("0"),"value":Decimal("0")})
            entry["quantity"]+=quantity
            entry["value"]+=cost_total
        for product_id in sorted(set(purchase_by_product)|set(entries_by_product)):
            purchase=purchase_by_product.get(product_id,{})
            entry=entries_by_product.get(product_id,{"quantity":Decimal("0"),"value":Decimal("0")})
            purchased_quantity=Decimal(str(purchase.get("purchased_quantity") or "0"))
            purchased_value=Decimal(str(purchase.get("purchased_value") or "0"))
            quantity_difference=(purchased_quantity-entry["quantity"]).quantize(Decimal("0.0001"))
            value_difference=(purchased_value-entry["value"]).quantize(Decimal("0.01"))
            reconciled=abs(quantity_difference)<=Decimal("0.001") and abs(value_difference)<=Decimal("0.01")
            if not reconciled:
                purchase_reconciliation_complete=False
            purchase_reconciliation.append({
                "source_product_id":product_id,
                "purchased_quantity":str(purchased_quantity),
                "biofloc_entry_quantity":str(entry["quantity"]),
                "quantity_difference":str(quantity_difference),
                "purchased_value":str(purchased_value.quantize(Decimal("0.01"))),
                "biofloc_entry_value":str(entry["value"].quantize(Decimal("0.01"))),
                "value_difference":str(value_difference),
                "reconciled":reconciled,
            })
        complete=complete and purchase_reconciliation_complete

    inventory_value=sum(cutoff_values.values(),Decimal("0.00")).quantize(Decimal("0.01"))
    if inventory_value<0:
        complete=False
    product_values={
        product_id:str(value.quantize(Decimal("0.01")))
        for product_id,value in cutoff_values.items()
        if cutoff_quantity.get(product_id,Decimal("0"))>0
    }
    products_with_stock=sum(1 for quantity in cutoff_quantity.values() if quantity>0)
    return {
        "complete":complete,
        "value":str(inventory_value) if complete else None,
        "product_values":product_values if complete else {},
        "products_with_stock":products_with_stock,
        "products_without_valuation":products_with_stock if not complete else 0,
        "movement_count":len(cutoff_events),
        "purchase_reconciliation_complete":purchase_reconciliation_complete,
        "purchase_reconciliation":purchase_reconciliation,
    }

@app.get("/api/v1/finance/dashboard", tags=["reports"])
def simple_finance_dashboard(
    month: str,
    identity: dict[str, str] = Depends(current_identity),
) -> dict[str, Any]:
    """Return one reconciled dashboard payload with current and historical cash separated."""
    today = datetime.now(ZoneInfo("America/Bogota")).date()
    all_periods = month == "all"
    if all_periods:
        period_start = today.replace(day=1)
        period_month_end = today
        period_cutoff = today
        period_summary_result = simple_finance_summary(as_of=today, identity=identity)
        cycle_data = cycle_financial_summary(year=today.year, month=today.month, as_of=today, identity=identity)
        current_cycle_data = cycle_data
    else:
        try:
            period_start = date.fromisoformat(f"{month}-01")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="El mes debe tener formato AAAA-MM o usar all") from exc
        if not 2000 <= period_start.year <= 2200:
            raise HTTPException(status_code=422, detail="El año del periodo no es válido")
        period_month_end = date(
            period_start.year,
            period_start.month,
            calendar.monthrange(period_start.year, period_start.month)[1],
        )
        period_cutoff = min(period_month_end, today)
        period_summary_result = simple_finance_summary(month=month, as_of=period_cutoff, identity=identity)
        current_cycle_data = (
            cycle_financial_summary(year=today.year, month=today.month, as_of=today, identity=identity)
        )
        cycle_data = current_cycle_data if (period_start.year, period_start.month) == (today.year, today.month) else cycle_financial_summary(
            year=period_start.year, month=period_start.month, as_of=period_cutoff, identity=identity
        )
    current_summary_result = simple_finance_summary(as_of=today, identity=identity)

    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """SELECT payload FROM integration_source_records
                       WHERE business_id=%s AND source_system='BIOFLOC_ERP'
                         AND source_entity='inventory_stock' AND source_deleted_at IS NULL""",
                    (identity["business_id"],),
                )
                inventory_stock_rows = [row["payload"] for row in cursor.fetchall()]
                cursor.execute(
                    """SELECT payload FROM integration_source_records
                       WHERE business_id=%s AND source_system='BIOFLOC_ERP'
                         AND source_entity='inventory_movement_types' AND source_deleted_at IS NULL""",
                    (identity["business_id"],),
                )
                inventory_type_rows = [row["payload"] for row in cursor.fetchall()]
                cursor.execute(
                    """SELECT payload FROM integration_source_records
                       WHERE business_id=%s AND source_system='BIOFLOC_ERP'
                         AND source_entity='inventory_movements' AND source_deleted_at IS NULL""",
                    (identity["business_id"],),
                )
                inventory_movement_rows = [row["payload"] for row in cursor.fetchall()]
                cursor.execute(
                    """SELECT i.source_product_id, SUM(i.quantity)::numeric(18,4) AS purchased_quantity,
                              SUM(i.line_total)::numeric(18,2) AS purchased_value
                       FROM inventory_purchase_items i
                       JOIN financial_transactions t ON t.id=i.transaction_id AND t.business_id=i.business_id
                       WHERE i.business_id=%s AND t.transaction_date<=%s
                         AND (t.created_at AT TIME ZONE 'America/Bogota')::date<=%s
                         AND (t.status<>'CANCELLED' OR t.cancelled_at::date>%s)
                       GROUP BY i.source_product_id""",
                    (identity["business_id"],today,today,today),
                )
                inventory_purchase_rows=cursor.fetchall()
                cursor.execute(
                    """SELECT l.id,l.principal_amount,l.annual_interest_rate,l.start_date,l.maturity_date,
                              l.installments_count,l.grace_period_months,l.grace_interest_pending,
                              GREATEST(l.principal_amount-COALESCE(SUM(p.principal_amount),0),0)::numeric(18,2)
                                AS outstanding_balance,
                              l.status,
                              COALESCE(ARRAY_AGG(DISTINCT p.installment_number)
                                FILTER (WHERE p.installment_number IS NOT NULL),ARRAY[]::integer[]) AS paid_installments
                       FROM simple_loans l
                       LEFT JOIN simple_loan_payments p ON p.loan_id=l.id
                         AND p.payment_date<=%s
                         AND (p.reversal_cash_movement_id IS NULL OR NOT EXISTS (
                           SELECT 1 FROM simple_cash_movements rev
                           WHERE rev.id=p.reversal_cash_movement_id AND rev.movement_date<=%s
                         ))
                       WHERE l.business_id=%s AND l.start_date<=%s
                       GROUP BY l.id""",
                    (today, today, identity["business_id"], today),
                )
                loan_rows = cursor.fetchall()
                all_biofloc_cost = Decimal("0.00")
                all_biofloc_complete = True
                if all_periods:
                    cursor.execute(
                        """SELECT
                             COALESCE(SUM((detail->>'costo_total')::numeric),0)::numeric(18,2) AS total
                           FROM integration_source_records r
                           CROSS JOIN LATERAL jsonb_array_elements(COALESCE(r.payload->'cost_detail'->'detalle','[]'::jsonb)) detail
                           WHERE r.business_id=%s AND r.source_system='BIOFLOC_ERP'
                             AND r.source_entity='cycle_costs' AND r.source_deleted_at IS NULL
                             AND ((detail->>'fecha')::timestamptz AT TIME ZONE 'America/Bogota')::date<=%s
                             AND NOT EXISTS (
                               SELECT 1 FROM financial_transactions manual
                               JOIN financial_categories category ON category.id=manual.category_id
                               WHERE manual.business_id=r.business_id
                                 AND manual.cycle_external_id=r.payload->'lote'->>'codigo'
                                 AND manual.transaction_type='EXPENSE'
                                 AND category.name IN ('Alimento','Alevinos','Insumos de biofloc')
                                 AND date_trunc('month',manual.transaction_date)::date=date_trunc('month',((detail->>'fecha')::timestamptz AT TIME ZONE 'America/Bogota'))::date
                                 AND (manual.status<>'CANCELLED' OR manual.cancelled_at::date>CURRENT_DATE)
                             )""",
                        (identity["business_id"], today),
                    )
                    all_biofloc_row = cursor.fetchone()
                    all_biofloc_cost = _statement_money(all_biofloc_row["total"])
                    # Use the same accumulated per-cycle validation as the cycle report.
                    # The old SQL read a legacy JSON path and could silently treat a
                    # missing flag as complete, publishing an unsupported historical result.
                    all_biofloc_complete = _started_cycle_costs_complete(
                        current_cycle_data.get("cycles", []), today
                    )
    except psycopg.Error as exc:
        logger.exception(
            "simple_finance_dashboard database failure business_id=%s month=%s",
            identity.get("business_id"), month,
        )
        raise HTTPException(status_code=503, detail="No fue posible calcular el resumen financiero") from exc

    inventory = _calculate_inventory_valuation(
        inventory_stock_rows, inventory_type_rows, inventory_movement_rows, today,
        purchase_rows=inventory_purchase_rows
    )
    current_summary = current_summary_result["summary"]
    period_summary = period_summary_result["summary"]
    current_cash_balances = current_summary_result["cash_balances"]
    period_cash_balances = period_summary_result["cash_balances"]
    current_cash = sum(
        (_statement_money(row["balance"]) for row in current_cash_balances),
        Decimal("0.00"),
    )
    period_cash = sum(
        (_statement_money(row["balance"]) for row in period_cash_balances),
        Decimal("0.00"),
    )
    receivable = _statement_money(current_summary.get("receivable"))
    payable = _statement_money(current_summary.get("payable"))
    inventory_value = (
        _statement_money(inventory["value"]) if inventory["complete"] else None
    )

    outstanding_loans = sum(
        (
            _statement_money(loan.get("outstanding_balance"))
            for loan in loan_rows
            if str(loan.get("status") or "").upper() == "ACTIVE"
        ),
        Decimal("0.00"),
    ).quantize(Decimal("0.01"))
    current_loan_principal = min(
        _loan_principal_due_within_twelve_months(loan_rows, today),
        outstanding_loans,
    ).quantize(Decimal("0.01"))

    known_current_assets = (
        current_cash + receivable + (inventory_value or Decimal("0.00"))
    ).quantize(Decimal("0.01"))
    total_debt = (payable + outstanding_loans).quantize(Decimal("0.01"))
    # Keep the dashboard aligned with the statements: include loan principal
    # contractually due within the next twelve months in current liabilities.
    current_liabilities = (payable + current_loan_principal).quantize(Decimal("0.01"))
    working_capital = (
        _calculate_known_working_capital(
            known_current_assets, payable, current_loan_principal
        )
        if inventory_value is not None else None
    )

    cycle_rows = cycle_data.get("cycles", [])
    current_cycle_rows = current_cycle_data.get("cycles", [])
    active_cycles = []
    started_cycles = []
    accumulated_production_cost = Decimal("0.00")
    accumulated_direct_cost = Decimal("0.00")
    accumulated_shared_cost = Decimal("0.00")
    accumulated_complete = _statement_money(
        current_cycle_data.get("unassigned_production_cost")
    ) == Decimal("0.00")
    for cycle in cycle_rows:
        lot = cycle.get("lot") or {}
        if lot.get("fecha_siembra") and str(lot["fecha_siembra"])[:10] <= period_cutoff.isoformat():
            started_cycles.append(cycle)
    for cycle in current_cycle_rows:
        lot = cycle.get("lot") or {}
        state_name = str((lot.get("estado") or {}).get("nombre") or "").upper()
        if state_name == "ACTIVO":
            active_cycles.append({
                "cycle_external_id": cycle.get("source_id") or lot.get("codigo"),
                "code": lot.get("codigo") or cycle.get("cycle_external_id") or "Ciclo",
                "tank_external_id": lot.get("estanque_id"),
                "sowing_date": lot.get("fecha_siembra"),
                "estimated_harvest_date": lot.get("fecha_estimada_cosecha"),
                "state": state_name,
            })
            accumulated = cycle.get("accumulated") or {}
            accumulated_direct_cost += _statement_money(accumulated.get("production_cost"))
            accumulated_shared_cost += _statement_money(accumulated.get("allocated_shared_expenses"))
            accumulated_production_cost += (
                _statement_money(accumulated.get("production_cost"))
                + _statement_money(accumulated.get("allocated_shared_expenses"))
            )
            if accumulated.get("result_complete") is not True:
                accumulated_complete = False

    monthly_biofloc_cost = Decimal("0.00")
    monthly_costs_complete = (
        _statement_money(cycle_data.get("unassigned_production_cost_month"))
        == Decimal("0.00")
    )
    for cycle in started_cycles:
        monthly = cycle.get("monthly") or {}
        reason = str(cycle.get("biofloc_costs_reason") or "")
        if cycle.get("biofloc_cost_detail_valid") is True and reason not in {
            "AQUACONTA_MANUAL_PRODUCTION_COST_REVIEW",
            "AQUACONTA_UNASSIGNED_PRODUCTION_COST_REVIEW",
        }:
            monthly_biofloc_cost += _statement_money(cycle.get("biofloc_cost_to_month"))
        if monthly.get("result_complete") is not True:
            monthly_costs_complete = False
    if all_periods:
        monthly_biofloc_cost = all_biofloc_cost
        monthly_costs_complete = monthly_costs_complete and all_biofloc_complete
    monthly_biofloc_cost = monthly_biofloc_cost.quantize(Decimal("0.01"))
    monthly_total_expenses = (
        _statement_money(period_summary.get("expenses_recognized"))
        + monthly_biofloc_cost
    ).quantize(Decimal("0.01"))
    monthly_income = _statement_money(period_summary.get("income_recognized"))
    monthly_result = (
        (monthly_income - monthly_total_expenses).quantize(Decimal("0.01"))
        if monthly_costs_complete else None
    )

    return {
        "period": {
            "month": "all" if all_periods else month,
            "cutoff": period_cutoff.isoformat(),
            "is_closed": False if all_periods else period_cutoff == period_month_end,
        },
        "current_as_of": today.isoformat(),
        "period_summary": {
            **{key: str(value) if isinstance(value, Decimal) else value
               for key, value in period_summary.items()},
            "monthly_biofloc_production_cost": str(monthly_biofloc_cost),
            "monthly_total_expenses": str(monthly_total_expenses) if monthly_costs_complete else None,
            "monthly_operating_result": str(monthly_result) if monthly_result is not None else None,
            "monthly_costs_complete": monthly_costs_complete,
        },
        "current_cash_balances": current_cash_balances,
        "period_cash_balances": period_cash_balances,
        "cash": {
            "current_available": str(current_cash),
            "current_as_of": today.isoformat(),
            "period_closing": str(period_cash),
            "period_as_of": period_cutoff.isoformat(),
        },
        "assets": {
            "cash_and_banks": str(current_cash),
            "accounts_receivable": str(receivable),
            "inventory_value": str(inventory_value) if inventory_value is not None else None,
            "inventory_valuation_complete": bool(inventory["complete"]),
            "known_current_assets": str(known_current_assets) if inventory_value is not None else None,
        },
        "liabilities": {
            "accounts_payable": str(payable),
            "outstanding_loans": str(outstanding_loans),
            "total_debt": str(total_debt),
            "current_loan_principal_due_12_months": str(current_loan_principal),
            "current_liabilities": str(current_liabilities),
        },
        "working_capital": str(working_capital) if working_capital is not None else None,
        "cycles": {
            "active_count": len(active_cycles),
            "active": active_cycles,
        },
        "production": {
            "active_cycles_accumulated_cost": str(accumulated_production_cost.quantize(Decimal("0.01"))),
            "active_cycles_accumulated_direct_cost": str(accumulated_direct_cost.quantize(Decimal("0.01"))),
            "active_cycles_accumulated_shared_cost": str(accumulated_shared_cost.quantize(Decimal("0.01"))),
            "accumulated_costs_complete": accumulated_complete,
            "monthly_biofloc_cost": str(monthly_biofloc_cost),
            "monthly_costs_complete": monthly_costs_complete,
            "unassigned_production_costs": current_cycle_data.get("unassigned_production_costs", []),
        },
    }


def _build_income_statement(
    category_rows: list[dict[str, Any]],
    biofloc_cost: Decimal,
    costs_complete: bool,
    incomplete_reason: str | None,
) -> dict[str, Any]:
    production_names={"Alimento","Alevinos","Insumos de biofloc","Energía","Mano de obra","Sanidad y manejo"}
    financial_names={"Intereses y financiación"}
    income=Decimal("0.00")
    manual_production=Decimal("0.00")
    operating=Decimal("0.00")
    shared_expenses=Decimal("0.00")
    financial=Decimal("0.00")
    for row in category_rows:
        amount=_statement_money(row.get("amount"))
        name=str(row.get("name") or "")
        category_type=str(row.get("category_type") or "")
        is_shared=bool(row.get("is_shared_expense",False))
        if category_type=="INCOME" and name in {"Venta de pescado","Venta de tilapia"}:
            income+=amount
        elif category_type=="EXPENSE":
            if is_shared:
                # Shared/general expenses remain operating expenses regardless of
                # their category name (e.g. shared energy or labour). They must
                # never be absorbed into direct production cost.
                operating+=amount
                shared_expenses+=amount
            elif name in production_names:
                manual_production+=amount
            elif name in financial_names:
                financial+=amount
            else:
                operating+=amount
    production=(manual_production+biofloc_cost).quantize(Decimal("0.01"))
    total=(production+operating+financial).quantize(Decimal("0.01"))
    gross=(income-production).quantize(Decimal("0.01"))
    operating_result=(gross-operating).quantize(Decimal("0.01"))
    net=(operating_result-financial).quantize(Decimal("0.01"))
    return {
        "revenue":str(income),
        "manual_production_cost":str(manual_production),
        "biofloc_consumption_cost":str(biofloc_cost),
        "production_cost":str(production),
        "gross_profit":str(gross) if costs_complete else None,
        "operating_expenses":str(operating),
        "shared_expenses":str(shared_expenses),
        "operating_profit":str(operating_result) if costs_complete else None,
        "financial_expenses":str(financial),
        "total_expenses":str(total),
        "net_profit":str(net) if costs_complete else None,
        "gross_margin_pct":str((gross/income*Decimal("100")).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)) if costs_complete and income>0 else None,
        "net_margin_pct":str((net/income*Decimal("100")).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)) if costs_complete and income>0 else None,
        "costs_complete":costs_complete,
        "incomplete_reason":incomplete_reason,
    }


@app.get("/api/v1/finance/statements",tags=["reports"])
def simple_financial_statements(
    month: str,
    as_of: date | None = None,
    identity: dict[str,str] = Depends(current_identity),
) -> dict[str,Any]:
    all_periods=month=="all"
    today=datetime.now(ZoneInfo("America/Bogota")).date()
    if all_periods:
        period_end=min(as_of,today) if as_of is not None else today
        try:
            with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        """SELECT LEAST(
                             (SELECT MIN(transaction_date)::date FROM financial_transactions WHERE business_id=%s),
                             (SELECT MIN(((detail->>'fecha')::timestamptz AT TIME ZONE 'America/Bogota')::date)
                              FROM integration_source_records r
                              CROSS JOIN LATERAL jsonb_array_elements(COALESCE(r.payload->'cost_detail'->'detalle','[]'::jsonb)) detail
                              WHERE r.business_id=%s AND r.source_system='BIOFLOC_ERP'
                                AND r.source_entity='cycle_costs' AND r.source_deleted_at IS NULL)
                           ) AS first_activity_date""",
                        (identity["business_id"],identity["business_id"]),
                    )
                    first_activity=cursor.fetchone()["first_activity_date"]
        except psycopg.Error as exc:
            logger.exception("simple_financial_statements history range lookup failed business_id=%s",identity.get("business_id"))
            raise HTTPException(status_code=503,detail="No fue posible determinar el inicio del historial financiero") from exc
        period_start=(first_activity or period_end).replace(day=1)
        period_label="all"
    else:
        try:
            period_start=date.fromisoformat(f"{month}-01")
        except ValueError as exc:
            raise HTTPException(status_code=422,detail="El mes debe tener formato AAAA-MM o usar all") from exc
        if not 2000<=period_start.year<=2200:
            raise HTTPException(status_code=422,detail="El año del periodo no es válido")
        month_end=date(period_start.year,period_start.month,calendar.monthrange(period_start.year,period_start.month)[1])
        period_end=min(month_end,as_of) if as_of is not None else month_end
        period_label=month
    previous_day=date.fromordinal(period_start.toordinal()-1)

    # Reuse the same production and financial calculations already used by the
    # monthly screens. The statement endpoint does not introduce a second ledger.
    current=simple_finance_summary(as_of=period_end,identity=identity) if all_periods else simple_finance_summary(month=month,as_of=period_end,identity=identity)
    previous=simple_finance_summary(as_of=previous_day,identity=identity)
    cycle_data=cycle_financial_summary(year=period_end.year,month=period_end.month,as_of=period_end,identity=identity)

    purchase_match=_biofloc_purchase_match_sql("t","c")
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"""
                    SELECT c.name,c.category_type,t.is_shared_expense,t.cycle_external_id,
                           COALESCE(SUM(t.amount) FILTER (
                             WHERE t.transaction_type<>'EXPENSE'
                                OR (
                                  NOT ({purchase_match})
                                  AND {_fixed_asset_purchase_exclusion_sql("t")}
                                )
                           ),0)::numeric(18,2) AS amount
                    FROM financial_transactions t
                    JOIN financial_categories c ON c.id=t.category_id
                    WHERE t.business_id=%s
                      AND t.transaction_date BETWEEN %s AND %s
                      AND (t.status<>'CANCELLED' OR (
                        t.cancelled_at::date>%s
                        AND (t.created_at AT TIME ZONE 'America/Bogota')::date<=%s
                      ))
                    GROUP BY c.name,c.category_type,t.is_shared_expense,t.cycle_external_id
                    ORDER BY c.category_type,c.name,t.is_shared_expense,t.cycle_external_id
                    """,
                    (identity["business_id"],period_start,period_end,period_end,period_end),
                )
                category_rows=cursor.fetchall()
                cursor.execute(
                    """
                    SELECT COALESCE(SUM(
                      GREATEST(l.principal_amount-COALESCE(paid.principal_paid,0),0)
                    ),0)::numeric(18,2) AS outstanding_debt
                    FROM simple_loans l
                    LEFT JOIN LATERAL (
                      SELECT COALESCE(SUM(p.principal_amount),0)::numeric(18,2) AS principal_paid
                      FROM simple_loan_payments p
                      LEFT JOIN simple_cash_movements reversal
                        ON reversal.id=p.reversal_cash_movement_id
                      WHERE p.loan_id=l.id
                        AND p.payment_date<=%s
                        AND (p.reversal_cash_movement_id IS NULL OR reversal.movement_date>%s)
                    ) paid ON TRUE
                    WHERE l.business_id=%s AND l.start_date<=%s
                    """,
                    (period_end,period_end,identity["business_id"],period_end),
                )
                loan_row=cursor.fetchone()
                cursor.execute(
                    """SELECT l.id,l.principal_amount,l.annual_interest_rate,l.start_date,l.maturity_date,
                              l.installments_count,l.grace_period_months,l.grace_interest_pending,
                              l.outstanding_balance,l.status,
                              COALESCE(ARRAY_AGG(DISTINCT p.installment_number)
                                FILTER (WHERE p.installment_number IS NOT NULL),ARRAY[]::integer[]) AS paid_installments
                       FROM simple_loans l
                       LEFT JOIN simple_loan_payments p ON p.loan_id=l.id
                         AND p.payment_date<=%s
                         AND (p.reversal_cash_movement_id IS NULL OR NOT EXISTS (
                           SELECT 1 FROM simple_cash_movements rev
                           WHERE rev.id=p.reversal_cash_movement_id AND rev.movement_date<=%s
                         ))
                       WHERE l.business_id=%s AND l.start_date<=%s
                       GROUP BY l.id""",
                    (period_end,period_end,identity["business_id"],period_end),
                )
                current_loan_rows=cursor.fetchall()
                current_loan_principal_due=_loan_principal_due_within_twelve_months(
                    current_loan_rows,period_end
                )
                current_loan_principal_due=min(
                    current_loan_principal_due,_statement_money(loan_row["outstanding_debt"])
                ).quantize(Decimal("0.01"))
                cursor.execute(
                    f"""
                    SELECT
                      COALESCE(SUM(t.amount) FILTER (
                        WHERE c.category_type='INCOME' AND c.name='Aportes del propietario' AND t.status='PAID'
                      ),0)::numeric(18,2) AS owner_contributions,
                      COALESCE(SUM(t.amount) FILTER (
                        WHERE c.category_type='INCOME' AND c.name IN ('Venta de pescado','Venta de tilapia')
                      ),0)::numeric(18,2) AS recognized_income,
                      COALESCE(SUM(t.amount) FILTER (
                        WHERE c.category_type='EXPENSE'
                          AND NOT ({purchase_match})
                          AND {_fixed_asset_purchase_exclusion_sql("t")}
                      ),0)::numeric(18,2) AS recognized_expenses,
                      COALESCE(SUM(t.amount) FILTER (
                        WHERE c.category_type='EXPENSE'
                          AND NOT ({purchase_match})
                          AND {_fixed_asset_purchase_exclusion_sql("t")}
                          AND c.name IN ('Alimento','Alevinos','Insumos de biofloc','Energía','Mano de obra','Sanidad y manejo')
                          AND t.cycle_external_id IS NOT NULL
                      ),0)::numeric(18,2) AS assigned_cycle_production_cost
                    FROM financial_transactions t
                    JOIN financial_categories c ON c.id=t.category_id
                    WHERE t.business_id=%s AND t.transaction_date<=%s
                      AND (t.status<>'CANCELLED' OR (
                        t.cancelled_at::date>%s
                        AND (t.created_at AT TIME ZONE 'America/Bogota')::date<=%s
                      ))
                    """,
                    (identity["business_id"],period_end,period_end,period_end),
                )
                balance_totals=cursor.fetchone()
                cursor.execute(
                    """
                    SELECT COALESCE(SUM(opening_balance),0)::numeric(18,2) AS opening_balances
                    FROM simple_cash_accounts
                    WHERE business_id=%s AND is_active=TRUE AND opening_date<=%s
                    """,
                    (identity["business_id"],period_end),
                )
                opening_row=cursor.fetchone()
                cursor.execute(
                    """
                    SELECT payload FROM integration_source_records
                    WHERE business_id=%s AND source_system='BIOFLOC_ERP'
                      AND source_entity='inventory_stock' AND source_deleted_at IS NULL
                    """,
                    (identity["business_id"],),
                )
                inventory_stock_rows=[row["payload"] for row in cursor.fetchall()]
                cursor.execute(
                    """
                    SELECT payload FROM integration_source_records
                    WHERE business_id=%s AND source_system='BIOFLOC_ERP'
                      AND source_entity='inventory_movement_types' AND source_deleted_at IS NULL
                    """,
                    (identity["business_id"],),
                )
                inventory_movement_type_rows=[row["payload"] for row in cursor.fetchall()]
                cursor.execute(
                    """
                    SELECT payload FROM integration_source_records
                    WHERE business_id=%s AND source_system='BIOFLOC_ERP'
                      AND source_entity='inventory_movements' AND source_deleted_at IS NULL
                    """,
                    (identity["business_id"],),
                )
                inventory_movement_rows=[row["payload"] for row in cursor.fetchall()]
                cursor.execute(
                    """SELECT i.source_product_id, SUM(i.quantity)::numeric(18,4) AS purchased_quantity,
                              SUM(i.line_total)::numeric(18,2) AS purchased_value
                       FROM inventory_purchase_items i
                       JOIN financial_transactions t ON t.id=i.transaction_id AND t.business_id=i.business_id
                       WHERE i.business_id=%s AND t.transaction_date<=%s
                         AND (t.created_at AT TIME ZONE 'America/Bogota')::date<=%s
                         AND (t.status<>'CANCELLED' OR t.cancelled_at::date>%s)
                       GROUP BY i.source_product_id""",
                    (identity["business_id"],period_end,period_end,period_end),
                )
                inventory_purchase_rows=cursor.fetchall()
                cursor.execute(
                    """
                    SELECT DISTINCT ON (payload->'lote'->>'codigo')
                      payload->'lote'->>'codigo' AS cycle_external_id,
                      NULLIF(payload->'eficiencia'->>'fca','') AS fca,
                      NULLIF(payload->'eficiencia'->>'costo_por_kg','') AS cost_per_kg,
                      NULLIF(payload->'eficiencia'->>'costo_por_kg_motivo','') AS cost_per_kg_reason,
                      NULLIF(payload->'eficiencia'->>'alimento_real_acumulado_kg','') AS feed_supplied_kg,
                      NULLIF(payload->'productividad'->>'ganancia_biomasa_kg','') AS biomass_gain_kg,
                      NULLIF(payload->'productividad'->>'peso_cosechado_kg','') AS harvested_kg,
                      NULLIF(payload->'productividad'->>'biomasa_actual_kg','') AS current_biomass_kg,
                      NULLIF(payload->'productividad'->>'mortalidad_porcentaje','') AS mortality_pct,
                      NULLIF(payload->'productividad'->>'supervivencia_porcentaje','') AS survival_pct,
                      synced_at
                    FROM integration_source_records
                    WHERE business_id=%s AND source_system='BIOFLOC_ERP'
                      AND source_entity='cycle_costs' AND source_deleted_at IS NULL
                    ORDER BY payload->'lote'->>'codigo',synced_at DESC
                    """,
                    (identity["business_id"],),
                )
                production_indicators=cursor.fetchall()
    except psycopg.Error as exc:
        logger.exception("simple_financial_statements database failure business_id=%s month=%s",identity.get("business_id"),month)
        raise HTTPException(status_code=503,detail="No fue posible calcular los estados financieros") from exc

    cycles=cycle_data.get("cycles",[])
    started_cycles=[
        cycle for cycle in cycles
        if (cycle.get("lot") or {}).get("fecha_siembra")
        and str(cycle["lot"]["fecha_siembra"])[:10]<=period_end.isoformat()
    ]
    unassigned=_statement_money(cycle_data.get("unassigned_production_cost_month"))
    accumulated_unassigned=_statement_money(cycle_data.get("unassigned_production_cost"))
    incomplete_cycles=[
        str(cycle.get("cycle_external_id") or "Ciclo sin identificador")
        for cycle in started_cycles
        if (cycle.get("monthly") or {}).get("result_complete") is not True
    ]
    incomplete_accumulated_cycles=[
        str(cycle.get("cycle_external_id") or "Ciclo sin identificador")
        for cycle in started_cycles
        if (cycle.get("accumulated") or {}).get("result_complete") is not True
    ]
    biofloc_cost=Decimal("0.00")
    for cycle in started_cycles:
        reason=str(cycle.get("biofloc_costs_reason") or "")
        if cycle.get("biofloc_cost_detail_valid") is True and reason not in {
            "AQUACONTA_MANUAL_PRODUCTION_COST_REVIEW",
            "AQUACONTA_UNASSIGNED_PRODUCTION_COST_REVIEW",
        }:
            biofloc_cost+=_statement_money(cycle.get("biofloc_cost_to_month"))
    biofloc_cost=biofloc_cost.quantize(Decimal("0.01"))
    if all_periods:
        accumulated_cycle_production=sum(
            (_statement_money((cycle.get("accumulated") or {}).get("production_cost")) for cycle in started_cycles),
            Decimal("0.00"),
        )
        assigned_cycle_manual_cost=_statement_money(balance_totals["assigned_cycle_production_cost"])
        biofloc_cost=max(Decimal("0.00"),(accumulated_cycle_production-assigned_cycle_manual_cost).quantize(Decimal("0.01")))
    costs_complete=(not incomplete_accumulated_cycles and accumulated_unassigned==0) if all_periods else (not incomplete_cycles and unassigned==0)
    incomplete_reason=None
    if all_periods and incomplete_accumulated_cycles:
        incomplete_reason="Hay ciclos con conciliación histórica incompleta: "+", ".join(incomplete_accumulated_cycles)
    elif incomplete_cycles:
        incomplete_reason="Hay ciclos sin conciliación productiva completa: "+", ".join(incomplete_cycles)
    elif (accumulated_unassigned if all_periods else unassigned)>0:
        incomplete_reason="Hay costos productivos sin asignar."
    income_statement=_build_income_statement(category_rows,biofloc_cost,costs_complete,incomplete_reason)

    current_summary=current["summary"]
    previous_cash=sum((_statement_money(item["balance"]) for item in previous["cash_balances"]),Decimal("0.00"))
    closing_cash=sum((_statement_money(item["balance"]) for item in current["cash_balances"]),Decimal("0.00"))
    receivable=_statement_money(current_summary.get("receivable"))
    payable=_statement_money(current_summary.get("payable"))
    loan_debt=_statement_money(loan_row["outstanding_debt"])
    inventory_valuation=_calculate_inventory_valuation(
        inventory_stock_rows,inventory_movement_type_rows,inventory_movement_rows,period_end,
        purchase_rows=inventory_purchase_rows
    )
    inventory_value=_statement_money(inventory_valuation["value"]) if inventory_valuation["complete"] else Decimal("0.00")
    known_current_assets=(closing_cash+receivable+inventory_value).quantize(Decimal("0.01"))
    known_liabilities=(payable+loan_debt).quantize(Decimal("0.01"))
    opening_balances=_statement_money(opening_row["opening_balances"])
    owner_contributions_total=_statement_money(balance_totals["owner_contributions"])
    lifetime_income=_statement_money(balance_totals["recognized_income"])
    lifetime_manual_expenses=_statement_money(balance_totals["recognized_expenses"])
    assigned_cycle_manual_cost=_statement_money(balance_totals["assigned_cycle_production_cost"])
    accumulated_cycle_production=sum(
        (_statement_money((cycle.get("accumulated") or {}).get("production_cost")) for cycle in started_cycles),
        Decimal("0.00"),
    )
    biofloc_consumption_to_date=max(
        Decimal("0.00"),
        (accumulated_cycle_production-assigned_cycle_manual_cost).quantize(Decimal("0.01")),
    )
    balance_costs_complete=not incomplete_accumulated_cycles and accumulated_unassigned==0
    retained_earnings=(
        lifetime_income-lifetime_manual_expenses-biofloc_consumption_to_date
    ).quantize(Decimal("0.01")) if balance_costs_complete else None
    registered_equity=(
        opening_balances+owner_contributions_total+retained_earnings
    ).quantize(Decimal("0.01")) if retained_earnings is not None else None
    balance_difference=(
        known_current_assets-known_liabilities-registered_equity
    ).quantize(Decimal("0.01")) if registered_equity is not None else None
    products_with_stock=int(inventory_valuation["products_with_stock"])
    current_liabilities=(payable+current_loan_principal_due).quantize(Decimal("0.01"))
    working_capital=_calculate_known_working_capital(
        known_current_assets,payable,current_loan_principal_due
    )
    current_ratio=(known_current_assets/current_liabilities).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP) if current_liabilities>0 else None

    cash_collections=_statement_money(current_summary.get("cash_collections"))
    owner_contributions=_statement_money(current_summary.get("cash_owner_contributions"))
    loan_disbursements=_statement_money(current_summary.get("cash_financing_inflows"))
    cash_disbursements=_statement_money(current_summary.get("cash_disbursements"))
    net_cash_flow=_statement_money(current_summary.get("net_cash_flow"))
    calculated_closing=(previous_cash+net_cash_flow).quantize(Decimal("0.01"))
    reconciliation_difference=(closing_cash-calculated_closing).quantize(Decimal("0.01"))

    fca_by_cycle=[]
    for row in production_indicators:
        try:
            fca=Decimal(str(row["fca"])) if row.get("fca") is not None else None
            cost_per_kg=Decimal(str(row["cost_per_kg"])) if row.get("cost_per_kg") is not None else None
        except (ValueError,TypeError,ArithmeticError):
            fca=None
            cost_per_kg=None
        def optional_metric(key: str) -> str | None:
            try:
                return str(Decimal(str(row[key]))) if row.get(key) is not None else None
            except (ValueError,TypeError,ArithmeticError):
                return None
        if any(row.get(key) is not None for key in (
            "fca","cost_per_kg","feed_supplied_kg","biomass_gain_kg","harvested_kg","current_biomass_kg",
            "mortality_pct","survival_pct","cost_per_kg_reason"
        )):
            fca_by_cycle.append({
                "cycle_external_id":row.get("cycle_external_id"),
                "fca":str(fca) if fca is not None else None,
                "cost_per_kg":str(cost_per_kg) if cost_per_kg is not None else None,
                "cost_per_kg_reason":row.get("cost_per_kg_reason"),
                "feed_supplied_kg":optional_metric("feed_supplied_kg"),
                "biomass_gain_kg":optional_metric("biomass_gain_kg"),
                "harvested_kg":optional_metric("harvested_kg"),
                "current_biomass_kg":optional_metric("current_biomass_kg"),
                "mortality_pct":optional_metric("mortality_pct"),
                "survival_pct":optional_metric("survival_pct"),
                "synced_at":row["synced_at"].isoformat() if row.get("synced_at") else None,
            })

    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """SELECT COALESCE(SUM(purchase_value),0)::numeric(18,2) AS total,
                              COUNT(*)::integer AS asset_count
                       FROM simple_fixed_assets
                       WHERE business_id=%s AND is_active=TRUE AND purchase_date<=%s""",
                    (identity["business_id"],period_end),
                )
                fixed_assets_row=cursor.fetchone()
        fixed_assets_value=Decimal(fixed_assets_row["total"] or 0)
        fixed_assets_registered=True
        fixed_assets_count=int(fixed_assets_row["asset_count"] or 0)
    except psycopg.Error as exc:
        logger.exception("Could not load fixed assets for balance sheet")
        fixed_assets_value=None
        fixed_assets_registered=False
        fixed_assets_count=None
    total_assets=None if fixed_assets_value is None or not inventory_valuation["complete"] else (
        closing_cash+receivable+inventory_value+fixed_assets_value
    ).quantize(Decimal("0.01"))
    total_liabilities=known_liabilities
    total_equity=registered_equity
    balance_difference=(
        total_assets-total_liabilities-total_equity
    ).quantize(Decimal("0.01")) if total_assets is not None and total_equity is not None else None
    balance_missing_components=[
        *(["Inventario: no se pudo conciliar la valoración a partir del historial de movimientos de Biofloc."] if not inventory_valuation["complete"] else []),
        *(["Activos fijos: no fue posible consultar el registro."] if not fixed_assets_registered else []),
        *(["El patrimonio y los resultados acumulados no pueden cerrarse mientras falten costos productivos históricos conciliados."] if retained_earnings is None else []),
        *(["La ecuación contable presenta una diferencia entre activos, pasivos y patrimonio."] if balance_difference is None or abs(balance_difference)>Decimal("0.01") else []),
    ]
    balance_status="COMPLETE" if not balance_missing_components else "INCOMPLETE"

    return {
        "period":{"month":period_label,"start":period_start.isoformat(),"end":period_end.isoformat(),"basis":"ACCRUAL","all_history":all_periods},
        "income_statement":income_statement,
        "balance_sheet":{
            "as_of":period_end.isoformat(),
            "cash_and_banks":str(closing_cash),
            "accounts_receivable":str(receivable),
            "inventory_value":str(inventory_value) if inventory_valuation["complete"] else None,
            "fixed_assets_value":str(fixed_assets_value) if fixed_assets_value is not None else None,
            "fixed_assets_registered":fixed_assets_registered,
            "fixed_assets_count":fixed_assets_count,
            "inventory_valuation_complete":inventory_valuation["complete"],
            "inventory_movement_count":inventory_valuation["movement_count"],
            "known_current_assets":str(known_current_assets),
            "total_assets":str(total_assets) if total_assets is not None else None,
            "accounts_payable":str(payable),
            "outstanding_loans":str(loan_debt),
            "known_liabilities":str(known_liabilities),
            "total_liabilities":str(total_liabilities),
            "opening_balances":str(opening_balances),
            "owner_contributions":str(owner_contributions_total),
            "retained_earnings":str(retained_earnings) if retained_earnings is not None else None,
            "registered_equity":str(registered_equity) if registered_equity is not None else None,
            "total_equity":str(total_equity) if total_equity is not None else None,
            "balance_difference":str(balance_difference) if balance_difference is not None else None,
            "products_with_stock":products_with_stock,
            "products_with_stock_without_financial_valuation":int(inventory_valuation["products_without_valuation"]),
            "status":balance_status,
            "missing_components":balance_missing_components,
            "note":(
                "El balance muestra los componentes identificados y mantiene pendientes únicamente los elementos indicados en missing_components. "
                "Los activos fijos se incorporan por su valor de adquisición registrado, sin depreciación automática. "
                "No se inventan saldos ni se fuerza la ecuación a cero."
            ),
        },
        "cash_flow":{
            "opening_cash_and_banks":str(previous_cash),
            "collections":str(cash_collections),
            "owner_contributions":str(owner_contributions),
            "loan_disbursements":str(loan_disbursements),
            "cash_disbursements":str(cash_disbursements),
            "net_cash_flow":str(net_cash_flow),
            "closing_cash_and_banks":str(closing_cash),
            "reconciliation_difference":str(reconciliation_difference),
            "reconciled":abs(reconciliation_difference)<=Decimal("0.01"),
            "note":"Las transferencias entre caja y banco no se cuentan como ingresos ni egresos consolidados.",
        },
        "indicators":{
            "working_capital":str(working_capital),
            "current_assets_known":str(known_current_assets),
            "current_assets_cash_and_banks":str(closing_cash),
            "current_assets_receivable":str(receivable),
            "current_assets_inventory":str(inventory_value),
            "current_liabilities_known":str(current_liabilities),
            "current_liabilities_payable":str(payable),
            "current_loan_principal_due_12_months":str(current_loan_principal_due),
            "current_ratio":str(current_ratio) if current_ratio is not None else None,
            "total_known_debt":str(known_liabilities),
            "fca_by_cycle":fca_by_cycle,
            "profitability_available":costs_complete,
        },
    }

@app.get("/api/v1/finance/cash-movements", tags=["simple-finance"])
def list_simple_cash_movements(
    cash_location: Literal["CASH", "BANK"] | None = None,
    month: str | None = None,
    identity: dict[str, str] = Depends(current_identity),
) -> dict[str, Any]:
    month_start = None
    if month:
        try:
            month_start = date.fromisoformat(f"{month}-01")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="El mes debe tener formato AAAA-MM") from exc
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """SELECT id,transaction_id,movement_type,cash_location,amount,movement_date,description,reversal_of_movement_id
                       FROM simple_cash_movements
                       WHERE business_id=%s
                         AND (%s::text IS NULL OR cash_location=%s)
                         AND (%s::date IS NULL OR date_trunc('month',movement_date)::date=%s::date)
                       ORDER BY movement_date DESC,created_at DESC""",
                    (identity["business_id"], cash_location, cash_location, month_start, month_start),
                )
                rows = cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="No fue posible consultar caja y bancos") from exc
    return {"movements": rows}


class SimpleCashAccountRequest(BaseModel):
    opening_balance: Decimal = Field(ge=0)
    opening_date: date
    name: str = Field(min_length=2,max_length=100)

class SimpleCashTransferRequest(BaseModel):
    source: Literal["CASH","BANK"]
    destination: Literal["CASH","BANK"]
    amount: Decimal = Field(gt=0)
    movement_date: date
    idempotency_key: UUID
    description: str = Field(default="Traslado entre cuentas",min_length=3,max_length=240)

    @model_validator(mode="after")
    def validate_distinct_accounts(self):
        if self.source == self.destination:
            raise ValueError("La cuenta de origen y destino deben ser diferentes")
        return self


def cash_transfer_idempotency_keys(key: UUID) -> tuple[UUID, UUID]:
    return uuid5(key, "source"), uuid5(key, "destination")




class SimpleBudgetLineInput(BaseModel):
    category_id: UUID
    month: int = Field(ge=1,le=12)
    amount: Decimal = Field(ge=0)
    cycle_external_id: str | None = Field(default=None,max_length=100)


class SimpleBudgetInput(BaseModel):
    name: str = Field(min_length=2,max_length=160)
    year: int = Field(ge=2000,le=2200)
    lines: list[SimpleBudgetLineInput] = Field(min_length=1,max_length=500)


class SimpleLoanInput(BaseModel):
    lender_name: str = Field(min_length=2,max_length=180)
    description: str = Field(min_length=3,max_length=240)
    principal_amount: Decimal = Field(gt=0)
    annual_interest_rate: Decimal = Field(default=Decimal("0"),ge=0,le=100)
    start_date: date
    installments_count: int = Field(ge=1,le=360)
    has_grace_period: bool = False
    grace_period_months: int = Field(default=0,ge=0,le=120)
    cash_location: Literal["CASH","BANK"] = "BANK"

    @model_validator(mode="after")
    def validate_grace_period(self):
        if self.has_grace_period and self.grace_period_months < 1:
            raise ValueError("Indica cuántos meses dura el período de gracia")
        if not self.has_grace_period and self.grace_period_months != 0:
            raise ValueError("Los meses de gracia deben ser cero cuando no hay período de gracia")
        return self


class SimpleLoanPaymentInput(BaseModel):
    idempotency_key: UUID = Field(default_factory=uuid4)
    principal_amount: Decimal = Field(default=Decimal("0"), ge=0, description="Abono a capital")
    installment_number: int | None = Field(default=None, ge=1, le=360)
    interest_amount: Decimal = Field(default=Decimal("0"), ge=0, description="Intereses corrientes pagados")
    grace_interest_amount: Decimal = Field(default=Decimal("0"), ge=0, description="Intereses diferidos de gracia pagados")
    payment_date: date
    cash_location: Literal["CASH","BANK"]
    description: str | None = Field(default=None,max_length=240)

    @model_validator(mode="after")
    def validate_payment_split(self):
        if self.principal_amount + self.interest_amount + self.grace_interest_amount <= 0:
            raise ValueError("El pago debe incluir capital, intereses corrientes o intereses diferidos")
        return self


@app.post("/api/v1/finance/cash-transfers",tags=["simple-finance"],status_code=201)
def create_simple_cash_transfer(
    request: SimpleCashTransferRequest,
    identity: dict[str,str] = Depends(current_identity),
) -> dict[str,Any]:
    require_write_role(identity)
    if request.source == request.destination:
        raise HTTPException(status_code=422,detail="La cuenta de origen y destino deben ser diferentes")
    amount=quantized_money(request.amount)
    source_key,destination_key=cash_transfer_idempotency_keys(request.idempotency_key)
    source_description=f"Traslado a {request.destination}: {request.description}"
    destination_description=f"Traslado desde {request.source}: {request.description}"
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)",(identity["user_id"],str(request.idempotency_key)))
                cursor.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                    (f"{identity['business_id']}:{request.idempotency_key}",),
                )
                cursor.execute(
                    """SELECT id,idempotency_key,movement_type,cash_location,amount,movement_date,description
                       FROM simple_cash_movements
                       WHERE business_id=%s AND idempotency_key IN (%s,%s)""",
                    (identity["business_id"],source_key,destination_key),
                )
                existing=cursor.fetchall()
                if existing:
                    by_key={str(row["idempotency_key"]):row for row in existing}
                    source_existing=by_key.get(str(source_key))
                    destination_existing=by_key.get(str(destination_key))
                    if (
                        len(existing)!=2
                        or not source_existing
                        or not destination_existing
                        or source_existing["movement_type"]!="EXPENSE"
                        or source_existing["cash_location"]!=request.source
                        or source_existing["amount"]!=amount
                        or source_existing["movement_date"]!=request.movement_date
                        or source_existing["description"]!=source_description
                        or destination_existing["movement_type"]!="INCOME"
                        or destination_existing["cash_location"]!=request.destination
                        or destination_existing["amount"]!=amount
                        or destination_existing["movement_date"]!=request.movement_date
                        or destination_existing["description"]!=destination_description
                    ):
                        raise HTTPException(status_code=409,detail="La clave de idempotencia ya fue utilizada para otro traslado")
                    return {
                        "transfer":{"amount":str(amount),"source":request.source,"destination":request.destination,"movement_date":request.movement_date},
                        "movements":[source_existing,destination_existing],
                        "replayed":True,
                    }
                cursor.execute(
                    """INSERT INTO simple_cash_accounts(business_id,account_type,name)
                       VALUES (%s,'CASH','Caja principal'),(%s,'BANK','Cuenta bancaria principal')
                       ON CONFLICT (business_id,account_type) DO NOTHING""",
                    (identity["business_id"],identity["business_id"]),
                )
                cursor.execute(
                    """SELECT account_type,opening_balance,opening_date,opening_balance_configured
                       FROM simple_cash_accounts
                       WHERE business_id=%s AND account_type IN (%s,%s) AND is_active=TRUE
                       ORDER BY account_type
                       FOR UPDATE""",
                    (identity["business_id"],request.source,request.destination),
                )
                accounts={row["account_type"]:row for row in cursor.fetchall()}
                source=accounts.get(request.source)
                destination=accounts.get(request.destination)
                if not source or not destination:
                    raise HTTPException(status_code=404,detail="No se encontraron las cuentas de origen y destino")
                for account in (source,destination):
                    if account["opening_balance_configured"] and request.movement_date < account["opening_date"]:
                        raise HTTPException(status_code=422,detail="La fecha del traslado no puede ser anterior al saldo inicial de ninguna de las cuentas")
                cursor.execute(
                    """SELECT ( %s::numeric + COALESCE(SUM(CASE WHEN movement_type='INCOME' THEN amount
                                                               WHEN movement_type='EXPENSE' THEN -amount ELSE 0 END),0))::numeric(18,2) AS balance
                       FROM simple_cash_movements
                       WHERE business_id=%s AND cash_location=%s AND movement_date<=%s::date
                         AND (%s::boolean=FALSE OR movement_date>=%s::date)""",
                    (source["opening_balance"],identity["business_id"],request.source,request.movement_date,
                     source["opening_balance_configured"],source["opening_date"]),
                )
                source_balance=cursor.fetchone()["balance"]
                if amount > source_balance:
                    raise HTTPException(status_code=422,detail="El traslado supera el saldo disponible en la cuenta de origen")
                cursor.execute(
                    """INSERT INTO simple_cash_movements(
                         business_id,transaction_id,movement_type,cash_location,amount,movement_date,description,idempotency_key)
                       VALUES (%s,NULL,'EXPENSE',%s,%s,%s,%s,%s),(%s,NULL,'INCOME',%s,%s,%s,%s,%s)
                       RETURNING id,idempotency_key,movement_type,cash_location,amount,movement_date,description""",
                    (identity["business_id"],request.source,amount,request.movement_date,source_description,source_key,
                     identity["business_id"],request.destination,amount,request.movement_date,destination_description,destination_key),
                )
                movements=cursor.fetchall()
    except HTTPException:
        raise
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="No fue posible registrar el traslado") from exc
    return {
        "transfer":{"amount":str(amount),"source":request.source,"destination":request.destination,"movement_date":request.movement_date},
        "movements":movements,
        "replayed":False,
    }


@app.get("/api/v1/finance/cash-accounts", tags=["simple-finance"])
def get_simple_cash_accounts(identity: dict[str,str] = Depends(current_identity)) -> dict[str,Any]:
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """SELECT id,account_type,name,opening_balance,opening_date,opening_balance_configured
                       FROM simple_cash_accounts WHERE business_id=%s AND is_active=TRUE ORDER BY account_type""",
                    (identity["business_id"],),
                )
                rows=cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="No fue posible cargar las cuentas de dinero") from exc
    return {"accounts":rows}

def validate_opening_balance_update(
    current: dict[str, Any] | None,
    first_movement_date: date | None,
    requested_balance: Decimal,
    requested_date: date,
) -> None:
    if first_movement_date is not None and requested_date > first_movement_date:
        raise HTTPException(
            status_code=409,
            detail="La fecha inicial debe ser igual o anterior al primer movimiento registrado.",
        )
    if (
        current
        and current.get("opening_balance_configured", False)
        and first_movement_date is not None
        and current["opening_balance"] != requested_balance
    ):
        raise HTTPException(
            status_code=409,
            detail="No puedes modificar un saldo inicial ya aplicado a movimientos existentes.",
        )


@app.put("/api/v1/finance/cash-accounts/{account_type}", tags=["simple-finance"])
def update_simple_cash_account(
    account_type: Literal["CASH","BANK"],
    request: SimpleCashAccountRequest,
    identity: dict[str,str] = Depends(current_identity),
) -> dict[str,Any]:
    require_write_role(identity)
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)",(identity["user_id"],str(uuid4())))
                cursor.execute(
                    """SELECT opening_balance,opening_date,opening_balance_configured
                       FROM simple_cash_accounts
                       WHERE business_id=%s AND account_type=%s FOR UPDATE""",
                    (identity["business_id"],account_type),
                )
                current=cursor.fetchone()
                cursor.execute(
                    """SELECT account_type,opening_balance,opening_date,opening_balance_configured
                       FROM simple_cash_accounts
                       WHERE business_id=%s AND is_active=TRUE
                       FOR UPDATE""",
                    (identity["business_id"],),
                )
                accounts = {row["account_type"]: row for row in cursor.fetchall()}
                for location, account in accounts.items():
                    cursor.execute(
                        """SELECT MIN(m.movement_date) AS first_movement_date
                           FROM simple_cash_movements m
                           WHERE m.business_id=%s AND m.cash_location=%s
                             AND m.reversal_of_movement_id IS NULL
                             AND NOT EXISTS (
                               SELECT 1 FROM simple_cash_movements rev
                               WHERE rev.business_id=m.business_id
                                 AND rev.reversal_of_movement_id=m.id
                             )""",
                        (identity["business_id"], location),
                    )
                    first_movement_date = cursor.fetchone()["first_movement_date"]
                    if first_movement_date is not None and request.opening_date > first_movement_date:
                        raise HTTPException(
                            status_code=409,
                            detail=(
                                "La fecha inicial compartida no puede ser posterior al primer "
                                f"movimiento de {('caja' if location == 'CASH' else 'banco')} "
                                f"({first_movement_date.isoformat()})."
                            ),
                        )
                    if location == account_type:
                        validate_opening_balance_update(
                            current,
                            first_movement_date,
                            quantized_money(request.opening_balance),
                            request.opening_date,
                        )
                cursor.execute(
                    """UPDATE simple_cash_accounts
                       SET opening_date=%s
                       WHERE business_id=%s AND is_active=TRUE""",
                    (request.opening_date, identity["business_id"]),
                )
                cursor.execute(
                    """INSERT INTO simple_cash_accounts(
                           business_id,account_type,name,opening_balance,opening_date,opening_balance_configured
                       )
                       VALUES (%s,%s,%s,%s,%s,TRUE)
                       ON CONFLICT (business_id,account_type) DO UPDATE
                       SET name=EXCLUDED.name,opening_balance=EXCLUDED.opening_balance,
                           opening_date=EXCLUDED.opening_date,opening_balance_configured=TRUE
                       RETURNING id,account_type,name,opening_balance,opening_date,opening_balance_configured""",
                    (identity["business_id"],account_type,request.name.strip(),quantized_money(request.opening_balance),request.opening_date),
                )
                row=cursor.fetchone()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="No fue posible guardar el saldo inicial") from exc
    return {"account":row}


@app.get("/api/v1/finance/budgets", tags=["simple-finance"])
def list_simple_budgets(identity: dict[str,str] = Depends(current_identity)) -> dict[str,Any]:
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """SELECT b.id,b.name,b.year,
                         COALESCE(jsonb_agg(jsonb_build_object('id',l.id,'category_id',l.category_id,
                           'category_name',c.name,'month',l.month,'amount',l.amount,'cycle_external_id',l.cycle_external_id))
                           FILTER (WHERE l.id IS NOT NULL),'[]'::jsonb) AS lines
                       FROM simple_budgets b LEFT JOIN simple_budget_lines l ON l.budget_id=b.id
                       LEFT JOIN financial_categories c ON c.id=l.category_id
                       WHERE b.business_id=%s GROUP BY b.id ORDER BY b.year DESC,b.name""",
                    (identity["business_id"],),
                )
                rows=cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="No fue posible consultar los presupuestos") from exc
    return {"budgets":rows}


@app.post("/api/v1/finance/budgets", tags=["simple-finance"],status_code=201)
def create_simple_budget(request: SimpleBudgetInput,identity: dict[str,str] = Depends(current_identity)) -> dict[str,Any]:
    require_write_role(identity)
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """INSERT INTO simple_budgets(business_id,name,year) VALUES (%s,%s,%s)
                       ON CONFLICT (business_id,name,year) DO NOTHING RETURNING id,name,year""",
                    (identity["business_id"],request.name.strip(),request.year),
                )
                budget=cursor.fetchone()
                if not budget:
                    cursor.execute(
                        "SELECT id,name,year FROM simple_budgets WHERE business_id=%s AND name=%s AND year=%s",
                        (identity["business_id"],request.name.strip(),request.year),
                    )
                    budget=cursor.fetchone()
                for line in request.lines:
                    cursor.execute(
                        """SELECT id FROM financial_categories WHERE id=%s AND business_id=%s AND category_type='EXPENSE' AND is_active=TRUE""",
                        (line.category_id,identity["business_id"]),
                    )
                    if not cursor.fetchone():
                        raise HTTPException(status_code=422,detail="El presupuesto solo puede usar categorías de gastos de esta empresa")
                    cursor.execute(
                        """SELECT id FROM simple_budget_lines WHERE budget_id=%s AND category_id=%s
                           AND month=%s AND cycle_external_id IS NOT DISTINCT FROM %s""",
                        (budget["id"],line.category_id,line.month,line.cycle_external_id),
                    )
                    if cursor.fetchone():
                        raise HTTPException(status_code=409,detail="Ya existe un valor presupuestado para ese concepto, mes y ciclo")
                    cursor.execute(
                        """INSERT INTO simple_budget_lines(budget_id,category_id,month,amount,cycle_external_id)
                           VALUES (%s,%s,%s,%s,%s)""",
                        (budget["id"],line.category_id,line.month,quantized_money(line.amount),line.cycle_external_id),
                    )
    except HTTPException:
        raise
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="No fue posible guardar el presupuesto") from exc
    return {"budget":budget}


def loan_monthly_rate(annual_rate: Decimal) -> Decimal:
    if annual_rate == 0:
        return Decimal("0")
    return (Decimal("1") + annual_rate / Decimal("100")) ** (Decimal("1") / Decimal("12")) - Decimal("1")


def validate_simple_loan_payment_date(
    payment_date: date,
    today: date | None = None,
) -> None:
    """A loan payment cannot be recorded before the cash actually leaves."""
    effective_today = today or datetime.now(ZoneInfo("America/Bogota")).date()
    if payment_date > effective_today:
        raise HTTPException(status_code=422, detail="La fecha del pago no puede ser futura")


def validate_simple_loan_reversal_date(
    reversal_date: date,
    payment_date: date,
    today: date | None = None,
) -> None:
    """A reversal must not predate its payment or alter today's balance in advance."""
    if reversal_date < payment_date:
        raise HTTPException(status_code=422, detail="La fecha de reversión no puede ser anterior al pago")
    effective_today = today or datetime.now(ZoneInfo("America/Bogota")).date()
    if reversal_date > effective_today:
        raise HTTPException(status_code=422, detail="La fecha de reversión no puede ser futura")


def build_loan_schedule(
    loan: dict[str, Any],
    paid_installments: set[int] | None = None,
) -> list[dict[str, Any]]:
    """Build unpaid quotas using the remaining capital and original due dates."""
    paid_installments = paid_installments or set()
    monthly_rate = loan_monthly_rate(Decimal(str(loan["annual_interest_rate"])))
    principal_balance = Decimal(str(loan["outstanding_balance"])).quantize(Decimal("0.01"))
    installments_count = int(loan["installments_count"])
    grace_months = int(loan["grace_period_months"])
    start = loan["start_date"]
    grace_interest_due = Decimal(str(loan.get("grace_interest_pending", "0"))).quantize(Decimal("0.01"))
    remaining_numbers = [
        number for number in range(1, installments_count + 1)
        if number not in paid_installments
    ]
    remaining_count = len(remaining_numbers)
    if remaining_count == 0:
        return []
    if principal_balance <= 0:
        if grace_interest_due <= 0:
            return []
        installment_number = remaining_numbers[0]
        due = add_calendar_months(start, grace_months + installment_number)
        amount = grace_interest_due.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return [{
            "installment_number": installment_number,
            "due_date": due.isoformat(),
            "opening_balance": "0.00",
            "principal_amount": "0.00",
            "interest_amount": "0.00",
            "grace_interest_amount": str(amount),
            "installment_amount": str(amount),
            "closing_balance": "0.00",
        }]
    if monthly_rate:
        factor = (Decimal("1") + monthly_rate) ** remaining_count
        installment = principal_balance * monthly_rate * factor / (factor - Decimal("1"))
    else:
        installment = principal_balance / remaining_count
    installment = installment.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    scheduled = []
    for index, installment_number in enumerate(remaining_numbers):
        # The installment count and grace period define the contractual monthly dates.
        # Do not trust legacy maturity_date values: older records may be one month late.
        due = add_calendar_months(start, grace_months + installment_number)
        interest = (principal_balance * monthly_rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        capital = (installment - interest).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if index == remaining_count - 1 or capital > principal_balance:
            capital = principal_balance
        closing = max(Decimal("0"), principal_balance - capital).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        deferred_due = grace_interest_due if index == 0 else Decimal("0.00")
        amount = (capital + interest + deferred_due).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        scheduled.append({
            "installment_number": installment_number,
            "due_date": due.isoformat(),
            "opening_balance": str(principal_balance),
            "principal_amount": str(capital),
            "interest_amount": str(interest),
            "grace_interest_amount": str(deferred_due),
            "installment_amount": str(amount),
            "closing_balance": str(closing),
        })
        principal_balance = closing
    return scheduled


def _loan_principal_due_within_twelve_months(
    loan_rows: list[dict[str, Any]],
    as_of: date,
) -> Decimal:
    """Sum scheduled principal due within twelve months using each row's as-of balance."""
    cutoff = add_calendar_months(as_of, 12)
    due_total = Decimal("0.00")
    for loan in loan_rows:
        if _statement_money(loan.get("outstanding_balance")) <= 0:
            continue
        schedule = build_loan_schedule(
            loan, {int(number) for number in (loan.get("paid_installments") or [])}
        )
        due_total += sum(
            (
                _statement_money(item["principal_amount"])
                for item in schedule
                if date.fromisoformat(item["due_date"]) <= cutoff
            ),
            Decimal("0.00"),
        )
    return due_total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def sync_simple_loan_interest_accruals(
    cursor: Any,
    business_id: UUID,
    loan: dict[str, Any],
    schedule: list[dict[str, Any]],
) -> None:
    """Keep one accrued interest payable per unpaid installment; never touch paid history."""
    cursor.execute(
        """SELECT id FROM financial_categories
           WHERE business_id=%s AND name='Intereses y financiación'
             AND category_type='EXPENSE' AND is_active=TRUE LIMIT 1""",
        (business_id,),
    )
    category = cursor.fetchone()
    if not category:
        cursor.execute(
            """INSERT INTO financial_categories(business_id,name,category_type,is_default)
               VALUES (%s,'Intereses y financiación','EXPENSE',TRUE) RETURNING id""",
            (business_id,),
        )
        category = cursor.fetchone()

    scheduled_numbers: set[int] = set()
    for item in schedule:
        number = int(item["installment_number"])
        interest = quantized_money(
            Decimal(str(item["interest_amount"])) + Decimal(str(item["grace_interest_amount"]))
        )
        if interest <= 0:
            continue
        scheduled_numbers.add(number)
        due_date = date.fromisoformat(item["due_date"])
        cursor.execute(
            """INSERT INTO financial_transactions(
                 business_id,category_id,transaction_type,description,amount,transaction_date,due_date,
                 third_party_name,status,paid_amount,simple_loan_id,simple_loan_installment_number
               )
               VALUES (%s,%s,'EXPENSE',%s,%s,%s,%s,%s,'PENDING',0,%s,%s)
               ON CONFLICT (simple_loan_id,simple_loan_installment_number)
                 WHERE simple_loan_id IS NOT NULL
               DO UPDATE SET category_id=EXCLUDED.category_id,description=EXCLUDED.description,
                 amount=EXCLUDED.amount,transaction_date=EXCLUDED.transaction_date,due_date=EXCLUDED.due_date,
                 third_party_name=EXCLUDED.third_party_name,status='PENDING',paid_amount=0,
                 cancelled_at=NULL,cancelled_by=NULL,updated_at=now()
               WHERE financial_transactions.status IN ('PENDING','CANCELLED')
               """,
            (business_id,category["id"],"Intereses del préstamo: "+loan["description"],interest,
             due_date,due_date,loan.get("lender_name"),loan["id"],number),
        )

    cursor.execute(
        """UPDATE financial_transactions
           SET status='CANCELLED',paid_amount=0,cancelled_at=now(),updated_at=now()
           WHERE business_id=%s AND simple_loan_id=%s
             AND status='PENDING'
             AND NOT (simple_loan_installment_number = ANY(%s))""",
        (business_id,loan["id"],list(scheduled_numbers)),
    )


@app.get("/api/v1/finance/loans", tags=["simple-finance"])
def list_simple_loans(identity: dict[str,str] = Depends(current_identity)) -> dict[str,Any]:
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """SELECT id,lender_name,description,principal_amount,annual_interest_rate,start_date,
                              installments_count,has_grace_period,grace_period_months,first_payment_date,maturity_date,
                              grace_interest_pending,outstanding_balance,status
                       FROM simple_loans WHERE business_id=%s ORDER BY start_date DESC""",
                    (identity["business_id"],),
                )
                rows=cursor.fetchall()
                cursor.execute(
                    """SELECT p.loan_id,p.installment_number
                       FROM simple_loan_payments p JOIN simple_loans l ON l.id=p.loan_id
                       WHERE l.business_id=%s AND p.installment_number IS NOT NULL
                         AND p.reversed_at IS NULL""",
                    (identity["business_id"],),
                )
                paid_rows=cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="No fue posible consultar los préstamos") from exc
    paid_by_loan:dict[UUID,set[int]]={}
    for payment in paid_rows:
        paid_by_loan.setdefault(payment["loan_id"],set()).add(int(payment["installment_number"]))
    today=datetime.now(ZoneInfo("America/Bogota")).date().isoformat()
    for row in rows:
        row["maturity_date"] = add_calendar_months(
            row["start_date"], int(row["grace_period_months"]) + int(row["installments_count"])
        )
        row["monthly_interest_rate"] = str(loan_monthly_rate(Decimal(str(row["annual_interest_rate"]))))
        open_schedule=build_loan_schedule(row,paid_by_loan.get(row["id"],set()))
        due_dates=[item["due_date"] for item in open_schedule]
        overdue=[item for item in open_schedule if item["due_date"]<today]
        row["next_due_date"]=min(due_dates) if due_dates else None
        row["overdue_installments_count"]=len(overdue)
        row["overdue_amount"]=str(sum((Decimal(item["installment_amount"]) for item in overdue),Decimal("0.00")).quantize(Decimal("0.01")))
        row["display_status"]="OVERDUE" if overdue and row["status"]!="PAID" else row["status"]
    return {"loans":rows}


@app.post("/api/v1/finance/loans",tags=["simple-finance"],status_code=201)
def create_simple_loan(request: SimpleLoanInput,identity: dict[str,str] = Depends(current_identity)) -> dict[str,Any]:
    require_write_role(identity)
    monthly_rate=loan_monthly_rate(request.annual_interest_rate)
    first_payment_date=add_calendar_months(request.start_date,request.grace_period_months+1)
    grace_interest=(request.principal_amount*monthly_rate*request.grace_period_months).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)
    preview_schedule=build_loan_schedule({
        "principal_amount":quantized_money(request.principal_amount),
        "outstanding_balance":quantized_money(request.principal_amount),
        "annual_interest_rate":request.annual_interest_rate,
        "installments_count":request.installments_count,
        "grace_period_months":request.grace_period_months,
        "grace_interest_pending":grace_interest,
        "start_date":request.start_date,
    })
    estimated_total=sum((Decimal(item["installment_amount"]) for item in preview_schedule),Decimal("0")).quantize(Decimal("0.01"))
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)",(identity["user_id"],str(uuid4())))
                cursor.execute(
                    """INSERT INTO simple_loans(business_id,lender_name,description,principal_amount,annual_interest_rate,
                           start_date,maturity_date,installments_count,has_grace_period,grace_period_months,first_payment_date,
                           grace_interest_pending,outstanding_balance)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                       RETURNING id,lender_name,description,principal_amount,annual_interest_rate,start_date,maturity_date,
                           installments_count,has_grace_period,grace_period_months,first_payment_date,
                           grace_interest_pending,outstanding_balance,status""",
                    (identity["business_id"],request.lender_name.strip(),request.description.strip(),
                     quantized_money(request.principal_amount),request.annual_interest_rate,request.start_date,
                     add_calendar_months(request.start_date,request.grace_period_months+request.installments_count),
                     request.installments_count,request.has_grace_period,request.grace_period_months,
                     first_payment_date,grace_interest,quantized_money(request.principal_amount)),
                )
                row=cursor.fetchone()
                initial_schedule=build_loan_schedule(row)
                sync_simple_loan_interest_accruals(cursor,identity["business_id"],row,initial_schedule)
                cursor.execute(
                    """INSERT INTO simple_cash_movements(
                         business_id,loan_id,movement_type,cash_location,amount,movement_date,description)
                       VALUES (%s,%s,'INCOME',%s,%s,%s,%s)""",
                    (identity["business_id"],row["id"],request.cash_location,quantized_money(request.principal_amount),
                     request.start_date,"Desembolso de préstamo: "+request.description.strip()),
                )
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="No fue posible guardar el préstamo") from exc
    row["monthly_interest_rate"]=str(monthly_rate)
    row["estimated_grace_interest"]=str(grace_interest)
    row["estimated_total_to_pay"]=str(estimated_total)
    return {"loan":row}


class SimpleLoanPaymentReversalRequest(BaseModel):
    idempotency_key: UUID
    reversal_date: date
    reason: str = Field(min_length=5, max_length=240)


@app.post("/api/v1/finance/loans/{loan_id}/payments/{payment_id}/reverse", tags=["simple-finance"], status_code=201)
def reverse_simple_loan_payment(
    loan_id: UUID,
    payment_id: UUID,
    request: SimpleLoanPaymentReversalRequest,
    identity: dict[str, str] = Depends(current_identity),
) -> dict[str, Any]:
    """Reverse only the latest installment, preserving the original payment and audit trail."""
    require_write_role(identity)
    request_id = str(request.idempotency_key)
    reason = request.reason.strip()
    if len(reason) < 5:
        raise HTTPException(status_code=422, detail="La razón debe tener al menos 5 caracteres")
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)",
                    (identity["user_id"], request_id),
                )
                cursor.execute(
                    "SELECT pg_advisory_xact_lock(hashtext(%s))",
                    (f"{identity['business_id']}:{request.idempotency_key}",),
                )
                cursor.execute(
                    """SELECT id,outstanding_balance,grace_interest_pending,status
                       FROM simple_loans WHERE id=%s AND business_id=%s FOR UPDATE""",
                    (loan_id, identity["business_id"]),
                )
                loan = cursor.fetchone()
                if not loan:
                    raise HTTPException(status_code=404, detail="Préstamo no encontrado")
                cursor.execute(
                    """SELECT id,reversal_cash_movement_id,reversal_reason,reversed_at
                       FROM simple_loan_payments
                       WHERE id=%s AND loan_id=%s FOR UPDATE""",
                    (payment_id, loan_id),
                )
                prior = cursor.fetchone()
                if prior and prior["reversal_cash_movement_id"]:
                    cursor.execute(
                        """SELECT id,movement_type,cash_location,amount,movement_date,description
                           FROM simple_cash_movements WHERE id=%s AND business_id=%s""",
                        (prior["reversal_cash_movement_id"], identity["business_id"]),
                    )
                    reversal = cursor.fetchone()
                    return {"reversal": reversal, "reversed_at": prior["reversed_at"], "replayed": True}
                cursor.execute(
                    """SELECT id,amount,principal_amount,interest_amount,grace_interest_amount,
                              installment_number,payment_date,created_at,cash_location,financial_transaction_id,
                              reversed_at,reversal_cash_movement_id
                       FROM simple_loan_payments WHERE id=%s AND loan_id=%s FOR UPDATE""",
                    (payment_id, loan_id),
                )
                payment = cursor.fetchone()
                if not payment:
                    raise HTTPException(status_code=404, detail="Cuota no encontrada")
                if payment["reversed_at"] is not None:
                    raise HTTPException(status_code=409, detail="La cuota ya fue revertida")
                validate_simple_loan_reversal_date(request.reversal_date, payment["payment_date"])
                cursor.execute(
                    """SELECT EXISTS(
                         SELECT 1 FROM simple_loan_payments
                         WHERE loan_id=%s AND id<>%s AND reversed_at IS NULL
                           AND (payment_date>%s OR (payment_date=%s AND created_at>%s))
                       ) AS has_later_payment""",
                    (loan_id, payment_id, payment["payment_date"], payment["payment_date"], payment["created_at"]),
                )
                if cursor.fetchone()["has_later_payment"]:
                    raise HTTPException(status_code=409, detail="Solo se puede revertir el último pago vigente")
                cursor.execute(
                    """SELECT id,amount,movement_type,cash_location,movement_date
                       FROM simple_cash_movements
                       WHERE business_id=%s AND loan_payment_id=%s
                       FOR UPDATE""",
                    (identity["business_id"], payment_id),
                )
                original_movement = cursor.fetchone()
                if not original_movement or original_movement["movement_type"] != "EXPENSE":
                    raise HTTPException(status_code=409, detail="No se encontró el movimiento de caja original de esta cuota")
                if original_movement["amount"] != payment["amount"]:
                    raise HTTPException(status_code=409, detail="El movimiento de caja no coincide con el importe de la cuota")
                if (original_movement["cash_location"] != payment["cash_location"]
                    or original_movement["movement_date"] != payment["payment_date"]):
                    raise HTTPException(status_code=409, detail="El movimiento de caja no coincide con la cuenta o fecha del pago")
                cursor.execute(
                    """SELECT id FROM simple_cash_movements
                       WHERE business_id=%s AND reversal_of_movement_id=%s""",
                    (identity["business_id"], original_movement["id"]),
                )
                if cursor.fetchone():
                    raise HTTPException(status_code=409, detail="El movimiento de caja ya tiene una reversión")
                interest_total = quantized_money(payment["interest_amount"] + payment["grace_interest_amount"])
                if payment["financial_transaction_id"]:
                    cursor.execute(
                        """SELECT id,status,amount,paid_amount,simple_loan_id,simple_loan_installment_number
                           FROM financial_transactions
                           WHERE id=%s AND business_id=%s FOR UPDATE""",
                        (payment["financial_transaction_id"], identity["business_id"]),
                    )
                    interest_transaction = cursor.fetchone()
                    if (not interest_transaction or interest_transaction["status"] != "PAID"
                        or interest_transaction["amount"] != interest_total
                        or interest_transaction["paid_amount"] != interest_total):
                        raise HTTPException(status_code=409, detail="La transacción de intereses cambió y no admite una reversión automática")
                    if payment["installment_number"] is not None:
                        if (
                            interest_transaction["simple_loan_id"] not in (None, loan_id)
                            or interest_transaction["simple_loan_installment_number"] not in (
                                None, payment["installment_number"]
                            )
                        ):
                            raise HTTPException(
                                status_code=409,
                                detail="La obligación de intereses está vinculada a otra cuota",
                            )
                        cursor.execute(
                            """SELECT id FROM financial_transactions
                               WHERE business_id=%s AND simple_loan_id=%s
                                 AND simple_loan_installment_number=%s AND id<>%s
                               FOR UPDATE""",
                            (
                                identity["business_id"], loan_id,
                                payment["installment_number"], payment["financial_transaction_id"],
                            ),
                        )
                        if cursor.fetchone():
                            raise HTTPException(
                                status_code=409,
                                detail="Ya existe otra obligación de intereses para esta cuota",
                            )
                    cursor.execute(
                        """UPDATE financial_transactions
                           SET status='PENDING',paid_amount=0,cancelled_at=NULL,
                               cancelled_by=NULL,
                               simple_loan_id=COALESCE(simple_loan_id,%s),
                               simple_loan_installment_number=COALESCE(simple_loan_installment_number,%s),
                               updated_at=now()
                           WHERE id=%s AND business_id=%s""",
                        (
                            loan_id if payment["installment_number"] is not None else None,
                            payment["installment_number"],
                            payment["financial_transaction_id"], identity["business_id"],
                        ),
                    )
                elif interest_total > 0:
                    raise HTTPException(status_code=409, detail="La cuota tiene intereses sin una transacción financiera vinculada")
                cursor.execute(
                    """INSERT INTO simple_cash_movements(
                         business_id,movement_type,cash_location,amount,movement_date,
                         description,reversal_of_movement_id,idempotency_key)
                       VALUES (%s,'EXPENSE',%s,-%s,%s,%s,%s,%s)
                       RETURNING id,movement_type,cash_location,amount,movement_date,description,reversal_of_movement_id""",
                    (identity["business_id"], payment["cash_location"], payment["amount"],
                     request.reversal_date, "Reversión de cuota: " + reason, original_movement["id"], request.idempotency_key),
                )
                reversal = cursor.fetchone()
                new_balance = quantized_money(loan["outstanding_balance"] + payment["principal_amount"])
                new_grace_interest = quantized_money(loan["grace_interest_pending"] + payment["grace_interest_amount"])
                cursor.execute(
                    """UPDATE simple_loans SET outstanding_balance=%s,grace_interest_pending=%s,status='ACTIVE'
                       WHERE id=%s AND business_id=%s""",
                    (new_balance, new_grace_interest, loan_id, identity["business_id"]),
                )
                cursor.execute(
                    """UPDATE simple_loan_payments
                       SET reversed_at=now(),reversed_by=%s,reversal_reason=%s,reversal_cash_movement_id=%s
                       WHERE id=%s AND loan_id=%s""",
                    (identity["user_id"], reason, reversal["id"], payment_id, loan_id),
                )
                cursor.execute(
                    """SELECT id,lender_name,description,annual_interest_rate,start_date,installments_count,
                              grace_period_months,grace_interest_pending,outstanding_balance
                       FROM simple_loans WHERE id=%s AND business_id=%s""",
                    (loan_id,identity["business_id"]),
                )
                restored_loan=cursor.fetchone()
                cursor.execute(
                    """SELECT installment_number FROM simple_loan_payments
                       WHERE loan_id=%s AND installment_number IS NOT NULL AND reversed_at IS NULL""",
                    (loan_id,),
                )
                restored_paid={int(row["installment_number"]) for row in cursor.fetchall()}
                sync_simple_loan_interest_accruals(
                    cursor,identity["business_id"],restored_loan,
                    build_loan_schedule(restored_loan,restored_paid),
                )
    except HTTPException:
        raise
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="No fue posible revertir la cuota") from exc
    return {
        "reversal": reversal,
        "outstanding_balance": str(new_balance),
        "grace_interest_pending": str(new_grace_interest),
        "status": "ACTIVE",
        "replayed": False,
    }


@app.get("/api/v1/finance/loans/{loan_id}",tags=["simple-finance"])
def get_simple_loan_detail(loan_id: UUID,identity: dict[str,str] = Depends(current_identity)) -> dict[str,Any]:
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """SELECT id,lender_name,description,principal_amount,annual_interest_rate,start_date,maturity_date,
                              installments_count,has_grace_period,grace_period_months,first_payment_date,
                              grace_interest_pending,outstanding_balance,status
                       FROM simple_loans WHERE id=%s AND business_id=%s""",
                    (loan_id,identity["business_id"]),
                )
                loan=cursor.fetchone()
                if not loan:
                    raise HTTPException(status_code=404,detail="Préstamo no encontrado")
                cursor.execute(
                    """SELECT id,amount,principal_amount,interest_amount,grace_interest_amount,installment_number,payment_date,cash_location,description,
                              reversed_at,reversed_by,reversal_reason,reversal_cash_movement_id
                       FROM simple_loan_payments WHERE loan_id=%s ORDER BY payment_date DESC,created_at DESC""",
                    (loan_id,),
                )
                payments=cursor.fetchall()
    except HTTPException:
        raise
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="No fue posible consultar el detalle del préstamo") from exc

    loan["maturity_date"] = add_calendar_months(
        loan["start_date"], int(loan["grace_period_months"]) + int(loan["installments_count"])
    )
    unpaid_grace_interest = Decimal(str(loan["grace_interest_pending"]))
    paid_installments={int(payment["installment_number"]) for payment in payments
                       if payment["installment_number"] is not None and payment["reversed_at"] is None}
    schedule=build_loan_schedule(loan,paid_installments)
    today=datetime.now(ZoneInfo("America/Bogota")).date().isoformat()
    overdue=[item for item in schedule if item["due_date"]<today]
    due_dates=[item["due_date"] for item in schedule]
    loan["next_due_date"]=min(due_dates) if due_dates else None
    loan["overdue_installments_count"]=len(overdue)
    loan["overdue_amount"]=str(sum((Decimal(item["installment_amount"]) for item in overdue),Decimal("0.00")).quantize(Decimal("0.01")))
    loan["display_status"]="OVERDUE" if overdue and loan["status"]!="PAID" else loan["status"]
    monthly_rate=loan_monthly_rate(Decimal(str(loan["annual_interest_rate"])))
    schedule_total=sum((Decimal(item["installment_amount"]) for item in schedule),Decimal("0"))
    total_to_pay=(schedule_total + (Decimal(str(loan["grace_interest_pending"])) if not schedule else Decimal("0"))).quantize(Decimal("0.01"))
    return {
        "loan":loan,"schedule":schedule,"payments":payments,
        "summary":{
            "principal_amount":str(loan["principal_amount"]),
            "grace_interest_pending":str(unpaid_grace_interest),
            "monthly_interest_rate":str(monthly_rate),
            "scheduled_total":str(schedule_total),
            "total_to_pay":str(total_to_pay),
        }
    }


@app.post("/api/v1/finance/loans/{loan_id}/payments",tags=["simple-finance"],status_code=201)
def pay_simple_loan(loan_id: UUID,request: SimpleLoanPaymentInput,identity: dict[str,str] = Depends(current_identity)) -> dict[str,Any]:
    require_write_role(identity)
    validate_simple_loan_payment_date(request.payment_date)
    principal_amount=quantized_money(request.principal_amount)
    interest_amount=quantized_money(request.interest_amount)
    grace_interest_amount=quantized_money(request.grace_interest_amount)
    total_amount=quantized_money(principal_amount + interest_amount + grace_interest_amount)
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('app.user_id',%s,true),set_config('app.request_id',%s,true)",(identity["user_id"],str(uuid4())))
                cursor.execute("SELECT id,lender_name,outstanding_balance,status,description,grace_interest_pending,installments_count,grace_period_months,start_date,annual_interest_rate FROM simple_loans WHERE id=%s AND business_id=%s FOR UPDATE",
                               (loan_id,identity["business_id"]))
                loan=cursor.fetchone()
                if not loan: raise HTTPException(status_code=404,detail="Préstamo no encontrado")
                cursor.execute(
                    "SELECT pg_advisory_xact_lock(hashtext(%s))",
                    (f"{loan_id}:{request.idempotency_key}",),
                )
                cursor.execute(
                    """SELECT id FROM simple_loan_payments
                       WHERE loan_id=%s AND idempotency_key=%s""",
                    (loan_id, request.idempotency_key),
                )
                if cursor.fetchone():
                    return {
                        "outstanding_balance": str(loan["outstanding_balance"]),
                        "grace_interest_pending": str(loan["grace_interest_pending"]),
                        "status": loan["status"],
                        "replayed": True,
                    }
                if (loan["status"]=="PAID" and principal_amount > 0) or principal_amount>loan["outstanding_balance"]:
                    raise HTTPException(status_code=422,detail="El abono supera el saldo pendiente o el préstamo ya está pagado")
                months_elapsed=max(0,(request.payment_date.year-loan["start_date"].year)*12+request.payment_date.month-loan["start_date"].month-(1 if request.payment_date.day<loan["start_date"].day else 0))
                if months_elapsed < loan["grace_period_months"] + 1:
                    raise HTTPException(status_code=422,detail="Durante el período de gracia no se aceptan pagos")
                if grace_interest_amount > loan["grace_interest_pending"]:
                    raise HTTPException(status_code=422,detail="El pago supera los intereses de gracia pendientes")
                if request.payment_date < add_calendar_months(loan["start_date"],loan["grace_period_months"]+1):
                    raise HTTPException(status_code=422,detail="La primera cuota vence después del período de gracia")
                cursor.execute(
                    """SELECT installment_number FROM simple_loan_payments
                       WHERE loan_id=%s AND installment_number IS NOT NULL AND reversed_at IS NULL""",
                    (loan_id,),
                )
                paid_installments={int(row["installment_number"]) for row in cursor.fetchall()}
                expected_schedule=build_loan_schedule({
                    "principal_amount":loan["outstanding_balance"],
                    "outstanding_balance":loan["outstanding_balance"],
                    "annual_interest_rate":loan["annual_interest_rate"],
                    "installments_count":loan["installments_count"],
                    "grace_period_months":loan["grace_period_months"],
                    "grace_interest_pending":loan["grace_interest_pending"],
                    "start_date":loan["start_date"],
                },paid_installments)
                if not expected_schedule:
                    raise HTTPException(status_code=422,detail="El préstamo no tiene cuotas pendientes")
                # Backfill the current unpaid schedule for loans created before accrual tracking.
                sync_simple_loan_interest_accruals(cursor,identity["business_id"],loan,expected_schedule)
                next_installment=min(expected_schedule,key=lambda row:row["due_date"])
                if request.installment_number is None:
                    if principal_amount <= 0 or interest_amount != 0 or grace_interest_amount != 0:
                        raise HTTPException(status_code=422,detail="Un abono extraordinario debe aplicarse únicamente a capital")
                    first_due_date=date.fromisoformat(expected_schedule[0]["due_date"])
                    if request.payment_date < first_due_date:
                        raise HTTPException(status_code=422,detail=f"El abono extraordinario solo se permite desde el primer vencimiento ({first_due_date.isoformat()}).")
                else:
                    if request.installment_number!=next_installment["installment_number"]:
                        raise HTTPException(status_code=422,detail="Debes registrar primero la cuota pendiente más antigua")
                    expected=next_installment
                    expected_due_date=date.fromisoformat(expected["due_date"])
                    if request.payment_date < expected_due_date:
                        raise HTTPException(
                            status_code=422,
                            detail=f"La cuota seleccionada vence el {expected_due_date.isoformat()}; no se puede registrar antes de esa fecha.",
                        )
                    if principal_amount != Decimal(expected["principal_amount"]) or interest_amount != Decimal(expected["interest_amount"]) or grace_interest_amount != Decimal(expected["grace_interest_amount"]):
                        raise HTTPException(status_code=422,detail="Los valores no coinciden con el cronograma de la cuota seleccionada")
                available=lock_and_get_cash_balance(cursor,identity["business_id"],request.cash_location,request.payment_date)
                if total_amount>available:
                    raise HTTPException(status_code=409,detail=f"Saldo insuficiente en {'Caja' if request.cash_location=='CASH' else 'Banco'}. Disponible: {available:,.2f} COP; cuota: {total_amount:,.2f} COP.")
                balance=quantized_money(loan["outstanding_balance"]-principal_amount)
                cursor.execute("UPDATE simple_loans SET outstanding_balance=%s,grace_interest_pending=%s,status=%s WHERE id=%s",
                               (balance,quantized_money(loan["grace_interest_pending"]-grace_interest_amount),"PAID" if balance==0 and loan["grace_interest_pending"]-grace_interest_amount==0 else "ACTIVE",loan_id))
                cursor.execute(
                    """INSERT INTO simple_loan_payments(
                         loan_id,idempotency_key,amount,principal_amount,interest_amount,grace_interest_amount,
                         installment_number,payment_date,cash_location,description)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                       RETURNING id""",
                    (loan_id,request.idempotency_key,total_amount,principal_amount,interest_amount,grace_interest_amount,
                     request.installment_number,request.payment_date,request.cash_location,
                     request.description or "Pago de préstamo"),
                )
                loan_payment_id=cursor.fetchone()["id"]
                interest_transaction_id = None
                interest_total = quantized_money(interest_amount + grace_interest_amount)
                if request.installment_number is not None and interest_total > 0:
                    cursor.execute(
                        """SELECT id,amount,status,paid_amount FROM financial_transactions
                           WHERE business_id=%s AND simple_loan_id=%s
                             AND simple_loan_installment_number=%s FOR UPDATE""",
                        (identity["business_id"],loan_id,request.installment_number),
                    )
                    accrual = cursor.fetchone()
                    if not accrual or accrual["amount"] != interest_total or accrual["status"] not in ("PENDING","PARTIAL"):
                        raise HTTPException(status_code=409,detail="La obligación de intereses de esta cuota no coincide con el cronograma")
                    cursor.execute(
                        """UPDATE financial_transactions
                           SET status='PAID',paid_amount=amount,updated_at=now()
                           WHERE id=%s""",
                        (accrual["id"],),
                    )
                    interest_transaction_id = accrual["id"]
                    cursor.execute(
                        "UPDATE simple_loan_payments SET financial_transaction_id=%s WHERE id=%s",
                        (interest_transaction_id,loan_payment_id),
                    )
                elif request.installment_number is None and interest_total > 0:
                    raise HTTPException(status_code=422,detail="Un abono extraordinario no puede pagar intereses")
                total_cash_outflow = total_amount
                cursor.execute(
                    """INSERT INTO simple_cash_movements(
                         business_id,loan_payment_id,movement_type,cash_location,amount,movement_date,description)
                       VALUES (%s,%s,'EXPENSE',%s,%s,%s,%s)""",
                    (identity["business_id"],loan_payment_id,request.cash_location,total_cash_outflow,
                     request.payment_date,request.description or "Pago de préstamo (capital e intereses)"),
                )
                cursor.execute(
                    """SELECT id,lender_name,description,annual_interest_rate,start_date,installments_count,
                              grace_period_months,grace_interest_pending,outstanding_balance
                       FROM simple_loans WHERE id=%s AND business_id=%s""",
                    (loan_id,identity["business_id"]),
                )
                updated_loan=cursor.fetchone()
                cursor.execute(
                    """SELECT installment_number FROM simple_loan_payments
                       WHERE loan_id=%s AND installment_number IS NOT NULL AND reversed_at IS NULL""",
                    (loan_id,),
                )
                updated_paid={int(row["installment_number"]) for row in cursor.fetchall()}
                updated_schedule=build_loan_schedule(updated_loan,updated_paid)
                sync_simple_loan_interest_accruals(cursor,identity["business_id"],updated_loan,updated_schedule)
    except HTTPException:
        raise
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="No fue posible registrar el pago del préstamo") from exc
    return {"outstanding_balance":str(balance),"grace_interest_pending":str(quantized_money(loan["grace_interest_pending"]-grace_interest_amount)),"status":"PAID" if balance==0 and loan["grace_interest_pending"]-grace_interest_amount==0 else "ACTIVE"}


@app.get("/api/v1/finance/budgets/{budget_id}/performance",tags=["simple-finance"])
def simple_budget_performance(budget_id: UUID,identity: dict[str,str] = Depends(current_identity)) -> dict[str,Any]:
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """SELECT b.name,b.year,c.name AS category_name,bl.month,bl.cycle_external_id,
                              bl.amount AS budget_amount,
                              (COALESCE(SUM(t.amount),0)+COALESCE(shared.allocated_amount,0))::numeric(18,2) AS actual_amount,
                              (bl.amount-(COALESCE(SUM(t.amount),0)+COALESCE(shared.allocated_amount,0)))::numeric(18,2) AS remaining_amount
                       FROM simple_budgets b JOIN simple_budget_lines bl ON bl.budget_id=b.id
                       JOIN financial_categories c ON c.id=bl.category_id
                       LEFT JOIN financial_transactions t ON t.business_id=b.business_id
                         AND t.category_id=bl.category_id AND t.transaction_type='EXPENSE'
                         AND (t.status<>'CANCELLED' OR t.cancelled_at::date >=
                           (date_trunc('month',t.transaction_date)::date + INTERVAL '1 month')::date)
                         AND EXTRACT(YEAR FROM t.transaction_date)=b.year
                         AND EXTRACT(MONTH FROM t.transaction_date)=bl.month
                         AND (bl.cycle_external_id IS NULL OR t.cycle_external_id=bl.cycle_external_id)
                       LEFT JOIN LATERAL (
                         SELECT COALESCE(SUM(a.amount),0)::numeric(18,2) AS allocated_amount
                         FROM expense_allocations a
                         JOIN expense_allocation_batches batch ON batch.id=a.batch_id
                         JOIN integration_source_records expense ON expense.id=batch.source_record_id
                         JOIN financial_transactions source_transaction
                           ON source_transaction.id::text=expense.source_external_id
                          AND source_transaction.business_id=expense.business_id
                         JOIN financial_categories mapped_category
                           ON mapped_category.business_id=batch.business_id
                          AND lower(mapped_category.name)=lower(expense.payload->>'categoria')
                         WHERE batch.business_id=b.business_id
                           AND (
                             batch.status='POSTED'
                             OR (
                               batch.status='REVERSED' AND source_transaction.status='CANCELLED'
                               AND source_transaction.cancelled_at::date >=
                                 (date_trunc('month',(expense.payload->>'fecha')::date)::date + INTERVAL '1 month')::date
                             )
                           )
                           -- Company-wide lines already include the original shared expense in SUM(t.amount).
                           -- Allocated shares are added only to cycle-specific budget lines.
                           AND bl.cycle_external_id IS NOT NULL
                           AND expense.source_system='AQUACONTA'
                           AND expense.source_entity='expenses'
                           AND expense.source_deleted_at IS NULL
                           AND (source_transaction.status<>'CANCELLED' OR source_transaction.cancelled_at::date >=
                             (date_trunc('month',(expense.payload->>'fecha')::date)::date + INTERVAL '1 month')::date)
                           AND mapped_category.id=bl.category_id
                           AND EXTRACT(YEAR FROM (expense.payload->>'fecha')::date)=b.year
                           AND EXTRACT(MONTH FROM (expense.payload->>'fecha')::date)=bl.month
                           AND (bl.cycle_external_id IS NULL OR a.cycle_external_id=bl.cycle_external_id)
                       ) shared ON TRUE
                       WHERE b.id=%s AND b.business_id=%s
                       GROUP BY b.name,b.year,c.name,bl.month,bl.cycle_external_id,bl.amount,shared.allocated_amount
                       ORDER BY bl.month,c.name""",
                    (budget_id,identity["business_id"]),
                )
                rows=cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503,detail="No fue posible calcular la ejecución del presupuesto") from exc
    if not rows: raise HTTPException(status_code=404,detail="Presupuesto no encontrado o sin líneas")
    return {"performance":rows}

@app.get("/api/v1/integrations/biofloc/inventory", tags=["integrations"])
def biofloc_inventory(identity: dict[str, str] = Depends(current_identity)) -> dict[str, Any]:
    """Latest read-only Biofloc inventory snapshot."""
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT source_external_id, payload, synced_at
                    FROM integration_source_records
                    WHERE business_id=%s AND source_system='BIOFLOC_ERP'
                      AND source_entity='inventory_stock' AND source_deleted_at IS NULL
                    ORDER BY payload->>'codigo', source_external_id
                    """,
                    (identity["business_id"],),
                )
                rows = cursor.fetchall()
                cursor.execute(
                    """
                    SELECT payload FROM integration_source_records
                    WHERE business_id=%s AND source_system='BIOFLOC_ERP'
                      AND source_entity='inventory_movement_types' AND source_deleted_at IS NULL
                    """,
                    (identity["business_id"],),
                )
                movement_types = [row["payload"] for row in cursor.fetchall()]
                cursor.execute(
                    """
                    SELECT payload FROM integration_source_records
                    WHERE business_id=%s AND source_system='BIOFLOC_ERP'
                      AND source_entity='inventory_movements' AND source_deleted_at IS NULL
                    ORDER BY (payload->>'fecha_hora'), (payload->>'id')::bigint
                    """,
                    (identity["business_id"],),
                )
                movements = [row["payload"] for row in cursor.fetchall()]
                stock_payloads = [row["payload"] for row in rows]
                today=datetime.now(ZoneInfo("America/Bogota")).date()
                cursor.execute(
                    """SELECT i.source_product_id, SUM(i.quantity)::numeric(18,4) AS purchased_quantity,
                              SUM(i.line_total)::numeric(18,2) AS purchased_value
                       FROM inventory_purchase_items i
                       JOIN financial_transactions t ON t.id=i.transaction_id AND t.business_id=i.business_id
                       WHERE i.business_id=%s AND t.transaction_date<=%s
                         AND (t.created_at AT TIME ZONE 'America/Bogota')::date<=%s
                         AND (t.status<>'CANCELLED' OR t.cancelled_at::date>%s)
                       GROUP BY i.source_product_id""",
                    (identity["business_id"],today,today,today),
                )
                purchase_rows=cursor.fetchall()
                valuation = _calculate_inventory_valuation(
                    stock_payloads,movement_types,movements,today,purchase_rows=purchase_rows
                )
                cursor.execute(
                    """
                    SELECT MAX(finished_at) AS last_successful_sync
                    FROM integration_sync_runs
                    WHERE business_id=%s AND source_system='BIOFLOC_ERP' AND status='SUCCEEDED'
                    """,
                    (identity["business_id"],),
                )
                sync = cursor.fetchone()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="No fue posible consultar el espejo de inventario Biofloc") from exc
    return {
        "source": "BIOFLOC_ERP",
        "read_only": True,
        "last_successful_sync": sync["last_successful_sync"] if sync else None,
        "valuation_complete": valuation["complete"],
        "inventory_value": valuation["value"],
        "movement_count": valuation["movement_count"],
        "purchase_reconciliation_complete": valuation["purchase_reconciliation_complete"],
        "purchase_reconciliation": valuation["purchase_reconciliation"],
        "items": [
            {
                "source_id": row["source_external_id"],
                **(row["payload"] or {}),
                "financial_inventory_value": (
                    valuation["product_values"].get(str((row["payload"] or {}).get("producto_id")))
                    if valuation["complete"] else None
                ),
                "financial_unit_value": (
                    str(
                        (
                            Decimal(valuation["product_values"].get(str((row["payload"] or {}).get("producto_id")), "0"))
                            / Decimal(str((row["payload"] or {}).get("stock_actual") or "0"))
                        ).quantize(Decimal("0.01"))
                    )
                    if valuation["complete"] and Decimal(str((row["payload"] or {}).get("stock_actual") or "0")) > 0
                    else None
                ),
                "synced_at": row["synced_at"],
            }
            for row in rows
        ],
    }


class BioflocPurchaseLinkRequest(BaseModel):
    financial_transaction_id: UUID


@app.get("/api/v1/integrations/biofloc/purchases", tags=["integrations"])
def list_biofloc_purchase_links(identity: dict[str, str] = Depends(current_identity)) -> dict[str, Any]:
    """List mirrored Biofloc purchases and their explicit AquaConta financial links."""
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT p.source_external_id, p.payload, p.synced_at,
                           l.financial_transaction_id, t.description AS financial_description,
                           t.amount AS financial_amount, t.transaction_date AS financial_date,
                           t.status AS financial_status, c.name AS financial_category
                    FROM integration_source_records p
                    LEFT JOIN biofloc_purchase_financial_links l
                      ON l.business_id=p.business_id
                     AND l.biofloc_purchase_id=p.source_external_id
                    LEFT JOIN financial_transactions t
                      ON t.id=l.financial_transaction_id AND t.business_id=p.business_id
                    LEFT JOIN financial_categories c ON c.id=t.category_id
                    WHERE p.business_id=%s AND p.source_system='BIOFLOC_ERP'
                      AND p.source_entity='purchases' AND p.source_deleted_at IS NULL
                    ORDER BY (p.payload->>'fecha')::date DESC, p.source_external_id DESC
                    """,
                    (identity["business_id"],),
                )
                rows=cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="No fue posible consultar las compras de Biofloc") from exc
    return {"purchases": rows}


@app.post("/api/v1/integrations/biofloc/purchases/{purchase_id}/link", tags=["integrations"], status_code=201)
def link_biofloc_purchase(
    purchase_id: str,
    request: BioflocPurchaseLinkRequest,
    identity: dict[str, str] = Depends(current_identity),
) -> dict[str, Any]:
    """Explicitly link one mirrored Biofloc purchase to one existing AquaConta expense."""
    require_write_role(identity)
    try:
        with psycopg.connect(database_url(), connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT payload FROM integration_source_records
                    WHERE business_id=%s AND source_system='BIOFLOC_ERP'
                      AND source_entity='purchases' AND source_external_id=%s
                      AND source_deleted_at IS NULL
                    FOR SHARE
                    """,
                    (identity["business_id"], purchase_id),
                )
                purchase_row=cursor.fetchone()
                if not purchase_row:
                    raise HTTPException(status_code=404, detail="La compra de Biofloc no existe en el último espejo sincronizado")
                payload=purchase_row["payload"] or {}
                details=payload.get("detalles") or []
                if not details:
                    raise HTTPException(status_code=409, detail="La compra de Biofloc no tiene detalle de productos; no se puede relacionar")
                try:
                    purchase_date=date.fromisoformat(str(payload.get("fecha"))[:10])
                    purchase_total=quantized_money(Decimal(str(payload.get("total"))))
                except (ValueError, TypeError, ArithmeticError):
                    raise HTTPException(status_code=409, detail="La compra de Biofloc no tiene fecha o total válidos")
                cursor.execute(
                    """
                    SELECT t.id,t.amount,t.transaction_date,t.transaction_type,t.status,t.created_at,
                           c.name AS category_name
                    FROM financial_transactions t
                    JOIN financial_categories c ON c.id=t.category_id
                    WHERE t.id=%s AND t.business_id=%s
                    FOR UPDATE OF t
                    """,
                    (request.financial_transaction_id, identity["business_id"]),
                )
                transaction=cursor.fetchone()
                if not transaction:
                    raise HTTPException(status_code=404, detail="El movimiento financiero no existe")
                if transaction["transaction_type"]!="EXPENSE" or transaction["status"]=="CANCELLED":
                    raise HTTPException(status_code=422, detail="Solo se puede relacionar una compra con un gasto financiero vigente")
                if transaction["transaction_date"]!=purchase_date or quantized_money(transaction["amount"])!=purchase_total:
                    raise HTTPException(status_code=409, detail="La fecha y el valor del gasto deben coincidir exactamente con la compra de Biofloc")
                product_categories=set()
                purchase_item_rows=[]
                for detail in details:
                    product_id=str(detail.get("producto_id") or "")
                    cursor.execute(
                        """
                        SELECT payload FROM integration_source_records
                        WHERE business_id=%s AND source_system='BIOFLOC_ERP'
                          AND source_entity='inventory_stock' AND source_external_id=%s
                          AND source_deleted_at IS NULL
                        """,
                        (identity["business_id"], product_id),
                    )
                    product_row=cursor.fetchone()
                    if not product_row:
                        raise HTTPException(status_code=409, detail=f"No se encontró el producto Biofloc {product_id} para validar la categoría")
                    product_payload=product_row["payload"] or {}
                    code=str(product_payload.get("codigo") or "").upper()
                    category=("Alimento" if code.startswith("AL-") else
                              "Alevinos" if code.startswith("A-") else
                              "Insumos de biofloc" if code.startswith("BF-") else None)
                    if category is None:
                        raise HTTPException(status_code=409, detail=f"El código del producto {code or product_id} no permite validar la categoría financiera")
                    product_categories.add(category)
                    detail_id=str(detail.get("id") or "")
                    if not detail_id:
                        raise HTTPException(status_code=409, detail="Una línea de la compra no tiene identificador estable para verificar su entrada de inventario")
                    cursor.execute(
                        """
                        SELECT m.payload,mt.payload->>'afecta_stock' AS affects_stock
                        FROM integration_source_records m
                        JOIN integration_source_records mt
                          ON mt.business_id=m.business_id AND mt.source_system='BIOFLOC_ERP'
                         AND mt.source_entity='inventory_movement_types'
                         AND mt.source_external_id=m.payload->>'tipo_movimiento_id'
                         AND mt.source_deleted_at IS NULL
                        WHERE m.business_id=%s AND m.source_system='BIOFLOC_ERP'
                          AND m.source_entity='inventory_movements' AND m.source_deleted_at IS NULL
                          AND m.payload->>'referencia_tipo'='DETALLE_COMPRA'
                          AND m.payload->>'referencia_id'=%s
                        """,
                        (identity["business_id"], detail_id),
                    )
                    purchase_movement_rows=cursor.fetchall()
                    if len(purchase_movement_rows)!=1:
                        raise HTTPException(status_code=409, detail=f"La línea de compra {detail_id} no tiene exactamente una entrada de inventario sincronizada")
                    movement_row=purchase_movement_rows[0]
                    movement=movement_row["payload"]
                    try:
                        movement_quantity=Decimal(str(movement.get("cantidad")))
                        movement_cost=quantized_money(Decimal(str(movement.get("costo_total"))))
                        detail_quantity=Decimal(str(detail.get("cantidad")))
                        detail_unit_cost=Decimal(str(detail.get("precio_unitario")))
                        detail_subtotal=quantized_money(Decimal(str(detail.get("subtotal"))))
                    except (ValueError, TypeError, ArithmeticError):
                        raise HTTPException(status_code=409, detail=f"La entrada de inventario de la línea {detail_id} tiene cantidades o costos inválidos")
                    movement_date=_biofloc_detail_local_date(movement.get("fecha_hora")) if movement.get("fecha_hora") else None
                    if (str(movement.get("producto_id"))!=product_id
                        or movement_row["affects_stock"]!="1"
                        or movement_quantity!=detail_quantity
                        or movement_cost!=detail_subtotal
                        or quantized_money(detail_quantity*detail_unit_cost)!=detail_subtotal
                        or movement_date!=purchase_date):
                        raise HTTPException(status_code=409, detail=f"La entrada de inventario de la línea {detail_id} no coincide con el detalle de compra")
                    purchase_item_rows.append({
                        "source_product_id":product_id,
                        "product_code":product_payload.get("codigo") or "",
                        "product_name":product_payload.get("nombre") or "",
                        "unit":product_payload.get("unidad_comercial") or product_payload.get("unidad") or "und",
                        "quantity":detail_quantity,
                        "unit_cost":detail_unit_cost,
                        "line_total":detail_subtotal,
                    })
                if len(product_categories)!=1 or transaction["category_name"] not in product_categories:
                    raise HTTPException(status_code=409, detail="La categoría financiera no coincide con todos los productos de la compra")
                cursor.execute(
                    """
                    INSERT INTO biofloc_purchase_financial_links(
                        business_id,biofloc_purchase_id,financial_transaction_id,linked_by
                    ) VALUES (%s,%s,%s,%s)
                    RETURNING id,biofloc_purchase_id,financial_transaction_id,linked_at
                    """,
                    (identity["business_id"],purchase_id,request.financial_transaction_id,identity["user_id"]),
                )
                link=cursor.fetchone()
                for item in purchase_item_rows:
                    cursor.execute(
                        """INSERT INTO inventory_purchase_items(
                             business_id,transaction_id,source_product_id,product_code,product_name,unit,
                             quantity,unit_cost,line_total,source_purchase_id,created_at)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                           ON CONFLICT (business_id,transaction_id,source_product_id) DO NOTHING""",
                        (identity["business_id"],request.financial_transaction_id,item["source_product_id"],
                         item["product_code"],item["product_name"],item["unit"],item["quantity"],
                         item["unit_cost"],item["line_total"],purchase_id,transaction["created_at"]),
                    )
    except HTTPException:
        raise
    except psycopg.errors.UniqueViolation as exc:
        raise HTTPException(status_code=409, detail="La compra de Biofloc o el movimiento financiero ya está relacionado con otro registro") from exc
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="No fue posible guardar la relación entre la compra y el movimiento financiero") from exc
    return {"link": link}


# Fixed assets: acquisition value only. AquaConta does not calculate depreciation.
class SimpleFixedAssetInput(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    purchase_value: Decimal = Field(gt=0, le=Decimal("9999999999999999"))
    purchase_date: date


@app.get("/api/v1/finance/fixed-assets", tags=["simple-finance"])
def list_simple_fixed_assets(identity: dict[str,str] = Depends(current_identity)) -> dict[str,Any]:
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """SELECT id,name,purchase_value,purchase_date,source_transaction_id,created_at,updated_at
                       FROM simple_fixed_assets
                       WHERE business_id=%s AND is_active=TRUE
                       ORDER BY purchase_date DESC,created_at DESC""",
                    (identity["business_id"],),
                )
                rows=cursor.fetchall()
    except psycopg.Error as exc:
        logger.exception("Could not list fixed assets")
        raise HTTPException(status_code=503,detail="No fue posible cargar los activos fijos") from exc
    total=sum((Decimal(str(row["purchase_value"])) for row in rows),Decimal("0"))
    return {"assets":rows,"total":str(total.quantize(Decimal("0.01"))),"count":len(rows)}


@app.post("/api/v1/finance/fixed-assets",tags=["simple-finance"],status_code=201)
def create_simple_fixed_asset(request: SimpleFixedAssetInput,identity: dict[str,str] = Depends(current_identity)) -> dict[str,Any]:
    require_write_role(identity)
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """INSERT INTO simple_fixed_assets(business_id,name,purchase_value,purchase_date)
                       VALUES (%s,%s,%s,%s)
                       RETURNING id,name,purchase_value,purchase_date,created_at,updated_at""",
                    (identity["business_id"],request.name.strip(),request.purchase_value,request.purchase_date),
                )
                row=cursor.fetchone()
    except psycopg.Error as exc:
        logger.exception("Could not create fixed asset")
        raise HTTPException(status_code=503,detail="No fue posible guardar el activo fijo") from exc
    return {"asset":row}


@app.patch("/api/v1/finance/fixed-assets/{asset_id}",tags=["simple-finance"])
def update_simple_fixed_asset(asset_id: UUID,request: SimpleFixedAssetInput,identity: dict[str,str] = Depends(current_identity)) -> dict[str,Any]:
    require_write_role(identity)
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """UPDATE simple_fixed_assets
                       SET name=%s,purchase_value=%s,purchase_date=%s,updated_at=now()
                       WHERE id=%s AND business_id=%s AND is_active=TRUE
                       RETURNING id,name,purchase_value,purchase_date,created_at,updated_at""",
                    (request.name.strip(),request.purchase_value,request.purchase_date,asset_id,identity["business_id"]),
                )
                row=cursor.fetchone()
    except psycopg.Error as exc:
        logger.exception("Could not update fixed asset")
        raise HTTPException(status_code=503,detail="No fue posible actualizar el activo fijo") from exc
    if not row:
        raise HTTPException(status_code=404,detail="Activo fijo no encontrado")
    return {"asset":row}


@app.delete("/api/v1/finance/fixed-assets/{asset_id}",tags=["simple-finance"])
def archive_simple_fixed_asset(asset_id: UUID,identity: dict[str,str] = Depends(current_identity)) -> dict[str,Any]:
    require_write_role(identity)
    try:
        with psycopg.connect(database_url(),connect_timeout=8,row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """UPDATE simple_fixed_assets SET is_active=FALSE,updated_at=now()
                       WHERE id=%s AND business_id=%s AND is_active=TRUE RETURNING id""",
                    (asset_id,identity["business_id"]),
                )
                row=cursor.fetchone()
    except psycopg.Error as exc:
        logger.exception("Could not archive fixed asset")
        raise HTTPException(status_code=503,detail="No fue posible retirar el activo fijo") from exc
    if not row:
        raise HTTPException(status_code=404,detail="Activo fijo no encontrado")
    return {"id":str(asset_id),"archived":True}
