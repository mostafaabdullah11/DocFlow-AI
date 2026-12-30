"""Super Admin & Platform Staff API router (/platform/*).

Enforces strict separation between platform accounts (`SUPER_ADMIN`, `PLATFORM_STAFF`)
and company accounts (`OWNER`, `ADMIN`, `MANAGER`, `EMPLOYEE`).
Never exposes confidential tenant invoices, purchase orders, supplier details,
raw document files, OCR text, mailbox credentials, or user secrets.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.dependencies import BearerTokenDep
from app.core.exceptions import (
    PermissionDeniedError,
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.core.permissions import (
    PLATFORM_SELECTABLE_PERMISSIONS,
    check_platform_permission,
    get_platform_permissions,
    normalize_platform_permissions,
)
from app.core.security import hash_password
from app.repositories.auth_repository import get_fake_auth_repository
from app.schemas.auth import PlatformRole, validate_password_value
from app.services import platform_auth
from app.services.platform_auth import (
    MemoryPlatformUser,
    memory_platform_store,
    persistent,
    platform_transaction,
    record_platform_audit,
)
from app.services.workspace_service import workspace as memory_workspace


router = APIRouter(
    prefix="/platform",
    tags=["Platform Administration"],
)

AVATAR_MAX_BYTES = 5 * 1024 * 1024  # 5 MiB per Requirement 9A
AVATAR_MAX_PIXELS = 16_000_000
AVATAR_MAX_SIDE = 512
AVATAR_FORMATS = {
    "image/jpeg": "JPEG",
    "image/jpg": "JPEG",
    "image/png": "PNG",
    "image/webp": "WEBP",
}
PRIVATE_HEADERS = {
    "Cache-Control": "private, no-store",
    "X-Content-Type-Options": "nosniff",
}


# ==========================================
# ACTOR DEPENDENCY & AUTHORIZATION GUARDS
# ==========================================


@dataclass(frozen=True)
class PlatformActor:
    id: UUID
    email: str
    full_name: str
    role: PlatformRole
    granted_permissions: tuple[str, ...]
    effective_permissions: tuple[str, ...]
    theme_preference: str
    has_avatar: bool
    session_id: UUID | None


def get_platform_actor(token: BearerTokenDep) -> PlatformActor:
    raw_user, claims = platform_auth.get_current_platform_user(token)
    if isinstance(raw_user, MemoryPlatformUser):
        role = raw_user.role
        granted = tuple(raw_user.permissions)
        effective = tuple(get_platform_permissions(role, granted))
        return PlatformActor(
            id=raw_user.id,
            email=raw_user.email,
            full_name=raw_user.full_name,
            role=role,
            granted_permissions=granted,
            effective_permissions=effective,
            theme_preference=raw_user.theme_preference,
            has_avatar=raw_user.avatar_bytes is not None,
            session_id=claims.session_id,
        )

    role = PlatformRole(raw_user["role"])
    granted = tuple(raw_user.get("permissions") or ())
    effective = tuple(get_platform_permissions(role, granted))
    return PlatformActor(
        id=raw_user["id"],
        email=raw_user["email"],
        full_name=raw_user["full_name"],
        role=role,
        granted_permissions=granted,
        effective_permissions=effective,
        theme_preference=raw_user.get("theme_preference") or "SYSTEM",
        has_avatar=bool(raw_user.get("has_avatar", False)),
        session_id=claims.session_id,
    )


PlatformActorDep = Annotated[PlatformActor, Depends(get_platform_actor)]


def require_perm(actor: PlatformActor, permission: str) -> None:
    check_platform_permission(actor.role, actor.granted_permissions, permission)


def require_super_admin(actor: PlatformActor) -> None:
    if actor.role != PlatformRole.SUPER_ADMIN:
        raise PermissionDeniedError(
            "Only the Super Admin can perform this action."
        )


def _private(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"


def _d(val) -> Decimal:
    if val is None:
        return Decimal("0.00")
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _fmt_dec(val: Decimal) -> str:
    return str(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


# ==========================================
# AVATAR IMAGE VALIDATION & NORMALIZATION
# ==========================================


def normalize_platform_avatar(data: bytes, content_type: str | None) -> bytes:
    if not data:
        raise HTTPException(422, "Uploaded image file is empty.")
    if len(data) > AVATAR_MAX_BYTES:
        raise HTTPException(413, "Avatar exceeds the 5 MB maximum file size.")

    media = (content_type or "").split(";", 1)[0].strip().lower()
    expected = AVATAR_FORMATS.get(media)
    if expected is None:
        raise HTTPException(415, "Use JPG, PNG, or WebP format.")

    try:
        with Image.open(
            BytesIO(data),
            formats=["JPEG", "PNG", "WEBP"],
        ) as source:
            if source.format != expected:
                raise HTTPException(
                    415,
                    "Image content does not match the declared file format.",
                )
            if source.width * source.height > AVATAR_MAX_PIXELS:
                raise HTTPException(413, "Avatar image dimensions are too large.")
            if getattr(source, "n_frames", 1) != 1:
                raise HTTPException(422, "Animated images are not supported.")

            source.load()
            with ImageOps.exif_transpose(source) as oriented:
                width, height = oriented.size
                side = min(width, height)
                left = (width - side) // 2
                top = (height - side) // 2
                with oriented.crop((left, top, left + side, top + side)) as square:
                    square.thumbnail(
                        (AVATAR_MAX_SIDE, AVATAR_MAX_SIDE),
                        Image.Resampling.LANCZOS,
                    )
                    with square.convert("RGBA") as pixels:
                        with Image.new("RGBA", pixels.size) as clean:
                            clean.paste(pixels)
                            out = BytesIO()
                            clean.save(out, format="PNG", optimize=True)
                            result = out.getvalue()
    except HTTPException:
        raise
    except Image.DecompressionBombError:
        raise HTTPException(413, "Avatar dimensions are too large.") from None
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        SyntaxError,
        EOFError,
        OverflowError,
    ):
        raise HTTPException(422, "Invalid or corrupted image file.") from None

    if len(result) > AVATAR_MAX_BYTES:
        raise HTTPException(413, "Processed avatar exceeds 5 MB.")
    return result


# ==========================================
# DATA LOADERS (POSTGRES + MEMORY FALLBACK)
# ==========================================


def _load_companies_data() -> list[dict]:
    if not persistent():
        repo = get_fake_auth_repository()
        items = []
        with repo._lock:
            companies = list(repo._companies.values())
            users = list(repo._users.values())
        for comp in companies:
            meta = memory_platform_store.company_status.get(comp.id, {})
            comp_users = [u for u in users if u.company_id == comp.id]
            owners = [u for u in comp_users if u.role.value == "OWNER"]
            owner = owners[0] if owners else (comp_users[0] if comp_users else None)
            with memory_workspace.lock:
                docs = [
                    e.document
                    for e in memory_workspace._company(comp.id)
                ]
            succ = sum(
                1
                for d in docs
                if d.extraction and d.extraction.outcome.value == "SUCCESS"
            )
            part = sum(
                1
                for d in docs
                if d.extraction and d.extraction.outcome.value == "PARTIAL"
            )
            fail = sum(
                1
                for d in docs
                if d.status == "FAILED"
                or (d.extraction and d.extraction.outcome.value == "FAILED")
            )
            items.append({
                "company_id": comp.id,
                "name": comp.name,
                "status": meta.get("status", "ACTIVE"),
                "registration_pending": False,
                "suspended_at": meta.get("suspended_at"),
                "suspended_reason": meta.get("suspended_reason"),
                "created_at": comp.created_at or datetime.now(timezone.utc),
                "owner_name": owner.full_name if owner else None,
                "owner_email": owner.email if owner else None,
                "total_users": len(comp_users),
                "active_users": sum(1 for u in comp_users if u.is_active),
                "total_documents": len(docs),
                "approved_documents": sum(1 for d in docs if d.status == "APPROVED"),
                "pending_review_documents": sum(
                    1 for d in docs if d.status in ("PENDING_REVIEW", "REVIEWED")
                ),
                "failed_documents": sum(1 for d in docs if d.status == "FAILED"),
                "processing_documents": sum(
                    1 for d in docs if d.status in ("UPLOADED", "PROCESSING")
                ),
                "extraction_success_runs": succ,
                "extraction_partial_runs": part,
                "extraction_failed_runs": fail,
                "last_activity_at": comp.created_at or datetime.now(timezone.utc),
            })
        items.sort(key=lambda r: (r["created_at"], str(r["company_id"])), reverse=True)
        return items

    with platform_transaction() as session:
        rows = session.execute(
            text("SELECT * FROM platform_list_companies()")
        ).mappings().all()
        return [dict(r) for r in rows]


def _load_users_data(company_id: UUID | None = None) -> list[dict]:
    if not persistent():
        repo = get_fake_auth_repository()
        items = []
        with repo._lock:
            companies = dict(repo._companies)
            users = list(repo._users.values())
        for u in users:
            if company_id is not None and u.company_id != company_id:
                continue
            comp = companies.get(u.company_id)
            meta = memory_platform_store.company_status.get(u.company_id, {})
            items.append({
                "user_id": u.id,
                "company_id": u.company_id,
                "company_name": comp.name if comp else "Unknown",
                "company_status": meta.get("status", "ACTIVE"),
                "full_name": u.full_name,
                "email": u.email,
                "role": u.role.value,
                "is_active": u.is_active,
                "mfa_enabled": False,
                "registration_pending": False,
                "created_at": u.created_at or datetime.now(timezone.utc),
                "last_login_at": None,
            })
        items.sort(key=lambda r: (r["created_at"], str(r["user_id"])), reverse=True)
        return items

    with platform_transaction() as session:
        rows = session.execute(
            text("SELECT * FROM platform_list_company_users(:cid)"),
            {"cid": company_id},
        ).mappings().all()
        return [dict(r) for r in rows]


def _load_billing_records(company_id: UUID | None = None) -> list[dict]:
    companies_by_id = {c["company_id"]: c for c in _load_companies_data()}
    if not persistent():
        with memory_platform_store.lock:
            raw = list(memory_platform_store.billing_records.values())
        rows = []
        for item in raw:
            if company_id is not None and item["billed_company_id"] != company_id:
                continue
            comp = companies_by_id.get(item["billed_company_id"], {})
            rows.append({
                **item,
                "company_id": item["billed_company_id"],
                "company_name": comp.get("name", "Unknown"),
                "company_status": comp.get("status", "ACTIVE"),
            })
        rows.sort(
            key=lambda r: (r["billing_month"], r["company_name"]),
            reverse=True,
        )
        return rows

    with platform_transaction() as session:
        db_rows = session.execute(
            text("""
                SELECT
                    id,
                    billed_company_id,
                    billing_month,
                    plan_name,
                    currency,
                    billed_amount,
                    collected_amount,
                    allocated_cost,
                    payment_status,
                    notes,
                    recorded_by,
                    created_at,
                    updated_at
                FROM platform_billing_records
                WHERE (CAST(:cid AS uuid) IS NULL OR billed_company_id = :cid)
                ORDER BY billing_month DESC, created_at DESC
            """),
            {"cid": company_id},
        ).mappings().all()

    enriched = []
    for r in db_rows:
        comp = companies_by_id.get(r["billed_company_id"], {})
        enriched.append({
            **dict(r),
            "company_id": r["billed_company_id"],
            "company_name": comp.get("name", "Registered Company"),
            "company_status": comp.get("status", "ACTIVE"),
        })
    return enriched


def _load_operational_health() -> dict:
    if not persistent():
        with memory_platform_store.lock:
            active_plat = sum(
                1
                for s in memory_platform_store.sessions.values()
                if s.revoked_at is None and s.idle_expires_at > datetime.now(timezone.utc)
            )
            locked_plat = sum(
                1
                for u in memory_platform_store.users.values()
                if u.locked_until and u.locked_until > datetime.now(timezone.utc)
            )
        return {
            "queued_jobs": 0,
            "running_jobs": 0,
            "succeeded_jobs": 0,
            "failed_jobs": 0,
            "dead_jobs": 0,
            "oldest_queued_seconds": 0.0,
            "active_tenant_sessions": 0,
            "active_platform_sessions": active_plat,
            "failed_logins_1h": 0,
            "locked_tenant_accounts": 0,
            "locked_platform_accounts": locked_plat,
        }

    with platform_transaction() as session:
        row = session.execute(
            text("SELECT * FROM platform_operational_health()")
        ).mappings().one()
        return dict(row)


# ==========================================
# 1. PLATFORM OVERVIEW
# ==========================================


@router.get("/overview")
def platform_overview(actor: PlatformActorDep, response: Response):
    require_perm(actor, "platform:overview:view")
    _private(response)

    companies = _load_companies_data()
    health = _load_operational_health()

    total_companies = len(companies)
    active_companies = sum(1 for c in companies if c["status"] == "ACTIVE")
    suspended_companies = sum(1 for c in companies if c["status"] == "SUSPENDED")

    total_users = sum(int(c["total_users"]) for c in companies)
    active_users = sum(int(c["active_users"]) for c in companies)

    total_docs = sum(int(c["total_documents"]) for c in companies)
    approved_docs = sum(int(c["approved_documents"]) for c in companies)
    pending_docs = sum(int(c["pending_review_documents"]) for c in companies)
    processing_docs = sum(int(c["processing_documents"]) for c in companies)
    failed_docs = sum(int(c["failed_documents"]) for c in companies)

    ai_succ = sum(int(c["extraction_success_runs"]) for c in companies)
    ai_part = sum(int(c["extraction_partial_runs"]) for c in companies)
    ai_fail = sum(int(c["extraction_failed_runs"]) for c in companies)
    ai_total = ai_succ + ai_part + ai_fail
    ai_success_rate = (
        round(((ai_succ + ai_part) / ai_total) * 100, 1)
        if ai_total > 0
        else 0.0
    )

    # Company growth over time (monthly registration buckets)
    growth_buckets: dict[str, int] = defaultdict(int)
    for c in companies:
        dt = c.get("created_at")
        if isinstance(dt, datetime):
            growth_buckets[dt.strftime("%Y-%m")] += 1
    cumulative = 0
    company_growth = []
    for month_key in sorted(growth_buckets.keys()):
        count = growth_buckets[month_key]
        cumulative += count
        company_growth.append({
            "month": month_key,
            "new_companies": count,
            "cumulative_companies": cumulative,
        })

    # Recent platform audit activity
    if "platform:audit:view" not in actor.effective_permissions:
        recent_logs = []
    elif not persistent():
        with memory_platform_store.lock:
            recent_logs = list(reversed(memory_platform_store.audit_logs[-10:]))
    else:
        with platform_transaction() as session:
            rows = session.execute(
                text("""
                    SELECT
                        id,
                        actor_email,
                        actor_role,
                        action,
                        category,
                        target_type,
                        target_id,
                        target_label,
                        outcome,
                        created_at
                    FROM platform_audit_logs
                    ORDER BY created_at DESC, seq DESC
                    LIMIT 10
                """)
            ).mappings().all()
            recent_logs = [dict(r) for r in rows]

    dead_or_stuck = (
        int(health["dead_jobs"]) > 0
        or float(health["oldest_queued_seconds"]) > 900
    )

    return {
        "companies": {
            "total": total_companies,
            "active": active_companies,
            "suspended": suspended_companies,
        },
        "users": {
            "total": total_users,
            "active": active_users,
        },
        "company_growth": company_growth,
        "documents": {
            "total": total_docs,
            "approved": approved_docs,
            "pending_review": pending_docs,
            "processing": processing_docs,
            "failed": failed_docs,
        },
        "ai_processing": {
            "total_runs": ai_total,
            "success_runs": ai_succ,
            "partial_runs": ai_part,
            "failed_runs": ai_fail,
            "success_rate_pct": ai_success_rate,
        },
        "operational_status": {
            "status": "ATTENTION" if dead_or_stuck else "HEALTHY",
            "storage_mode": "POSTGRESQL" if persistent() else "MEMORY",
            "queue": {
                "queued_jobs": int(health["queued_jobs"]),
                "running_jobs": int(health["running_jobs"]),
                "succeeded_jobs": int(health["succeeded_jobs"]),
                "failed_jobs": int(health["failed_jobs"]),
                "dead_jobs": int(health["dead_jobs"]),
                "oldest_queued_seconds": round(
                    float(health["oldest_queued_seconds"]), 1
                ),
            },
            "sessions": {
                "active_tenant_sessions": int(health["active_tenant_sessions"]),
                "active_platform_sessions": int(
                    health["active_platform_sessions"]
                ),
            },
            "security": {
                "failed_logins_1h": int(health["failed_logins_1h"]),
                "locked_tenant_accounts": int(
                    health["locked_tenant_accounts"]
                ),
                "locked_platform_accounts": int(
                    health["locked_platform_accounts"]
                ),
            },
        },
        "recent_activity": recent_logs,
        "top_companies": [
            {
                "company_id": c["company_id"],
                "name": c["name"],
                "status": c["status"],
                "owner_name": c["owner_name"],
                "owner_email": c["owner_email"],
                "total_users": int(c["total_users"]),
                "total_documents": int(c["total_documents"]),
                "created_at": c["created_at"],
            }
            for c in sorted(companies, key=lambda company: int(company["total_documents"]), reverse=True)[:6]
            if "platform:companies:view" in actor.effective_permissions
        ],
    }


# ==========================================
# 2. COMPANIES DIRECTORY & MANAGEMENT
# ==========================================


class CompanyStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    status: Literal["ACTIVE", "SUSPENDED"]
    confirm: Literal[True]
    reason: str = Field(default="", max_length=400)


@router.get("/companies")
def list_companies(
    actor: PlatformActorDep,
    response: Response,
    search: str = Query("", max_length=150),
    status_filter: Literal["ALL", "ACTIVE", "SUSPENDED"] = Query(
        "ALL", alias="status"
    ),
    sort: Literal["newest", "oldest", "name", "users", "documents"] = "newest",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    require_perm(actor, "platform:companies:view")
    _private(response)

    all_companies = _load_companies_data()
    billing_rows = _load_billing_records() if "platform:finance:view" in actor.effective_permissions else []
    billing_by_company: dict[UUID, dict] = {}
    for b in billing_rows:
        cid = b["company_id"]
        entry = billing_by_company.setdefault(
            cid,
            {
                "plan_name": b["plan_name"],
                "currency": b["currency"],
                "billed": Decimal("0.00"),
                "collected": Decimal("0.00"),
            },
        )
        if b["currency"] == entry["currency"]:
            entry["billed"] += _d(b["billed_amount"])
            entry["collected"] += _d(b["collected_amount"])

    summary = {
        "total": len(all_companies),
        "active": sum(1 for c in all_companies if c["status"] == "ACTIVE"),
        "suspended": sum(1 for c in all_companies if c["status"] == "SUSPENDED"),
    }

    q = search.strip().casefold()
    filtered = []
    for c in all_companies:
        if status_filter != "ALL" and c["status"] != status_filter:
            continue
        if q:
            hay = " ".join([
                str(c.get("name") or ""),
                str(c.get("owner_name") or ""),
                str(c.get("owner_email") or ""),
                str(c.get("company_id") or ""),
            ]).casefold()
            if q not in hay:
                continue
        bill = billing_by_company.get(c["company_id"])
        filtered.append({
            **c,
            "plan_name": bill["plan_name"] if bill else None,
            "billing_currency": bill["currency"] if bill else None,
            "total_billed": _fmt_dec(bill["billed"]) if bill else "0.00",
            "total_collected": _fmt_dec(bill["collected"]) if bill else "0.00",
            "total_outstanding": (
                _fmt_dec(bill["billed"] - bill["collected"])
                if bill
                else "0.00"
            ),
        })

    if sort == "oldest":
        filtered.sort(key=lambda r: (r["created_at"], str(r["company_id"])))
    elif sort == "name":
        filtered.sort(key=lambda r: (str(r["name"]).casefold(), str(r["company_id"])))
    elif sort == "users":
        filtered.sort(
            key=lambda r: (int(r["total_users"]), r["created_at"]),
            reverse=True,
        )
    elif sort == "documents":
        filtered.sort(
            key=lambda r: (int(r["total_documents"]), r["created_at"]),
            reverse=True,
        )
    else:
        filtered.sort(
            key=lambda r: (r["created_at"], str(r["company_id"])),
            reverse=True,
        )

    offset = (page - 1) * page_size
    return {
        "items": filtered[offset : offset + page_size],
        "total": len(filtered),
        "page": page,
        "page_size": page_size,
        "summary": summary,
    }


@router.get("/companies/{company_id}")
def get_company_profile(
    company_id: UUID,
    actor: PlatformActorDep,
    response: Response,
):
    require_perm(actor, "platform:companies:view")
    _private(response)

    company = next(
        (c for c in _load_companies_data() if c["company_id"] == company_id),
        None,
    )
    if company is None:
        raise ResourceNotFoundError(resource="Company")

    members = _load_users_data(company_id=company_id)
    billing = _load_billing_records(company_id=company_id) if "platform:finance:view" in actor.effective_permissions else []

    if "platform:audit:view" not in actor.effective_permissions:
        activity = []
    elif not persistent():
        with memory_platform_store.lock:
            activity = [
                entry
                for entry in reversed(memory_platform_store.audit_logs)
                if entry.get("target_id") == str(company_id)
            ][:20]
    else:
        with platform_transaction() as session:
            rows = session.execute(
                text("""
                    SELECT
                        id,
                        actor_email,
                        actor_role,
                        action,
                        category,
                        target_type,
                        target_id,
                        target_label,
                        outcome,
                        details,
                        created_at
                    FROM platform_audit_logs
                    WHERE target_id = :cid
                    ORDER BY created_at DESC, seq DESC
                    LIMIT 20
                """),
                {"cid": str(company_id)},
            ).mappings().all()
            activity = [dict(r) for r in rows]

    formatted_billing = []
    for b in billing:
        billed = _d(b["billed_amount"])
        collected = _d(b["collected_amount"])
        cost = _d(b["allocated_cost"])
        formatted_billing.append({
            "id": b["id"],
            "billing_month": b["billing_month"],
            "plan_name": b["plan_name"],
            "currency": b["currency"],
            "billed_amount": _fmt_dec(billed),
            "collected_amount": _fmt_dec(collected),
            "outstanding_amount": _fmt_dec(billed - collected),
            "allocated_cost": _fmt_dec(cost),
            "operating_profit": _fmt_dec(collected - cost),
            "payment_status": b["payment_status"],
            "notes": b.get("notes"),
            "updated_at": b["updated_at"],
        })

    return {
        "company": company,
        "owners": [m for m in members if m["role"] == "OWNER"],
        "members_count": len(members),
        "billing_history": formatted_billing,
        "administrative_activity": activity,
    }


@router.get("/companies/{company_id}/users")
def list_company_members(
    company_id: UUID,
    actor: PlatformActorDep,
    response: Response,
    search: str = Query("", max_length=150),
    status_filter: Literal["ALL", "ACTIVE", "INACTIVE"] = Query(
        "ALL", alias="status"
    ),
    role: str | None = Query(None, max_length=32),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    require_perm(actor, "platform:companies:view")
    _private(response)

    company = next(
        (c for c in _load_companies_data() if c["company_id"] == company_id),
        None,
    )
    if company is None:
        raise ResourceNotFoundError(resource="Company")

    members = _load_users_data(company_id=company_id)
    q = search.strip().casefold()
    filtered = []
    for m in members:
        if status_filter == "ACTIVE" and not m["is_active"]:
            continue
        if status_filter == "INACTIVE" and m["is_active"]:
            continue
        if role and m["role"] != role.upper():
            continue
        if q and q not in f"{m['full_name']} {m['email']} {m['role']}".casefold():
            continue
        filtered.append(m)

    offset = (page - 1) * page_size
    return {
        "company_id": company_id,
        "company_name": company["name"],
        "items": filtered[offset : offset + page_size],
        "total": len(filtered),
        "page": page,
        "page_size": page_size,
    }


@router.post("/companies/{company_id}/status")
def update_company_status(
    company_id: UUID,
    body: CompanyStatusUpdateRequest,
    actor: PlatformActorDep,
    request: Request,
    response: Response,
):
    require_perm(actor, "platform:companies:manage_status")
    _private(response)

    reason = body.reason.strip()
    if body.status == "SUSPENDED" and len(reason) < 5:
        raise HTTPException(
            422,
            "Enter an administrative reason (at least 5 characters) to suspend a company.",
        )

    action_name = (
        "platform.company.suspended"
        if body.status == "SUSPENDED"
        else "platform.company.activated"
    )

    if not persistent():
        repo = get_fake_auth_repository()
        with repo._lock:
            comp = repo._companies.get(company_id)
        if comp is None:
            raise ResourceNotFoundError(resource="Company")
        prev = memory_platform_store.company_status.get(company_id, {}).get(
            "status", "ACTIVE"
        )
        stamp = datetime.now(timezone.utc) if body.status == "SUSPENDED" else None
        memory_platform_store.company_status[company_id] = {
            "status": body.status,
            "suspended_at": stamp,
            "suspended_by": actor.id if body.status == "SUSPENDED" else None,
            "suspended_reason": reason if body.status == "SUSPENDED" else None,
        }
        memory_platform_store.record_audit(
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            action=action_name,
            category="COMPANIES",
            target_type="company",
            target_id=str(company_id),
            target_label=comp.name,
            details={
                "previous_status": prev,
                "new_status": body.status,
                "reason": reason or None,
            },
        )
        return {
            "company_id": company_id,
            "name": comp.name,
            "previous_status": prev,
            "status": body.status,
            "suspended_at": stamp,
            "revoked_sessions": 0,
        }

    with platform_transaction() as session:
        row = session.execute(
            text("""
                SELECT *
                FROM platform_set_company_status(
                    :cid,
                    :status,
                    :actor,
                    :reason
                )
            """),
            {
                "cid": company_id,
                "status": body.status,
                "actor": actor.id,
                "reason": reason or None,
            },
        ).mappings().one_or_none()
        if row is None:
            raise ResourceNotFoundError(resource="Company")

        record_platform_audit(
            session,
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            action=action_name,
            category="COMPANIES",
            target_type="company",
            target_id=str(company_id),
            target_label=row["name"],
            outcome="SUCCESS",
            request=request,
            details={
                "previous_status": row["previous_status"],
                "new_status": row["new_status"],
                "reason": reason or None,
                "revoked_sessions": int(row["revoked_sessions"]),
            },
        )

    return {
        "company_id": row["company_id"],
        "name": row["name"],
        "previous_status": row["previous_status"],
        "status": row["new_status"],
        "suspended_at": row["suspended_at"],
        "revoked_sessions": int(row["revoked_sessions"]),
    }


# ==========================================
# 3. COMPANY USER DIRECTORY AND MANAGEMENT
# ==========================================


@router.get("/users")
def list_global_users_directory(
    actor: PlatformActorDep,
    response: Response,
    search: str = Query("", max_length=150),
    company_id: UUID | None = None,
    company_name: str = Query("", max_length=150),
    role: str | None = Query(None, max_length=32),
    status_filter: Literal["ALL", "ACTIVE", "INACTIVE"] = Query(
        "ALL", alias="status"
    ),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
):
    require_perm(actor, "platform:users:view")
    _private(response)

    all_users = _load_users_data(company_id=company_id)
    summary = {
        "total_users": len(all_users),
        "active_users": sum(1 for u in all_users if u["is_active"] and not u["registration_pending"]),
        "inactive_users": sum(1 for u in all_users if not u["is_active"] or u["registration_pending"]),
        "companies_represented": len({u["company_id"] for u in all_users}),
    }

    q = search.strip().casefold()
    company_query = company_name.strip().casefold()
    filtered = []
    for u in all_users:
        if company_query and company_query not in u["company_name"].casefold():
            continue
        active = u["is_active"] and not u["registration_pending"]
        if status_filter == "ACTIVE" and not active:
            continue
        if status_filter == "INACTIVE" and active:
            continue
        if role and u["role"] != role.upper():
            continue
        if q:
            hay = f"{u['full_name']} {u['email']} {u['company_name']} {u['role']}".casefold()
            if q not in hay:
                continue
        filtered.append(u)

    offset = (page - 1) * page_size
    return {
        "read_only": not persistent() or "platform:users:manage" not in actor.effective_permissions,
        "items": filtered[offset : offset + page_size],
        "total": len(filtered),
        "page": page,
        "page_size": page_size,
        "summary": summary,
    }


def _directory_user(user_id: UUID, company_id: UUID | None) -> dict:
    target = next(
        (user for user in _load_users_data(company_id) if user["user_id"] == user_id),
        None,
    )
    if target is None:
        raise ResourceNotFoundError(resource="Company account")
    return target


@router.get("/users/{user_id}")
def get_company_user(user_id: UUID, actor: PlatformActorDep, response: Response, company_id: UUID | None = None):
    require_perm(actor, "platform:users:view")
    _private(response)
    return _directory_user(user_id, company_id)


@router.get("/users/{user_id}/activity")
def get_company_user_activity(user_id: UUID, actor: PlatformActorDep, response: Response, company_id: UUID | None = None):
    require_perm(actor, "platform:users:view")
    require_perm(actor, "platform:users:activity")
    _private(response)
    _directory_user(user_id, company_id)
    if not persistent():
        return {"items": []}
    with platform_transaction() as session:
        events = session.execute(
            text("SELECT * FROM platform_company_user_activity(:id)"), {"id": user_id},
        ).mappings().all()
    return {"items": [dict(event) for event in events]}


class CompanyUserAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["activate", "deactivate", "revoke-sessions", "remove"]
    confirm: Literal[True]


@router.post("/users/{user_id}/actions")
def change_company_user(
    user_id: UUID, body: CompanyUserAction, actor: PlatformActorDep, request: Request, response: Response,
):
    require_perm(actor, "platform:users:view")
    require_perm(actor, "platform:users:manage")
    _private(response)
    if not persistent():
        raise HTTPException(503, "Company user management requires PostgreSQL.")
    with platform_transaction() as session:
        row = session.execute(
            text("SELECT * FROM platform_change_company_user(:id, :action)"),
            {"id": user_id, "action": body.action},
        ).mappings().one()
        if row["result"] == "NOT_FOUND":
            raise ResourceNotFoundError(resource="Company account")
        if row["result"] == "OWNER_TRANSFER_REQUIRED":
            raise ResourceConflictError("Transfer company ownership before deactivating or removing this owner.")
        if row["result"] == "PENDING_OR_SUSPENDED":
            raise ResourceConflictError("This account cannot be activated until registration is complete and the company is active.")
        record_platform_audit(
            session, actor_id=actor.id, actor_email=actor.email, actor_role=actor.role.value,
            action=f"platform.company_user.{body.action}", category="TEAM", target_type="company_user",
            target_id=str(user_id), target_label=row["email"], request=request,
            details={"company_id": str(row["company_id"]), "revoked_sessions": row["revoked_sessions"]},
        )
    return {"id": user_id, "revoked_sessions": row["revoked_sessions"]}


@router.get("/notifications")
def platform_notifications(actor: PlatformActorDep, response: Response):
    require_perm(actor, "platform:audit:view")
    _private(response)
    if not persistent():
        return {"items": [], "unread": 0}
    with platform_transaction() as session:
        unread = session.execute(text("""
            SELECT count(*) FROM platform_audit_logs a
            WHERE NOT EXISTS (
                SELECT 1 FROM platform_notification_reads r WHERE r.user_id = :viewer AND r.audit_id = a.id
            )
        """), {"viewer": actor.id}).scalar_one()
        items = session.execute(text("""
            SELECT a.id, a.category AS code, a.action AS title, a.target_label AS body,
                   r.audit_id IS NOT NULL AS read, a.created_at AS at
            FROM platform_audit_logs a
            LEFT JOIN platform_notification_reads r ON r.user_id = :viewer AND r.audit_id = a.id
            ORDER BY a.seq DESC LIMIT 20
        """), {"viewer": actor.id}).mappings().all()
    return {"items": [dict(item) for item in items], "unread": unread}


@router.post("/notifications/read-all", status_code=204)
@router.post("/notifications/{notification_id}/read", status_code=204)
def mark_platform_notifications_read(
    actor: PlatformActorDep, response: Response, notification_id: UUID | None = None,
):
    require_perm(actor, "platform:audit:view")
    _private(response)
    if persistent():
        with platform_transaction() as session:
            session.execute(text("""
                INSERT INTO platform_notification_reads (user_id, audit_id)
                SELECT :viewer, id FROM platform_audit_logs
                WHERE (CAST(:notification AS uuid) IS NULL OR id = :notification)
                ON CONFLICT DO NOTHING
            """), {"viewer": actor.id, "notification": notification_id})
    return Response(status_code=204, headers=PRIVATE_HEADERS)


# ==========================================
# 4. PLATFORM FINANCIAL ANALYTICS
# ==========================================


class BillingRecordInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    company_id: UUID
    billing_month: str = Field(pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")
    plan_name: str = Field(default="Enterprise", min_length=2, max_length=80)
    currency: str = Field(default="USD", pattern=r"^[A-Z]{3}$")
    billed_amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    collected_amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    allocated_cost: Decimal = Field(
        default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2
    )
    notes: str | None = Field(default=None, max_length=500)


def _period_key(month_str: str, period: str) -> tuple[str, str]:
    year_s, mon_s = month_str.split("-")
    mon = int(mon_s)
    if period == "year":
        return year_s, year_s
    if period == "quarter":
        q = (mon - 1) // 3 + 1
        key = f"{year_s}-Q{q}"
        return key, f"Q{q} {year_s}"
    return month_str, month_str


@router.get("/finance")
def platform_financial_analytics(
    actor: PlatformActorDep,
    response: Response,
    year: int | None = Query(None, ge=2000, le=2100),
    company_id: UUID | None = None,
    period: Literal["month", "quarter", "year"] = "month",
    currency: str | None = Query(None, pattern=r"^[A-Z]{3}$"),
):
    require_perm(actor, "platform:finance:view")
    _private(response)

    all_records = _load_billing_records()
    companies = _load_companies_data()

    available_currencies = sorted({r["currency"] for r in all_records})
    selected_currency = (
        currency
        if currency
        else (available_currencies[0] if available_currencies else "USD")
    )

    available_years = sorted(
        {int(r["billing_month"].split("-")[0]) for r in all_records},
        reverse=True,
    )

    # Yearly comparison across all years for the selected currency & optional company filter
    yearly_totals: dict[int, dict[str, Decimal]] = defaultdict(
        lambda: {
            "billed": Decimal("0.00"),
            "collected": Decimal("0.00"),
            "cost": Decimal("0.00"),
        }
    )
    for r in all_records:
        if r["currency"] != selected_currency:
            continue
        if company_id is not None and r["company_id"] != company_id:
            continue
        yr = int(r["billing_month"].split("-")[0])
        yearly_totals[yr]["billed"] += _d(r["billed_amount"])
        yearly_totals[yr]["collected"] += _d(r["collected_amount"])
        yearly_totals[yr]["cost"] += _d(r["allocated_cost"])

    yearly_comparison = []
    sorted_years = sorted(yearly_totals.keys())
    for idx, yr in enumerate(sorted_years):
        vals = yearly_totals[yr]
        billed = vals["billed"]
        collected = vals["collected"]
        cost = vals["cost"]
        prev_collected = (
            yearly_totals[sorted_years[idx - 1]]["collected"]
            if idx > 0
            else None
        )
        growth = (
            round(
                float(((collected - prev_collected) / prev_collected) * 100), 1
            )
            if prev_collected is not None and prev_collected > 0
            else None
        )
        yearly_comparison.append({
            "year": yr,
            "billed": _fmt_dec(billed),
            "collected": _fmt_dec(collected),
            "outstanding": _fmt_dec(billed - collected),
            "allocated_cost": _fmt_dec(cost),
            "operating_profit": _fmt_dec(collected - cost),
            "yoy_collected_growth_pct": growth,
        })

    # Filtered slice for current view
    filtered = [
        r
        for r in all_records
        if r["currency"] == selected_currency
        and (company_id is None or r["company_id"] == company_id)
        and (year is None or int(r["billing_month"].split("-")[0]) == year)
    ]

    total_billed = sum((_d(r["billed_amount"]) for r in filtered), Decimal("0.00"))
    total_collected = sum(
        (_d(r["collected_amount"]) for r in filtered), Decimal("0.00")
    )
    total_outstanding = total_billed - total_collected
    total_cost = sum((_d(r["allocated_cost"]) for r in filtered), Decimal("0.00"))
    operating_profit = total_collected - total_cost

    collection_rate = (
        round(float((total_collected / total_billed) * 100), 1)
        if total_billed > 0
        else 0.0
    )
    profit_margin = (
        round(float((operating_profit / total_collected) * 100), 1)
        if total_collected > 0
        else 0.0
    )

    # Period grouping (month | quarter | year)
    period_groups: dict[str, dict] = {}
    for r in filtered:
        pkey, plabel = _period_key(r["billing_month"], period)
        bucket = period_groups.setdefault(
            pkey,
            {
                "period_key": pkey,
                "label": plabel,
                "billed": Decimal("0.00"),
                "collected": Decimal("0.00"),
                "cost": Decimal("0.00"),
            },
        )
        bucket["billed"] += _d(r["billed_amount"])
        bucket["collected"] += _d(r["collected_amount"])
        bucket["cost"] += _d(r["allocated_cost"])

    period_breakdown = []
    for pkey in sorted(period_groups.keys()):
        b = period_groups[pkey]
        period_breakdown.append({
            "period_key": pkey,
            "label": b["label"],
            "billed": _fmt_dec(b["billed"]),
            "collected": _fmt_dec(b["collected"]),
            "outstanding": _fmt_dec(b["billed"] - b["collected"]),
            "allocated_cost": _fmt_dec(b["cost"]),
            "operating_profit": _fmt_dec(b["collected"] - b["cost"]),
        })

    # Company breakdown
    comp_groups: dict[UUID, dict] = {}
    for r in filtered:
        cid = r["company_id"]
        cg = comp_groups.setdefault(
            cid,
            {
                "company_id": cid,
                "company_name": r["company_name"],
                "company_status": r["company_status"],
                "plan_name": r["plan_name"],
                "billed": Decimal("0.00"),
                "collected": Decimal("0.00"),
                "cost": Decimal("0.00"),
                "months_billed": 0,
                "last_billing_month": r["billing_month"],
            },
        )
        cg["billed"] += _d(r["billed_amount"])
        cg["collected"] += _d(r["collected_amount"])
        cg["cost"] += _d(r["allocated_cost"])
        cg["months_billed"] += 1
        if r["billing_month"] > cg["last_billing_month"]:
            cg["last_billing_month"] = r["billing_month"]
            cg["plan_name"] = r["plan_name"]

    company_breakdown = []
    for cg in sorted(
        comp_groups.values(),
        key=lambda x: (x["collected"], x["billed"]),
        reverse=True,
    ):
        outstanding = cg["billed"] - cg["collected"]
        status_label = (
            "PAID"
            if cg["billed"] > 0 and outstanding == 0
            else ("PARTIAL" if cg["collected"] > 0 else "OUTSTANDING")
        )
        company_breakdown.append({
            "company_id": cg["company_id"],
            "company_name": cg["company_name"],
            "company_status": cg["company_status"],
            "plan_name": cg["plan_name"],
            "currency": selected_currency,
            "billed": _fmt_dec(cg["billed"]),
            "collected": _fmt_dec(cg["collected"]),
            "outstanding": _fmt_dec(outstanding),
            "allocated_cost": _fmt_dec(cg["cost"]),
            "operating_profit": _fmt_dec(cg["collected"] - cg["cost"]),
            "months_billed": cg["months_billed"],
            "last_billing_month": cg["last_billing_month"],
            "payment_status": status_label,
        })

    formatted_records = []
    for r in filtered[:100]:
        b = _d(r["billed_amount"])
        c = _d(r["collected_amount"])
        cost = _d(r["allocated_cost"])
        formatted_records.append({
            "id": r["id"],
            "company_id": r["company_id"],
            "company_name": r["company_name"],
            "billing_month": r["billing_month"],
            "plan_name": r["plan_name"],
            "currency": r["currency"],
            "billed_amount": _fmt_dec(b),
            "collected_amount": _fmt_dec(c),
            "outstanding_amount": _fmt_dec(b - c),
            "allocated_cost": _fmt_dec(cost),
            "operating_profit": _fmt_dec(c - cost),
            "payment_status": r["payment_status"],
            "notes": r.get("notes"),
            "updated_at": r["updated_at"],
        })

    return {
        "has_records": len(all_records) > 0,
        "currency": selected_currency,
        "available_currencies": available_currencies or ["USD"],
        "available_years": available_years,
        "companies": [
            {"company_id": c["company_id"], "name": c["name"]}
            for c in companies
        ],
        "summary": {
            "total_billed": _fmt_dec(total_billed),
            "total_collected": _fmt_dec(total_collected),
            "total_outstanding": _fmt_dec(total_outstanding),
            "total_allocated_cost": _fmt_dec(total_cost),
            "estimated_operating_profit": _fmt_dec(operating_profit),
            "collection_rate_pct": collection_rate,
            "profit_margin_pct": profit_margin,
            "records_count": len(filtered),
        },
        "period_breakdown": period_breakdown,
        "company_breakdown": company_breakdown,
        "yearly_comparison": list(reversed(yearly_comparison)),
        "records": formatted_records,
    }


@router.post("/finance/records", status_code=status.HTTP_201_CREATED)
def save_platform_billing_record(
    body: BillingRecordInput,
    actor: PlatformActorDep,
    request: Request,
    response: Response,
):
    require_perm(actor, "platform:finance:manage")
    _private(response)

    if body.collected_amount > body.billed_amount:
        raise HTTPException(
            422,
            "Collected amount cannot exceed the billed subscription amount.",
        )

    company = next(
        (c for c in _load_companies_data() if c["company_id"] == body.company_id),
        None,
    )
    if company is None:
        raise ResourceNotFoundError(resource="Company")

    billed = _d(body.billed_amount)
    collected = _d(body.collected_amount)
    cost = _d(body.allocated_cost)
    pstatus = (
        "WAIVED"
        if billed == 0
        else (
            "PAID"
            if collected >= billed
            else ("PARTIAL" if collected > 0 else "OUTSTANDING")
        )
    )

    if not persistent():
        with memory_platform_store.lock:
            existing_id = next(
                (
                    rid
                    for rid, rec in memory_platform_store.billing_records.items()
                    if rec["billed_company_id"] == body.company_id
                    and rec["billing_month"] == body.billing_month
                    and rec["currency"] == body.currency
                ),
                None,
            )
            rec_id = existing_id or uuid4()
            stamp = datetime.now(timezone.utc)
            record = {
                "id": rec_id,
                "billed_company_id": body.company_id,
                "billing_month": body.billing_month,
                "plan_name": body.plan_name,
                "currency": body.currency,
                "billed_amount": billed,
                "collected_amount": collected,
                "allocated_cost": cost,
                "payment_status": pstatus,
                "notes": body.notes,
                "recorded_by": actor.id,
                "created_at": stamp,
                "updated_at": stamp,
            }
            memory_platform_store.billing_records[rec_id] = record
        memory_platform_store.record_audit(
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            action="platform.billing.record_saved",
            category="BILLING",
            target_type="company",
            target_id=str(body.company_id),
            target_label=company["name"],
            details={
                "billing_month": body.billing_month,
                "currency": body.currency,
                "billed_amount": _fmt_dec(billed),
                "collected_amount": _fmt_dec(collected),
                "allocated_cost": _fmt_dec(cost),
            },
        )
        return {
            "id": rec_id,
            "company_id": body.company_id,
            "company_name": company["name"],
            "billing_month": body.billing_month,
            "plan_name": body.plan_name,
            "currency": body.currency,
            "billed_amount": _fmt_dec(billed),
            "collected_amount": _fmt_dec(collected),
            "outstanding_amount": _fmt_dec(billed - collected),
            "allocated_cost": _fmt_dec(cost),
            "operating_profit": _fmt_dec(collected - cost),
            "payment_status": pstatus,
        }

    with platform_transaction() as session:
        row = session.execute(
            text("""
                INSERT INTO platform_billing_records (
                    billed_company_id,
                    billing_month,
                    plan_name,
                    currency,
                    billed_amount,
                    collected_amount,
                    allocated_cost,
                    notes,
                    recorded_by
                )
                VALUES (
                    :cid,
                    :month,
                    :plan,
                    :currency,
                    :billed,
                    :collected,
                    :cost,
                    :notes,
                    :actor
                )
                ON CONFLICT (billed_company_id, billing_month, currency)
                DO UPDATE SET
                    plan_name = EXCLUDED.plan_name,
                    billed_amount = EXCLUDED.billed_amount,
                    collected_amount = EXCLUDED.collected_amount,
                    allocated_cost = EXCLUDED.allocated_cost,
                    notes = EXCLUDED.notes,
                    recorded_by = EXCLUDED.recorded_by,
                    updated_at = clock_timestamp()
                RETURNING id, payment_status, updated_at
            """),
            {
                "cid": body.company_id,
                "month": body.billing_month,
                "plan": body.plan_name,
                "currency": body.currency,
                "billed": billed,
                "collected": collected,
                "cost": cost,
                "notes": body.notes,
                "actor": actor.id,
            },
        ).mappings().one()

        record_platform_audit(
            session,
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            action="platform.billing.record_saved",
            category="BILLING",
            target_type="company",
            target_id=str(body.company_id),
            target_label=company["name"],
            outcome="SUCCESS",
            request=request,
            details={
                "record_id": str(row["id"]),
                "billing_month": body.billing_month,
                "currency": body.currency,
                "billed_amount": _fmt_dec(billed),
                "collected_amount": _fmt_dec(collected),
                "allocated_cost": _fmt_dec(cost),
            },
        )

    return {
        "id": row["id"],
        "company_id": body.company_id,
        "company_name": company["name"],
        "billing_month": body.billing_month,
        "plan_name": body.plan_name,
        "currency": body.currency,
        "billed_amount": _fmt_dec(billed),
        "collected_amount": _fmt_dec(collected),
        "outstanding_amount": _fmt_dec(billed - collected),
        "allocated_cost": _fmt_dec(cost),
        "operating_profit": _fmt_dec(collected - cost),
        "payment_status": row["payment_status"],
        "updated_at": row["updated_at"],
    }


# ==========================================
# 5. AI & USAGE ANALYTICS (AGGREGATE ONLY)
# ==========================================


@router.get("/analytics")
def platform_ai_usage_analytics(
    actor: PlatformActorDep,
    response: Response,
    company_id: UUID | None = None,
):
    require_perm(actor, "platform:analytics:view")
    _private(response)

    all_companies = _load_companies_data()
    selected_companies = [
        c
        for c in all_companies
        if company_id is None or c["company_id"] == company_id
    ]
    health = _load_operational_health()

    total_docs = sum(int(c["total_documents"]) for c in selected_companies)
    approved_docs = sum(int(c["approved_documents"]) for c in selected_companies)
    pending_docs = sum(
        int(c["pending_review_documents"]) for c in selected_companies
    )
    processing_docs = sum(
        int(c["processing_documents"]) for c in selected_companies
    )
    failed_docs = sum(int(c["failed_documents"]) for c in selected_companies)

    ai_succ = sum(int(c["extraction_success_runs"]) for c in selected_companies)
    ai_part = sum(int(c["extraction_partial_runs"]) for c in selected_companies)
    ai_fail = sum(int(c["extraction_failed_runs"]) for c in selected_companies)
    ai_total = ai_succ + ai_part + ai_fail

    if not persistent():
        monthly_series = []
        ai_methods = []
    else:
        with platform_transaction() as session:
            m_rows = session.execute(
                text("SELECT * FROM platform_usage_monthly_stats(:cid)"),
                {"cid": company_id},
            ).mappings().all()
            method_rows = session.execute(
                text("SELECT * FROM platform_ai_method_stats(:cid)"),
                {"cid": company_id},
            ).mappings().all()

        agg_months: dict[str, dict] = {}
        for r in m_rows:
            mk = r["month_key"]
            b = agg_months.setdefault(
                mk,
                {
                    "month_key": mk,
                    "uploaded_documents": 0,
                    "approved_documents": 0,
                    "rejected_documents": 0,
                    "failed_documents": 0,
                    "ai_success_runs": 0,
                    "ai_partial_runs": 0,
                    "ai_failed_runs": 0,
                },
            )
            b["uploaded_documents"] += int(r["uploaded_documents"])
            b["approved_documents"] += int(r["approved_documents"])
            b["rejected_documents"] += int(r["rejected_documents"])
            b["failed_documents"] += int(r["failed_documents"])
            b["ai_success_runs"] += int(r["ai_success_runs"])
            b["ai_partial_runs"] += int(r["ai_partial_runs"])
            b["ai_failed_runs"] += int(r["ai_failed_runs"])

        monthly_series = [agg_months[k] for k in sorted(agg_months.keys())]
        ai_methods = [
            {
                "method": r["method"],
                "field_count": int(r["field_count"]),
                "avg_confidence": float(r["avg_confidence"]),
            }
            for r in method_rows
        ]

    company_usage = []
    for c in sorted(
        selected_companies,
        key=lambda x: int(x["total_documents"]),
        reverse=True,
    ):
        runs = (
            int(c["extraction_success_runs"])
            + int(c["extraction_partial_runs"])
            + int(c["extraction_failed_runs"])
        )
        rate = (
            round(
                (
                    (
                        int(c["extraction_success_runs"])
                        + int(c["extraction_partial_runs"])
                    )
                    / runs
                )
                * 100,
                1,
            )
            if runs > 0
            else 0.0
        )
        company_usage.append({
            "company_id": c["company_id"],
            "company_name": c["name"],
            "status": c["status"],
            "total_users": int(c["total_users"]),
            "total_documents": int(c["total_documents"]),
            "approved_documents": int(c["approved_documents"]),
            "pending_review_documents": int(c["pending_review_documents"]),
            "failed_documents": int(c["failed_documents"]),
            "ai_success_runs": int(c["extraction_success_runs"]),
            "ai_partial_runs": int(c["extraction_partial_runs"]),
            "ai_failed_runs": int(c["extraction_failed_runs"]),
            "ai_success_rate_pct": rate,
        })

    return {
        "companies": [
            {"company_id": c["company_id"], "name": c["name"]}
            for c in all_companies
        ],
        "summary": {
            "total_documents": total_docs,
            "approved_documents": approved_docs,
            "pending_review_documents": pending_docs,
            "processing_documents": processing_docs,
            "failed_documents": failed_docs,
            "total_ai_runs": ai_total,
            "ai_success_runs": ai_succ,
            "ai_partial_runs": ai_part,
            "ai_failed_runs": ai_fail,
            "ai_success_rate_pct": (
                round(((ai_succ + ai_part) / ai_total) * 100, 1)
                if ai_total > 0
                else 0.0
            ),
        },
        "monthly_series": monthly_series,
        "company_usage": company_usage,
        "ai_methods": ai_methods,
        "queue_health": {
            "queued_jobs": int(health["queued_jobs"]),
            "running_jobs": int(health["running_jobs"]),
            "succeeded_jobs": int(health["succeeded_jobs"]),
            "failed_jobs": int(health["failed_jobs"]),
            "dead_jobs": int(health["dead_jobs"]),
            "oldest_queued_seconds": round(
                float(health["oldest_queued_seconds"]), 1
            ),
        },
    }


# ==========================================
# 6. ADMINISTRATIVE AUDIT LOGS
# ==========================================


@router.get("/audit-logs")
def list_platform_audit_logs(
    actor: PlatformActorDep,
    response: Response,
    category: Literal[
        "ALL",
        "SECURITY",
        "COMPANIES",
        "MONITORING",
        "BILLING",
        "SETTINGS",
        "TEAM",
        "OTHER",
    ] = "ALL",
    outcome: Literal["ALL", "SUCCESS", "DENIED", "FAILED"] = "ALL",
    search: str = Query("", max_length=150),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
):
    require_perm(actor, "platform:audit:view")
    _private(response)

    if not persistent():
        with memory_platform_store.lock:
            logs = list(reversed(memory_platform_store.audit_logs))
        counts = {
            "ALL": len(logs),
            "SECURITY": 0,
            "COMPANIES": 0,
            "MONITORING": 0,
            "BILLING": 0,
            "SETTINGS": 0,
            "TEAM": 0,
            "OTHER": 0,
        }
        for item in logs:
            cat = item.get("category", "OTHER")
            counts[cat] = counts.get(cat, 0) + 1
        q = search.strip().casefold()
        filtered = [
            item
            for item in logs
            if (category == "ALL" or item.get("category") == category)
            and (outcome == "ALL" or item.get("outcome") == outcome)
            and (
                not q
                or q
                in f"{item.get('action')} {item.get('actor_email')} {item.get('target_label')}".casefold()
            )
        ]
        offset = (page - 1) * page_size
        return {
            "items": filtered[offset : offset + page_size],
            "total": len(filtered),
            "page": page,
            "page_size": page_size,
            "category_counts": counts,
        }

    q = f"%{search.strip()}%" if search.strip() else None
    offset = (page - 1) * page_size

    with platform_transaction() as session:
        cat_rows = session.execute(
            text("""
                SELECT category, count(*) AS cnt
                FROM platform_audit_logs
                GROUP BY category
            """)
        ).mappings().all()
        counts = {
            "ALL": 0,
            "SECURITY": 0,
            "COMPANIES": 0,
            "MONITORING": 0,
            "BILLING": 0,
            "SETTINGS": 0,
            "TEAM": 0,
            "OTHER": 0,
        }
        for r in cat_rows:
            counts[r["category"]] = int(r["cnt"])
            counts["ALL"] += int(r["cnt"])

        where_params = {
            "category": None if category == "ALL" else category,
            "outcome": None if outcome == "ALL" else outcome,
            "q": q,
            "limit": page_size,
            "offset": offset,
        }
        total = session.execute(
            text("""
                SELECT count(*)
                FROM platform_audit_logs
                WHERE (CAST(:category AS text) IS NULL OR category = :category)
                  AND (CAST(:outcome AS text) IS NULL OR outcome = :outcome)
                  AND (
                    CAST(:q AS text) IS NULL
                    OR action ILIKE :q
                    OR COALESCE(actor_email, '') ILIKE :q
                    OR COALESCE(target_label, '') ILIKE :q
                    OR COALESCE(target_id, '') ILIKE :q
                  )
            """),
            where_params,
        ).scalar_one()

        rows = session.execute(
            text("""
                SELECT
                    id,
                    seq,
                    actor_user_id,
                    actor_email,
                    actor_role,
                    action,
                    category,
                    target_type,
                    target_id,
                    target_label,
                    outcome,
                    host(ip_address) AS ip_address,
                    details,
                    created_at,
                    row_hash
                FROM platform_audit_logs
                WHERE (CAST(:category AS text) IS NULL OR category = :category)
                  AND (CAST(:outcome AS text) IS NULL OR outcome = :outcome)
                  AND (
                    CAST(:q AS text) IS NULL
                    OR action ILIKE :q
                    OR COALESCE(actor_email, '') ILIKE :q
                    OR COALESCE(target_label, '') ILIKE :q
                    OR COALESCE(target_id, '') ILIKE :q
                  )
                ORDER BY created_at DESC, seq DESC
                LIMIT :limit OFFSET :offset
            """),
            where_params,
        ).mappings().all()

    return {
        "items": [dict(r) for r in rows],
        "total": int(total),
        "page": page,
        "page_size": page_size,
        "category_counts": counts,
    }


@router.get("/audit-logs/verify")
def verify_platform_audit_integrity(
    actor: PlatformActorDep,
    response: Response,
):
    require_perm(actor, "platform:audit:view")
    _private(response)

    if not persistent():
        with memory_platform_store.lock:
            checked = len(memory_platform_store.audit_logs)
        return {"is_valid": True, "broken_at_id": None, "checked_rows": checked}

    with platform_transaction() as session:
        row = session.execute(
            text("SELECT * FROM verify_platform_audit_chain()")
        ).mappings().one()
        return {
            "is_valid": bool(row["is_valid"]),
            "broken_at_id": row["broken_at_id"],
            "checked_rows": int(row["checked_rows"]),
        }


# ==========================================
# 7. PLATFORM SETTINGS, PROFILE & 5 MB AVATAR
# ==========================================


class PlatformProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    theme_preference: Literal["LIGHT", "DARK", "SYSTEM"] | None = None


class PlatformSettingsUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    platform_name: str = Field(min_length=2, max_length=120)
    support_email: EmailStr
    allow_public_registration: bool
    default_trial_plan: str = Field(min_length=2, max_length=60)
    audit_retention_days: int = Field(ge=30, le=3650)
    session_idle_minutes: int = Field(ge=5, le=30)


@router.get("/profile")
def get_platform_profile(actor: PlatformActorDep, response: Response):
    _private(response)
    return {
        "id": actor.id,
        "full_name": actor.full_name,
        "email": actor.email,
        "role": actor.role.value,
        "account_scope": "platform",
        "permissions": list(actor.effective_permissions),
        "theme_preference": actor.theme_preference,
        "has_avatar": actor.has_avatar,
        "mfa_enabled": True,
        "mfa_mandatory": True,
    }


@router.patch("/profile")
def update_platform_profile(
    body: PlatformProfileUpdateRequest,
    actor: PlatformActorDep,
    request: Request,
    response: Response,
):
    _private(response)
    if body.full_name is None and body.theme_preference is None:
        raise HTTPException(422, "Provide at least one profile field to update.")

    next_name = body.full_name if body.full_name is not None else actor.full_name
    next_theme = (
        body.theme_preference
        if body.theme_preference is not None
        else actor.theme_preference
    )

    if not persistent():
        with memory_platform_store.lock:
            user = memory_platform_store.users[actor.id]
            user.full_name = next_name
            user.theme_preference = next_theme
            user.updated_at = datetime.now(timezone.utc)
            has_avatar = user.avatar_bytes is not None
        memory_platform_store.record_audit(
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            action="platform.profile.updated",
            category="SETTINGS",
            target_type="platform_user",
            target_id=str(actor.id),
            target_label=actor.email,
        )
    else:
        with platform_transaction() as session:
            session.execute(
                text("""
                    UPDATE platform_users
                    SET full_name = :name,
                        theme_preference = :theme
                    WHERE id = :id
                """),
                {"id": actor.id, "name": next_name, "theme": next_theme},
            )
            has_avatar = session.execute(
                text("""
                    SELECT EXISTS(
                        SELECT 1
                        FROM platform_user_avatars
                        WHERE user_id = :id
                    )
                """),
                {"id": actor.id},
            ).scalar_one()
            record_platform_audit(
                session,
                actor_id=actor.id,
                actor_email=actor.email,
                actor_role=actor.role.value,
                action="platform.profile.updated",
                category="SETTINGS",
                target_type="platform_user",
                target_id=str(actor.id),
                target_label=actor.email,
                outcome="SUCCESS",
                request=request,
            )

    return {
        "id": actor.id,
        "full_name": next_name,
        "email": actor.email,
        "role": actor.role.value,
        "account_scope": "platform",
        "permissions": list(actor.effective_permissions),
        "theme_preference": next_theme,
        "has_avatar": bool(has_avatar),
        "mfa_enabled": True,
        "mfa_mandatory": True,
    }


@router.get("/profile/avatar", response_class=Response)
def get_platform_avatar(actor: PlatformActorDep):
    if not persistent():
        with memory_platform_store.lock:
            user = memory_platform_store.users.get(actor.id)
            data = user.avatar_bytes if user else None
        if not data:
            raise HTTPException(404, "Profile avatar not found.")
        return Response(data, media_type="image/png", headers=PRIVATE_HEADERS)

    with platform_transaction() as session:
        image = session.execute(
            text("""
                SELECT image_data
                FROM platform_user_avatars
                WHERE user_id = :id
            """),
            {"id": actor.id},
        ).scalar_one_or_none()
        if image is None:
            raise HTTPException(404, "Profile avatar not found.")
        data = bytes(image)

    return Response(data, media_type="image/png", headers=PRIVATE_HEADERS)


@router.post("/profile/avatar", status_code=204, response_class=Response)
def upload_platform_avatar(
    actor: PlatformActorDep,
    request: Request,
    file: Annotated[UploadFile, File()],
):
    raw = file.file.read(AVATAR_MAX_BYTES + 1)
    normalized = normalize_platform_avatar(raw, file.content_type)

    if not persistent():
        with memory_platform_store.lock:
            memory_platform_store.users[actor.id].avatar_bytes = normalized
        memory_platform_store.record_audit(
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            action="platform.profile.avatar_uploaded",
            category="SETTINGS",
            target_type="platform_user",
            target_id=str(actor.id),
            target_label=actor.email,
        )
        return Response(status_code=204, headers=PRIVATE_HEADERS)

    with platform_transaction() as session:
        session.execute(
            text("""
                INSERT INTO platform_user_avatars (user_id, image_data)
                VALUES (:id, :image)
                ON CONFLICT (user_id)
                DO UPDATE SET
                    image_data = EXCLUDED.image_data,
                    updated_at = clock_timestamp()
            """),
            {"id": actor.id, "image": normalized},
        )
        record_platform_audit(
            session,
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            action="platform.profile.avatar_uploaded",
            category="SETTINGS",
            target_type="platform_user",
            target_id=str(actor.id),
            target_label=actor.email,
            outcome="SUCCESS",
            request=request,
            details={"size_bytes": len(normalized)},
        )

    return Response(status_code=204, headers=PRIVATE_HEADERS)


@router.delete("/profile/avatar", status_code=204, response_class=Response)
def delete_platform_avatar(actor: PlatformActorDep, request: Request):
    if not persistent():
        with memory_platform_store.lock:
            memory_platform_store.users[actor.id].avatar_bytes = None
        memory_platform_store.record_audit(
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            action="platform.profile.avatar_removed",
            category="SETTINGS",
            target_type="platform_user",
            target_id=str(actor.id),
            target_label=actor.email,
        )
        return Response(status_code=204, headers=PRIVATE_HEADERS)

    with platform_transaction() as session:
        session.execute(
            text("DELETE FROM platform_user_avatars WHERE user_id = :id"),
            {"id": actor.id},
        )
        record_platform_audit(
            session,
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            action="platform.profile.avatar_removed",
            category="SETTINGS",
            target_type="platform_user",
            target_id=str(actor.id),
            target_label=actor.email,
            outcome="SUCCESS",
            request=request,
        )

    return Response(status_code=204, headers=PRIVATE_HEADERS)


@router.get("/settings")
def get_platform_settings(actor: PlatformActorDep, response: Response):
    require_super_admin(actor)
    _private(response)

    if not persistent():
        with memory_platform_store.lock:
            return dict(memory_platform_store.settings)

    with platform_transaction() as session:
        row = session.execute(
            text("""
                SELECT
                    platform_name,
                    support_email,
                    allow_public_registration,
                    default_trial_plan,
                    audit_retention_days,
                    session_idle_minutes,
                    updated_at
                FROM platform_settings
                WHERE id = TRUE
            """)
        ).mappings().one()
        return dict(row)


@router.patch("/settings")
def update_platform_settings(
    body: PlatformSettingsUpdateRequest,
    actor: PlatformActorDep,
    request: Request,
    response: Response,
):
    require_super_admin(actor)
    _private(response)

    payload = {
        "platform_name": body.platform_name,
        "support_email": str(body.support_email).lower(),
        "allow_public_registration": body.allow_public_registration,
        "default_trial_plan": body.default_trial_plan,
        "audit_retention_days": body.audit_retention_days,
        "session_idle_minutes": body.session_idle_minutes,
    }

    if not persistent():
        with memory_platform_store.lock:
            memory_platform_store.settings.update(
                **payload,
                updated_at=datetime.now(timezone.utc),
            )
            saved = dict(memory_platform_store.settings)
        memory_platform_store.record_audit(
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            action="platform.settings.updated",
            category="SETTINGS",
            target_type="platform_settings",
            target_id="global",
            details=payload,
        )
        return saved

    with platform_transaction() as session:
        row = session.execute(
            text("""
                UPDATE platform_settings
                SET platform_name = :platform_name,
                    support_email = :support_email,
                    allow_public_registration = :allow_public_registration,
                    default_trial_plan = :default_trial_plan,
                    audit_retention_days = :audit_retention_days,
                    session_idle_minutes = :session_idle_minutes,
                    updated_by = :actor,
                    updated_at = clock_timestamp()
                WHERE id = TRUE
                RETURNING
                    platform_name,
                    support_email,
                    allow_public_registration,
                    default_trial_plan,
                    audit_retention_days,
                    session_idle_minutes,
                    updated_at
            """),
            {**payload, "actor": actor.id},
        ).mappings().one()
        record_platform_audit(
            session,
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            action="platform.settings.updated",
            category="SETTINGS",
            target_type="platform_settings",
            target_id="global",
            outcome="SUCCESS",
            request=request,
            details=payload,
        )
        return dict(row)


# ==========================================
# 8. PLATFORM TEAM MANAGEMENT (SUPER_ADMIN ONLY)
# ==========================================


class PlatformStaffCreateRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        hide_input_in_errors=True,
    )

    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    temporary_password: SecretStr
    permissions: list[str] = Field(default_factory=list)
    require_password_change: bool = True

    @field_validator("email")
    @classmethod
    def _norm_email(cls, v: EmailStr) -> str:
        return str(v).strip().lower()

    @field_validator("temporary_password")
    @classmethod
    def _pw_policy(cls, v: SecretStr, info) -> SecretStr:
        return validate_password_value(v, email=info.data.get("email"))

    @field_validator("permissions")
    @classmethod
    def _check_perms(cls, v: list[str]) -> list[str]:
        return normalize_platform_permissions(v)


class PlatformStaffUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    email: EmailStr | None = None
    permissions: list[str] | None = None

    @field_validator("permissions")
    @classmethod
    def _check_perms(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        return normalize_platform_permissions(v)


class PlatformStaffStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool


class PlatformStaffPasswordResetRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        hide_input_in_errors=True,
    )

    temporary_password: SecretStr
    reset_mfa: bool = False

    @field_validator("temporary_password")
    @classmethod
    def _pw_policy(cls, v: SecretStr) -> SecretStr:
        return validate_password_value(v)


@router.get("/permissions/catalog")
def list_platform_permission_catalog(
    actor: PlatformActorDep,
    response: Response,
):
    require_super_admin(actor)
    _private(response)
    return {
        "items": [
            {
                "key": "platform:overview:view",
                "label": "View platform dashboard",
                "description": "View aggregate KPIs, company growth, queue health, and recent activity.",
            },
            {
                "key": "platform:companies:view",
                "label": "View registered companies",
                "description": "Inspect company directory, company profiles, member lists, and billing history.",
            },
            {
                "key": "platform:companies:manage_status",
                "label": "Manage company status",
                "description": "Activate, suspend, or reactivate registered companies with confirmation.",
            },
            {
                "key": "platform:users:view",
                "label": "View platform user directory",
                "description": "Browse company users and view account details.",
            },
            {
                "key": "platform:users:activity",
                "label": "View company user activity",
                "description": "View sign-in and account events. Requires user directory access.",
            },
            {
                "key": "platform:users:manage",
                "label": "Manage company users",
                "description": "Change account status, revoke sessions, and remove eligible users. Requires user directory access.",
            },
            {
                "key": "platform:finance:view",
                "label": "View platform financial analytics",
                "description": "View subscription billing, collections, allocated costs, and operating profit.",
            },
            {
                "key": "platform:finance:manage",
                "label": "Manage platform billing records",
                "description": "Record and update platform subscription billing entries.",
            },
            {
                "key": "platform:analytics:view",
                "label": "View AI & usage analytics",
                "description": "Inspect aggregate document volume, AI extraction outcomes, and queue metrics.",
            },
            {
                "key": "platform:audit:view",
                "label": "View permitted audit logs",
                "description": "View and verify administrative platform audit logs.",
            },
        ]
    }


@router.get("/staff")
def list_platform_staff(actor: PlatformActorDep, response: Response):
    require_super_admin(actor)
    _private(response)

    if not persistent():
        with memory_platform_store.lock:
            items = [
                {
                    "id": u.id,
                    "full_name": u.full_name,
                    "email": u.email,
                    "role": u.role.value,
                    "permissions": (
                        sorted(PLATFORM_SELECTABLE_PERMISSIONS)
                        if u.role == PlatformRole.SUPER_ADMIN
                        else list(u.permissions)
                    ),
                    "is_active": u.is_active,
                    "mfa_enabled": u.mfa_enabled,
                    "must_change_password": u.must_change_password,
                    "has_avatar": u.avatar_bytes is not None,
                    "last_login_at": u.last_login_at,
                    "created_at": u.created_at,
                }
                for u in memory_platform_store.users.values()
            ]
        items.sort(
            key=lambda r: (r["role"] != "SUPER_ADMIN", str(r["email"]))
        )
        return {"items": items, "total": len(items)}

    with platform_transaction() as session:
        rows = session.execute(
            text("""
                SELECT
                    p.id,
                    p.full_name,
                    p.email,
                    p.role,
                    p.permissions,
                    p.is_active,
                    p.mfa_enabled,
                    p.must_change_password,
                    EXISTS(
                        SELECT 1
                        FROM platform_user_avatars a
                        WHERE a.user_id = p.id
                    ) AS has_avatar,
                    p.last_login_at,
                    p.created_at
                FROM platform_users p
                ORDER BY (p.role <> 'SUPER_ADMIN') ASC, p.created_at ASC
            """)
        ).mappings().all()

    items = []
    for r in rows:
        d = dict(r)
        if d["role"] == "SUPER_ADMIN":
            d["permissions"] = sorted(PLATFORM_SELECTABLE_PERMISSIONS)
        items.append(d)
    return {"items": items, "total": len(items)}


@router.post("/staff", status_code=status.HTTP_201_CREATED)
def create_platform_staff(
    body: PlatformStaffCreateRequest,
    actor: PlatformActorDep,
    request: Request,
    response: Response,
):
    require_super_admin(actor)
    _private(response)

    email = str(body.email).strip().lower()
    pw_hash = hash_password(body.temporary_password.get_secret_value())
    perms = normalize_platform_permissions(body.permissions)

    if not persistent():
        repo = get_fake_auth_repository()
        if repo.find_user_by_email(email) is not None:
            raise ResourceConflictError(
                "Email address is already registered to a company account."
            )
        with memory_platform_store.lock:
            if memory_platform_store.find_by_email(email) is not None:
                raise ResourceConflictError("Email address is already registered.")
            staff_id = uuid4()
            staff = MemoryPlatformUser(
                id=staff_id,
                email=email,
                full_name=body.full_name,
                password_hash=pw_hash,
                role=PlatformRole.PLATFORM_STAFF,
                permissions=perms,
                is_active=True,
                mfa_enabled=False,
                must_change_password=body.require_password_change,
                created_by=actor.id,
            )
            memory_platform_store.users[staff_id] = staff
        memory_platform_store.record_audit(
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            action="platform.staff.created",
            category="TEAM",
            target_type="platform_user",
            target_id=str(staff_id),
            target_label=email,
            details={"permissions": perms},
        )
        return {
            "id": staff_id,
            "full_name": staff.full_name,
            "email": staff.email,
            "role": staff.role.value,
            "permissions": perms,
            "is_active": True,
            "mfa_enabled": False,
            "must_change_password": staff.must_change_password,
            "created_at": staff.created_at,
        }

    try:
        with platform_transaction() as session:
            row = session.execute(
                text("""
                    INSERT INTO platform_users (
                        email,
                        full_name,
                        password_hash,
                        role,
                        permissions,
                        is_active,
                        mfa_enabled,
                        must_change_password,
                        created_by
                    )
                    VALUES (
                        :email,
                        :full_name,
                        :password_hash,
                        'PLATFORM_STAFF',
                        :permissions,
                        TRUE,
                        FALSE,
                        :must_change,
                        :actor
                    )
                    RETURNING
                        id,
                        full_name,
                        email,
                        role,
                        permissions,
                        is_active,
                        mfa_enabled,
                        must_change_password,
                        created_at
                """),
                {
                    "email": email,
                    "full_name": body.full_name,
                    "password_hash": pw_hash,
                    "permissions": perms,
                    "must_change": body.require_password_change,
                    "actor": actor.id,
                },
            ).mappings().one()

            record_platform_audit(
                session,
                actor_id=actor.id,
                actor_email=actor.email,
                actor_role=actor.role.value,
                action="platform.staff.created",
                category="TEAM",
                target_type="platform_user",
                target_id=str(row["id"]),
                target_label=row["email"],
                outcome="SUCCESS",
                request=request,
                details={
                    "permissions": perms,
                    "must_change_password": body.require_password_change,
                },
            )
            return dict(row)
    except IntegrityError as exc:
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise ResourceConflictError(
                "Email address is already registered."
            ) from None
        raise


@router.patch("/staff/{staff_id}")
def update_platform_staff(
    staff_id: UUID,
    body: PlatformStaffUpdateRequest,
    actor: PlatformActorDep,
    request: Request,
    response: Response,
):
    require_super_admin(actor)
    _private(response)

    if body.full_name is None and body.permissions is None and body.email is None:
        raise HTTPException(422, "Provide a name, email or permissions to update.")
    email = str(body.email).strip().lower() if body.email is not None else None

    if not persistent():
        with memory_platform_store.lock:
            target = memory_platform_store.users.get(staff_id)
            if target is None:
                raise ResourceNotFoundError(resource="Platform staff account")
            if target.role == PlatformRole.SUPER_ADMIN:
                raise PermissionDeniedError(
                    "Super Admin permissions cannot be modified through staff controls."
                )
            if email is not None and email != target.email:
                if target.mfa_enabled or target.last_login_at:
                    raise ResourceConflictError("Email can only be corrected before the first verified sign-in.")
                if (memory_platform_store.find_by_email(email) is not None
                        or get_fake_auth_repository().find_user_by_email(email) is not None):
                    raise ResourceConflictError("Email address is already registered.")
                target.email = email
                for challenge in memory_platform_store.challenges.values():
                    if challenge.user_id == staff_id and challenge.consumed_at is None:
                        challenge.consumed_at = datetime.now(timezone.utc)
            if body.full_name is not None:
                target.full_name = body.full_name
            if body.permissions is not None:
                target.permissions = list(body.permissions)
            target.updated_at = datetime.now(timezone.utc)
        memory_platform_store.record_audit(
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            action="platform.staff.updated",
            category="TEAM",
            target_type="platform_user",
            target_id=str(staff_id),
            target_label=target.email,
            details={"permissions": target.permissions},
        )
        return {
            "id": target.id,
            "full_name": target.full_name,
            "email": target.email,
            "role": target.role.value,
            "permissions": list(target.permissions),
            "is_active": target.is_active,
            "mfa_enabled": target.mfa_enabled,
            "must_change_password": target.must_change_password,
        }

    with platform_transaction() as session:
        target = session.execute(
            text("SELECT * FROM platform_users WHERE id = :id FOR UPDATE"),
            {"id": staff_id},
        ).mappings().one_or_none()
        if target is None:
            raise ResourceNotFoundError(resource="Platform staff account")
        if target["role"] == "SUPER_ADMIN":
            raise PermissionDeniedError(
                "Super Admin permissions cannot be modified through staff controls."
            )

        next_name = (
            body.full_name if body.full_name is not None else target["full_name"]
        )
        next_perms = (
            body.permissions
            if body.permissions is not None
            else list(target["permissions"] or [])
        )
        email_changed = email is not None and email != target["email"]
        if email_changed:
            if target["mfa_enabled"] or target["last_login_at"]:
                raise ResourceConflictError("Email can only be corrected before the first verified sign-in.")
            try:
                with session.begin_nested():
                    session.execute(text("UPDATE platform_users SET email = :email WHERE id = :id"),
                                    {"id": staff_id, "email": email})
            except IntegrityError as exc:
                if getattr(exc.orig, "sqlstate", None) == "23505":
                    raise ResourceConflictError("Email address is already registered.") from None
                raise
            session.execute(text("""
                UPDATE platform_mfa_challenges
                SET consumed_at = clock_timestamp(), pending_secret_encrypted = NULL
                WHERE user_id = :id AND consumed_at IS NULL
            """), {"id": staff_id})

        row = session.execute(
            text("""
                UPDATE platform_users
                SET full_name = :name,
                    permissions = :perms
                WHERE id = :id
                RETURNING
                    id,
                    full_name,
                    email,
                    role,
                    permissions,
                    is_active,
                    mfa_enabled,
                    must_change_password,
                    last_login_at,
                    created_at
            """),
            {"id": staff_id, "name": next_name, "perms": next_perms},
        ).mappings().one()

        record_platform_audit(
            session,
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            action="platform.staff.email_corrected" if email_changed else "platform.staff.permissions_updated",
            category="TEAM",
            target_type="platform_user",
            target_id=str(staff_id),
            target_label=target["email"],
            outcome="SUCCESS",
            request=request,
            details={
                "previous_permissions": list(target["permissions"] or []),
                "new_permissions": next_perms,
                **({"previous_email": target["email"], "new_email": email} if email_changed else {}),
            },
        )
        return dict(row)


@router.post("/staff/{staff_id}/status")
def set_platform_staff_status(
    staff_id: UUID,
    body: PlatformStaffStatusRequest,
    actor: PlatformActorDep,
    request: Request,
    response: Response,
):
    require_super_admin(actor)
    _private(response)

    if staff_id == actor.id:
        raise PermissionDeniedError("The Super Admin cannot suspend their own account.")

    action_name = (
        "platform.staff.activated" if body.is_active else "platform.staff.suspended"
    )

    if not persistent():
        with memory_platform_store.lock:
            target = memory_platform_store.users.get(staff_id)
            if target is None:
                raise ResourceNotFoundError(resource="Platform staff account")
            if target.role == PlatformRole.SUPER_ADMIN:
                raise PermissionDeniedError("Super Admin cannot be suspended.")
            target.is_active = body.is_active
            if not body.is_active:
                for s in memory_platform_store.sessions.values():
                    if s.user_id == staff_id and s.revoked_at is None:
                        s.revoked_at = datetime.now(timezone.utc)
                        s.revoked_reason = "staff_suspended"
        memory_platform_store.record_audit(
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            action=action_name,
            category="TEAM",
            target_type="platform_user",
            target_id=str(staff_id),
            target_label=target.email,
        )
        return {"id": staff_id, "is_active": body.is_active}

    with platform_transaction() as session:
        target = session.execute(
            text("SELECT * FROM platform_users WHERE id = :id FOR UPDATE"),
            {"id": staff_id},
        ).mappings().one_or_none()
        if target is None:
            raise ResourceNotFoundError(resource="Platform staff account")
        if target["role"] == "SUPER_ADMIN":
            raise PermissionDeniedError("Super Admin cannot be suspended.")

        session.execute(
            text("""
                UPDATE platform_users
                SET is_active = :active
                WHERE id = :id
            """),
            {"id": staff_id, "active": body.is_active},
        )
        revoked = 0
        if not body.is_active:
            revoked = session.execute(
                text("""
                    UPDATE platform_sessions
                    SET revoked_at = GREATEST(clock_timestamp(), created_at),
                        revoked_reason = 'staff_suspended'
                    WHERE user_id = :id
                      AND revoked_at IS NULL
                """),
                {"id": staff_id},
            ).rowcount

        record_platform_audit(
            session,
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            action=action_name,
            category="TEAM",
            target_type="platform_user",
            target_id=str(staff_id),
            target_label=target["email"],
            outcome="SUCCESS",
            request=request,
            details={"is_active": body.is_active, "revoked_sessions": revoked},
        )

    return {"id": staff_id, "is_active": body.is_active}


@router.post("/staff/{staff_id}/reset-password", status_code=204)
def reset_platform_staff_password(
    staff_id: UUID,
    body: PlatformStaffPasswordResetRequest,
    actor: PlatformActorDep,
    request: Request,
):
    require_super_admin(actor)
    if staff_id == actor.id:
        raise PermissionDeniedError(
            "Use your personal Security Settings to change the Super Admin password."
        )

    if not persistent():
        with memory_platform_store.lock:
            target = memory_platform_store.users.get(staff_id)
            if target is None:
                raise ResourceNotFoundError(resource="Platform staff account")
            validate_password_value(body.temporary_password, email=target.email)
            target.password_hash = hash_password(
                body.temporary_password.get_secret_value()
            )
            target.must_change_password = True
            target.password_changed_at = datetime.now(timezone.utc)
            if body.reset_mfa:
                target.mfa_enabled = False
                target.mfa_secret = None
                target.mfa_enrolled_at = None
                target.mfa_last_step = -1
            for s in memory_platform_store.sessions.values():
                if s.user_id == staff_id and s.revoked_at is None:
                    s.revoked_at = datetime.now(timezone.utc)
                    s.revoked_reason = "admin_password_reset"
        memory_platform_store.record_audit(
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            action="platform.staff.password_reset",
            category="TEAM",
            target_type="platform_user",
            target_id=str(staff_id),
            target_label=target.email,
            details={"reset_mfa": body.reset_mfa},
        )
        return Response(status_code=204)

    with platform_transaction() as session:
        target = session.execute(
            text("SELECT * FROM platform_users WHERE id = :id FOR UPDATE"),
            {"id": staff_id},
        ).mappings().one_or_none()
        if target is None:
            raise ResourceNotFoundError(resource="Platform staff account")
        if target["role"] == "SUPER_ADMIN":
            raise PermissionDeniedError("Cannot reset Super Admin via staff endpoint.")

        try:
            validate_password_value(
                body.temporary_password, email=target["email"]
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

        pw_hash = hash_password(body.temporary_password.get_secret_value())
        if body.reset_mfa:
            session.execute(
                text("""
                    UPDATE platform_users
                    SET password_hash = :hash,
                        must_change_password = TRUE,
                        password_changed_at = clock_timestamp(),
                        mfa_enabled = FALSE,
                        mfa_secret_encrypted = NULL,
                        mfa_enrolled_at = NULL,
                        mfa_setup_expires_at = NULL,
                        mfa_last_step = -1,
                        failed_login_count = 0,
                        locked_until = NULL
                    WHERE id = :id
                """),
                {"id": staff_id, "hash": pw_hash},
            )
        else:
            session.execute(
                text("""
                    UPDATE platform_users
                    SET password_hash = :hash,
                        must_change_password = TRUE,
                        password_changed_at = clock_timestamp(),
                        failed_login_count = 0,
                        locked_until = NULL
                    WHERE id = :id
                """),
                {"id": staff_id, "hash": pw_hash},
            )

        session.execute(
            text("""
                UPDATE platform_sessions
                SET revoked_at = GREATEST(clock_timestamp(), created_at),
                    revoked_reason = 'admin_password_reset'
                WHERE user_id = :id
                  AND revoked_at IS NULL
            """),
            {"id": staff_id},
        )
        record_platform_audit(
            session,
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            action="platform.staff.password_reset",
            category="TEAM",
            target_type="platform_user",
            target_id=str(staff_id),
            target_label=target["email"],
            outcome="SUCCESS",
            request=request,
            details={"reset_mfa": body.reset_mfa},
        )

    return Response(status_code=204)


@router.post("/staff/{staff_id}/revoke-sessions", status_code=204)
def revoke_platform_staff_sessions(
    staff_id: UUID,
    actor: PlatformActorDep,
    request: Request,
):
    require_super_admin(actor)

    if not persistent():
        with memory_platform_store.lock:
            target = memory_platform_store.users.get(staff_id)
            if target is None:
                raise ResourceNotFoundError(resource="Platform staff account")
            for s in memory_platform_store.sessions.values():
                if s.user_id == staff_id and s.revoked_at is None:
                    s.revoked_at = datetime.now(timezone.utc)
                    s.revoked_reason = "admin_revoked"
        memory_platform_store.record_audit(
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            action="platform.staff.sessions_revoked",
            category="TEAM",
            target_type="platform_user",
            target_id=str(staff_id),
            target_label=target.email,
        )
        return Response(status_code=204)

    with platform_transaction() as session:
        target = session.execute(
            text("SELECT id, email FROM platform_users WHERE id = :id"),
            {"id": staff_id},
        ).mappings().one_or_none()
        if target is None:
            raise ResourceNotFoundError(resource="Platform staff account")

        revoked = session.execute(
            text("""
                UPDATE platform_sessions
                SET revoked_at = GREATEST(clock_timestamp(), created_at),
                    revoked_reason = 'admin_revoked'
                WHERE user_id = :id
                  AND revoked_at IS NULL
            """),
            {"id": staff_id},
        ).rowcount

        record_platform_audit(
            session,
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            action="platform.staff.sessions_revoked",
            category="TEAM",
            target_type="platform_user",
            target_id=str(staff_id),
            target_label=target["email"],
            outcome="SUCCESS",
            request=request,
            details={"revoked_sessions": revoked},
        )

    return Response(status_code=204)
