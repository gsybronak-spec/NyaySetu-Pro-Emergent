"""NyaySetu Pro - FastAPI backend."""

import asyncio
import os
import re
import uuid
from google.cloud import firestore
import time
import json
import hmac
import hashlib
import logging
import secrets
import threading
import base64
from contextlib import AsyncExitStack, asynccontextmanager, nullcontext
import math
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import List, Optional, Union

import httpx
from fastapi import FastAPI, APIRouter, HTTPException, Header, Depends, Request, Response, Cookie
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from pydantic import BaseModel, Field
from dotenv import load_dotenv
import jwt
import bcrypt
try:
    import razorpay
except ImportError:
    razorpay = None
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from cryptography.x509 import load_pem_x509_certificate

from seed_data import CASE_TYPES, LAWS, DISTRICTS, TALUKAS, COURTS, LEGACY_COURTS, LEGACY_NUMBERED_COURTS, POLICE_STATIONS, TEMPLATES, PLANS, QUOTES
from seed_data_templates_v2 import TEMPLATES_V2
from doc_generator import (
    generate_pdf,
    generate_pdf_detailed,
    generate_docx,
    generate_odt,
    generate_document_images,
    build_image_payload,
    document_sha256,
    GENERATOR_VERSION,
    _gujarati_font_family as _resolve_gujarati_font_family_doc,
    render_template,
    build_blocks,
    get_doc_settings,
    normalize_legal_text,
    resolve_represented_party_side,
    NYAYSETU_LEGAL_FORMAT_V1,
    MASTER_LEGAL_DOC_SETTINGS,
)

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")
load_dotenv(ROOT_DIR / ".env.local")

# Production detection — set ENVIRONMENT=production explicitly when the deployment
# is declared production. RENDER=true alone does NOT trigger strict mode: the
# operator must opt in (and configure JWT_SECRET / SMS) in the same dashboard
# session, so pushing code can never silently crash a working deployment.
_PRODUCTION = os.environ.get("ENVIRONMENT", "").strip().lower() == "production"

# JWT secret — NO unsafe fallback in declared production. The dev default exists
# only for local development; ENVIRONMENT=production refuses to start without a
# strong JWT_SECRET. On Render without the declaration we warn loudly instead of
# crashing, so the current (legacy) deployment keeps working until the operator
# sets JWT_SECRET + ENVIRONMENT=production.
_DEV_JWT_FALLBACK = "nyaysetu-dev-secret-please-change"
JWT_SECRET = os.environ.get("JWT_SECRET", "")
if _PRODUCTION:
    if not JWT_SECRET or JWT_SECRET == _DEV_JWT_FALLBACK or len(JWT_SECRET) < 32:
        raise RuntimeError(
            "JWT_SECRET is not set to a strong random value. Refusing to start in "
            "production with an unsafe default. Set JWT_SECRET (>=32 chars) and "
            "ENVIRONMENT=production in the environment."
        )
if not JWT_SECRET:
    JWT_SECRET = _DEV_JWT_FALLBACK  # local development only
elif os.environ.get("RENDER", "").strip().lower() == "true" and not _PRODUCTION:
    logging.warning(
        "[SECURITY] Running on Render without ENVIRONMENT=production. If this is "
        "production, set ENVIRONMENT=production and a strong JWT_SECRET in the "
        "Render dashboard; until then the development JWT fallback is in use."
    )

# Admin seed — loaded securely from environment variables (no hardcoded password fallback)
ADMIN_SEED_EMAIL = os.environ.get("ADMIN_SEED_EMAIL") or "admin@nyaysetu.com"
ADMIN_SEED_PASSWORD = os.environ.get("ADMIN_SEED_PASSWORD", "")

def _is_auto_seed_enabled() -> bool:
    if "PYTEST_CURRENT_TEST" in os.environ or os.environ.get("TESTING") == "true":
        return True
    return os.environ.get("TEMPLATE_AUTO_SEED", "false").lower() == "true"

def _is_templates_disabled() -> bool:
    is_test = "PYTEST_CURRENT_TEST" in os.environ
    is_disabled = os.environ.get("TEMPORARILY_DISABLE_ALL_TEMPLATES", "false").lower() == "true"
    return (not is_test) and is_disabled

CANONICAL_TEMPLATE_IDS = [
    "document_exhibit_application",
    "aanke_padvani_arji",
    "certified_copy_application",
    "certified_report",
    "closing_purshish",
    "closing_argument_right_application",
    "reopen_right_to_argue_application",
    "dd_karavani_arji",
    "document_parat_levani_arji",
    "document_swikaravani_arji",
    "exemption_arji",
    "fs_no_haq_bandh_karvani_arji",
    "fs_no_haq_kholvani_arji",
    "jamin_bond_swikarvani_arji",
    "kam_board_par_levani_arji",
    "mudat_arji",
    "saaxi_ne_summons",
    "samadhan_purshish",
    "ulat_tapas_no_haq_bandh_karavani_arji",
    "ulat_tapas_no_haq_kholvani_arji",
    "undertaking",
    "vakilatnama_civil",
    "vakilatnama_criminal",
    "warrant_no_hath_bido_apvani_arji",
    "warrant_rad_karvani_arji",
    "fs_right_closure_application",
    "fs_right_reopen_application",
    "dastaveji_purava_list",
    "withdraw_purshis",
    "sogandnamu_nakal_mate",
    "certified_uncertified_copy_application",
]

TEMPLATE_CANONICAL_MAP = {
    # 21 Gujarati variants
    "aanke_padvani_arji_gu": "document_exhibit_application",
    "certified_report_gu": "certified_report",
    "closing_purshish_gu": "closing_purshish",
    "dd_karavani_arji_gu": "dd_karavani_arji",
    "document_parat_levani_arji_gu": "document_parat_levani_arji",
    "document_swikaravani_arji_gu": "document_swikaravani_arji",
    "exemption_arji_gu": "exemption_arji",
    "fs_no_haq_bandh_karvani_arji_gu": "fs_no_haq_bandh_karvani_arji",
    "fs_no_haq_kholvani_arji_gu": "fs_no_haq_kholvani_arji",
    "jamin_bond_swikarvani_arji_gu": "jamin_bond_swikarvani_arji",
    "kam_board_par_levani_arji_gu": "kam_board_par_levani_arji",
    "mudat_arji_gu": "mudat_arji",
    "saaxi_ne_summons_gu": "saaxi_ne_summons",
    "samadhan_purshish_gu": "samadhan_purshish",
    "ulat_tapas_no_haq_bandh_karavani_arji_gu": "ulat_tapas_no_haq_bandh_karavani_arji",
    "ulat_tapas_no_haq_kholvani_arji_gu": "ulat_tapas_no_haq_kholvani_arji",
    "undertaking_gu": "undertaking",
    "vakilatnama_civil_gu": "vakilatnama_civil",
    "vakilatnama_criminal_gu": "vakilatnama_criminal",
    "warrant_no_hath_bido_apvani_arji_gu": "warrant_no_hath_bido_apvani_arji",
    "warrant_rad_karvani_arji_gu": "warrant_rad_karvani_arji",

    # 21 English variants
    "aanke_padvani_arji_en": "document_exhibit_application",
    "certified_report_en": "certified_report",
    "closing_purshish_en": "closing_purshish",
    "dd_karavani_arji_en": "dd_karavani_arji",
    "document_parat_levani_arji_en": "document_parat_levani_arji",
    "document_swikaravani_arji_en": "document_swikaravani_arji",
    "exemption_arji_en": "exemption_arji",
    "fs_no_haq_bandh_karvani_arji_en": "fs_no_haq_bandh_karvani_arji",
    "fs_no_haq_kholvani_arji_en": "fs_no_haq_kholvani_arji",
    "jamin_bond_swikarvani_arji_en": "jamin_bond_swikarvani_arji",
    "kam_board_par_levani_arji_en": "kam_board_par_levani_arji",
    "mudat_arji_en": "mudat_arji",
    "saaxi_ne_summons_en": "saaxi_ne_summons",
    "samadhan_purshish_en": "samadhan_purshish",
    "ulat_tapas_no_haq_bandh_karavani_arji_en": "ulat_tapas_no_haq_bandh_karavani_arji",
    "ulat_tapas_no_haq_kholvani_arji_en": "ulat_tapas_no_haq_kholvani_arji",
    "undertaking_en": "undertaking",
    "vakilatnama_civil_en": "vakilatnama_civil",
    "vakilatnama_criminal_en": "vakilatnama_criminal",
    "warrant_no_hath_bido_apvani_arji_en": "warrant_no_hath_bido_apvani_arji",
    "warrant_rad_karvani_arji_en": "warrant_rad_karvani_arji",

    # Ghost stubs
    "document_exhibit_application_gu": "document_exhibit_application",
    "document_exhibit_application_en": "document_exhibit_application",

    # Legacy aliases
    "document_return_application": "document_parat_levani_arji",
    "document_exhibit": "document_exhibit_application",

    # FS Right Closure Application variants
    "fs_right_closure_application_gu": "fs_right_closure_application",
    "fs_right_closure_application_en": "fs_right_closure_application",

    # FS Right Reopen Application variants
    "fs_right_reopen_application_gu": "fs_right_reopen_application",
    "fs_right_reopen_application_en": "fs_right_reopen_application",

    # Ulta Tapas variants
    "ulta_tapas_no_haq_bandh_karavani_arji": "ulat_tapas_no_haq_bandh_karavani_arji",
    "ulta_tapas_no_haq_bandh_karavani_arji_gu": "ulat_tapas_no_haq_bandh_karavani_arji",
    "ulta_tapas_no_haq_bandh_karavani_arji_en": "ulat_tapas_no_haq_bandh_karavani_arji",
    "ulta_tapas_no_haq_kholvani_arji": "ulat_tapas_no_haq_kholvani_arji",
    "ulta_tapas_no_haq_kholvani_arji_gu": "ulat_tapas_no_haq_kholvani_arji",
    "ulta_tapas_no_haq_kholvani_arji_en": "ulat_tapas_no_haq_kholvani_arji",
    "ulat_tapas_khol": "ulat_tapas_no_haq_kholvani_arji",
    "ulat_tapas_kholvani_arji": "ulat_tapas_no_haq_kholvani_arji",

    # Samadhan Purshish variants
    "samadhan": "samadhan_purshish",
    "compromise_purshish": "samadhan_purshish",
    "settlement_purshish": "samadhan_purshish",
    "settlement_memo": "samadhan_purshish",
    "સમાધાન પુરસીસ": "samadhan_purshish",
    "સમાધાન પુરશીસ": "samadhan_purshish",

    # Warrant / Summons Hath-Bido Application variants
    "warrant_hathbido": "warrant_no_hath_bido_apvani_arji",
    "hathbido": "warrant_no_hath_bido_apvani_arji",
    "direct_service": "warrant_no_hath_bido_apvani_arji",
    "હાથબીડો": "warrant_no_hath_bido_apvani_arji",
    "સમન્સ હાથબીડો": "warrant_no_hath_bido_apvani_arji",
    "વોરંટ હાથબીડો": "warrant_no_hath_bido_apvani_arji",
    "સમન્સ / વોરંટનો હાથબીડો આપવા બાબત": "warrant_no_hath_bido_apvani_arji",
    "સમન્સ / વોરંટનો હાથબીડો આપવા બાબતની અરજી": "warrant_no_hath_bido_apvani_arji",

    # Document Marking Application variants (આંક પાડવાની અરજી / દસ્તાવેજને આંક પાડવા બાબતની અરજી)
    "aanke_padvani_arji": "document_exhibit_application",
    "aanke": "document_exhibit_application",
    "exhibit": "document_exhibit_application",
    "aanke padva": "document_exhibit_application",
    "dastavejne aank padva": "document_exhibit_application",
    "આંક પાડવાની અરજી": "document_exhibit_application",
    "દસ્તાવેજને આંક પાડવા બાબતની અરજી": "document_exhibit_application",
    "આંક": "document_exhibit_application",

    # Documentary Evidence List variants (દસ્તાવેજી પુરાવા લીસ્ટ / List of Documentary Evidence)
    "dastaveji_purava_list_gu": "dastaveji_purava_list",
    "dastaveji_purava_list_en": "dastaveji_purava_list",
    "purava_list": "dastaveji_purava_list",
    "list_of_documentary_evidence": "dastaveji_purava_list",
    "documentary_evidence_list": "dastaveji_purava_list",
    "evidence_list": "dastaveji_purava_list",
    "દસ્તાવેજી પુરાવા લીસ્ટ": "dastaveji_purava_list",
    "દસ્તાવેજી પુરાવા લિસ્ટ": "dastaveji_purava_list",
    "પુરાવા લીસ્ટ": "dastaveji_purava_list",
    "પુરાવા લિસ્ટ": "dastaveji_purava_list",

    # Withdrawal Purshish variants (વિડ્રો પુરસીસ / Withdrawal Purshis)
    "withdraw_purshis_gu": "withdraw_purshis",
    "withdraw_purshis_en": "withdraw_purshis",
    "withdrawal_purshis": "withdraw_purshis",
    "widraw_purshish": "withdraw_purshis",
    "withdraw": "withdraw_purshis",
    "withdrawal": "withdraw_purshis",
    "વિડ્રો પુરસીસ": "withdraw_purshis",
    "વિડ્રો પુરશીસ": "withdraw_purshis",
    "વિથડ્રો પુરસીસ": "withdraw_purshis",
    "કેસ પાછો ખેંચવા પુરસીસ": "withdraw_purshis",

    # Affidavit for Certified / Uncertified Copy variants
    "sogandnamu_nakal_mate_gu": "sogandnamu_nakal_mate",
    "sogandnamu_nakal_mate_en": "sogandnamu_nakal_mate",
    "affidavit_copy_application": "sogandnamu_nakal_mate",
    "affidavit_for_copy": "sogandnamu_nakal_mate",
    "affidavit_certified_uncertified_copy": "sogandnamu_nakal_mate",
    "સોગંદનામું – પ્રમાણિત / અપ્રમાણિત નકલ મેળવવા માટે": "sogandnamu_nakal_mate",
    "સોગંદનામું - પ્રમાણિત / અપ્રમાણિત નકલ મેળવવા માટે": "sogandnamu_nakal_mate",
    "પ્રમાણિત અપ્રમાણિત નકલ સોગંદનામું": "sogandnamu_nakal_mate",
    "નકલ મેળવવા માટેનું સોગંદનામું": "sogandnamu_nakal_mate",
    "sogandnamu nakal mate": "sogandnamu_nakal_mate",

    # Certified / Uncertified Copy Application variants
    "certified_uncertified_copy_application_gu": "certified_uncertified_copy_application",
    "certified_uncertified_copy_application_en": "certified_uncertified_copy_application",
    "certified uncertified report": "certified_uncertified_copy_application",
    "certified uncertified copy application": "certified_uncertified_copy_application",
    "પ્રમાણિત / અપ્રમાણિત નકલ મેળવવા બાબત": "certified_uncertified_copy_application",
    "પ્રમાણિત અપ્રમાણિત નકલ મેળવવા બાબત": "certified_uncertified_copy_application",
    "પ્રમાણિત અપ્રમાણિત નકલ અરજી": "certified_uncertified_copy_application",
    "pramanit apramanit nakal": "certified_uncertified_copy_application",
}

def resolve_canonical_template_id(template_id: str) -> str:
    """Map any historical, variant, or legacy template ID to its canonical base ID."""
    if not template_id:
        return template_id
    tid = str(template_id).strip()
    if tid in TEMPLATE_CANONICAL_MAP:
        return TEMPLATE_CANONICAL_MAP[tid]
    if tid.endswith("_gu") or tid.endswith("_en"):
        base = tid[:-3]
        if base in CANONICAL_TEMPLATE_IDS:
            return base
    return tid

def _get_all_seed_templates():
    if "PYTEST_CURRENT_TEST" in os.environ:
        try:
            import test_seed_data
            import test_seed_data_templates_v2
            return [*test_seed_data.TEMPLATES, *test_seed_data_templates_v2.TEMPLATES_V2]
        except Exception:
            pass
    base_seeds = []
    seen = set()
    # 1. First add the 10 canonical base templates from seed_data.TEMPLATES
    for t in TEMPLATES:
        tid = t.get("id")
        if tid in CANONICAL_TEMPLATE_IDS and tid not in seen:
            base_seeds.append(dict(t))
            seen.add(tid)
    # 2. Add remaining 15 authoritative templates
    try:
        from authoritative_catalog_42 import BASE_TEMPLATES
        for b in BASE_TEMPLATES:
            bk = b.get("base_key")
            if bk and bk in CANONICAL_TEMPLATE_IDS and bk not in seen:
                base_seeds.append({
                    "id": bk,
                    "slug": bk,
                    "name_en": b.get("name_en", bk),
                    "name_gu": b.get("name_gu", bk),
                    "category": b.get("category", "General"),
                    "sub_category": b.get("sub_category", ""),
                    "description": b.get("description", ""),
                    "tags": b.get("tags", []),
                    "aliases": b.get("aliases", []),
                    "fields": b.get("fields", []),
                    "placeholders": b.get("placeholders", []),
                    "content_gu": b.get("content_gu", ""),
                    "content_en": b.get("content_en", ""),
                    "settings": b.get("settings", {}),
                    "status": "published",
                    "source": "seed",
                })
                seen.add(bk)
    except Exception:
        pass
    return base_seeds

# ============================================================
# DATABASE: Firestore via Firebase Admin SDK
# ============================================================
# To use the Firestore emulator locally, set FIRESTORE_EMULATOR_HOST=localhost:8080
_USE_FIRESTORE_EMULATOR = bool(os.environ.get("FIRESTORE_EMULATOR_HOST", "").strip())
if _USE_FIRESTORE_EMULATOR or os.environ.get("FIREBASE_PROJECT_ID", "").strip():
    from firebase_init import get_firestore_client
    _fs_client = get_firestore_client()
    db = _fs_client
else:
    # Test mode: db will be patched by the test suite
    db = None

app = FastAPI(title="NyaySetu Pro API")
async def _afirst(async_gen):
    """Return first item from an async generator, or None."""
    async for item in async_gen:
        return item
    return None


api = APIRouter(prefix="/api")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("nyaysetu")


# ============================================================
# RATE LIMITING — in-memory sliding window (per instance)
# ============================================================
_rate_buckets: dict = {}
_rate_lock = threading.Lock()


def rate_limit(key: str, limit: int, window_sec: int = 60) -> bool:
    """Return True when the request is allowed, False when rate-limited."""
    now = time.monotonic()
    with _rate_lock:
        bucket = _rate_buckets.setdefault(key, [])
        bucket[:] = [t for t in bucket if t > now - window_sec]
        if len(bucket) >= limit:
            return False
        bucket.append(now)
        if len(_rate_buckets) > 10000:
            # Evict only empty or expired buckets instead of wiping active rate-limit buckets
            stale_keys = [k for k, b in _rate_buckets.items() if not b or b[-1] <= now - window_sec]
            for k in stale_keys:
                _rate_buckets.pop(k, None)
        return True


# ============================================================
# OTP CONFIGURATION
# ============================================================
OTP_TTL_SECONDS = int(os.environ.get("OTP_TTL_SECONDS", "300"))
OTP_MAX_ATTEMPTS = int(os.environ.get("OTP_MAX_ATTEMPTS", "5"))
OTP_RESEND_COOLDOWN_SECONDS = int(os.environ.get("OTP_RESEND_COOLDOWN_SECONDS", "60"))
SMS_PROVIDER = os.environ.get("SMS_PROVIDER", "console").strip().lower()
# The fixed 123456 OTP is a development-only convenience. It is never allowed in
# declared production AND never on Render (RENDER=true is set by every Render
# deployment, preview or production) — a belt-and-braces guard so a deployment
# that forgets ENVIRONMENT=production cannot run the dev-OTP auth bypass.
_DEV_OTP_ALLOWED = (not _PRODUCTION) and os.environ.get("RENDER", "").strip().lower() != "true"

# Razorpay — live production payment gateway integration. When keys are absent the payment API fails safely
# (503 with an exact message); no default/invented credentials are ever used.
RAZORPAY_KEY_ID = os.environ.get("RAZORPAY_KEY_ID", "").strip()
RAZORPAY_KEY_SECRET = os.environ.get("RAZORPAY_KEY_SECRET", "").strip()
RAZORPAY_WEBHOOK_SECRET = os.environ.get("RAZORPAY_WEBHOOK_SECRET", "").strip()
RAZORPAY_API_BASE = os.environ.get("RAZORPAY_API_BASE", "https://api.razorpay.com").strip()

# Google Play Billing — server-side verification & voided-purchase reconciliation for Android.
# Credentials are loaded strictly from environment; fails safe (503) when unconfigured.
GOOGLE_PLAY_PACKAGE_NAME = os.environ.get("GOOGLE_PLAY_PACKAGE_NAME", "com.emergent.nyaysetupro.l2myp0").strip()
GOOGLE_PLAY_SERVICE_ACCOUNT_JSON = os.environ.get("GOOGLE_PLAY_SERVICE_ACCOUNT_JSON", "").strip()
GOOGLE_PLAY_CLIENT_EMAIL = os.environ.get("GOOGLE_PLAY_CLIENT_EMAIL", "").strip()
GOOGLE_PLAY_PRIVATE_KEY = os.environ.get("GOOGLE_PLAY_PRIVATE_KEY", "").strip()
GOOGLE_PLAY_TOKEN_URL = os.environ.get("GOOGLE_PLAY_TOKEN_URL", "https://oauth2.googleapis.com/token").strip()
GOOGLE_PLAY_ANDROIDPUBLISHER_BASE = os.environ.get(
    "GOOGLE_PLAY_ANDROIDPUBLISHER_BASE", "https://androidpublisher.googleapis.com"
).strip()
GOOGLE_PLAY_WEBHOOK_SECRET = os.environ.get("GOOGLE_PLAY_WEBHOOK_SECRET", "").strip()
REMOVED_PLAN_IDS = frozenset({"plan_999"})
GOOGLE_PLAY_PRODUCT_MAP = {
    "nyaysetu_credits_9": {"plan_id": "single", "enabled_android": True},
    "nyaysetu_credits_299": {"plan_id": "plan_299", "enabled_android": True},
    "nyaysetu_credits_499": {"plan_id": "plan_499", "enabled_android": True},
}
GOOGLE_PLAY_PLAN_TO_SKU = {v["plan_id"]: k for k, v in GOOGLE_PLAY_PRODUCT_MAP.items()}
_google_play_access_token: Optional[str] = None
_google_play_token_expires_at: float = 0.0

# Google OAuth — native Authorization Code flow (replaces the legacy Emergent
# session exchange). The frontend opens Google's consent URL directly and sends
# the returned `code` to POST /api/auth/google, which exchanges it server-side.
# Without client credentials the endpoint fails safely (503); no default or
# invented credentials are ever used.
GOOGLE_OAUTH_CLIENT_ID = os.environ.get("GOOGLE_OAUTH_CLIENT_ID", "").strip()
GOOGLE_OAUTH_CLIENT_SECRET = os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET", "").strip()
GOOGLE_OAUTH_TOKEN_URL = os.environ.get(
    "GOOGLE_OAUTH_TOKEN_URL", "https://oauth2.googleapis.com/token"
).strip()
GOOGLE_OAUTH_USERINFO_URL = os.environ.get(
    "GOOGLE_OAUTH_USERINFO_URL", "https://www.googleapis.com/oauth2/v3/userinfo"
).strip()

# Legacy Emergent session exchange — kept only for backward compatibility with
# older clients. Production fails safe: it must be explicitly enabled via
# GOOGLE_SESSION_URL and is never silently pointed at a third-party demo endpoint.
_GOOGLE_SESSION_URL_ENV = os.environ.get("GOOGLE_SESSION_URL", "").strip()
GOOGLE_SESSION_URL = _GOOGLE_SESSION_URL_ENV or (
    "" if _PRODUCTION else "https://demobackend.emergentagent.com/auth/v1/env/oauth/session-data"
)

# Firebase Authentication — server-side verification of Firebase ID tokens.
# Verification uses Firebase's public signing keys (the documented verification
# path for servers without a service account); the public project id is the only
# configuration needed. Fails safe (503) when FIREBASE_PROJECT_ID is unset — no
# default or invented value is ever used. Real SMS from Firebase Phone Auth also
# requires the Firebase project (and Blaze billing for production SMS volumes).
FIREBASE_PROJECT_ID = os.environ.get("FIREBASE_PROJECT_ID", "").strip()
FIREBASE_CERT_URL = os.environ.get(
    "FIREBASE_CERT_URL",
    "https://www.googleapis.com/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com",
).strip()
_firebase_certs: Optional[dict] = None
_firebase_certs_fetched_at: Optional[float] = None


# ============================================================
# ADMIN-CONFIGURABLE OPERATIONAL SETTINGS (Phase 40)
# DB values override these defaults (which honor env vars where applicable).
# ============================================================
# ============================================================
# TEMPLATE PROTECTION POLICY
# ============================================================
# The 9 finalized legal templates are protected and cannot be deleted by Super Admin.
FINALIZED_LEGAL_PROTECTED_TEMPLATE_IDS = frozenset()
ENABLE_TEMPLATE_PROTECTION: bool = False
LAUNCH_PROTECTED_TEMPLATE_IDS = FINALIZED_LEGAL_PROTECTED_TEMPLATE_IDS
PROTECTED_TEMPLATE_IDS = FINALIZED_LEGAL_PROTECTED_TEMPLATE_IDS

def get_protected_template_ids() -> set:
    """Returns the set of currently protected template IDs. All templates are deletable."""
    return set()

def is_template_protected(template_id: str) -> bool:
    """Super Admin has full authority to delete all templates. No template is protected."""
    return False

CANONICAL_ACTIVE_TEMPLATE_WHITELIST = ()

SIGNUP_BONUS_CREDITS = 50
SIGNUP_BONUS_TXN_TYPE = "signup_bonus"
SIGNUP_BONUS_DESCRIPTION = "Welcome Bonus – 50 Free Credits"
WELCOME_BONUS_MESSAGE = "Welcome to NyaySetu Pro! You have received 50 FREE Credits."

_SETTING_DEFAULTS = {
    "signup_credits": SIGNUP_BONUS_CREDITS,
    "default_page_size": "A4",
    "otp_ttl_seconds": OTP_TTL_SECONDS,
    "otp_resend_cooldown_seconds": OTP_RESEND_COOLDOWN_SECONDS,
    "otp_max_attempts": OTP_MAX_ATTEMPTS,
    "template_display_order": [
        "vakilatnama_criminal",
        "vakilatnama_civil",
        "exemption_arji",
        "mudat_arji",
        "certified_copy_application",
        "document_exhibit_application",
        "closing_purshish",
        "closing_argument_right_application",
        "reopen_right_to_argue_application",
        "dd_karavani_arji",
        "fs_right_closure_application",
        "fs_right_reopen_application",
        "kam_board_par_levani_arji",
        "warrant_rad_karvani_arji",
        "ulat_tapas_no_haq_bandh_karavani_arji",
        "ulat_tapas_no_haq_kholvani_arji",
        "samadhan_purshish",
        "warrant_no_hath_bido_apvani_arji",
        "dastaveji_purava_list",
        "withdraw_purshis",
        "sogandnamu_nakal_mate",
        "certified_uncertified_copy_application",
    ],
}
_SETTING_DESCRIPTIONS = {
    "signup_credits": "Welcome bonus free credits granted once to each new account",
    "default_page_size": "Default paper size for generated documents (A4 or Legal)",
    "otp_ttl_seconds": "OTP validity in seconds",
    "otp_resend_cooldown_seconds": "Minimum seconds between OTP resends",
    "otp_max_attempts": "Max incorrect OTP attempts before a new OTP is required",
    "template_display_order": "Authoritative display order for court application templates",
}


def _setting_type(key: str):
    val = _SETTING_DEFAULTS.get(key)
    if isinstance(val, int):
        return int
    if isinstance(val, list):
        return list
    return str


_SETTINGS_CACHE: dict = {
    k: {"value": v, "expires_at": time.time() + 300.0}
    for k, v in _SETTING_DEFAULTS.items()
}
_SETTINGS_CACHE_LOCK = threading.Lock()
_SETTINGS_CACHE_TTL_SEC = 60.0

def invalidate_settings_cache(key: Optional[str] = None):
    with _SETTINGS_CACHE_LOCK:
        if key:
            _SETTINGS_CACHE.pop(key, None)
        else:
            _SETTINGS_CACHE.clear()

async def _get_setting(key: str):
    """Resolve an operational setting: DB value if present, else the default.
    Cached in-memory with a short 60s TTL for per-instance efficiency."""
    now_ts = time.time()
    with _SETTINGS_CACHE_LOCK:
        cached = _SETTINGS_CACHE.get(key)
        if cached is not None and now_ts < cached["expires_at"]:
            return cached["value"]

    val = None
    if db is not None:
        try:
            _snap = await db.collection('settings').document(key).get()
            doc = _snap.to_dict() if _snap.exists else None
            if doc is not None and "value" in doc:
                val = doc["value"]
        except Exception:
            pass

    if val is None:
        val = _SETTING_DEFAULTS.get(key)

    with _SETTINGS_CACHE_LOCK:
        _SETTINGS_CACHE[key] = {"value": val, "expires_at": now_ts + _SETTINGS_CACHE_TTL_SEC}
    return val


# ============================================================
# MODELS
# ============================================================

class FirebaseAuthReq(BaseModel):
    id_token: str = Field(..., max_length=8192)
    referral_code: Optional[str] = Field(None, max_length=20)

class UserRefreshReq(BaseModel):
    refresh_token: Optional[str] = Field(None, max_length=4000)

class SendOtpReq(BaseModel):
    mobile: str = Field(..., max_length=15)

class VerifyOtpReq(BaseModel):
    mobile: str = Field(..., max_length=15)
    otp: str = Field(..., max_length=10)
    referral_code: Optional[str] = Field(None, max_length=20)

class GoogleSessionReq(BaseModel):
    session_id: str = Field(..., max_length=500)
    referral_code: Optional[str] = Field(None, max_length=20)

class GoogleCodeReq(BaseModel):
    code: str = Field(..., max_length=4000)
    redirect_uri: str = Field(..., max_length=2000)
    referral_code: Optional[str] = Field(None, max_length=20)

class RegisterReq(BaseModel):
    mobile: str = Field(..., max_length=15)
    otp: str = Field(..., max_length=10)
    password: str = Field(..., min_length=8, max_length=128)
    name: Optional[str] = Field(None, max_length=200)
    email: Optional[str] = Field(None, max_length=200)
    referral_code: Optional[str] = Field(None, max_length=20)

class LoginReq(BaseModel):
    identifier: str = Field(..., max_length=200)
    password: str = Field(..., max_length=128)
    referral_code: Optional[str] = Field(None, max_length=20)

class ForgotPasswordReq(BaseModel):
    mobile: Optional[str] = Field(None, max_length=15)
    email: Optional[str] = Field(None, max_length=128)

class ResetPasswordReq(BaseModel):
    mobile: Optional[str] = Field(None, max_length=15)
    otp: Optional[str] = Field(None, max_length=10)
    new_password: str = Field(..., min_length=8, max_length=128)
    id_token: Optional[str] = Field(None, max_length=8192)
    email: Optional[str] = Field(None, max_length=128)

class SetPasswordReq(BaseModel):
    new_password: str = Field(..., min_length=8, max_length=128)

class ProfileUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=200)
    first_name: Optional[str] = Field(None, max_length=100)
    middle_name: Optional[str] = Field(None, max_length=100)
    last_name: Optional[str] = Field(None, max_length=100)
    mobile: Optional[str] = Field(None, max_length=20)
    gender: Optional[str] = Field(None, max_length=20)
    dob: Optional[str] = Field(None, max_length=30)
    advocate_name_en: Optional[str] = Field(None, max_length=200)
    advocate_name_gu: Optional[str] = Field(None, max_length=200)
    email: Optional[str] = Field(None, max_length=200)
    bar_council_no: Optional[str] = Field(None, max_length=50)
    state: Optional[str] = Field(None, max_length=100)
    district: Optional[str] = Field(None, max_length=100)
    user_type: Optional[str] = Field(None, max_length=50)
    picture: Optional[str] = Field(None, max_length=500)
    advocate_qualification: Optional[str] = Field(None, max_length=200)
    qualification: Optional[str] = Field(None, max_length=200)
    advocate_address: Optional[str] = Field(None, max_length=500)
    office_address: Optional[str] = Field(None, max_length=500)
    address: Optional[str] = Field(None, max_length=500)
    permanent_address: Optional[str] = Field(None, max_length=500)
    signature_url: Optional[str] = Field(None, max_length=500)
    advocate_mobile: Optional[str] = Field(None, max_length=20)
    advocate_email: Optional[str] = Field(None, max_length=200)
    advocate_enrollment_number: Optional[str] = Field(None, max_length=50)
    sanad_number: Optional[str] = Field(None, max_length=50)
    sanad_no: Optional[str] = Field(None, max_length=50)
    is_profile_complete: Optional[bool] = None
    profile_completed: Optional[bool] = None

class CaseCreate(BaseModel):
    language: str = "en"
    nickname: Optional[str] = Field(None, max_length=200)
    case_number: Optional[str] = Field(None, max_length=100)
    case_type_id: Optional[str] = Field(None, max_length=50)
    case_type_custom: Optional[str] = Field(None, max_length=200)
    complaint_type: Optional[str] = Field(None, max_length=20)  # private/police/other
    law_id: Optional[str] = Field(None, max_length=50)
    law_custom: Optional[str] = Field(None, max_length=200)
    section_id: Optional[str] = Field(None, max_length=50)
    party_name: Optional[str] = Field(None, max_length=500)
    opposite_party: Optional[str] = Field(None, max_length=500)
    court: Optional[str] = Field(None, max_length=200)
    court_id: Optional[str] = Field(None, max_length=50)
    court_custom: Optional[str] = Field(None, max_length=200)
    court_source: Optional[str] = Field(None, max_length=20)  # "catalog" | "custom"
    custom_court_name_gu: Optional[str] = Field(None, max_length=500)
    custom_court_name_en: Optional[str] = Field(None, max_length=500)
    district_id: Optional[str] = Field(None, max_length=50)
    taluka_id: Optional[str] = Field(None, max_length=50)
    police_station: Optional[str] = Field(None, max_length=200)
    police_station_id: Optional[str] = Field(None, max_length=50)
    police_station_custom: Optional[str] = Field(None, max_length=200)
    # Party roles (v2 catalog) — e.g. ફરિયાદી/અરજદાર/વાદી and
    # આરોપી/સામાવાળા/પ્રતિવાદી. Case-level, reused by every application.
    party_role: Optional[str] = Field(None, max_length=30)
    opposite_party_role: Optional[str] = Field(None, max_length=30)
    complaint_custom: Optional[str] = Field(None, max_length=500)
    notes: Optional[str] = Field(None, max_length=2000)
    # Admin-configured case form values (dynamic fields) — persisted on the case.
    custom_fields: Optional[dict] = None
    # Flat client details (from Client Lookup autofill). D3: stored flat on the case.
    client_name: Optional[str] = Field(None, max_length=500)
    client_mobile: Optional[str] = Field(None, max_length=20)
    client_email: Optional[str] = Field(None, max_length=200)
    client_address: Optional[str] = Field(None, max_length=1000)
    client_district: Optional[str] = Field(None, max_length=200)

class CaseUpdate(CaseCreate):
    pass

class GenerateReq(BaseModel):
    template_id: str = Field(..., max_length=50)
    template_version: Optional[int] = None
    case_id: Optional[str] = Field(None, max_length=50)
    language: str = "en"
    values: dict = {}
    filename: Optional[str] = Field(None, max_length=200)
    page_size: Optional[str] = Field(None, max_length=10)  # A4 | Legal

class DownloadReq(BaseModel):
    template_id: str = Field(..., max_length=50)
    template_version: Optional[int] = None
    case_id: Optional[str] = Field(None, max_length=50)
    language: str = "en"
    values: dict = {}
    form_values: Optional[dict] = None
    application_id: Optional[str] = Field(None, max_length=64)
    format: str = "pdf"  # pdf | docx | odt
    filename: Optional[str] = Field(None, max_length=200)
    page_size: Optional[str] = Field(None, max_length=10)  # A4 | Legal
    consume_credit: bool = True  # DEPRECATED: ignored server-side — always consumes 1 credit


class ApplicationUpdateReq(BaseModel):
    template_id: Optional[str] = Field(None, max_length=50)
    template_version: Optional[int] = None
    case_id: Optional[str] = Field(None, max_length=50)
    language: Optional[str] = "gu"
    values: dict = {}
    form_values: Optional[dict] = None
    filename: Optional[str] = Field(None, max_length=200)

class PurchaseReq(BaseModel):
    plan_id: str = Field(..., max_length=50)

class RazorpayCreateOrderReq(BaseModel):
    plan_id: str = Field(..., max_length=50)

class RazorpayVerifyReq(BaseModel):
    plan_id: str = Field(..., max_length=50)
    order_id: str = Field(..., max_length=100)
    payment_id: str = Field(..., max_length=100)
    signature: str = Field(..., max_length=256)

class CreateOrderReq(BaseModel):
    amount: int = Field(..., description="Amount in paise (minimum 100)")
    currency: Optional[str] = Field("INR", max_length=10)
    receipt: Optional[str] = Field(None, max_length=100)
    notes: Optional[dict] = None
    plan_id: Optional[str] = Field(None, max_length=50)

class VerifyPaymentReq(BaseModel):
    order_id: Optional[str] = Field(None, max_length=100)
    payment_id: Optional[str] = Field(None, max_length=100)
    signature: Optional[str] = Field(None, max_length=256)
    razorpay_order_id: Optional[str] = Field(None, max_length=100)
    razorpay_payment_id: Optional[str] = Field(None, max_length=100)
    razorpay_signature: Optional[str] = Field(None, max_length=256)
    plan_id: Optional[str] = Field(None, max_length=50)

class GooglePlayVerifyReq(BaseModel):
    product_id: str = Field(..., min_length=1, max_length=120)
    purchase_token: str = Field(..., min_length=8, max_length=2048)
    package_name: Optional[str] = Field(None, max_length=120)
    order_id: Optional[str] = Field(None, max_length=120)
    plan_id: Optional[str] = Field(None, max_length=50)

class DraftSave(BaseModel):
    template_id: str = Field(..., max_length=50)
    template_version: Optional[int] = None
    case_id: Optional[str] = Field(None, max_length=50)
    language: str = "en"
    values: dict = {}

class CaseFormFieldSchema(BaseModel):
    key: str = Field(..., max_length=50)
    label_en: str = Field(..., max_length=150)
    label_gu: str = Field(..., max_length=150)
    type: str = Field("text", max_length=30)
    required: bool = True
    order: int = 0
    placeholder: Optional[str] = Field(None, max_length=150)
    default_value: Optional[str] = Field(None, max_length=200)
    options: Optional[List[dict]] = None
    autofill_map: Optional[str] = Field(None, max_length=50)

class CaseFormConfigReq(BaseModel):
    name_en: str = Field(..., max_length=150)
    name_gu: str = Field(..., max_length=150)
    category: str = Field("General", max_length=50)
    fields: List[CaseFormFieldSchema] = []


# ============================================================
# HELPERS
# ============================================================

USER_ACCESS_TOKEN_EXPIRY_MINUTES = 15
USER_SESSION_EXPIRY_DAYS = 90

def now():
    return datetime.now(timezone.utc)

def make_token(user_id: str, token_version: int = 0, session_id: Optional[str] = None) -> str:
    payload = {
        "sub": user_id,
        "ver": token_version,
        "iat": int(now().timestamp()),
        "exp": int((now() + timedelta(minutes=USER_ACCESS_TOKEN_EXPIRY_MINUTES)).timestamp()),
        "token_type": "user",
    }
    if session_id:
        payload["session_id"] = session_id
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")

async def create_user_session(user_id: str, ip_address: Optional[str] = None, user_agent: Optional[str] = None) -> tuple[str, str]:
    session_id = str(uuid.uuid4())
    raw_refresh_token = secrets.token_urlsafe(64)
    token_hash = hashlib.sha256(raw_refresh_token.encode("utf-8")).hexdigest()
    created = now()
    expires = created + timedelta(days=USER_SESSION_EXPIRY_DAYS)
    session_doc = {
        "id": session_id,
        "user_id": user_id,
        "token_hash": token_hash,
        "created_at": created.isoformat(),
        "last_used_at": created.isoformat(),
        "expires_at": expires.isoformat(),
        "revoked": False,
        "revoked_at": None,
        "ip_address": ip_address,
        "user_agent": user_agent,
    }
    __doc = session_doc
    __doc_id = __doc.get('id') or str(uuid.uuid4())
    __doc['id'] = __doc_id
    await db.collection('user_sessions').document(__doc_id).set(__doc)
    return session_id, raw_refresh_token

_USER_SESSION_CACHE: dict[str, tuple[dict, float]] = {}
_USER_SESSION_LOCK = threading.Lock()
_USER_SESSION_TTL_SEC = 20.0

def invalidate_user_session_cache(user_id: Optional[str] = None):
    with _USER_SESSION_LOCK:
        if user_id:
            _USER_SESSION_CACHE.pop(user_id, None)
        else:
            _USER_SESSION_CACHE.clear()

async def get_user(authorization: Optional[str] = Header(None)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing auth token")
    token = authorization.split(" ", 1)[1]
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        user_id = payload["sub"]
    except Exception:
        raise HTTPException(401, "Invalid token")
    # Role isolation: admin tokens cannot be used as user tokens
    if payload.get("token_type") == "admin":
        raise HTTPException(401, "Invalid token")

    now_ts = time.time()
    cached_user = None
    with _USER_SESSION_LOCK:
        if user_id in _USER_SESSION_CACHE:
            u, exp = _USER_SESSION_CACHE[user_id]
            if now_ts < exp:
                cached_user = u

    if cached_user is not None:
        user = dict(cached_user)
    else:
        if db is None:
            raise HTTPException(503, "Database service unavailable")
        _snap = await db.collection('users').document(user_id).get()
        user = _snap.to_dict() if _snap.exists else None
        if not user:
            raise HTTPException(401, "User not found")
        user["id"] = user.get("id") or user_id
        with _USER_SESSION_LOCK:
            _USER_SESSION_CACHE[user_id] = (dict(user), now_ts + _USER_SESSION_TTL_SEC)

    if user.get("active") is False:
        raise HTTPException(401, "Account disabled. Contact support.")
    # Password reset bumps token_version, revoking previously issued JWTs.
    # Tokens issued before this feature (no `ver` claim) remain valid unless the
    # user has since bumped their version.
    if user.get("token_version") and payload.get("ver") != user["token_version"]:
        invalidate_user_session_cache(user_id)
        raise HTTPException(401, "Session expired. Please login again.")
    return user


async def get_optional_user(authorization: Optional[str] = Header(None)) -> Optional[dict]:
    """Optional user dependency — returns None if authorization header is absent or invalid."""
    if not authorization or not authorization.startswith("Bearer "):
        return None
    try:
        return await get_user(authorization)
    except HTTPException:
        return None


def hash_password(password: str) -> str:
    """bcrypt-hash a plaintext password. Never stored or logged in plaintext."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def normalize_phone(phone: Optional[str]) -> str:
    if not phone:
        return ""
    digits = re.sub(r"\D", "", str(phone))
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits


def normalize_email(email: Optional[str]) -> str:
    if not email:
        return ""
    return str(email).strip().lower()


OWNER_PHONES = {"7990894898", "9157094532"}
OWNER_EMAILS = {
    "rehansolanki956@gmail.com",
    "gsybronak@gmail.com",
    "jdjadav2411@gmail.com",
    "jdjadav24@gmail.com",
}


def is_owner_user(user: Optional[dict]) -> bool:
    if not user:
        return False
    phone = normalize_phone(user.get("mobile"))
    email = normalize_email(user.get("email"))
    return phone in OWNER_PHONES or email in OWNER_EMAILS or user.get("is_owner") is True


def is_partner_user(user: Optional[dict]) -> bool:
    if not user:
        return False
    return is_owner_user(user) or user.get("is_partner") is True


def is_unlimited_user(user: Optional[dict]) -> bool:
    if not user:
        return False
    if is_owner_user(user):
        return True
    if user.get("unlimited_access") is True or user.get("is_partner") is True:
        return True
    return False


def _is_profile_complete(user: Optional[dict]) -> bool:
    """Check whether a user profile has all required professional details saved in the database."""
    if not user or not isinstance(user, dict):
        return False
    has_name = bool((user.get("name") or (user.get("first_name") and user.get("last_name")) or "").strip())
    has_mobile = bool((user.get("mobile") or user.get("advocate_mobile") or "").strip())
    has_email = bool((user.get("email") or user.get("advocate_email") or "").strip())
    has_state = bool((user.get("state") or "").strip())
    has_district = bool((user.get("district") or "").strip())
    user_type = (user.get("user_type") or ("Advocate" if user.get("bar_council_no") else None) or "").strip()
    if not user_type:
        return False
    if user_type == "Advocate":
        has_bar = bool((user.get("bar_council_no") or user.get("sanad_number") or user.get("advocate_enrollment_number") or user.get("sanad_no") or "").strip())
        has_adv_gu = bool((user.get("advocate_name_gu") or "").strip())
        has_adv_en = bool((user.get("advocate_name_en") or "").strip())
        has_qual = bool((user.get("qualification") or user.get("advocate_qualification") or "").strip())
        has_office = bool((user.get("office_address") or user.get("advocate_address") or user.get("address") or "").strip())
        return bool(has_name and has_mobile and has_email and has_state and has_district and has_bar and has_adv_gu and has_adv_en and has_qual and has_office)
    return bool(has_name and has_mobile and has_email and has_state and has_district and user_type)


def _public_user(user: Optional[dict]) -> dict:
    """User object safe for clients: strips the password hash and flags whether a
    password is set (so the UI can offer Set Password for legacy OTP-only users)."""
    if not user or not isinstance(user, dict):
        return {}
    u = {k: v for k, v in user.items() if k not in ("_id", "password_hash", "_signup_bonus_result")}
    u["id"] = str(user.get("id") or "")
    u["has_password"] = bool(user.get("password_hash"))
    
    # Profile completeness evaluated authoritatively from saved professional fields
    is_complete = _is_profile_complete(user)
    u["profile_completed"] = is_complete
    u["is_profile_complete"] = is_complete
    unlimited = is_unlimited_user(user)
    u["unlimited_access"] = unlimited
    u["is_owner"] = is_owner_user(user)
    u["is_partner"] = is_partner_user(user)
    return u


async def gen_referral_code() -> str:
    """Generate a unique short referral code."""
    for _ in range(10):
        code = "NS" + secrets.token_hex(3).upper()
        _snap = await db.collection('users').document(code).get()
        exists = _snap.to_dict() if _snap.exists else None
        if not exists:
            return code
    return "NS" + secrets.token_hex(4).upper()


_KEYED_LOCKS_GUARD = threading.Lock()
_USER_BONUS_LOCKS: dict[str, asyncio.Lock] = {}
_IDENTITY_SIGNUP_LOCKS: dict[str, asyncio.Lock] = {}
_GOOGLE_PLAY_LOCKS: dict[str, asyncio.Lock] = {}
_RAZORPAY_LOCKS: dict[str, asyncio.Lock] = {}


def _get_keyed_lock(store: dict[str, asyncio.Lock], key: str) -> asyncio.Lock:
    try:
        loop = asyncio.get_running_loop()
        scoped_key = f"{id(loop)}:{key}"
    except RuntimeError:
        scoped_key = f"noloop:{key}"
    with _KEYED_LOCKS_GUARD:
        if len(store) > 4096:
            for k in [k for k, v in store.items() if not v.locked()][:2048]:
                store.pop(k, None)
        lock = store.get(scoped_key)
        if lock is None:
            lock = asyncio.Lock()
            store[scoped_key] = lock
        return lock


@asynccontextmanager
async def _identity_signup_guard(*keys: Optional[str]):
    norm_keys = sorted({str(k).strip().lower() for k in keys if k and str(k).strip()})
    async with AsyncExitStack() as stack:
        for k in norm_keys:
            await stack.enter_async_context(_get_keyed_lock(_IDENTITY_SIGNUP_LOCKS, k))
        yield


def _build_signup_bonus_tx_doc(user_id: str, credits: int, before_balance: int, after_balance: int, ts: str) -> dict:
    desc = SIGNUP_BONUS_DESCRIPTION if credits == SIGNUP_BONUS_CREDITS else f"Welcome Bonus – {credits} Free Credits"
    return {
        "id": f"signup_bonus_{user_id}",
        "user_id": user_id,
        "type": SIGNUP_BONUS_TXN_TYPE,
        "credits": credits,
        "credit_amount": credits,
        "amount": 0,
        "plan_name": desc,
        "description": desc,
        "balance_before": before_balance,
        "balance_after": after_balance,
        "reference": "SIGNUP_BONUS",
        "status": "success",
        "created_at": ts,
        "timestamp": ts,
    }


async def award_signup_bonus(user_id: str, credits: Optional[int] = None) -> dict:
    """Atomically and idempotently credit a genuinely new user's wallet once.

    Guarantees:
    - Uses Firestore @async_transactional when available (plus per-user asyncio lock).
    - Deterministic transaction id (`signup_bonus_<user_id>`) prevents duplicate awards.
    - Refuses retroactive awards on pre-existing users (`signup_bonus_eligible` must be True).
    - Adds onto any existing balance rather than overwriting purchased/referral credits.
    """
    if db is None or not user_id:
        return {"awarded": False, "already_awarded": False, "credits_awarded": 0, "balance": 0}

    bonus_credits = SIGNUP_BONUS_CREDITS if credits is None else max(0, int(credits))
    async with _get_keyed_lock(_USER_BONUS_LOCKS, user_id):
        user_ref = db.collection("users").document(user_id)
        txn_id = f"signup_bonus_{user_id}"
        txn_ref = db.collection("transactions").document(txn_id)

        existing_wallet_ref = None
        async for _w in db.collection("wallets").where(filter=firestore.FieldFilter("user_id", "==", user_id)).limit(1).stream():
            existing_wallet_ref = _w.reference if hasattr(_w, "reference") else db.collection("wallets").document(_w.id)
            break
        wallet_ref = existing_wallet_ref or db.collection("wallets").document(user_id)
        ts = now().isoformat()

        def _evaluate(user_snap, txn_snap, wallet_snap):
            if not user_snap.exists:
                return None, None, None, {"awarded": False, "already_awarded": False, "credits_awarded": 0, "balance": 0, "reason": "user_not_found"}
            u_data = user_snap.to_dict() or {}
            w_data = wallet_snap.to_dict() if wallet_snap.exists else None
            before_bal = int((w_data or {}).get("balance") or 0)

            if txn_snap.exists or u_data.get("signup_bonus_awarded") is True:
                return None, None, None, {"awarded": False, "already_awarded": True, "credits_awarded": 0, "balance": before_bal}

            if u_data.get("signup_bonus_eligible") is not True:
                return None, None, None, {"awarded": False, "already_awarded": False, "credits_awarded": 0, "balance": before_bal, "reason": "not_eligible"}

            if bonus_credits <= 0:
                wallet_payload = {
                    "id": (w_data or {}).get("id") or wallet_ref.id,
                    "user_id": user_id,
                    "balance": before_bal,
                    "free_credits_granted": int((w_data or {}).get("free_credits_granted") or 0),
                    "total_used": int((w_data or {}).get("total_used") or 0),
                    "updated_at": ts,
                }
                user_patch = {"signup_bonus_awarded": False, "signup_bonus_eligible": False, "wallet_balance": before_bal}
                return wallet_payload, None, user_patch, {"awarded": False, "already_awarded": False, "credits_awarded": 0, "balance": before_bal}

            after_bal = before_bal + bonus_credits
            prev_free = int((w_data or {}).get("free_credits_granted") or 0)
            wallet_payload = {
                "id": (w_data or {}).get("id") or wallet_ref.id,
                "user_id": user_id,
                "balance": after_bal,
                "free_credits_granted": prev_free + bonus_credits,
                "total_used": int((w_data or {}).get("total_used") or 0),
                "updated_at": ts,
            }
            txn_doc = _build_signup_bonus_tx_doc(user_id, bonus_credits, before_bal, after_bal, ts)
            user_patch = {
                "signup_bonus_awarded": True,
                "signup_bonus_eligible": False,
                "signup_bonus_amount": bonus_credits,
                "signup_bonus_at": ts,
                "wallet_balance": after_bal,
            }
            return wallet_payload, txn_doc, user_patch, {
                "awarded": True,
                "already_awarded": False,
                "credits_awarded": bonus_credits,
                "balance": after_bal,
                "transaction_id": txn_id,
            }

        tx_factory = getattr(db, "transaction", None)
        if callable(tx_factory):
            try:
                @firestore.async_transactional
                async def _txn_exec(tx):
                    u_snap = await user_ref.get(transaction=tx)
                    t_snap = await txn_ref.get(transaction=tx)
                    w_snap = await wallet_ref.get(transaction=tx)
                    w_payload, t_doc, u_patch, result = _evaluate(u_snap, t_snap, w_snap)
                    if w_payload is not None:
                        tx.set(wallet_ref, w_payload, merge=True)
                    if t_doc is not None:
                        tx.create(txn_ref, t_doc)
                    if u_patch is not None:
                        tx.set(user_ref, u_patch, merge=True)
                    return result

                tx = tx_factory()
                return await _txn_exec(tx)
            except (TypeError, AttributeError):
                pass

        u_snap = await user_ref.get()
        t_snap = await txn_ref.get()
        w_snap = await wallet_ref.get()
        w_payload, t_doc, u_patch, result = _evaluate(u_snap, t_snap, w_snap)
        if w_payload is not None:
            await wallet_ref.set(w_payload, merge=True)
        if t_doc is not None:
            await txn_ref.set(t_doc)
        if u_patch is not None:
            await user_ref.set(u_patch, merge=True)
        return result


async def _build_auth_payload(
    user: dict,
    *,
    token: str,
    refresh_token: Optional[str] = None,
    is_new: bool = False,
) -> dict:
    """Attach authoritative wallet balance and one-time welcome bonus flags to auth responses."""
    bonus_res = user.pop("_signup_bonus_result", None) if isinstance(user, dict) else None
    pub = _public_user(user)
    wallet_bal = None
    total_used = 0
    if isinstance(bonus_res, dict) and "balance" in bonus_res and bonus_res.get("awarded"):
        wallet_bal = int(bonus_res["balance"])
    elif db is not None and pub.get("id"):
        try:
            w_snap = await db.collection("wallets").where(filter=firestore.FieldFilter("user_id", "==", pub["id"])).limit(1).get()
            if w_snap:
                w_data = w_snap[0].to_dict() or {}
                wallet_bal = int(w_data.get("balance", 0))
                total_used = int(w_data.get("total_used", 0))
        except Exception:
            pass
    if wallet_bal is None:
        wallet_bal = int(user.get("wallet_balance", 0)) if isinstance(user, dict) else 0
    pub["wallet_balance"] = wallet_bal
    pub["total_credits_used"] = total_used

    awarded = bool(is_new and isinstance(bonus_res, dict) and bonus_res.get("awarded"))
    credits_awarded = int(bonus_res.get("credits_awarded", 0)) if awarded else 0
    welcome_msg = (
        (WELCOME_BONUS_MESSAGE if credits_awarded == SIGNUP_BONUS_CREDITS else f"Welcome to NyaySetu Pro! You have received {credits_awarded} FREE Credits.")
        if awarded
        else None
    )
    payload = {
        "token": token,
        "user": pub,
        "is_new": is_new,
        "signup_bonus_awarded": awarded,
        "credits_awarded": credits_awarded,
        "welcome_message": welcome_msg,
    }
    if refresh_token is not None:
        payload["refresh_token"] = refresh_token
    return payload


async def create_new_user(*, mobile: Optional[str] = None, email: Optional[str] = None,
                          name: Optional[str] = None, picture: Optional[str] = None,
                          provider: str = "mobile", password_hash: Optional[str] = None,
                          firebase_uid: Optional[str] = None, user_id: Optional[str] = None) -> dict:
    """Create a new user + atomically award one-time 50-credit signup bonus.

    IMPORTANT: absent optional identity fields (mobile/email/picture/firebase_uid)
    are OMITTED from the document rather than stored as null so queries never collide.
    """
    user_id = user_id or str(uuid.uuid4())
    code = await gen_referral_code()
    first_name, middle_name, last_name = None, None, None
    if name:
        parts = name.strip().split()
        if len(parts) == 1:
            first_name = parts[0]
        elif len(parts) == 2:
            first_name, last_name = parts[0], parts[1]
        elif len(parts) >= 3:
            first_name, middle_name, last_name = parts[0], " ".join(parts[1:-1]), parts[-1]

    # Newly created users must complete role & professional onboarding
    is_comp = False
    was_deleted = await _was_identity_previously_deleted(mobile=mobile, email=email, firebase_uid=firebase_uid)

    user = {
        "id": user_id,
        "name": name,
        "first_name": first_name,
        "middle_name": middle_name,
        "last_name": last_name,
        "gender": None,
        "dob": None,
        "provider": provider,
        "user_type": None,
        "bar_council_no": None,
        "state": None,
        "district": None,
        "court": None,
        "language_pref": "en",
        "theme_pref": "light",
        "token_version": 0,
        "referral_code": code,
        "referred_by": None,
        "favourite_courts": [],
        "created_at": now().isoformat(),
        "profile_completed": is_comp,
        "is_profile_complete": is_comp,
        "signup_bonus_awarded": False,
        "signup_bonus_eligible": not was_deleted,
    }
    if mobile is not None:
        user["mobile"] = mobile
    if email is not None:
        user["email"] = email
    if picture is not None:
        user["picture"] = picture
    if password_hash is not None:
        user["password_hash"] = password_hash
    if firebase_uid is not None:
        user["firebase_uid"] = firebase_uid
    is_owner = is_owner_user({"mobile": mobile, "email": email})
    user["unlimited_access"] = bool(is_owner)
    user["is_partner"] = bool(is_owner)
    user["is_owner"] = bool(is_owner)

    await db.collection('users').document(user_id).set(user.copy())

    if was_deleted:
        await db.collection('wallets').document(user_id).set({
            "id": user_id,
            "user_id": user_id,
            "balance": 0,
            "free_credits_granted": 0,
            "total_used": 0,
            "updated_at": now().isoformat(),
        })
        user["wallet_balance"] = 0
        user["_signup_bonus_result"] = {"awarded": False, "already_awarded": False, "credits_awarded": 0, "balance": 0}
        return user

    signup_credits = await _resolve_signup_credits()
    bonus_res = await award_signup_bonus(user_id, signup_credits)
    user["signup_bonus_awarded"] = bool(bonus_res.get("awarded"))
    user["signup_bonus_eligible"] = False
    user["wallet_balance"] = int(bonus_res.get("balance", 0))
    if bonus_res.get("awarded"):
        user["signup_bonus_amount"] = int(bonus_res.get("credits_awarded", signup_credits))
    user["_signup_bonus_result"] = bonus_res
    return user


async def _find_or_create_user_unlocked(
    *,
    mobile: Optional[str] = None,
    email: Optional[str] = None,
    firebase_uid: Optional[str] = None,
    name: Optional[str] = None,
    picture: Optional[str] = None,
    provider: str = "mobile",
    password_hash: Optional[str] = None,
) -> tuple[dict, bool]:
    """Lookup or create user atomically (caller holds _identity_signup_guard)."""
    clean_email = email.strip().lower() if email else None
    clean_mobile = mobile.strip() if mobile else None

    user = None
    if firebase_uid:
        _snaps = [d async for d in db.collection('users').where(filter=firestore.FieldFilter("firebase_uid", "==", firebase_uid)).limit(1).stream()]
        if _snaps:
            user = _snaps[0].to_dict()
            if user:
                user["id"] = user.get("id") or _snaps[0].id
    if not user and clean_email:
        _snaps = [d async for d in db.collection('users').where(filter=firestore.FieldFilter("email", "==", clean_email)).limit(1).stream()]
        if _snaps:
            user = _snaps[0].to_dict()
            if user:
                user["id"] = user.get("id") or _snaps[0].id
    if not user and clean_mobile:
        _snaps = [d async for d in db.collection('users').where(filter=firestore.FieldFilter("mobile", "==", clean_mobile)).limit(1).stream()]
        if _snaps:
            user = _snaps[0].to_dict()
            if user:
                user["id"] = user.get("id") or _snaps[0].id

    if user:
        return user, False

    claim_refs = []
    target_uid = str(uuid.uuid4())
    ts = now().isoformat()
    for kind, val in (("firebase_uid", firebase_uid), ("email", clean_email), ("mobile", clean_mobile)):
        marker = _identity_marker_id(kind, val)
        if not marker:
            continue
        c_ref = db.collection("signup_identity_claims").document(marker)
        if callable(getattr(c_ref, "create", None)):
            try:
                await c_ref.create({"user_id": target_uid, "kind": kind, "created_at": ts})
                claim_refs.append(c_ref)
            except Exception:
                try:
                    c_snap = await c_ref.get()
                    c_data = c_snap.to_dict() if c_snap.exists else None
                    existing_uid = (c_data or {}).get("user_id")
                    if existing_uid:
                        for _ in range(3):
                            u_snap = await db.collection("users").document(existing_uid).get()
                            if u_snap.exists:
                                u_dict = u_snap.to_dict()
                                if u_dict:
                                    u_dict["id"] = u_dict.get("id") or u_snap.id
                                    return u_dict, False
                            await asyncio.sleep(0.05)
                        await c_ref.set({"user_id": target_uid, "kind": kind, "created_at": ts})
                        claim_refs.append(c_ref)
                except Exception:
                    pass

    try:
        new_user = await create_new_user(
            user_id=target_uid,
            mobile=clean_mobile,
            email=clean_email,
            name=name,
            picture=picture,
            provider=provider,
            password_hash=password_hash,
            firebase_uid=firebase_uid,
        )
        return new_user, True
    except Exception:
        for c_ref in claim_refs:
            try:
                await c_ref.delete()
            except Exception:
                pass
        raise


async def _atomic_find_or_create_user(
    *,
    mobile: Optional[str] = None,
    email: Optional[str] = None,
    firebase_uid: Optional[str] = None,
    name: Optional[str] = None,
    picture: Optional[str] = None,
    provider: str = "mobile",
    password_hash: Optional[str] = None,
) -> tuple[dict, bool]:
    """Concurrency-safe user lookup/creation across identical identities.

    Serializes in-process concurrent requests via sorted identity locks and
    uses Firestore atomic `create` on `signup_identity_claims` when supported so
    concurrent requests cannot create duplicate accounts or duplicate bonuses.
    """
    clean_email = email.strip().lower() if email else None
    clean_mobile = mobile.strip() if mobile else None
    lock_keys = []
    if firebase_uid:
        lock_keys.append(f"fb:{firebase_uid}")
    if clean_email:
        lock_keys.append(f"email:{clean_email}")
    if clean_mobile:
        lock_keys.append(f"mobile:{clean_mobile}")

    async with _identity_signup_guard(*lock_keys):
        return await _find_or_create_user_unlocked(
            mobile=clean_mobile,
            email=clean_email,
            firebase_uid=firebase_uid,
            name=name,
            picture=picture,
            provider=provider,
            password_hash=password_hash,
        )


REFERRAL_REWARD = 10
LAUNCH_COUPON_CODES = {"LAUNCH50", "NYAY50", "NYAYSETU50"}
LAUNCH_COUPON_MAX_CLAIMS = 100
LAUNCH_COUPON_CREDITS = 50


async def apply_launch_coupon(code: str, new_user: dict) -> bool:
    """Apply the launch promo coupon for the first 100 new users.
    Grants 50 free template credits to the new user's wallet.
    Once 100 claims are reached, returns False and standard credits remain."""
    if db is None or not code or code.upper() not in LAUNCH_COUPON_CODES:
        return False
    if await _was_identity_previously_deleted(
        mobile=new_user.get("mobile"),
        email=new_user.get("email"),
        firebase_uid=new_user.get("firebase_uid"),
    ):
        return False
    
    clean_code = code.upper()
    try:
        coupon_ref = db.collection("coupons").document(clean_code)
        coupon_snap = await coupon_ref.get()
        coupon_data = coupon_snap.to_dict() if coupon_snap.exists else None
        current_claims = (coupon_data or {}).get("claimed_count", 0)
        
        if current_claims >= LAUNCH_COUPON_MAX_CLAIMS:
            # 100 slots exhausted: do nothing, user keeps standard default credits
            return False
        
        # Anti-abuse: check if this user already claimed it
        claim_id = f"{clean_code}_{new_user['id']}"
        claim_ref = db.collection("coupon_claims").document(claim_id)
        claim_snap = await claim_ref.get()
        if claim_snap.exists:
            return True
        
        # Record claim
        claim_doc = {
            "id": claim_id,
            "code": clean_code,
            "user_id": new_user["id"],
            "user_name": new_user.get("name"),
            "user_mobile": new_user.get("mobile"),
            "user_email": new_user.get("email"),
            "credits_granted": LAUNCH_COUPON_CREDITS,
            "created_at": now().isoformat(),
        }
        await claim_ref.set(claim_doc)
        
        # Atomically update coupon claimed count
        if not coupon_snap.exists:
            await coupon_ref.set({
                "code": clean_code,
                "credit_reward": LAUNCH_COUPON_CREDITS,
                "max_claims": LAUNCH_COUPON_MAX_CLAIMS,
                "claimed_count": 1,
                "active": True,
                "created_at": now().isoformat(),
                "updated_at": now().isoformat(),
            })
        else:
            await coupon_ref.update({
                "claimed_count": firestore.Increment(1),
                "updated_at": now().isoformat(),
            })
        
        # Update user's wallet to 50 free credits
        wallet_doc = None
        async for _d in db.collection("wallets").where(filter=firestore.FieldFilter("user_id", "==", new_user["id"])).limit(1).stream():
            wallet_doc = _d
            break
        
        if wallet_doc:
            cur_w = wallet_doc.to_dict() or {}
            cur_bal = int(cur_w.get("balance") or 0)
            cur_free = int(cur_w.get("free_credits_granted") or 0)
            await wallet_doc.reference.update({
                "balance": max(cur_bal, LAUNCH_COUPON_CREDITS),
                "free_credits_granted": max(cur_free, LAUNCH_COUPON_CREDITS),
                "updated_at": now().isoformat(),
            })
        else:
            await db.collection("wallets").document(str(uuid.uuid4())).set({
                "user_id": new_user["id"],
                "balance": LAUNCH_COUPON_CREDITS,
                "free_credits_granted": LAUNCH_COUPON_CREDITS,
                "total_used": 0,
                "updated_at": now().isoformat(),
            })
        
        # Record transaction log
        txn_id = f"txn_{uuid.uuid4().hex[:12]}"
        txn_doc = {
            "id": txn_id,
            "user_id": new_user["id"],
            "type": "launch_promo_grant",
            "coupon_code": clean_code,
            "amount": LAUNCH_COUPON_CREDITS,
            "description": f"Launch Offer: {LAUNCH_COUPON_CREDITS} Free Template Credits ({clean_code})",
            "status": "completed",
            "created_at": now().isoformat(),
        }
        await db.collection("transactions").document(txn_id).set(txn_doc)
        
        # Mark coupon on user profile
        await db.collection("users").document(new_user["id"]).set({
            "coupon_code": clean_code,
            "launch_promo_applied": True,
        }, merge=True)
        
        return True
    except Exception as e:
        logger.error(f"Error applying launch coupon {code}: {e}")
        return False


async def apply_referral(referral_code: Optional[str], new_user: dict):
    """Reward the referrer with free templates, or apply launch coupon.
    Anti-abuse: no self-referral, one reward per referred user."""
    if not referral_code:
        return
    if await _was_identity_previously_deleted(
        mobile=new_user.get("mobile"),
        email=new_user.get("email"),
        firebase_uid=new_user.get("firebase_uid"),
    ):
        return
    code = referral_code.strip().upper()
    
    # Check if this is a launch promo coupon
    if code in LAUNCH_COUPON_CODES:
        applied = await apply_launch_coupon(code, new_user)
        if applied:
            return
        # If 100 slots exhausted, user keeps default 5 signup credits
        return

    _d = [x async for x in db.collection('users').where(filter=firestore.FieldFilter('referral_code', '==', code)).limit(1).stream()]
    referrer = _d[0].to_dict() if _d else None
    if not referrer:
        return
    referrer["id"] = referrer.get("id") or _d[0].id
    # Prevent self-referral
    if referrer["id"] == new_user["id"]:
        return
    # Prevent duplicate reward for the same referred user
    _d2 = [x async for x in db.collection('referrals').where(filter=firestore.FieldFilter('referred_user_id', '==', new_user["id"])).limit(1).stream()]
    if _d2:
        return
    __doc = {
        "id": str(uuid.uuid4()),
        "referrer_id": referrer["id"],
        "referrer_code": code,
        "referred_user_id": new_user["id"],
        "reward": REFERRAL_REWARD,
        "status": "rewarded",
        "created_at": now().isoformat(),
    }
    __doc_id = __doc.get('id') or str(uuid.uuid4())
    __doc['id'] = __doc_id
    await db.collection('referrals').document(__doc_id).set(__doc)
    
    wallet_doc = None
    async for _d in db.collection("wallets").where(filter=firestore.FieldFilter("user_id", "==", referrer["id"])).limit(1).stream():
        wallet_doc = _d
        break
    if wallet_doc:
        await wallet_doc.reference.update({
            "balance": firestore.Increment(REFERRAL_REWARD),
            "updated_at": now().isoformat()
        })
    else:
        await db.collection("wallets").document(str(uuid.uuid4())).set({
            "user_id": referrer["id"],
            "balance": REFERRAL_REWARD,
            "total_used": 0,
            "updated_at": now().isoformat()
        })
    await db.collection('users').document(new_user["id"]).set({"referred_by": referrer["id"]}, merge=True)


# ============================================================
# AUTH (MOCK OTP + GOOGLE)
# ============================================================

SMS_REQUEST_TIMEOUT_SECONDS = 5  # explicit cap — production must never hang


def _mask_mobile(mobile: Optional[str]) -> str:
    digits = re.sub(r"\D", "", str(mobile or ""))
    if len(digits) <= 4:
        return "***"
    return ("*" * (len(digits) - 4)) + digits[-4:]


def _mask_email(email: Optional[str]) -> str:
    raw = str(email or "").strip()
    if "@" not in raw:
        return "***"
    local, domain = raw.split("@", 1)
    prefix = local[:1] if local else "*"
    return f"{prefix}***@{domain}"


async def send_sms(mobile: str, otp: str) -> None:
    """SMS provider abstraction. Real providers plug in here; when a provider is
    selected but not implemented, the exact required env vars are reported instead
    of inventing credentials. Every provider request uses an explicit timeout so
    an unreachable provider can never hang the HTTP request."""
    provider = SMS_PROVIDER
    if provider in ("", "console"):
        logger.info(f"[SMS-CONSOLE] Dev OTP generated for {_mask_mobile(mobile)}")
        return
    if provider == "twilio":
        # Example contract — activate only with real credentials from the operator.
        account_sid = os.environ.get("SMS_ACCOUNT_SID", "").strip()
        auth_token = os.environ.get("SMS_AUTH_TOKEN", "").strip()
        if not account_sid or not auth_token:
            raise NotImplementedError(
                "Twilio is selected but SMS_ACCOUNT_SID / SMS_AUTH_TOKEN are not set."
            )
        async with httpx.AsyncClient(timeout=SMS_REQUEST_TIMEOUT_SECONDS) as http:
            await http.post(
                f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json",
                data={"To": f"+91{mobile}", "From": os.environ.get("SMS_FROM", "").strip(), "Body": f"Your NyaySetu Pro OTP is {otp}"},
                auth=(account_sid, auth_token),
            )
        return
    raise NotImplementedError(
        f"SMS provider '{provider}' is not implemented. Configure SMS_PROVIDER and its "
        "credentials (e.g. SMS_ACCOUNT_SID, SMS_AUTH_TOKEN) in the environment."
    )


async def _issue_otp(mobile: str, kind: str) -> dict:
    """Shared OTP issuance (login, signup, password reset). Rate-limited, with an
    explicit resend cooldown. Returns the stored OTP doc keys for callers."""
    if len(mobile) < 10:
        raise HTTPException(400, "Invalid mobile number")
    if not rate_limit(f"otp_send:{mobile}", 5, 60):
        raise HTTPException(429, "Too many OTP requests. Please try again later.")

    _snap = await db.collection('otps').document(mobile).get()
    existing = _snap.to_dict() if _snap.exists else None
    if existing and existing.get("last_sent_at"):
        cooldown = await _get_setting("otp_resend_cooldown_seconds")
        elapsed = (now() - datetime.fromisoformat(existing["last_sent_at"])).total_seconds()
        if elapsed < cooldown:
            raise HTTPException(
                429,
                f"Please wait {int(cooldown - elapsed)}s before requesting another OTP.",
            )

    # Real random OTP in production via the configured SMS provider.
    # Fixed 123456 is development-only: never in declared production and never
    # on any Render deployment (even one missing ENVIRONMENT=production).
    if SMS_PROVIDER in ("", "console"):
        if not _DEV_OTP_ALLOWED:
            raise HTTPException(
                503,
                "OTP service is not configured. Please contact support.",
            )
        otp = "123456"
    else:
        otp = str(secrets.randbelow(1_000_000)).zfill(6)
        try:
            await send_sms(mobile, otp)
        except NotImplementedError as e:
            raise HTTPException(501, str(e))
        except (httpx.TimeoutException, TimeoutError) as e:
            logger.error(f"[OTP] SMS provider timeout for {_mask_mobile(mobile)}: {type(e).__name__}")
            raise HTTPException(503, "OTP service is temporarily unavailable. Please try again shortly.")
        except Exception as e:
            logger.error(f"[OTP] SMS provider failure for {_mask_mobile(mobile)}: {type(e).__name__}")
            raise HTTPException(503, "OTP service is temporarily unavailable. Please try again shortly.")

    ttl_seconds = await _get_setting("otp_ttl_seconds")
    await db.collection('otps').document(mobile).set({
            "mobile": mobile,
            "otp": otp,
            "kind": kind,
            "expires_at": (now() + timedelta(seconds=ttl_seconds)).isoformat(),
            # BSON date for the Mongo TTL index (TTL indexes ignore ISO strings)
            "ttl_at": now() + timedelta(seconds=ttl_seconds + 60),
            "attempts": 0,
            "last_sent_at": now().isoformat(),
        }, merge=True)
    logger.info(f"[OTP] {kind} OTP issued for {_mask_mobile(mobile)} via provider '{SMS_PROVIDER}'")
    return {"ttl_seconds": ttl_seconds}


@api.post("/auth/send-otp")
async def send_otp(req: SendOtpReq):
    mobile = req.mobile.strip()
    await _issue_otp(mobile, "login")
    return {
        "success": True,
        "message": "OTP sent successfully",
        "hint": "Use 123456 for testing" if _DEV_OTP_ALLOWED else None,
    }


@api.post("/auth/verify-otp")
async def verify_otp(req: VerifyOtpReq, request: Request = None, response: Response = None):
    mobile = req.mobile.strip()
    otp = req.otp.strip()
    if not rate_limit(f"otp_verify:{mobile}", 10, 60):
        raise HTTPException(429, "Too many OTP attempts. Please try again later.")

    async with _identity_signup_guard(f"mobile:{mobile}"):
        _snap = await db.collection('otps').document(mobile).get()
        doc = _snap.to_dict() if _snap.exists else None
        if not doc or doc.get("kind", "login") != "login":
            raise HTTPException(400, "No OTP requested for this number or OTP expired. Please request a new OTP.")
        if datetime.fromisoformat(doc["expires_at"]) < now():
            await db.collection('otps').document(mobile).delete()
            raise HTTPException(400, "OTP expired. Please request a new OTP.")
        max_attempts = await _get_setting("otp_max_attempts")
        if doc.get("attempts", 0) >= max_attempts:
            await db.collection('otps').document(mobile).delete()
            raise HTTPException(429, "Too many incorrect attempts. Please request a new OTP.")
        if doc.get("otp") != otp:
            await db.collection('otps').document(mobile).set({"attempts": firestore.Increment(1)}, merge=True)
            raise HTTPException(400, "Invalid OTP")

        await db.collection('otps').document(mobile).delete()

        user, is_new = await _find_or_create_user_unlocked(mobile=mobile, provider="mobile")
        if is_new:
            await apply_referral(req.referral_code, user)
        elif user.get("active") is False:
            raise HTTPException(403, "Account disabled. Contact support.")

    ip_address = request.client.host if request and request.client else None
    user_agent = request.headers.get("user-agent") if request else None
    session_id, refresh_token = await create_user_session(user["id"], ip_address, user_agent)
    token = make_token(user["id"], user.get("token_version", 0), session_id)

    if response:
        response.set_cookie(
            key="nyaysetu_refresh_token",
            value=refresh_token,
            httponly=True,
            secure=True,
            samesite="lax",
            max_age=USER_SESSION_EXPIRY_DAYS * 86400,
            path="/",
        )

    return await _build_auth_payload(user, token=token, refresh_token=refresh_token, is_new=is_new)


# ============================================================
# PASSWORD AUTH — register / login / forgot / reset / set
# ============================================================

@api.post("/auth/register")
async def register(req: RegisterReq, request: Request = None, response: Response = None):
    """Create an account with a password. OTP-verified (single-use) so the mobile
    number is confirmed before the account exists; no duplicate users are created.
    Returns the same JWT/session contract as OTP/Google auth (auto-login)."""
    mobile = req.mobile.strip()
    if len(mobile) < 10 or not mobile.isdigit():
        raise HTTPException(400, "Invalid mobile number")
    if len(req.password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters.")
    if not rate_limit(f"otp_verify:{mobile}", 10, 60):
        raise HTTPException(429, "Too many attempts. Please try again later.")

    email = (req.email or "").strip().lower() or None
    async with _identity_signup_guard(f"mobile:{mobile}", f"email:{email}" if email else None):
        _snap = await db.collection('otps').document(mobile).get()
        doc = _snap.to_dict() if _snap.exists else None
        if not doc or doc.get("kind", "login") != "login":
            raise HTTPException(400, "No OTP requested for this number or OTP expired. Please request a new OTP.")
        if datetime.fromisoformat(doc["expires_at"]) < now():
            await db.collection('otps').document(mobile).delete()
            raise HTTPException(400, "OTP expired. Please request a new OTP.")
        max_attempts = await _get_setting("otp_max_attempts")
        if doc.get("attempts", 0) >= max_attempts:
            await db.collection('otps').document(mobile).delete()
            raise HTTPException(429, "Too many incorrect attempts. Please request a new OTP.")
        if doc.get("otp") != req.otp.strip():
            await db.collection('otps').document(mobile).set({"attempts": firestore.Increment(1)}, merge=True)
            raise HTTPException(400, "Invalid OTP")
        await db.collection('otps').document(mobile).delete()

        _d = [x async for x in db.collection('users').where(filter=firestore.FieldFilter("mobile", "==", mobile)).limit(1).stream()]
        existing_user = _d[0].to_dict() if _d else None
        if existing_user:
            existing_user["id"] = existing_user.get("id") or _d[0].id
            if existing_user.get("active") is False:
                raise HTTPException(403, "Account disabled. Contact support.")
            # Attach password if existing user was OTP-only and lacks a password_hash
            if not existing_user.get("password_hash") and req.password:
                await db.collection('users').document(existing_user["id"]).set(
                    {"password_hash": hash_password(req.password)},
                    merge=True
                )
                existing_user["password_hash"] = True
            ip_address = request.client.host if request and request.client else None
            user_agent = request.headers.get("user-agent") if request else None
            session_id, refresh_token = await create_user_session(existing_user["id"], ip_address, user_agent)
            token = make_token(existing_user["id"], existing_user.get("token_version", 0), session_id)
            if response:
                response.set_cookie(
                    key="nyaysetu_refresh_token",
                    value=refresh_token,
                    httponly=True,
                    secure=True,
                    samesite="lax",
                    max_age=USER_SESSION_EXPIRY_DAYS * 86400,
                    path="/",
                )
            return await _build_auth_payload(existing_user, token=token, refresh_token=refresh_token, is_new=False)

        if email and (await db.collection('users').where(filter=firestore.FieldFilter("email", "==", email)).limit(1).get()):
            raise HTTPException(400, "Email already registered")

        user, is_new = await _find_or_create_user_unlocked(
            mobile=mobile,
            email=email,
            name=(req.name or "").strip() or None,
            provider="mobile",
            password_hash=hash_password(req.password),
        )
        if is_new:
            await apply_referral(req.referral_code, user)
        elif user.get("active") is False:
            raise HTTPException(403, "Account disabled. Contact support.")

    ip_address = request.client.host if request and request.client else None
    user_agent = request.headers.get("user-agent") if request else None
    session_id, refresh_token = await create_user_session(user["id"], ip_address, user_agent)
    token = make_token(user["id"], user.get("token_version", 0), session_id)

    if response:
        response.set_cookie(
            key="nyaysetu_refresh_token",
            value=refresh_token,
            httponly=True,
            secure=True,
            samesite="lax",
            max_age=USER_SESSION_EXPIRY_DAYS * 86400,
            path="/",
        )

    return await _build_auth_payload(user, token=token, refresh_token=refresh_token, is_new=is_new)


@api.post("/auth/login")
async def login(req: LoginReq, request: Request = None, response: Response = None):
    """Password login by mobile or email. Generic error on any mismatch so the
    response never reveals whether a user or which field was wrong. Rate-limited."""
    identifier = req.identifier.strip()
    if not identifier or not req.password:
        raise HTTPException(401, "Invalid mobile/email or password.")
    if not rate_limit(f"login:{identifier.lower()}", 5, 60):
        raise HTTPException(429, "Too many login attempts. Please wait before trying again.")

    user = None
    digits = re.sub(r"\D", "", identifier)
    if 10 <= len(digits) <= 12:
        m = digits[2:] if len(digits) == 12 and digits.startswith("91") else digits
        if len(m) == 10:
            _d = [x async for x in db.collection('users').where(filter=firestore.FieldFilter('mobile', '==', m)).limit(1).stream()]
            user = _d[0].to_dict() if _d else None
            if user:
                user["id"] = user.get("id") or _d[0].id
    if not user and "@" in identifier:
        _d = [x async for x in db.collection('users').where(filter=firestore.FieldFilter('email', '==', identifier.strip().lower())).limit(1).stream()]
        user = _d[0].to_dict() if _d else None
        if user:
            user["id"] = user.get("id") or _d[0].id

    if not user or not user.get("password_hash") or not verify_password(req.password, user["password_hash"]):
        raise HTTPException(401, "Invalid mobile/email or password.")
    if user.get("active") is False:
        raise HTTPException(403, "Account disabled. Contact support.")

    ip_address = request.client.host if request and request.client else None
    user_agent = request.headers.get("user-agent") if request else None
    session_id, refresh_token = await create_user_session(user["id"], ip_address, user_agent)
    token = make_token(user["id"], user.get("token_version", 0), session_id)

    if response:
        response.set_cookie(
            key="nyaysetu_refresh_token",
            value=refresh_token,
            httponly=True,
            secure=True,
            samesite="lax",
            max_age=USER_SESSION_EXPIRY_DAYS * 86400,
            path="/",
        )

    return await _build_auth_payload(user, token=token, refresh_token=refresh_token, is_new=False)


@api.post("/auth/forgot-password")
async def forgot_password(req: ForgotPasswordReq):
    """Send a password-reset notification to registered mobile or email. Returns generic
    message whether or not the account exists (no user enumeration)."""
    if req.email:
        clean_email = normalize_email(req.email)
        if not clean_email or "@" not in clean_email:
            raise HTTPException(400, "Please enter a valid email address.")
        if not rate_limit(f"forgot_email:{clean_email}", 5, 60):
            raise HTTPException(429, "Too many reset attempts. Please wait before trying again.")
        _d = [x async for x in db.collection('users').where(filter=firestore.FieldFilter('email', '==', clean_email)).limit(1).stream()]
        existing = _d[0].to_dict() if _d else None
        if not existing:
            logger.info(f"[forgot-password] no account for {_mask_email(clean_email)} — no reset sent")
        return {"success": True, "message": "If a matching account exists, a password reset email has been sent."}

    if not req.mobile:
        raise HTTPException(400, "Please provide a mobile number or email address.")

    mobile = req.mobile.strip()
    _d = [x async for x in db.collection('users').where(filter=firestore.FieldFilter('mobile', '==', mobile)).limit(1).stream()]
    existing = _d[0].to_dict() if _d else None
    if not existing:
        logger.info(f"[forgot-password] no account for {_mask_mobile(mobile)} — no OTP sent")
        return {"success": True, "message": "If a matching account exists, an OTP has been sent."}
    existing["id"] = existing.get("id") or _d[0].id
    if SMS_PROVIDER in ("", "console") and not _DEV_OTP_ALLOWED:
        return {"success": True, "message": "If a matching account exists, an OTP has been sent via Firebase Phone Verification."}
    await _issue_otp(mobile, "reset")
    return {"success": True, "message": "If a matching account exists, an OTP has been sent."}


@api.post("/auth/reset-password")
async def reset_password(req: ResetPasswordReq):
    """Verify a password-reset request and set a new password. Bumps token_version so
    previously issued JWTs are revoked.

    Supports two verification modes:
    1. Authoritative Firebase Auth (id_token): Cryptographically verified
       Firebase ID token from phone OTP or email password reset verification.
       Strictly checks account identity, distinguishes linked vs unlinked phone
       numbers to prevent account hijacking, updates authoritative bcrypt hash
       in Firestore, increments token_version to revoke all active sessions,
       and safely synchronizes Firebase Auth password if applicable.
    2. Legacy/Dev mock OTP (mobile + otp): Maintained for local test suites / dev mode.
    """
    if len(req.new_password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters.")

    # -------------------------------------------------------------
    # 1. Authoritative Firebase Auth Recovery (Phone or Email)
    # -------------------------------------------------------------
    if req.id_token:
        # Rate limit by token hash
        _rl_key = hashlib.sha256(req.id_token.encode("utf-8")).hexdigest()[:32]
        if not rate_limit(f"reset_firebase:{_rl_key}", 5, 60):
            raise HTTPException(429, "Too many reset attempts. Please wait before trying again.")

        info = await verify_firebase_id_token(req.id_token)
        phone = info.get("phone")
        email = info.get("email")

        # --- A) Phone OTP Recovery ---
        if phone:
            clean_phone = phone.replace(" ", "")
            if clean_phone.startswith("+91"):
                clean_phone = clean_phone[3:]

            if len(clean_phone) != 10 or not clean_phone.isdigit():
                raise HTTPException(400, "Invalid phone number format in verified token.")

            if not rate_limit(f"otp_verify:{clean_phone}", 10, 60):
                raise HTTPException(429, "Too many attempts. Please try again later.")

            # Query existing user in Firestore
            _d = [x async for x in db.collection('users').where(filter=firestore.FieldFilter('mobile', '==', clean_phone)).limit(1).stream()]
            user = _d[0].to_dict() if _d else None
            if not user:
                # Requirement 3 & 5.3: Unknown mobile MUST NOT create an account
                raise HTTPException(404, "No NyaySetu Pro account found registered with this mobile number.")

            user["id"] = user.get("id") or _d[0].id
            if user.get("active") is False:
                raise HTTPException(403, "Account disabled. Contact support.")

            existing_fb_uid = user.get("firebase_uid")
            token_uid = info.get("uid")

            # Identity Verification:
            # Category A: user.firebase_uid == token_uid -> Verified Phone Owner.
            # Category C: user.firebase_uid is None -> Legacy mobile account, safely link.
            # Category B: user.firebase_uid != token_uid (e.g. Google user) -> Verify if phone is linked in Firebase Auth!
            if existing_fb_uid and existing_fb_uid != token_uid:
                phone_is_linked = False
                try:
                    from firebase_admin import auth as fb_admin_auth
                    fb_user_record = fb_admin_auth.get_user(existing_fb_uid)
                    if fb_user_record.phone_number:
                        rec_phone = fb_user_record.phone_number.replace(" ", "")
                        if rec_phone.startswith("+91"):
                            rec_phone = rec_phone[3:]
                        if rec_phone == clean_phone:
                            phone_is_linked = True
                except Exception as e:
                    logger.warning(f"[reset-password] could not inspect Firebase Auth record for {existing_fb_uid}: {e}")

                if not phone_is_linked:
                    # Requirement 1B & 4: Unlinked Firestore profile phone must NOT hijack Google/Firebase accounts!
                    raise HTTPException(
                        403,
                        "This account is registered via Google or Email sign-in. To reset your password, please use your registered email address."
                    )

            # Update authoritative bcrypt password and increment token_version
            new_hash = hash_password(req.new_password)
            new_token_version = int(user.get("token_version", 0)) + 1
            user_updates = {
                "password_hash": new_hash,
                "token_version": new_token_version,
            }
            # If legacy user had no firebase_uid, safely link to verified token_uid
            if not existing_fb_uid and token_uid:
                user_updates["firebase_uid"] = token_uid

            # Atomic Firestore update
            await db.collection('users').document(user["id"]).set(user_updates, merge=True)

            # Safely synchronize Firebase Auth password if user has an email or existing Firebase user
            target_fb_uid = existing_fb_uid or token_uid
            if target_fb_uid:
                try:
                    from firebase_admin import auth as fb_admin_auth
                    fb_record = None
                    try:
                        fb_record = fb_admin_auth.get_user(target_fb_uid)
                    except Exception:
                        pass
                    if fb_record and fb_record.email:
                        fb_admin_auth.update_user(target_fb_uid, password=req.new_password)
                    elif user.get("email"):
                        try:
                            email_fb_user = fb_admin_auth.get_user_by_email(user["email"])
                            fb_admin_auth.update_user(email_fb_user.uid, password=req.new_password)
                        except Exception:
                            pass
                except Exception as e:
                    logger.warning(f"[reset-password] Firebase Auth password sync notice: {e}")

            return {"success": True, "message": "Password reset successfully. Please login with your new password."}

        # --- B) Email Recovery ---
        elif email and info.get("email_verified"):
            clean_email = normalize_email(email)
            if not rate_limit(f"reset_email:{clean_email}", 10, 60):
                raise HTTPException(429, "Too many attempts. Please try again later.")

            _d = [x async for x in db.collection('users').where(filter=firestore.FieldFilter('email', '==', clean_email)).limit(1).stream()]
            user = _d[0].to_dict() if _d else None
            if not user and info.get("uid"):
                _d = [x async for x in db.collection('users').where(filter=firestore.FieldFilter('firebase_uid', '==', info["uid"])).limit(1).stream()]
                user = _d[0].to_dict() if _d else None

            if not user:
                raise HTTPException(404, "No NyaySetu Pro account found registered with this email address.")

            user["id"] = user.get("id") or _d[0].id
            if user.get("active") is False:
                raise HTTPException(403, "Account disabled. Contact support.")

            existing_fb_uid = user.get("firebase_uid")
            token_uid = info.get("uid")

            # Update authoritative bcrypt password and increment token_version
            new_hash = hash_password(req.new_password)
            new_token_version = int(user.get("token_version", 0)) + 1
            user_updates = {
                "password_hash": new_hash,
                "token_version": new_token_version,
            }
            if not existing_fb_uid and token_uid:
                user_updates["firebase_uid"] = token_uid

            # Atomic Firestore update
            await db.collection('users').document(user["id"]).set(user_updates, merge=True)

            # Safely synchronize Firebase Auth password if user exists in Firebase Auth
            target_fb_uid = existing_fb_uid or token_uid
            if target_fb_uid:
                try:
                    from firebase_admin import auth as fb_admin_auth
                    fb_admin_auth.update_user(target_fb_uid, password=req.new_password)
                except Exception as e:
                    logger.warning(f"[reset-password] Firebase Auth password sync notice: {e}")

            return {"success": True, "message": "Password reset successfully. Please login with your new password."}

        else:
            raise HTTPException(400, "Firebase token does not contain a verified phone number or email address.")

    # -------------------------------------------------------------
    # 2. Legacy / Dev mock OTP (mobile + otp)
    # -------------------------------------------------------------
    if not req.mobile or not req.otp:
        raise HTTPException(400, "Missing verification credentials. Please provide id_token or mobile and otp.")

    mobile = req.mobile.strip()
    if not rate_limit(f"otp_verify:{mobile}", 10, 60):
        raise HTTPException(429, "Too many attempts. Please try again later.")

    _snap = await db.collection('otps').document(mobile).get()
    doc = _snap.to_dict() if _snap.exists else None
    if not doc:
        _d = [x async for x in db.collection('otps').where(filter=firestore.FieldFilter('mobile', '==', mobile)).limit(1).stream()]
        doc = _d[0].to_dict() if _d else None
    if not doc or doc.get("kind", "login") != "reset":
        raise HTTPException(400, "No password reset OTP requested or OTP expired. Please request a new OTP.")
    if datetime.fromisoformat(doc["expires_at"]) < now():
        await db.collection('otps').document(mobile).delete()
        raise HTTPException(400, "OTP expired. Please request a new OTP.")
    max_attempts = await _get_setting("otp_max_attempts")
    if doc.get("attempts", 0) >= max_attempts:
        await db.collection('otps').document(mobile).delete()
        raise HTTPException(429, "Too many incorrect attempts. Please request a new OTP.")
    if doc.get("otp") != req.otp.strip():
        await db.collection('otps').document(mobile).set({"attempts": firestore.Increment(1)}, merge=True)
        raise HTTPException(400, "Invalid OTP")
    await db.collection('otps').document(mobile).delete()

    _d = [x async for x in db.collection('users').where(filter=firestore.FieldFilter('mobile', '==', mobile)).limit(1).stream()]
    user = _d[0].to_dict() if _d else None
    if not user:
        raise HTTPException(400, "No account found for this mobile number.")
    user["id"] = user.get("id") or _d[0].id
    if user.get("active") is False:
        raise HTTPException(403, "Account disabled. Contact support.")

    new_hash = hash_password(req.new_password)
    await db.collection('users').document(user["id"]).set(
        {"password_hash": new_hash, "token_version": int(user.get("token_version", 0)) + 1},
        merge=True
    )
    return {"success": True, "message": "Password reset successfully. Please login with your new password."}


@api.post("/auth/set-password")
async def set_password(req: SetPasswordReq, user=Depends(get_user)):
    """Authenticated: set a password on an existing (OTP-only) account so the user
    can also login with mobile/email + password."""
    if len(req.new_password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters.")
    await db.collection('users').document(user["id"]).set(
        {"password_hash": hash_password(req.new_password)},
        merge=True
    )
    return {"success": True, "message": "Password set successfully. You can now login with your mobile/email and password."}


@api.post("/auth/refresh")
async def refresh_user_token(
    req: Optional[UserRefreshReq] = None,
    authorization: Optional[str] = Header(None),
    nyaysetu_refresh_token: Optional[str] = Cookie(None),
    response: Response = None,
):
    """Silent token renewal: validates the persistent 90-day refresh session,
    extends sliding expiration, and issues a fresh 15-minute access token."""
    raw_refresh = None
    if req and req.refresh_token:
        raw_refresh = req.refresh_token.strip()
    elif authorization and authorization.startswith("Bearer "):
        raw_refresh = authorization.split(" ", 1)[1].strip()
    elif nyaysetu_refresh_token:
        raw_refresh = nyaysetu_refresh_token.strip()

    if not raw_refresh:
        raise HTTPException(401, "Missing refresh token")

    token_hash = hashlib.sha256(raw_refresh.encode("utf-8")).hexdigest()
    session = None
    session_ref = None
    async for _d in db.collection('user_sessions').where(filter=firestore.FieldFilter('token_hash', '==', token_hash)).limit(1).stream():
        session = _d.to_dict()
        session_ref = _d.reference
        break
    if not session:
        raise HTTPException(401, "Invalid refresh token")
    if session.get("revoked"):
        raise HTTPException(401, "Session has been revoked")
    if datetime.fromisoformat(session["expires_at"]) < now():
        raise HTTPException(401, "Session has expired")

    _snap = await db.collection('users').document(session["user_id"]).get()
    user = _snap.to_dict() if _snap.exists else None
    if not user:
        raise HTTPException(401, "User not found")
    user["id"] = user.get("id") or session["user_id"]
    if user.get("active") is False:
        raise HTTPException(401, "Account disabled. Contact support.")

    # Update last_used_at and extend sliding expiration by 90 days
    new_expires = now() + timedelta(days=USER_SESSION_EXPIRY_DAYS)
    if session_ref:
        await session_ref.set(
            {"last_used_at": now().isoformat(), "expires_at": new_expires.isoformat()},
            merge=True
        )

    access_token = make_token(user["id"], user.get("token_version", 0), session.get("id"))
    if response:
        response.set_cookie(
            key="nyaysetu_refresh_token",
            value=raw_refresh,
            httponly=True,
            secure=True,
            samesite="lax",
            max_age=USER_SESSION_EXPIRY_DAYS * 86400,
            path="/",
        )

    return await _build_auth_payload(
        user,
        token=access_token,
        refresh_token=raw_refresh,
        is_new=False,
    )


@api.post("/auth/logout")
async def logout_user(
    req: Optional[UserRefreshReq] = None,
    authorization: Optional[str] = Header(None),
    nyaysetu_refresh_token: Optional[str] = Cookie(None),
    response: Response = None,
):
    """Explicit logout: revokes the persistent session in MongoDB and clears the refresh cookie."""
    raw_refresh = None
    if req and req.refresh_token:
        raw_refresh = req.refresh_token.strip()
    elif authorization and authorization.startswith("Bearer "):
        raw_refresh = authorization.split(" ", 1)[1].strip()
    elif nyaysetu_refresh_token:
        raw_refresh = nyaysetu_refresh_token.strip()

    if raw_refresh:
        token_hash = hashlib.sha256(raw_refresh.encode("utf-8")).hexdigest()
        _snap_gen = db.collection('user_sessions').where(filter=firestore.FieldFilter("token_hash", "==", token_hash)).limit(1).stream()
        _docs = [d async for d in _snap_gen]
        if _docs:
            await db.collection('user_sessions').document(_docs[0].id).set(
                {"revoked": True, "revoked_at": now().isoformat()},
                merge=True
            )

    if response:
        response.delete_cookie(key="nyaysetu_refresh_token", path="/")

    return {"success": True, "message": "Logged out successfully"}


@api.post("/auth/google-session")
async def google_session(req: GoogleSessionReq):
    """LEGACY: exchange an OAuth session_id for our JWT (Emergent-era clients).

    Kept for backward compatibility. Production fails safe — GOOGLE_SESSION_URL
    must be explicitly configured; it is never silently pointed at a third-party
    demo endpoint. New clients use the native POST /api/auth/google flow."""
    if not GOOGLE_SESSION_URL:
        raise HTTPException(503, "Google OAuth is not configured.")
    async with httpx.AsyncClient(timeout=15) as http:
        try:
            r = await http.get(GOOGLE_SESSION_URL, headers={"X-Session-ID": req.session_id})
        except Exception:
            raise HTTPException(401, "Auth service unavailable")
    if r.status_code != 200:
        raise HTTPException(401, "Invalid or expired session")
    data = r.json()
    email = (data.get("email") or "").strip().lower()
    name = data.get("name")
    picture = data.get("picture")
    if not email:
        raise HTTPException(401, "Email not provided by Google")

    user, is_new = await _atomic_find_or_create_user(
        email=email,
        name=name,
        picture=picture,
        provider="google",
    )
    if is_new:
        await apply_referral(req.referral_code, user)
    elif user.get("active") is False:
        raise HTTPException(403, "Account disabled. Contact support.")
    else:
        # Keep profile fresh without overwriting user customizations
        updates = {}
        if name and not user.get("name"):
            updates["name"] = name
        if picture and not user.get("picture"):
            updates["picture"] = picture
        if updates:
            await db.collection('users').document(user["id"]).set(updates, merge=True)
            user.update(updates)

    token = make_token(user["id"], user.get("token_version", 0))
    return await _build_auth_payload(user, token=token, is_new=is_new)


async def _google_token_exchange(code: str, redirect_uri: str) -> tuple:
    """POST the authorization code to Google's token endpoint (network stub point)."""
    async with httpx.AsyncClient(timeout=15) as http:
        r = await http.post(
            GOOGLE_OAUTH_TOKEN_URL,
            data={
                "code": code,
                "client_id": GOOGLE_OAUTH_CLIENT_ID,
                "client_secret": GOOGLE_OAUTH_CLIENT_SECRET,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
    try:
        body = r.json()
    except Exception:
        body = {}
    return r.status_code, body


async def _google_userinfo(access_token: str) -> tuple:
    """Fetch verified identity from Google's userinfo endpoint (network stub point)."""
    async with httpx.AsyncClient(timeout=15) as http:
        u = await http.get(
            GOOGLE_OAUTH_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
        )
    try:
        body = u.json()
    except Exception:
        body = {}
    return u.status_code, body


@api.post("/auth/google")
async def google_code_exchange(req: GoogleCodeReq, request: Request = None, response: Response = None):
    """Native Google OAuth Authorization Code exchange (replaces Emergent flow).

    The frontend opens Google's consent URL directly and sends the returned
    authorization `code`. We exchange it for tokens server-side (the client
    secret never leaves this backend), fetch verified identity from Google's
    userinfo endpoint, then upsert the user by verified email — same JWT/session
    contract as the rest of auth. Fails safe (503) when the OAuth client is not
    configured; no default or invented credentials are ever used.
    """
    if not GOOGLE_OAUTH_CLIENT_ID or not GOOGLE_OAUTH_CLIENT_SECRET:
        raise HTTPException(
            503,
            "Google OAuth is not configured. Set GOOGLE_OAUTH_CLIENT_ID and "
            "GOOGLE_OAUTH_CLIENT_SECRET in the backend environment to enable it.",
        )
    try:
        status, tok = await _google_token_exchange(req.code, req.redirect_uri)
    except Exception:
        raise HTTPException(503, "Google OAuth service unavailable")
    if status != 200:
        raise HTTPException(401, "Invalid or expired Google authorization code")
    access_token = tok.get("access_token")
    if not access_token:
        raise HTTPException(401, "Google did not return an access token")

    try:
        u_status, info = await _google_userinfo(access_token)
    except Exception:
        raise HTTPException(503, "Google OAuth service unavailable")
    if u_status != 200:
        raise HTTPException(401, "Unable to verify Google identity")
    email = (info.get("email") or "").strip().lower()
    if not email or not info.get("email_verified"):
        raise HTTPException(401, "Email not verified by Google")
    name = info.get("name")
    picture = info.get("picture")

    user, is_new = await _atomic_find_or_create_user(
        email=email,
        name=name,
        picture=picture,
        provider="google",
    )
    if is_new:
        await apply_referral(req.referral_code, user)
    elif user.get("active") is False:
        raise HTTPException(403, "Account disabled. Contact support.")
    else:
        # Keep profile fresh without overwriting user customizations
        updates = {}
        if name and not user.get("name"):
            updates["name"] = name
        if picture and not user.get("picture"):
            updates["picture"] = picture
        if updates:
            await db.collection('users').document(user["id"]).set(updates, merge=True)
            user.update(updates)

    ip_address = request.client.host if request and request.client else None
    user_agent = request.headers.get("user-agent") if request else None
    session_id, refresh_token = await create_user_session(user["id"], ip_address, user_agent)
    token = make_token(user["id"], user.get("token_version", 0), session_id)

    if response:
        response.set_cookie(
            key="nyaysetu_refresh_token",
            value=refresh_token,
            httponly=True,
            secure=True,
            samesite="lax",
            max_age=USER_SESSION_EXPIRY_DAYS * 86400,
            path="/",
        )

    return await _build_auth_payload(
        user,
        token=token,
        refresh_token=refresh_token,
        is_new=is_new,
    )


# ============================================================
# FIREBASE AUTH — verified ID-token exchange
# ============================================================

async def _get_firebase_certs() -> dict:
    """Fetch Firebase public signing keys (x509 certs), cached for 5 minutes.
    These are the keys Firebase uses to sign ID tokens; verification against
    them is the officially documented path for servers without a service
    account. Google rotates these keys, so a missing `kid` triggers a refresh.
    Never logs the keys or any token."""
    global _firebase_certs, _firebase_certs_fetched_at
    now_ts = time.time()
    if _firebase_certs and _firebase_certs_fetched_at and now_ts - _firebase_certs_fetched_at < 300:
        return _firebase_certs
    async with httpx.AsyncClient(timeout=10) as http:
        r = await http.get(FIREBASE_CERT_URL)
    if r.status_code != 200:
        raise HTTPException(503, "Firebase authentication service unavailable")
    _firebase_certs = r.json()
    _firebase_certs_fetched_at = now_ts
    return _firebase_certs


def _firebase_cert_to_key(cert_pem: str):
    """Turn a Firebase public signing key into a key PyJWT can verify against.

    The Google cert endpoint returns x509 CERTIFICATES (PEM) — PyJWT's RS256
    path parses `BEGIN PUBLIC KEY`, not certificates — so parse the x509 and
    take its public key. Some callers (tests) provide a plain public-key PEM,
    which we accept as a fallback.
    """
    try:
        return load_pem_x509_certificate(cert_pem.encode()).public_key()
    except Exception:
        return load_pem_public_key(cert_pem.encode())


def _verify_firebase_token_sync(id_token: str, cert_pem: str) -> dict:
    """RS256-verify a Firebase ID token with Firebase's public cert."""
    claims = jwt.decode(
        id_token,
        _firebase_cert_to_key(cert_pem),
        algorithms=["RS256"],
        audience=FIREBASE_PROJECT_ID,
        issuer=f"https://securetoken.google.com/{FIREBASE_PROJECT_ID}",
    )
    return claims


async def verify_firebase_id_token(id_token: str) -> dict:
    """Verify a Firebase ID token server-side and return the verified identity.

    Enforces: RS256 signature against Firebase's public key, `aud` == project
    id, `iss` == securetoken.google.com/<project>, expiry, and presence of a
    `uid`. The returned email/phone come from the VERIFIED token claims — never
    from anything the client sends separately.
    """
    if not FIREBASE_PROJECT_ID:
        raise HTTPException(503, "Firebase authentication is not configured on the server.")
    try:
        header = jwt.get_unverified_header(id_token)
        kid = header.get("kid")
    except Exception:
        raise HTTPException(401, "Invalid Firebase token")
    if not kid:
        raise HTTPException(401, "Invalid Firebase token")
    certs = await _get_firebase_certs()
    cert_pem = certs.get(kid)
    # Key rotation: refresh once in case a fresh kid appeared since our cache.
    if not cert_pem:
        _firebase_certs_fetched_at = 0.0
        certs = await _get_firebase_certs()
        cert_pem = certs.get(kid)
    if not cert_pem:
        raise HTTPException(401, "Invalid Firebase token")
    try:
        claims = _verify_firebase_token_sync(id_token, cert_pem)
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "Firebase token expired. Please sign in again.")
    except Exception:
        raise HTTPException(401, "Invalid Firebase token")
    # Firebase ID tokens carry the uid in `sub` (and legacy `user_id`) — there
    # is no `uid` claim. Accept all three for robustness.
    uid = claims.get("uid") or claims.get("user_id") or claims.get("sub")
    if not uid:
        raise HTTPException(401, "Invalid Firebase token")
    return {
        "uid": uid,
        "email": ((claims.get("email") or "").strip().lower() or None),
        "email_verified": bool(claims.get("email_verified")),
        "phone": claims.get("phone_number"),
        "name": claims.get("name"),
        "picture": claims.get("picture"),
        "provider": (claims.get("firebase") or {}).get("sign_in_provider"),
    }


@api.post("/auth/firebase")
async def firebase_auth(req: FirebaseAuthReq, request: Request = None, response: Response = None):
    """Exchange a verified Firebase ID token for the existing NyaySetu session.

    Flow: Firebase client SDK authenticates (email/password, phone OTP, or
    Google) -> the client sends ONLY the Firebase ID token -> we verify it
    server-side -> find or link the NyaySetu user by verified identity
    (firebase_uid -> email -> phone) -> issue the existing NyaySetu JWT.
    The frontend-supplied identity is never trusted; everything comes from the
    verified token claims. Fails safe (503) when FIREBASE_PROJECT_ID is unset.
    """
    if not FIREBASE_PROJECT_ID:
        raise HTTPException(
            503,
            "Firebase authentication is not configured on the server. Set "
            "FIREBASE_PROJECT_ID in the backend environment to enable it.",
        )
    # Hash the token for the rate-limit key (never store/log the raw token; the
    # first characters of JWTs are a shared header so a prefix key would lump
    # unrelated attempts into one bucket).
    _rl_key = hashlib.sha256(req.id_token.encode("utf-8")).hexdigest()[:32]
    if not rate_limit(f"firebase_auth:{_rl_key}", 5, 60):
        raise HTTPException(429, "Too many login attempts. Please wait before trying again.")
    info = await verify_firebase_id_token(req.id_token)

    verified_email = info["email"].strip().lower() if (info["email"] and info["email_verified"]) else None
    raw_phone = info["phone"].replace(" ", "") if info["phone"] else None
    if raw_phone and raw_phone.startswith("+91"):
        raw_phone = raw_phone[3:]
    valid_mobile = raw_phone if (raw_phone and len(raw_phone) == 10) else None

    user = None
    is_new = False
    if raw_phone and not valid_mobile:
        _snaps = [d async for d in db.collection('users').where(filter=firestore.FieldFilter("mobile", "==", raw_phone)).limit(1).stream()]
        if _snaps:
            user = _snaps[0].to_dict()
            if user:
                user["id"] = user.get("id") or _snaps[0].id
    if not user:
        user, is_new = await _atomic_find_or_create_user(
            mobile=valid_mobile,
            email=verified_email,
            firebase_uid=info["uid"],
            name=info["name"],
            picture=info["picture"],
            provider="firebase",
        )

    if is_new:
        await apply_referral(req.referral_code, user)
    elif user.get("active") is False:
        raise HTTPException(403, "Account disabled. Contact support.")
    else:
        # Existing user signing in via Firebase — link the UID and keep profile fresh.
        updates = {"firebase_uid": info["uid"]}
        if info["name"] and not user.get("name"):
            updates["name"] = info["name"]
        if info["picture"]:
            updates["picture"] = info["picture"]
        await db.collection('users').document(user["id"]).set(updates, merge=True)
        user.update(updates)

    ip_address = request.client.host if request and request.client else None
    user_agent = request.headers.get("user-agent") if request else None
    session_id, refresh_token = await create_user_session(user["id"], ip_address, user_agent)
    token = make_token(user["id"], user.get("token_version", 0), session_id)

    if response:
        response.set_cookie(
            key="nyaysetu_refresh_token",
            value=refresh_token,
            httponly=True,
            secure=True,
            samesite="lax",
            max_age=USER_SESSION_EXPIRY_DAYS * 86400,
            path="/",
        )

    return await _build_auth_payload(
        user,
        token=token,
        refresh_token=refresh_token,
        is_new=is_new,
    )


# ============================================================
# PROFILE
# ============================================================

def _identity_marker_id(kind: str, value: Optional[str]) -> Optional[str]:
    clean = (value or "").strip().lower()
    if kind == "mobile":
        digits = re.sub(r"\D", "", clean)
        if len(digits) == 12 and digits.startswith("91"):
            digits = digits[2:]
        clean = digits
    if not clean:
        return None
    return f"{kind}_{hashlib.sha256(clean.encode('utf-8')).hexdigest()}"


async def _was_identity_previously_deleted(
    *,
    mobile: Optional[str] = None,
    email: Optional[str] = None,
    firebase_uid: Optional[str] = None,
) -> bool:
    if db is None:
        return False
    for kind, val in (("mobile", mobile), ("email", email), ("firebase_uid", firebase_uid)):
        marker_id = _identity_marker_id(kind, val)
        if marker_id:
            try:
                snap = await db.collection("deleted_account_markers").document(marker_id).get()
                if snap.exists:
                    return True
            except Exception:
                pass
    return False


async def _delete_collection_by_user(coll_name: str, user_id: str) -> int:
    if db is None:
        return 0
    deleted = 0
    seen_ids = set()
    while True:
        raw_batch = [
            doc async for doc in db.collection(coll_name)
            .where(filter=firestore.FieldFilter("user_id", "==", user_id))
            .limit(500)
            .stream()
        ]
        batch = [doc for doc in raw_batch if doc.id not in seen_ids]
        if not batch:
            break
        for doc in batch:
            seen_ids.add(doc.id)
        await asyncio.gather(*(db.collection(coll_name).document(doc.id).delete() for doc in batch))
        deleted += len(batch)
        if len(raw_batch) < 500:
            break
    return deleted


@api.get("/profile/me")
async def me(user=Depends(get_user)):
    pub = _public_user(user)
    try:
        w_snap = await db.collection("wallets").where(filter=firestore.FieldFilter("user_id", "==", user["id"])).limit(1).get()
        if w_snap:
            w = w_snap[0].to_dict()
            pub["wallet_balance"] = w.get("balance", 0)
            pub["total_credits_used"] = w.get("total_used", 0)
        else:
            pub["wallet_balance"] = 0
            pub["total_credits_used"] = 0
    except Exception:
        pub["wallet_balance"] = 0
        pub["total_credits_used"] = 0
    return pub


@api.delete("/profile/me")
@api.post("/auth/delete-account")
async def delete_my_account(response: Response = None, user=Depends(get_user)):
    """Permanently delete the authenticated user's account and personal data."""
    if db is None:
        raise HTTPException(503, "Database service unavailable")
    uid = user["id"]

    # Record non-PII SHA-256 identity markers so re-registration cannot farm free signup credits.
    now_iso = now().isoformat()
    marker_tasks = []
    for kind, val in (("mobile", user.get("mobile")), ("email", user.get("email")), ("firebase_uid", user.get("firebase_uid"))):
        marker_id = _identity_marker_id(kind, val)
        if marker_id:
            marker_tasks.append(
                db.collection("deleted_account_markers").document(marker_id).set({"created_at": now_iso})
            )
            marker_tasks.append(
                db.collection("signup_identity_claims").document(marker_id).delete()
            )

    # Strip PII fields from all coupon claims belonging to this user while preserving claim counts.
    async def _anonymize_coupon_claims():
        seen_claims = set()
        while True:
            claims = [
                doc async for doc in db.collection("coupon_claims")
                .where(filter=firestore.FieldFilter("user_id", "==", uid))
                .limit(500)
                .stream()
            ]
            new_claims = [doc for doc in claims if doc.id not in seen_claims]
            if not new_claims:
                break
            pending = []
            for doc in new_claims:
                seen_claims.add(doc.id)
                if not (doc.to_dict() or {}).get("anonymized_at"):
                    pending.append(doc)
            if pending:
                await asyncio.gather(*(
                    db.collection("coupon_claims").document(doc.id).set(
                        {"user_name": None, "user_mobile": None, "user_email": None, "anonymized_at": now_iso},
                        merge=True,
                    )
                    for doc in pending
                ))
            if len(claims) < 500 or not pending:
                break

    child_tasks = [
        *marker_tasks,
        _anonymize_coupon_claims(),
        *(_delete_collection_by_user(c, uid) for c in ("cases", "drafts", "applications", "notifications", "feedbacks", "user_sessions", "wallets")),
    ]
    if user.get("mobile"):
        raw_mob = str(user["mobile"]).strip()
        otp_keys = {raw_mob}
        dig = re.sub(r"\D", "", raw_mob)
        if len(dig) == 12 and dig.startswith("91"):
            otp_keys.add(dig[2:])
        for k in otp_keys:
            child_tasks.append(db.collection("otps").document(k).delete())

    results = await asyncio.gather(*child_tasks, return_exceptions=True)
    failures = [r for r in results if isinstance(r, Exception)]
    if failures:
        logger.error(f"[delete-account] Aborted deleting user doc {uid} due to child cleanup failures: {failures}")
        raise HTTPException(503, "Could not complete account deletion. Please try again.")

    await db.collection("users").document(uid).delete()
    invalidate_user_session_cache(uid)

    fb_uid = user.get("firebase_uid")
    if fb_uid:
        try:
            from firebase_admin import auth as fb_admin_auth
            fb_admin_auth.delete_user(fb_uid)
        except Exception as e:
            logger.warning(f"[delete-account] Firebase Auth cleanup notice for {uid}: {e}")

    if response:
        response.delete_cookie(key="nyaysetu_refresh_token", path="/")

    return {"success": True, "message": "Account and personal data permanently deleted."}

@api.post("/profile/update")
@api.put("/profile/update")
@api.patch("/profile/update")
@api.patch("/profile")
async def update_profile(req: ProfileUpdate, user=Depends(get_user)):
    updates = {k: v for k, v in req.model_dump().items() if v is not None}

    first = (updates.get("first_name") or user.get("first_name") or "").strip()
    middle = (updates.get("middle_name") or user.get("middle_name") or "").strip()
    last = (updates.get("last_name") or user.get("last_name") or "").strip()

    if first or last:
        full = " ".join([p for p in [first, middle, last] if p]).strip()
        if full:
            updates["name"] = full
            u_type = (updates.get("user_type") or user.get("user_type") or "").strip()
            if "advocate_name_en" not in updates and not user.get("advocate_name_en"):
                if u_type == "Advocate":
                    updates["advocate_name_en"] = f"Adv. {full}"
                elif u_type:
                    updates["advocate_name_en"] = full

    if "email" in updates and updates["email"]:
        clean_email = str(updates["email"]).strip()
        if "@" not in clean_email or "." not in clean_email.split("@")[-1]:
            raise HTTPException(400, "Please enter a valid email address.")
        updates["email"] = clean_email
        updates["advocate_email"] = clean_email
    elif "advocate_email" in updates and updates["advocate_email"]:
        clean_email = str(updates["advocate_email"]).strip()
        if "@" not in clean_email or "." not in clean_email.split("@")[-1]:
            raise HTTPException(400, "Please enter a valid email address.")
        updates["email"] = clean_email
        updates["advocate_email"] = clean_email

    if "qualification" in updates or "advocate_qualification" in updates:
        qual = (updates.get("qualification") or updates.get("advocate_qualification") or "").strip()
        updates["qualification"] = qual
        updates["advocate_qualification"] = qual

    if "office_address" in updates or "advocate_address" in updates or "address" in updates:
        addr = (updates.get("office_address") or updates.get("advocate_address") or updates.get("address") or "").strip()
        updates["office_address"] = addr
        updates["advocate_address"] = addr

    if "bar_council_no" in updates or "sanad_number" in updates or "advocate_enrollment_number" in updates:
        bar_no = (updates.get("bar_council_no") or updates.get("sanad_number") or updates.get("advocate_enrollment_number") or updates.get("sanad_no") or "").strip()
        updates["bar_council_no"] = bar_no
        updates["sanad_number"] = bar_no
        updates["advocate_enrollment_number"] = bar_no
        updates["sanad_no"] = bar_no

    if "mobile" in updates and updates["mobile"]:
        clean_mobile = re.sub(r"\D", "", str(updates["mobile"]))
        if clean_mobile.startswith("91") and len(clean_mobile) == 12:
            clean_mobile = clean_mobile[2:]
        if len(clean_mobile) != 10 or not clean_mobile[0] in "6789":
            raise HTTPException(400, "Please enter a valid 10-digit Indian mobile number.")
        if clean_mobile != user.get("mobile"):
            _d = [x async for x in db.collection('users').where(filter=firestore.FieldFilter('mobile', '==', clean_mobile)).limit(2).stream()]
            existing = None
            for x in _d:
                doc = x.to_dict() or {}
                doc_id = doc.get("id") or x.id
                if doc_id != user.get("id"):
                    existing = doc
                    break
            if existing:
                raise HTTPException(400, "This mobile number is already registered with another account.")
        updates["mobile"] = clean_mobile
        updates["advocate_mobile"] = clean_mobile

    if "user_type" in updates and updates["user_type"]:
        valid_roles = ["Advocate", "Legal Professional", "Law Student", "Other"]
        if updates["user_type"] not in valid_roles:
            raise HTTPException(400, f"Invalid User Type. Choose from: {', '.join(valid_roles)}")
        if updates["user_type"] == "Advocate":
            bar_no = updates.get("bar_council_no") or user.get("bar_council_no")
            if "bar_council_no" in updates and not (updates["bar_council_no"] or "").strip():
                raise HTTPException(400, "Bar Council / Enrollment Number is required for Advocates.")

    # Merged user state for authoritative completeness check
    merged = {**user, **updates}
    merged_type = (merged.get("user_type") or ("Advocate" if merged.get("bar_council_no") else None) or "").strip()

    # If explicitly completing profile as an advocate, all required professional fields must be present
    if (req.profile_completed is True or req.is_profile_complete is True) and merged_type == "Advocate":
        if not bool((merged.get("advocate_name_gu") or "").strip()):
            raise HTTPException(400, "Advocate Name (Gujarati) is required.")
        if not bool((merged.get("advocate_name_en") or "").strip()):
            raise HTTPException(400, "Advocate Name (English) is required.")
        if not bool((merged.get("bar_council_no") or merged.get("sanad_number") or "").strip()):
            raise HTTPException(400, "Bar Council / Enrollment Number is required for Advocates.")
        if not bool((merged.get("qualification") or merged.get("advocate_qualification") or "").strip()):
            raise HTTPException(400, "Educational Qualification is required for Advocates.")
        if not bool((merged.get("office_address") or merged.get("advocate_address") or "").strip()):
            raise HTTPException(400, "Office Address is required for Advocates.")
        if not bool((merged.get("email") or merged.get("advocate_email") or "").strip()):
            raise HTTPException(400, "Email Address is required.")
        if not bool((merged.get("state") or "").strip()):
            raise HTTPException(400, "State is required.")
        if not bool((merged.get("district") or "").strip()):
            raise HTTPException(400, "District / City is required.")

    is_comp = _is_profile_complete(merged)
    updates["profile_completed"] = is_comp
    updates["is_profile_complete"] = is_comp

    if updates:
        await db.collection('users').document(user["id"]).set(updates, merge=True)
        user.update(updates)
        invalidate_user_session_cache(user["id"])
    return _public_user(user)


@api.get("/clients/lookup")
async def lookup_client(mobile: str, user=Depends(get_user)):
    """Search client autofill details strictly within the caller's own saved cases or own profile mobile."""
    if not rate_limit(f"client_lookup:{user['id']}", 20, 60):
        raise HTTPException(429, "Too many lookup requests. Please try again later.")

    clean_mobile = re.sub(r"\D", "", mobile or "")
    if clean_mobile.startswith("91") and len(clean_mobile) == 12:
        clean_mobile = clean_mobile[2:]
    if len(clean_mobile) < 10:
        raise HTTPException(400, "Invalid mobile number. Please enter a 10-digit mobile number.")

    def _norm_m(val: Optional[str]) -> str:
        d = re.sub(r"\D", "", str(val or ""))
        return d[2:] if len(d) == 12 and d.startswith("91") else d

    # Search strictly inside this authenticated user's own saved cases (never expose other users' profiles).
    matched_case = None
    best_ts = ""
    async for snap in db.collection("cases").where(filter=firestore.FieldFilter("user_id", "==", user["id"])).stream():
        c = snap.to_dict() or {}
        if _norm_m(c.get("client_mobile")) == clean_mobile:
            ts = str(c.get("updated_at") or c.get("created_at") or "")
            if matched_case is None or ts >= best_ts:
                matched_case = c
                best_ts = ts

    if matched_case:
        return {
            "found": True,
            "client": {
                "name": matched_case.get("client_name") or matched_case.get("party_name"),
                "mobile": matched_case.get("client_mobile") or clean_mobile,
                "email": matched_case.get("client_email"),
                "address": matched_case.get("client_address"),
                "district": matched_case.get("client_district") or matched_case.get("district_id"),
            },
        }

    # Self-lookup fallback when querying the signed-in user's own registered mobile number.
    if _norm_m(user.get("mobile")) == clean_mobile:
        return {
            "found": True,
            "client": {
                "name": user.get("name"),
                "mobile": user.get("mobile"),
                "email": user.get("email"),
                "address": user.get("permanent_address") or user.get("office_address"),
                "district": user.get("district"),
            },
        }

    return {
        "found": False,
        "client": None,
        "message": f"Client with mobile '{mobile}' not found in your saved cases. You can enter client details manually.",
    }


# ============================================================
# CATALOG & DYNAMIC CASE FORMS
# ============================================================

DEFAULT_CASE_FORMS: list = []

@api.get("/catalog/case-forms")
async def get_all_case_forms():
    """List all dynamic case form schemas (empty - admin configured case fields removed)."""
    return []

@api.get("/catalog/case-forms/{case_type_id}")
async def get_case_form_config(case_type_id: str):
    """Get dynamic case form configuration for a specific case type (empty - no extra admin fields)."""
    return {
        "case_type_id": case_type_id,
        "name_en": case_type_id.replace("_", " ").title(),
        "name_gu": case_type_id,
        "category": "General",
        "fields": [],
    }

@api.get("/catalog/case-types")
async def case_types():
    items = await _load_catalog("case-types")
    return [_catalog_public(p) for p in items if p.get("active") is not False]

@api.get("/catalog/laws")
async def laws():
    items = await _load_catalog("laws")
    return [_catalog_public(p) for p in items if p.get("active") is not False]

@api.get("/catalog/laws/{law_id}/sections")
async def law_sections(law_id: str):
    _snap = await db.collection("laws").document(law_id).get()
    law = _snap.to_dict() if _snap.exists else None
    if not law:
        law = next((l for l in LAWS if l["id"] == law_id), None)
    if not law:
        return []
    return law.get("sections", [])

@api.get("/catalog/districts")
async def districts():
    items = await _load_catalog("districts")
    return [_catalog_public(p) for p in items if p.get("active") is not False]

@api.get("/catalog/courts")
async def courts(district_id: Optional[str] = None):
    items = await _load_catalog("courts")
    items = [p for p in items if p.get("active") is not False]
    items = [_catalog_public(p) for p in items]
    generic = [c for c in items if c.get("district_id") == "generic" or not c.get("district_id")]
    if district_id:
        specific = [c for c in items if c.get("district_id") == district_id]
        return specific + generic
    return items

@api.get("/catalog/talukas")
async def talukas(district_id: Optional[str] = None):
    """Talukas under a district (or all). Used for district -> taluka
    dependencies in forms, autofill and template field options."""
    items = await _load_catalog("talukas")
    items = [_catalog_public(p) for p in items if p.get("active") is not False]
    if district_id:
        return [t for t in items if t["district_id"] == district_id]
    return items


@api.get("/catalog/police-stations")
async def police_stations(district_id: Optional[str] = None):
    items = await _load_catalog("police-stations")
    items = [p for p in items if p.get("active") is not False]
    items = [_catalog_public(p) for p in items]
    if district_id:
        return [p for p in items if p["district_id"] == district_id]
    return items


@api.get("/catalog/template-base-fields")
async def get_template_base_fields():
    """Expose base header fields metadata needed to dynamically construct the No-Case base form."""
    return {
        "base_fields": [
            {
                "key": "district",
                "label_en": "District",
                "label_gu": "જિલ્લો",
                "type": "select",
                "required": True,
                "source": "districts",
            },
            {
                "key": "taluka",
                "label_en": "Taluka (Optional)",
                "label_gu": "તાલુકો (વૈકલ્પિક)",
                "type": "select",
                "required": False,
                "source": "talukas",
                "depends_on": "district",
            },
            {
                "key": "court",
                "label_en": "Court Name",
                "label_gu": "કોર્ટનું નામ",
                "type": "court_select",
                "required": True,
                "source": "courts",
            },
            {
                "key": "case_type",
                "label_en": "Case Type",
                "label_gu": "કેસનો પ્રકાર",
                "type": "select",
                "required": True,
                "source": "case_types",
            },
            {
                "key": "case_number",
                "label_en": "Case Number",
                "label_gu": "કેસ નંબર",
                "type": "text",
                "required": True,
                "placeholder_en": "e.g. 1234/2026",
                "placeholder_gu": "દા.ત. ૧૨૩૪/૨૦૨૬",
            },
            {
                "key": "party_role",
                "label_en": "Party 1 Role",
                "label_gu": "પક્ષકાર ૧ ની ભૂમિકા",
                "type": "role_chips",
                "required": True,
                "default": "plaintiff",
                "options": [
                    {"value": "plaintiff", "label_en": "Plaintiff", "label_gu": "વાદી"},
                    {"value": "applicant", "label_en": "Applicant", "label_gu": "અરજદાર"},
                    {"value": "complainant", "label_en": "Complainant", "label_gu": "ફરિયાદી"},
                ],
            },
            {
                "key": "party_name",
                "label_en": "Party 1 Name",
                "label_gu": "પક્ષકાર ૧ નું નામ",
                "type": "text",
                "required": True,
                "placeholder_en": "Full Name of Party 1",
                "placeholder_gu": "પક્ષકાર ૧ નું પૂરું નામ",
            },
            {
                "key": "opposite_party_role",
                "label_en": "Party 2 (Opposite) Role",
                "label_gu": "પક્ષકાર ૨ (સામાવાળા) ની ભૂમિકા",
                "type": "role_chips",
                "required": True,
                "default": "defendant",
                "options": [
                    {"value": "defendant", "label_en": "Defendant", "label_gu": "પ્રતિવાદી"},
                    {"value": "opponent", "label_en": "Opponent / Respondent", "label_gu": "સામાવાળા"},
                    {"value": "accused", "label_en": "Accused", "label_gu": "આરોપી"},
                ],
            },
            {
                "key": "opposite_party",
                "label_en": "Party 2 (Opposite) Name",
                "label_gu": "પક્ષકાર ૨ (સામાવાળા) નું નામ",
                "type": "text",
                "required": True,
                "placeholder_en": "Full Name of Opposite Party",
                "placeholder_gu": "સામાવાળા પક્ષકારનું પૂરું નામ",
            },
            {
                "key": "representing_party",
                "label_en": "Representing Party",
                "label_gu": "કોના તરફથી રજૂઆત",
                "type": "role_chips",
                "required": True,
                "default": "party",
                "options": [
                    {"value": "party", "label_en": "Party 1", "label_gu": "પક્ષકાર ૧"},
                    {"value": "opposite", "label_en": "Party 2 (Opposite)", "label_gu": "પક્ષકાર ૨ (સામાવાળા)"},
                ],
                "mode": "DIRECT_TEMPLATE",
                "source": "direct_input",
            },
            {
                "key": "advocate_name",
                "label_en": "Advocate Name",
                "label_gu": "એડવોકેટનું નામ",
                "type": "text",
                "required": True,
                "autofill_source": "profile",
                "mode": "DIRECT_TEMPLATE",
                "source": "advocate_profile",
            },
        ],
        "saved_case_base_fields": [
            {"key": "case_id", "source": "saved_case", "mode": "SAVED_CASE", "required": True},
            {"key": "date", "source": "template_input", "mode": "SAVED_CASE", "type": "date", "required": True},
        ]
    }

_PLANS_CACHE: dict = {"data": None, "expires_at": 0.0}
_PLANS_CACHE_LOCK = threading.Lock()
_PLANS_CACHE_TTL_SEC = 60.0

def invalidate_plans_cache():
    with _PLANS_CACHE_LOCK:
        _PLANS_CACHE["data"] = None
        _PLANS_CACHE["expires_at"] = 0.0

async def _load_plans() -> list:
    """DB plans if any exist, else the seed PLANS (backward compat when the
    plans collection has not been initialized).
    Cached in-memory with 60s TTL."""
    now_ts = time.time()
    with _PLANS_CACHE_LOCK:
        if _PLANS_CACHE["data"] is not None and now_ts < _PLANS_CACHE["expires_at"]:
            return list(_PLANS_CACHE["data"])

    items = [
        d.to_dict()
        async for d in db.collection("plans").limit(200).stream()
    ]
    items = [p for p in items if p.get("id") not in REMOVED_PLAN_IDS]
    if not items:
        items = [dict(p, active=True) for p in PLANS]

    with _PLANS_CACHE_LOCK:
        _PLANS_CACHE["data"] = items
        _PLANS_CACHE["expires_at"] = now_ts + _PLANS_CACHE_TTL_SEC

    return list(items)


async def _get_plan(plan_id: str) -> Optional[dict]:
    """Resolve a plan from the DB, falling back to the seed catalog."""
    if plan_id in REMOVED_PLAN_IDS:
        return None
    _snap = await db.collection("plans").document(plan_id).get()
    p = _snap.to_dict() if _snap.exists else None
    if p:
        return p
    seed = next((x for x in PLANS if x["id"] == plan_id), None)
    if seed:
        return dict(seed, active=True)
    return None


def _plan_public(p: dict) -> dict:
    """Public plan shape: computed per-template price, never raw DB internals."""
    price = p.get("price") or 0
    credits = p.get("credits") or 0
    return {
        "id": p["id"],
        "name": p["name"],
        "price": price,
        "credits": credits,
        "popular": bool(p.get("popular")),
        "description": p.get("description"),
        "per_template": round(price / credits, 2) if credits else 0,
        "active": p.get("active") is not False,
    }


@api.get("/catalog/plans")
async def plans():
    items = await _load_plans()
    return [_plan_public(p) for p in items if p.get("active") is not False]

@api.get("/catalog/quote")
async def daily_quote():
    idx = now().day % len(QUOTES)
    return {"quote": QUOTES[idx]}


# ============================================================
# CASES
# ============================================================

# Catalog maps are refreshed from MongoDB (via _refresh_catalog_maps) so that
# admin-managed catalog entries flow into case labels, validation and document
# rendering without code changes. Initial seed build keeps module import safe.
_CASE_TYPE_MAP = {c["id"]: c for c in CASE_TYPES}
_LAW_MAP = {l["id"]: l for l in LAWS}
_DISTRICT_MAP = {d["id"]: d for d in DISTRICTS}
_TALUKA_MAP = {t["id"]: t for t in TALUKAS}
_COURT_MAP = {c["id"]: c for c in [*LEGACY_COURTS, *COURTS]}
_ACTIVE_COURT_IDS: set[str] = {c["id"] for c in COURTS if c.get("active") is not False}
_PS_MAP = {p["id"]: p for p in POLICE_STATIONS}
_COMPLAINT_LABELS = {"private": "Private Complaint", "police": "Police Complaint", "other": "Other"}

_LOCATION_LOOKUP: dict[str, dict[str, str]] = {}


def _build_location_lookup() -> None:
    """Build bidirectional case-insensitive location lookup table from districts, talukas, and known aliases."""
    global _LOCATION_LOOKUP
    mapping: dict[str, dict[str, str]] = {}

    def _register(val_key: str, en_name: str, gu_name: str) -> None:
        rec = {"en": en_name, "gu": gu_name}
        k = val_key.strip()
        if k:
            mapping[k] = rec
            mapping[k.lower()] = rec

    # Seed districts
    for d in DISTRICTS:
        did = str(d.get("id") or "").strip()
        den = str(d.get("en") or "").strip()
        dgu = str(d.get("gu") or "").strip()
        _register(did, den, dgu)
        _register(den, den, dgu)
        _register(dgu, den, dgu)

    # Seed talukas
    for t in TALUKAS:
        tid = str(t.get("id") or "").strip()
        ten = str(t.get("en") or "").strip()
        tgu = str(t.get("gu") or "").strip()
        _register(tid, ten, tgu)
        _register(ten, ten, tgu)
        _register(tgu, ten, tgu)

    # Dynamic catalog districts & talukas if loaded
    for d in _DISTRICT_MAP.values():
        did = str(d.get("id") or "").strip()
        den = str(d.get("en") or "").strip()
        dgu = str(d.get("gu") or "").strip()
        _register(did, den, dgu)
        _register(den, den, dgu)
        _register(dgu, den, dgu)

    for t in _TALUKA_MAP.values():
        tid = str(t.get("id") or "").strip()
        ten = str(t.get("en") or "").strip()
        tgu = str(t.get("gu") or "").strip()
        _register(tid, ten, tgu)
        _register(ten, ten, tgu)
        _register(tgu, ten, tgu)

    # Common aliases & variations used across Gujarati templates
    extra_pairs = [
        ("અમદાવાદ શહેર", "Ahmedabad City", "અમદાવાદ શહેર"),
        ("દાસક્રોઈ", "Daskroi", "દાસક્રોઈ"),
        ("દસ્ક્રોઇ", "Daskroi", "દસ્ક્રોઇ"),
        ("કલોલ", "Kalol", "કલોલ"),
        ("માણસા", "Mansa", "માણસા"),
        ("દહેગામ", "Dehgam", "દહેગામ"),
        ("બાવળા", "Bavla", "બાવળા"),
    ]
    for tid, ten, tgu in extra_pairs:
        _register(tid, ten, tgu)
        _register(ten, ten, tgu)
        _register(tgu, ten, tgu)

    _LOCATION_LOOKUP = mapping


def localize_location(value: Optional[str], lang: str = "gu") -> str:
    """Language-aware location display resolver for district, taluka, and place.

    Guarantees:
      - Raw database/catalog IDs (e.g. 'gandhinagar') are NEVER printed in documents.
      - In Gujarati documents, always returns the official Gujarati script (e.g. 'ગાંધીનગર', 'અમદાવાદ').
      - In English documents, always returns proper English Title Case (e.g. 'Gandhinagar', 'Ahmedabad').
      - Handles multi-part locations such as 'કલોલ, ગાંધીનગર' or 'Kalol, Gandhinagar'.
      - Centralized for all templates and documents.
    """
    if not value or not str(value).strip():
        return ""
    val_str = str(value).strip()
    if not _LOCATION_LOOKUP:
        _build_location_lookup()

    def _resolve_single(tok: str) -> str:
        t_clean = tok.strip()
        if not t_clean:
            return ""
        rec = _LOCATION_LOOKUP.get(t_clean) or _LOCATION_LOOKUP.get(t_clean.lower())
        if rec:
            if lang == "gu":
                return rec.get("gu") or rec.get("en") or t_clean
            else:
                return rec.get("en") or rec.get("gu") or t_clean.title()
        # Fallback for unrecognized values
        if lang == "en":
            return t_clean.title()
        return t_clean

    if "," in val_str:
        tokens = [p.strip() for p in val_str.split(",")]
        resolved = [_resolve_single(t) for t in tokens if t.strip()]
        return ", ".join(resolved)

    return _resolve_single(val_str)


# Initialize lookup on module load
_build_location_lookup()

# entity kind -> (collection name, seed list)
_CATALOG_KINDS = {
    "case-types": ("case_types", CASE_TYPES),
    "laws": ("laws", LAWS),
    "districts": ("districts", DISTRICTS),
    "talukas": ("talukas", TALUKAS),
    "courts": ("courts", COURTS),
    "police-stations": ("police_stations", POLICE_STATIONS),
}

_CATALOG_INTERNAL_FIELDS = ("active", "created_at", "updated_at", "created_by", "updated_by")

_CATALOG_CACHE: dict[str, list] = {}
_CATALOG_CACHE_EXPIRES: dict[str, float] = {}
_CATALOG_CACHE_TTL_SEC = 60.0
_DELETED_CATALOG_CACHE: dict[str, tuple[set[str], float]] = {}
_DELETED_TPL_IDS_CACHE: dict = {"data": None, "expires_at": 0.0, "db_id": None}
_TOMBSTONE_TTL_SEC = 30.0

def _invalidate_catalog_cache(kind: Optional[str] = None) -> None:
    global _CATALOG_CACHE, _CATALOG_CACHE_EXPIRES
    if kind:
        _CATALOG_CACHE.pop(kind, None)
        _CATALOG_CACHE_EXPIRES.pop(kind, None)
        _DELETED_CATALOG_CACHE.pop(kind, None)
    else:
        _CATALOG_CACHE.clear()
        _CATALOG_CACHE_EXPIRES.clear()
        _DELETED_CATALOG_CACHE.clear()
    _DELETED_TPL_IDS_CACHE["data"] = None
    _DELETED_TPL_IDS_CACHE["expires_at"] = 0.0


async def _get_deleted_catalog_ids(kind: Optional[str] = None) -> set[str]:
    """Return set of permanently deleted catalog item / template IDs (tombstones).
    Raises HTTPException(503) if database read fails so callers never treat read errors as empty tombstones."""
    if db is None:
        return set()
    cache_key = kind or "__all__"
    use_cache = ("PYTEST_CURRENT_TEST" not in os.environ)
    now_ts = time.time()
    if use_cache and cache_key in _DELETED_CATALOG_CACHE:
        cached_ids, exp, cached_db_id = _DELETED_CATALOG_CACHE[cache_key]
        if now_ts < exp and cached_db_id == id(db):
            return set(cached_ids)
    try:
        if kind:
            docs = [d.to_dict() async for d in db.collection("deleted_catalog_items").where(filter=firestore.FieldFilter("kind", "==", kind)).stream()]
        else:
            docs = [d.to_dict() async for d in db.collection("deleted_catalog_items").stream()]
        res = {d["id"] for d in docs if "id" in d}
        if use_cache:
            _DELETED_CATALOG_CACHE[cache_key] = (set(res), now_ts + _TOMBSTONE_TTL_SEC, id(db))
        return res
    except Exception as e:
        logger.warning(f"Failed to fetch deleted catalog items: {e}")
        raise HTTPException(
            status_code=503,
            detail=f"Database service unavailable: failed to read catalog tombstones ({e})"
        )


DELETED_OBSOLETE_TEMPLATE_IDS = set()


async def _get_deleted_template_ids() -> set[str]:
    """Return set of permanently deleted template IDs, expanding base and variants."""
    use_cache = ("PYTEST_CURRENT_TEST" not in os.environ)
    now_ts = time.time()
    db_id = id(db)
    if (
        use_cache
        and _DELETED_TPL_IDS_CACHE["data"] is not None
        and _DELETED_TPL_IDS_CACHE["db_id"] == db_id
        and now_ts < _DELETED_TPL_IDS_CACHE["expires_at"]
    ):
        return set(_DELETED_TPL_IDS_CACHE["data"])

    raw_ids = set(DELETED_OBSOLETE_TEMPLATE_IDS)

    async def _fetch_cat_tomb():
        return await _get_deleted_catalog_ids("template")

    async def _fetch_all_cat_items():
        if db is None:
            return set()
        ids = set()
        async for d in db.collection("deleted_catalog_items").stream():
            data = d.to_dict() or {}
            if data.get("kind") == "template" or d.id.startswith("template:"):
                item_id = data.get("id") or (d.id[9:] if d.id.startswith("template:") else d.id)
                if item_id:
                    ids.add(item_id)
        return ids

    async def _fetch_del_tpls():
        if db is None:
            return set()
        ids = set()
        async for d in db.collection("deleted_templates").stream():
            data = d.to_dict() or {}
            item_id = data.get("id") or d.id
            if item_id:
                ids.add(item_id)
        return ids

    res_cat, res_all_cat, res_del_tpl = await asyncio.gather(
        _fetch_cat_tomb(),
        _fetch_all_cat_items(),
        _fetch_del_tpls(),
        return_exceptions=True,
    )
    if isinstance(res_cat, HTTPException):
        raise res_cat
    if isinstance(res_cat, Exception):
        logger.warning(f"Failed to fetch deleted_catalog_items via _get_deleted_catalog_ids: {res_cat}")
    else:
        raw_ids.update(res_cat)

    if isinstance(res_all_cat, Exception):
        logger.warning(f"Failed streaming deleted_catalog_items: {res_all_cat}")
    else:
        raw_ids.update(res_all_cat)

    if isinstance(res_del_tpl, Exception):
        logger.warning(f"Failed to fetch deleted_templates: {res_del_tpl}")
    else:
        raw_ids.update(res_del_tpl)

    expanded = set()
    for tid in raw_ids:
        if not tid or not isinstance(tid, str):
            continue
        clean = tid.strip()
        expanded.add(clean)
        base = clean[:-3] if clean.endswith(("_gu", "_en")) else clean
        expanded.add(base)
    # Active canonical templates must never be masked by historical tombstones
    for active_id in (
        "fs_right_closure_application", "fs_right_reopen_application",
        "kam_board_par_levani_arji", "warrant_rad_karvani_arji",
        "ulat_tapas_no_haq_bandh_karavani_arji", "ulat_tapas_no_haq_kholvani_arji",
        "samadhan_purshish", "warrant_no_hath_bido_apvani_arji",
        "document_exhibit_application", "aanke_padvani_arji", "aanke", "exhibit", "document_exhibit",
    ):
        expanded.discard(active_id)
        expanded.discard(f"{active_id}_gu")
        expanded.discard(f"{active_id}_en")

    if use_cache:
        _DELETED_TPL_IDS_CACHE["data"] = set(expanded)
        _DELETED_TPL_IDS_CACHE["expires_at"] = now_ts + _TOMBSTONE_TTL_SEC
        _DELETED_TPL_IDS_CACHE["db_id"] = db_id
    return expanded



async def _load_catalog(kind: str) -> list:
    """DB catalog entries from Firestore.
    If cached in-memory (and fresh), returns the warm cache.
    If database is unavailable and no warm cache exists, raises HTTPException(503).
    Does NOT fall back to static seed lists as authoritative live catalog data,
    preventing resurrection of deleted/inactive records and omission of admin-created records."""
    now_ts = time.time()
    if kind in _CATALOG_CACHE:
        exp = _CATALOG_CACHE_EXPIRES.get(kind)
        if exp is None or now_ts < exp:
            return _CATALOG_CACHE[kind]

    if kind not in _CATALOG_KINDS:
        raise HTTPException(status_code=404, detail=f"Unknown catalog kind '{kind}'")

    coll, seed_list = _CATALOG_KINDS[kind]

    if db is None:
        if kind in _CATALOG_CACHE:
            return _CATALOG_CACHE[kind]
        raise HTTPException(status_code=503, detail=f"Database service unavailable: catalog '{kind}' cannot be loaded.")

    try:
        async def _stream_coll():
            return [d.to_dict() async for d in db.collection(coll).stream()]

        deleted_ids, items = await asyncio.gather(_get_deleted_catalog_ids(kind), _stream_coll())
        items = [i for i in items if i.get("id") not in deleted_ids]
        if kind == "courts":
            # Admin Court Catalog is 100% the single source of truth.
            # When connected to DB, never resurrect seed list if collection is empty.
            items.sort(key=lambda x: (x.get("sort_order") if x.get("sort_order") is not None else 999999, x.get("created_at", ""), x.get("en", "")))
            _CATALOG_CACHE[kind] = items
            _CATALOG_CACHE_EXPIRES[kind] = now_ts + _CATALOG_CACHE_TTL_SEC
            for c in items:
                if isinstance(c, dict) and c.get("id"):
                    _COURT_MAP[c["id"]] = c
            return items

        items.sort(key=lambda x: (x.get("sort_order") if x.get("sort_order") is not None else 999999, x.get("created_at", ""), x.get("en", "")))
        _CATALOG_CACHE[kind] = items
        _CATALOG_CACHE_EXPIRES[kind] = now_ts + _CATALOG_CACHE_TTL_SEC
        return items
    except HTTPException:
        raise
    except Exception as e:
        logger.warning(f"Database read failed for catalog '{kind}': {e}")
        raise HTTPException(
            status_code=503,
            detail=f"Database service unavailable: failed to load live catalog '{kind}'"
        )


_CATALOG_MAPS_SYNCED: bool = False


def _init_default_catalog_maps() -> None:
    """Populate in-memory catalog maps from static seed lists if they are unpopulated.
    Ensures labels, validation, and location lookups are available on cold start with 0 DB reads."""
    global _CASE_TYPE_MAP, _LAW_MAP, _DISTRICT_MAP, _TALUKA_MAP, _COURT_MAP, _PS_MAP
    global _VALID_CASE_TYPE_IDS, _VALID_LAW_IDS, _VALID_DISTRICT_IDS, _VALID_TALUKA_IDS, _VALID_COURT_IDS, _VALID_PS_IDS
    if not _CASE_TYPE_MAP:
        _CASE_TYPE_MAP = {c["id"]: c for c in CASE_TYPES}
    if not _LAW_MAP:
        _LAW_MAP = {l["id"]: l for l in LAWS}
    if not _DISTRICT_MAP:
        _DISTRICT_MAP = {d["id"]: d for d in DISTRICTS}
    if not _TALUKA_MAP:
        _TALUKA_MAP = {t["id"]: t for t in TALUKAS}
    if not _COURT_MAP:
        _legacy_courts = {c["id"]: c for c in LEGACY_COURTS}
        _legacy_numbered = {c["id"]: c for c in LEGACY_NUMBERED_COURTS}
        _COURT_MAP = {**_legacy_courts, **_legacy_numbered, **{c["id"]: c for c in COURTS}}
    if not _PS_MAP:
        _PS_MAP = {p["id"]: p for p in POLICE_STATIONS}
    _VALID_CASE_TYPE_IDS = set(_CASE_TYPE_MAP.keys())
    _VALID_LAW_IDS = set(_LAW_MAP.keys())
    _VALID_DISTRICT_IDS = set(_DISTRICT_MAP.keys())
    _VALID_TALUKA_IDS = set(_TALUKA_MAP.keys())
    _VALID_COURT_IDS = set(_COURT_MAP.keys())
    _VALID_PS_IDS = set(_PS_MAP.keys())
    _build_location_lookup()


# Initialize default static catalog maps immediately at module import
_init_default_catalog_maps()


async def _refresh_catalog_maps() -> None:
    """Rebuild in-memory catalog maps + valid-id sets from database concurrently."""
    global _CATALOG_MAPS_SYNCED
    try:
        case_types, laws, districts, talukas, loaded_courts, police_stations = await asyncio.gather(
            _load_catalog("case-types"),
            _load_catalog("laws"),
            _load_catalog("districts"),
            _load_catalog("talukas"),
            _load_catalog("courts"),
            _load_catalog("police-stations"),
        )

        global _CASE_TYPE_MAP, _LAW_MAP, _DISTRICT_MAP, _TALUKA_MAP, _COURT_MAP, _PS_MAP, _ACTIVE_COURT_IDS
        global _VALID_CASE_TYPE_IDS, _VALID_LAW_IDS, _VALID_DISTRICT_IDS, _VALID_TALUKA_IDS, _VALID_COURT_IDS, _VALID_PS_IDS
        _CASE_TYPE_MAP = {c["id"]: c for c in case_types}
        _LAW_MAP = {l["id"]: l for l in laws}
        _DISTRICT_MAP = {d["id"]: d for d in districts}
        _TALUKA_MAP = {t["id"]: t for t in talukas}
        _loaded_court_map = {c["id"]: c for c in loaded_courts}
        _legacy_courts = {c["id"]: c for c in LEGACY_COURTS}
        _legacy_numbered = {c["id"]: c for c in LEGACY_NUMBERED_COURTS}
        _COURT_MAP = {**_legacy_courts, **_legacy_numbered, **_loaded_court_map}
        _ACTIVE_COURT_IDS = {c["id"] for c in _loaded_court_map.values() if c.get("active") is not False}
        _PS_MAP = {p["id"]: p for p in police_stations}
        _VALID_CASE_TYPE_IDS = {c["id"] for c in _CASE_TYPE_MAP.values()}
        _VALID_LAW_IDS = {l["id"] for l in _LAW_MAP.values()}
        _VALID_DISTRICT_IDS = {d["id"] for d in _DISTRICT_MAP.values()}
        _VALID_TALUKA_IDS = {t["id"] for t in _TALUKA_MAP.values()}
        _VALID_COURT_IDS = {c["id"] for c in _COURT_MAP.values()}
        _VALID_PS_IDS = {p["id"] for p in _PS_MAP.values()}
        _build_location_lookup()
        _CATALOG_MAPS_SYNCED = True
    except Exception as err:
        logger.warning(f"Error refreshing catalog maps from database (retaining existing in-memory maps): {err}")


def _catalog_public(item: dict) -> dict:
    """Public catalog shape — identical to the legacy seed shape (no internals)."""
    return {k: v for k, v in item.items() if k not in _CATALOG_INTERNAL_FIELDS}


def enrich_case(c: dict) -> dict:
    """Attach human-readable labels + category so the frontend stays simple."""
    global _CASE_TYPE_MAP, _LAW_MAP, _DISTRICT_MAP, _TALUKA_MAP, _COURT_MAP, _PS_MAP
    case_type_map = _CASE_TYPE_MAP or {ct["id"]: ct for ct in CASE_TYPES}
    law_map = _LAW_MAP or {l["id"]: l for l in LAWS}
    district_map = _DISTRICT_MAP or {d["id"]: d for d in DISTRICTS}
    taluka_map = _TALUKA_MAP or {t["id"]: t for t in TALUKAS}
    court_map = _COURT_MAP or {c["id"]: c for c in [*LEGACY_COURTS, *COURTS]}
    ps_map = _PS_MAP or {p["id"]: p for p in POLICE_STATIONS}

    lang = c.get("language", "en")
    ct = case_type_map.get(c.get("case_type_id"))
    law = law_map.get(c.get("law_id"))
    dist = district_map.get(c.get("district_id"))
    tal = taluka_map.get(c.get("taluka_id"))
    court = court_map.get(c.get("court_id"))
    if not court and _CATALOG_CACHE.get("courts"):
        court = next((item for item in _CATALOG_CACHE["courts"] if item.get("id") == c.get("court_id")), None)
    ps = ps_map.get(c.get("police_station_id"))
    section = None
    if law and c.get("section_id"):
        section = next((s for s in law.get("sections", []) if s["id"] == c.get("section_id")), None)
    c["category"] = ct.get("cat", "Other") if ct else "Other"
    if c.get("case_type_id") == "other" and c.get("case_type_custom"):
        c["case_type_label"] = c.get("case_type_custom")
    elif ct:
        c["case_type_label"] = ct.get("gu") if lang == "gu" else ct.get("en")
    else:
        c["case_type_label"] = c.get("case_type_custom") or None
    c["law_label"] = (law.get("gu") if lang == "gu" else law.get("en")) if law else (c.get("law_custom") or None)
    c["section_label"] = section.get("label") if section else None
    c["district_label"] = (localize_location(dist.get("id") if dist else c.get("district_id"), lang) if (dist or c.get("district_id")) else None)
    c["taluka_label"] = (localize_location(tal.get("id") if tal else c.get("taluka_id"), lang) if (tal or c.get("taluka_id")) else None)
    if court:
        c["court_label"] = court.get("gu") if lang == "gu" else court.get("en")
    elif c.get("court_source") == "custom" or c.get("custom_court_name_gu") or c.get("custom_court_name_en"):
        c["court_label"] = (c.get("custom_court_name_gu") if lang == "gu" else c.get("custom_court_name_en")) or c.get("custom_court_name_en") or c.get("custom_court_name_gu") or c.get("court_custom") or c.get("court") or None
    else:
        c["court_label"] = c.get("court_custom") or c.get("court") or None
    if ps:
        c["police_station_label"] = ps.get("gu") if lang == "gu" else ps.get("en")
    else:
        c["police_station_label"] = c.get("police_station_custom") or c.get("police_station") or None
    c["complaint_label"] = _COMPLAINT_LABELS.get(c.get("complaint_type")) if c.get("complaint_type") else None
    if c.get("complaint_type") == "private":
        c["police_station_label"] = None
        c["police_station"] = None
        c["police_station_id"] = None
        c["police_station_custom"] = None
    return c


# ============================================================
# REFERENCE VALIDATION
# ============================================================

_VALID_CASE_TYPE_IDS = {c["id"] for c in _CASE_TYPE_MAP.values()}
_VALID_LAW_IDS = {l["id"] for l in _LAW_MAP.values()}
_VALID_DISTRICT_IDS = {d["id"] for d in _DISTRICT_MAP.values()}
_VALID_TALUKA_IDS = {t["id"] for t in _TALUKA_MAP.values()}
_VALID_COURT_IDS = {c["id"] for c in _COURT_MAP.values()}
_VALID_PS_IDS = {p["id"] for p in _PS_MAP.values()}

MAX_TEMPLATE_VALUES_TOTAL = 100_000  # max total chars in template values dict


def validate_case_refs(data: dict, existing: Optional[dict] = None):
    """Validate catalog reference IDs. Raises HTTPException on invalid."""
    if not _CATALOG_MAPS_SYNCED:
        raise HTTPException(
            status_code=503,
            detail="Catalog service unavailable: database synchronization pending. Please retry shortly."
        )
    cid = data.get("case_type_id")
    if cid and cid != "other" and cid not in _VALID_CASE_TYPE_IDS:
        if not (existing and existing.get("case_type_id") == cid):
            raise HTTPException(400, f"Invalid case_type_id: {cid}")
    lid = data.get("law_id")
    if lid and lid != "other_law" and lid not in _VALID_LAW_IDS:
        if not (existing and existing.get("law_id") == lid):
            raise HTTPException(400, f"Invalid law_id: {lid}")
    did = data.get("district_id")
    if did and did not in _VALID_DISTRICT_IDS:
        if not (existing and existing.get("district_id") == did):
            raise HTTPException(400, f"Invalid district_id: {did}")
    tid = data.get("taluka_id")
    if tid and tid != "other" and tid not in _VALID_TALUKA_IDS:
        if not (existing and existing.get("taluka_id") == tid):
            raise HTTPException(400, f"Invalid taluka_id: {tid}")
    if tid and tid != "other" and did and _TALUKA_MAP.get(tid, {}).get("district_id") not in (None, did):
        if not (existing and existing.get("taluka_id") == tid and existing.get("district_id") == did):
            raise HTTPException(400, f"Taluka {tid} does not belong to district {did}")
    court = data.get("court_id")
    court_source = data.get("court_source")
    if court_source == "custom" or court == "other":
        if not (data.get("custom_court_name_gu") or data.get("custom_court_name_en") or data.get("court_custom") or data.get("court")):
            raise HTTPException(400, "custom court name is required when court is 'other' or custom")
    elif court and court not in _VALID_COURT_IDS:
        if not (existing and existing.get("court_id") == court):
            raise HTTPException(400, f"Invalid court_id: {court}")
    psid = data.get("police_station_id")
    if psid and psid != "other" and psid not in _VALID_PS_IDS:
        if not (existing and existing.get("police_station_id") == psid):
            raise HTTPException(400, f"Invalid police_station_id: {psid}")
    if psid == "other" and not (data.get("police_station_custom") or data.get("police_station")):
        raise HTTPException(400, "police_station_custom is required when police_station_id is 'other'")


def validate_values_size(values: dict):
    """Prevent payload abuse via extremely large template values."""
    if len(values) > 100:
        raise HTTPException(400, "Too many template fields (max 100)")
    for k, v in values.items():
        if isinstance(v, str) and len(v) > 5000:
            raise HTTPException(400, f"Field '{k}' too long (max 5000 chars)")
    total = sum(len(str(k)) + len(str(v)) for k, v in values.items())
    if total > MAX_TEMPLATE_VALUES_TOTAL:
        raise HTTPException(400, "Template values payload too large")


MAX_CUSTOM_FIELDS = 200
MAX_CUSTOM_FIELD_LEN = 5000


def validate_custom_fields(custom: Optional[dict]) -> Optional[dict]:
    """Validate admin-configured case form values. Returns {} for None input."""
    if not custom:
        return {}
    if not isinstance(custom, dict):
        raise HTTPException(400, "custom_fields must be an object")
    if len(custom) > MAX_CUSTOM_FIELDS:
        raise HTTPException(400, f"Too many custom fields (max {MAX_CUSTOM_FIELDS})")
    for k, v in custom.items():
        if not isinstance(k, str) or len(k) > 100:
            raise HTTPException(400, "Invalid custom field key")
        if isinstance(v, str) and len(v) > MAX_CUSTOM_FIELD_LEN:
            raise HTTPException(400, f"Field '{k}' too long (max {MAX_CUSTOM_FIELD_LEN} chars)")
        if isinstance(v, (dict, list)):
            raise HTTPException(400, f"Field '{k}' must be a scalar value")
    total = sum(len(str(k)) + len(str(v)) for k, v in custom.items())
    if total > MAX_TEMPLATE_VALUES_TOTAL:
        raise HTTPException(400, "Custom fields payload too large")
    return custom


# autofill_map subject keys are resolved against the CLIENT context (D1):
# the looked-up client's name/mobile/email/address/district, NOT the advocate's user record.
_AUTOFILL_CLIENT_KEYS = {"name", "mobile", "email", "address", "district"}


def resolve_autofill_value(autofill_map: Optional[str], client_ctx: dict) -> Optional[str]:
    """Resolve an autofill_map like 'user.name' against the client context."""
    if not autofill_map:
        return None
    key = autofill_map.split(".", 1)[-1]
    if key in _AUTOFILL_CLIENT_KEYS:
        val = client_ctx.get(key)
        return val if val not in (None, "") else None
    return None


def client_ctx_from(payload: dict) -> dict:
    """Build the client autofill context from a case payload."""
    district = payload.get("client_district")
    did = payload.get("district_id")
    if not district and did:
        d = next((x for x in DISTRICTS if x["id"] == did), None)
        district = d["en"] if d else None
    return {
        "name": payload.get("client_name") or payload.get("party_name"),
        "mobile": payload.get("client_mobile"),
        "email": payload.get("client_email"),
        "address": payload.get("client_address"),
        "district": district,
    }


async def resolve_custom_autofill(case_type_id: Optional[str], custom_fields: Optional[dict], client_ctx: dict) -> dict:
    """Return custom fields without unnecessary DB queries since dynamic case forms are removed."""
    return dict(custom_fields or {})


@api.post("/cases")
async def create_case(req: CaseCreate, user=Depends(get_user)):
    payload = req.model_dump()
    # Court custom vs catalog handling
    if payload.get("court_source") == "custom" or payload.get("court_id") in ("other", None):
        if payload.get("custom_court_name_gu") or payload.get("custom_court_name_en") or payload.get("court_custom"):
            payload["court_source"] = "custom"
            payload["court_id"] = None
            payload["court_custom"] = payload.get("custom_court_name_en") or payload.get("custom_court_name_gu") or payload.get("court_custom")
            payload["court"] = payload.get("custom_court_name_gu") if payload.get("language") == "gu" else payload.get("custom_court_name_en")
    elif payload.get("court_id"):
        payload["court_source"] = "catalog"
        payload["custom_court_name_gu"] = None
        payload["custom_court_name_en"] = None
        payload["court_custom"] = None

    if payload.get("complaint_type") == "private":
        payload["police_station_id"] = None
        payload["police_station"] = None
        payload["police_station_custom"] = None
        if isinstance(payload.get("custom_fields"), dict):
            payload["custom_fields"].pop("fir_number", None)
            payload["custom_fields"].pop("police_station", None)
            payload["custom_fields"].pop("investigating_officer", None)
            payload["custom_fields"].pop("arrest_date", None)

    if not _CATALOG_MAPS_SYNCED:
        await _refresh_catalog_maps()
    validate_case_refs(payload)
    validate_custom_fields(payload.get("custom_fields"))
    client_ctx = client_ctx_from(payload)
    payload["custom_fields"] = await resolve_custom_autofill(
        payload.get("case_type_id"), payload.get("custom_fields"), client_ctx
    )
    # Flat client fields: default client_name to the primary party name (D3).
    if not payload.get("client_name"):
        payload["client_name"] = payload.get("party_name")
    case_id = str(uuid.uuid4())
    doc = {
        "id": case_id,
        "user_id": user["id"],
        "status": "active",
        "created_at": now().isoformat(),
        "updated_at": now().isoformat(),
        "last_used_template": None,
        "application_count": 0,
        **payload,
    }
    doc_id = doc.get("id") or str(uuid.uuid4())
    doc["id"] = doc_id
    await db.collection("cases").document(doc_id).set(doc)
    doc.pop("_id", None)
    return enrich_case(doc)


@api.get("/cases")
async def list_cases(user=Depends(get_user), q: Optional[str] = None,
                     status: str = "active", category: Optional[str] = None,
                     sort: str = "updated"):
    query_ref = db.collection("cases").where(filter=firestore.FieldFilter("user_id", "==", user["id"]))
    items = [d.to_dict() async for d in query_ref.limit(1000).stream()]
    if status != "all":
        if status == "active":
            items = [c for c in items if c.get("status") != "archived"]
        else:
            items = [c for c in items if c.get("status") == status]
    items.sort(key=lambda c: c.get("updated_at", ""), reverse=True)
    items = [enrich_case(c) for c in items]
    if category and category != "All":
        items = [c for c in items if c.get("category") == category]
    if q:
        ql = q.lower()
        items = [c for c in items if
                 ql in (c.get("nickname") or "").lower()
                 or ql in (c.get("case_number") or "").lower()
                 or ql in (c.get("party_name") or "").lower()
                 or ql in (c.get("case_type_label") or "").lower()
                 or ql in (c.get("case_type_id") or "").lower()]
    if sort == "name":
        items.sort(key=lambda c: (c.get("nickname") or c.get("party_name") or c.get("case_type_label") or "").lower())
    elif sort == "type":
        items.sort(key=lambda c: (c.get("case_type_label") or "").lower())
    # default "updated" already sorted by query
    return items


@api.get("/cases/{case_id}")
async def get_case(case_id: str, user=Depends(get_user)):
    _snap = await db.collection("cases").document(case_id).get()
    c = _snap.to_dict() if _snap.exists else None
    if not c or c.get("user_id") != user["id"]:
        raise HTTPException(404, "Case not found")
    return enrich_case(c)


@api.put("/cases/{case_id}")
async def update_case(case_id: str, req: CaseUpdate, user=Depends(get_user)):
    _snap = await db.collection("cases").document(case_id).get()
    existing = _snap.to_dict() if _snap.exists else None
    if not existing or existing.get("user_id") != user["id"]:
        raise HTTPException(404, "Case not found")

    updates = req.model_dump(exclude_unset=True)

    # Court custom vs catalog handling
    if updates.get("court_source") == "custom" or updates.get("court_id") == "other" or (updates.get("court_id") is None and (updates.get("custom_court_name_gu") or updates.get("custom_court_name_en"))):
        updates["court_source"] = "custom"
        updates["court_id"] = None
        updates["court_custom"] = updates.get("custom_court_name_en") or updates.get("custom_court_name_gu") or updates.get("court_custom") or existing.get("court_custom")
        lang = updates.get("language") or existing.get("language") or "en"
        updates["court"] = updates.get("custom_court_name_gu") if lang == "gu" else updates.get("custom_court_name_en")
    elif updates.get("court_source") == "catalog" or (updates.get("court_id") and updates.get("court_id") != "other"):
        updates["court_source"] = "catalog"
        updates["custom_court_name_gu"] = None
        updates["custom_court_name_en"] = None
        updates["court_custom"] = None

    merged_payload = {**existing, **updates}
    if merged_payload.get("complaint_type") == "private":
        updates["police_station_id"] = None
        updates["police_station"] = None
        updates["police_station_custom"] = None
        merged_payload["police_station_id"] = None
        merged_payload["police_station"] = None
        merged_payload["police_station_custom"] = None
        if isinstance(updates.get("custom_fields"), dict):
            updates["custom_fields"].pop("fir_number", None)
            updates["custom_fields"].pop("police_station", None)
            updates["custom_fields"].pop("investigating_officer", None)
            updates["custom_fields"].pop("arrest_date", None)
        if isinstance(merged_payload.get("custom_fields"), dict):
            merged_payload["custom_fields"].pop("fir_number", None)
            merged_payload["custom_fields"].pop("police_station", None)
            merged_payload["custom_fields"].pop("investigating_officer", None)
            merged_payload["custom_fields"].pop("arrest_date", None)

    if not _CATALOG_MAPS_SYNCED:
        await _refresh_catalog_maps()
    validate_case_refs(merged_payload, existing=existing)

    # custom_fields: merge into existing so admin-configured values are never lost.
    if "custom_fields" in updates and updates["custom_fields"] is not None:
        validate_custom_fields(updates["custom_fields"])
        merged_custom = dict(existing.get("custom_fields") or {})
        merged_custom.update(updates["custom_fields"] or {})
        case_type_id = updates.get("case_type_id") or existing.get("case_type_id")
        updates["custom_fields"] = await resolve_custom_autofill(
            case_type_id, merged_custom, client_ctx_from(merged_payload)
        )

    # Flat client fields: default client_name to the primary party name (D3).
    if "party_name" in updates and not updates.get("client_name"):
        updates["client_name"] = updates["party_name"]

    updates["updated_at"] = now().isoformat()
    await db.collection("cases").document(case_id).set(updates, merge=True)
    _snap = await db.collection("cases").document(case_id).get()
    c = _snap.to_dict() if _snap.exists else None
    return enrich_case(c)


@api.post("/cases/{case_id}/archive")
async def archive_case(case_id: str, user=Depends(get_user)):
    doc = await db.collection("cases").document(case_id).get()
    if not doc.exists or doc.to_dict().get("user_id") != user["id"]:
        raise HTTPException(404, "Case not found")
    await db.collection("cases").document(case_id).set({"status": "archived", "updated_at": now().isoformat()}, merge=True)
    return {"success": True, "status": "archived"}


@api.post("/cases/{case_id}/restore")
async def restore_case(case_id: str, user=Depends(get_user)):
    doc = await db.collection("cases").document(case_id).get()
    if not doc.exists or doc.to_dict().get("user_id") != user["id"]:
        raise HTTPException(404, "Case not found")
    await db.collection("cases").document(case_id).set({"status": "active", "updated_at": now().isoformat()}, merge=True)
    return {"success": True, "status": "active"}


@api.delete("/cases/{case_id}")
async def delete_case(case_id: str, user=Depends(get_user)):
    doc = await db.collection("cases").document(case_id).get()
    if not doc.exists or doc.to_dict().get("user_id") != user["id"]:
        raise HTTPException(404, "Case not found")
    # Safety check: block deletion if case has linked applications or drafts
    apps = [d.to_dict() async for d in db.collection('applications').where(filter=firestore.FieldFilter('case_id', '==', case_id)).limit(1).stream()]
    drafts = [d.to_dict() async for d in db.collection('drafts').where(filter=firestore.FieldFilter('case_id', '==', case_id)).limit(1).stream()]
    if apps or drafts:
        raise HTTPException(
            status_code=400,
            detail="Cannot delete case: This case has saved applications or dependent document history. Archive the case instead to preserve your records."
        )
    await db.collection("cases").document(case_id).delete()
    return {"success": True}


# ============================================================
# TEMPLATES
# ============================================================
_AUTO_FILL_FIELDS = {
    "advocate_name", "today", "district", "court", "case_number", "case_type",
    "party_name", "opposite_party", "police_station", "law", "section",
    "client_name", "client_mobile", "client_email", "client_address", "client_district",
    # Derived values for the document-return application (never user-entered)
    "case_status_clause", "tense", "selected_party_role", "taluka_place",
    "date_display",
    # Case-level party roles + derived lines (v2 catalog — never user-entered)
    "party_role", "opposite_party_role", "party_line", "opposite_party_line",
    "case_or_crime",
    # Document exhibit marking application
    "court_name", "representing_party_role", "representing_party",
    "party_1_role", "party_1_name", "party_2_role", "party_2_name",
    "place", "date",
}

_COMPACT_OMIT_FIELD_OPTIONS_KEYS = frozenset({"district", "taluka", "court", "court_name", "case_type"})


def public_template(t: dict, compact: bool = False) -> dict:
    """Return the public-facing template shape (unchanged for backward compat)."""
    fields = t.get("fields", [])
    clean_fields = []
    for f in fields:
        field_dict = {
            "key": f["key"],
            "label_en": f.get("label_en", ""),
            "label_gu": f.get("label_gu", ""),
            "type": f.get("type", "text"),
            "required": f.get("required", True),
        }
        if "options" in f and f["options"] and not (compact and f["key"] in _COMPACT_OMIT_FIELD_OPTIONS_KEYS):
            field_dict["options"] = f["options"]
        if "default_value" in f and f["default_value"] is not None:
            field_dict["default_value"] = f["default_value"]
        if f.get("placeholder"):
            field_dict["placeholder"] = f["placeholder"]
        # v2 catalog field behavior: conditional fields (depends_on/show_when —
        # the "અન્ય/Other" pattern) and case-party selects (source).
        for opt_key in ("depends_on", "show_when", "source"):
            if f.get(opt_key):
                field_dict[opt_key] = f[opt_key]
        clean_fields.append(field_dict)
    res = {
        "id": t["id"],
        "name_en": t["name_en"],
        "name_gu": t["name_gu"],
        "category": t["category"],
        "fields": clean_fields,
    }
    # settings (margins/fonts/page_size) stay internal to document generation —
    # never exposed to the lawyer client; the public shape must remain unchanged.
    for opt_key in ["categories", "sub_category", "description", "tags", "case_types", "courts", "jurisdiction"]:
        if opt_key in t and t[opt_key]:
            res[opt_key] = t[opt_key]
    return res


def _get_canonical_exhibit_template() -> Optional[dict]:
    try:
        from test_seed_data import TEMPLATES as _TEST_TPLS
        match = next((t for t in _TEST_TPLS if t.get("id") == "document_exhibit_application"), None)
        if match:
            return match
    except Exception:
        pass
    return next((t for t in TEMPLATES if t.get("id") == "document_exhibit_application"), None)


def _get_canonical_certified_copy_template() -> Optional[dict]:
    try:
        from test_seed_data import TEMPLATES as _TEST_TPLS
        match = next((t for t in _TEST_TPLS if t.get("id") == "certified_copy_application"), None)
        if match:
            return match
    except Exception:
        pass
    return next((t for t in TEMPLATES if t.get("id") == "certified_copy_application"), None)


def _get_canonical_closing_purshish_template() -> Optional[dict]:
    try:
        from test_seed_data import TEMPLATES as _TEST_TPLS
        match = next((t for t in _TEST_TPLS if t.get("id") == "closing_purshish"), None)
        if match:
            return match
    except Exception:
        pass
    return next((t for t in TEMPLATES if t.get("id") == "closing_purshish"), None)


def _get_canonical_closing_argument_right_template() -> Optional[dict]:
    try:
        from test_seed_data import TEMPLATES as _TEST_TPLS
        match = next((t for t in _TEST_TPLS if t.get("id") == "closing_argument_right_application"), None)
        if match:
            return match
    except Exception:
        pass
    return next((t for t in TEMPLATES if t.get("id") == "closing_argument_right_application"), None)


def _get_canonical_reopen_right_to_argue_template() -> Optional[dict]:
    try:
        from test_seed_data import TEMPLATES as _TEST_TPLS
        match = next((t for t in _TEST_TPLS if t.get("id") == "reopen_right_to_argue_application"), None)
        if match:
            return match
    except Exception:
        pass
    return next((t for t in TEMPLATES if t.get("id") == "reopen_right_to_argue_application"), None)


def _get_canonical_exemption_arji_template() -> Optional[dict]:
    try:
        from test_seed_data import TEMPLATES as _TEST_TPLS
        match = next((t for t in _TEST_TPLS if t.get("id") == "exemption_arji"), None)
        if match:
            return match
    except Exception:
        pass
    return next((t for t in TEMPLATES if t.get("id") == "exemption_arji"), None)


def _get_canonical_dd_karavani_arji_template() -> Optional[dict]:
    try:
        from test_seed_data import TEMPLATES as _TEST_TPLS
        match = next((t for t in _TEST_TPLS if t.get("id") == "dd_karavani_arji"), None)
        if match:
            return match
    except Exception:
        pass
    return next((t for t in TEMPLATES if t.get("id") == "dd_karavani_arji"), None)


def _get_canonical_mudat_arji_template() -> Optional[dict]:
    try:
        from test_seed_data import TEMPLATES as _TEST_TPLS
        match = next((t for t in _TEST_TPLS if t.get("id") == "mudat_arji"), None)
        if match:
            return match
    except Exception:
        pass
    return next((t for t in TEMPLATES if t.get("id") == "mudat_arji"), None)


def _get_canonical_vakilatnama_criminal_template() -> Optional[dict]:
    try:
        from test_seed_data import TEMPLATES as _TEST_TPLS
        match = next((t for t in _TEST_TPLS if t.get("id") == "vakilatnama_criminal"), None)
        if match:
            return match
    except Exception:
        pass
    return next((t for t in TEMPLATES if t.get("id") == "vakilatnama_criminal"), None)


def _get_canonical_vakilatnama_civil_template() -> Optional[dict]:
    try:
        from test_seed_data import TEMPLATES as _TEST_TPLS
        match = next((t for t in _TEST_TPLS if t.get("id") == "vakilatnama_civil"), None)
        if match:
            return match
    except Exception:
        pass
    return next((t for t in TEMPLATES if t.get("id") == "vakilatnama_civil"), None)


def _get_canonical_fs_right_closure_application_template() -> Optional[dict]:
    try:
        from test_seed_data import TEMPLATES as _TEST_TPLS
        match = next((t for t in _TEST_TPLS if t.get("id") == "fs_right_closure_application"), None)
        if match:
            return match
    except Exception:
        pass
    return next((t for t in TEMPLATES if t.get("id") == "fs_right_closure_application"), None)


def _get_canonical_fs_right_reopen_application_template() -> Optional[dict]:
    try:
        from test_seed_data import TEMPLATES as _TEST_TPLS
        match = next((t for t in _TEST_TPLS if t.get("id") == "fs_right_reopen_application"), None)
        if match:
            return match
    except Exception:
        pass
    return next((t for t in TEMPLATES if t.get("id") == "fs_right_reopen_application"), None)


def _get_canonical_kam_board_par_levani_arji_template() -> Optional[dict]:
    try:
        from test_seed_data import TEMPLATES as _TEST_TPLS
        match = next((t for t in _TEST_TPLS if t.get("id") == "kam_board_par_levani_arji"), None)
        if match:
            return match
    except Exception:
        pass
    return next((t for t in TEMPLATES if t.get("id") == "kam_board_par_levani_arji"), None)


def _get_canonical_warrant_rad_karvani_arji_template() -> Optional[dict]:
    try:
        from test_seed_data import TEMPLATES as _TEST_TPLS
        match = next((t for t in _TEST_TPLS if t.get("id") == "warrant_rad_karvani_arji"), None)
        if match:
            return match
    except Exception:
        pass
    return next((t for t in TEMPLATES if t.get("id") == "warrant_rad_karvani_arji"), None)


def _get_canonical_ulat_tapas_no_haq_bandh_karavani_arji_template() -> Optional[dict]:
    try:
        from test_seed_data import TEMPLATES as _TEST_TPLS
        match = next((t for t in _TEST_TPLS if t.get("id") == "ulat_tapas_no_haq_bandh_karavani_arji"), None)
        if match:
            return match
    except Exception:
        pass
    return next((t for t in TEMPLATES if t.get("id") == "ulat_tapas_no_haq_bandh_karavani_arji"), None)


def _get_canonical_ulat_tapas_no_haq_kholvani_arji_template() -> Optional[dict]:
    try:
        from test_seed_data import TEMPLATES as _TEST_TPLS
        match = next((t for t in _TEST_TPLS if t.get("id") == "ulat_tapas_no_haq_kholvani_arji"), None)
        if match:
            return match
    except Exception:
        pass
    return next((t for t in TEMPLATES if t.get("id") == "ulat_tapas_no_haq_kholvani_arji"), None)


def _get_canonical_samadhan_purshish_template() -> Optional[dict]:
    try:
        from test_seed_data import TEMPLATES as _TEST_TPLS
        match = next((t for t in _TEST_TPLS if t.get("id") == "samadhan_purshish"), None)
        if match:
            return match
    except Exception:
        pass
    return next((t for t in TEMPLATES if t.get("id") == "samadhan_purshish"), None)


def _get_canonical_warrant_no_hath_bido_apvani_arji_template() -> Optional[dict]:
    try:
        from test_seed_data import TEMPLATES as _TEST_TPLS
        match = next((t for t in _TEST_TPLS if t.get("id") == "warrant_no_hath_bido_apvani_arji"), None)
        if match:
            return match
    except Exception:
        pass
    return next((t for t in TEMPLATES if t.get("id") == "warrant_no_hath_bido_apvani_arji"), None)


def _get_canonical_dastaveji_purava_list_template() -> Optional[dict]:
    try:
        from test_seed_data import TEMPLATES as _TEST_TPLS
        match = next((t for t in _TEST_TPLS if t.get("id") == "dastaveji_purava_list"), None)
        if match:
            return match
    except Exception:
        pass
    return next((t for t in TEMPLATES if t.get("id") == "dastaveji_purava_list"), None)


def _get_canonical_withdraw_purshis_template() -> Optional[dict]:
    try:
        from test_seed_data import TEMPLATES as _TEST_TPLS
        match = next((t for t in _TEST_TPLS if t.get("id") == "withdraw_purshis"), None)
        if match:
            return match
    except Exception:
        pass
    return next((t for t in TEMPLATES if t.get("id") == "withdraw_purshis"), None)


def _get_canonical_sogandnamu_nakal_mate_template() -> Optional[dict]:
    try:
        from test_seed_data import TEMPLATES as _TEST_TPLS
        match = next((t for t in _TEST_TPLS if t.get("id") == "sogandnamu_nakal_mate"), None)
        if match:
            return match
    except Exception:
        pass
    return next((t for t in TEMPLATES if t.get("id") == "sogandnamu_nakal_mate"), None)


def _get_canonical_certified_uncertified_copy_template() -> Optional[dict]:
    try:
        from test_seed_data import TEMPLATES as _TEST_TPLS
        match = next((t for t in _TEST_TPLS if t.get("id") == "certified_uncertified_copy_application"), None)
        if match:
            return match
    except Exception:
        pass
    return next((t for t in TEMPLATES if t.get("id") == "certified_uncertified_copy_application"), None)




async def _ensure_seed_complete() -> None:
    """Ensure database has been initialized with seed templates on first run."""
    if db is None:
        return
    _snap = await db.collection("system_settings").document("seed_complete").get()
    setting = _snap.to_dict() if _snap.exists else None
    if not setting or setting.get("value") is not True:
        await seed_templates()
    try:
        if db is not None:
            deleted_ids = await _get_deleted_template_ids()
            if "document_exhibit_application" not in deleted_ids:
                doc_ref = db.collection("templates").document("document_exhibit_application")
                snap = await doc_ref.get()
                if snap.exists:
                    cur = snap.to_dict()
                    cur_gu = cur.get("content_gu", "")
                    ex_seed = _get_canonical_exhibit_template()
                    if ex_seed:
                        needs_update = False
                        update_dict = {}
                        if cur_gu != ex_seed["content_gu"]:
                            update_dict["content_gu"] = ex_seed["content_gu"]
                            needs_update = True
                        if cur.get("content_en") != ex_seed["content_en"]:
                            update_dict["content_en"] = ex_seed["content_en"]
                            needs_update = True
                        if cur.get("settings") != ex_seed["settings"]:
                            update_dict["settings"] = ex_seed["settings"]
                            needs_update = True
                        if cur.get("fields") != ex_seed.get("fields"):
                            update_dict["fields"] = ex_seed["fields"]
                            needs_update = True
                        if cur.get("aliases") != ex_seed.get("aliases"):
                            update_dict["aliases"] = ex_seed["aliases"]
                            needs_update = True
                        if needs_update:
                            await doc_ref.update(update_dict)
                            invalidate_published_templates_cache()

            if "certified_copy_application" not in deleted_ids:
                doc_ref_cc = db.collection("templates").document("certified_copy_application")
                snap_cc = await doc_ref_cc.get()
                cc_seed = _get_canonical_certified_copy_template()
                if cc_seed:
                    if not snap_cc.exists:
                        await doc_ref_cc.set({
                            **cc_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        })
                        invalidate_published_templates_cache()
                    else:
                        cur_cc = snap_cc.to_dict()
                        needs_update = False
                        update_dict = {}
                        if cur_cc.get("content_gu") != cc_seed["content_gu"]:
                            update_dict["content_gu"] = cc_seed["content_gu"]
                            needs_update = True
                        if cur_cc.get("content_en") != cc_seed["content_en"]:
                            update_dict["content_en"] = cc_seed["content_en"]
                            needs_update = True
                        if cur_cc.get("settings") != cc_seed["settings"]:
                            update_dict["settings"] = cc_seed["settings"]
                            needs_update = True
                        if cur_cc.get("fields") != cc_seed.get("fields"):
                            update_dict["fields"] = cc_seed["fields"]
                            needs_update = True
                        if cur_cc.get("status") != "published":
                            update_dict["status"] = "published"
                            needs_update = True
                        if needs_update:
                            await doc_ref_cc.update(update_dict)
                            invalidate_published_templates_cache()

            if "closing_purshish" not in deleted_ids:
                doc_ref_cp = db.collection("templates").document("closing_purshish")
                snap_cp = await doc_ref_cp.get()
                cp_seed = _get_canonical_closing_purshish_template()
                if cp_seed:
                    if not snap_cp.exists:
                        await doc_ref_cp.set({
                            **cp_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        })
                        invalidate_published_templates_cache()
                    else:
                        cur_cp = snap_cp.to_dict()
                        needs_update = False
                        update_dict = {}
                        if cur_cp.get("content_gu") != cp_seed["content_gu"]:
                            update_dict["content_gu"] = cp_seed["content_gu"]
                            needs_update = True
                        if cur_cp.get("content_en") != cp_seed["content_en"]:
                            update_dict["content_en"] = cp_seed["content_en"]
                            needs_update = True
                        if cur_cp.get("settings") != cp_seed["settings"]:
                            update_dict["settings"] = cp_seed["settings"]
                            needs_update = True
                        if cur_cp.get("fields") != cp_seed.get("fields"):
                            update_dict["fields"] = cp_seed["fields"]
                            needs_update = True
                        if cur_cp.get("status") != "published":
                            update_dict["status"] = "published"
                            needs_update = True
                        if needs_update:
                            await doc_ref_cp.update(update_dict)
                            invalidate_published_templates_cache()

            if "closing_argument_right_application" not in deleted_ids:
                doc_ref_car = db.collection("templates").document("closing_argument_right_application")
                snap_car = await doc_ref_car.get()
                car_seed = _get_canonical_closing_argument_right_template()
                if car_seed:
                    if not snap_car.exists:
                        await doc_ref_car.set({
                            **car_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        })
                        invalidate_published_templates_cache()
                    else:
                        cur_car = snap_car.to_dict()
                        needs_update = False
                        update_dict = {}
                        if cur_car.get("content_gu") != car_seed["content_gu"]:
                            update_dict["content_gu"] = car_seed["content_gu"]
                            needs_update = True
                        if cur_car.get("content_en") != car_seed["content_en"]:
                            update_dict["content_en"] = car_seed["content_en"]
                            needs_update = True
                        if cur_car.get("settings") != car_seed["settings"]:
                            update_dict["settings"] = car_seed["settings"]
                            needs_update = True
                        if cur_car.get("fields") != car_seed.get("fields"):
                            update_dict["fields"] = car_seed["fields"]
                            needs_update = True
                        if cur_car.get("status") != "published":
                            update_dict["status"] = "published"
                            needs_update = True
                        if needs_update:
                            await doc_ref_car.update(update_dict)
                            invalidate_published_templates_cache()

            if "reopen_right_to_argue_application" not in deleted_ids:
                doc_ref_rr = db.collection("templates").document("reopen_right_to_argue_application")
                snap_rr = await doc_ref_rr.get()
                rr_seed = _get_canonical_reopen_right_to_argue_template()
                if rr_seed:
                    if not snap_rr.exists:
                        await doc_ref_rr.set({
                            **rr_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        })
                        invalidate_published_templates_cache()
                else:
                    cur_rr = snap_rr.to_dict()
                    needs_update = False
                    update_dict = {}
                    if cur_rr.get("content_gu") != rr_seed["content_gu"]:
                        update_dict["content_gu"] = rr_seed["content_gu"]
                        needs_update = True
                    if cur_rr.get("content_en") != rr_seed["content_en"]:
                        update_dict["content_en"] = rr_seed["content_en"]
                        needs_update = True
                    if cur_rr.get("settings") != rr_seed["settings"]:
                        update_dict["settings"] = rr_seed["settings"]
                        needs_update = True
                    if cur_rr.get("fields") != rr_seed.get("fields"):
                        update_dict["fields"] = rr_seed["fields"]
                        needs_update = True
                    if cur_rr.get("status") != "published":
                        update_dict["status"] = "published"
                        needs_update = True
                    if needs_update:
                        await doc_ref_rr.update(update_dict)
                        invalidate_published_templates_cache()

            if "exemption_arji" not in deleted_ids:
                doc_ref_ex = db.collection("templates").document("exemption_arji")
                snap_ex = await doc_ref_ex.get()
                ex_seed_arji = _get_canonical_exemption_arji_template()
                if ex_seed_arji:
                    if not snap_ex.exists:
                        await doc_ref_ex.set({
                            **ex_seed_arji,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        })
                        invalidate_published_templates_cache()
                    else:
                        cur_ex = snap_ex.to_dict()
                        needs_update = False
                        update_dict = {}
                        if cur_ex.get("content_gu") != ex_seed_arji["content_gu"]:
                            update_dict["content_gu"] = ex_seed_arji["content_gu"]
                            needs_update = True
                        if cur_ex.get("content_en") != ex_seed_arji["content_en"]:
                            update_dict["content_en"] = ex_seed_arji["content_en"]
                            needs_update = True
                        if cur_ex.get("settings") != ex_seed_arji["settings"]:
                            update_dict["settings"] = ex_seed_arji["settings"]
                            needs_update = True
                        if cur_ex.get("fields") != ex_seed_arji.get("fields"):
                            update_dict["fields"] = ex_seed_arji["fields"]
                            needs_update = True
                        if cur_ex.get("status") != "published":
                            update_dict["status"] = "published"
                            needs_update = True
                        if needs_update:
                            await doc_ref_ex.update(update_dict)
                            invalidate_published_templates_cache()

            if "dd_karavani_arji" not in deleted_ids:
                doc_ref_dd = db.collection("templates").document("dd_karavani_arji")
                snap_dd = await doc_ref_dd.get()
                dd_seed_arji = _get_canonical_dd_karavani_arji_template()
                if dd_seed_arji:
                    if not snap_dd.exists:
                        await doc_ref_dd.set({
                            **dd_seed_arji,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        })
                        invalidate_published_templates_cache()
                    else:
                        cur_dd = snap_dd.to_dict()
                        needs_update = False
                        update_dict = {}
                        if cur_dd.get("content_gu") != dd_seed_arji["content_gu"]:
                            update_dict["content_gu"] = dd_seed_arji["content_gu"]
                            needs_update = True
                        if cur_dd.get("content_en") != dd_seed_arji["content_en"]:
                            update_dict["content_en"] = dd_seed_arji["content_en"]
                            needs_update = True
                        if cur_dd.get("settings") != dd_seed_arji["settings"]:
                            update_dict["settings"] = dd_seed_arji["settings"]
                            needs_update = True
                        if cur_dd.get("fields") != dd_seed_arji.get("fields"):
                            update_dict["fields"] = dd_seed_arji["fields"]
                            needs_update = True
                        if cur_dd.get("status") != "published":
                            update_dict["status"] = "published"
                            needs_update = True
                        if needs_update:
                            await doc_ref_dd.update(update_dict)
                            invalidate_published_templates_cache()

            if "mudat_arji" not in deleted_ids:
                doc_ref_mudat = db.collection("templates").document("mudat_arji")
                snap_mudat = await doc_ref_mudat.get()
                mudat_seed_arji = _get_canonical_mudat_arji_template()
                if mudat_seed_arji:
                    if not snap_mudat.exists:
                        await doc_ref_mudat.set({
                            **mudat_seed_arji,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        })
                        invalidate_published_templates_cache()
                    else:
                        cur_mudat = snap_mudat.to_dict()
                        needs_update = False
                        update_dict = {}
                        if cur_mudat.get("content_gu") != mudat_seed_arji["content_gu"]:
                            update_dict["content_gu"] = mudat_seed_arji["content_gu"]
                            needs_update = True
                        if cur_mudat.get("content_en") != mudat_seed_arji["content_en"]:
                            update_dict["content_en"] = mudat_seed_arji["content_en"]
                            needs_update = True
                        if cur_mudat.get("settings") != mudat_seed_arji["settings"]:
                            update_dict["settings"] = mudat_seed_arji["settings"]
                            needs_update = True
                        if cur_mudat.get("fields") != mudat_seed_arji.get("fields"):
                            update_dict["fields"] = mudat_seed_arji["fields"]
                            needs_update = True
                        if cur_mudat.get("status") != "published":
                            update_dict["status"] = "published"
                            needs_update = True
                        if needs_update:
                            await doc_ref_mudat.update(update_dict)
                            invalidate_published_templates_cache()

            if "vakilatnama_criminal" not in deleted_ids:
                doc_ref_vcrim = db.collection("templates").document("vakilatnama_criminal")
                snap_vcrim = await doc_ref_vcrim.get()
                vcrim_seed = _get_canonical_vakilatnama_criminal_template()
                if vcrim_seed:
                    if not snap_vcrim.exists:
                        await doc_ref_vcrim.set({
                            **vcrim_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        })
                        invalidate_published_templates_cache()
                    else:
                        cur_vcrim = snap_vcrim.to_dict()
                        needs_update = False
                        update_dict = {}
                        if cur_vcrim.get("content_gu") != vcrim_seed["content_gu"]:
                            update_dict["content_gu"] = vcrim_seed["content_gu"]
                            needs_update = True
                        if cur_vcrim.get("content_en") != vcrim_seed["content_en"]:
                            update_dict["content_en"] = vcrim_seed["content_en"]
                            needs_update = True
                        if cur_vcrim.get("settings") != vcrim_seed["settings"]:
                            update_dict["settings"] = vcrim_seed["settings"]
                            needs_update = True
                        if cur_vcrim.get("fields") != vcrim_seed.get("fields"):
                            update_dict["fields"] = vcrim_seed["fields"]
                            needs_update = True
                        if cur_vcrim.get("status") != "published":
                            update_dict["status"] = "published"
                            needs_update = True
                        if cur_vcrim.get("category") != vcrim_seed.get("category"):
                            update_dict["category"] = vcrim_seed["category"]
                            needs_update = True
                        if cur_vcrim.get("name_gu") != vcrim_seed.get("name_gu"):
                            update_dict["name_gu"] = vcrim_seed["name_gu"]
                            needs_update = True
                        if cur_vcrim.get("name_en") != vcrim_seed.get("name_en"):
                            update_dict["name_en"] = vcrim_seed["name_en"]
                            needs_update = True
                        if needs_update:
                            await doc_ref_vcrim.update(update_dict)
                            invalidate_published_templates_cache()

            if "vakilatnama_civil" not in deleted_ids:
                doc_ref_vciv = db.collection("templates").document("vakilatnama_civil")
                snap_vciv = await doc_ref_vciv.get()
                vciv_seed = _get_canonical_vakilatnama_civil_template()
                if vciv_seed:
                    if not snap_vciv.exists:
                        await doc_ref_vciv.set({
                            **vciv_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        })
                        invalidate_published_templates_cache()
                    else:
                        cur_vciv = snap_vciv.to_dict()
                        needs_update = False
                        update_dict = {}
                        if cur_vciv.get("content_gu") != vciv_seed["content_gu"]:
                            update_dict["content_gu"] = vciv_seed["content_gu"]
                            needs_update = True
                        if cur_vciv.get("content_en") != vciv_seed["content_en"]:
                            update_dict["content_en"] = vciv_seed["content_en"]
                            needs_update = True
                        if cur_vciv.get("settings") != vciv_seed["settings"]:
                            update_dict["settings"] = vciv_seed["settings"]
                            needs_update = True
                        if cur_vciv.get("fields") != vciv_seed.get("fields"):
                            update_dict["fields"] = vciv_seed["fields"]
                            needs_update = True
                        if cur_vciv.get("status") != "published":
                            update_dict["status"] = "published"
                            needs_update = True
                        if cur_vciv.get("category") != vciv_seed.get("category"):
                            update_dict["category"] = vciv_seed["category"]
                            needs_update = True
                        if cur_vciv.get("name_gu") != vciv_seed.get("name_gu"):
                            update_dict["name_gu"] = vciv_seed["name_gu"]
                            needs_update = True
                        if cur_vciv.get("name_en") != vciv_seed.get("name_en"):
                            update_dict["name_en"] = vciv_seed["name_en"]
                            needs_update = True
                        if needs_update:
                            await doc_ref_vciv.update(update_dict)
                            invalidate_published_templates_cache()

            if "fs_right_closure_application" not in deleted_ids:
                doc_ref_fs = db.collection("templates").document("fs_right_closure_application")
                snap_fs = await doc_ref_fs.get()
                fs_seed = _get_canonical_fs_right_closure_application_template()
                if fs_seed:
                    if not snap_fs.exists:
                        await doc_ref_fs.set({
                            **fs_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        })
                        invalidate_published_templates_cache()
                    else:
                        cur_fs = snap_fs.to_dict()
                        needs_update = False
                        update_dict = {}
                        if cur_fs.get("content_gu") != fs_seed["content_gu"]:
                            update_dict["content_gu"] = fs_seed["content_gu"]
                            needs_update = True
                        if cur_fs.get("content_en") != fs_seed["content_en"]:
                            update_dict["content_en"] = fs_seed["content_en"]
                            needs_update = True
                        if cur_fs.get("settings") != fs_seed["settings"]:
                            update_dict["settings"] = fs_seed["settings"]
                            needs_update = True
                        if cur_fs.get("fields") != fs_seed.get("fields"):
                            update_dict["fields"] = fs_seed["fields"]
                            needs_update = True
                        if cur_fs.get("status") != "published":
                            update_dict["status"] = "published"
                            needs_update = True
                        if cur_fs.get("category") != fs_seed.get("category"):
                            update_dict["category"] = fs_seed["category"]
                            needs_update = True
                        if cur_fs.get("name_gu") != fs_seed.get("name_gu"):
                            update_dict["name_gu"] = fs_seed["name_gu"]
                            needs_update = True
                        if cur_fs.get("name_en") != fs_seed.get("name_en"):
                            update_dict["name_en"] = fs_seed["name_en"]
                            needs_update = True
                        if needs_update:
                            await doc_ref_fs.update(update_dict)
                            invalidate_published_templates_cache()

            if "fs_right_reopen_application" not in deleted_ids:
                doc_ref_fs_reopen = db.collection("templates").document("fs_right_reopen_application")
                snap_fs_reopen = await doc_ref_fs_reopen.get()
                fs_reopen_seed = _get_canonical_fs_right_reopen_application_template()
                if fs_reopen_seed:
                    if not snap_fs_reopen.exists:
                        await doc_ref_fs_reopen.set({
                            **fs_reopen_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        })
                        invalidate_published_templates_cache()
                    else:
                        cur_fs_reopen = snap_fs_reopen.to_dict()
                        needs_update = False
                        update_dict = {}
                        if cur_fs_reopen.get("content_gu") != fs_reopen_seed["content_gu"]:
                            update_dict["content_gu"] = fs_reopen_seed["content_gu"]
                            needs_update = True
                        if cur_fs_reopen.get("content_en") != fs_reopen_seed["content_en"]:
                            update_dict["content_en"] = fs_reopen_seed["content_en"]
                            needs_update = True
                        if cur_fs_reopen.get("settings") != fs_reopen_seed["settings"]:
                            update_dict["settings"] = fs_reopen_seed["settings"]
                            needs_update = True
                        if cur_fs_reopen.get("fields") != fs_reopen_seed.get("fields"):
                            update_dict["fields"] = fs_reopen_seed["fields"]
                            needs_update = True
                        if cur_fs_reopen.get("status") != "published":
                            update_dict["status"] = "published"
                            needs_update = True
                        if cur_fs_reopen.get("category") != fs_reopen_seed.get("category"):
                            update_dict["category"] = fs_reopen_seed["category"]
                            needs_update = True
                        if cur_fs_reopen.get("name_gu") != fs_reopen_seed.get("name_gu"):
                            update_dict["name_gu"] = fs_reopen_seed["name_gu"]
                            needs_update = True
                        if cur_fs_reopen.get("name_en") != fs_reopen_seed.get("name_en"):
                            update_dict["name_en"] = fs_reopen_seed["name_en"]
                            needs_update = True
                        if needs_update:
                            await doc_ref_fs_reopen.update(update_dict)
                            invalidate_published_templates_cache()

            if "kam_board_par_levani_arji" not in deleted_ids:
                doc_ref_kam_board = db.collection("templates").document("kam_board_par_levani_arji")
                snap_kam_board = await doc_ref_kam_board.get()
                kam_board_seed = _get_canonical_kam_board_par_levani_arji_template()
                if kam_board_seed:
                    if not snap_kam_board.exists:
                        await doc_ref_kam_board.set({
                            **kam_board_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        })
                        invalidate_published_templates_cache()
                    else:
                        cur_kb = snap_kam_board.to_dict()
                        needs_update = False
                        update_dict = {}
                        if cur_kb.get("content_gu") != kam_board_seed["content_gu"]:
                            update_dict["content_gu"] = kam_board_seed["content_gu"]
                            needs_update = True
                        if cur_kb.get("content_en") != kam_board_seed["content_en"]:
                            update_dict["content_en"] = kam_board_seed["content_en"]
                            needs_update = True
                        if cur_kb.get("settings") != kam_board_seed["settings"]:
                            update_dict["settings"] = kam_board_seed["settings"]
                            needs_update = True
                        if cur_kb.get("fields") != kam_board_seed.get("fields"):
                            update_dict["fields"] = kam_board_seed["fields"]
                            needs_update = True
                        if cur_kb.get("status") != "published":
                            update_dict["status"] = "published"
                            needs_update = True
                        if cur_kb.get("category") != kam_board_seed.get("category"):
                            update_dict["category"] = kam_board_seed["category"]
                            needs_update = True
                        if cur_kb.get("name_gu") != kam_board_seed.get("name_gu"):
                            update_dict["name_gu"] = kam_board_seed["name_gu"]
                            needs_update = True
                        if cur_kb.get("name_en") != kam_board_seed.get("name_en"):
                            update_dict["name_en"] = kam_board_seed["name_en"]
                            needs_update = True
                        if needs_update:
                            await doc_ref_kam_board.update(update_dict)
                            invalidate_published_templates_cache()

            if "warrant_rad_karvani_arji" not in deleted_ids:
                doc_ref_warrant_rad = db.collection("templates").document("warrant_rad_karvani_arji")
                snap_warrant_rad = await doc_ref_warrant_rad.get()
                warrant_rad_seed = _get_canonical_warrant_rad_karvani_arji_template()
                if warrant_rad_seed:
                    if not snap_warrant_rad.exists:
                        await doc_ref_warrant_rad.set({
                            **warrant_rad_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        })
                        invalidate_published_templates_cache()
                    else:
                        cur_wr = snap_warrant_rad.to_dict()
                        needs_update = False
                        update_dict = {}
                        if cur_wr.get("content_gu") != warrant_rad_seed["content_gu"]:
                            update_dict["content_gu"] = warrant_rad_seed["content_gu"]
                            needs_update = True
                        if cur_wr.get("content_en") != warrant_rad_seed["content_en"]:
                            update_dict["content_en"] = warrant_rad_seed["content_en"]
                            needs_update = True
                        if cur_wr.get("settings") != warrant_rad_seed["settings"]:
                            update_dict["settings"] = warrant_rad_seed["settings"]
                            needs_update = True
                        if cur_wr.get("fields") != warrant_rad_seed.get("fields"):
                            update_dict["fields"] = warrant_rad_seed["fields"]
                            needs_update = True
                        if cur_wr.get("status") != "published":
                            update_dict["status"] = "published"
                            needs_update = True
                        if cur_wr.get("category") != warrant_rad_seed.get("category"):
                            update_dict["category"] = warrant_rad_seed["category"]
                            needs_update = True
                        if cur_wr.get("name_gu") != warrant_rad_seed.get("name_gu"):
                            update_dict["name_gu"] = warrant_rad_seed["name_gu"]
                            needs_update = True
                        if cur_wr.get("name_en") != warrant_rad_seed.get("name_en"):
                            update_dict["name_en"] = warrant_rad_seed["name_en"]
                            needs_update = True
                        if needs_update:
                            await doc_ref_warrant_rad.update(update_dict)
                            invalidate_published_templates_cache()

            if "ulat_tapas_no_haq_bandh_karavani_arji" not in deleted_ids:
                doc_ref_ulat_tapas = db.collection("templates").document("ulat_tapas_no_haq_bandh_karavani_arji")
                snap_ulat_tapas = await doc_ref_ulat_tapas.get()
                ulat_tapas_seed = _get_canonical_ulat_tapas_no_haq_bandh_karavani_arji_template()
                if ulat_tapas_seed:
                    if not snap_ulat_tapas.exists:
                        await doc_ref_ulat_tapas.set({
                            **ulat_tapas_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        })
                        invalidate_published_templates_cache()
                    else:
                        cur_ut = snap_ulat_tapas.to_dict()
                        needs_update = False
                        update_dict = {}
                        if cur_ut.get("content_gu") != ulat_tapas_seed["content_gu"]:
                            update_dict["content_gu"] = ulat_tapas_seed["content_gu"]
                            needs_update = True
                        if cur_ut.get("content_en") != ulat_tapas_seed["content_en"]:
                            update_dict["content_en"] = ulat_tapas_seed["content_en"]
                            needs_update = True
                        if cur_ut.get("settings") != ulat_tapas_seed["settings"]:
                            update_dict["settings"] = ulat_tapas_seed["settings"]
                            needs_update = True
                        if cur_ut.get("fields") != ulat_tapas_seed.get("fields"):
                            update_dict["fields"] = ulat_tapas_seed["fields"]
                            needs_update = True
                        if cur_ut.get("status") != "published":
                            update_dict["status"] = "published"
                            needs_update = True
                        if cur_ut.get("category") != ulat_tapas_seed.get("category"):
                            update_dict["category"] = ulat_tapas_seed["category"]
                            needs_update = True
                        if cur_ut.get("name_gu") != ulat_tapas_seed.get("name_gu"):
                            update_dict["name_gu"] = ulat_tapas_seed["name_gu"]
                            needs_update = True
                        if cur_ut.get("name_en") != ulat_tapas_seed.get("name_en"):
                            update_dict["name_en"] = ulat_tapas_seed["name_en"]
                            needs_update = True
                        if needs_update:
                            await doc_ref_ulat_tapas.update(update_dict)
                            invalidate_published_templates_cache()

            if "ulat_tapas_no_haq_kholvani_arji" not in deleted_ids:
                doc_ref_ut_khol = db.collection("templates").document("ulat_tapas_no_haq_kholvani_arji")
                snap_ut_khol = await doc_ref_ut_khol.get()
                ut_khol_seed = _get_canonical_ulat_tapas_no_haq_kholvani_arji_template()
                if ut_khol_seed:
                    if not snap_ut_khol.exists:
                        await doc_ref_ut_khol.set({
                            **ut_khol_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        })
                        invalidate_published_templates_cache()
                    else:
                        cur_utk = snap_ut_khol.to_dict()
                        needs_update = False
                        update_dict = {}
                        if cur_utk.get("content_gu") != ut_khol_seed["content_gu"]:
                            update_dict["content_gu"] = ut_khol_seed["content_gu"]
                            needs_update = True
                        if cur_utk.get("content_en") != ut_khol_seed["content_en"]:
                            update_dict["content_en"] = ut_khol_seed["content_en"]
                            needs_update = True
                        if cur_utk.get("settings") != ut_khol_seed["settings"]:
                            update_dict["settings"] = ut_khol_seed["settings"]
                            needs_update = True
                        if cur_utk.get("fields") != ut_khol_seed.get("fields"):
                            update_dict["fields"] = ut_khol_seed["fields"]
                            needs_update = True
                        if cur_utk.get("status") != "published":
                            update_dict["status"] = "published"
                            needs_update = True
                        if cur_utk.get("category") != ut_khol_seed.get("category"):
                            update_dict["category"] = ut_khol_seed["category"]
                            needs_update = True
                        if cur_utk.get("name_gu") != ut_khol_seed.get("name_gu"):
                            update_dict["name_gu"] = ut_khol_seed["name_gu"]
                            needs_update = True
                        if cur_utk.get("name_en") != ut_khol_seed.get("name_en"):
                            update_dict["name_en"] = ut_khol_seed["name_en"]
                            needs_update = True
                        if needs_update:
                            await doc_ref_ut_khol.update(update_dict)
                            invalidate_published_templates_cache()
            if "samadhan_purshish" not in deleted_ids:
                doc_ref_samadhan = db.collection("templates").document("samadhan_purshish")
                snap_samadhan = await doc_ref_samadhan.get()
                samadhan_seed = _get_canonical_samadhan_purshish_template()
                if samadhan_seed:
                    if not snap_samadhan.exists:
                        await doc_ref_samadhan.set({
                            **samadhan_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        })
                        invalidate_published_templates_cache()
                    else:
                        cur_sam = snap_samadhan.to_dict()
                        needs_update = False
                        update_dict = {}
                        if cur_sam.get("content_gu") != samadhan_seed["content_gu"]:
                            update_dict["content_gu"] = samadhan_seed["content_gu"]
                            needs_update = True
                        if cur_sam.get("content_en") != samadhan_seed["content_en"]:
                            update_dict["content_en"] = samadhan_seed["content_en"]
                            needs_update = True
                        if cur_sam.get("settings") != samadhan_seed["settings"]:
                            update_dict["settings"] = samadhan_seed["settings"]
                            needs_update = True
                        if cur_sam.get("fields") != samadhan_seed.get("fields"):
                            update_dict["fields"] = samadhan_seed["fields"]
                            needs_update = True
                        if cur_sam.get("status") != "published":
                            update_dict["status"] = "published"
                            needs_update = True
                        if cur_sam.get("category") != samadhan_seed.get("category"):
                            update_dict["category"] = samadhan_seed["category"]
                            needs_update = True
                        if cur_sam.get("name_gu") != samadhan_seed.get("name_gu"):
                            update_dict["name_gu"] = samadhan_seed["name_gu"]
                            needs_update = True
                        if cur_sam.get("name_en") != samadhan_seed.get("name_en"):
                            update_dict["name_en"] = samadhan_seed["name_en"]
                            needs_update = True
                        if needs_update:
                            await doc_ref_samadhan.update(update_dict)
                            invalidate_published_templates_cache()
            if "warrant_no_hath_bido_apvani_arji" not in deleted_ids:
                doc_ref_wb = db.collection("templates").document("warrant_no_hath_bido_apvani_arji")
                snap_wb = await doc_ref_wb.get()
                wb_seed = _get_canonical_warrant_no_hath_bido_apvani_arji_template()
                if wb_seed:
                    if not snap_wb.exists:
                        await doc_ref_wb.set({
                            **wb_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        })
                        invalidate_published_templates_cache()
                    else:
                        cur_wb = snap_wb.to_dict()
                        needs_update = False
                        update_dict = {}
                        if cur_wb.get("content_gu") != wb_seed["content_gu"]:
                            update_dict["content_gu"] = wb_seed["content_gu"]
                            needs_update = True
                        if cur_wb.get("content_en") != wb_seed["content_en"]:
                            update_dict["content_en"] = wb_seed["content_en"]
                            needs_update = True
                        if cur_wb.get("settings") != wb_seed["settings"]:
                            update_dict["settings"] = wb_seed["settings"]
                            needs_update = True
                        if cur_wb.get("fields") != wb_seed.get("fields"):
                            update_dict["fields"] = wb_seed["fields"]
                            needs_update = True
                        if cur_wb.get("status") != "published":
                            update_dict["status"] = "published"
                            needs_update = True
                        if cur_wb.get("category") != wb_seed.get("category"):
                            update_dict["category"] = wb_seed["category"]
                            needs_update = True
                        if cur_wb.get("name_gu") != wb_seed.get("name_gu"):
                            update_dict["name_gu"] = wb_seed["name_gu"]
                            needs_update = True
                        if cur_wb.get("name_en") != wb_seed.get("name_en"):
                            update_dict["name_en"] = wb_seed["name_en"]
                            needs_update = True
                        if needs_update:
                            await doc_ref_wb.update(update_dict)
                            invalidate_published_templates_cache()
            if "dastaveji_purava_list" not in deleted_ids:
                doc_ref_dp = db.collection("templates").document("dastaveji_purava_list")
                snap_dp = await doc_ref_dp.get()
                dp_seed = _get_canonical_dastaveji_purava_list_template()
                if dp_seed:
                    if not snap_dp.exists:
                        await doc_ref_dp.set({
                            **dp_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        })
                        invalidate_published_templates_cache()
                    else:
                        cur_dp = snap_dp.to_dict()
                        update_dict = {}
                        for fld in ("content_gu", "content_en", "settings", "fields", "category", "categories", "name_gu", "name_en", "aliases"):
                            if cur_dp.get(fld) != dp_seed.get(fld):
                                update_dict[fld] = dp_seed.get(fld)
                        if cur_dp.get("status") != "published":
                            update_dict["status"] = "published"
                        if update_dict:
                            await doc_ref_dp.update(update_dict)
                            invalidate_published_templates_cache()
            if "withdraw_purshis" not in deleted_ids:
                doc_ref_wp = db.collection("templates").document("withdraw_purshis")
                snap_wp = await doc_ref_wp.get()
                wp_seed = _get_canonical_withdraw_purshis_template()
                if wp_seed:
                    if not snap_wp.exists:
                        await doc_ref_wp.set({
                            **wp_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        })
                        invalidate_published_templates_cache()
                    else:
                        cur_wp = snap_wp.to_dict()
                        update_dict = {}
                        for fld in ("content_gu", "content_en", "settings", "fields", "category", "categories", "name_gu", "name_en", "aliases"):
                            if cur_wp.get(fld) != wp_seed.get(fld):
                                update_dict[fld] = wp_seed.get(fld)
                        if cur_wp.get("status") != "published":
                            update_dict["status"] = "published"
                        if update_dict:
                            await doc_ref_wp.update(update_dict)
                            invalidate_published_templates_cache()
            if "sogandnamu_nakal_mate" not in deleted_ids:
                doc_ref_sn = db.collection("templates").document("sogandnamu_nakal_mate")
                snap_sn = await doc_ref_sn.get()
                sn_seed = _get_canonical_sogandnamu_nakal_mate_template()
                if sn_seed:
                    if not snap_sn.exists:
                        await doc_ref_sn.set({
                            **sn_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        })
                        invalidate_published_templates_cache()
                    else:
                        cur_sn = snap_sn.to_dict()
                        update_dict = {}
                        for fld in ("content_gu", "content_en", "settings", "fields", "category", "categories", "name_gu", "name_en", "aliases"):
                            if cur_sn.get(fld) != sn_seed.get(fld):
                                update_dict[fld] = sn_seed.get(fld)
                        if cur_sn.get("status") != "published":
                            update_dict["status"] = "published"
                        if update_dict:
                            await doc_ref_sn.update(update_dict)
                            invalidate_published_templates_cache()
            if "certified_uncertified_copy_application" not in deleted_ids:
                doc_ref_cuc = db.collection("templates").document("certified_uncertified_copy_application")
                snap_cuc = await doc_ref_cuc.get()
                cuc_seed = _get_canonical_certified_uncertified_copy_template()
                if cuc_seed:
                    if not snap_cuc.exists:
                        await doc_ref_cuc.set({
                            **cuc_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        })
                        invalidate_published_templates_cache()
                    else:
                        cur_cuc = snap_cuc.to_dict()
                        update_dict = {}
                        for fld in ("content_gu", "content_en", "settings", "fields", "category", "categories", "name_gu", "name_en", "aliases"):
                            if cur_cuc.get(fld) != cuc_seed.get(fld):
                                update_dict[fld] = cuc_seed.get(fld)
                        if cur_cuc.get("status") != "published":
                            update_dict["status"] = "published"
                        if update_dict:
                            await doc_ref_cuc.update(update_dict)
                            invalidate_published_templates_cache()
    except Exception as e:
        logger.warning(f"Could not heal templates in db: {e}")


_PUBLISHED_TEMPLATES_CACHE: dict = {"data": None, "expires_at": 0.0}
_PUBLISHED_TEMPLATES_LOCK = threading.Lock()
_PUBLISHED_TEMPLATES_TTL_SEC = 60.0

def invalidate_published_templates_cache():
    with _PUBLISHED_TEMPLATES_LOCK:
        _PUBLISHED_TEMPLATES_CACHE["data"] = None
        _PUBLISHED_TEMPLATES_CACHE["expires_at"] = 0.0
    _DELETED_TPL_IDS_CACHE["data"] = None
    _DELETED_TPL_IDS_CACHE["expires_at"] = 0.0
    _DELETED_CATALOG_CACHE.pop("template", None)

async def _get_published_templates() -> list:
    """Return published templates from db.templates ONLY (single source of truth).
    Hides draft, archived, or deleted templates.
    Cached in-memory with TTL."""
    if _is_templates_disabled():
        return []
    now_ts = time.time()
    with _PUBLISHED_TEMPLATES_LOCK:
        if _PUBLISHED_TEMPLATES_CACHE["data"] is not None and now_ts < _PUBLISHED_TEMPLATES_CACHE["expires_at"]:
            return list(_PUBLISHED_TEMPLATES_CACHE["data"])

    deleted_ids = await _get_deleted_template_ids()
    db_templates = []
    if db is not None:
        db_templates = [d.to_dict() async for d in db.collection("templates").where(filter=firestore.FieldFilter("status", "==", "published")).limit(1000).stream()]
        db_templates = [t for t in db_templates if t.get("id") not in deleted_ids and t.get("template_id") not in deleted_ids and t.get("base_key") not in deleted_ids and t.get("slug") not in deleted_ids]
        for t in db_templates:
            if (t.get("id") == "document_exhibit_application" or t.get("template_id") == "document_exhibit_application"):
                ex_seed = _get_canonical_exhibit_template()
                if ex_seed:
                    needs_update = False
                    if t.get("content_gu") != ex_seed["content_gu"]:
                        t["content_gu"] = ex_seed["content_gu"]
                        needs_update = True
                    if t.get("content_en") != ex_seed["content_en"]:
                        t["content_en"] = ex_seed["content_en"]
                        needs_update = True
                    if t.get("settings") != ex_seed["settings"]:
                        t["settings"] = ex_seed["settings"]
                        needs_update = True
                    if t.get("fields") != ex_seed.get("fields"):
                        t["fields"] = ex_seed["fields"]
                        needs_update = True
                    if t.get("aliases") != ex_seed.get("aliases"):
                        t["aliases"] = ex_seed["aliases"]
                        needs_update = True
                    if needs_update and db is not None:
                        try:
                            asyncio.create_task(db.collection("templates").document(t.get("id", "document_exhibit_application")).update({
                                "content_gu": t["content_gu"],
                                "content_en": t["content_en"],
                                "settings": t["settings"],
                                "fields": t["fields"],
                                "aliases": t["aliases"],
                            }))
                        except Exception:
                            pass
            if (t.get("id") == "certified_copy_application" or t.get("template_id") == "certified_copy_application"):
                cc_seed = _get_canonical_certified_copy_template()
                if cc_seed:
                    needs_update = False
                    if t.get("content_gu") != cc_seed["content_gu"]:
                        t["content_gu"] = cc_seed["content_gu"]
                        needs_update = True
                    if t.get("content_en") != cc_seed["content_en"]:
                        t["content_en"] = cc_seed["content_en"]
                        needs_update = True
                    if t.get("settings") != cc_seed["settings"]:
                        t["settings"] = cc_seed["settings"]
                        needs_update = True
                    if t.get("fields") != cc_seed.get("fields"):
                        t["fields"] = cc_seed["fields"]
                        needs_update = True
                    if needs_update and db is not None:
                        try:
                            asyncio.create_task(db.collection("templates").document(t.get("id", "certified_copy_application")).update({
                                "content_gu": t["content_gu"],
                                "content_en": t["content_en"],
                                "settings": t["settings"],
                                "fields": t["fields"],
                            }))
                        except Exception:
                            pass
            if (t.get("id") == "closing_purshish" or t.get("template_id") == "closing_purshish"):
                cp_seed = _get_canonical_closing_purshish_template()
                if cp_seed:
                    needs_update = False
                    if t.get("content_gu") != cp_seed["content_gu"]:
                        t["content_gu"] = cp_seed["content_gu"]
                        needs_update = True
                    if t.get("content_en") != cp_seed["content_en"]:
                        t["content_en"] = cp_seed["content_en"]
                        needs_update = True
                    if t.get("settings") != cp_seed["settings"]:
                        t["settings"] = cp_seed["settings"]
                        needs_update = True
                    if t.get("fields") != cp_seed.get("fields"):
                        t["fields"] = cp_seed["fields"]
                        needs_update = True
                    if needs_update and db is not None:
                        try:
                            asyncio.create_task(db.collection("templates").document(t.get("id", "closing_purshish")).update({
                                "content_gu": t["content_gu"],
                                "content_en": t["content_en"],
                                "settings": t["settings"],
                                "fields": t["fields"],
                            }))
                        except Exception:
                            pass
            if (t.get("id") == "closing_argument_right_application" or t.get("template_id") == "closing_argument_right_application"):
                car_seed = _get_canonical_closing_argument_right_template()
                if car_seed:
                    needs_update = False
                    if t.get("content_gu") != car_seed["content_gu"]:
                        t["content_gu"] = car_seed["content_gu"]
                        needs_update = True
                    if t.get("content_en") != car_seed["content_en"]:
                        t["content_en"] = car_seed["content_en"]
                        needs_update = True
                    if t.get("settings") != car_seed["settings"]:
                        t["settings"] = car_seed["settings"]
                        needs_update = True
                    if t.get("fields") != car_seed.get("fields"):
                        t["fields"] = car_seed["fields"]
                        needs_update = True
                    if needs_update and db is not None:
                        try:
                            asyncio.create_task(db.collection("templates").document(t.get("id", "closing_argument_right_application")).update({
                                "content_gu": t["content_gu"],
                                "content_en": t["content_en"],
                                "settings": t["settings"],
                                "fields": t["fields"],
                            }))
                        except Exception:
                            pass
            if (t.get("id") == "reopen_right_to_argue_application" or t.get("template_id") == "reopen_right_to_argue_application"):
                rr_seed = _get_canonical_reopen_right_to_argue_template()
                if rr_seed:
                    needs_update = False
                    if t.get("content_gu") != rr_seed["content_gu"]:
                        t["content_gu"] = rr_seed["content_gu"]
                        needs_update = True
                    if t.get("content_en") != rr_seed["content_en"]:
                        t["content_en"] = rr_seed["content_en"]
                        needs_update = True
                    if t.get("settings") != rr_seed["settings"]:
                        t["settings"] = rr_seed["settings"]
                        needs_update = True
                    if t.get("fields") != rr_seed.get("fields"):
                        t["fields"] = rr_seed["fields"]
                        needs_update = True
                    if needs_update and db is not None:
                        try:
                            asyncio.create_task(db.collection("templates").document(t.get("id", "reopen_right_to_argue_application")).update({
                                "content_gu": t["content_gu"],
                                "content_en": t["content_en"],
                                "settings": t["settings"],
                                "fields": t["fields"],
                            }))
                        except Exception:
                            pass
            if (t.get("id") == "exemption_arji" or t.get("template_id") == "exemption_arji"):
                ex_seed = _get_canonical_exemption_arji_template()
                if ex_seed:
                    needs_update = False
                    if t.get("content_gu") != ex_seed["content_gu"]:
                        t["content_gu"] = ex_seed["content_gu"]
                        needs_update = True
                    if t.get("content_en") != ex_seed["content_en"]:
                        t["content_en"] = ex_seed["content_en"]
                        needs_update = True
                    if t.get("settings") != ex_seed["settings"]:
                        t["settings"] = ex_seed["settings"]
                        needs_update = True
                    if t.get("fields") != ex_seed.get("fields"):
                        t["fields"] = ex_seed["fields"]
                        needs_update = True
                    if needs_update and db is not None:
                        try:
                            asyncio.create_task(db.collection("templates").document(t.get("id", "exemption_arji")).update({
                                "content_gu": t["content_gu"],
                                "content_en": t["content_en"],
                                "settings": t["settings"],
                                "fields": t["fields"],
                            }))
                        except Exception:
                            pass
            if (t.get("id") == "dd_karavani_arji" or t.get("template_id") == "dd_karavani_arji"):
                dd_seed = _get_canonical_dd_karavani_arji_template()
                if dd_seed:
                    needs_update = False
                    if t.get("content_gu") != dd_seed["content_gu"]:
                        t["content_gu"] = dd_seed["content_gu"]
                        needs_update = True
                    if t.get("content_en") != dd_seed["content_en"]:
                        t["content_en"] = dd_seed["content_en"]
                        needs_update = True
                    if t.get("settings") != dd_seed["settings"]:
                        t["settings"] = dd_seed["settings"]
                        needs_update = True
                    if t.get("fields") != dd_seed.get("fields"):
                        t["fields"] = dd_seed["fields"]
                        needs_update = True
                    if needs_update and db is not None:
                        try:
                            asyncio.create_task(db.collection("templates").document(t.get("id", "dd_karavani_arji")).update({
                                "content_gu": t["content_gu"],
                                "content_en": t["content_en"],
                                "settings": t["settings"],
                                "fields": t["fields"],
                            }))
                        except Exception:
                            pass
            if (t.get("id") == "mudat_arji" or t.get("template_id") == "mudat_arji"):
                mudat_seed = _get_canonical_mudat_arji_template()
                if mudat_seed:
                    needs_update = False
                    if t.get("content_gu") != mudat_seed["content_gu"]:
                        t["content_gu"] = mudat_seed["content_gu"]
                        needs_update = True
                    if t.get("content_en") != mudat_seed["content_en"]:
                        t["content_en"] = mudat_seed["content_en"]
                        needs_update = True
                    if t.get("settings") != mudat_seed["settings"]:
                        t["settings"] = mudat_seed["settings"]
                        needs_update = True
                    if t.get("fields") != mudat_seed.get("fields"):
                        t["fields"] = mudat_seed["fields"]
                        needs_update = True
                    if needs_update and db is not None:
                        try:
                            asyncio.create_task(db.collection("templates").document(t.get("id", "mudat_arji")).update({
                                "content_gu": t["content_gu"],
                                "content_en": t["content_en"],
                                "settings": t["settings"],
                                "fields": t["fields"],
                            }))
                        except Exception:
                            pass
            if (t.get("id") == "vakilatnama_criminal" or t.get("template_id") == "vakilatnama_criminal"):
                vcrim_seed = _get_canonical_vakilatnama_criminal_template()
                if vcrim_seed:
                    needs_update = False
                    if t.get("content_gu") != vcrim_seed["content_gu"]:
                        t["content_gu"] = vcrim_seed["content_gu"]
                        needs_update = True
                    if t.get("content_en") != vcrim_seed["content_en"]:
                        t["content_en"] = vcrim_seed["content_en"]
                        needs_update = True
                    if t.get("settings") != vcrim_seed["settings"]:
                        t["settings"] = vcrim_seed["settings"]
                        needs_update = True
                    if t.get("fields") != vcrim_seed.get("fields"):
                        t["fields"] = vcrim_seed["fields"]
                        needs_update = True
                    if t.get("name_gu") != vcrim_seed.get("name_gu"):
                        t["name_gu"] = vcrim_seed["name_gu"]
                        needs_update = True
                    if t.get("name_en") != vcrim_seed.get("name_en"):
                        t["name_en"] = vcrim_seed["name_en"]
                        needs_update = True
                    if t.get("category") != vcrim_seed.get("category"):
                        t["category"] = vcrim_seed["category"]
                        needs_update = True
                    if needs_update and db is not None:
                        try:
                            asyncio.create_task(db.collection("templates").document(t.get("id", "vakilatnama_criminal")).update({
                                "content_gu": t["content_gu"],
                                "content_en": t["content_en"],
                                "settings": t["settings"],
                                "fields": t["fields"],
                                "name_gu": t["name_gu"],
                                "name_en": t["name_en"],
                                "category": t["category"],
                            }))
                        except Exception:
                            pass
            if (t.get("id") == "vakilatnama_civil" or t.get("template_id") == "vakilatnama_civil"):
                vciv_seed = _get_canonical_vakilatnama_civil_template()
                if vciv_seed:
                    needs_update = False
                    if t.get("content_gu") != vciv_seed["content_gu"]:
                        t["content_gu"] = vciv_seed["content_gu"]
                        needs_update = True
                    if t.get("content_en") != vciv_seed["content_en"]:
                        t["content_en"] = vciv_seed["content_en"]
                        needs_update = True
                    if t.get("settings") != vciv_seed["settings"]:
                        t["settings"] = vciv_seed["settings"]
                        needs_update = True
                    if t.get("fields") != vciv_seed.get("fields"):
                        t["fields"] = vciv_seed["fields"]
                        needs_update = True
                    if t.get("name_gu") != vciv_seed.get("name_gu"):
                        t["name_gu"] = vciv_seed["name_gu"]
                        needs_update = True
                    if t.get("name_en") != vciv_seed.get("name_en"):
                        t["name_en"] = vciv_seed["name_en"]
                        needs_update = True
                    if t.get("category") != vciv_seed.get("category"):
                        t["category"] = vciv_seed["category"]
                        needs_update = True
                    if needs_update and db is not None:
                        try:
                            asyncio.create_task(db.collection("templates").document(t.get("id", "vakilatnama_civil")).update({
                                "content_gu": t["content_gu"],
                                "content_en": t["content_en"],
                                "settings": t["settings"],
                                "fields": t["fields"],
                                "name_gu": t["name_gu"],
                                "name_en": t["name_en"],
                                "category": t["category"],
                            }))
                        except Exception:
                            pass
            if (t.get("id") == "fs_right_closure_application" or t.get("template_id") == "fs_right_closure_application"):
                fs_seed = _get_canonical_fs_right_closure_application_template()
                if fs_seed:
                    needs_update = False
                    if t.get("content_gu") != fs_seed["content_gu"]:
                        t["content_gu"] = fs_seed["content_gu"]
                        needs_update = True
                    if t.get("content_en") != fs_seed["content_en"]:
                        t["content_en"] = fs_seed["content_en"]
                        needs_update = True
                    if t.get("settings") != fs_seed["settings"]:
                        t["settings"] = fs_seed["settings"]
                        needs_update = True
                    if t.get("fields") != fs_seed.get("fields"):
                        t["fields"] = fs_seed["fields"]
                        needs_update = True
                    if t.get("name_gu") != fs_seed.get("name_gu"):
                        t["name_gu"] = fs_seed["name_gu"]
                        needs_update = True
                    if t.get("name_en") != fs_seed.get("name_en"):
                        t["name_en"] = fs_seed["name_en"]
                        needs_update = True
                    if t.get("category") != fs_seed.get("category"):
                        t["category"] = fs_seed["category"]
                        needs_update = True
                    if needs_update and db is not None:
                        try:
                            asyncio.create_task(db.collection("templates").document(t.get("id", "fs_right_closure_application")).update({
                                "content_gu": t["content_gu"],
                                "content_en": t["content_en"],
                                "settings": t["settings"],
                                "fields": t["fields"],
                                "name_gu": t["name_gu"],
                                "name_en": t["name_en"],
                            }))
                        except Exception:
                            pass
            if (t.get("id") == "fs_right_reopen_application" or t.get("template_id") == "fs_right_reopen_application"):
                fs_reopen_seed = _get_canonical_fs_right_reopen_application_template()
                if fs_reopen_seed:
                    needs_update = False
                    if t.get("content_gu") != fs_reopen_seed["content_gu"]:
                        t["content_gu"] = fs_reopen_seed["content_gu"]
                        needs_update = True
                    if t.get("content_en") != fs_reopen_seed["content_en"]:
                        t["content_en"] = fs_reopen_seed["content_en"]
                        needs_update = True
                    if t.get("settings") != fs_reopen_seed["settings"]:
                        t["settings"] = fs_reopen_seed["settings"]
                        needs_update = True
                    if t.get("fields") != fs_reopen_seed.get("fields"):
                        t["fields"] = fs_reopen_seed["fields"]
                        needs_update = True
                    if t.get("name_gu") != fs_reopen_seed.get("name_gu"):
                        t["name_gu"] = fs_reopen_seed["name_gu"]
                        needs_update = True
                    if t.get("name_en") != fs_reopen_seed.get("name_en"):
                        t["name_en"] = fs_reopen_seed["name_en"]
                        needs_update = True
                    if t.get("category") != fs_reopen_seed.get("category"):
                        t["category"] = fs_reopen_seed["category"]
                        needs_update = True
                    if needs_update and db is not None:
                        try:
                            asyncio.create_task(db.collection("templates").document(t.get("id", "fs_right_reopen_application")).update({
                                "content_gu": t["content_gu"],
                                "content_en": t["content_en"],
                                "settings": t["settings"],
                                "fields": t["fields"],
                                "name_gu": t["name_gu"],
                                "name_en": t["name_en"],
                                "category": t["category"],
                            }))
                        except Exception:
                            pass
            if (t.get("id") == "kam_board_par_levani_arji" or t.get("template_id") == "kam_board_par_levani_arji"):
                kam_board_seed = _get_canonical_kam_board_par_levani_arji_template()
                if kam_board_seed:
                    needs_update = False
                    if t.get("content_gu") != kam_board_seed["content_gu"]:
                        t["content_gu"] = kam_board_seed["content_gu"]
                        needs_update = True
                    if t.get("content_en") != kam_board_seed["content_en"]:
                        t["content_en"] = kam_board_seed["content_en"]
                        needs_update = True
                    if t.get("settings") != kam_board_seed["settings"]:
                        t["settings"] = kam_board_seed["settings"]
                        needs_update = True
                    if t.get("fields") != kam_board_seed.get("fields"):
                        t["fields"] = kam_board_seed["fields"]
                        needs_update = True
                    if t.get("name_gu") != kam_board_seed.get("name_gu"):
                        t["name_gu"] = kam_board_seed["name_gu"]
                        needs_update = True
                    if t.get("name_en") != kam_board_seed.get("name_en"):
                        t["name_en"] = kam_board_seed["name_en"]
                        needs_update = True
                    if t.get("category") != kam_board_seed.get("category"):
                        t["category"] = kam_board_seed["category"]
                        needs_update = True
                    if needs_update and db is not None:
                        try:
                            asyncio.create_task(db.collection("templates").document(t.get("id", "kam_board_par_levani_arji")).update({
                                "content_gu": t["content_gu"],
                                "content_en": t["content_en"],
                                "settings": t["settings"],
                                "fields": t["fields"],
                                "name_gu": t["name_gu"],
                                "name_en": t["name_en"],
                                "category": t["category"],
                            }))
                        except Exception:
                            pass
            if (t.get("id") == "warrant_rad_karvani_arji" or t.get("template_id") == "warrant_rad_karvani_arji"):
                warrant_rad_seed = _get_canonical_warrant_rad_karvani_arji_template()
                if warrant_rad_seed:
                    needs_update = False
                    if t.get("content_gu") != warrant_rad_seed["content_gu"]:
                        t["content_gu"] = warrant_rad_seed["content_gu"]
                        needs_update = True
                    if t.get("content_en") != warrant_rad_seed["content_en"]:
                        t["content_en"] = warrant_rad_seed["content_en"]
                        needs_update = True
                    if t.get("settings") != warrant_rad_seed["settings"]:
                        t["settings"] = warrant_rad_seed["settings"]
                        needs_update = True
                    if t.get("fields") != warrant_rad_seed.get("fields"):
                        t["fields"] = warrant_rad_seed["fields"]
                        needs_update = True
                    if t.get("name_gu") != warrant_rad_seed.get("name_gu"):
                        t["name_gu"] = warrant_rad_seed["name_gu"]
                        needs_update = True
                    if t.get("name_en") != warrant_rad_seed.get("name_en"):
                        t["name_en"] = warrant_rad_seed["name_en"]
                        needs_update = True
                    if t.get("category") != warrant_rad_seed.get("category"):
                        t["category"] = warrant_rad_seed["category"]
                        needs_update = True
                    if needs_update and db is not None:
                        try:
                            asyncio.create_task(db.collection("templates").document(t.get("id", "warrant_rad_karvani_arji")).update({
                                "content_gu": t["content_gu"],
                                "content_en": t["content_en"],
                                "settings": t["settings"],
                                "fields": t["fields"],
                                "name_gu": t["name_gu"],
                                "name_en": t["name_en"],
                                "category": t["category"],
                            }))
                        except Exception:
                            pass
            if (t.get("id") == "ulat_tapas_no_haq_bandh_karavani_arji" or t.get("template_id") == "ulat_tapas_no_haq_bandh_karavani_arji"):
                ulat_tapas_seed = _get_canonical_ulat_tapas_no_haq_bandh_karavani_arji_template()
                if ulat_tapas_seed:
                    needs_update = False
                    if t.get("content_gu") != ulat_tapas_seed["content_gu"]:
                        t["content_gu"] = ulat_tapas_seed["content_gu"]
                        needs_update = True
                    if t.get("content_en") != ulat_tapas_seed["content_en"]:
                        t["content_en"] = ulat_tapas_seed["content_en"]
                        needs_update = True
                    if t.get("settings") != ulat_tapas_seed["settings"]:
                        t["settings"] = ulat_tapas_seed["settings"]
                        needs_update = True
                    if t.get("fields") != ulat_tapas_seed.get("fields"):
                        t["fields"] = ulat_tapas_seed["fields"]
                        needs_update = True
                    if t.get("name_gu") != ulat_tapas_seed.get("name_gu"):
                        t["name_gu"] = ulat_tapas_seed["name_gu"]
                        needs_update = True
                    if t.get("name_en") != ulat_tapas_seed.get("name_en"):
                        t["name_en"] = ulat_tapas_seed["name_en"]
                        needs_update = True
                    if t.get("category") != ulat_tapas_seed.get("category"):
                        t["category"] = ulat_tapas_seed["category"]
                        needs_update = True
                    if needs_update and db is not None:
                        try:
                            asyncio.create_task(db.collection("templates").document(t.get("id", "ulat_tapas_no_haq_bandh_karavani_arji")).update({
                                "content_gu": t["content_gu"],
                                "content_en": t["content_en"],
                                "settings": t["settings"],
                                "fields": t["fields"],
                                "name_gu": t["name_gu"],
                                "name_en": t["name_en"],
                                "category": t["category"],
                            }))
                        except Exception:
                            pass
            if (t.get("id") == "ulat_tapas_no_haq_kholvani_arji" or t.get("template_id") == "ulat_tapas_no_haq_kholvani_arji"):
                ut_khol_seed = _get_canonical_ulat_tapas_no_haq_kholvani_arji_template()
                if ut_khol_seed:
                    needs_update = False
                    if t.get("content_gu") != ut_khol_seed["content_gu"]:
                        t["content_gu"] = ut_khol_seed["content_gu"]
                        needs_update = True
                    if t.get("content_en") != ut_khol_seed["content_en"]:
                        t["content_en"] = ut_khol_seed["content_en"]
                        needs_update = True
                    if t.get("settings") != ut_khol_seed["settings"]:
                        t["settings"] = ut_khol_seed["settings"]
                        needs_update = True
                    if t.get("fields") != ut_khol_seed.get("fields"):
                        t["fields"] = ut_khol_seed["fields"]
                        needs_update = True
                    if t.get("name_gu") != ut_khol_seed.get("name_gu"):
                        t["name_gu"] = ut_khol_seed["name_gu"]
                        needs_update = True
                    if t.get("name_en") != ut_khol_seed.get("name_en"):
                        t["name_en"] = ut_khol_seed["name_en"]
                        needs_update = True
                    if t.get("category") != ut_khol_seed.get("category"):
                        t["category"] = ut_khol_seed["category"]
                        needs_update = True
                    if needs_update and db is not None:
                        try:
                            asyncio.create_task(db.collection("templates").document(t.get("id", "ulat_tapas_no_haq_kholvani_arji")).update({
                                "content_gu": t["content_gu"],
                                "content_en": t["content_en"],
                                "settings": t["settings"],
                                "fields": t["fields"],
                                "name_gu": t["name_gu"],
                                "name_en": t["name_en"],
                                "category": t["category"],
                            }))
                        except Exception:
                            pass
            if (t.get("id") == "samadhan_purshish" or t.get("template_id") == "samadhan_purshish"):
                samadhan_seed = _get_canonical_samadhan_purshish_template()
                if samadhan_seed:
                    needs_update = False
                    if t.get("content_gu") != samadhan_seed["content_gu"]:
                        t["content_gu"] = samadhan_seed["content_gu"]
                        needs_update = True
                    if t.get("content_en") != samadhan_seed["content_en"]:
                        t["content_en"] = samadhan_seed["content_en"]
                        needs_update = True
                    if t.get("settings") != samadhan_seed["settings"]:
                        t["settings"] = samadhan_seed["settings"]
                        needs_update = True
                    if t.get("fields") != samadhan_seed.get("fields"):
                        t["fields"] = samadhan_seed["fields"]
                        needs_update = True
                    if t.get("name_gu") != samadhan_seed.get("name_gu"):
                        t["name_gu"] = samadhan_seed["name_gu"]
                        needs_update = True
                    if t.get("name_en") != samadhan_seed.get("name_en"):
                        t["name_en"] = samadhan_seed["name_en"]
                        needs_update = True
                    if t.get("category") != samadhan_seed.get("category"):
                        t["category"] = samadhan_seed["category"]
                        needs_update = True
                    if needs_update and db is not None:
                        try:
                            asyncio.create_task(db.collection("templates").document(t.get("id", "samadhan_purshish")).update({
                                "content_gu": t["content_gu"],
                                "content_en": t["content_en"],
                                "settings": t["settings"],
                                "fields": t["fields"],
                                "name_gu": t["name_gu"],
                                "name_en": t["name_en"],
                                "category": t["category"],
                            }))
                        except Exception:
                            pass
            if (t.get("id") == "warrant_no_hath_bido_apvani_arji" or t.get("template_id") == "warrant_no_hath_bido_apvani_arji"):
                wb_seed = _get_canonical_warrant_no_hath_bido_apvani_arji_template()
                if wb_seed:
                    needs_update = False
                    if t.get("content_gu") != wb_seed["content_gu"]:
                        t["content_gu"] = wb_seed["content_gu"]
                        needs_update = True
                    if t.get("content_en") != wb_seed["content_en"]:
                        t["content_en"] = wb_seed["content_en"]
                        needs_update = True
                    if t.get("settings") != wb_seed["settings"]:
                        t["settings"] = wb_seed["settings"]
                        needs_update = True
                    if t.get("fields") != wb_seed.get("fields"):
                        t["fields"] = wb_seed["fields"]
                        needs_update = True
                    if t.get("name_gu") != wb_seed.get("name_gu"):
                        t["name_gu"] = wb_seed["name_gu"]
                        needs_update = True
                    if t.get("name_en") != wb_seed.get("name_en"):
                        t["name_en"] = wb_seed["name_en"]
                        needs_update = True
                    if t.get("category") != wb_seed.get("category"):
                        t["category"] = wb_seed["category"]
                        needs_update = True
                    if needs_update and db is not None:
                        try:
                            asyncio.create_task(db.collection("templates").document(t.get("id", "warrant_no_hath_bido_apvani_arji")).update({
                                "content_gu": t["content_gu"],
                                "content_en": t["content_en"],
                                "settings": t["settings"],
                                "fields": t["fields"],
                                "name_gu": t["name_gu"],
                                "name_en": t["name_en"],
                                "category": t["category"],
                            }))
                        except Exception:
                            pass


        found_cc = any((t.get("id") == "certified_copy_application" or t.get("template_id") == "certified_copy_application") for t in db_templates)
        if not found_cc and "certified_copy_application" not in deleted_ids:
            cc_seed = _get_canonical_certified_copy_template()
            if cc_seed:
                db_templates.append(dict(cc_seed))
                if db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document("certified_copy_application").set({
                            **cc_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        }))
                    except Exception:
                        pass

        found_cp = any((t.get("id") == "closing_purshish" or t.get("template_id") == "closing_purshish") for t in db_templates)
        if not found_cp and "closing_purshish" not in deleted_ids:
            cp_seed = _get_canonical_closing_purshish_template()
            if cp_seed:
                db_templates.append(dict(cp_seed))
                if db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document("closing_purshish").set({
                            **cp_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        }))
                    except Exception:
                        pass

        found_car = any((t.get("id") == "closing_argument_right_application" or t.get("template_id") == "closing_argument_right_application") for t in db_templates)
        if not found_car and "closing_argument_right_application" not in deleted_ids:
            car_seed = _get_canonical_closing_argument_right_template()
            if car_seed:
                db_templates.append(dict(car_seed))
                if db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document("closing_argument_right_application").set({
                            **car_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        }))
                    except Exception:
                        pass

        found_rr = any((t.get("id") == "reopen_right_to_argue_application" or t.get("template_id") == "reopen_right_to_argue_application") for t in db_templates)
        if not found_rr and "reopen_right_to_argue_application" not in deleted_ids:
            rr_seed = _get_canonical_reopen_right_to_argue_template()
            if rr_seed:
                db_templates.append(dict(rr_seed))
                if db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document("reopen_right_to_argue_application").set({
                            **rr_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        }))
                    except Exception:
                        pass

        found_ex = any((t.get("id") == "exemption_arji" or t.get("template_id") == "exemption_arji") for t in db_templates)
        if not found_ex and "exemption_arji" not in deleted_ids:
            ex_seed = _get_canonical_exemption_arji_template()
            if ex_seed:
                db_templates.append(dict(ex_seed))
                if db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document("exemption_arji").set({
                            **ex_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        }))
                    except Exception:
                        pass

        found_dd = any((t.get("id") == "dd_karavani_arji" or t.get("template_id") == "dd_karavani_arji") for t in db_templates)
        if not found_dd and "dd_karavani_arji" not in deleted_ids:
            dd_seed = _get_canonical_dd_karavani_arji_template()
            if dd_seed:
                db_templates.append(dict(dd_seed))
                if db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document("dd_karavani_arji").set({
                            **dd_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        }))
                    except Exception:
                        pass

        found_mudat = any((t.get("id") == "mudat_arji" or t.get("template_id") == "mudat_arji") for t in db_templates)
        if not found_mudat and "mudat_arji" not in deleted_ids:
            mudat_seed = _get_canonical_mudat_arji_template()
            if mudat_seed:
                db_templates.append(dict(mudat_seed))
                if db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document("mudat_arji").set({
                            **mudat_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        }))
                    except Exception:
                        pass

        found_v_crim = any((t.get("id") == "vakilatnama_criminal" or t.get("template_id") == "vakilatnama_criminal") for t in db_templates)
        if not found_v_crim and "vakilatnama_criminal" not in deleted_ids:
            v_crim_seed = _get_canonical_vakilatnama_criminal_template()
            if v_crim_seed:
                db_templates.append(dict(v_crim_seed))
                if db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document("vakilatnama_criminal").set({
                            **v_crim_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        }))
                    except Exception:
                        pass

        found_v_civ = any((t.get("id") == "vakilatnama_civil" or t.get("template_id") == "vakilatnama_civil") for t in db_templates)
        if not found_v_civ and "vakilatnama_civil" not in deleted_ids:
            v_civ_seed = _get_canonical_vakilatnama_civil_template()
            if v_civ_seed:
                db_templates.append(dict(v_civ_seed))
                if db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document("vakilatnama_civil").set({
                            **v_civ_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        }))
                    except Exception:
                        pass

        found_fs = any((t.get("id") == "fs_right_closure_application" or t.get("template_id") == "fs_right_closure_application") for t in db_templates)
        if not found_fs and "fs_right_closure_application" not in deleted_ids:
            fs_seed = _get_canonical_fs_right_closure_application_template()
            if fs_seed:
                db_templates.append(dict(fs_seed))
                if db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document("fs_right_closure_application").set({
                            **fs_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        }))
                    except Exception:
                        pass

        found_fs_reopen = any((t.get("id") == "fs_right_reopen_application" or t.get("template_id") == "fs_right_reopen_application") for t in db_templates)
        if not found_fs_reopen and "fs_right_reopen_application" not in deleted_ids:
            fs_reopen_seed = _get_canonical_fs_right_reopen_application_template()
            if fs_reopen_seed:
                db_templates.append(dict(fs_reopen_seed))
                if db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document("fs_right_reopen_application").set({
                            **fs_reopen_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        }))
                    except Exception:
                        pass

        found_kam_board = any((t.get("id") == "kam_board_par_levani_arji" or t.get("template_id") == "kam_board_par_levani_arji") for t in db_templates)
        if not found_kam_board and "kam_board_par_levani_arji" not in deleted_ids:
            kam_board_seed = _get_canonical_kam_board_par_levani_arji_template()
            if kam_board_seed:
                db_templates.append(dict(kam_board_seed))
                if db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document("kam_board_par_levani_arji").set({
                            **kam_board_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        }))
                    except Exception:
                        pass

        found_warrant_rad = any((t.get("id") == "warrant_rad_karvani_arji" or t.get("template_id") == "warrant_rad_karvani_arji") for t in db_templates)
        if not found_warrant_rad and "warrant_rad_karvani_arji" not in deleted_ids:
            warrant_rad_seed = _get_canonical_warrant_rad_karvani_arji_template()
            if warrant_rad_seed:
                db_templates.append(dict(warrant_rad_seed))
                if db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document("warrant_rad_karvani_arji").set({
                            **warrant_rad_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        }))
                    except Exception:
                        pass

        found_ulat_tapas = any((t.get("id") == "ulat_tapas_no_haq_bandh_karavani_arji" or t.get("template_id") == "ulat_tapas_no_haq_bandh_karavani_arji") for t in db_templates)
        if not found_ulat_tapas and "ulat_tapas_no_haq_bandh_karavani_arji" not in deleted_ids:
            ulat_tapas_seed = _get_canonical_ulat_tapas_no_haq_bandh_karavani_arji_template()
            if ulat_tapas_seed:
                db_templates.append(dict(ulat_tapas_seed))
                if db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document("ulat_tapas_no_haq_bandh_karavani_arji").set({
                            **ulat_tapas_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        }))
                    except Exception:
                        pass

        found_ulat_tapas_khol = any((t.get("id") == "ulat_tapas_no_haq_kholvani_arji" or t.get("template_id") == "ulat_tapas_no_haq_kholvani_arji") for t in db_templates)
        if not found_ulat_tapas_khol and "ulat_tapas_no_haq_kholvani_arji" not in deleted_ids:
            ut_khol_seed = _get_canonical_ulat_tapas_no_haq_kholvani_arji_template()
            if ut_khol_seed:
                db_templates.append(dict(ut_khol_seed))
                if db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document("ulat_tapas_no_haq_kholvani_arji").set({
                            **ut_khol_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        }))
                    except Exception:
                        pass

        found_samadhan = any((t.get("id") == "samadhan_purshish" or t.get("template_id") == "samadhan_purshish") for t in db_templates)
        if not found_samadhan and "samadhan_purshish" not in deleted_ids:
            samadhan_seed = _get_canonical_samadhan_purshish_template()
            if samadhan_seed:
                db_templates.append(dict(samadhan_seed))
                if db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document("samadhan_purshish").set({
                            **samadhan_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        }))
                    except Exception:
                        pass

        found_wb = any((t.get("id") == "warrant_no_hath_bido_apvani_arji" or t.get("template_id") == "warrant_no_hath_bido_apvani_arji") for t in db_templates)
        if not found_wb and "warrant_no_hath_bido_apvani_arji" not in deleted_ids:
            wb_seed = _get_canonical_warrant_no_hath_bido_apvani_arji_template()
            if wb_seed:
                db_templates.append(dict(wb_seed))
                if db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document("warrant_no_hath_bido_apvani_arji").set({
                            **wb_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        }))
                    except Exception:
                        pass

        found_dp = any((t.get("id") == "dastaveji_purava_list" or t.get("template_id") == "dastaveji_purava_list") for t in db_templates)
        if not found_dp and "dastaveji_purava_list" not in deleted_ids:
            dp_seed = _get_canonical_dastaveji_purava_list_template()
            if dp_seed:
                db_templates.append(dict(dp_seed))
                if db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document("dastaveji_purava_list").set({
                            **dp_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        }))
                    except Exception:
                        pass

        found_wp = any((t.get("id") == "withdraw_purshis" or t.get("template_id") == "withdraw_purshis") for t in db_templates)
        if not found_wp and "withdraw_purshis" not in deleted_ids:
            wp_seed = _get_canonical_withdraw_purshis_template()
            if wp_seed:
                db_templates.append(dict(wp_seed))
                if db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document("withdraw_purshis").set({
                            **wp_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        }))
                    except Exception:
                        pass

        found_sn = any((t.get("id") == "sogandnamu_nakal_mate" or t.get("template_id") == "sogandnamu_nakal_mate") for t in db_templates)
        if not found_sn and "sogandnamu_nakal_mate" not in deleted_ids:
            sn_seed = _get_canonical_sogandnamu_nakal_mate_template()
            if sn_seed:
                db_templates.append(dict(sn_seed))
                if db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document("sogandnamu_nakal_mate").set({
                            **sn_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        }))
                    except Exception:
                        pass

        found_cuc = any((t.get("id") == "certified_uncertified_copy_application" or t.get("template_id") == "certified_uncertified_copy_application") for t in db_templates)
        if not found_cuc and "certified_uncertified_copy_application" not in deleted_ids:
            cuc_seed = _get_canonical_certified_uncertified_copy_template()
            if cuc_seed:
                db_templates.append(dict(cuc_seed))
                if db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document("certified_uncertified_copy_application").set({
                            **cuc_seed,
                            "status": "published",
                            "updated_at": now().isoformat(),
                            "created_at": now().isoformat(),
                        }))
                    except Exception:
                        pass
    
    canonical_seeds_all = _get_all_seed_templates()
    canonical_map = {t["id"]: t for t in canonical_seeds_all if t.get("id")}

    if not db_templates and db is None:
        db_templates = [
            {**t, "format_version": t.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}
            for t in canonical_seeds_all
            if t.get("id") not in deleted_ids and t.get("template_id") not in deleted_ids and t.get("base_key") not in deleted_ids and t.get("slug") not in deleted_ids
        ]

    # Exclude deleted templates and legacy _gu / _en variants
    filtered_db_templates = []
    seen_canonical = set()
    for t in db_templates:
        tid = t.get("id") or t.get("template_id")
        if not tid or tid in deleted_ids:
            continue
        # Skip legacy suffixed records from published list
        if tid.endswith(("_gu", "_en")) and resolve_canonical_template_id(tid) != tid:
            continue
        canon_id = resolve_canonical_template_id(tid)
        if canon_id in seen_canonical:
            continue
        seen_canonical.add(canon_id)
        if canon_id in canonical_map:
            merged = dict(canonical_map[canon_id])
            merged.update({k: v for k, v in t.items() if v is not None})
            if canon_id in ("warrant_rad_karvani_arji", "ulat_tapas_no_haq_bandh_karavani_arji", "ulat_tapas_no_haq_kholvani_arji", "samadhan_purshish", "warrant_no_hath_bido_apvani_arji", "dastaveji_purava_list", "withdraw_purshis", "sogandnamu_nakal_mate", "certified_uncertified_copy_application"):
                merged["fields"] = canonical_map[canon_id]["fields"]
                merged["settings"] = canonical_map[canon_id]["settings"]
                merged["content_gu"] = canonical_map[canon_id]["content_gu"]
                merged["content_en"] = canonical_map[canon_id]["content_en"]
                if canonical_map[canon_id].get("categories"):
                    merged["categories"] = canonical_map[canon_id]["categories"]
            filtered_db_templates.append(merged)
        else:
            filtered_db_templates.append(t)

    for cid, cseed in canonical_map.items():
        if cid in CANONICAL_TEMPLATE_IDS and cid not in seen_canonical and cid not in deleted_ids:
            filtered_db_templates.append(dict(cseed))
            seen_canonical.add(cid)

    setting_order = await _get_setting("template_display_order")
    if isinstance(setting_order, str):
        try:
            setting_order = json.loads(setting_order)
        except Exception:
            setting_order = None
    if not isinstance(setting_order, list) or not setting_order:
        setting_order = _SETTING_DEFAULTS.get("template_display_order", [])
    if isinstance(setting_order, list) and setting_order:
        order_map = {}
        for idx, k in enumerate(setting_order):
            if isinstance(k, str) and k.strip():
                clean_k = k.strip()
                if clean_k not in order_map:
                    order_map[clean_k] = idx
                canon = resolve_canonical_template_id(clean_k)
                if canon not in order_map:
                    order_map[canon] = idx
                if clean_k.endswith(("_gu", "_en")):
                    base = clean_k[:-3]
                    if base not in order_map:
                        order_map[base] = idx
        filtered_db_templates.sort(key=lambda t: (
            order_map.get(t.get("id"), order_map.get(resolve_canonical_template_id(t.get("id", "")), t.get("sort_order") if t.get("sort_order") is not None else 999999)),
            t.get("sort_order") if t.get("sort_order") is not None else 999999,
            t.get("category", ""),
            t.get("name_en", "")
        ))
    else:
        filtered_db_templates.sort(key=lambda t: (t.get("sort_order") if t.get("sort_order") is not None else 999999, t.get("category", ""), t.get("name_en", "")))
    res = [{**t, "format_version": t.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1} for t in filtered_db_templates]

    with _PUBLISHED_TEMPLATES_LOCK:
        _PUBLISHED_TEMPLATES_CACHE["data"] = res
        _PUBLISHED_TEMPLATES_CACHE["expires_at"] = now_ts + _PUBLISHED_TEMPLATES_TTL_SEC

    return list(res)


async def _get_template_by_id(template_id: str) -> Optional[dict]:
    """Get a single published template by ID with fast in-memory caching."""
    if _is_templates_disabled():
        return None
    deleted_ids = await _get_deleted_template_ids()
    canon_cand = resolve_canonical_template_id(template_id)
    base_cand = template_id[:-3] if template_id.endswith(("_gu", "_en")) else template_id
    if canon_cand in CANONICAL_TEMPLATE_IDS or canon_cand == "document_exhibit_application":
        cand_set = {canon_cand}
    else:
        cand_set = {template_id, canon_cand, base_cand, f"{base_cand}_gu", f"{base_cand}_en"}
    if cand_set.intersection(deleted_ids):
        return None

    lookup_candidates = list(dict.fromkeys([template_id, canon_cand, base_cand, f"{base_cand}_gu", f"{base_cand}_en"]))

    # Fast path: check in-memory cached published templates first (<0.1ms)
    try:
        all_tpls = await _get_published_templates()
        for cand in lookup_candidates:
            for tpl in all_tpls:
                if (tpl.get("id") == cand or tpl.get("template_id") == cand or tpl.get("slug") == cand) and tpl.get("id") not in deleted_ids and tpl.get("template_id") not in deleted_ids:
                    return {**tpl, "format_version": tpl.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}
    except Exception:
        pass

    t = None
    if db is not None:
        for cand in lookup_candidates:
            if not t:
                try:
                    _snap = await db.collection("templates").document(cand).get()
                    if _snap.exists and _snap.to_dict().get("status") in ("published", None):
                        cand_t = _snap.to_dict()
                        if cand_t.get("id") not in deleted_ids and cand_t.get("template_id") not in deleted_ids:
                            t = cand_t
                            break
                except Exception:
                    pass
    if t and t.get("id") not in deleted_ids and t.get("template_id") not in deleted_ids:
        if (t.get("id") == "document_exhibit_application" or template_id == "document_exhibit_application"):
            ex_seed = _get_canonical_exhibit_template()
            if ex_seed:
                needs_update = False
                if t.get("content_gu") != ex_seed["content_gu"]:
                    t["content_gu"] = ex_seed["content_gu"]
                    needs_update = True
                if t.get("content_en") != ex_seed["content_en"]:
                    t["content_en"] = ex_seed["content_en"]
                    needs_update = True
                if t.get("settings") != ex_seed["settings"]:
                    t["settings"] = ex_seed["settings"]
                    needs_update = True
                if t.get("fields") != ex_seed.get("fields"):
                    t["fields"] = ex_seed["fields"]
                    needs_update = True
                if t.get("aliases") != ex_seed.get("aliases"):
                    t["aliases"] = ex_seed["aliases"]
                    needs_update = True
                if needs_update and db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document(t.get("id", template_id)).update({
                            "content_gu": t["content_gu"],
                            "content_en": t["content_en"],
                            "settings": t["settings"],
                            "fields": t["fields"],
                            "aliases": t["aliases"],
                        }))
                    except Exception:
                        pass
        if (t.get("id") == "certified_copy_application" or template_id == "certified_copy_application"):
            cc_seed = _get_canonical_certified_copy_template()
            if cc_seed:
                needs_update = False
                if t.get("content_gu") != cc_seed["content_gu"]:
                    t["content_gu"] = cc_seed["content_gu"]
                    needs_update = True
                if t.get("content_en") != cc_seed["content_en"]:
                    t["content_en"] = cc_seed["content_en"]
                    needs_update = True
                if t.get("settings") != cc_seed["settings"]:
                    t["settings"] = cc_seed["settings"]
                    needs_update = True
                if t.get("fields") != cc_seed.get("fields"):
                    t["fields"] = cc_seed["fields"]
                    needs_update = True
                if needs_update and db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document(t.get("id", template_id)).update({
                            "content_gu": t["content_gu"],
                            "content_en": t["content_en"],
                            "settings": t["settings"],
                            "fields": t["fields"],
                        }))
                    except Exception:
                        pass
        if (t.get("id") == "closing_purshish" or template_id == "closing_purshish"):
            cp_seed = _get_canonical_closing_purshish_template()
            if cp_seed:
                needs_update = False
                if t.get("content_gu") != cp_seed["content_gu"]:
                    t["content_gu"] = cp_seed["content_gu"]
                    needs_update = True
                if t.get("content_en") != cp_seed["content_en"]:
                    t["content_en"] = cp_seed["content_en"]
                    needs_update = True
                if t.get("settings") != cp_seed["settings"]:
                    t["settings"] = cp_seed["settings"]
                    needs_update = True
                if t.get("fields") != cp_seed.get("fields"):
                    t["fields"] = cp_seed["fields"]
                    needs_update = True
                if needs_update and db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document(t.get("id", template_id)).update({
                            "content_gu": t["content_gu"],
                            "content_en": t["content_en"],
                            "settings": t["settings"],
                            "fields": t["fields"],
                        }))
                    except Exception:
                        pass
        if (t.get("id") == "closing_argument_right_application" or template_id == "closing_argument_right_application"):
            car_seed = _get_canonical_closing_argument_right_template()
            if car_seed:
                needs_update = False
                if t.get("content_gu") != car_seed["content_gu"]:
                    t["content_gu"] = car_seed["content_gu"]
                    needs_update = True
                if t.get("content_en") != car_seed["content_en"]:
                    t["content_en"] = car_seed["content_en"]
                    needs_update = True
                if t.get("settings") != car_seed["settings"]:
                    t["settings"] = car_seed["settings"]
                    needs_update = True
                if t.get("fields") != car_seed.get("fields"):
                    t["fields"] = car_seed["fields"]
                    needs_update = True
                if needs_update and db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document(t.get("id", template_id)).update({
                            "content_gu": t["content_gu"],
                            "content_en": t["content_en"],
                            "settings": t["settings"],
                            "fields": t["fields"],
                        }))
                    except Exception:
                        pass
        if (t.get("id") == "reopen_right_to_argue_application" or template_id == "reopen_right_to_argue_application"):
            rr_seed = _get_canonical_reopen_right_to_argue_template()
            if rr_seed:
                needs_update = False
                if t.get("content_gu") != rr_seed["content_gu"]:
                    t["content_gu"] = rr_seed["content_gu"]
                    needs_update = True
                if t.get("content_en") != rr_seed["content_en"]:
                    t["content_en"] = rr_seed["content_en"]
                    needs_update = True
                if t.get("settings") != rr_seed["settings"]:
                    t["settings"] = rr_seed["settings"]
                    needs_update = True
                if t.get("fields") != rr_seed.get("fields"):
                    t["fields"] = rr_seed["fields"]
                    needs_update = True
                if needs_update and db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document(t.get("id", template_id)).update({
                            "content_gu": t["content_gu"],
                            "content_en": t["content_en"],
                            "settings": t["settings"],
                            "fields": t["fields"],
                        }))
                    except Exception:
                        pass
        if (t.get("id") == "exemption_arji" or template_id in ("exemption_arji", "exemption_arji_gu", "exemption_arji_en") or base_cand == "exemption_arji"):
            ex_seed = _get_canonical_exemption_arji_template()
            if ex_seed:
                needs_update = False
                if t.get("content_gu") != ex_seed["content_gu"]:
                    t["content_gu"] = ex_seed["content_gu"]
                    needs_update = True
                if t.get("content_en") != ex_seed["content_en"]:
                    t["content_en"] = ex_seed["content_en"]
                    needs_update = True
                if t.get("settings") != ex_seed["settings"]:
                    t["settings"] = ex_seed["settings"]
                    needs_update = True
                if t.get("fields") != ex_seed.get("fields"):
                    t["fields"] = ex_seed["fields"]
                    needs_update = True
                if needs_update and db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document(t.get("id", template_id)).update({
                            "content_gu": t["content_gu"],
                            "content_en": t["content_en"],
                            "settings": t["settings"],
                            "fields": t["fields"],
                        }))
                    except Exception:
                        pass
        if (t.get("id") == "dd_karavani_arji" or template_id in ("dd_karavani_arji", "dd_karavani_arji_gu", "dd_karavani_arji_en") or base_cand == "dd_karavani_arji"):
            dd_seed = _get_canonical_dd_karavani_arji_template()
            if dd_seed:
                needs_update = False
                if t.get("content_gu") != dd_seed["content_gu"]:
                    t["content_gu"] = dd_seed["content_gu"]
                    needs_update = True
                if t.get("content_en") != dd_seed["content_en"]:
                    t["content_en"] = dd_seed["content_en"]
                    needs_update = True
                if t.get("settings") != dd_seed["settings"]:
                    t["settings"] = dd_seed["settings"]
                    needs_update = True
                if t.get("fields") != dd_seed.get("fields"):
                    t["fields"] = dd_seed["fields"]
                    needs_update = True
                if needs_update and db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document(t.get("id", template_id)).update({
                            "content_gu": t["content_gu"],
                            "content_en": t["content_en"],
                            "settings": t["settings"],
                            "fields": t["fields"],
                        }))
                    except Exception:
                        pass
        if (t.get("id") == "mudat_arji" or template_id in ("mudat_arji", "mudat_arji_gu", "mudat_arji_en") or base_cand == "mudat_arji"):
            mudat_seed = _get_canonical_mudat_arji_template()
            if mudat_seed:
                needs_update = False
                if t.get("content_gu") != mudat_seed["content_gu"]:
                    t["content_gu"] = mudat_seed["content_gu"]
                    needs_update = True
                if t.get("content_en") != mudat_seed["content_en"]:
                    t["content_en"] = mudat_seed["content_en"]
                    needs_update = True
                if t.get("settings") != mudat_seed["settings"]:
                    t["settings"] = mudat_seed["settings"]
                    needs_update = True
                if t.get("fields") != mudat_seed.get("fields"):
                    t["fields"] = mudat_seed["fields"]
                    needs_update = True
                if needs_update and db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document(t.get("id", template_id)).update({
                            "content_gu": t["content_gu"],
                            "content_en": t["content_en"],
                            "settings": t["settings"],
                            "fields": t["fields"],
                        }))
                    except Exception:
                        pass
        if (t.get("id") == "vakilatnama_criminal" or template_id in ("vakilatnama_criminal", "vakilatnama_criminal_gu", "vakilatnama_criminal_en") or base_cand == "vakilatnama_criminal"):
            vcrim_seed = _get_canonical_vakilatnama_criminal_template()
            if vcrim_seed:
                needs_update = False
                if t.get("content_gu") != vcrim_seed["content_gu"]:
                    t["content_gu"] = vcrim_seed["content_gu"]
                    needs_update = True
                if t.get("content_en") != vcrim_seed["content_en"]:
                    t["content_en"] = vcrim_seed["content_en"]
                    needs_update = True
                if t.get("settings") != vcrim_seed["settings"]:
                    t["settings"] = vcrim_seed["settings"]
                    needs_update = True
                if t.get("fields") != vcrim_seed.get("fields"):
                    t["fields"] = vcrim_seed["fields"]
                    needs_update = True
                if t.get("name_gu") != vcrim_seed.get("name_gu"):
                    t["name_gu"] = vcrim_seed["name_gu"]
                    needs_update = True
                if t.get("name_en") != vcrim_seed.get("name_en"):
                    t["name_en"] = vcrim_seed["name_en"]
                    needs_update = True
                if t.get("category") != vcrim_seed.get("category"):
                    t["category"] = vcrim_seed["category"]
                    needs_update = True
                if needs_update and db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document(t.get("id", template_id)).update({
                            "content_gu": t["content_gu"],
                            "content_en": t["content_en"],
                            "settings": t["settings"],
                            "fields": t["fields"],
                            "name_gu": t["name_gu"],
                            "name_en": t["name_en"],
                            "category": t["category"],
                        }))
                    except Exception:
                        pass
        if (t.get("id") == "vakilatnama_civil" or template_id in ("vakilatnama_civil", "vakilatnama_civil_gu", "vakilatnama_civil_en") or base_cand == "vakilatnama_civil"):
            vciv_seed = _get_canonical_vakilatnama_civil_template()
            if vciv_seed:
                needs_update = False
                if t.get("content_gu") != vciv_seed["content_gu"]:
                    t["content_gu"] = vciv_seed["content_gu"]
                    needs_update = True
                if t.get("content_en") != vciv_seed["content_en"]:
                    t["content_en"] = vciv_seed["content_en"]
                    needs_update = True
                if t.get("settings") != vciv_seed["settings"]:
                    t["settings"] = vciv_seed["settings"]
                    needs_update = True
                if t.get("fields") != vciv_seed.get("fields"):
                    t["fields"] = vciv_seed["fields"]
                    needs_update = True
                if t.get("name_gu") != vciv_seed.get("name_gu"):
                    t["name_gu"] = vciv_seed["name_gu"]
                    needs_update = True
                if t.get("name_en") != vciv_seed.get("name_en"):
                    t["name_en"] = vciv_seed["name_en"]
                    needs_update = True
                if t.get("category") != vciv_seed.get("category"):
                    t["category"] = vciv_seed["category"]
                    needs_update = True
                if needs_update and db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document(t.get("id", template_id)).update({
                            "content_gu": t["content_gu"],
                            "content_en": t["content_en"],
                            "settings": t["settings"],
                            "fields": t["fields"],
                            "name_gu": t["name_gu"],
                            "name_en": t["name_en"],
                            "category": t["category"],
                        }))
                    except Exception:
                        pass
        if (t.get("id") == "fs_right_closure_application" or template_id in ("fs_right_closure_application", "fs_right_closure_application_gu", "fs_right_closure_application_en") or base_cand == "fs_right_closure_application"):
            fs_seed = _get_canonical_fs_right_closure_application_template()
            if fs_seed:
                needs_update = False
                if t.get("content_gu") != fs_seed["content_gu"]:
                    t["content_gu"] = fs_seed["content_gu"]
                    needs_update = True
                if t.get("content_en") != fs_seed["content_en"]:
                    t["content_en"] = fs_seed["content_en"]
                    needs_update = True
                if t.get("settings") != fs_seed["settings"]:
                    t["settings"] = fs_seed["settings"]
                    needs_update = True
                if t.get("fields") != fs_seed.get("fields"):
                    t["fields"] = fs_seed["fields"]
                    needs_update = True
                if t.get("name_gu") != fs_seed.get("name_gu"):
                    t["name_gu"] = fs_seed["name_gu"]
                    needs_update = True
                if t.get("name_en") != fs_seed.get("name_en"):
                    t["name_en"] = fs_seed["name_en"]
                    needs_update = True
                if t.get("category") != fs_seed.get("category"):
                    t["category"] = fs_seed["category"]
                    needs_update = True
                if needs_update and db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document(t.get("id", template_id)).update({
                            "content_gu": t["content_gu"],
                            "content_en": t["content_en"],
                            "settings": t["settings"],
                            "fields": t["fields"],
                            "name_gu": t["name_gu"],
                            "name_en": t["name_en"],
                            "category": t["category"],
                        }))
                    except Exception:
                        pass
        if (t.get("id") == "fs_right_reopen_application" or template_id in ("fs_right_reopen_application", "fs_right_reopen_application_gu", "fs_right_reopen_application_en") or base_cand == "fs_right_reopen_application"):
            fs_reopen_seed = _get_canonical_fs_right_reopen_application_template()
            if fs_reopen_seed:
                needs_update = False
                if t.get("content_gu") != fs_reopen_seed["content_gu"]:
                    t["content_gu"] = fs_reopen_seed["content_gu"]
                    needs_update = True
                if t.get("content_en") != fs_reopen_seed["content_en"]:
                    t["content_en"] = fs_reopen_seed["content_en"]
                    needs_update = True
                if t.get("settings") != fs_reopen_seed["settings"]:
                    t["settings"] = fs_reopen_seed["settings"]
                    needs_update = True
                if t.get("fields") != fs_reopen_seed.get("fields"):
                    t["fields"] = fs_reopen_seed["fields"]
                    needs_update = True
                if t.get("name_gu") != fs_reopen_seed.get("name_gu"):
                    t["name_gu"] = fs_reopen_seed["name_gu"]
                    needs_update = True
                if t.get("name_en") != fs_reopen_seed.get("name_en"):
                    t["name_en"] = fs_reopen_seed["name_en"]
                    needs_update = True
                if t.get("category") != fs_reopen_seed.get("category"):
                    t["category"] = fs_reopen_seed["category"]
                    needs_update = True
                if needs_update and db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document(t.get("id", template_id)).update({
                            "content_gu": t["content_gu"],
                            "content_en": t["content_en"],
                            "settings": t["settings"],
                            "fields": t["fields"],
                            "name_gu": t["name_gu"],
                            "name_en": t["name_en"],
                            "category": t["category"],
                        }))
                    except Exception:
                        pass
        if (t.get("id") == "kam_board_par_levani_arji" or template_id in ("kam_board_par_levani_arji", "kam_board_par_levani_arji_gu", "kam_board_par_levani_arji_en") or base_cand == "kam_board_par_levani_arji"):
            kam_board_seed = _get_canonical_kam_board_par_levani_arji_template()
            if kam_board_seed:
                needs_update = False
                if t.get("content_gu") != kam_board_seed["content_gu"]:
                    t["content_gu"] = kam_board_seed["content_gu"]
                    needs_update = True
                if t.get("content_en") != kam_board_seed["content_en"]:
                    t["content_en"] = kam_board_seed["content_en"]
                    needs_update = True
                if t.get("settings") != kam_board_seed["settings"]:
                    t["settings"] = kam_board_seed["settings"]
                    needs_update = True
                if t.get("fields") != kam_board_seed.get("fields"):
                    t["fields"] = kam_board_seed["fields"]
                    needs_update = True
                if t.get("name_gu") != kam_board_seed.get("name_gu"):
                    t["name_gu"] = kam_board_seed["name_gu"]
                    needs_update = True
                if t.get("name_en") != kam_board_seed.get("name_en"):
                    t["name_en"] = kam_board_seed["name_en"]
                    needs_update = True
                if t.get("category") != kam_board_seed.get("category"):
                    t["category"] = kam_board_seed["category"]
                    needs_update = True
                if needs_update and db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document(t.get("id", template_id)).update({
                            "content_gu": t["content_gu"],
                            "content_en": t["content_en"],
                            "settings": t["settings"],
                            "fields": t["fields"],
                            "name_gu": t["name_gu"],
                            "name_en": t["name_en"],
                            "category": t["category"],
                        }))
                    except Exception:
                        pass
        if (t.get("id") == "warrant_rad_karvani_arji" or template_id in ("warrant_rad_karvani_arji", "warrant_rad_karvani_arji_gu", "warrant_rad_karvani_arji_en") or base_cand == "warrant_rad_karvani_arji"):
            warrant_rad_seed = _get_canonical_warrant_rad_karvani_arji_template()
            if warrant_rad_seed:
                needs_update = False
                if t.get("content_gu") != warrant_rad_seed["content_gu"]:
                    t["content_gu"] = warrant_rad_seed["content_gu"]
                    needs_update = True
                if t.get("content_en") != warrant_rad_seed["content_en"]:
                    t["content_en"] = warrant_rad_seed["content_en"]
                    needs_update = True
                if t.get("settings") != warrant_rad_seed["settings"]:
                    t["settings"] = warrant_rad_seed["settings"]
                    needs_update = True
                if t.get("fields") != warrant_rad_seed.get("fields"):
                    t["fields"] = warrant_rad_seed["fields"]
                    needs_update = True
                if t.get("name_gu") != warrant_rad_seed.get("name_gu"):
                    t["name_gu"] = warrant_rad_seed["name_gu"]
                    needs_update = True
                if t.get("name_en") != warrant_rad_seed.get("name_en"):
                    t["name_en"] = warrant_rad_seed["name_en"]
                    needs_update = True
                if t.get("category") != warrant_rad_seed.get("category"):
                    t["category"] = warrant_rad_seed["category"]
                    needs_update = True
                if needs_update and db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document(t.get("id", template_id)).update({
                            "content_gu": t["content_gu"],
                            "content_en": t["content_en"],
                            "settings": t["settings"],
                            "fields": t["fields"],
                            "name_gu": t["name_gu"],
                            "name_en": t["name_en"],
                            "category": t["category"],
                        }))
                    except Exception:
                        pass
        if (t.get("id") == "ulat_tapas_no_haq_bandh_karavani_arji" or template_id in ("ulat_tapas_no_haq_bandh_karavani_arji", "ulat_tapas_no_haq_bandh_karavani_arji_gu", "ulat_tapas_no_haq_bandh_karavani_arji_en", "ulta_tapas_no_haq_bandh_karavani_arji", "ulta_tapas_no_haq_bandh_karavani_arji_gu", "ulta_tapas_no_haq_bandh_karavani_arji_en") or base_cand in ("ulat_tapas_no_haq_bandh_karavani_arji", "ulta_tapas_no_haq_bandh_karavani_arji")):
            ulat_tapas_seed = _get_canonical_ulat_tapas_no_haq_bandh_karavani_arji_template()
            if ulat_tapas_seed:
                needs_update = False
                if t.get("content_gu") != ulat_tapas_seed["content_gu"]:
                    t["content_gu"] = ulat_tapas_seed["content_gu"]
                    needs_update = True
                if t.get("content_en") != ulat_tapas_seed["content_en"]:
                    t["content_en"] = ulat_tapas_seed["content_en"]
                    needs_update = True
                if t.get("settings") != ulat_tapas_seed["settings"]:
                    t["settings"] = ulat_tapas_seed["settings"]
                    needs_update = True
                if t.get("fields") != ulat_tapas_seed.get("fields"):
                    t["fields"] = ulat_tapas_seed["fields"]
                    needs_update = True
                if t.get("name_gu") != ulat_tapas_seed.get("name_gu"):
                    t["name_gu"] = ulat_tapas_seed["name_gu"]
                    needs_update = True
                if t.get("name_en") != ulat_tapas_seed.get("name_en"):
                    t["name_en"] = ulat_tapas_seed["name_en"]
                    needs_update = True
                if t.get("category") != ulat_tapas_seed.get("category"):
                    t["category"] = ulat_tapas_seed["category"]
                    needs_update = True
                if needs_update and db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document(t.get("id", template_id)).update({
                            "content_gu": t["content_gu"],
                            "content_en": t["content_en"],
                            "settings": t["settings"],
                            "fields": t["fields"],
                            "name_gu": t["name_gu"],
                            "name_en": t["name_en"],
                            "category": t["category"],
                        }))
                    except Exception:
                        pass
        if (t.get("id") == "ulat_tapas_no_haq_kholvani_arji" or template_id in ("ulat_tapas_no_haq_kholvani_arji", "ulat_tapas_no_haq_kholvani_arji_gu", "ulat_tapas_no_haq_kholvani_arji_en", "ulta_tapas_no_haq_kholvani_arji", "ulta_tapas_no_haq_kholvani_arji_gu", "ulta_tapas_no_haq_kholvani_arji_en", "ulat_tapas_khol", "ulat_tapas_kholvani_arji") or base_cand in ("ulat_tapas_no_haq_kholvani_arji", "ulta_tapas_no_haq_kholvani_arji", "ulat_tapas_khol")):
            ut_khol_seed = _get_canonical_ulat_tapas_no_haq_kholvani_arji_template()
            if ut_khol_seed:
                needs_update = False
                if t.get("content_gu") != ut_khol_seed["content_gu"]:
                    t["content_gu"] = ut_khol_seed["content_gu"]
                    needs_update = True
                if t.get("content_en") != ut_khol_seed["content_en"]:
                    t["content_en"] = ut_khol_seed["content_en"]
                    needs_update = True
                if t.get("settings") != ut_khol_seed["settings"]:
                    t["settings"] = ut_khol_seed["settings"]
                    needs_update = True
                if t.get("fields") != ut_khol_seed.get("fields"):
                    t["fields"] = ut_khol_seed["fields"]
                    needs_update = True
                if t.get("name_gu") != ut_khol_seed.get("name_gu"):
                    t["name_gu"] = ut_khol_seed["name_gu"]
                    needs_update = True
                if t.get("name_en") != ut_khol_seed.get("name_en"):
                    t["name_en"] = ut_khol_seed["name_en"]
                    needs_update = True
                if t.get("category") != ut_khol_seed.get("category"):
                    t["category"] = ut_khol_seed["category"]
                    needs_update = True
                if needs_update and db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document(t.get("id", template_id)).update({
                            "content_gu": t["content_gu"],
                            "content_en": t["content_en"],
                            "settings": t["settings"],
                            "fields": t["fields"],
                            "name_gu": t["name_gu"],
                            "name_en": t["name_en"],
                            "category": t["category"],
                        }))
                    except Exception:
                        pass
        if (t.get("id") == "samadhan_purshish" or template_id in ("samadhan_purshish", "samadhan_purshish_gu", "samadhan_purshish_en", "samadhan") or base_cand == "samadhan_purshish"):
            samadhan_seed = _get_canonical_samadhan_purshish_template()
            if samadhan_seed:
                needs_update = False
                if t.get("content_gu") != samadhan_seed["content_gu"]:
                    t["content_gu"] = samadhan_seed["content_gu"]
                    needs_update = True
                if t.get("content_en") != samadhan_seed["content_en"]:
                    t["content_en"] = samadhan_seed["content_en"]
                    needs_update = True
                if t.get("settings") != samadhan_seed["settings"]:
                    t["settings"] = samadhan_seed["settings"]
                    needs_update = True
                if t.get("fields") != samadhan_seed.get("fields"):
                    t["fields"] = samadhan_seed["fields"]
                    needs_update = True
                if t.get("name_gu") != samadhan_seed.get("name_gu"):
                    t["name_gu"] = samadhan_seed["name_gu"]
                    needs_update = True
                if t.get("name_en") != samadhan_seed.get("name_en"):
                    t["name_en"] = samadhan_seed["name_en"]
                    needs_update = True
                if t.get("category") != samadhan_seed.get("category"):
                    t["category"] = samadhan_seed["category"]
                    needs_update = True
                if needs_update and db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document(t.get("id", template_id)).update({
                            "content_gu": t["content_gu"],
                            "content_en": t["content_en"],
                            "settings": t["settings"],
                            "fields": t["fields"],
                            "name_gu": t["name_gu"],
                            "name_en": t["name_en"],
                            "category": t["category"],
                        }))
                    except Exception:
                        pass
        if (t.get("id") == "warrant_no_hath_bido_apvani_arji" or template_id in ("warrant_no_hath_bido_apvani_arji", "warrant_no_hath_bido_apvani_arji_gu", "warrant_no_hath_bido_apvani_arji_en", "warrant_hathbido", "hathbido", "direct_service") or base_cand == "warrant_no_hath_bido_apvani_arji"):
            wb_seed = _get_canonical_warrant_no_hath_bido_apvani_arji_template()
            if wb_seed:
                needs_update = False
                if t.get("content_gu") != wb_seed["content_gu"]:
                    t["content_gu"] = wb_seed["content_gu"]
                    needs_update = True
                if t.get("content_en") != wb_seed["content_en"]:
                    t["content_en"] = wb_seed["content_en"]
                    needs_update = True
                if t.get("settings") != wb_seed["settings"]:
                    t["settings"] = wb_seed["settings"]
                    needs_update = True
                if t.get("fields") != wb_seed.get("fields"):
                    t["fields"] = wb_seed["fields"]
                    needs_update = True
                if t.get("name_gu") != wb_seed.get("name_gu"):
                    t["name_gu"] = wb_seed["name_gu"]
                    needs_update = True
                if t.get("name_en") != wb_seed.get("name_en"):
                    t["name_en"] = wb_seed["name_en"]
                    needs_update = True
                if t.get("category") != wb_seed.get("category"):
                    t["category"] = wb_seed["category"]
                    needs_update = True
                if needs_update and db is not None:
                    try:
                        asyncio.create_task(db.collection("templates").document(t.get("id", template_id)).update({
                            "content_gu": t["content_gu"],
                            "content_en": t["content_en"],
                            "settings": t["settings"],
                            "fields": t["fields"],
                            "name_gu": t["name_gu"],
                            "name_en": t["name_en"],
                            "category": t["category"],
                        }))
                    except Exception:
                        pass
        return {**t, "format_version": t.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}

    if not t and (base_cand in ("samadhan_purshish", "samadhan") or template_id in ("samadhan_purshish", "samadhan_purshish_gu", "samadhan_purshish_en", "samadhan", "compromise_purshish", "settlement_purshish", "settlement_memo")):
        samadhan_seed = _get_canonical_samadhan_purshish_template()
        if samadhan_seed and "samadhan_purshish" not in deleted_ids:
            return {**samadhan_seed, "format_version": samadhan_seed.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}

    if not t and (base_cand in ("warrant_no_hath_bido_apvani_arji", "warrant_hathbido", "hathbido", "direct_service") or template_id in ("warrant_no_hath_bido_apvani_arji", "warrant_no_hath_bido_apvani_arji_gu", "warrant_no_hath_bido_apvani_arji_en", "warrant_hathbido", "hathbido", "direct_service")):
        wb_seed = _get_canonical_warrant_no_hath_bido_apvani_arji_template()
        if wb_seed and "warrant_no_hath_bido_apvani_arji" not in deleted_ids:
            return {**wb_seed, "format_version": wb_seed.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}

    if not t and (base_cand in ("dastaveji_purava_list", "purava_list", "list_of_documentary_evidence", "documentary_evidence_list", "evidence_list") or resolve_canonical_template_id(template_id) == "dastaveji_purava_list"):
        dp_seed = _get_canonical_dastaveji_purava_list_template()
        if dp_seed and "dastaveji_purava_list" not in deleted_ids:
            return {**dp_seed, "format_version": dp_seed.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}

    if not t and (base_cand in ("withdraw_purshis", "withdrawal_purshis", "widraw_purshish", "withdraw", "withdrawal") or resolve_canonical_template_id(template_id) == "withdraw_purshis"):
        wp_seed = _get_canonical_withdraw_purshis_template()
        if wp_seed and "withdraw_purshis" not in deleted_ids:
            return {**wp_seed, "format_version": wp_seed.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}

    if not t and (base_cand in ("sogandnamu_nakal_mate", "affidavit_copy_application", "affidavit_for_copy", "affidavit_certified_uncertified_copy") or resolve_canonical_template_id(template_id) == "sogandnamu_nakal_mate"):
        sn_seed = _get_canonical_sogandnamu_nakal_mate_template()
        if sn_seed and "sogandnamu_nakal_mate" not in deleted_ids:
            return {**sn_seed, "format_version": sn_seed.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}

    if not t and (base_cand == "certified_uncertified_copy_application" or resolve_canonical_template_id(template_id) == "certified_uncertified_copy_application"):
        cuc_seed = _get_canonical_certified_uncertified_copy_template()
        if cuc_seed and "certified_uncertified_copy_application" not in deleted_ids:
            return {**cuc_seed, "format_version": cuc_seed.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}

    if not t and (base_cand == "certified_copy_application" or template_id in ("certified_copy_application", "certified_copy_application_gu", "certified_copy_application_en")):
        cc_seed = _get_canonical_certified_copy_template()
        if cc_seed and "certified_copy_application" not in deleted_ids:
            return {**cc_seed, "format_version": cc_seed.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}

    if not t and (base_cand == "closing_purshish" or template_id in ("closing_purshish", "closing_purshish_gu", "closing_purshish_en")):
        cp_seed = _get_canonical_closing_purshish_template()
        if cp_seed and "closing_purshish" not in deleted_ids:
            return {**cp_seed, "format_version": cp_seed.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}

    if not t and (base_cand == "closing_argument_right_application" or template_id in ("closing_argument_right_application", "closing_argument_right_application_gu", "closing_argument_right_application_en")):
        car_seed = _get_canonical_closing_argument_right_template()
        if car_seed and "closing_argument_right_application" not in deleted_ids:
            return {**car_seed, "format_version": car_seed.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}

    if not t and (base_cand == "reopen_right_to_argue_application" or template_id in ("reopen_right_to_argue_application", "reopen_right_to_argue_application_gu", "reopen_right_to_argue_application_en")):
        rr_seed = _get_canonical_reopen_right_to_argue_template()
        if rr_seed and "reopen_right_to_argue_application" not in deleted_ids:
            return {**rr_seed, "format_version": rr_seed.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}

    if not t and (base_cand == "exemption_arji" or template_id in ("exemption_arji", "exemption_arji_gu", "exemption_arji_en", "exemption_application", "exemption_appearance")):
        ex_seed = _get_canonical_exemption_arji_template()
        if ex_seed and "exemption_arji" not in deleted_ids:
            return {**ex_seed, "format_version": ex_seed.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}

    if not t and (base_cand == "dd_karavani_arji" or template_id in ("dd_karavani_arji", "dd_karavani_arji_gu", "dd_karavani_arji_en")):
        dd_seed = _get_canonical_dd_karavani_arji_template()
        if dd_seed and "dd_karavani_arji" not in deleted_ids:
            return {**dd_seed, "format_version": dd_seed.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}

    if not t and (base_cand == "mudat_arji" or template_id in ("mudat_arji", "mudat_arji_gu", "mudat_arji_en")):
        mudat_seed = _get_canonical_mudat_arji_template()
        if mudat_seed and "mudat_arji" not in deleted_ids:
            return {**mudat_seed, "format_version": mudat_seed.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}

    if not t and (base_cand == "vakilatnama_criminal" or template_id in ("vakilatnama_criminal", "vakilatnama_criminal_gu", "vakilatnama_criminal_en")):
        v_crim_seed = _get_canonical_vakilatnama_criminal_template()
        if v_crim_seed and "vakilatnama_criminal" not in deleted_ids:
            return {**v_crim_seed, "format_version": v_crim_seed.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}

    if not t and (base_cand == "vakilatnama_civil" or template_id in ("vakilatnama_civil", "vakilatnama_civil_gu", "vakilatnama_civil_en")):
        v_civ_seed = _get_canonical_vakilatnama_civil_template()
        if v_civ_seed and "vakilatnama_civil" not in deleted_ids:
            return {**v_civ_seed, "format_version": v_civ_seed.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}

    if not t and (base_cand == "fs_right_closure_application" or template_id in ("fs_right_closure_application", "fs_right_closure_application_gu", "fs_right_closure_application_en")):
        fs_seed = _get_canonical_fs_right_closure_application_template()
        if fs_seed and "fs_right_closure_application" not in deleted_ids:
            return {**fs_seed, "format_version": fs_seed.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}

    if not t and (base_cand == "fs_right_reopen_application" or template_id in ("fs_right_reopen_application", "fs_right_reopen_application_gu", "fs_right_reopen_application_en")):
        fs_reopen_seed = _get_canonical_fs_right_reopen_application_template()
        if fs_reopen_seed and "fs_right_reopen_application" not in deleted_ids:
            return {**fs_reopen_seed, "format_version": fs_reopen_seed.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}

    if not t and (base_cand == "kam_board_par_levani_arji" or template_id in ("kam_board_par_levani_arji", "kam_board_par_levani_arji_gu", "kam_board_par_levani_arji_en")):
        kam_board_seed = _get_canonical_kam_board_par_levani_arji_template()
        if kam_board_seed and "kam_board_par_levani_arji" not in deleted_ids:
            return {**kam_board_seed, "format_version": kam_board_seed.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}

    if not t and (base_cand == "warrant_rad_karvani_arji" or template_id in ("warrant_rad_karvani_arji", "warrant_rad_karvani_arji_gu", "warrant_rad_karvani_arji_en")):
        warrant_rad_seed = _get_canonical_warrant_rad_karvani_arji_template()
        if warrant_rad_seed and "warrant_rad_karvani_arji" not in deleted_ids:
            return {**warrant_rad_seed, "format_version": warrant_rad_seed.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}

    if not t and (base_cand in ("ulat_tapas_no_haq_bandh_karavani_arji", "ulta_tapas_no_haq_bandh_karavani_arji") or template_id in ("ulat_tapas_no_haq_bandh_karavani_arji", "ulat_tapas_no_haq_bandh_karavani_arji_gu", "ulat_tapas_no_haq_bandh_karavani_arji_en", "ulta_tapas_no_haq_bandh_karavani_arji", "ulta_tapas_no_haq_bandh_karavani_arji_gu", "ulta_tapas_no_haq_bandh_karavani_arji_en")):
        ulat_tapas_seed = _get_canonical_ulat_tapas_no_haq_bandh_karavani_arji_template()
        if ulat_tapas_seed and "ulat_tapas_no_haq_bandh_karavani_arji" not in deleted_ids:
            return {**ulat_tapas_seed, "format_version": ulat_tapas_seed.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}

    if not t and (base_cand in ("ulat_tapas_no_haq_kholvani_arji", "ulta_tapas_no_haq_kholvani_arji", "ulat_tapas_khol") or template_id in ("ulat_tapas_no_haq_kholvani_arji", "ulat_tapas_no_haq_kholvani_arji_gu", "ulat_tapas_no_haq_kholvani_arji_en", "ulta_tapas_no_haq_kholvani_arji", "ulta_tapas_no_haq_kholvani_arji_gu", "ulta_tapas_no_haq_kholvani_arji_en", "ulat_tapas_khol", "ulat_tapas_kholvani_arji")):
        ut_khol_seed = _get_canonical_ulat_tapas_no_haq_kholvani_arji_template()
        if ut_khol_seed and "ulat_tapas_no_haq_kholvani_arji" not in deleted_ids:
            return {**ut_khol_seed, "format_version": ut_khol_seed.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}


    if not t:
        for cand in lookup_candidates:
            for item in TEMPLATES_V2:
                if cand in (item.get("id"), item.get("template_id"), item.get("base_key"), item.get("slug")):
                    if item.get("id") not in deleted_ids:
                        return {**item, "format_version": item.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1}

    return None


async def resolve_template_for_draft(template_id: Union[str, dict], template_version: Optional[int] = None) -> Optional[dict]:
    """Resolve the exact template version used by a draft.
    Supports either passing (template_id, template_version) or passing the draft dict directly.
    1. Search db.template_revisions by (template_id, template_version).
    2. Fallback to db.templates by template_id (backward compatibility for unversioned drafts or missing revisions)."""
    if isinstance(template_id, dict):
        draft = template_id
        t_id = draft.get("template_id", "")
        t_ver = draft.get("template_version")
    else:
        t_id = template_id
        t_ver = template_version

    canon_id = resolve_canonical_template_id(t_id)

    if db is None:
        if t_ver is not None:
            raise HTTPException(503, "Database service unavailable")
        return await _get_template_by_id(t_id)

    if t_ver is not None:
        try:
            t_ver_int = int(t_ver)
        except (ValueError, TypeError):
            t_ver_int = t_ver

        # 1. Direct document key lookup
        doc_key = f"{t_id}_{t_ver_int}"
        _snap = await db.collection("template_revisions").document(doc_key).get()
        if _snap.exists:
            rev = _snap.to_dict()
            return {
                **rev,
                "id": rev.get("template_id", t_id),
                "format_version": rev.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1,
            }

        # 2. Query fallback on template_revisions
        _d = [x async for x in db.collection("template_revisions").where(filter=firestore.FieldFilter("template_id", "==", t_id)).where(filter=firestore.FieldFilter("version", "==", t_ver_int)).limit(1).stream()]
        if _d:
            rev = _d[0].to_dict()
            return {
                **rev,
                "id": rev.get("template_id", t_id),
                "format_version": rev.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1,
            }

        # 3. Legacy template_versions
        _snap_v = await db.collection("template_versions").document(doc_key).get()
        if _snap_v.exists:
            old_v = _snap_v.to_dict()
            return {
                **old_v,
                "id": old_v.get("template_id", t_id),
                "format_version": old_v.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1,
            }

        _d_v = [x async for x in db.collection("template_versions").where(filter=firestore.FieldFilter("template_id", "==", t_id)).where(filter=firestore.FieldFilter("version", "==", t_ver_int)).limit(1).stream()]
        if _d_v:
            old_v = _d_v[0].to_dict()
            return {
                **old_v,
                "id": old_v.get("template_id", t_id),
                "format_version": old_v.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1,
            }

    # Fallback to current template in db.templates or canonical template
    _snap = await db.collection("templates").document(t_id).get()
    t = _snap.to_dict() if _snap.exists else None
    if not t and canon_id and canon_id != t_id:
        _snap_c = await db.collection("templates").document(canon_id).get()
        t = _snap_c.to_dict() if _snap_c.exists else None
    if not t:
        t = await _get_template_by_id(canon_id or t_id)
    if t:
        if (t.get("id") == "document_exhibit_application" or t_id == "document_exhibit_application"):
            ex_seed = _get_canonical_exhibit_template()
            if ex_seed:
                if t.get("content_gu") != ex_seed["content_gu"]:
                    t["content_gu"] = ex_seed["content_gu"]
                if t.get("content_en") != ex_seed["content_en"]:
                    t["content_en"] = ex_seed["content_en"]
                if t.get("settings") != ex_seed["settings"]:
                    t["settings"] = ex_seed["settings"]
                if t.get("fields") != ex_seed.get("fields"):
                    t["fields"] = ex_seed["fields"]
                if t.get("aliases") != ex_seed.get("aliases"):
                    t["aliases"] = ex_seed["aliases"]
        if (t.get("id") == "certified_copy_application" or t_id == "certified_copy_application"):
            cc_seed = _get_canonical_certified_copy_template()
            if cc_seed:
                if t.get("content_gu") != cc_seed["content_gu"]:
                    t["content_gu"] = cc_seed["content_gu"]
                if t.get("content_en") != cc_seed["content_en"]:
                    t["content_en"] = cc_seed["content_en"]
                if t.get("settings") != cc_seed["settings"]:
                    t["settings"] = cc_seed["settings"]
                if t.get("fields") != cc_seed.get("fields"):
                    t["fields"] = cc_seed["fields"]
        if (t.get("id") == "closing_purshish" or t_id == "closing_purshish"):
            cp_seed = _get_canonical_closing_purshish_template()
            if cp_seed:
                if t.get("content_gu") != cp_seed["content_gu"]:
                    t["content_gu"] = cp_seed["content_gu"]
                if t.get("content_en") != cp_seed["content_en"]:
                    t["content_en"] = cp_seed["content_en"]
                if t.get("settings") != cp_seed["settings"]:
                    t["settings"] = cp_seed["settings"]
                if t.get("fields") != cp_seed.get("fields"):
                    t["fields"] = cp_seed["fields"]
        if (t.get("id") == "closing_argument_right_application" or t_id == "closing_argument_right_application"):
            car_seed = _get_canonical_closing_argument_right_template()
            if car_seed:
                if t.get("content_gu") != car_seed["content_gu"]:
                    t["content_gu"] = car_seed["content_gu"]
                if t.get("content_en") != car_seed["content_en"]:
                    t["content_en"] = car_seed["content_en"]
                if t.get("settings") != car_seed["settings"]:
                    t["settings"] = car_seed["settings"]
                if t.get("fields") != car_seed.get("fields"):
                    t["fields"] = car_seed["fields"]
        if (t.get("id") == "reopen_right_to_argue_application" or t_id == "reopen_right_to_argue_application"):
            rr_seed = _get_canonical_reopen_right_to_argue_template()
            if rr_seed:
                if t.get("content_gu") != rr_seed["content_gu"]:
                    t["content_gu"] = rr_seed["content_gu"]
                if t.get("content_en") != rr_seed["content_en"]:
                    t["content_en"] = rr_seed["content_en"]
                if t.get("settings") != rr_seed["settings"]:
                    t["settings"] = rr_seed["settings"]
                if t.get("fields") != rr_seed.get("fields"):
                    t["fields"] = rr_seed["fields"]
        if (t.get("id") == "exemption_arji" or t_id == "exemption_arji"):
            ex_seed = _get_canonical_exemption_arji_template()
            if ex_seed:
                if t.get("content_gu") != ex_seed["content_gu"]:
                    t["content_gu"] = ex_seed["content_gu"]
                if t.get("content_en") != ex_seed["content_en"]:
                    t["content_en"] = ex_seed["content_en"]
                if t.get("settings") != ex_seed["settings"]:
                    t["settings"] = ex_seed["settings"]
                if t.get("fields") != ex_seed.get("fields"):
                    t["fields"] = ex_seed["fields"]
        if (t.get("id") == "dd_karavani_arji" or t_id == "dd_karavani_arji"):
            dd_seed = _get_canonical_dd_karavani_arji_template()
            if dd_seed:
                if t.get("content_gu") != dd_seed["content_gu"]:
                    t["content_gu"] = dd_seed["content_gu"]
                if t.get("content_en") != dd_seed["content_en"]:
                    t["content_en"] = dd_seed["content_en"]
                if t.get("settings") != dd_seed["settings"]:
                    t["settings"] = dd_seed["settings"]
                if t.get("fields") != dd_seed.get("fields"):
                    t["fields"] = dd_seed["fields"]
        if (t.get("id") == "mudat_arji" or t_id == "mudat_arji"):
            mudat_seed = _get_canonical_mudat_arji_template()
            if mudat_seed:
                if t.get("content_gu") != mudat_seed["content_gu"]:
                    t["content_gu"] = mudat_seed["content_gu"]
                if t.get("content_en") != mudat_seed["content_en"]:
                    t["content_en"] = mudat_seed["content_en"]
                if t.get("settings") != mudat_seed["settings"]:
                    t["settings"] = mudat_seed["settings"]
                if t.get("fields") != mudat_seed.get("fields"):
                    t["fields"] = mudat_seed["fields"]
        if (t.get("id") == "vakilatnama_criminal" or t_id == "vakilatnama_criminal"):
            vcrim_seed = _get_canonical_vakilatnama_criminal_template()
            if vcrim_seed:
                if t.get("content_gu") != vcrim_seed["content_gu"]:
                    t["content_gu"] = vcrim_seed["content_gu"]
                if t.get("content_en") != vcrim_seed["content_en"]:
                    t["content_en"] = vcrim_seed["content_en"]
                if t.get("settings") != vcrim_seed["settings"]:
                    t["settings"] = vcrim_seed["settings"]
                if t.get("fields") != vcrim_seed.get("fields"):
                    t["fields"] = vcrim_seed["fields"]
                if t.get("name_gu") != vcrim_seed.get("name_gu"):
                    t["name_gu"] = vcrim_seed["name_gu"]
                if t.get("name_en") != vcrim_seed.get("name_en"):
                    t["name_en"] = vcrim_seed["name_en"]
                if t.get("category") != vcrim_seed.get("category"):
                    t["category"] = vcrim_seed["category"]
        if (t.get("id") == "vakilatnama_civil" or t_id == "vakilatnama_civil"):
            vciv_seed = _get_canonical_vakilatnama_civil_template()
            if vciv_seed:
                if t.get("content_gu") != vciv_seed["content_gu"]:
                    t["content_gu"] = vciv_seed["content_gu"]
                if t.get("content_en") != vciv_seed["content_en"]:
                    t["content_en"] = vciv_seed["content_en"]
                if t.get("settings") != vciv_seed["settings"]:
                    t["settings"] = vciv_seed["settings"]
                if t.get("fields") != vciv_seed.get("fields"):
                    t["fields"] = vciv_seed["fields"]
                if t.get("name_gu") != vciv_seed.get("name_gu"):
                    t["name_gu"] = vciv_seed["name_gu"]
                if t.get("name_en") != vciv_seed.get("name_en"):
                    t["name_en"] = vciv_seed["name_en"]
                if t.get("category") != vciv_seed.get("category"):
                    t["category"] = vciv_seed["category"]
        return {
            **t,
            "id": t.get("id") or t_id,
            "format_version": t.get("format_version") or NYAYSETU_LEGAL_FORMAT_V1,
        }
    return None


@api.get("/templates")
async def list_templates(
    q: Optional[str] = None,
    category: Optional[str] = None,
    compact: bool = False,
    authorization: Optional[str] = Header(None),
):
    user = None
    if authorization and authorization.startswith("Bearer "):
        try:
            user = await get_user(authorization)
        except Exception:
            pass

    all_templates = await _get_published_templates()
    fav_set = set(user.get("favourite_templates") or []) if user else set()

    items = []
    for t in all_templates:
        p = public_template(t, compact=compact)
        if user is not None:
            p["is_favorite"] = p["id"] in fav_set
        items.append(p)

    def _matches_category(tpl_obj: dict, cat: str) -> bool:
        cl = cat.lower()
        if (tpl_obj.get("category") or "").lower() == cl:
            return True
        cats_list = tpl_obj.get("categories") or []
        return isinstance(cats_list, list) and any(str(c).lower() == cl for c in cats_list)

    if category:
        if category.lower() == "favorites":
            items = [t for t in items if t.get("is_favorite")]
        else:
            items = [t for t in items if _matches_category(t, category)]

    if q:
        ql = q.lower().strip()
        matched = []
        for t in all_templates:
            all_aliases = [t["name_en"].lower(), t["name_gu"].lower()] + [a.lower() for a in t.get("aliases", [])]
            if any(ql in a for a in all_aliases):
                p = public_template(t, compact=compact)
                if user is not None:
                    p["is_favorite"] = p["id"] in fav_set
                matched.append(p)
        if category:
            if category.lower() == "favorites":
                matched = [t for t in matched if t.get("is_favorite")]
            else:
                matched = [t for t in matched if _matches_category(t, category)]
        items = matched

    return items


@api.get("/templates/{template_id}")
async def get_template(template_id: str, compact: bool = False):
    t = await _get_template_by_id(template_id)
    if not t and template_id.endswith(("_gu", "_en")):
        t = await _get_template_by_id(template_id[:-3])
    if not t:
        raise HTTPException(404, "Template not found")
    return {
        **public_template(t, compact=compact),
        "content_en": t.get("content_en", ""),
        "content_gu": t.get("content_gu", ""),
        "aliases": t.get("aliases", []),
    }


# ============================================================
# APPLICATION GENERATION
# ============================================================

# ============================================================
# PARTY ROLES ARCHITECTURE & BILINGUAL MAPPING
# ============================================================

ROLE_MAP = {
    "plaintiff": {"gu": "વાદી", "en": "Plaintiff"},
    "defendant": {"gu": "પ્રતિવાદી", "en": "Defendant"},
    "applicant": {"gu": "અરજદાર", "en": "Applicant"},
    "opponent": {"gu": "સામાવાળા", "en": "Opponent"},
    "complainant": {"gu": "ફરીયાદી", "en": "Complainant"},
    "accused": {"gu": "આરોપી", "en": "Accused"},
}

_ROLE_CANONICAL_LOOKUP = {
    # Canonical keys
    "plaintiff": "plaintiff",
    "defendant": "defendant",
    "applicant": "applicant",
    "opponent": "opponent",
    "complainant": "complainant",
    "accused": "accused",
    # Gujarati strings
    "વાદી": "plaintiff",
    "પ્રતિવાદી": "defendant",
    "અરજદાર": "applicant",
    "સામાવાળા": "opponent",
    "સામેવાળા": "opponent",
    "ફરિયાદી": "complainant",
    "ફરીયાદી": "complainant",
    "આરોપી": "accused",
    # English strings
    "plaintiff": "plaintiff",
    "defendant": "defendant",
    "applicant": "applicant",
    "opponent": "opponent",
    "respondent": "opponent",
    "complainant": "complainant",
    "accused": "accused",
}

def resolve_party_role_label(role: Optional[str], language: str = "gu") -> str:
    """Resolve a canonical or legacy role string into the appropriate language label."""
    if not role:
        return "ફરીયાદી" if language == "gu" else "Complainant"
    r_str = str(role).strip()
    r_lower = r_str.lower()
    canonical = _ROLE_CANONICAL_LOOKUP.get(r_lower) or _ROLE_CANONICAL_LOOKUP.get(r_str)
    if canonical and canonical in ROLE_MAP:
        return ROLE_MAP[canonical]["gu"] if language == "gu" else ROLE_MAP[canonical]["en"]
    return r_str

def format_advocate_name(name: Optional[str] = None, language: str = "en") -> str:
    """Display an advocate name with language-appropriate title without double-prefixing."""
    n = (name or "").strip()
    if not n:
        return "એડવોકેટ" if language == "gu" else "Advocate"
    if language == "gu":
        if re.match(r"^(એડવોકેટ|એડ\.?|વકીલ|adv\.?)\s*", n, re.IGNORECASE):
            if re.match(r"^adv\.?\s*", n, re.IGNORECASE):
                return re.sub(r"^adv\.?\s*", "એડવોકેટ ", n, flags=re.IGNORECASE)
            return n
        return f"એડવોકેટ {n}"
    else:
        if re.match(r"^adv\.?\s*", n, re.IGNORECASE):
            return n
        if re.match(r"^(એડવોકેટ|એડ\.?|વકીલ)\s*", n):
            return re.sub(r"^(એડવોકેટ|એડ\.?|વકીલ)\s*", "Adv. ", n)
        return f"Adv. {n}"


_CANONICAL_COURT_LABELS = {
    "principal_senior_civil_judge": {"en": "Principal Senior Civil Judge", "gu": "પ્રિન્સિપાલ સિનિયર સિવિલ જજ"},
    "additional_senior_civil_judge_acjm": {"en": "Additional Senior Civil Judge & ACJM", "gu": "એડિશનલ સિનિયર સિવિલ જજ & એડી. ચીફ જ્યુડી. મેજી."},
    "principal_district_sessions_judge": {"en": "Principal District & Sessions Judge", "gu": "પ્રિન્સીપાલ ડીસ્ટ્રીક્ટ એન્ડ સેસન્સ જજ"},
    "chief_judicial_magistrate": {"en": "Chief Judicial Magistrate", "gu": "ચીફ જ્યુડિશિયલ મેજીસ્ટ્રેટ"},
    "additional_civil_judge_jmfc": {"en": "Additional Civil Judge & JMFC", "gu": "એડિશનલ સિવિલ જજ & જ્યુડી. મેજી. ફ. ક."},
    "civil_judge_jmfc": {"en": "Civil Judge & JMFC", "gu": "સિવિલ જજ અને જે.એમ.એફ.સી."},
    "senior_civil_judge": {"en": "Senior Civil Judge", "gu": "સિનિયર સિવિલ જજ"},
    "additional_district_judge": {"en": "Additional District Judge", "gu": "એડિશનલ ડિસ્ટ્રિક્ટ જજ"},
    "metropolitan_magistrate": {"en": "Metropolitan Magistrate", "gu": "મેટ્રોપોલિટન મેજિસ્ટ્રેટ"},
    "court_of_jmfc": {"en": "Court of JMFC", "gu": "જે.એમ.એફ.સી. ન્યાયાલય"},
    "family_court": {"en": "Family Court", "gu": "ફેમિલી કોર્ટ"},
    "city_civil_court": {"en": "City Civil Court", "gu": "સિટી સિવિલ કોર્ટ"},
}


async def resolve_court_label(raw_court: Optional[str], language: str, case: Optional[dict] = None) -> str:
    """Authoritatively resolves court references to language-specific Admin Court Catalog labels.
    - Admin Court Catalog is the 100% single source of truth.
    - Gujarati document -> Gujarati catalog label
    - English document -> English catalog label
    - Internal court IDs NEVER appear in user-facing documents when a catalog entry exists.
    - Preserves custom/historical court names if not in catalog.
    """
    lang = "gu" if language == "gu" else "en"

    # 1. Fetch catalog entries from Admin Court Catalog
    catalog_courts = []
    try:
        catalog_courts = await _load_catalog("courts")
    except Exception:
        catalog_courts = []

    # 2. Collect candidate values to inspect
    candidates: list[str] = []
    if raw_court and str(raw_court).strip():
        candidates.append(str(raw_court).strip())
    if case:
        cid = case.get("court_id")
        if cid and str(cid).strip() and str(cid).strip() not in candidates:
            candidates.append(str(cid).strip())
        clbl = case.get("court_label")
        if clbl and str(clbl).strip() and str(clbl).strip() not in candidates:
            candidates.append(str(clbl).strip())
        craw = case.get("court")
        if craw and str(craw).strip() and str(craw).strip() not in candidates:
            candidates.append(str(craw).strip())

    # Build bidirectional lookup index from Admin Court Catalog
    court_by_id: dict[str, tuple[str, str]] = {}
    court_by_en: dict[str, tuple[str, str]] = {}
    court_by_gu: dict[str, tuple[str, str]] = {}

    def _index_court_item(c_entry: dict):
        if not isinstance(c_entry, dict):
            return
        cid = str(c_entry.get("id") or "").strip()
        c_en = str(c_entry.get("en") or "").strip()
        c_gu = str(c_entry.get("gu") or "").strip()
        if cid:
            court_by_id[cid] = (c_en, c_gu)
            court_by_id[cid.lower()] = (c_en, c_gu)
        if c_en:
            court_by_en[c_en.lower()] = (c_en, c_gu)
        if c_gu:
            court_by_gu[c_gu] = (c_en, c_gu)

    # 1. Index Admin Court Catalog items (highest authority)
    for c in catalog_courts:
        _index_court_item(c)

    # 2. Index legacy court map and canonical labels for historical backwards compatibility
    for c in _COURT_MAP.values():
        if isinstance(c, dict):
            _index_court_item(c)

    for c_id, c_data in _CANONICAL_COURT_LABELS.items():
        if isinstance(c_data, dict):
            _index_court_item({"id": c_id, "en": c_data.get("en", ""), "gu": c_data.get("gu", "")})

    # Search candidates across indices
    for cand in candidates:
        if cand == "other":
            continue
        # Direct ID match
        if cand in court_by_id or cand.lower() in court_by_id:
            c_en, c_gu = court_by_id.get(cand) or court_by_id.get(cand.lower())
            resolved = c_gu if lang == "gu" else c_en
            if resolved:
                return resolved

        # Match by English label (translates to Gujarati if lang == "gu")
        if cand.lower() in court_by_en:
            c_en, c_gu = court_by_en[cand.lower()]
            resolved = c_gu if lang == "gu" else c_en
            if resolved:
                return resolved

        # Match by Gujarati label (translates to English if lang == "en")
        if cand in court_by_gu:
            c_en, c_gu = court_by_gu[cand]
            resolved = c_gu if lang == "gu" else c_en
            if resolved:
                return resolved

    # Fallback to direct Firestore document lookup ONLY for plausible ASCII catalog IDs
    if db is not None:
        for cand in candidates:
            if cand == "other" or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", cand):
                continue
            try:
                doc_snap = await db.collection("courts").document(cand).get()
                if doc_snap.exists:
                    c_data = doc_snap.to_dict() or {}
                    en_lbl = str(c_data.get("en") or "").strip()
                    gu_lbl = str(c_data.get("gu") or "").strip()
                    _invalidate_catalog_cache("courts")
                    resolved = gu_lbl if lang == "gu" else en_lbl
                    if resolved:
                        return resolved
            except Exception:
                pass

    # Custom court handling for "other" or non-catalog inputs
    if case:
        if case.get("court_source") == "custom" or case.get("custom_court_name_gu") or case.get("custom_court_name_en"):
            custom_lbl = (case.get("custom_court_name_gu") if lang == "gu" else case.get("custom_court_name_en")) or case.get("custom_court_name_en") or case.get("custom_court_name_gu") or case.get("court_custom") or case.get("court")
            if custom_lbl:
                return str(custom_lbl).strip()
        if case.get("court_custom"):
            return str(case.get("court_custom")).strip()
        if case.get("court"):
            return str(case.get("court")).strip()

    if raw_court and str(raw_court).strip() and str(raw_court).strip() != "other":
        raw_str = str(raw_court).strip()
        if raw_str in _VALID_COURT_IDS:
            c_info = _COURT_MAP.get(raw_str) or {}
            lbl = c_info.get(lang) or c_info.get("en" if lang == "gu" else "gu")
            if lbl:
                return str(lbl).strip()
        return raw_str

    return ""


_OTHER_CASE_TYPE_MARKERS = {"other", "અન્ય", "other (અન્ય)", "અન્ય (other)"}


def _is_other_case_type_marker(val) -> bool:
    s = str(val or "").strip()
    if not s:
        return False
    return s.lower() in _OTHER_CASE_TYPE_MARKERS or s == "અન્ય"


def _resolve_custom_court_from_ctx(ctx: dict, language: str) -> Optional[str]:
    is_custom = ctx.get("court_source") == "custom" or (
        ctx.get("court_id") in (None, "", "other")
        and any(str(ctx.get(k) or "").strip() for k in ("custom_court_name_gu", "custom_court_name_en", "court_custom"))
    )
    if not is_custom:
        return None
    gu = str(ctx.get("custom_court_name_gu") or "").strip()
    en = str(ctx.get("custom_court_name_en") or "").strip()
    legacy = str(ctx.get("court_custom") or "").strip()
    return (gu or en or legacy) if language == "gu" else (en or gu or legacy)


async def build_render_context(user: dict, case: Optional[dict], values: dict, language: str, template_id: Optional[str] = None) -> dict:
    ctx = dict(values or {})
    tpl_id = template_id or (values or {}).get("template_id") or ("certified_copy_application" if "number_of_copies" in (values or {}) else None)
    # Issue 3 & 16: Advocate name strictly controlled by document language.
    # When generating Gujarati document -> use advocate_name_gu (exact stored value).
    # When generating English document -> use advocate_name_en (exact stored value).
    adv_gu_profile = (user.get("advocate_name_gu") or user.get("name_gu") or "").strip()
    adv_en_profile = (user.get("advocate_name_en") or user.get("name_en") or user.get("name") or "").strip()
    client_adv = (ctx.get("advocate_name") or "").strip()

    if language == "gu":
        # If client provided value matches English profile name (or is empty), use Gujarati profile name
        if not client_adv or client_adv == adv_en_profile or client_adv == format_advocate_name(adv_en_profile, "en"):
            chosen_adv = adv_gu_profile or adv_en_profile
            ctx["advocate_name"] = format_advocate_name(chosen_adv, "gu")
        else:
            ctx["advocate_name"] = client_adv
    else:
        # If client provided value matches Gujarati profile name (or is empty), use English profile name
        if not client_adv or client_adv == adv_gu_profile or client_adv == format_advocate_name(adv_gu_profile, "gu"):
            chosen_adv = adv_en_profile or adv_gu_profile
            ctx["advocate_name"] = format_advocate_name(chosen_adv, "en")
        else:
            ctx["advocate_name"] = client_adv

    # Today (formatted)
    ctx["today"] = now().strftime("%d-%m-%Y")

    # Guard: if a client sent a raw district id (e.g. "ahmedabad") instead of a
    # label, resolve it here so documents never print raw catalog ids.
    if isinstance(ctx.get("district"), str) and ctx["district"]:
        ctx["district"] = localize_location(ctx["district"], language)

    # Same guard for taluka raw catalog ids sent as select values (optional —
    # empty stays empty, never prints "None" / "null" / raw ids).
    if isinstance(ctx.get("taluka"), str) and ctx["taluka"]:
        ctx["taluka"] = localize_location(ctx["taluka"], language)

    # Synchronize and authoritatively resolve court and court_name from Admin Court Catalog
    custom_court_initial = _resolve_custom_court_from_ctx(ctx, language)
    if custom_court_initial is not None:
        if custom_court_initial:
            ctx["court"] = custom_court_initial
            ctx["court_name"] = custom_court_initial
        else:
            for ck in ("court", "court_name"):
                if ctx.get(ck) == "other":
                    ctx[ck] = ""
    else:
        initial_court_raw = ctx.get("court_name") or ctx.get("court")
        # For certified_copy_application, advocate can specify an independent application court.
        # Do not allow case.court_id to hijack resolution of initial_court_raw.
        resolved_court = await resolve_court_label(
            initial_court_raw, 
            language, 
            case=None if (tpl_id == "certified_copy_application" and initial_court_raw) else case
        )
        if resolved_court:
            ctx["court"] = resolved_court
            ctx["court_name"] = resolved_court
        elif initial_court_raw and initial_court_raw != "other":
            ctx["court"] = initial_court_raw
            ctx["court_name"] = initial_court_raw
    raw_ct = ctx.get("case_type")
    raw_ct_id = ctx.get("case_type_id")
    custom_ct = str(ctx.get("case_type_custom") or ctx.get("custom_case_type") or "").strip()
    if _is_other_case_type_marker(raw_ct) or (_is_other_case_type_marker(raw_ct_id) and not str(raw_ct or "").strip()):
        ctx["case_type"] = custom_ct
        ctx["case_type_custom"] = custom_ct
    elif isinstance(raw_ct, str) and raw_ct in _CASE_TYPE_MAP:
        ctobj = _CASE_TYPE_MAP[raw_ct]
        ctx["case_type"] = (ctobj.get("gu") or ctobj.get("en", "")) if language == "gu" else (ctobj.get("en") or ctobj.get("gu", ""))
        ctx.pop("case_type_custom", None)
    elif isinstance(raw_ct, str):
        ctx["case_type"] = raw_ct.strip()
        if not _is_other_case_type_marker(raw_ct_id):
            ctx.pop("case_type_custom", None)

    if case:
        did = case.get("district_id") or user.get("district")
        district_name = localize_location(did, language) if did else ""
        ctx.setdefault("district", district_name or case.get("district_id") or "")
        taluka_val = case.get("taluka_id") or case.get("taluka") or ""
        taluka_name = localize_location(taluka_val, language) if taluka_val else ""
        ctx.setdefault("taluka", taluka_name)
        if case.get("court_source") == "custom" or case.get("custom_court_name_gu") or case.get("custom_court_name_en"):
            case_court = (case.get("custom_court_name_gu") if language == "gu" else case.get("custom_court_name_en")) or case.get("custom_court_name_en") or case.get("custom_court_name_gu") or case.get("court_custom") or case.get("court")
        else:
            case_court = await resolve_court_label(case.get("court_id") or case.get("court_custom") or case.get("court"), language, case=case)
        if tpl_id == "certified_copy_application" and (ctx.get("court_name") or ctx.get("court")):
            # Certified Copy Application: Application court is independently editable from Saved Case.
            # Do NOT overwrite user-selected application court with case_court.
            pass
        else:
            if case_court:
                ctx["court"] = case_court
                ctx["court_name"] = case_court
        ctx.setdefault("case_number", case.get("case_number") or "")
        # case type
        case_ct_id = case.get("case_type_id")
        if case_ct_id == "other":
            case_ct_val = str(case.get("case_type_custom") or "").strip()
            if not ctx.get("case_type") or _is_other_case_type_marker(ctx.get("case_type")):
                ctx["case_type"] = case_ct_val
        else:
            ct = (_CASE_TYPE_MAP or {}).get(case_ct_id) or next((x for x in CASE_TYPES if x["id"] == case_ct_id), None)
            if ct:
                resolved_case_ct = (ct.get("gu") or ct.get("en", "")) if language == "gu" else (ct.get("en") or ct.get("gu", ""))
                if not ctx.get("case_type"):
                    ctx["case_type"] = resolved_case_ct
            elif not ctx.get("case_type"):
                ctx["case_type"] = str(case.get("case_type_custom") or "").strip()
        ctx.setdefault("party_name", case.get("party_name") or "")
        ctx.setdefault("party_1_name", case.get("party_name") or "")
        ctx.setdefault("opposite_party", case.get("opposite_party") or "")
        ctx.setdefault("party_2_name", case.get("opposite_party") or "")
        # Party roles (v2 catalog): stored on the Case, inherited by every application.
        raw_p_role = ctx.get("party_1_role") or ctx.get("party_role") or case.get("party_role") or "complainant"
        raw_opp_role = ctx.get("party_2_role") or ctx.get("opposite_party_role") or case.get("opposite_party_role") or "accused"
        ctx["party_role"] = resolve_party_role_label(raw_p_role, language)
        ctx["party_1_role"] = ctx["party_role"]
        ctx["opposite_party_role"] = resolve_party_role_label(raw_opp_role, language)
        ctx["party_2_role"] = ctx["opposite_party_role"]
        # Police station (label or custom)
        ps_obj = _PS_MAP.get(case.get("police_station_id"))
        if ps_obj:
            ctx.setdefault("police_station", ps_obj["gu"] if language == "gu" else ps_obj["en"])
        else:
            ctx.setdefault("police_station", case.get("police_station_custom") or case.get("police_station") or "")
        # Law / section labels
        law_obj = _LAW_MAP.get(case.get("law_id"))
        if law_obj:
            ctx.setdefault("law", law_obj["gu"] if language == "gu" else law_obj["en"])
            sec = None
            if case.get("section_id"):
                sec = next((s for s in law_obj["sections"] if s["id"] == case.get("section_id")), None)
            if sec:
                ctx.setdefault("section", sec["label"])
        # Flat client details (D3) — user-entered values win via setdefault.
        for ck in ("client_name", "client_mobile", "client_email", "client_address", "client_district"):
            if ck not in ctx and case.get(ck):
                ctx[ck] = case[ck]
        if not ctx.get("client_name"):
            ctx["client_name"] = case.get("client_name") or case.get("party_name") or ""
        # Admin-configured custom fields (D2) — merged so templates can reference {{custom_key}}.
        for k, v in (case.get("custom_fields") or {}).items():
            if k not in ctx and v not in (None, ""):
                ctx[k] = str(v)
    else:
        u_dist = user.get("district") or ""
        ctx.setdefault("district", localize_location(u_dist, language) if u_dist else "")
        user_court = user.get("court") or ""
        if user_court:
            resolved_user_court = await resolve_court_label(user_court, language, case=None)
            ctx.setdefault("court", resolved_user_court or user_court)
            ctx.setdefault("court_name", resolved_user_court or user_court)
        ctx.setdefault("case_number", "")
        ctx.setdefault("case_type", "")
        ctx.setdefault("party_name", "")
        ctx.setdefault("party_1_name", "")
        ctx.setdefault("opposite_party", "")
        ctx.setdefault("party_2_name", "")
        ctx.setdefault("police_station", "")
        raw_p_role = ctx.get("party_role") or "complainant"
        raw_opp_role = ctx.get("opposite_party_role") or "accused"
        ctx["party_role"] = resolve_party_role_label(raw_p_role, language)
        ctx["opposite_party_role"] = resolve_party_role_label(raw_opp_role, language)
        if not ctx.get("client_name"):
            ctx["client_name"] = ""

    # Party name bidirectional syncing
    if ctx.get("party_1_name") and not ctx.get("party_name"):
        ctx["party_name"] = ctx["party_1_name"]
    elif ctx.get("party_name") and not ctx.get("party_1_name"):
        ctx["party_1_name"] = ctx["party_name"]

    if ctx.get("party_2_name") and not ctx.get("opposite_party"):
        ctx["opposite_party"] = ctx["party_2_name"]
    elif ctx.get("opposite_party") and not ctx.get("party_2_name"):
        ctx["party_2_name"] = ctx["opposite_party"]

    # Party 1 & Party 2 role resolving and syncing for exhibit / multipart templates
    if "party_1_role" in ctx:
        ctx["party_1_role"] = resolve_party_role_label(ctx["party_1_role"], language)
    else:
        ctx["party_1_role"] = ctx.get("applicant_role") or ctx.get("party_role") or ""

    if "party_2_role" in ctx:
        ctx["party_2_role"] = resolve_party_role_label(ctx["party_2_role"], language)
    else:
        ctx["party_2_role"] = ctx.get("opposite_party_role") or ""

    # Ensure both court and court_name are authoritatively resolved and mirrored
    # Guarantees that no intermediate step or raw ID can leak into user-facing output
    court_final = ctx.get("court") or ctx.get("court_name") or ""
    custom_court_final = _resolve_custom_court_from_ctx(ctx, language)
    if custom_court_final is not None:
        if custom_court_final:
            ctx["court"] = custom_court_final
            ctx["court_name"] = custom_court_final
        else:
            for ck in ("court", "court_name"):
                if ctx.get(ck) == "other":
                    ctx[ck] = ""
    else:
        final_resolved_court = await resolve_court_label(
            court_final,
            language,
            case=None if (tpl_id == "certified_copy_application" and court_final) else case
        )
        if final_resolved_court:
            ctx["court"] = final_resolved_court
            ctx["court_name"] = final_resolved_court
        elif court_final == "other":
            ctx["court"] = ""
            ctx["court_name"] = ""
        else:
            ctx["court"] = court_final
            ctx["court_name"] = court_final
    # Extra check: if ctx["court"] is raw ID in _VALID_COURT_IDS, resolve label
    for court_key in ("court", "court_name"):
        c_val = str(ctx.get(court_key) or "").strip()
        if c_val in _VALID_COURT_IDS:
            c_info = _COURT_MAP.get(c_val) or {}
            lbl = c_info.get(language if language in ("gu", "en") else "gu") or c_info.get("gu") or c_info.get("en")
            if lbl:
                ctx[court_key] = str(lbl).strip()

    # ---- Derived values for the document-return application (never user-entered) ----
    status = ctx.get("case_status")
    if language == "gu":
        if status == "ચાલુ":
            ctx["case_status_clause"] = "ચાલવા પર છે"
            ctx["tense"] = "છે"
        elif status in ("ડિસ્પોઝ્ડ", "ડિસ્પોસ્ડ", "Disposed"):
            ctx["case_status_clause"] = "આપની કોર્ટમા ડિસ્પોસ્ડ થયેલ છે"
            ctx["tense"] = "હતો"
        else:
            ctx["case_status_clause"] = ""
            ctx["tense"] = "છે"
    else:
        if status in ("ચાલુ", "Ongoing"):
            ctx["case_status_clause"] = "is pending"
            ctx["tense"] = "is"
        elif status in ("ડિસ્પોઝ્ડ", "ડિસ્પોસ્ડ", "Disposed"):
            ctx["case_status_clause"] = "has been disposed of"
            ctx["tense"] = "was"
        else:
            ctx["case_status_clause"] = ""
            ctx["tense"] = "is"

    # Map case_status_phrase for English documents
    csp = ctx.get("case_status_phrase")
    if csp:
        if language == "en":
            if csp in ("ચાલવા પર છે", "ચાલુ", "Pending", "Ongoing"):
                ctx["case_status_phrase"] = "pending"
            elif csp in ("ફેંસલ થયેલ છે", "Disposed", "Decided"):
                ctx["case_status_phrase"] = "disposed of"

    # Map warrant_kind for English documents
    wk = ctx.get("warrant_kind")
    if wk and language == "en":
        wk_map = {"સમન્સ": "Summons", "વોરંટ": "Warrant", "નોટીસ": "Notice"}
        if wk in wk_map:
            ctx["warrant_kind"] = wk_map[wk]

    # Enclosure line for document production / acceptance
    if ctx.get("documents_produced"):
        encl_val = str(ctx["documents_produced"]).strip()
        if encl_val:
            ctx["enclosure_line"] = f"\n\nબિડાણ :- {encl_val}" if language == "gu" else f"\n\nEnclosure :- {encl_val}"
        else:
            ctx["enclosure_line"] = ""
    else:
        ctx["enclosure_line"] = ""

    # Conditional "અન્ય/Other" fields (v2 catalog): when a select/radio is set
    # to "other", the companion "<key>_other" text field holds the real value
    # and replaces it in the rendered document (never prints the literal
    # English word "other"). Generic rule, no per-template wiring needed.
    for k in list(ctx.keys()):
        if ctx.get(k) == "other":
            ctx[k] = ctx.get(f"{k}_other") or ""

    # Auto-populate advocate profile values (language-aware)
    adv_qual = (user.get("qualification_gu" if language == "gu" else "qualification_en") or user.get("qualification") or user.get("advocate_qualification") or "").strip()
    if "advocate_qualification" not in values:
        ctx["advocate_qualification"] = adv_qual
    if "qualification" not in values:
        ctx["qualification"] = adv_qual
    adv_addr = (user.get("office_address_gu" if language == "gu" else "office_address_en") or user.get("office_address") or user.get("address") or user.get("advocate_address") or "").strip()
    if "advocate_address" not in values:
        ctx["advocate_address"] = adv_addr
    if "office_address" not in values:
        ctx["office_address"] = adv_addr
    adv_mob = (user.get("mobile") or user.get("phone") or user.get("advocate_mobile") or "").strip()
    if "advocate_mobile" not in values:
        ctx["advocate_mobile"] = adv_mob
    if "mobile_number" not in values:
        ctx["mobile_number"] = adv_mob
    bar_val_in_values = (
        values.get("advocate_enrollment_number")
        or values.get("advocate_enrollment_no")
        or values.get("advocate_sanad_no")
        or values.get("sanad_number")
        or values.get("bar_council_no")
    )
    if bar_val_in_values is not None and str(bar_val_in_values).strip():
        sync_bar = str(bar_val_in_values).strip()
        ctx["advocate_enrollment_number"] = sync_bar
        ctx["advocate_enrollment_no"] = sync_bar
        ctx["advocate_sanad_no"] = sync_bar
        ctx["sanad_number"] = sync_bar
        ctx["bar_council_no"] = sync_bar
    else:
        adv_bar = (user.get("bar_council_no") or user.get("sanad_no") or user.get("sanad_number") or user.get("enrollment_no") or user.get("advocate_enrollment_number") or "").strip()
        if "advocate_enrollment_number" not in values:
            ctx["advocate_enrollment_number"] = adv_bar
        if "advocate_enrollment_no" not in values:
            ctx["advocate_enrollment_no"] = adv_bar
        if "advocate_sanad_no" not in values:
            ctx["advocate_sanad_no"] = adv_bar
        if "sanad_number" not in values:
            ctx["sanad_number"] = adv_bar
        if "bar_council_no" not in values:
            ctx["bar_council_no"] = adv_bar
    adv_email = (user.get("advocate_email") or user.get("email") or "").strip()
    if "advocate_email" not in values:
        ctx["advocate_email"] = adv_email
    if not ctx.get("advocate_logo"):
        ctx["advocate_logo"] = user.get("logo_url") or user.get("logo") or ""

    # Vakalatnama specific fields: party_signature_name and advocate_for
    rep_side = resolve_represented_party_side(ctx, values) or "party_1"

    if "party_signature_name" in values and values.get("party_signature_name") is not None:
        ctx["party_signature_name"] = str(values.get("party_signature_name") or "").strip()
        ctx["party_sign_name"] = ctx["party_signature_name"]
    elif "party_sign_name" in values and values.get("party_sign_name") is not None:
        ctx["party_signature_name"] = str(values.get("party_sign_name") or "").strip()
        ctx["party_sign_name"] = ctx["party_signature_name"]
    else:
        if not ctx.get("party_signature_name"):
            ctx["party_signature_name"] = str(ctx.get("party_sign_name") or "").strip()
        if not ctx.get("party_signature_name"):
            if rep_side == "party_2":
                ctx["party_signature_name"] = str(ctx.get("party_2_name") or ctx.get("opposite_party") or "").strip()
            elif rep_side == "other":
                ctx["party_signature_name"] = str(ctx.get("advocate_other_name") or "").strip()
            else:
                ctx["party_signature_name"] = str(ctx.get("party_1_name") or ctx.get("party_name") or "").strip()
        if ctx.get("party_signature_name") and not ctx.get("party_sign_name"):
            ctx["party_sign_name"] = ctx["party_signature_name"]

    raw_adv_for = ctx.get("advocate_for") or values.get("advocate_for")
    if raw_adv_for:
        ctx["advocate_for"] = resolve_party_role_label(raw_adv_for, language)

    # Signature/pleading role & derived party info — the side the advocate represents.
    if rep_side == "party_1":
        ctx["selected_party_role"] = ctx.get("party_1_role") or ctx.get("party_role") or ""
        ctx["selected_party_name"] = ctx.get("party_1_name") or ctx.get("party_name") or ""
        ctx["representing_party"] = "party"
        ctx["representing_party_role"] = ctx["selected_party_role"]
    elif rep_side == "party_2":
        ctx["selected_party_role"] = ctx.get("party_2_role") or ctx.get("opposite_party_role") or ""
        ctx["selected_party_name"] = ctx.get("party_2_name") or ctx.get("opposite_party") or ""
        ctx["representing_party"] = "opposite"
        ctx["representing_party_role"] = ctx["selected_party_role"]
    elif rep_side == "other":
        ctx["selected_party_role"] = ctx.get("advocate_other") or ("ત્રાહિત પક્ષ" if language == "gu" else "Third Party")
        ctx["selected_party_name"] = ctx.get("advocate_other_name") or ""
        ctx["representing_party"] = "other"
        ctx["representing_party_role"] = ctx["selected_party_role"]
    else:
        ctx["selected_party_role"] = ctx.get("applicant_role") or ctx.get("party_1_role") or ctx.get("party_role") or ""
        ctx["selected_party_name"] = ctx.get("party_1_name") or ctx.get("party_name") or ""
        ctx["representing_party_role"] = ctx["selected_party_role"]

    # Advocate representation line (e.g. "વાદી ના એડવોકેટ" / "Advocate for Plaintiff")
    if language == "gu":
        s_role = ctx.get("selected_party_role") or "અરજદાર"
        ctx["advocate_for_line"] = f"{s_role} ના એડવોકેટ"
    else:
        s_role = ctx.get("selected_party_role") or "Applicant"
        ctx["advocate_for_line"] = f"Advocate for {s_role}"

    # Party lines — "<role> <name>" for the case header block (never prints a
    # lone role or a leading space when a name/role is missing).
    p_name = (ctx.get("party_name") or "").strip()
    opp_name = (ctx.get("opposite_party") or "").strip()
    p_role = (ctx.get("party_role") or "").strip()
    opp_role = (ctx.get("opposite_party_role") or "").strip()

    ctx["party_line"] = f"{p_role} {p_name}".strip()
    ctx["opposite_party_line"] = f"{opp_role} {opp_name}".strip()

    # Case-or-crime line (Jamin Bond): case number wins; crime registration
    # number is used only when the charge-sheet is not yet filed (no case no.).
    if ctx.get("case_number"):
        pfx = "કેસ નં." if language == "gu" else "Case No."
        ctx["case_or_crime"] = f"{pfx} {ctx.get('case_number')}"
    elif ctx.get("crime_reg_number"):
        pfx = "ગુન્હા રજી. નં." if language == "gu" else "Crime Reg. No."
        ctx["case_or_crime"] = f"{pfx} {ctx.get('crime_reg_number')}"
    else:
        ctx["case_or_crime"] = ""

    # Strip whitespace on party roles and names to guarantee strict "ROLE :- NAME" format
    for pk in ("party_1_role", "party_1_name", "party_2_role", "party_2_name", "party_role", "opposite_party_role", "party_name", "opposite_party"):
        if pk in ctx and isinstance(ctx[pk], str):
            ctx[pk] = ctx[pk].strip()

    # Taluka/district line — taluka first when present (e.g. "કલોલ, ગાંધીનગર") without stray commas or extra spaces
    _tal = localize_location(ctx.get("taluka"), language).strip(" ,")
    _dist = localize_location(ctx.get("district"), language).strip(" ,")
    if _tal:
        ctx["taluka"] = _tal
    if _dist:
        ctx["district"] = _dist

    if _tal and _dist:
        ctx["taluka_place"] = f"{_tal}, {_dist}"
    elif _dist:
        ctx["taluka_place"] = _dist
    elif _tal:
        ctx["taluka_place"] = _tal
    else:
        ctx["taluka_place"] = ""

    # Synchronize place and taluka_place (place is localized according to document language)
    raw_place = (ctx.get("place") or "").strip().strip(" ,")
    if not raw_place:
        ctx["place"] = ctx["taluka_place"]
    else:
        ctx["place"] = localize_location(raw_place, language)
    if not ctx.get("taluka_place"):
        ctx["taluka_place"] = ctx["place"]

    # Date display & formatting — the source blank is "[__ / __ / 20__]" (DD/MM/YYYY); the
    # canonical stored value is YYYY-MM-DD.
    _d = ctx.get("date")
    if isinstance(_d, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", _d):
        formatted_date = f"{_d[8:10]}/{_d[5:7]}/{_d[0:4]}"
        ctx["date"] = formatted_date
        ctx["date_display"] = formatted_date
    elif _d:
        ctx["date_display"] = _d if isinstance(_d, str) else ""
    else:
        # No date chosen -> today (the system date). Matches the source blank
        # "[__ / __ / 20__]" rendered as DD/MM/YYYY.
        today_date = now().strftime("%d/%m/%Y")
        ctx["date"] = today_date
        ctx["date_display"] = today_date

    # Format case_date if YYYY-MM-DD
    _cd = ctx.get("case_date")
    if isinstance(_cd, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", _cd):
        ctx["case_date"] = f"{_cd[8:10]}/{_cd[5:7]}/{_cd[0:4]}"

    # Map case_date_type between Gujarati and English
    cdt = ctx.get("case_date_type")
    if cdt:
        if language == "en":
            if cdt in ("મુદ્દત તારીખ", "next_hearing_date", "Next Hearing Date"):
                ctx["case_date_type"] = "Next Hearing Date"
            elif cdt in ("ફેંસલ તારીખ", "disposal_date", "Disposal Date"):
                ctx["case_date_type"] = "Disposal Date"
        else:
            if cdt in ("Next Hearing Date", "next_hearing_date", "મુદ્દત તારીખ"):
                ctx["case_date_type"] = "મુદ્દત તારીખ"
            elif cdt in ("Disposal Date", "disposal_date", "ફેંસલ તારીખ"):
                ctx["case_date_type"] = "ફેંસલ તારીખ"

    # Ensure certified_copy_application template keys are clean strings (never None or undefined)
    for k in (
        "court_officer_detail", "case_date_type", "case_date",
        "party_1_role", "party_1_name", "party_2_role", "party_2_name",
        "document_details", "number_of_copies", "recipient_name",
        "place", "advocate_name", "mobile_number",
        "copy_request_purpose", "other_copy_request_purpose",
        "deposit_amount",
    ):
        if k not in ctx or ctx[k] is None:
            ctx[k] = ""

    # Certified Copy Application: Optional recipient_name with exact underscore fallback
    # Gujarati blank: exactly 10 underscores (__________)
    # English blank: exactly 20 underscores (____________________)
    if (tpl_id == "certified_copy_application" or "number_of_copies" in ctx) and tpl_id != "certified_uncertified_copy_application":
        raw_rec = str(ctx.get("recipient_name") or "").strip()
        banned = {"", "none", "null", "undefined", "n/a", "na", "required", "[object object]", "{{recipient_name}}"}
        if raw_rec and raw_rec.lower() not in banned:
            ctx["recipient_name"] = raw_rec
        else:
            ctx["recipient_name"] = "__________" if language == "gu" else "____________________"

        # Optional deposit_amount with fallback to underscores
        raw_dep = str(ctx.get("deposit_amount") or values.get("deposit_amount") or "").strip()
        banned_dep = {"", "none", "null", "undefined", "n/a", "na", "required", "[object object]", "0", "{{deposit_amount}}"}
        if raw_dep and raw_dep.lower() not in banned_dep:
            if raw_dep.startswith("રૂ."): raw_dep = raw_dep[len("રૂ."):].strip()
            elif raw_dep.startswith("રૂ"): raw_dep = raw_dep[len("રૂ"):].strip()
            elif raw_dep.lower().startswith("rs."): raw_dep = raw_dep[len("rs."):].strip()
            elif raw_dep.lower().startswith("rs"): raw_dep = raw_dep[len("rs"):].strip()
            elif raw_dep.lower().startswith("inr"): raw_dep = raw_dep[len("inr"):].strip()
            ctx["deposit_amount"] = raw_dep
        else:
            ctx["deposit_amount"] = "______" if language == "gu" else "____________"

        if not ctx.get("court_name") and ctx.get("court"):
            ctx["court_name"] = ctx["court"]
        elif not ctx.get("court") and ctx.get("court_name"):
            ctx["court"] = ctx["court_name"]
        ctx["court_officer_detail"] = str(ctx.get("court_officer_detail") or values.get("court_officer_detail") or "").strip()

        raw_purpose = str(ctx.get("copy_request_purpose") or values.get("copy_request_purpose") or "").strip()
        custom_purpose = str(ctx.get("other_copy_request_purpose") or values.get("other_copy_request_purpose") or values.get("copy_request_purpose_custom") or "").strip()

        if raw_purpose in ("અન્ય", "other", "Other"):
            ctx["copy_request_purpose"] = custom_purpose if custom_purpose else ("અન્ય" if language == "gu" else "other")
        elif not raw_purpose and custom_purpose:
            ctx["copy_request_purpose"] = custom_purpose
        elif raw_purpose:
            ctx["copy_request_purpose"] = raw_purpose
            ctx["other_copy_request_purpose"] = ""
            ctx["copy_request_purpose_custom"] = ""
        else:
            ctx["copy_request_purpose"] = "અભ્યાસ અર્થે" if language == "gu" else "for study"
            ctx["other_copy_request_purpose"] = ""
            ctx["copy_request_purpose_custom"] = ""

        if language == "en":
            cc_purpose_map_en = {
                "અભ્યાસ અર્થે": "for study",
                "ન્યાયિક કાર્યવાહી અર્થે": "for judicial proceedings",
                "અન્ય": "other purpose",
                "For study": "for study",
                "for study": "for study",
                "for_study": "for study",
                "For judicial proceedings": "for judicial proceedings",
                "for judicial proceedings": "for judicial proceedings",
                "for_judicial_proceedings": "for judicial proceedings",
                "Other": "other purpose",
                "other": "other purpose",
            }
            cur_p = ctx.get("copy_request_purpose", "")
            if cur_p in cc_purpose_map_en:
                ctx["copy_request_purpose"] = cc_purpose_map_en[cur_p]
            elif cur_p and not cur_p.lower().startswith("for ") and not cur_p.lower().startswith("to "):
                ctx["copy_request_purpose"] = f"for {cur_p}"

    # Closing Purshish & Closing Argument Right Application advocate_for role auto-flow
    raw_adv_for = ctx.get("advocate_for")
    if raw_adv_for:
        if raw_adv_for == "party_1":
            target_role = ctx.get("party_1_role") or ("વાદી" if language == "gu" else "Plaintiff")
        elif raw_adv_for == "party_2":
            target_role = ctx.get("party_2_role") or ("પ્રતિવાદી" if language == "gu" else "Defendant")
        else:
            target_role = raw_adv_for
        adv_for_role = resolve_party_role_label(target_role, language)
        ctx["advocate_for_role"] = adv_for_role
        if language == "gu":
            if (tpl_id in ("fs_right_reopen_application", "fs_right_reopen_application_gu", "fs_right_reopen_application_en") or "fs_failure_reason" in ctx or "fs_failure_reason" in values) and adv_for_role in ("આરોપી", "accused", "Accused"):
                default_adv_desig = "આરોપીના"
            else:
                default_adv_desig = f"{adv_for_role} ના એડવોકેટ"
        else:
            default_adv_desig = f"Advocate for {adv_for_role}"
        is_closing_or_reopen = (tpl_id in ("closing_argument_right_application", "reopen_right_to_argue_application", "exemption_arji", "exemption_arji_gu", "exemption_arji_en", "dd_karavani_arji", "dd_karavani_arji_gu", "dd_karavani_arji_en", "mudat_arji", "mudat_arji_gu", "mudat_arji_en", "fs_right_closure_application", "fs_right_closure_application_gu", "fs_right_closure_application_en", "fs_right_reopen_application", "fs_right_reopen_application_gu", "fs_right_reopen_application_en", "kam_board_par_levani_arji", "kam_board_par_levani_arji_gu", "kam_board_par_levani_arji_en", "warrant_rad_karvani_arji", "warrant_rad_karvani_arji_gu", "warrant_rad_karvani_arji_en", "ulat_tapas_no_haq_bandh_karavani_arji", "ulat_tapas_no_haq_bandh_karavani_arji_gu", "ulat_tapas_no_haq_bandh_karavani_arji_en", "ulta_tapas_no_haq_bandh_karavani_arji", "ulta_tapas_no_haq_bandh_karavani_arji_gu", "ulta_tapas_no_haq_bandh_karavani_arji_en", "ulat_tapas_no_haq_kholvani_arji", "ulat_tapas_no_haq_kholvani_arji_gu", "ulat_tapas_no_haq_kholvani_arji_en", "ulta_tapas_no_haq_kholvani_arji", "ulta_tapas_no_haq_kholvani_arji_gu", "ulta_tapas_no_haq_kholvani_arji_en", "ulat_tapas_khol", "ulat_tapas_kholvani_arji", "samadhan_purshish", "samadhan_purshish_gu", "samadhan_purshish_en", "samadhan", "compromise_purshish", "settlement_purshish", "settlement_memo", "warrant_no_hath_bido_apvani_arji", "warrant_no_hath_bido_apvani_arji_gu", "warrant_no_hath_bido_apvani_arji_en", "warrant_hathbido", "hathbido", "direct_service", "document_exhibit_application", "document_exhibit_application_gu", "document_exhibit_application_en", "document_exhibit", "aanke_padvani_arji", "aanke_padvani_arji_gu", "aanke_padvani_arji_en", "aanke", "exhibit") or "closed_party" in ctx or "closed_party" in values or "argument_failure_reason" in ctx or "argument_failure_reason" in values or "absence_reason" in ctx or "absence_reason" in values or "dismissal_reason" in ctx or "dismissal_reason" in values or "adjournment_reason" in ctx or "adjournment_reason" in values or "fs_failure_reason" in ctx or "fs_failure_reason" in values or "urgent_reason" in ctx or "urgent_reason" in values or "warrant_date" in ctx or "warrant_date" in values or "reason_text" in ctx or "reason_text" in values)
        if tpl_id in ("vakilatnama_criminal", "vakilatnama_civil", "vakilatnama", "vakalatnama"):
            # For Vakilatnama, advocate_name is the actual advocate name (Field 1), not a designation!
            pass
        elif is_closing_or_reopen:
            ctx["advocate_name"] = default_adv_desig
        elif not client_adv or client_adv in (adv_en_profile, adv_gu_profile, "એડવોકેટ", "Advocate") or "ના એડવોકેટ" in client_adv or client_adv.startswith("Advocate for"):
            ctx["advocate_name"] = default_adv_desig
    else:
        ctx.setdefault("advocate_for_role", "")
        is_closing_or_reopen = (tpl_id in ("closing_argument_right_application", "reopen_right_to_argue_application", "exemption_arji", "exemption_arji_gu", "exemption_arji_en", "dd_karavani_arji", "dd_karavani_arji_gu", "dd_karavani_arji_en", "mudat_arji", "mudat_arji_gu", "mudat_arji_en", "fs_right_closure_application", "fs_right_closure_application_gu", "fs_right_closure_application_en", "fs_right_reopen_application", "fs_right_reopen_application_gu", "fs_right_reopen_application_en", "kam_board_par_levani_arji", "kam_board_par_levani_arji_gu", "kam_board_par_levani_arji_en", "warrant_rad_karvani_arji", "warrant_rad_karvani_arji_gu", "warrant_rad_karvani_arji_en", "ulat_tapas_no_haq_bandh_karavani_arji", "ulat_tapas_no_haq_bandh_karavani_arji_gu", "ulat_tapas_no_haq_bandh_karavani_arji_en", "ulta_tapas_no_haq_bandh_karavani_arji", "ulta_tapas_no_haq_bandh_karavani_arji_gu", "ulta_tapas_no_haq_bandh_karavani_arji_en", "ulat_tapas_no_haq_kholvani_arji", "ulat_tapas_no_haq_kholvani_arji_gu", "ulat_tapas_no_haq_kholvani_arji_en", "ulta_tapas_no_haq_kholvani_arji", "ulta_tapas_no_haq_kholvani_arji_gu", "ulta_tapas_no_haq_kholvani_arji_en", "ulat_tapas_khol", "ulat_tapas_kholvani_arji", "samadhan_purshish", "samadhan_purshish_gu", "samadhan_purshish_en", "samadhan", "compromise_purshish", "settlement_purshish", "settlement_memo", "warrant_no_hath_bido_apvani_arji", "warrant_no_hath_bido_apvani_arji_gu", "warrant_no_hath_bido_apvani_arji_en", "warrant_hathbido", "hathbido", "direct_service", "document_exhibit_application", "document_exhibit_application_gu", "document_exhibit_application_en", "document_exhibit", "aanke_padvani_arji", "aanke_padvani_arji_gu", "aanke_padvani_arji_en", "aanke", "exhibit") or "closed_party" in ctx or "closed_party" in values or "argument_failure_reason" in ctx or "argument_failure_reason" in values or "absence_reason" in ctx or "absence_reason" in values or "dismissal_reason" in ctx or "dismissal_reason" in values or "adjournment_reason" in ctx or "adjournment_reason" in values or "fs_failure_reason" in ctx or "fs_failure_reason" in values or "urgent_reason" in ctx or "urgent_reason" in values or "warrant_date" in ctx or "warrant_date" in values or "reason_text" in ctx or "reason_text" in values)
        if is_closing_or_reopen:
            if not values.get("advocate_name") or values.get("advocate_name") in (adv_en_profile, adv_gu_profile, "એડવોકેટ", "Advocate"):
                ctx["advocate_name"] = ""

    # Closing Argument Right Application: closed_party role auto-flow
    raw_closed = ctx.get("closed_party")
    if raw_closed:
        if raw_closed == "party_1":
            target_closed = ctx.get("party_1_role") or ("વાદી" if language == "gu" else "Plaintiff")
        elif raw_closed == "party_2":
            target_closed = ctx.get("party_2_role") or ("આરોપી" if language == "gu" else "Accused")
        else:
            target_closed = raw_closed
        ctx["closed_party_role"] = resolve_party_role_label(target_closed, language)
    else:
        if ctx.get("party_2_role") and ctx.get("advocate_for") in ("party_1", ctx.get("party_1_role")):
            ctx["closed_party_role"] = resolve_party_role_label(ctx.get("party_2_role"), language)
        elif ctx.get("party_1_role") and ctx.get("advocate_for") in ("party_2", ctx.get("party_2_role")):
            ctx["closed_party_role"] = resolve_party_role_label(ctx.get("party_1_role"), language)
        else:
            ctx.setdefault("closed_party_role", "")

    # Reopen Right to Argue Application: Taluka/Mukam & argument_failure_reason resolution
    is_reopen_app = (tpl_id in ("reopen_right_to_argue_application", "reopen_right_to_argue_application_gu", "reopen_right_to_argue_application_en") or "argument_failure_reason" in ctx or "argument_failure_reason" in values)
    if is_reopen_app:
        ctx["district"] = _dist or ""
        ctx["place"] = _dist or ""
        ctx["taluka_place"] = _dist or ""

    raw_reason = str(ctx.get("argument_failure_reason") or "").strip()
    custom_reason = str(ctx.get("argument_failure_reason_custom") or ctx.get("argument_failure_reason_other") or "").strip()
    if raw_reason in ("અન્ય", "other", "Other"):
        ctx["argument_failure_reason"] = custom_reason if custom_reason else ("અન્ય" if language == "gu" else "Other")
    elif not raw_reason and custom_reason:
        ctx["argument_failure_reason"] = custom_reason
    else:
        ctx["argument_failure_reason"] = raw_reason

    # Language-aware reason translation for English (Reopen Right to Argue)
    if language == "en":
        reason_map_en = {
            "દલીલો તૈયાર ન હોવાના": "arguments were not prepared",
            "દલીલો તૈયાર ન હોવાના / અમો માંદગીના કારણોસર આપ નામદાર કોર્ટમાં આવી શકીએ તેમ ન હતા, જે": "arguments were not prepared / we could not attend this Hon'ble Court due to illness, which",
            "અમો માંદગીના કારણોસર આપ નામદાર કોર્ટમાં આવી શકીએ તેમ ન હતા, જે": "we could not attend this Hon'ble Court due to illness, which",
            "અમો સામાજીક કામે રોકાયેલ હોવાના કારણોસર આપ નામદાર કોર્ટમા આવી શકીએ તેમ ન હતા, જે": "we could not attend this Hon'ble Court due to social commitments, which",
            "આરોપીના સગા ગુજરી ગયેલ, જે": "a relative of the accused passed away, which",
            "આરોપીને વ્યવસાયના કામ અર્થે વિદેશ જવાનુ થયેલ, જે": "the accused had to travel abroad for business, which",
            "આરોપી બીજા ગુન્હાના કામ અર્થે જેલમાં હોય, જે": "the accused is in jail in connection with another offense, which",
            "અન્ય": "Other",
            "Arguments not prepared": "arguments were not prepared",
            "We could not attend this Hon'ble Court due to illness, which": "we could not attend this Hon'ble Court due to illness, which",
            "We could not attend this Hon'ble Court due to social commitments, which": "we could not attend this Hon'ble Court due to social commitments, which",
            "Accused's relative passed away, which": "a relative of the accused passed away, which",
            "Accused had to travel abroad for business, which": "the accused had to travel abroad for business, which",
            "Accused is in jail in connection with another offense, which": "the accused is in jail in connection with another offense, which",
            "Other": "Other",
        }
        _arg_r = ctx.get("argument_failure_reason")
        if _arg_r:
            _mapped_arg = reason_map_en.get(_arg_r) or reason_map_en.get(f"{_arg_r}, which")
            if _mapped_arg:
                ctx["argument_failure_reason"] = _mapped_arg

    # FS Right Reopen Application (એફ.એસ.નો હક ફરીથી ખોલવાની અરજી / Application for Reopening Further Statement (F.S.) Right)
    is_fs_reopen_app = (tpl_id in ("fs_right_reopen_application", "fs_right_reopen_application_gu", "fs_right_reopen_application_en") or "fs_failure_reason" in ctx or "fs_failure_reason" in values)
    if is_fs_reopen_app:
        if _tal and _dist:
            ctx["place"] = f"{_tal}, {_dist}"
            ctx["taluka_place"] = f"{_tal}, {_dist}"
        elif _dist:
            ctx["place"] = _dist
            ctx["taluka_place"] = _dist
        elif _tal:
            ctx["place"] = _tal
            ctx["taluka_place"] = _tal
        else:
            ctx["place"] = ""
            ctx["taluka_place"] = ""

        raw_fs_reason = str(ctx.get("fs_failure_reason") or "").strip()
        custom_fs_reason = str(ctx.get("fs_failure_reason_custom") or ctx.get("fs_failure_reason_other") or "").strip()
        if raw_fs_reason in ("અન્ય", "other", "Other"):
            ctx["fs_failure_reason"] = custom_fs_reason if custom_fs_reason else ("અન્ય" if language == "gu" else "Other")
        elif not raw_fs_reason and custom_fs_reason:
            ctx["fs_failure_reason"] = custom_fs_reason
        else:
            ctx["fs_failure_reason"] = raw_fs_reason
            ctx["fs_failure_reason_custom"] = ""
            ctx["fs_failure_reason_other"] = ""

        if language == "en":
            fs_reason_map_en = {
                "અમો માંદગીના કારણોસર આપ નામદાર કોર્ટમાં આવી શકીએ તેમ ન હતા, જે": "we could not attend this Hon'ble Court due to illness, which",
                "અમો સામાજીક કામે રોકાયેલ હોવાના કારણોસર આપ નામદાર કોર્ટમાં આવી શકીએ તેમ ન હતા, જે": "we could not attend this Hon'ble Court due to social commitments, which",
                "આરોપીના સગા ગુજરી ગયેલ, જે": "a relative of the accused passed away, which",
                "અમો આર્થિક કામ અર્થે બહારગામ ગયેલ, જે": "we had gone out of town for business, which",
                "આરોપી બીજા ગુન્હાના કામ અર્થે જેલમાં હોય, જે": "the accused is in jail in connection with another offense, which",
                "અન્ય": "other reasons",
                "Other": "other reasons",
                "We could not attend this Hon'ble Court due to illness, which": "we could not attend this Hon'ble Court due to illness, which",
                "We could not attend this Hon'ble Court due to social commitments, which": "we could not attend this Hon'ble Court due to social commitments, which",
                "A relative of the accused passed away, which": "a relative of the accused passed away, which",
                "We had gone out of town for business, which": "we had gone out of town for business, which",
                "The accused is in jail in connection with another offense, which": "the accused is in jail in connection with another offense, which",
            }
            _fs_r = ctx.get("fs_failure_reason")
            if _fs_r:
                _mapped_fs = fs_reason_map_en.get(_fs_r) or fs_reason_map_en.get(f"{_fs_r}, which")
                if _mapped_fs:
                    ctx["fs_failure_reason"] = _mapped_fs

        if language == "gu":
            eff_adv_role = ctx.get("advocate_for_role") or ctx.get("advocate_for")
            if eff_adv_role in ("આરોપી", "accused", "Accused") or ctx.get("advocate_name") in ("આરોપી ના એડવોકેટ", "આરોપીના એડવોકેટ"):
                ctx["advocate_name"] = "આરોપીના"

    # Exemption Application (હાજરી મુક્તિ આપવા બાબત... (એક્ઝામ્પ્શન રીપોર્ટ))
    is_exemption_app = (tpl_id in ("exemption_arji", "exemption_arji_gu", "exemption_arji_en", "exemption_application", "exemption_appearance") or ("absence_reason" in ctx and tpl_id not in ("warrant_rad_karvani_arji", "warrant_rad_karvani_arji_gu", "warrant_rad_karvani_arji_en") and "warrant_date" not in ctx and "warrant_date" not in values))
    if is_exemption_app:
        if _tal and _dist:
            ctx["place"] = f"{_tal}, {_dist}"
            ctx["taluka_place"] = f"{_tal}, {_dist}"
        elif _dist:
            ctx["place"] = _dist
            ctx["taluka_place"] = _dist
        elif _tal:
            ctx["place"] = _tal
            ctx["taluka_place"] = _tal
        else:
            ctx["place"] = ""
            ctx["taluka_place"] = ""

        raw_abs_reason = str(ctx.get("absence_reason") or "").strip()
        custom_abs_reason = str(ctx.get("absence_reason_custom") or ctx.get("absence_reason_other") or "").strip()
        if raw_abs_reason in ("અન્ય", "other", "Other"):
            ctx["absence_reason"] = custom_abs_reason if custom_abs_reason else ("અન્ય" if language == "gu" else "Other")
        elif not raw_abs_reason and custom_abs_reason:
            ctx["absence_reason"] = custom_abs_reason
        else:
            ctx["absence_reason"] = raw_abs_reason

        if language == "en":
            abs_reason_map_en = {
                "અનિવાર્ય સંજોગોના": "unavoidable circumstances",
                "બહારગામ ગયેલ હોવાના": "being out of station",
                "માંદગીના": "illness",
                "સામાજીક કાર્યોમા રોકાયેલ હોવાના": "social commitments",
                "બીજી કોર્ટમા પણ મુદ્દત હોય જેથી બીજી કોર્ટમા ગયેલ હોવાના": "having a hearing in another court and having attended that court",
                "અન્ય": "other reasons",
                "Unavoidable circumstances": "unavoidable circumstances",
                "Being out of station": "being out of station",
                "Illness": "illness",
                "Social commitments": "social commitments",
                "Having a hearing in another court and attended that court": "having a hearing in another court and having attended that court",
                "Other": "other reasons",
            }
            if ctx.get("absence_reason") in abs_reason_map_en:
                ctx["absence_reason"] = abs_reason_map_en[ctx["absence_reason"]]

    # DD Application (DD કરાવવાની અરજી / Application for Dismissal of Case)
    is_dd_app = (tpl_id in ("dd_karavani_arji", "dd_karavani_arji_gu", "dd_karavani_arji_en") or "dismissal_reason" in ctx or "dismissal_reason" in values)
    if is_dd_app:
        if _tal and _dist:
            ctx["place"] = f"{_tal}, {_dist}"
            ctx["taluka_place"] = f"{_tal}, {_dist}"
        elif _dist:
            ctx["place"] = _dist
            ctx["taluka_place"] = _dist
        elif _tal:
            ctx["place"] = _tal
            ctx["taluka_place"] = _tal
        else:
            ctx["place"] = ""
            ctx["taluka_place"] = ""

        raw_dd_reason = str(ctx.get("dismissal_reason") or "").strip()
        custom_dd_reason = str(ctx.get("dismissal_reason_custom") or ctx.get("dismissal_reason_other") or "").strip()
        if raw_dd_reason in ("અન્ય", "other", "Other"):
            ctx["dismissal_reason"] = custom_dd_reason if custom_dd_reason else ("અન્ય" if language == "gu" else "Other")
        elif not raw_dd_reason and custom_dd_reason:
            ctx["dismissal_reason"] = custom_dd_reason
        else:
            ctx["dismissal_reason"] = raw_dd_reason
            ctx["dismissal_reason_custom"] = ""
            ctx["dismissal_reason_other"] = ""

        if language == "en":
            dd_reason_map_en = {
                "ફરીયાદી આપ નામદાર કોર્ટ સમક્ષ હાજર રહેતા નથી તેમજ તેમના તરફે કોઈ વકીલશ્રી હાજર રહેતા નથી": "the complainant does not remain present before this Hon'ble Court nor does any advocate appear on their behalf",
                "પક્ષકારો વચ્ચે સમાધાન થઈ ગયેલ હોય": "a settlement has been arrived at between the parties",
                "ફરિયાદી સમાધાન કરવા માંગતા હોય": "the complainant desires to settle the matter",
                "હવે કોઈ તકરાર બાકી રહેલ ન હોય": "no dispute now remains between the parties",
                "અન્ય": "other reasons",
                "The complainant does not remain present before this Hon'ble Court nor does any advocate appear on their behalf": "the complainant does not remain present before this Hon'ble Court nor does any advocate appear on their behalf",
                "A settlement has been arrived at between the parties": "a settlement has been arrived at between the parties",
                "The complainant desires to settle the matter": "the complainant desires to settle the matter",
                "No dispute now remains between the parties": "no dispute now remains between the parties",
                "Other": "other reasons",
            }
            if ctx.get("dismissal_reason") in dd_reason_map_en:
                ctx["dismissal_reason"] = dd_reason_map_en[ctx["dismissal_reason"]]

        raw_disinterested_party = ctx.get("disinterested_party") or ctx.get("disinterested_party_role") or values.get("disinterested_party") or values.get("disinterested_party_role")
        if language == "en":
            dp_en_map = {
                "ફરિયાદી": "the Complainant",
                "ફરીયાદી": "the Complainant",
                "complainant": "the Complainant",
                "the Complainant": "the Complainant",
                "the complainant": "the Complainant",
                "અરજદાર": "the Applicant",
                "applicant": "the Applicant",
                "the Applicant": "the Applicant",
                "the applicant": "the Applicant",
                "વાદી": "the Plaintiff",
                "plaintiff": "the Plaintiff",
                "the Plaintiff": "the Plaintiff",
                "the plaintiff": "the Plaintiff",
                "આરોપી": "the Accused",
                "accused": "the Accused",
                "the Accused": "the Accused",
                "the accused": "the Accused",
                "સામાવાળા": "the Opponent",
                "સામેવાળા": "the Opponent",
                "opponent": "the Opponent",
                "the Opponent": "the Opponent",
                "the opponent": "the Opponent",
                "પ્રતિવાદી": "the Defendant",
                "defendant": "the Defendant",
                "the Defendant": "the Defendant",
                "the defendant": "the Defendant",
            }
            resolved_party = dp_en_map.get(str(raw_disinterested_party).strip()) if raw_disinterested_party else None
            if not resolved_party:
                resolved_party = "the Complainant"
        else:
            dp_gu_map = {
                "complainant": "ફરિયાદી",
                "the complainant": "ફરિયાદી",
                "applicant": "અરજદાર",
                "the applicant": "અરજદાર",
                "plaintiff": "વાદી",
                "the plaintiff": "વાદી",
                "accused": "આરોપી",
                "the accused": "આરોપી",
                "opponent": "સામાવાળા",
                "the opponent": "સામાવાળા",
                "defendant": "પ્રતિવાદી",
                "the defendant": "પ્રતિવાદી",
            }
            if raw_disinterested_party:
                s = str(raw_disinterested_party).strip()
                resolved_party = dp_gu_map.get(s.lower(), s)
            else:
                resolved_party = "ફરિયાદી"
        ctx["disinterested_party"] = resolved_party
        ctx["disinterested_party_role"] = resolved_party

    # Mudat Application (મુદત અરજી / Application for Adjournment)
    is_mudat_app = (tpl_id in ("mudat_arji", "mudat_arji_gu", "mudat_arji_en") or "adjournment_reason" in ctx or "adjournment_reason" in values)
    if is_mudat_app:
        if _tal and _dist:
            ctx["place"] = f"{_tal}, {_dist}"
            ctx["taluka_place"] = f"{_tal}, {_dist}"
        elif _dist:
            ctx["place"] = _dist
            ctx["taluka_place"] = _dist
        elif _tal:
            ctx["place"] = _tal
            ctx["taluka_place"] = _tal
        else:
            ctx["place"] = ""
            ctx["taluka_place"] = ""

        raw_mudat_reason = str(ctx.get("adjournment_reason") or "").strip()
        custom_mudat_reason = str(ctx.get("other_adjournment_reason") or ctx.get("adjournment_reason_custom") or ctx.get("adjournment_reason_other") or "").strip()
        if raw_mudat_reason in ("અન્ય", "other", "Other"):
            ctx["adjournment_reason"] = custom_mudat_reason if custom_mudat_reason else ("અન્ય" if language == "gu" else "Other")
        elif not raw_mudat_reason and custom_mudat_reason:
            ctx["adjournment_reason"] = custom_mudat_reason
        else:
            ctx["adjournment_reason"] = raw_mudat_reason
            ctx["other_adjournment_reason"] = ""
            ctx["adjournment_reason_custom"] = ""
            ctx["adjournment_reason_other"] = ""

        if language == "en":
            mudat_reason_map_en = {
                "અનિવાર્ય સંજોગોના": "unavoidable circumstances",
                "પુરાવા તૈયાર કરવાના બાકી હોવાના": "evidence is yet to be prepared",
                "કેસ વિશે પુરતો અભ્યાસ કરવાનો બાકી હોવાના": "adequate study of the case is yet to be completed",
                "બહારગામ ગયેલ હોવાના": "having gone out of town",
                "માંદગીના": "illness",
                "સામાજીક કાર્યોમા રોકાયેલ હોવાના": "being engaged in social commitments",
                "બીજી કોર્ટમાં રોકાયેલ હોવાના": "being engaged in another court",
                "અન્ય": "other reasons",
                "Unavoidable circumstances": "unavoidable circumstances",
                "Evidence is yet to be prepared": "evidence is yet to be prepared",
                "Adequate study of the case is yet to be completed": "adequate study of the case is yet to be completed",
                "Having gone out of town": "having gone out of town",
                "Illness": "illness",
                "Being engaged in social commitments": "being engaged in social commitments",
                "Being engaged in another court": "being engaged in another court",
                "Other": "other reasons",
            }
            if ctx.get("adjournment_reason") in mudat_reason_map_en:
                ctx["adjournment_reason"] = mudat_reason_map_en[ctx["adjournment_reason"]]

    # Kam Board Par Levani Arji (કામ બોર્ડ પર લેવા બાબત / Application for Taking the Matter on Board)
    is_kam_board_app = (tpl_id in ("kam_board_par_levani_arji", "kam_board_par_levani_arji_gu", "kam_board_par_levani_arji_en") or "urgent_reason" in ctx or "urgent_reason" in values)
    if is_kam_board_app:
        if _tal and _dist:
            ctx["place"] = f"{_tal}, {_dist}"
            ctx["taluka_place"] = f"{_tal}, {_dist}"
        elif _dist:
            ctx["place"] = _dist
            ctx["taluka_place"] = _dist
        elif _tal:
            ctx["place"] = _tal
            ctx["taluka_place"] = _tal
        else:
            ctx["place"] = ""
            ctx["taluka_place"] = ""

        # Format scheduled_date if YYYY-MM-DD
        _sch = ctx.get("scheduled_date")
        if isinstance(_sch, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", _sch):
            ctx["scheduled_date"] = f"{_sch[8:10]}/{_sch[5:7]}/{_sch[0:4]}"

        raw_kb_reason = str(ctx.get("urgent_reason") or "").strip()
        custom_kb_reason = str(ctx.get("urgent_reason_custom") or ctx.get("urgent_reason_other") or "").strip()
        if raw_kb_reason in ("અન્ય", "other", "Other"):
            ctx["urgent_reason"] = custom_kb_reason if custom_kb_reason else ("અન્ય" if language == "gu" else "Other")
        elif not raw_kb_reason and custom_kb_reason:
            ctx["urgent_reason"] = custom_kb_reason
        else:
            ctx["urgent_reason"] = raw_kb_reason
            ctx["urgent_reason_custom"] = ""
            ctx["urgent_reason_other"] = ""

        if language == "en":
            urgent_reason_map_en = {
                "વોરંટ રદ કરાવવાનો હોય": "a warrant is required to be cancelled",
                "જામીન રજૂ કરવાના હોય": "bail is required to be submitted",
                "હુકમ કરાવવાનો હોય": "an order is required to be passed",
                "અન્ય": "other reasons",
                "Other": "other reasons",
                "A warrant is required to be cancelled": "a warrant is required to be cancelled",
                "Bail is required to be submitted": "bail is required to be submitted",
                "An order is required to be passed": "an order is required to be passed",
            }
            if ctx.get("urgent_reason") in urgent_reason_map_en:
                ctx["urgent_reason"] = urgent_reason_map_en[ctx["urgent_reason"]]

    # Warrant Rad Karvani Arji (વોરંટ રદ કરાવવા બાબત / Application for Cancellation of Warrant)
    is_warrant_rad_app = (tpl_id in ("warrant_rad_karvani_arji", "warrant_rad_karvani_arji_gu", "warrant_rad_karvani_arji_en") or "warrant_date" in ctx or "warrant_date" in values)
    if is_warrant_rad_app:
        if _tal and _dist:
            ctx["place"] = f"{_tal}, {_dist}"
            ctx["taluka_place"] = f"{_tal}, {_dist}"
        elif _dist:
            ctx["place"] = _dist
            ctx["taluka_place"] = _dist
        elif _tal:
            ctx["place"] = _tal
            ctx["taluka_place"] = _tal
        else:
            ctx["place"] = ""
            ctx["taluka_place"] = ""

        # Format warrant_date if YYYY-MM-DD
        _wd = ctx.get("warrant_date") or ctx.get("scheduled_date")
        if isinstance(_wd, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", _wd):
            _wd_formatted = f"{_wd[8:10]}/{_wd[5:7]}/{_wd[0:4]}"
            ctx["warrant_date"] = _wd_formatted
            ctx["scheduled_date"] = _wd_formatted
        elif _wd:
            ctx["warrant_date"] = str(_wd)
            ctx["scheduled_date"] = str(_wd)

        raw_warrant_reason = str(ctx.get("absence_reason") or "").strip()
        custom_warrant_reason = str(ctx.get("absence_reason_custom") or ctx.get("absence_reason_other") or "").strip()
        if raw_warrant_reason in ("અન્ય", "other", "Other"):
            ctx["absence_reason"] = custom_warrant_reason if custom_warrant_reason else ("અન્ય" if language == "gu" else "other")
        elif not raw_warrant_reason and custom_warrant_reason:
            ctx["absence_reason"] = custom_warrant_reason
        else:
            ctx["absence_reason"] = raw_warrant_reason
            ctx["absence_reason_custom"] = ""
            ctx["absence_reason_other"] = ""

        if language == "gu":
            warrant_reason_map_gu = {
                "અભ્યાસ અર્થે બહારગામ ગયેલ હોઈ": "અભ્યાસ અર્થે બહારગામ ગયેલ હોવાના",
                "વ્યવસાય અર્થે બહારગામ ગયેલ હોઈ": "વ્યવસાય અર્થે બહારગામ ગયેલ હોવાના",
                "સામાજીક કામમાં રોકાયેલ હોઈ": "સામાજીક કામમાં રોકાયેલ હોવાના",
                "સામાજિક કામમાં રોકાયેલ હોઈ": "સામાજીક કામમાં રોકાયેલ હોવાના",
                "અમોના સગામાં અવસાન થયેલ હોઈ": "સગા-સબંધીમાં કોઈ સગાનું અવસાન થયેલ હોવાના",
                "અમોના સગાનું અવસાન થયેલ હોવાના": "સગા-સબંધીમાં કોઈ સગાનું અવસાન થયેલ હોવાના",
                # Intermediate mappings
                "અભ્યાસ અર્થે બહારગામ ગયેલ હોવાના કારણોસર": "અભ્યાસ અર્થે બહારગામ ગયેલ હોવાના",
                "માંદગીના કારણોસર": "માંદગીના",
                "વ્યવસાય અર્થે બહારગામ ગયેલ હોવાના કારણોસર": "વ્યવસાય અર્થે બહારગામ ગયેલ હોવાના",
                "સામાજિક કામમાં રોકાયેલ હોવાના કારણોસર": "સામાજીક કામમાં રોકાયેલ હોવાના",
                "સામાજીક કામમાં રોકાયેલ હોવાના કારણોસર": "સામાજીક કામમાં રોકાયેલ હોવાના",
                "અમોના સગાનું અવસાન થયેલ હોવાના કારણોસર": "સગા-સબંધીમાં કોઈ સગાનું અવસાન થયેલ હોવાના",
                "સગા-સબંધીમાં કોઈ સગાનું અવસાન થયેલ હોવાના કારણોસર": "સગા-સબંધીમાં કોઈ સગાનું અવસાન થયેલ હોવાના",
            }
            if ctx.get("absence_reason") in warrant_reason_map_gu:
                ctx["absence_reason"] = warrant_reason_map_gu[ctx["absence_reason"]]

        # Accused role designation in paragraph: party_2_role or accused
        p2_role = str(ctx.get("party_2_role") or "").strip()
        ctx["accused_name_role"] = p2_role if p2_role else ("આરોપી" if language == "gu" else "Accused")

        # Advocate designation: support 6 direct party roles and party_1/party_2 references
        adv_for = str(ctx.get("advocate_for") or "").strip()
        if adv_for in ("આરોપી", "સામાવાળા", "પ્રતિવાદી", "ફરીયાદી", "અરજદાર", "વાદી"):
            adv_role = resolve_party_role_label(adv_for, language)
        elif adv_for in ("accused", "opponent", "defendant", "complainant", "applicant", "plaintiff", "Accused", "Opponent", "Defendant", "Complainant", "Applicant", "Plaintiff"):
            adv_role = resolve_party_role_label(adv_for, language)
        elif adv_for == "party_1":
            adv_role = resolve_party_role_label(str(ctx.get("party_1_role") or "ફરીયાદી").strip(), language)
        elif adv_for == "party_2":
            adv_role = resolve_party_role_label(str(ctx.get("party_2_role") or "આરોપી").strip(), language)
        else:
            adv_role = str(ctx.get("advocate_for_role") or "").strip()
            if not adv_role:
                adv_role = resolve_party_role_label(adv_for, language) if adv_for else resolve_party_role_label(str(ctx.get("party_2_role") or "આરોપી").strip(), language)
            else:
                adv_role = resolve_party_role_label(adv_role, language)

        ctx["advocate_for_role"] = adv_role

        if language == "gu":
            ctx["advocate_name"] = f"{adv_role} ના એડવોકેટ"
        else:
            ctx["advocate_name"] = f"Advocate for {adv_role}"

        if language == "en":
            warrant_reason_map_en = {
                # New Gujarati options
                "અભ્યાસ અર્થે બહારગામ ગયેલ હોવાના": "having gone out of station for studies",
                "માંદગીના": "illness",
                "વ્યવસાય અર્થે બહારગામ ગયેલ હોવાના": "having gone out of station for business / occupation",
                "સામાજીક કામમાં રોકાયેલ હોવાના": "being engaged in social work",
                "સામાજિક કામમાં રોકાયેલ હોવાના": "being engaged in social work",
                "સગા-સબંધીમાં કોઈ સગાનું અવસાન થયેલ હોવાના": "demise of a relative",
                # Legacy Gujarati options
                "અભ્યાસ અર્થે બહારગામ ગયેલ હોઈ": "having gone out of station for studies",
                "વ્યવસાય અર્થે બહારગામ ગયેલ હોઈ": "having gone out of station for business / occupation",
                "સામાજીક કામમાં રોકાયેલ હોઈ": "being engaged in social work",
                "અમોના સગામાં અવસાન થયેલ હોઈ": "demise of a relative",
                "અમોના સગાનું અવસાન થયેલ હોવાના": "demise of a relative",
                # Intermediate options with કારણોસર
                "અભ્યાસ અર્થે બહારગામ ગયેલ હોવાના કારણોસર": "having gone out of station for studies",
                "માંદગીના કારણોસર": "illness",
                "વ્યવસાય અર્થે બહારગામ ગયેલ હોવાના કારણોસર": "having gone out of station for business / occupation",
                "સામાજિક કામમાં રોકાયેલ હોવાના કારણોસર": "being engaged in social work",
                "સામાજીક કામમાં રોકાયેલ હોવાના કારણોસર": "being engaged in social work",
                "અમોના સગાનું અવસાન થયેલ હોવાના કારણોસર": "demise of a relative",
                "સગા-સબંધીમાં કોઈ સગાનું અવસાન થયેલ હોવાના કારણોસર": "demise of a relative",
                # English strings
                "અન્ય": "other",
                "Other": "other",
                "other": "other",
                "Went out of station for studies": "having gone out of station for studies",
                "Due to illness": "illness",
                "Illness": "illness",
                "illness": "illness",
                "Went out of station for business / occupation": "having gone out of station for business / occupation",
                "Engaged in social work": "being engaged in social work",
                "Due to demise of a relative": "demise of a relative",
            }
            if ctx.get("absence_reason") in warrant_reason_map_en:
                ctx["absence_reason"] = warrant_reason_map_en[ctx["absence_reason"]]

    # Ulta Tapas No Haq Bandh Karavani Arji (ઉલટ તપાસનો હક બંધ કરવા બાબત)
    is_ulat_tapas_app = (tpl_id in ("ulat_tapas_no_haq_bandh_karavani_arji", "ulat_tapas_no_haq_bandh_karavani_arji_gu", "ulat_tapas_no_haq_bandh_karavani_arji_en", "ulta_tapas_no_haq_bandh_karavani_arji", "ulta_tapas_no_haq_bandh_karavani_arji_gu", "ulta_tapas_no_haq_bandh_karavani_arji_en"))
    if is_ulat_tapas_app:
        if _tal and _dist:
            ctx["place"] = f"{_tal}, {_dist}"
            ctx["taluka_place"] = f"{_tal}, {_dist}"
        elif _dist:
            ctx["place"] = _dist
            ctx["taluka_place"] = _dist
        elif _tal:
            ctx["place"] = _tal
            ctx["taluka_place"] = _tal
        else:
            ctx["place"] = ""
            ctx["taluka_place"] = ""

        adv_for = str(ctx.get("advocate_for") or "").strip()
        if adv_for in ("ફરીયાદી", "અરજદાર", "વાદી", "આરોપી", "સામાવાળા", "પ્રતિવાદી"):
            adv_role = resolve_party_role_label(adv_for, language)
        elif adv_for in ("complainant", "applicant", "plaintiff", "accused", "opponent", "defendant", "Complainant", "Applicant", "Plaintiff", "Accused", "Opponent", "Defendant"):
            adv_role = resolve_party_role_label(adv_for, language)
        elif adv_for == "party_1":
            adv_role = resolve_party_role_label(str(ctx.get("party_1_role") or "ફરીયાદી").strip(), language)
        elif adv_for == "party_2":
            adv_role = resolve_party_role_label(str(ctx.get("party_2_role") or "આરોપી").strip(), language)
        else:
            adv_role = str(ctx.get("advocate_for_role") or "").strip()
            if not adv_role:
                adv_role = resolve_party_role_label(adv_for, language) if adv_for else resolve_party_role_label(str(ctx.get("party_1_role") or "ફરીયાદી").strip(), language)
            else:
                adv_role = resolve_party_role_label(adv_role, language)

        ctx["advocate_for_role"] = adv_role
        if language == "gu":
            ctx["advocate_name"] = f"{adv_role} ના એડવોકેટ"
        else:
            ctx["advocate_name"] = f"Advocate for {adv_role}"

        raw_closed = str(ctx.get("closed_party") or "").strip()
        if raw_closed in ("આરોપી", "સામાવાળા", "પ્રતિવાદી", "ફરીયાદી", "અરજદાર", "વાદી"):
            closed_role = resolve_party_role_label(raw_closed, language)
        elif raw_closed in ("accused", "opponent", "defendant", "complainant", "applicant", "plaintiff", "Accused", "Opponent", "Defendant", "Complainant", "Applicant", "Plaintiff"):
            closed_role = resolve_party_role_label(raw_closed, language)
        elif raw_closed == "party_1":
            closed_role = resolve_party_role_label(str(ctx.get("party_1_role") or "વાદી").strip(), language)
        elif raw_closed == "party_2":
            closed_role = resolve_party_role_label(str(ctx.get("party_2_role") or "આરોપી").strip(), language)
        else:
            closed_role = str(ctx.get("closed_party_role") or "").strip()
            if not closed_role:
                closed_role = resolve_party_role_label(raw_closed, language) if raw_closed else resolve_party_role_label(str(ctx.get("party_2_role") or "આરોપી").strip(), language)
            else:
                closed_role = resolve_party_role_label(closed_role, language)

        ctx["closed_party_role"] = closed_role

    # Ulta Tapas No Haq Kholvani Arji (ઉલટ તપાસનો હક ફરીથી ખોલી આપવા બાબત)
    is_ulat_tapas_khol_app = (tpl_id in (
        "ulat_tapas_no_haq_kholvani_arji",
        "ulat_tapas_no_haq_kholvani_arji_gu",
        "ulat_tapas_no_haq_kholvani_arji_en",
        "ulta_tapas_no_haq_kholvani_arji",
        "ulta_tapas_no_haq_kholvani_arji_gu",
        "ulta_tapas_no_haq_kholvani_arji_en",
        "ulat_tapas_khol",
        "ulat_tapas_kholvani_arji",
    ))
    if is_ulat_tapas_khol_app:
        if _tal and _dist:
            ctx["place"] = f"{_tal}, {_dist}"
            ctx["taluka_place"] = f"{_tal}, {_dist}"
        elif _dist:
            ctx["place"] = _dist
            ctx["taluka_place"] = _dist
        elif _tal:
            ctx["place"] = _tal
            ctx["taluka_place"] = _tal
        else:
            ctx["place"] = ""
            ctx["taluka_place"] = ""

        adv_for = str(ctx.get("advocate_for") or "").strip()
        if adv_for in ("આરોપી", "સામાવાળા", "પ્રતિવાદી", "ફરીયાદી", "અરજદાર", "વાદી"):
            adv_role = resolve_party_role_label(adv_for, language)
        elif adv_for in ("accused", "opponent", "defendant", "complainant", "applicant", "plaintiff", "Accused", "Opponent", "Defendant", "Complainant", "Applicant", "Plaintiff"):
            adv_role = resolve_party_role_label(adv_for, language)
        elif adv_for == "party_1":
            adv_role = resolve_party_role_label(str(ctx.get("party_1_role") or "ફરીયાદી").strip(), language)
        elif adv_for == "party_2":
            adv_role = resolve_party_role_label(str(ctx.get("party_2_role") or "આરોપી").strip(), language)
        else:
            adv_role = str(ctx.get("advocate_for_role") or "").strip()
            if not adv_role:
                adv_role = resolve_party_role_label(adv_for, language) if adv_for else resolve_party_role_label(str(ctx.get("party_2_role") or "આરોપી").strip(), language)
            else:
                adv_role = resolve_party_role_label(adv_role, language)

        ctx["advocate_for_role"] = adv_role
        if language == "gu":
            ctx["advocate_name"] = f"{adv_role} ના એડવોકેટ"
        else:
            ctx["advocate_name"] = f"Advocate for {adv_role}"

        raw_reason = str(ctx.get("reason") or ctx.get("reopen_reason") or "").strip()
        custom_reason = str(ctx.get("custom_reason") or ctx.get("reopen_reason_other") or "").strip()

        if raw_reason == "અન્ય" or raw_reason.lower() == "other":
            reason_text = custom_reason
        elif raw_reason:
            reason_text = raw_reason
        elif custom_reason:
            reason_text = custom_reason
        else:
            reason_text = "માંદગીના કારણોસર આપ નામદાર કોર્ટમાં આવી શકીએ તેમ ન હતા, જે" if language == "gu" else "we could not attend this Hon'ble Court due to illness, for which"

        if language == "en":
            reason_en_map = {
                "માંદગીના કારણોસર આપ નામદાર કોર્ટમાં આવી શકીએ તેમ ન હતા, જે": "we could not attend this Hon'ble Court due to illness, for which",
                "સામાજીક કામે રોકાયેલ હોવાના કારણોસર આપ નામદાર કોર્ટમાં આવી શકીએ તેમ ન હતા, જે": "we could not attend this Hon'ble Court due to being engaged in social work, for which",
                "ના સગા ગુજરી ગયેલ જેથી અમો આપ નામદાર કોર્ટમાં આવી શકીએ તેમ ન હતા, જે": "due to the demise of a relative we could not attend this Hon'ble Court, for which",
                "આર્થિક કામ અર્થે બહારગામ ગયેલ હતા, જે": "having gone out of station for financial / business work, for which",
                "માંદગીના કારણોસર": "we could not attend this Hon'ble Court due to illness, for which",
                "સામાજીક કામે રોકાયેલ હોવાના કારણોસર": "we could not attend this Hon'ble Court due to being engaged in social work, for which",
                "સગા ગુજરી ગયેલ હોવાથી": "due to the demise of a relative we could not attend this Hon'ble Court, for which",
                "આર્થિક કામ અર્થે બહારગામ ગયેલ હોવાથી": "having gone out of station for financial / business work, for which",
                "illness": "illness",
                "Due to illness": "illness",
                "Being engaged in social work": "being engaged in social work",
                "Due to demise of a relative": "demise of a relative",
                "Gone out of station for financial / business work": "traveling out of station for business work",
            }
            reason_text = reason_en_map.get(reason_text, reason_text)

        ctx["reason_text"] = reason_text
        ctx["reopen_reason"] = reason_text

    # Samadhan Purshish (સમાધાન પુરસીસ)
    is_samadhan_purshish_app = (tpl_id in (
        "samadhan_purshish",
        "samadhan_purshish_gu",
        "samadhan_purshish_en",
        "samadhan",
        "compromise_purshish",
        "settlement_purshish",
        "settlement_memo",
    ))
    if is_samadhan_purshish_app:
        if _tal and _dist:
            ctx["place"] = f"{_tal}, {_dist}"
            ctx["taluka_place"] = f"{_tal}, {_dist}"
        elif _dist:
            ctx["place"] = _dist
            ctx["taluka_place"] = _dist
        elif _tal:
            ctx["place"] = _tal
            ctx["taluka_place"] = _tal
        else:
            ctx["place"] = ""
            ctx["taluka_place"] = ""

        adv_for = str(ctx.get("advocate_for") or "").strip()
        if adv_for in ("આરોપી", "સામાવાળા", "પ્રતિવાદી", "ફરીયાદી", "અરજદાર", "વાદી"):
            adv_role = resolve_party_role_label(adv_for, language)
        elif adv_for in ("accused", "opponent", "defendant", "complainant", "applicant", "plaintiff", "Accused", "Opponent", "Defendant", "Complainant", "Applicant", "Plaintiff"):
            adv_role = resolve_party_role_label(adv_for, language)
        elif adv_for == "party_1":
            adv_role = resolve_party_role_label(str(ctx.get("party_1_role") or "ફરીયાદી").strip(), language)
        elif adv_for == "party_2":
            adv_role = resolve_party_role_label(str(ctx.get("party_2_role") or "આરોપી").strip(), language)
        else:
            adv_role = str(ctx.get("advocate_for_role") or "").strip()
            if not adv_role:
                adv_role = resolve_party_role_label(adv_for, language) if adv_for else resolve_party_role_label(str(ctx.get("party_1_role") or "ફરીયાદી").strip(), language)
            else:
                adv_role = resolve_party_role_label(adv_role, language)

        ctx["advocate_for_role"] = adv_role
        if language == "gu":
            ctx["advocate_name"] = f"{adv_role} ના એડવોકેટ"
        else:
            ctx["advocate_name"] = f"Advocate for {adv_role}"

    # Warrant / Summons Hath-Bido Application (સમન્સ / વોરંટનો હાથબીડો આપવા બાબત)
    is_warrant_hath_bido_app = (tpl_id in (
        "warrant_no_hath_bido_apvani_arji",
        "warrant_no_hath_bido_apvani_arji_gu",
        "warrant_no_hath_bido_apvani_arji_en",
        "warrant_hathbido",
        "hathbido",
        "direct_service",
    ))
    if is_warrant_hath_bido_app:
        if _tal and _dist:
            ctx["place"] = f"{_tal}, {_dist}"
            ctx["taluka_place"] = f"{_tal}, {_dist}"
        elif _dist:
            ctx["place"] = _dist
            ctx["taluka_place"] = _dist
        elif _tal:
            ctx["place"] = _tal
            ctx["taluka_place"] = _tal
        else:
            ctx["place"] = ""
            ctx["taluka_place"] = ""

        raw_pt = str(ctx.get("process_type") or values.get("process_type") or "").strip()
        if raw_pt in ("વોરંટ", "warrant", "Warrant"):
            ctx["process_type"] = "વોરંટ" if language == "gu" else "Warrant"
        else:
            ctx["process_type"] = "સમન્સ" if language == "gu" else "Summons"

        raw_pp = str(ctx.get("process_person") or values.get("process_person") or "").strip()
        if raw_pp:
            ctx["process_person"] = resolve_party_role_label(raw_pp, language)
        else:
            ctx["process_person"] = "આરોપી" if language == "gu" else "Accused"

        adv_for = str(ctx.get("advocate_for") or "").strip()
        if adv_for in ("આરોપી", "સામાવાળા", "પ્રતિવાદી", "ફરીયાદી", "અરજદાર", "વાદી"):
            adv_role = resolve_party_role_label(adv_for, language)
        elif adv_for in ("accused", "opponent", "defendant", "complainant", "applicant", "plaintiff", "Accused", "Opponent", "Defendant", "Complainant", "Applicant", "Plaintiff"):
            adv_role = resolve_party_role_label(adv_for, language)
        elif adv_for == "party_1":
            adv_role = resolve_party_role_label(str(ctx.get("party_1_role") or "ફરીયાદી").strip(), language)
        elif adv_for == "party_2":
            adv_role = resolve_party_role_label(str(ctx.get("party_2_role") or "આરોપી").strip(), language)
        else:
            adv_role = str(ctx.get("advocate_for_role") or "").strip()
            if not adv_role:
                adv_role = resolve_party_role_label(adv_for, language) if adv_for else resolve_party_role_label(str(ctx.get("party_1_role") or "ફરીયાદી").strip(), language)
            else:
                adv_role = resolve_party_role_label(adv_role, language)

        ctx["advocate_for_role"] = adv_role
        if language == "gu":
            ctx["advocate_name"] = f"{adv_role} ના એડવોકેટ"
        else:
            ctx["advocate_name"] = f"Advocate for {adv_role}"

    # Document Marking Application (દસ્તાવેજને આંક પાડવા બાબત / આંક પાડવાની અરજી)
    is_doc_exhibit_app = (tpl_id in (
        "document_exhibit_application",
        "document_exhibit_application_gu",
        "document_exhibit_application_en",
        "document_exhibit",
        "aanke_padvani_arji",
        "aanke_padvani_arji_gu",
        "aanke_padvani_arji_en",
        "aanke",
        "exhibit",
    ))
    if is_doc_exhibit_app:
        if _tal and _dist:
            ctx["place"] = f"{_tal}, {_dist}"
            ctx["taluka_place"] = f"{_tal}, {_dist}"
        elif _dist:
            ctx["place"] = _dist
            ctx["taluka_place"] = _dist
        elif _tal:
            ctx["place"] = _tal
            ctx["taluka_place"] = _tal
        else:
            ctx["place"] = ""
            ctx["taluka_place"] = ""

        # aank_number: if empty/0/null/None/undefined -> render exactly "__________" (10 underscores)
        raw_aank = str(ctx.get("aank_number") if ctx.get("aank_number") is not None else (values.get("aank_number") if values.get("aank_number") is not None else "")).strip()
        if not raw_aank or raw_aank in ("0", "None", "null", "undefined"):
            ctx["aank_number"] = "__________"
        else:
            ctx["aank_number"] = raw_aank

        # document_index_from & document_index_to
        raw_from = str(ctx.get("document_index_from") if ctx.get("document_index_from") is not None else (values.get("document_index_from") if values.get("document_index_from") is not None else "")).strip()
        if not raw_from or raw_from in ("None", "null", "undefined"):
            ctx["document_index_from"] = ""
        else:
            ctx["document_index_from"] = raw_from

        raw_to = str(ctx.get("document_index_to") if ctx.get("document_index_to") is not None else (values.get("document_index_to") if values.get("document_index_to") is not None else "")).strip()
        if not raw_to or raw_to in ("None", "null", "undefined"):
            ctx["document_index_to"] = ""
        else:
            ctx["document_index_to"] = raw_to

        adv_for = str(ctx.get("advocate_for") or ctx.get("representing_party") or "").strip()
        if adv_for in ("આરોપી", "સામાવાળા", "પ્રતિવાદી", "ફરીયાદી", "અરજદાર", "વાદી"):
            adv_role = resolve_party_role_label(adv_for, language)
        elif adv_for in ("accused", "opponent", "defendant", "complainant", "applicant", "plaintiff", "Accused", "Opponent", "Defendant", "Complainant", "Applicant", "Plaintiff"):
            adv_role = resolve_party_role_label(adv_for, language)
        elif adv_for == "party_1":
            adv_role = resolve_party_role_label(str(ctx.get("party_1_role") or "વાદી").strip(), language)
        elif adv_for == "party_2":
            adv_role = resolve_party_role_label(str(ctx.get("party_2_role") or "પ્રતિવાદી").strip(), language)
        else:
            adv_role = str(ctx.get("advocate_for_role") or "").strip()
            if not adv_role:
                adv_role = resolve_party_role_label(adv_for, language) if adv_for else resolve_party_role_label(str(ctx.get("party_1_role") or "વાદી").strip(), language)
            else:
                adv_role = resolve_party_role_label(adv_role, language)

        ctx["advocate_for_role"] = adv_role
        ctx["representing_party_role"] = adv_role
        if language == "gu":
            ctx["advocate_name"] = f"{adv_role} ના એડવોકેટ"
        else:
            ctx["advocate_name"] = f"Advocate for {adv_role}"

    is_dastaveji_purava_app = tpl_id in (
        "dastaveji_purava_list",
        "dastaveji_purava_list_gu",
        "dastaveji_purava_list_en",
        "purava_list",
        "list_of_documentary_evidence",
        "documentary_evidence_list",
        "evidence_list",
    )
    if is_dastaveji_purava_app:
        _resolve_dastaveji_purava_list_context(ctx, values, case, language, _tal, _dist)

    is_withdraw_purshis_app = tpl_id in (
        "withdraw_purshis",
        "withdraw_purshis_gu",
        "withdraw_purshis_en",
        "withdrawal_purshis",
        "widraw_purshish",
        "withdraw",
        "withdrawal",
    )
    if is_withdraw_purshis_app:
        _resolve_withdraw_purshis_context(ctx, values, case, language, _tal, _dist)

    is_sogandnamu_nakal_mate_app = tpl_id in (
        "sogandnamu_nakal_mate",
        "sogandnamu_nakal_mate_gu",
        "sogandnamu_nakal_mate_en",
        "affidavit_copy_application",
        "affidavit_for_copy",
        "affidavit_certified_uncertified_copy",
    )
    if is_sogandnamu_nakal_mate_app:
        _resolve_sogandnamu_nakal_mate_context(ctx, values, case, user, language, _tal, _dist)

    is_certified_uncertified_copy_app = tpl_id in (
        "certified_uncertified_copy_application",
        "certified_uncertified_copy_application_gu",
        "certified_uncertified_copy_application_en",
    )
    if is_certified_uncertified_copy_app:
        _resolve_certified_uncertified_copy_context(ctx, values, case, user, language, _tal, _dist)

    # Ensure template keys are clean strings (never None or undefined)
    for k in (
        "court_name", "court", "district", "taluka", "taluka_place",
        "case_type", "case_number",
        "party_1_role", "party_1_name", "party_2_role", "party_2_name",
        "process_type", "process_person",
        "advocate_for", "advocate_for_role", "closed_party", "closed_party_role",
        "argument_failure_reason", "argument_failure_reason_custom",
        "absence_reason", "absence_reason_custom", "absence_reason_other",
        "dismissal_reason", "dismissal_reason_custom",
        "disinterested_party", "disinterested_party_role",
        "adjournment_reason", "other_adjournment_reason", "adjournment_reason_custom",
        "fs_failure_reason", "fs_failure_reason_custom", "fs_failure_reason_other",
        "scheduled_date", "urgent_reason", "urgent_reason_custom",
        "warrant_date", "accused_name_role",
        "reason", "custom_reason", "reason_text", "reopen_reason", "reopen_reason_other",
        "aank_number", "document_index_from", "document_index_to",
        "evidence_table", "party_signature_text", "advocate_signature_text",
        "deponent_name", "deponent_signature_name", "age", "address",
        "copy_type", "copy_type_label", "copy_purpose", "copy_purpose_custom", "copy_purpose_text",
        "date", "place", "advocate_name", "mobile_number",
    ):
        if k not in ctx or ctx[k] is None:
            ctx[k] = ""

    for k, v in list(ctx.items()):
        if v is None:
            ctx[k] = ""

    return ctx


_EVIDENCE_ADVOCATE_ROLE_MAP = {
    "complainant": ("ફરિયાદી", "Complainant"),
    "for the complainant": ("ફરિયાદી", "Complainant"),
    "ફરિયાદી": ("ફરિયાદી", "Complainant"),
    "ફરીયાદી": ("ફરિયાદી", "Complainant"),
    "ફરિયાદી તરફે": ("ફરિયાદી", "Complainant"),
    "ફરીયાદી તરફે": ("ફરિયાદી", "Complainant"),
    "applicant": ("અરજદાર", "Applicant"),
    "for the applicant": ("અરજદાર", "Applicant"),
    "અરજદાર": ("અરજદાર", "Applicant"),
    "અરજદાર તરફે": ("અરજદાર", "Applicant"),
    "plaintiff": ("વાદી", "Plaintiff"),
    "for the plaintiff": ("વાદી", "Plaintiff"),
    "વાદી": ("વાદી", "Plaintiff"),
    "વાદી તરફે": ("વાદી", "Plaintiff"),
    "accused": ("આરોપી", "Accused"),
    "for the accused": ("આરોપી", "Accused"),
    "આરોપી": ("આરોપી", "Accused"),
    "આરોપી તરફે": ("આરોપી", "Accused"),
    "opponent": ("સામાવાળા", "Opponent"),
    "for the opponent": ("સામાવાળા", "Opponent"),
    "સામાવાળા": ("સામાવાળા", "Opponent"),
    "સામાવાળા તરફે": ("સામાવાળા", "Opponent"),
    "defendant": ("પ્રતિવાદી", "Defendant"),
    "for the defendant": ("પ્રતિવાદી", "Defendant"),
    "પ્રતિવાદી": ("પ્રતિવાદી", "Defendant"),
    "પ્રતિવાદી તરફે": ("પ્રતિવાદી", "Defendant"),
}

_GUJARATI_DIGIT_TRANS = str.maketrans("0123456789", "૦૧૨૩૪૫૬૭૮૯")


def _to_gujarati_digits(value) -> str:
    return str(value).translate(_GUJARATI_DIGIT_TRANS)


def _format_evidence_cell_date(raw_date) -> str:
    s = str(raw_date or "").strip()
    if not s:
        return ""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return f"{s[8:10]}/{s[5:7]}/{s[0:4]}"
    return re.sub(r"[\r\n]+", " ", s).replace("|", "/").strip()


def _resolve_evidence_role_pair(raw_role) -> Optional[tuple[str, str]]:
    s = str(raw_role or "").strip()
    if not s:
        return None
    if s in _EVIDENCE_ADVOCATE_ROLE_MAP:
        return _EVIDENCE_ADVOCATE_ROLE_MAP[s]
    low = s.lower().strip()
    if low in _EVIDENCE_ADVOCATE_ROLE_MAP:
        return _EVIDENCE_ADVOCATE_ROLE_MAP[low]
    return None


def _resolve_district_id_for_value(raw_dist) -> str:
    s = str(raw_dist or "").strip()
    if not s:
        return ""
    low = s.lower()
    if low in _DISTRICT_MAP:
        return low
    for did, d in _DISTRICT_MAP.items():
        if str(d.get("name_en") or "").strip().lower() == low or str(d.get("name_gu") or "").strip() == s:
            return did
    return ""


def _resolve_taluka_id_for_value(raw_tal) -> str:
    s = str(raw_tal or "").strip()
    if not s:
        return ""
    low = s.lower()
    if low in _TALUKA_MAP:
        return low
    for tid, t in _TALUKA_MAP.items():
        if str(t.get("name_en") or "").strip().lower() == low or str(t.get("name_gu") or "").strip() == s:
            return tid
    return ""


def _normalize_taluka_roles_and_date(
    ctx: dict,
    values: dict,
    case: Optional[dict],
    language: str,
    localized_taluka: str,
    localized_district: str,
) -> Optional[str]:
    """Shared normalizer for strict Taluka-before-District ordering, 6-role mapping, and date preservation."""
    raw_dist = (
        values.get("district_id")
        if "district_id" in values
        else (values.get("district") if "district" in values else (case or {}).get("district") or ctx.get("district"))
    )
    if "taluka" in values or "taluka_id" in values:
        raw_tal = values.get("taluka_id") if values.get("taluka_id") not in (None, "") else values.get("taluka")
        tal_cleared = str(raw_tal or "").strip() == ""
    else:
        raw_tal = (case or {}).get("taluka") or ctx.get("taluka")
        tal_cleared = str(raw_tal or "").strip() == ""

    dist_id = _resolve_district_id_for_value(raw_dist)
    tal_id = _resolve_taluka_id_for_value(raw_tal)
    tal_clean = "" if tal_cleared else localized_taluka
    if tal_clean and dist_id and tal_id:
        t_dist = _TALUKA_MAP.get(tal_id, {}).get("district_id")
        if t_dist and t_dist != dist_id:
            tal_clean = ""

    if not tal_clean:
        ctx["taluka"] = ""
        if "taluka_id" in ctx:
            ctx["taluka_id"] = ""

    if tal_clean and localized_district:
        dp_place = f"{tal_clean}, {localized_district}"
    elif localized_district:
        dp_place = localized_district
    elif tal_clean:
        dp_place = tal_clean
    else:
        dp_place = ""

    ctx["taluka_place"] = dp_place
    ctx["place"] = dp_place

    lang_idx = 0 if language == "gu" else 1
    for p_key, default_pair in (
        ("party_1_role", ("ફરિયાદી", "Complainant")),
        ("party_2_role", ("આરોપી", "Accused")),
    ):
        raw_p = values.get(p_key) if p_key in values else ctx.get(p_key)
        p_pair = _resolve_evidence_role_pair(raw_p)
        ctx[p_key] = p_pair[lang_idx] if p_pair else (str(ctx.get(p_key) or "").strip() or default_pair[lang_idx])

    if "date" in values and not str(values.get("date") or "").strip():
        ctx["date"] = ""
        ctx["date_display"] = ""

    adv_role: Optional[str] = None
    if "advocate_for" in values and not str(values.get("advocate_for") or "").strip():
        ctx["advocate_for"] = ""
        ctx["advocate_for_role"] = ""
    else:
        raw_adv_for = values.get("advocate_for") if "advocate_for" in values else ctx.get("advocate_for")
        adv_pair = _resolve_evidence_role_pair(raw_adv_for)
        if not adv_pair and ctx.get("advocate_for"):
            adv_pair = _resolve_evidence_role_pair(ctx.get("advocate_for"))
        if adv_pair:
            adv_role = adv_pair[lang_idx]
            ctx["advocate_for_role"] = adv_role
            ctx["selected_party_role"] = adv_role
            ctx["representing_party_role"] = adv_role
        else:
            ctx["advocate_for_role"] = ""
    return adv_role


def _resolve_dastaveji_purava_list_context(
    ctx: dict,
    values: dict,
    case: Optional[dict],
    language: str,
    localized_taluka: str,
    localized_district: str,
) -> None:
    """Normalize taluka-district ordering, 6-role signature text, and dynamic evidence table."""
    adv_role = _normalize_taluka_roles_and_date(ctx, values, case, language, localized_taluka, localized_district)
    if adv_role:
        ctx["party_signature_text"] = f"{adv_role}ની સહી." if language == "gu" else f"{adv_role}'s Signature."
        ctx["advocate_name"] = f"{adv_role} ના એડવોકેટ" if language == "gu" else f"Advocate for {adv_role}"
    else:
        ctx["party_signature_text"] = ""

    raw_items = values.get("evidence_items") if isinstance(values.get("evidence_items"), list) else ctx.get("evidence_items")
    sanitized_items = []
    if isinstance(raw_items, list):
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            desc = re.sub(r"[\r\n]+", " ", str(item.get("description") or "")).replace("|", "/").strip()
            dt = _format_evidence_cell_date(item.get("date"))
            if desc or dt:
                sanitized_items.append({"description": desc, "date": dt})

    ctx["evidence_items"] = sanitized_items
    header_line = (
        "[HEADER] ક્રમ | દસ્તાવેજની વિગત | તારીખ"
        if language == "gu"
        else "[HEADER] Sr. No. | Description of Document | Date"
    )
    table_lines = [
        '[TABLE_START cols="11,62,27" align="center,left,center"]',
        header_line,
    ]
    for idx, item in enumerate(sanitized_items, start=1):
        sr_no = _to_gujarati_digits(idx) if language == "gu" else str(idx)
        table_lines.append(f"{sr_no} | {item['description']} | {item['date']}")
    table_lines.append("[TABLE_END]")
    ctx["evidence_table"] = "\n".join(table_lines)


def _resolve_withdraw_purshis_context(
    ctx: dict,
    values: dict,
    case: Optional[dict],
    language: str,
    localized_taluka: str,
    localized_district: str,
) -> None:
    """Normalize taluka-district ordering, 6-role advocate signature label, and date for Withdrawal Purshis."""
    adv_role = _normalize_taluka_roles_and_date(ctx, values, case, language, localized_taluka, localized_district)
    if adv_role:
        sig = f"{adv_role} ના એડવોકેટ." if language == "gu" else f"Advocate for the {adv_role}."
        ctx["advocate_signature_text"] = sig
        ctx["advocate_name"] = sig
    else:
        ctx["advocate_signature_text"] = ""
        ctx["advocate_name"] = ""


_COPY_AFFIDAVIT_TYPE_MAP = {
    "certified": ("પ્રમાણિત", "Certified"),
    "પ્રમાણિત": ("પ્રમાણિત", "Certified"),
    "uncertified": ("અપ્રમાણિત", "Uncertified"),
    "અપ્રમાણિત": ("અપ્રમાણિત", "Uncertified"),
}

_COPY_AFFIDAVIT_PURPOSE_MAP = {
    "study": ("અભ્યાસ અર્થે", "for study purposes"),
    "અભ્યાસ અર્થે": ("અભ્યાસ અર્થે", "for study purposes"),
    "for study purposes": ("અભ્યાસ અર્થે", "for study purposes"),
    "judicial_proceedings": ("ન્યાયિક કાર્યવાહી અર્થે", "for judicial proceedings"),
    "ન્યાયિક કાર્યવાહી અર્થે": ("ન્યાયિક કાર્યવાહી અર્થે", "for judicial proceedings"),
    "for judicial proceedings": ("ન્યાયિક કાર્યવાહી અર્થે", "for judicial proceedings"),
    "appeal_submission": ("અપીલના કામે રજૂ કરવા સારું", "for submission in appeal proceedings"),
    "અપીલના કામે રજૂ કરવા સારું": ("અપીલના કામે રજૂ કરવા સારું", "for submission in appeal proceedings"),
    "for submission in appeal proceedings": ("અપીલના કામે રજૂ કરવા સારું", "for submission in appeal proceedings"),
    "study_and_appeal": ("અભ્યાસ તેમજ અપીલ દાખલ કરવા સારું", "for study as well as filing an appeal"),
    "અભ્યાસ તેમજ અપીલ દાખલ કરવા સારું": ("અભ્યાસ તેમજ અપીલ દાખલ કરવા સારું", "for study as well as filing an appeal"),
    "for study as well as filing an appeal": ("અભ્યાસ તેમજ અપીલ દાખલ કરવા સારું", "for study as well as filing an appeal"),
}


def _resolve_sogandnamu_nakal_mate_context(
    ctx: dict,
    values: dict,
    case: Optional[dict],
    user: Optional[dict],
    language: str,
    localized_taluka: str,
    localized_district: str,
) -> None:
    """Normalize location, Respondent party role, deponent fields, copy type/purpose, date, and editable mobile."""
    _normalize_taluka_roles_and_date(ctx, values, case, language, localized_taluka, localized_district)
    lang_idx = 0 if language == "gu" else 1

    # Ensure Party 2 'સામાવાળા' renders as 'Respondent' in English for this Affidavit
    raw_p2 = values.get("party_2_role") if "party_2_role" in values else ctx.get("party_2_role")
    if str(raw_p2 or "").strip().lower() in ("opponent", "respondent", "સામાવાળા", "opponent / respondent"):
        ctx["party_2_role"] = "સામાવાળા" if language == "gu" else "Respondent"

    dep_name = str(values.get("deponent_name") if "deponent_name" in values else ctx.get("deponent_name") or "").strip()
    ctx["deponent_name"] = dep_name
    ctx["deponent_signature_name"] = dep_name

    dep_age = str(values.get("age") if "age" in values else ctx.get("age") or "").strip()
    ctx["age"] = dep_age

    dep_addr = str(values.get("address") if "address" in values else ctx.get("address") or "").strip()
    ctx["address"] = dep_addr

    raw_copy_type = str(values.get("copy_type") if "copy_type" in values else ctx.get("copy_type") or "").strip()
    ct_pair = _COPY_AFFIDAVIT_TYPE_MAP.get(raw_copy_type) or _COPY_AFFIDAVIT_TYPE_MAP.get(raw_copy_type.lower())
    ctx["copy_type_label"] = ct_pair[lang_idx] if ct_pair else raw_copy_type

    raw_purpose = str(values.get("copy_purpose") if "copy_purpose" in values else ctx.get("copy_purpose") or "").strip()
    custom_purpose = str(
        values.get("copy_purpose_custom")
        or values.get("copy_purpose_other")
        or values.get("other_copy_purpose")
        or ctx.get("copy_purpose_custom")
        or ctx.get("copy_purpose_other")
        or ""
    ).strip()
    if raw_purpose.lower() in ("other", "અન્ય"):
        ctx["copy_purpose"] = custom_purpose
        if language == "gu":
            ctx["copy_purpose_text"] = custom_purpose
        elif custom_purpose:
            low_c = custom_purpose.lower()
            if low_c.startswith("for ") or low_c.startswith("to "):
                ctx["copy_purpose_text"] = custom_purpose[0].lower() + custom_purpose[1:]
            else:
                ctx["copy_purpose_text"] = f"for the purpose of {custom_purpose}"
        else:
            ctx["copy_purpose_text"] = ""
    else:
        p_pair = _COPY_AFFIDAVIT_PURPOSE_MAP.get(raw_purpose) or _COPY_AFFIDAVIT_PURPOSE_MAP.get(raw_purpose.lower())
        if p_pair:
            ctx["copy_purpose_text"] = p_pair[lang_idx]
        else:
            ctx["copy_purpose_text"] = raw_purpose

    if "mobile_number" in values and values.get("mobile_number") is not None:
        ctx["mobile_number"] = str(values.get("mobile_number")).strip()
    else:
        adv_mob = str((user or {}).get("mobile") or (user or {}).get("phone") or (user or {}).get("advocate_mobile") or "").strip()
        ctx["mobile_number"] = str(ctx.get("mobile_number") or adv_mob).strip()


_CERT_UNCERT_DATE_TYPE_MAP = {
    "muddat_date": ("મુદ્દત તારીખ", "Adjournment Date"),
    "adjournment_date": ("મુદ્દત તારીખ", "Adjournment Date"),
    "મુદ્દત તારીખ": ("મુદ્દત તારીખ", "Adjournment Date"),
    "judgment_date": ("ફેંસલ તારીખ", "Judgment Date"),
    "decision_date": ("ફેંસલ તારીખ", "Judgment Date"),
    "ફેંસલ તારીખ": ("ફેંસલ તારીખ", "Judgment Date"),
}

_CERT_UNCERT_REASON_MAP = {
    "study": ("અભ્યાસ", "study"),
    "અભ્યાસ": ("અભ્યાસ", "study"),
    "judicial_proceedings": ("ન્યાયિક કાર્યવાહી", "judicial proceedings"),
    "ન્યાયિક કાર્યવાહી": ("ન્યાયિક કાર્યવાહી", "judicial proceedings"),
    "appeal_submission": ("અપીલના કામે રજૂ કરવા", "submission in appeal proceedings"),
    "અપીલના કામે રજૂ કરવા": ("અપીલના કામે રજૂ કરવા", "submission in appeal proceedings"),
}


def _parse_positive_copy_count(raw_val: object) -> Optional[int]:
    s = str(raw_val if raw_val is not None else "").strip()
    if not s:
        return None
    ascii_s = s.translate(str.maketrans("૦૧૨૩૪૫૬૭૮૯", "0123456789"))
    if not ascii_s.isdigit():
        return None
    n = int(ascii_s)
    return n if n > 0 else None


def _resolve_certified_uncertified_copy_context(
    ctx: dict,
    values: dict,
    case: Optional[dict],
    user: Optional[dict],
    language: str,
    localized_taluka: str,
    localized_district: str,
) -> None:
    """Resolve dynamic fields for Certified / Uncertified Copy Application without defaults on number_of_copies."""
    adv_role = _normalize_taluka_roles_and_date(ctx, values, case, language, localized_taluka, localized_district)
    lang_idx = 0 if language == "gu" else 1

    # Bottom Place MUST use selected District only; top taluka_place keeps Taluka, District when taluka is selected.
    dist_only = str(localized_district or ctx.get("district") or "").strip()
    ctx["place"] = dist_only
    if localized_taluka and localized_district:
        ctx["taluka_place"] = f"{localized_taluka}, {localized_district}"
    else:
        ctx["taluka_place"] = dist_only

    ctx["court_designation_details"] = str(
        values.get("court_designation_details") if "court_designation_details" in values else ctx.get("court_designation_details") or ""
    ).strip()

    raw_date_type = str(values.get("date_type") if "date_type" in values else ctx.get("date_type") or "").strip()
    dt_pair = _CERT_UNCERT_DATE_TYPE_MAP.get(raw_date_type) or _CERT_UNCERT_DATE_TYPE_MAP.get(raw_date_type.lower())
    ctx["date_type_label"] = dt_pair[lang_idx] if dt_pair else raw_date_type

    raw_sel_date = str(values.get("selected_date") if "selected_date" in values else ctx.get("selected_date") or "").strip()
    ctx["selected_date"] = _format_evidence_cell_date(raw_sel_date) if raw_sel_date else ""

    raw_copy_type = str(values.get("copy_type") if "copy_type" in values else ctx.get("copy_type") or "").strip()
    ct_pair = _COPY_AFFIDAVIT_TYPE_MAP.get(raw_copy_type) or _COPY_AFFIDAVIT_TYPE_MAP.get(raw_copy_type.lower())
    ctx["copy_type_label"] = ct_pair[lang_idx] if ct_pair else raw_copy_type

    raw_reason = str(values.get("copy_reason") if "copy_reason" in values else ctx.get("copy_reason") or "").strip()
    custom_reason = str(
        values.get("copy_reason_custom")
        or values.get("copy_reason_other")
        or ctx.get("copy_reason_custom")
        or ""
    ).strip()
    if raw_reason.lower() in ("other", "અન્ય"):
        ctx["copy_reason"] = "other"
        ctx["copy_reason_custom"] = custom_reason
        ctx["copy_reason_text"] = custom_reason
    else:
        r_pair = _CERT_UNCERT_REASON_MAP.get(raw_reason) or _CERT_UNCERT_REASON_MAP.get(raw_reason.lower())
        ctx["copy_reason_text"] = r_pair[lang_idx] if r_pair else raw_reason

    ctx["document_details"] = str(
        values.get("document_details") if "document_details" in values else ctx.get("document_details") or ""
    ).strip()

    raw_copies = values.get("number_of_copies") if "number_of_copies" in values else ctx.get("number_of_copies")
    ctx["number_of_copies"] = "" if raw_copies is None else str(raw_copies).strip()

    raw_rec = str(values.get("recipient_name") if "recipient_name" in values else ctx.get("recipient_name") or "").strip()
    ctx["recipient_name"] = raw_rec
    ctx["recipient_display"] = raw_rec if raw_rec else "__________"

    raw_dep = str(values.get("deposit_amount") if "deposit_amount" in values else ctx.get("deposit_amount") or "").strip()
    if raw_dep:
        for pref in ("રૂ.", "રૂ", "Rs.", "rs.", "Rs", "rs", "INR", "inr"):
            if raw_dep.startswith(pref):
                raw_dep = raw_dep[len(pref):].strip()
                break
    ctx["deposit_amount"] = raw_dep
    ctx["deposit_display"] = raw_dep if raw_dep else "_____"

    if adv_role:
        sig = f"{adv_role} ના એડવોકેટ" if language == "gu" else f"Advocate for the {adv_role}"
        ctx["advocate_signature_text"] = sig
        ctx["advocate_name"] = sig
    else:
        ctx["advocate_signature_text"] = ""
        ctx["advocate_name"] = ""

    if "mobile_number" in values and values.get("mobile_number") is not None:
        ctx["mobile_number"] = str(values.get("mobile_number")).strip()
    else:
        adv_mob = str((user or {}).get("mobile") or (user or {}).get("phone") or (user or {}).get("advocate_mobile") or "").strip()
        ctx["mobile_number"] = str(ctx.get("mobile_number") or adv_mob).strip()


def _validate_page_size(page_size: Optional[str]) -> None:
    if page_size and str(page_size).upper() not in ("A4", "LEGAL"):
        raise HTTPException(422, "page_size must be 'A4' or 'Legal'")


def _validate_template_settings(settings: Optional[dict]) -> None:
    """Validate admin-supplied template settings (page_size must be A4/Legal)."""
    if not settings:
        return
    _validate_page_size(settings.get("page_size"))


def validate_template_requirements(t: dict, ctx: dict, language: str = "en", raw_values: Optional[dict] = None) -> None:
    """Enforce required fields defined by the specific template being generated.
    Case-level fields that are not required by this specific template do NOT block.
    """
    if raw_values is not None:
        raw_ct = raw_values.get("case_type")
        raw_ct_id = raw_values.get("case_type_id")
        if (_is_other_case_type_marker(raw_ct) or (_is_other_case_type_marker(raw_ct_id) and not str(raw_ct or "").strip())) and not str(ctx.get("case_type") or "").strip():
            msg = "કૃપા કરીને કેસનો પ્રકાર લખો." if language == "gu" else "Please specify the custom case type."
            raise HTTPException(400, msg)

    is_sogandnamu_nakal_mate = (t.get("id") == "sogandnamu_nakal_mate" or resolve_canonical_template_id(t.get("id") or "") == "sogandnamu_nakal_mate")
    if is_sogandnamu_nakal_mate:
        if not str(ctx.get("court_name") or ctx.get("court") or "").strip():
            raise HTTPException(400, "કૃપા કરીને કોર્ટનું નામ પસંદ કરો." if language == "gu" else "Please select Name of Court.")
        if not str(ctx.get("district") or "").strip():
            raise HTTPException(400, "કૃપા કરીને જિલ્લો પસંદ કરો." if language == "gu" else "Please select District.")
        if not str(ctx.get("case_type") or "").strip():
            raise HTTPException(400, "કૃપા કરીને કેસનો પ્રકાર પસંદ કરો." if language == "gu" else "Please select Case Type.")
        if not str(ctx.get("case_number") or "").strip():
            raise HTTPException(400, "કૃપા કરીને કેસ નંબર દાખલ કરો." if language == "gu" else "Please enter Case Number.")
        if not str(ctx.get("party_1_name") or ctx.get("party_name") or "").strip():
            raise HTTPException(400, "કૃપા કરીને પક્ષકાર-1નું નામ દાખલ કરો." if language == "gu" else "Please enter Name of Party 1.")
        if not str(ctx.get("party_2_name") or ctx.get("opposite_party") or "").strip():
            raise HTTPException(400, "કૃપા કરીને પક્ષકાર-2નું નામ દાખલ કરો." if language == "gu" else "Please enter Name of Party 2.")
        if not str(ctx.get("deponent_name") or "").strip():
            raise HTTPException(400, "કૃપા કરીને સોગંદનામું કરનારનું નામ દાખલ કરો." if language == "gu" else "Please enter Name of Deponent.")
        if not str(ctx.get("age") or "").strip():
            raise HTTPException(400, "કૃપા કરીને ઉંમર દાખલ કરો." if language == "gu" else "Please enter Age.")
        if not str(ctx.get("address") or "").strip():
            raise HTTPException(400, "કૃપા કરીને સરનામું દાખલ કરો." if language == "gu" else "Please enter Address.")
        if not str(ctx.get("copy_type_label") or "").strip():
            raise HTTPException(400, "કૃપા કરીને નકલનો પ્રકાર પસંદ કરો." if language == "gu" else "Please select Type of Copy.")
        raw_p_sel = str((raw_values or {}).get("copy_purpose") if raw_values and "copy_purpose" in raw_values else ctx.get("copy_purpose") or "").strip()
        if not raw_p_sel:
            raise HTTPException(400, "કૃપા કરીને નકલ માંગવાનું કારણ પસંદ કરો." if language == "gu" else "Please select Purpose of Copy.")
        if raw_p_sel.lower() in ("other", "અન્ય") and not str(ctx.get("copy_purpose_text") or "").strip():
            raise HTTPException(400, "કૃપા કરીને નકલ માંગવાનું અન્ય કારણ લખો." if language == "gu" else "Please specify the other purpose of copy.")
        if not str(ctx.get("date") or "").strip():
            raise HTTPException(400, "કૃપા કરીને તારીખ દાખલ કરો." if language == "gu" else "Please enter Date of Application.")

    is_cert_uncert_copy = (
        t.get("id") == "certified_uncertified_copy_application"
        or resolve_canonical_template_id(t.get("id") or "") == "certified_uncertified_copy_application"
    )
    if is_cert_uncert_copy:
        if not str(ctx.get("court_name") or ctx.get("court") or "").strip():
            raise HTTPException(400, "કૃપા કરીને કોર્ટનું નામ પસંદ કરો." if language == "gu" else "Please select Court Name.")
        if not str(ctx.get("district") or "").strip():
            raise HTTPException(400, "કૃપા કરીને જિલ્લો પસંદ કરો." if language == "gu" else "Please select District.")
        if not str(ctx.get("court_designation_details") or "").strip():
            raise HTTPException(400, "કૃપા કરીને કયા સાહેબની કોર્ટનો કેસ છે તેની વિગત દાખલ કરો." if language == "gu" else "Please enter court designation / presiding officer details.")
        if not str(ctx.get("case_type") or "").strip():
            raise HTTPException(400, "કૃપા કરીને કેસ પ્રકાર પસંદ કરો." if language == "gu" else "Please select Case Type.")
        if not str(ctx.get("case_number") or "").strip():
            raise HTTPException(400, "કૃપા કરીને કેસ નંબર દાખલ કરો." if language == "gu" else "Please enter Case Number.")
        if not str(ctx.get("date_type_label") or "").strip():
            raise HTTPException(400, "કૃપા કરીને તારીખનો પ્રકાર પસંદ કરો." if language == "gu" else "Please select Date Type.")
        if not str(ctx.get("selected_date") or "").strip():
            raise HTTPException(400, "કૃપા કરીને મુદ્દત / ફેંસલ તારીખ દાખલ કરો." if language == "gu" else "Please select Date.")
        if not str(ctx.get("party_1_name") or ctx.get("party_name") or "").strip():
            raise HTTPException(400, "કૃપા કરીને પક્ષકાર-૧ નું નામ દાખલ કરો." if language == "gu" else "Please enter Party 1 Name.")
        if not str(ctx.get("party_2_name") or ctx.get("opposite_party") or "").strip():
            raise HTTPException(400, "કૃપા કરીને પક્ષકાર-૨ નું નામ દાખલ કરો." if language == "gu" else "Please enter Party 2 Name.")
        if not str(ctx.get("copy_type_label") or "").strip():
            raise HTTPException(400, "કૃપા કરીને નકલનો પ્રકાર પસંદ કરો." if language == "gu" else "Please select Copy Type.")
        if not str(ctx.get("advocate_for_role") or "").strip():
            raise HTTPException(400, "કૃપા કરીને કોના તરફે એડવોકેટ છો તે પસંદ કરો." if language == "gu" else "Please select Advocate For.")
        raw_r_sel = str((raw_values or {}).get("copy_reason") if raw_values and "copy_reason" in raw_values else ctx.get("copy_reason") or "").strip()
        if not raw_r_sel:
            raise HTTPException(400, "કૃપા કરીને નકલ માંગવાનું કારણ પસંદ કરો." if language == "gu" else "Please select Reason for Copy.")
        if raw_r_sel.lower() in ("other", "અન્ય") and not str(ctx.get("copy_reason_text") or "").strip():
            raise HTTPException(400, "કૃપા કરીને નકલ માંગવાનું અન્ય કારણ લખો." if language == "gu" else "Please specify the custom reason.")
        if not str(ctx.get("document_details") or "").strip():
            raise HTTPException(400, "કૃપા કરીને દસ્તાવેજોની વિગત દાખલ કરો." if language == "gu" else "Please enter Document Details.")
        if _parse_positive_copy_count(ctx.get("number_of_copies")) is None:
            raise HTTPException(400, "કૃપા કરીને નકલની માન્ય સંખ્યા (૧ કે તેથી વધુ) દાખલ કરો." if language == "gu" else "Please enter a valid positive number of copies.")
        if not str(ctx.get("date") or "").strip():
            raise HTTPException(400, "કૃપા કરીને તારીખ દાખલ કરો." if language == "gu" else "Please enter Date.")

    is_dastaveji_purava = (t.get("id") == "dastaveji_purava_list" or resolve_canonical_template_id(t.get("id") or "") == "dastaveji_purava_list")
    is_withdraw_purshis = (t.get("id") == "withdraw_purshis" or resolve_canonical_template_id(t.get("id") or "") == "withdraw_purshis")
    if is_dastaveji_purava or is_withdraw_purshis:
        if not str(ctx.get("date") or "").strip():
            msg = "કૃપા કરીને અરજીની તારીખ દાખલ કરો." if language == "gu" else "Please enter the Application Date."
            raise HTTPException(400, msg)
        if not str(ctx.get("advocate_for_role") or "").strip():
            msg = "કૃપા કરીને કોના તરફે એડવોકેટ છો તે પસંદ કરો." if language == "gu" else "Please select Advocate Side."
            raise HTTPException(400, msg)
    if is_dastaveji_purava:
        raw_items = (
            raw_values.get("evidence_items")
            if raw_values is not None and "evidence_items" in raw_values
            else ctx.get("evidence_items")
        )
        if not isinstance(raw_items, list) or len(raw_items) == 0:
            msg = "કૃપા કરીને ઓછામાં ઓછો એક દસ્તાવેજ ઉમેરો." if language == "gu" else "Please add at least one documentary evidence row."
            raise HTTPException(400, msg)
        for row_idx, item in enumerate(raw_items, start=1):
            if not isinstance(item, dict) or not str(item.get("description") or "").strip() or not str(item.get("date") or "").strip():
                msg = (
                    f"દસ્તાવેજ ક્રમ {row_idx} માટે દસ્તાવેજની વિગત અને તારીખ બંને ફરજિયાત છે."
                    if language == "gu"
                    else f"Document description and date are both required for row {row_idx}."
                )
                raise HTTPException(400, msg)

    fields = t.get("fields") or []
    missing = []
    for f in fields:
        if not f.get("required"):
            continue
        dep = f.get("depends_on")
        if dep and ctx.get(dep) != f.get("show_when"):
            continue
        key = f.get("key")
        if not key:
            continue
        if key == "evidence_items" and is_dastaveji_purava:
            continue
        # Handling advocate_side / representing_party mapping
        if key == "advocate_side" and (ctx.get("advocate_side") or ctx.get("representing_party") or ctx.get("selected_party_role")):
            continue
        if key == "date" and (ctx.get("date") or ctx.get("date_display") or ctx.get("today")):
            continue
        if key == "case_number" and t.get("id") == "jamin_bond" and ctx.get("crime_reg_number"):
            continue
        if key in ("party_signature_name", "party_sign_name"):
            continue
        val = ctx.get(key)
        if val is None or str(val).strip() == "":
            lbl = (f.get("label_gu") if language == "gu" else f.get("label_en")) or f.get("label_en") or key
            missing.append(lbl)
    if missing:
        msg = (
            f"Missing required field(s) for this document: {', '.join(missing)}"
            if language != "gu"
            else f"આ દસ્તાવેજ માટે જરૂરી વિગત ખૂટે છે: {', '.join(missing)}"
        )
        raise HTTPException(400, msg)

    if t.get("id") == "certified_copy_application":
        raw_p = str(ctx.get("copy_request_purpose") or "").strip()
        custom_p = str(ctx.get("other_copy_request_purpose") or ctx.get("copy_request_purpose_custom") or "").strip()
        if raw_p in ("અન્ય", "other", "Other") and not custom_p:
            msg = "કૃપા કરીને અન્ય કારણ દાખલ કરો." if language == "gu" else "Please enter the custom reason for copy request."
            raise HTTPException(400, msg)


@api.post("/applications/preview")
async def preview_application(req: GenerateReq, user=Depends(get_user)):
    validate_values_size(req.values)
    _validate_page_size(req.page_size)
    if getattr(req, "template_version", None) is not None:
        t = await resolve_template_for_draft(req.template_id, req.template_version)
    else:
        t = await _get_template_by_id(req.template_id)
    if not t:
        raise HTTPException(404, "Template not found")
    tpl_ps = (t.get("settings") or {}).get("page_size")
    _validate_page_size(tpl_ps)
    page_size = req.page_size or tpl_ps or await _get_setting("default_page_size")
    _validate_page_size(page_size)
    case = None
    if req.case_id and db is not None:
        _snap = await db.collection("cases").document(req.case_id).get()
        case = _snap.to_dict() if _snap.exists else None
    ctx = await build_render_context(user, case, req.values, req.language, template_id=t.get("id", req.template_id))
    validate_template_requirements(t, ctx, req.language, raw_values=req.values)
    tpl = t["content_gu"] if req.language == "gu" else t["content_en"]
    rendered = render_template(tpl, ctx)
    blocks = build_blocks(rendered, t["name_en"], t["name_gu"],
                          (t.get("settings") or {}).get("block_align"),
                          language=req.language)

    tpl_settings = dict(t.get("settings") or {})
    if req.language == "en":
        if "body_size_en" in tpl_settings:
            tpl_settings["body_size"] = tpl_settings["body_size_en"]
        if "heading_size_en" in tpl_settings:
            tpl_settings["heading_size"] = tpl_settings["heading_size_en"]
        if "line_spacing_en" in tpl_settings:
            tpl_settings["line_spacing"] = tpl_settings["line_spacing_en"]
    doc_settings = get_doc_settings({
        **tpl_settings,
        "page_size": page_size,
        "template_id": t["id"],
        "raw_content": rendered,
        "ctx": ctx,
    })
    pdf_b64, gen_meta = generate_pdf_detailed(blocks, req.language, doc_settings, template_id=t["id"], raw_content=rendered, ctx=ctx)
    return {
        "content": rendered,
        "blocks": blocks,
        "language": req.language,
        "template_id": t.get("template_id", t["id"]),
        "pdf_base64": pdf_b64,
        "mime_type": "application/pdf",
        "gen_meta": gen_meta,
    }


@api.post("/applications/download")
async def download_application(req: DownloadReq, user=Depends(get_user)):
    validate_values_size(req.values)
    if req.form_values is not None:
        validate_values_size(req.form_values)
    _validate_page_size(req.page_size)
    if req.format not in ("pdf", "docx", "odt", "png"):
        raise HTTPException(422, "format must be 'pdf', 'docx', 'odt' or 'png'")
    if not rate_limit(f"download:{user['id']}", 30, 60):
        raise HTTPException(429, "Too many downloads. Please try again later.")
    if getattr(req, "template_version", None) is not None:
        t = await resolve_template_for_draft(req.template_id, req.template_version)
    else:
        t = await _get_template_by_id(req.template_id)
    if not t:
        raise HTTPException(404, "Template not found")
    tpl_ps = (t.get("settings") or {}).get("page_size")
    _validate_page_size(tpl_ps)
    page_size = req.page_size or tpl_ps or await _get_setting("default_page_size")
    _validate_page_size(page_size)

    target_template_id = t.get("template_id", t["id"])
    existing_ref = None
    existing_app = None
    if req.application_id and db is not None:
        existing_ref, existing_app = await _resolve_user_application(req.application_id, user["id"])
        _assert_application_update_compatible(existing_app, target_template_id, req.case_id)
    is_existing_update = existing_app is not None

    case = None
    if req.case_id and db is not None:
        _case_snap = await db.collection("cases").document(req.case_id).get()
        case = _case_snap.to_dict() if _case_snap.exists else None
    ctx = await build_render_context(user, case, req.values, req.language, template_id=t.get("id", req.template_id))
    validate_template_requirements(t, ctx, req.language, raw_values=req.values)

    # SERVER-CONTROLLED: Unlimited Owner/Partner users bypass credit consumption completely.
    # Regular users consume exactly 1 credit for new application generations; updating or
    # re-downloading an existing verified Vault application reuses that application_id.
    unlimited = is_unlimited_user(user)
    if not unlimited and not is_existing_update and db is not None:
        _snap = await db.collection("wallets").where(filter=firestore.FieldFilter("user_id", "==", user["id"])).limit(1).get()
        if not _snap:
            raise HTTPException(402, "Insufficient template credits. Please purchase a plan.")
        wallet_doc = _snap[0]
        wallet = wallet_doc.to_dict()
        if not wallet or wallet.get("balance", 0) < 1:
            raise HTTPException(402, "Insufficient template credits. Please purchase a plan.")

        # Atomic credit deduction
        await wallet_doc.reference.update({
            "balance": firestore.Increment(-1),
            "total_used": firestore.Increment(1),
            "updated_at": now().isoformat()
        })

    # Generate document — if this fails, refund the credit
    app_id = existing_ref.id if is_existing_update else str(uuid.uuid4())
    gen_meta = {}
    try:
        tpl = t["content_gu"] if req.language == "gu" else t["content_en"]
        rendered = render_template(tpl, ctx)
        blocks = build_blocks(rendered, t["name_en"], t["name_gu"],
                              (t.get("settings") or {}).get("block_align"),
                              language=req.language)

        tpl_settings = dict(t.get("settings") or {})
        if req.language == "en":
            if "body_size_en" in tpl_settings:
                tpl_settings["body_size"] = tpl_settings["body_size_en"]
            if "heading_size_en" in tpl_settings:
                tpl_settings["heading_size"] = tpl_settings["heading_size_en"]
            if "line_spacing_en" in tpl_settings:
                tpl_settings["line_spacing"] = tpl_settings["line_spacing_en"]
        doc_settings = get_doc_settings({
            **tpl_settings,
            "page_size": page_size,
            "template_id": t["id"],
            "raw_content": rendered,
            "ctx": ctx,
        })
        if req.format == "docx":
            b64 = generate_docx(blocks, req.language, doc_settings)
            mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        elif req.format == "odt":
            b64 = generate_odt(blocks, req.language, doc_settings)
            mime = "application/vnd.oasis.opendocument.text"
        elif req.format == "png":
            # Image export: rasterize the EXACT document PDF (same layout,
            # margins, fonts, shaping) into per-page PNGs. Single page -> one
            # PNG; multiple pages -> a ZIP of page-1.png ... page-N.png.
            pages = generate_document_images(blocks, req.language, doc_settings, template_id=t["id"], raw_content=rendered, ctx=ctx)
            b64, mime, img_filename = build_image_payload(pages, (req.filename or "document").rsplit(".", 1)[0])
            gen_meta = {"engine": "rasterize", "font_family": _resolve_gujarati_font_family_doc(doc_settings)}
        else:
            b64, gen_meta = generate_pdf_detailed(blocks, req.language, doc_settings, template_id=t["id"], raw_content=rendered, ctx=ctx)
            mime = "application/pdf"
    except Exception as e:
        if not unlimited and not is_existing_update and db is not None:
            # Refund credit on generation failure — user must not be unfairly charged
            wallet_doc = None
            async for _d in db.collection("wallets").where(filter=firestore.FieldFilter("user_id", "==", user["id"])).limit(1).stream():
                wallet_doc = _d
                break
            if wallet_doc:
                await wallet_doc.reference.update({
                    "balance": firestore.Increment(1),
                    "total_used": firestore.Increment(-1),
                    "updated_at": now().isoformat()
                })
            _doc = {"id": str(uuid.uuid4()),
                "user_id": user["id"],
                "type": "refund",
                "plan_name": t["name_en"],
                "credits": 1,
                "amount": 0,
                "status": "refunded",
                "reference": app_id,
                "created_at": now().isoformat(),}
            doc_id = _doc.get('id') or str(uuid.uuid4())
            _doc['id'] = doc_id
            await db.collection('transactions').document(doc_id).set(_doc)
        logger.error(f"Document generation failed: {e}")
        raise HTTPException(500, "Document generation failed.")

    # Log usage + record the credit consumption as a transaction (Phase 24/25:
    # transaction history must show actual activity with a type).
    default_base = f"{t['id']}_{now().strftime('%Y%m%d_%H%M%S')}"
    if req.format == "png":
        filename = img_filename  # .png for one page, .zip for multiple pages
    else:
        filename = req.filename or f"{default_base}.{req.format}"
    # Download-integrity + artifact metadata (document artifact / cache safety):
    # every artifact is fingerprinted so an old engine's corrupted output can
    # never be served again — and so we can prove which engine/font built it.
    try:
        raw_bytes = base64.b64decode(b64)
        raw_size = len(raw_bytes)
        artifact_sha = hashlib.sha256(raw_bytes).hexdigest()
    except Exception:
        raw_size = 0
        artifact_sha = ""
    now_iso = now().isoformat()
    created_at_iso = (
        existing_app.get("created_at")
        if is_existing_update and existing_app and existing_app.get("created_at")
        else now_iso
    )
    _doc = {
        "id": app_id,
        "user_id": user["id"],
        "template_id": target_template_id,
        "template_version": t.get("version", 1),
        "template_name": t.get("name_en", ""),
        "case_id": req.case_id,
        "language": req.language,
        "format": req.format,
        "filename": filename,
        "file_size": raw_size,
        "sha256": artifact_sha,
        "generator_version": GENERATOR_VERSION,
        "engine": (gen_meta or {}).get("engine"),
        "font_family": (gen_meta or {}).get("font_family"),
        "font_version": (gen_meta or {}).get("font_version"),
        "values": req.values,
        "form_values": req.form_values if req.form_values is not None else req.values,
        "created_at": created_at_iso,
        "updated_at": now_iso,
    }
    
    tx_doc = {
        "id": str(uuid.uuid4()),
        "user_id": user["id"],
        "type": "document",
        "plan_name": t["name_en"] + (" (Unlimited)" if unlimited else ""),
        "credits": 0 if unlimited else -1,
        "amount": 0,
        "status": "success",
        "reference": app_id,
        "created_at": now_iso,
    }

    # Parallelize post-generation persistence tasks to reduce latency by ~1-1.5 seconds
    if db is not None:
        draft_keys = {f"draft_{user['id']}_{t['id']}_{req.case_id or 'none'}"}
        if req.template_id:
            base_req_tid = re.sub(r"_(gu|en)$", "", req.template_id)
            draft_keys.add(f"draft_{user['id']}_{req.template_id}_{req.case_id or 'none'}")
            draft_keys.add(f"draft_{user['id']}_{base_req_tid}_{req.case_id or 'none'}")
        post_gen_tasks = [
            db.collection('applications').document(app_id).set(_doc),
            *[db.collection('drafts').document(dk).delete() for dk in draft_keys],
        ]
        if not is_existing_update:
            post_gen_tasks.append(db.collection('transactions').document(tx_doc["id"]).set(tx_doc))
        if req.case_id and not is_existing_update:
            post_gen_tasks.append(
                db.collection("cases").document(req.case_id).set({
                    "last_used_template": t["name_en"],
                    "updated_at": now_iso,
                    "application_count": firestore.Increment(1)
                }, merge=True)
            )
        await asyncio.gather(*post_gen_tasks, return_exceptions=True)

    resp = {"filename": filename, "mime_type": mime, "base64": b64, "application_id": app_id}
    if gen_meta:
        resp["artifact"] = gen_meta
    return resp


def _normalize_user_doc(doc_snap) -> dict:
    data = doc_snap.to_dict() or {}
    if not data.get("id"):
        data["id"] = data.get("_id") or doc_snap.id
    return data


async def _resolve_user_application(app_id: str, user_id: str):
    """Resolve an owned application document by Firestore doc.id or body id/_id."""
    if db is None or not app_id or app_id == "undefined":
        raise HTTPException(404, "Application not found")
    direct_ref = db.collection("applications").document(app_id)
    direct_snap = await direct_ref.get()
    if direct_snap.exists:
        data = _normalize_user_doc(direct_snap)
        if data.get("user_id") != user_id:
            raise HTTPException(403, "Not authorized to access this application")
        return direct_ref, data

    async for snap in db.collection("applications").where(filter=firestore.FieldFilter("user_id", "==", user_id)).limit(500).stream():
        data = _normalize_user_doc(snap)
        if snap.id == app_id or data.get("id") == app_id or data.get("_id") == app_id:
            return db.collection("applications").document(snap.id), data

    raise HTTPException(404, "Application not found")


def _assert_application_update_compatible(existing_doc: dict, target_template_id: Optional[str], target_case_id: Optional[str]) -> None:
    if target_template_id:
        existing_base = re.sub(r"_(gu|en)$", "", str(existing_doc.get("template_id") or ""))
        target_base = re.sub(r"_(gu|en)$", "", str(target_template_id or ""))
        if existing_base and target_base and existing_base != target_base:
            raise HTTPException(400, "Cannot update an existing application with a different template type.")
    if (existing_doc.get("case_id") or None) != (target_case_id or None):
        raise HTTPException(400, "Cannot reassign an existing application to a different case.")


async def _delete_user_doc(collection_name: str, target_id: str, user_id: str) -> int:
    """Delete a user-owned doc matching Firestore doc.id, body `id`, or `_id`."""
    if db is None or not target_id or target_id == "undefined":
        return 0
    deleted = 0
    seen_doc_ids = set()

    direct_ref = db.collection(collection_name).document(target_id)
    direct_snap = await direct_ref.get()
    if direct_snap.exists:
        direct_data = direct_snap.to_dict() or {}
        if direct_data.get("user_id") != user_id:
            raise HTTPException(403, "Not authorized to delete this item")
        await direct_ref.delete()
        seen_doc_ids.add(direct_snap.id)
        deleted += 1

    async for snap in db.collection(collection_name).where(filter=firestore.FieldFilter("user_id", "==", user_id)).limit(500).stream():
        if snap.id in seen_doc_ids:
            continue
        data = snap.to_dict() or {}
        if snap.id == target_id or data.get("id") == target_id or data.get("_id") == target_id:
            await db.collection(collection_name).document(snap.id).delete()
            seen_doc_ids.add(snap.id)
            deleted += 1

    return deleted


@api.get("/applications/history")
async def application_history(case_id: Optional[str] = None, user=Depends(get_user)):
    uid = user["id"]
    clean_case_id = (case_id or "").strip() or None
    if clean_case_id:
        try:
            items = [
                _normalize_user_doc(d)
                async for d in db.collection("applications")
                .where(filter=firestore.FieldFilter("user_id", "==", uid))
                .where(filter=firestore.FieldFilter("case_id", "==", clean_case_id))
                .limit(200)
                .stream()
            ]
        except Exception:
            items = [
                _normalize_user_doc(d)
                async for d in db.collection("applications")
                .where(filter=firestore.FieldFilter("user_id", "==", uid))
                .stream()
            ]
            items = [a for a in items if str(a.get("case_id") or "") == clean_case_id][:200]
    else:
        try:
            items = [_normalize_user_doc(d) async for d in db.collection("applications").where(filter=firestore.FieldFilter("user_id", "==", uid)).order_by("created_at", direction=firestore.Query.DESCENDING).limit(200).stream()]
        except Exception:
            items = [_normalize_user_doc(d) async for d in db.collection("applications").where(filter=firestore.FieldFilter("user_id", "==", uid)).limit(200).stream()]
    items.sort(key=lambda a: a.get("updated_at") or a.get("created_at", ""), reverse=True)
    return items


@api.get("/applications/{app_id}")
async def get_application(app_id: str, user=Depends(get_user)):
    _, data = await _resolve_user_application(app_id, user["id"])
    return data


@api.put("/applications/{app_id}")
async def update_application(app_id: str, req: ApplicationUpdateReq, user=Depends(get_user)):
    validate_values_size(req.values)
    if req.form_values is not None:
        validate_values_size(req.form_values)
    doc_ref, existing = await _resolve_user_application(app_id, user["id"])
    target_template_id = req.template_id or existing.get("template_id")
    target_case_id = req.case_id if req.case_id is not None else existing.get("case_id")
    _assert_application_update_compatible(existing, target_template_id, target_case_id)

    now_iso = now().isoformat()
    lang = req.language or existing.get("language") or "gu"
    fmt = existing.get("format") or "pdf"
    base_name = (req.filename or existing.get("filename") or "legal_document").strip()
    if fmt == "png":
        final_name = base_name if base_name.lower().endswith((".png", ".zip")) else f"{base_name}.png"
    elif not base_name.lower().endswith(f".{fmt}"):
        final_name = f"{base_name}.{fmt}"
    else:
        final_name = base_name

    updates = {
        "id": doc_ref.id,
        "template_id": target_template_id,
        "language": lang,
        "values": req.values,
        "form_values": req.form_values if req.form_values is not None else req.values,
        "filename": final_name,
        "updated_at": now_iso,
    }
    await doc_ref.set(updates, merge=True)
    return {"success": True, "application": {**existing, **updates}}


@api.delete("/applications/{app_id}")
async def delete_application(app_id: str, user=Depends(get_user)):
    deleted = await _delete_user_doc("applications", app_id, user["id"])
    return {"success": True, "deleted": deleted}


# ============================================================
# WALLET & PURCHASE
# ============================================================

@api.get("/wallet")
async def get_wallet(user=Depends(get_user)):
    _snap = await db.collection("wallets").where(filter=firestore.FieldFilter("user_id", "==", user["id"])).limit(1).get()
    w = _snap[0].to_dict() if _snap else None
    if not w:
        # Wallet missing — recreate with ZERO balance (not 5).
        # Initial 5 free credits are granted only once via create_new_user() at signup.
        # Re-creating with 5 would allow infinite free credits by deleting the wallet.
        w = {"user_id": user["id"], "balance": 0, "free_credits_granted": 0, "total_used": 0,
             "updated_at": now().isoformat()}
        doc_id = w.get("id") or str(uuid.uuid4())
        w["id"] = doc_id
        await db.collection("wallets").document(doc_id).set(w)
    unlimited = is_unlimited_user(user)
    return {
        "balance": w.get("balance", 0),
        "total_used": w.get("total_used", 0),
        "unlimited": unlimited,
        "unlimited_access": unlimited,
        "is_owner": is_owner_user(user),
        "is_partner": is_partner_user(user),
    }


@api.post("/purchase/mock")
async def mock_purchase(req: PurchaseReq, user=Depends(get_user)):
    """DEV-ONLY mock purchase — never used as the production payment path.
    Resolves plans from the admin-managed plans catalog so admin edits flow
    through; inactive plans cannot be purchased.

    Hard-disabled the moment real payment is available: refused when Razorpay
    keys are configured (the production payment path exists) or when the
    deployment is declared production (ENVIRONMENT=production), so free-credit
    mock purchases can never run in a real paying environment."""
    if _razorpay_enabled() or _PRODUCTION:
        raise HTTPException(
            403,
            "Mock purchases are disabled in this environment. Use the configured payment method.",
        )
    plan = await _get_plan(req.plan_id)
    if not plan or plan.get("active") is False:
        raise HTTPException(404, "Plan not found or inactive")
    txn_id = str(uuid.uuid4())
    wallet_doc = None
    async for _d in db.collection("wallets").where(filter=firestore.FieldFilter("user_id", "==", user["id"])).limit(1).stream():
        wallet_doc = _d
        break
    if wallet_doc:
        await wallet_doc.reference.update({
            "balance": firestore.Increment(plan["credits"]),
            "updated_at": now().isoformat()
        })
    else:
        await db.collection("wallets").document(str(uuid.uuid4())).set({
            "user_id": user["id"],
            "balance": plan["credits"],
            "total_used": 0,
            "updated_at": now().isoformat()
        })
    _doc = {"id": txn_id,
        "user_id": user["id"],
        "plan_id": plan["id"],
        "plan_name": plan["name"],
        "amount": plan["price"],
        "credits": plan["credits"],
        "status": "success",
        "mock": True,
        "created_at": now().isoformat(),}
    doc_id = _doc.get('id') or str(uuid.uuid4())
    _doc['id'] = doc_id
    await db.collection('transactions').document(doc_id).set(_doc)
    _snap = await db.collection("wallets").where(filter=firestore.FieldFilter("user_id", "==", user["id"])).limit(1).get()
    w = _snap[0].to_dict() if _snap else None
    return {"success": True, "transaction_id": txn_id, "balance": w.get("balance", 0)}


# ============================================================
# RAZORPAY PAYMENTS (production path)
# ============================================================


def _razorpay_enabled() -> bool:
    """True only when both Razorpay keys are configured — never a default pair."""
    return bool(RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET)


async def _razorpay_create_order(
    amount_paise: int,
    receipt: str,
    currency: str = "INR",
    notes: Optional[dict] = None,
) -> dict:
    """Create a Razorpay order. Network call isolated here so tests can stub it."""
    if amount_paise < 100:
        raise HTTPException(400, "Amount must be at least 100 paise (1 INR).")
    auth = (RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET)
    payload = {"amount": amount_paise, "currency": currency, "receipt": receipt}
    if notes:
        payload["notes"] = notes
    async with httpx.AsyncClient(timeout=15) as http:
        r = await http.post(
            f"{RAZORPAY_API_BASE}/v1/orders",
            auth=auth,
            json=payload,
        )
    if r.status_code == 401:
        raise HTTPException(401, "Razorpay authentication failed. Please check your API keys.")
    if r.status_code not in (200, 201):
        err_msg = "Payment provider error. Please try again."
        try:
            err_data = r.json()
            if "error" in err_data and "description" in err_data["error"]:
                err_msg = err_data["error"]["description"]
        except Exception:
            pass
        raise HTTPException(500, err_msg)
    data = r.json()
    if not data.get("id"):
        raise HTTPException(500, "Payment provider returned an invalid order.")
    return data


def _razorpay_verify_signature(order_id: str, payment_id: str, signature: str) -> bool:
    """HMAC-SHA256 over '{order_id}|{payment_id}' using the Razorpay key secret."""
    try:
        payload = f"{order_id}|{payment_id}".encode()
        expected = hmac.new(RAZORPAY_KEY_SECRET.encode(), payload, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature)
    except Exception:
        return False


def _validate_razorpay_order_for_plan(
    order: dict,
    plan: dict,
    *,
    entity: Optional[dict] = None,
) -> Optional[str]:
    """Validate order (and optional webhook payment entity) against the authoritative plan price/currency.

    Returns an error reason string on mismatch, or None when valid.
    """
    try:
        expected_paise = int(round(float(plan["price"]) * 100))
    except (TypeError, ValueError, KeyError):
        return "Invalid plan pricing configuration"

    order_curr = order.get("currency")
    if order_curr is not None and str(order_curr).strip().upper() != "INR":
        return "Order currency mismatch"

    recorded_amt = order.get("amount_paise") if order.get("amount_paise") is not None else order.get("amount")
    if recorded_amt is not None:
        try:
            if int(recorded_amt) != expected_paise:
                return "Order amount does not match selected plan"
        except (TypeError, ValueError):
            return "Invalid order amount"

    if entity is not None:
        ent_curr = entity.get("currency")
        if ent_curr is not None and str(ent_curr).strip().upper() != "INR":
            return "Payment currency mismatch"
        ent_amt = entity.get("amount")
        if ent_amt is not None:
            try:
                if int(ent_amt) < expected_paise:
                    return "Payment amount is less than selected plan price"
            except (TypeError, ValueError):
                return "Invalid payment amount"
    return None


def _is_already_exists_error(exc: Exception) -> bool:
    return any("alreadyexists" in cls.__name__.lower() for cls in type(exc).__mro__)


async def _atomic_grant_purchase_credits(
    user_id: str,
    txn_doc_id: str,
    txn_doc: dict,
    credits_to_add: int,
    *,
    lock_store: Optional[dict] = None,
    lookup_field: Optional[str] = None,
    lookup_value: Optional[str] = None,
    conflict_message: str = "Payment has already been claimed by another account.",
    order_id_to_mark: Optional[str] = None,
    order_payment_id: Optional[str] = None,
) -> dict:
    """Atomically grant purchased credits once per payment/token across concurrent callbacks."""
    wallet_ref = await _resolve_wallet_ref(user_id)
    txn_ref = db.collection("transactions").document(txn_doc_id)
    order_ref = db.collection("payment_orders").document(order_id_to_mark) if order_id_to_mark else None
    ts = txn_doc.get("created_at") or now().isoformat()

    async def _find_fallback_existing():
        snap = await txn_ref.get()
        if snap.exists:
            return snap.to_dict() or {}
        if lookup_field and lookup_value:
            async for _d in db.collection("transactions").where(
                filter=firestore.FieldFilter(lookup_field, "==", lookup_value)
            ).limit(1).stream():
                return _d.to_dict() or {}
        return None

    def _compute_order_patch(o_snap, res_obj):
        if o_snap is None:
            return None
        existing_txn = res_obj.get("existing") or {}
        existing_oid = str(existing_txn.get("razorpay_order_id") or "").strip()
        existing_pid = str(existing_txn.get("razorpay_payment_id") or "").strip()
        effective_pid = order_payment_id or existing_pid
        should_mark = not res_obj["already_processed"]
        if not should_mark and (not existing_oid or existing_oid == order_id_to_mark) and o_snap.exists:
            o_data = o_snap.to_dict() or {}
            order_owner = o_data.get("user_id")
            pid_missing = bool(effective_pid and o_data.get("razorpay_payment_id") != effective_pid)
            if order_owner in (None, "", user_id) and (o_data.get("status") != "paid" or pid_missing):
                should_mark = True
        if not should_mark:
            return None
        patch_doc = {"status": "paid", "updated_at": ts}
        if effective_pid:
            patch_doc["razorpay_payment_id"] = effective_pid
        return patch_doc

    def _evaluate(txn_snap, wallet_snap, fallback_existing=None, order_snap=None):
        existing = (txn_snap.to_dict() or {}) if txn_snap.exists else fallback_existing
        if existing:
            if existing.get("user_id") != user_id:
                raise HTTPException(409, conflict_message)
            if str(existing.get("status") or "").lower() in ("refunded", "revoked", "voided"):
                raise HTTPException(409, "This purchase has been refunded or revoked.")
            w_data = wallet_snap.to_dict() if wallet_snap.exists else None
            return None, None, {
                "already_processed": True,
                "balance": int((w_data or {}).get("balance") or 0),
                "existing": existing,
            }
        if order_snap is not None and order_snap.exists:
            o_data = order_snap.to_dict() or {}
            existing_opid = str(o_data.get("razorpay_payment_id") or "").strip()
            if (
                str(o_data.get("status") or "").lower() == "paid"
                and existing_opid
                and order_payment_id
                and existing_opid != order_payment_id
            ):
                raise HTTPException(409, "Order has already been settled with another payment.")
        w_data = wallet_snap.to_dict() if wallet_snap.exists else None
        before_bal = int((w_data or {}).get("balance") or 0)
        after_bal = before_bal + credits_to_add
        wallet_payload = {
            "id": (w_data or {}).get("id") or wallet_ref.id,
            "user_id": user_id,
            "balance": after_bal,
            "total_used": int((w_data or {}).get("total_used") or 0),
            "updated_at": ts,
        }
        full_txn = dict(txn_doc, balance_before=before_bal, balance_after=after_bal)
        return wallet_payload, full_txn, {
            "already_processed": False,
            "balance": after_bal,
            "existing": full_txn,
        }

    order_lock_ctx = (
        _get_keyed_lock(lock_store, f"order:{order_id_to_mark}")
        if (lock_store is not None and order_id_to_mark)
        else nullcontext()
    )
    lock_ctx = _get_keyed_lock(lock_store, txn_doc_id) if lock_store is not None else nullcontext()
    async with order_lock_ctx, lock_ctx:
        fallback_existing = await _find_fallback_existing() if (lookup_field and lookup_value) else None
        tx_factory = getattr(db, "transaction", None)
        used_tx = False
        order_marked_in_tx = False
        result = None
        if callable(tx_factory):
            try:
                @firestore.async_transactional
                async def _txn_exec(tx):
                    t_snap = await txn_ref.get(transaction=tx)
                    w_snap = await wallet_ref.get(transaction=tx)
                    o_snap = await order_ref.get(transaction=tx) if order_ref is not None else None
                    w_payload, full_txn, res = _evaluate(
                        t_snap, w_snap, fallback_existing=fallback_existing, order_snap=o_snap
                    )
                    o_patch = _compute_order_patch(o_snap, res) if order_ref is not None else None
                    if w_payload is not None:
                        tx.set(wallet_ref, w_payload, merge=True)
                    if full_txn is not None:
                        tx.create(txn_ref, full_txn)
                    if o_patch is not None and order_ref is not None:
                        tx.set(order_ref, o_patch, merge=True)
                    return res, bool(o_patch)

                result, order_marked_in_tx = await _txn_exec(tx_factory())
                used_tx = True
            except HTTPException:
                raise
            except (TypeError, AttributeError):
                pass
            except Exception as exc:
                if not _is_already_exists_error(exc):
                    raise
                t_snap = await txn_ref.get()
                w_snap = await wallet_ref.get()
                _, _, result = _evaluate(t_snap, w_snap, fallback_existing=await _find_fallback_existing())
                used_tx = True

        if not used_tx:
            t_snap = await txn_ref.get()
            w_snap = await wallet_ref.get()
            o_snap = await order_ref.get() if order_ref is not None else None
            w_payload, full_txn, result = _evaluate(
                t_snap, w_snap, fallback_existing=fallback_existing, order_snap=o_snap
            )
            if w_payload is not None:
                await wallet_ref.set(w_payload, merge=True)
            if full_txn is not None:
                await txn_ref.set(full_txn)

        u_snap = await db.collection("users").document(user_id).get()
        if u_snap.exists:
            u_data = u_snap.to_dict() or {}
            if not result["already_processed"] or u_data.get("wallet_balance") != result["balance"]:
                await db.collection("users").document(user_id).set(
                    {"wallet_balance": result["balance"], "updated_at": ts}, merge=True
                )
                invalidate_user_session_cache(user_id)

        if order_ref is not None and not order_marked_in_tx:
            o_snap = await order_ref.get()
            order_patch = _compute_order_patch(o_snap, result)
            if order_patch:
                await order_ref.set(order_patch, merge=True)

        return result


@api.post("/create-order")
async def create_order_endpoint(req: CreateOrderReq, user: dict = Depends(get_user)):
    """Standard Razorpay order creation endpoint.
    
    Requires authenticated user and valid active plan_id whose authoritative price matches req.amount.
    Calls POST https://api.razorpay.com/v1/orders.
    Returns: { order_id, amount, currency, key_id }.
    """
    if not _razorpay_enabled():
        raise HTTPException(
            503,
            "Payments are not configured. Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET "
            "in the environment.",
        )
    if req.amount < 100:
        raise HTTPException(400, "Amount must be at least 100 paise (1 INR).")

    currency = (req.currency or "INR").strip().upper()
    if currency != "INR":
        raise HTTPException(400, "Only INR currency is supported.")

    plan_id = (req.plan_id or "").strip()
    if not plan_id:
        raise HTTPException(400, "plan_id is required")
    plan = await _get_plan(plan_id)
    if not plan or plan.get("active") is False:
        raise HTTPException(404, "Plan not found or inactive")

    expected_paise = int(round(float(plan["price"]) * 100))
    if int(req.amount) != expected_paise:
        raise HTTPException(400, "Order amount does not match selected plan")

    receipt = req.receipt or f"nsp_{uuid.uuid4().hex[:16]}"
    rz = await _razorpay_create_order(expected_paise, receipt, currency=currency, notes=req.notes)

    if db is not None:
        order_doc = {
            "id": rz["id"],
            "receipt": receipt,
            "user_id": user["id"],
            "plan_id": plan["id"],
            "plan_name": plan["name"],
            "amount": expected_paise,
            "amount_paise": expected_paise,
            "currency": currency,
            "status": "created",
            "created_at": now().isoformat(),
        }
        await db.collection("payment_orders").document(rz["id"]).set(order_doc)

    return {
        "order_id": rz["id"],
        "amount": expected_paise,
        "currency": currency,
        "key_id": RAZORPAY_KEY_ID,
    }


@api.post("/payments/razorpay/create-order")
async def razorpay_create_order(req: RazorpayCreateOrderReq, user=Depends(get_user)):
    """Create a Razorpay order for a plan. Fails safely (503) when keys are missing."""
    if not _razorpay_enabled():
        raise HTTPException(
            503,
            "Payments are not configured. Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET "
            "in the environment.",
        )
    plan = await _get_plan(req.plan_id)
    if not plan or plan.get("active") is False:
        raise HTTPException(404, "Plan not found or inactive")
    amount_paise = int(round(plan["price"] * 100))
    receipt = f"nsp_{uuid.uuid4().hex[:16]}"
    rz = await _razorpay_create_order(amount_paise, receipt)
    _doc = {"id": rz["id"],
        "receipt": receipt,
        "user_id": user["id"],
        "plan_id": plan["id"],
        "plan_name": plan["name"],
        "amount_paise": amount_paise,
        "currency": "INR",
        "status": "created",
        "created_at": now().isoformat(),}
    doc_id = _doc.get('id') or str(uuid.uuid4())
    _doc['id'] = doc_id
    await db.collection('payment_orders').document(doc_id).set(_doc)
    return {
        "order_id": rz["id"],
        "key_id": RAZORPAY_KEY_ID,
        "amount_paise": amount_paise,
        "currency": "INR",
        "plan": {"id": plan["id"], "name": plan["name"], "credits": plan["credits"]},
    }


@api.post("/payments/razorpay/verify")
async def razorpay_verify(req: RazorpayVerifyReq, user=Depends(get_user)):
    """Server-side verification of the client-side Razorpay checkout.

    Credits are granted ONLY after the payment signature verifies. Idempotent:
    a payment_id that already granted credits returns the existing transaction
    without granting again (duplicate / replay protection).
    """
    if not _razorpay_enabled():
        raise HTTPException(
            503,
            "Payments are not configured. Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET "
            "in the environment.",
        )
    _snap = await db.collection("payment_orders").document(req.order_id).get()
    order = _snap.to_dict() if _snap.exists else None
    if not order:
        raise HTTPException(404, "Order not found")
    if order.get("user_id") != user["id"]:
        raise HTTPException(403, "Order belongs to another user")
    if not _razorpay_verify_signature(req.order_id, req.payment_id, req.signature):
        raise HTTPException(400, "Payment signature verification failed")

    # Authoritative Plan: ALWAYS read plan from saved order to prevent client plan-tampering!
    order_plan_id = order.get("plan_id")
    if not order_plan_id:
        raise HTTPException(400, "Order is missing plan reference")
    if req.plan_id and req.plan_id != order_plan_id:
        logger.warning(f"Plan ID mismatch attempt: req={req.plan_id} vs order={order_plan_id}")
        raise HTTPException(400, "Requested plan does not match order plan")

    plan = await _get_plan(order_plan_id)
    if not plan or plan.get("active") is False:
        raise HTTPException(404, "Plan not found or inactive")

    order_err = _validate_razorpay_order_for_plan(order, plan)
    if order_err:
        raise HTTPException(400, order_err)

    existing_order_pid = str(order.get("razorpay_payment_id") or "").strip()
    if str(order.get("status") or "").lower() == "paid" and existing_order_pid and existing_order_pid != req.payment_id:
        raise HTTPException(409, "Order has already been settled with another payment.")

    # Deterministic Idempotency: doc_id derived directly from razorpay_payment_id
    txn_doc_id = f"rp_{req.payment_id}"
    ts = now().isoformat()
    credits_to_grant = int(plan["credits"])
    txn_doc = {
        "id": txn_doc_id,
        "user_id": user["id"],
        "type": "purchase",
        "plan_id": plan["id"],
        "plan_name": plan["name"],
        "amount": plan["price"],
        "currency": "INR",
        "credits": credits_to_grant,
        "status": "success",
        "provider": "razorpay",
        "razorpay_order_id": req.order_id,
        "razorpay_payment_id": req.payment_id,
        "description": f"{plan['name']} ({credits_to_grant} credits) — Razorpay",
        "created_at": ts,
        "updated_at": ts,
    }
    grant_res = await _atomic_grant_purchase_credits(
        user["id"],
        txn_doc_id,
        txn_doc,
        credits_to_grant,
        lock_store=_RAZORPAY_LOCKS,
        lookup_field="razorpay_payment_id",
        lookup_value=req.payment_id,
        order_id_to_mark=req.order_id,
        order_payment_id=req.payment_id,
    )
    return {
        "success": True,
        "already_processed": bool(grant_res["already_processed"]),
        "transaction_id": grant_res["existing"].get("id", txn_doc_id),
        "balance": grant_res["balance"],
    }


@api.post("/verify-payment")
async def verify_payment_endpoint(req: VerifyPaymentReq, user: dict = Depends(get_user)):
    """Standard Razorpay payment verification endpoint.
    
    Verifies HMAC-SHA256 signature generated over '{order_id}|{payment_id}'
    using RAZORPAY_KEY_SECRET. Requires authenticated user.
    """
    if not _razorpay_enabled():
        raise HTTPException(
            503,
            "Payments are not configured. Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET "
            "in the environment.",
        )
    
    order_id = req.razorpay_order_id or req.order_id
    payment_id = req.razorpay_payment_id or req.payment_id
    signature = req.razorpay_signature or req.signature

    if not order_id or not payment_id or not signature:
        raise HTTPException(
            400,
            "Missing required parameters: order_id, payment_id, and signature are required.",
        )

    # HMAC-SHA256 verification
    if not _razorpay_verify_signature(order_id, payment_id, signature):
        raise HTTPException(400, "Payment signature verification failed")

    order = None
    if db is not None:
        _snap = await db.collection("payment_orders").document(order_id).get()
        order = _snap.to_dict() if _snap.exists else None

    if not order:
        raise HTTPException(404, "Order not found")
    if order.get("user_id") != user["id"]:
        raise HTTPException(403, "Order belongs to another user")

    order_plan_id = order.get("plan_id")
    if not order_plan_id:
        raise HTTPException(400, "Order is missing plan reference")
    if req.plan_id and req.plan_id != order_plan_id:
        raise HTTPException(400, "Requested plan does not match order plan")

    plan = await _get_plan(order_plan_id)
    if not plan or plan.get("active") is False:
        raise HTTPException(404, "Plan not found or inactive")

    order_err = _validate_razorpay_order_for_plan(order, plan)
    if order_err:
        raise HTTPException(400, order_err)

    existing_order_pid = str(order.get("razorpay_payment_id") or "").strip()
    if str(order.get("status") or "").lower() == "paid" and existing_order_pid and existing_order_pid != payment_id:
        raise HTTPException(409, "Order has already been settled with another payment.")

    txn_doc_id = f"rp_{payment_id}"
    ts = now().isoformat()
    credits_to_grant = int(plan["credits"])
    txn_doc = {
        "id": txn_doc_id,
        "user_id": user["id"],
        "type": "purchase",
        "plan_id": plan["id"],
        "plan_name": plan["name"],
        "amount": plan["price"],
        "currency": "INR",
        "credits": credits_to_grant,
        "status": "success",
        "provider": "razorpay",
        "razorpay_order_id": order_id,
        "razorpay_payment_id": payment_id,
        "description": f"{plan['name']} ({credits_to_grant} credits) — Razorpay",
        "created_at": ts,
        "updated_at": ts,
    }
    grant_res = await _atomic_grant_purchase_credits(
        user["id"],
        txn_doc_id,
        txn_doc,
        credits_to_grant,
        lock_store=_RAZORPAY_LOCKS,
        lookup_field="razorpay_payment_id",
        lookup_value=payment_id,
        order_id_to_mark=order_id,
        order_payment_id=payment_id,
    )
    already = bool(grant_res["already_processed"])
    return {
        "success": True,
        "status": "success",
        "verified": True,
        "already_processed": already,
        "message": "Payment already processed" if already else "Payment verified successfully",
        "order_id": order_id,
        "payment_id": payment_id,
        "transaction_id": grant_res["existing"].get("id", txn_doc_id),
        "balance": grant_res["balance"],
    }


@api.post("/payments/razorpay/webhook")
async def razorpay_webhook(request: Request, x_razorpay_signature: str = Header(None)):
    """Razorpay webhook — verifies X-Razorpay-Signature over the RAW request body.

    Handles payment.captured with an idempotent credit grant. All events return
    200 so Razorpay does not retry forever; unknown events are no-ops.
    """
    if not RAZORPAY_WEBHOOK_SECRET:
        raise HTTPException(
            503, "Webhook secret is not configured. Set RAZORPAY_WEBHOOK_SECRET."
        )
    if not x_razorpay_signature:
        raise HTTPException(400, "Missing signature header")
    raw = await request.body()
    expected = hmac.new(
        RAZORPAY_WEBHOOK_SECRET.encode(), raw, hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected, x_razorpay_signature):
        raise HTTPException(400, "Invalid webhook signature")
    try:
        data = json.loads(raw)
    except Exception:
        raise HTTPException(400, "Invalid webhook payload")

    event = data.get("event", "")
    if event != "payment.captured":
        return {"success": True, "handled": False}

    raw_payment = (data.get("payload") or {}).get("payment") or {}
    entity = raw_payment.get("entity") if isinstance(raw_payment.get("entity"), dict) else raw_payment
    payment_id = entity.get("id")
    order_id = entity.get("order_id")
    if not payment_id or not order_id:
        return {"success": True, "handled": False}
    if entity.get("status") and str(entity.get("status")).strip().lower() != "captured":
        return {"success": True, "handled": False}

    # Idempotent grant via deterministic document ID — never credit the same payment twice.
    txn_doc_id = f"rp_{payment_id}"
    _snap = await db.collection("payment_orders").document(order_id).get()
    order = _snap.to_dict() if _snap.exists else None
    if not order:
        # Unknown order (e.g. created before this feature). Accept the event
        # silently and log — the client verify call is the authoritative path.
        logger.warning(f"[RAZORPAY] captured payment {payment_id} for unknown order {order_id}")
        return {"success": True, "handled": False}

    order_user_id = order.get("user_id")
    if not order_user_id:
        logger.warning(f"[RAZORPAY] captured payment {payment_id} for order {order_id} with no user_id")
        return {"success": True, "handled": False}

    plan = await _get_plan(order.get("plan_id") or "")
    if not plan or plan.get("active") is False:
        logger.warning(f"[RAZORPAY] captured payment {payment_id} for missing or inactive plan")
        return {"success": True, "handled": False}

    order_err = _validate_razorpay_order_for_plan(order, plan, entity=entity)
    if order_err:
        logger.warning(f"[RAZORPAY] captured payment {payment_id} rejected for order {order_id}: {order_err}")
        return {"success": True, "handled": False}

    existing_order_pid = str(order.get("razorpay_payment_id") or "").strip()
    if str(order.get("status") or "").lower() == "paid" and existing_order_pid and existing_order_pid != payment_id:
        logger.warning(f"[RAZORPAY] order {order_id} already settled with another payment; ignoring {payment_id}")
        return {"success": True, "handled": False}

    ts = now().isoformat()
    credits_to_grant = int(plan["credits"])
    txn_doc = {
        "id": txn_doc_id,
        "user_id": order_user_id,
        "type": "purchase",
        "plan_id": plan["id"],
        "plan_name": plan["name"],
        "amount": plan["price"],
        "currency": "INR",
        "credits": credits_to_grant,
        "status": "success",
        "provider": "razorpay",
        "razorpay_order_id": order_id,
        "razorpay_payment_id": payment_id,
        "description": f"{plan['name']} ({credits_to_grant} credits) — Razorpay",
        "created_at": ts,
        "updated_at": ts,
    }
    try:
        grant_res = await _atomic_grant_purchase_credits(
            order_user_id,
            txn_doc_id,
            txn_doc,
            credits_to_grant,
            lock_store=_RAZORPAY_LOCKS,
            lookup_field="razorpay_payment_id",
            lookup_value=payment_id,
            order_id_to_mark=order_id,
            order_payment_id=payment_id,
        )
    except HTTPException as exc:
        if exc.status_code == 409:
            logger.warning(f"[RAZORPAY] webhook conflict for order={order_id} payment={payment_id}: {exc.detail}")
            return {"success": True, "handled": False}
        raise
    return {
        "success": True,
        "handled": True,
        "already_processed": bool(grant_res["already_processed"]),
        "balance": grant_res["balance"],
    }


# ============================================================
# GOOGLE PLAY BILLING (Android production digital credit packs)
# ============================================================


def _google_play_credentials() -> Optional[tuple[str, str]]:
    """Extract (client_email, private_key) from env JSON or individual fields; never invented."""
    raw = (GOOGLE_PLAY_SERVICE_ACCOUNT_JSON or "").strip()
    if raw:
        parsed = None
        try:
            parsed = json.loads(raw)
        except Exception:
            try:
                parsed = json.loads(base64.b64decode(raw).decode("utf-8"))
            except Exception:
                parsed = None
        if isinstance(parsed, dict):
            email = str(parsed.get("client_email") or "").strip()
            pkey = str(parsed.get("private_key") or "").replace("\\n", "\n").strip()
            if email and pkey:
                return email, pkey
    email = (GOOGLE_PLAY_CLIENT_EMAIL or "").strip()
    pkey = (GOOGLE_PLAY_PRIVATE_KEY or "").replace("\\n", "\n").strip()
    if email and pkey:
        return email, pkey
    return None


def _google_play_enabled() -> bool:
    return _google_play_credentials() is not None


def _google_play_token_hash(purchase_token: str) -> str:
    return hashlib.sha256(purchase_token.encode("utf-8")).hexdigest()


def _google_play_txn_id(token_hash: str) -> str:
    return f"gp_{token_hash[:32]}"


def _google_play_matches_owner(play_data: dict, user_id: str) -> bool:
    ext_id = str(play_data.get("obfuscatedExternalAccountId") or "").strip()
    if not ext_id:
        return True
    hashed_uid = hashlib.sha256(user_id.encode("utf-8")).hexdigest()
    return hmac.compare_digest(ext_id, user_id) or hmac.compare_digest(ext_id, hashed_uid)


async def _google_play_get_access_token() -> str:
    """Exchange service-account JWT assertion for an AndroidPublisher OAuth2 token."""
    global _google_play_access_token, _google_play_token_expires_at
    now_ts = time.time()
    if _google_play_access_token and now_ts < (_google_play_token_expires_at - 60):
        return _google_play_access_token

    creds = _google_play_credentials()
    if not creds:
        raise HTTPException(
            503,
            "Google Play billing verification is not configured on the server.",
        )
    client_email, private_key = creds
    assertion_claims = {
        "iss": client_email,
        "scope": "https://www.googleapis.com/auth/androidpublisher",
        "aud": GOOGLE_PLAY_TOKEN_URL,
        "iat": int(now_ts),
        "exp": int(now_ts) + 3600,
    }
    try:
        assertion = jwt.encode(assertion_claims, private_key, algorithm="RS256")
    except Exception as exc:
        logger.error(f"[GOOGLE_PLAY] Failed to sign service-account JWT: {type(exc).__name__}")
        raise HTTPException(503, "Google Play billing credentials are invalid.")

    async with httpx.AsyncClient(timeout=15) as http:
        r = await http.post(
            GOOGLE_PLAY_TOKEN_URL,
            data={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": assertion,
            },
        )
    if r.status_code != 200:
        logger.error(f"[GOOGLE_PLAY] OAuth token exchange failed with status={r.status_code}")
        raise HTTPException(502, "Google Play verification service authentication failed.")
    data = r.json()
    access_token = str(data.get("access_token") or "").strip()
    if not access_token:
        raise HTTPException(502, "Google Play verification returned an empty access token.")
    expires_in = max(120, int(data.get("expires_in") or 3600))
    _google_play_access_token = access_token
    _google_play_token_expires_at = now_ts + expires_in
    return access_token


async def _google_play_get_product_purchase(package_name: str, product_id: str, purchase_token: str) -> dict:
    """Fetch authoritative purchase state from Google Play Developer API."""
    from urllib.parse import quote as _url_quote

    access_token = await _google_play_get_access_token()
    url = (
        f"{GOOGLE_PLAY_ANDROIDPUBLISHER_BASE.rstrip('/')}/androidpublisher/v3/applications/"
        f"{_url_quote(package_name, safe='')}/purchases/products/"
        f"{_url_quote(product_id, safe='')}/tokens/{_url_quote(purchase_token, safe='')}"
    )
    async with httpx.AsyncClient(timeout=15) as http:
        r = await http.get(url, headers={"Authorization": f"Bearer {access_token}"})
    if r.status_code == 200:
        return r.json()
    if r.status_code in (401, 403):
        logger.error(f"[GOOGLE_PLAY] purchases.products.get auth error status={r.status_code}")
        raise HTTPException(502, "Google Play verification service authorization failed.")
    if r.status_code in (400, 404, 410):
        raise HTTPException(400, "Invalid or unrecognized Google Play purchase token.")
    logger.error(f"[GOOGLE_PLAY] purchases.products.get upstream status={r.status_code}")
    raise HTTPException(502, "Unable to verify purchase with Google Play right now.")


async def _google_play_consume_product_purchase(package_name: str, product_id: str, purchase_token: str) -> bool:
    """Consume a verified consumable Google Play purchase so the user can buy again."""
    from urllib.parse import quote as _url_quote

    access_token = await _google_play_get_access_token()
    url = (
        f"{GOOGLE_PLAY_ANDROIDPUBLISHER_BASE.rstrip('/')}/androidpublisher/v3/applications/"
        f"{_url_quote(package_name, safe='')}/purchases/products/"
        f"{_url_quote(product_id, safe='')}/tokens/{_url_quote(purchase_token, safe='')}:consume"
    )
    try:
        async with httpx.AsyncClient(timeout=15) as http:
            r = await http.post(url, headers={"Authorization": f"Bearer {access_token}"})
        if r.status_code in (200, 204):
            return True
        logger.warning(f"[GOOGLE_PLAY] consume returned status={r.status_code} product={product_id}")
        return False
    except Exception as exc:
        logger.warning(f"[GOOGLE_PLAY] consume exception product={product_id}: {type(exc).__name__}")
        return False


async def _google_play_list_voided_purchases(package_name: str, start_time_ms: Optional[int] = None) -> list[dict]:
    """List voided/refunded purchases from Google Play Developer API."""
    from urllib.parse import quote as _url_quote

    access_token = await _google_play_get_access_token()
    url = (
        f"{GOOGLE_PLAY_ANDROIDPUBLISHER_BASE.rstrip('/')}/androidpublisher/v3/applications/"
        f"{_url_quote(package_name, safe='')}/purchases/voidedpurchases"
    )
    params = {}
    if start_time_ms is not None:
        params["startTime"] = str(int(start_time_ms))
    async with httpx.AsyncClient(timeout=20) as http:
        r = await http.get(url, headers={"Authorization": f"Bearer {access_token}"}, params=params)
    if r.status_code != 200:
        logger.error(f"[GOOGLE_PLAY] voidedpurchases failed status={r.status_code}")
        raise HTTPException(502, "Failed to query Google Play voided purchases.")
    data = r.json()
    return list(data.get("voidedPurchases") or [])


async def _resolve_wallet_ref(user_id: str):
    existing_wallet_ref = None
    async for _w in db.collection("wallets").where(filter=firestore.FieldFilter("user_id", "==", user_id)).limit(1).stream():
        existing_wallet_ref = _w.reference if hasattr(_w, "reference") else db.collection("wallets").document(_w.id)
        break
    return existing_wallet_ref or db.collection("wallets").document(user_id)


async def _atomic_google_play_grant(
    user_id: str,
    txn_doc_id: str,
    txn_doc: dict,
    credits_to_add: int,
    *,
    acquire_lock: bool = True,
) -> dict:
    """Atomically grant credits and record Google Play transaction exactly once."""
    return await _atomic_grant_purchase_credits(
        user_id,
        txn_doc_id,
        txn_doc,
        credits_to_add,
        lock_store=_GOOGLE_PLAY_LOCKS if acquire_lock else None,
        conflict_message="Purchase token has already been claimed by another account.",
    )


async def _reverse_google_play_purchase(
    *,
    purchase_token: Optional[str] = None,
    purchase_token_hash: Optional[str] = None,
    order_id: Optional[str] = None,
    reason: str = "voided",
    status: str = "refunded",
) -> dict:
    """Idempotently revoke/refund a Google Play purchase and adjust wallet credits safely."""
    if db is None:
        raise HTTPException(503, "Database service unavailable")

    tok_hash = purchase_token_hash or (_google_play_token_hash(purchase_token) if purchase_token else None)
    orig_snap = None
    if tok_hash:
        orig_doc_id = _google_play_txn_id(tok_hash)
        snap = await db.collection("transactions").document(orig_doc_id).get()
        if snap.exists:
            orig_snap = snap
    if orig_snap is None and order_id:
        async for _d in db.collection("transactions").where(
            filter=firestore.FieldFilter("google_play_order_id", "==", order_id)
        ).limit(1).stream():
            orig_snap = _d
            break

    if orig_snap is None or not orig_snap.exists:
        return {"reversed": False, "already_reversed": False, "reason": "transaction_not_found"}

    orig = orig_snap.to_dict() or {}
    orig_doc_id = orig.get("id") or orig_snap.id
    user_id = orig.get("user_id")
    if not user_id:
        return {"reversed": False, "already_reversed": False, "reason": "missing_user"}

    async with _get_keyed_lock(_GOOGLE_PLAY_LOCKS, f"rev:{orig_doc_id}"):
        latest_orig_snap = await db.collection("transactions").document(orig_doc_id).get()
        latest_orig = latest_orig_snap.to_dict() if latest_orig_snap.exists else orig
        rev_doc_id = f"gp_rev_{orig_doc_id}"
        rev_snap = await db.collection("transactions").document(rev_doc_id).get()
        if str(latest_orig.get("status") or "").lower() in ("refunded", "revoked", "voided") or rev_snap.exists:
            return {"reversed": False, "already_reversed": True, "transaction_id": orig_doc_id}

        wallet_ref = await _resolve_wallet_ref(user_id)
        orig_ref = db.collection("transactions").document(orig_doc_id)
        rev_ref = db.collection("transactions").document(rev_doc_id)
        ts = now().isoformat()
        orig_credits = max(0, int(latest_orig.get("credits") or 0))

        def _evaluate_rev(o_snap, r_snap, w_snap):
            o_data = o_snap.to_dict() if o_snap.exists else latest_orig
            if r_snap.exists or str(o_data.get("status") or "").lower() in ("refunded", "revoked", "voided"):
                return None, None, None, {"reversed": False, "already_reversed": True, "transaction_id": orig_doc_id}
            w_data = w_snap.to_dict() if w_snap.exists else None
            current_bal = max(0, int((w_data or {}).get("balance") or 0))
            deduct = min(current_bal, orig_credits)
            new_bal = max(0, current_bal - deduct)
            deficit = max(0, orig_credits - deduct)
            orig_patch = {
                "status": status,
                "reversed_at": ts,
                "reversal_reason": reason,
                "credits_reversed": deduct,
                "wallet_deficit_credits": deficit,
                "updated_at": ts,
            }
            wallet_patch = None
            if w_data is not None:
                wallet_patch = {
                    "balance": new_bal,
                    "updated_at": ts,
                }
            rev_doc = {
                "id": rev_doc_id,
                "user_id": user_id,
                "type": "refund",
                "provider": "google_play",
                "status": status,
                "amount": 0,
                "credits": -deduct,
                "original_transaction_id": orig_doc_id,
                "google_play_order_id": o_data.get("google_play_order_id"),
                "google_play_product_id": o_data.get("google_play_product_id"),
                "plan_id": o_data.get("plan_id"),
                "plan_name": o_data.get("plan_name"),
                "description": f"Google Play purchase {status} ({o_data.get('plan_name') or 'Credit Pack'})",
                "created_at": ts,
            }
            return orig_patch, wallet_patch, rev_doc, {
                "reversed": True,
                "already_reversed": False,
                "transaction_id": orig_doc_id,
                "reversal_id": rev_doc_id,
                "credits_reversed": deduct,
                "balance": new_bal,
                "deficit": deficit,
            }

        tx_factory = getattr(db, "transaction", None)
        if callable(tx_factory):
            try:
                @firestore.async_transactional
                async def _txn_rev(tx):
                    o_snap = await orig_ref.get(transaction=tx)
                    r_snap = await rev_ref.get(transaction=tx)
                    w_snap = await wallet_ref.get(transaction=tx)
                    orig_patch, wallet_patch, rev_doc, res = _evaluate_rev(o_snap, r_snap, w_snap)
                    if orig_patch is not None:
                        tx.set(orig_ref, orig_patch, merge=True)
                    if wallet_patch is not None:
                        tx.set(wallet_ref, wallet_patch, merge=True)
                    if rev_doc is not None:
                        tx.create(rev_ref, rev_doc)
                    return res

                res = await _txn_rev(tx_factory())
                if res.get("reversed"):
                    u_snap = await db.collection("users").document(user_id).get()
                    if u_snap.exists:
                        await db.collection("users").document(user_id).set(
                            {"wallet_balance": res["balance"], "updated_at": ts}, merge=True
                        )
                return res
            except (TypeError, AttributeError):
                pass

        async with _get_keyed_lock(_GOOGLE_PLAY_LOCKS, f"wallet:{user_id}"):
            o_snap = await orig_ref.get()
            r_snap = await rev_ref.get()
            w_snap = await wallet_ref.get()
            orig_patch, wallet_patch, rev_doc, res = _evaluate_rev(o_snap, r_snap, w_snap)
            if orig_patch is not None:
                await orig_ref.set(orig_patch, merge=True)
            if wallet_patch is not None:
                await wallet_ref.set(wallet_patch, merge=True)
            if rev_doc is not None:
                await rev_ref.set(rev_doc)
            if res.get("reversed"):
                u_snap = await db.collection("users").document(user_id).get()
                if u_snap.exists:
                    await db.collection("users").document(user_id).set(
                        {"wallet_balance": res["balance"], "updated_at": ts}, merge=True
                    )
            return res


@api.get("/payments/google-play/config")
async def google_play_config():
    """Return Android Google Play SKU mapping and availability metadata."""
    plans_list = await _load_plans()
    plans_by_id = {p["id"]: p for p in plans_list}
    products = []
    for sku, cfg in GOOGLE_PLAY_PRODUCT_MAP.items():
        plan = plans_by_id.get(cfg["plan_id"]) or await _get_plan(cfg["plan_id"])
        if not plan or plan.get("active") is False:
            continue
        enabled_android = bool(cfg.get("enabled_android", True))
        products.append({
            "product_id": sku,
            "plan_id": plan["id"],
            "plan_name": plan["name"],
            "credits": int(plan["credits"]),
            "web_price_inr": plan.get("price"),
            "enabled_android": enabled_android,
            "unavailable_reason": None if enabled_android else cfg.get("unavailable_reason"),
        })
    return {
        "package_name": GOOGLE_PLAY_PACKAGE_NAME,
        "verification_configured": _google_play_enabled(),
        "products": products,
    }


@api.post("/payments/google-play/verify")
async def google_play_verify(req: GooglePlayVerifyReq, user=Depends(get_user)):
    """Verify a Google Play consumable purchase server-side and grant credits atomically."""
    if db is None:
        raise HTTPException(503, "Database service unavailable")
    if not _google_play_enabled():
        raise HTTPException(503, "Google Play billing verification is not configured on the server.")

    req_pkg = (req.package_name or GOOGLE_PLAY_PACKAGE_NAME).strip()
    if req_pkg != GOOGLE_PLAY_PACKAGE_NAME:
        raise HTTPException(400, "Package name does not match this application.")

    sku_cfg = GOOGLE_PLAY_PRODUCT_MAP.get(req.product_id)
    if not sku_cfg:
        raise HTTPException(400, "Unknown Google Play product ID.")

    mapped_plan_id = sku_cfg["plan_id"]
    if req.plan_id and req.plan_id != mapped_plan_id:
        raise HTTPException(400, "Requested plan does not match Google Play product.")

    plan = await _get_plan(mapped_plan_id)
    if not plan or plan.get("active") is False:
        raise HTTPException(404, "Plan not found or inactive.")

    token_hash = _google_play_token_hash(req.purchase_token)
    txn_doc_id = _google_play_txn_id(token_hash)

    async with _get_keyed_lock(_GOOGLE_PLAY_LOCKS, txn_doc_id):
        # Fast idempotent / cross-user replay check before external Play call
        existing_snap = await db.collection("transactions").document(txn_doc_id).get()
        existing = existing_snap.to_dict() if existing_snap.exists else None
        if not existing:
            async for _d in db.collection("transactions").where(
                filter=firestore.FieldFilter("google_play_token_hash", "==", token_hash)
            ).limit(1).stream():
                existing = _d.to_dict()
                break

        if existing:
            if existing.get("user_id") != user["id"]:
                raise HTTPException(409, "Purchase token has already been claimed by another account.")
            status_val = str(existing.get("status") or "").lower()
            if status_val in ("refunded", "revoked", "voided"):
                raise HTTPException(409, "This purchase has been refunded or revoked.")
            consumed_on_play = bool(existing.get("consumed_on_play"))
            if not consumed_on_play:
                consumed_on_play = await _google_play_consume_product_purchase(
                    GOOGLE_PLAY_PACKAGE_NAME, req.product_id, req.purchase_token
                )
                if consumed_on_play:
                    await db.collection("transactions").document(existing.get("id") or txn_doc_id).set(
                        {"consumed_on_play": True, "consumed_at": now().isoformat()}, merge=True
                    )
            w_ref = await _resolve_wallet_ref(user["id"])
            w_snap = await w_ref.get()
            bal = int((w_snap.to_dict() or {}).get("balance") or 0) if w_snap.exists else 0
            return {
                "success": True,
                "verified": True,
                "pending": False,
                "already_processed": True,
                "should_consume": True,
                "consumed_on_play": consumed_on_play,
                "transaction_id": existing.get("id") or txn_doc_id,
                "order_id": existing.get("google_play_order_id"),
                "product_id": req.product_id,
                "plan_id": plan["id"],
                "credits": int(plan["credits"]),
                "balance": bal,
                "message": "Purchase already processed.",
            }

        # Verify authoritative purchase state with Google Play Developer API
        play_data = await _google_play_get_product_purchase(
            GOOGLE_PLAY_PACKAGE_NAME, req.product_id, req.purchase_token
        )
        if not _google_play_matches_owner(play_data, user["id"]):
            raise HTTPException(403, "Purchase belongs to a different user account.")

        try:
            purchase_state = int(play_data.get("purchaseState", -1))
        except (TypeError, ValueError):
            purchase_state = -1

        if purchase_state == 2:
            w_ref = await _resolve_wallet_ref(user["id"])
            w_snap = await w_ref.get()
            bal = int((w_snap.to_dict() or {}).get("balance") or 0) if w_snap.exists else 0
            return JSONResponse(
                status_code=202,
                content={
                    "success": False,
                    "verified": False,
                    "pending": True,
                    "already_processed": False,
                    "should_consume": False,
                    "status": "pending",
                    "product_id": req.product_id,
                    "plan_id": plan["id"],
                    "credits": 0,
                    "balance": bal,
                    "message": "Payment is pending confirmation on Google Play. Credits will be added once payment completes.",
                },
            )
        if purchase_state == 1:
            raise HTTPException(400, "Google Play reports this purchase was canceled.")
        if purchase_state != 0:
            raise HTTPException(400, "Google Play purchase is not in a completed state.")

        play_order_id = str(play_data.get("orderId") or req.order_id or "").strip()
        ts = now().isoformat()
        credits_to_grant = int(plan["credits"])
        txn_payload = {
            "id": txn_doc_id,
            "user_id": user["id"],
            "type": "purchase",
            "plan_id": plan["id"],
            "plan_name": plan["name"],
            "amount": plan["price"],
            "currency": "INR",
            "credits": credits_to_grant,
            "status": "success",
            "provider": "google_play",
            "google_play_product_id": req.product_id,
            "google_play_order_id": play_order_id,
            "google_play_token_hash": token_hash,
            "google_play_purchase_time_ms": play_data.get("purchaseTimeMillis"),
            "consumed_on_play": False,
            "description": f"{plan['name']} ({credits_to_grant} credits) — Google Play",
            "created_at": ts,
            "updated_at": ts,
        }
        grant_res = await _atomic_google_play_grant(
            user["id"], txn_doc_id, txn_payload, credits_to_grant, acquire_lock=False
        )
        # Consume ONLY after atomic verification & credit grant succeeded
        consumption_state = int(play_data.get("consumptionState", 0) or 0)
        consumed_on_play = consumption_state == 1
        if not consumed_on_play:
            consumed_on_play = await _google_play_consume_product_purchase(
                GOOGLE_PLAY_PACKAGE_NAME, req.product_id, req.purchase_token
            )
        if consumed_on_play:
            await db.collection("transactions").document(txn_doc_id).set(
                {"consumed_on_play": True, "consumed_at": now().isoformat()}, merge=True
            )

        return {
            "success": True,
            "verified": True,
            "pending": False,
            "already_processed": bool(grant_res["already_processed"]),
            "should_consume": True,
            "consumed_on_play": consumed_on_play,
            "transaction_id": txn_doc_id,
            "order_id": play_order_id,
            "product_id": req.product_id,
            "plan_id": plan["id"],
            "credits": credits_to_grant,
            "balance": grant_res["balance"],
            "message": "Purchase already processed." if grant_res["already_processed"] else "Google Play purchase verified.",
        }


@api.post("/payments/google-play/rtdn")
async def google_play_rtdn_webhook(
    request: Request,
    token: Optional[str] = None,
    x_goog_channel_token: Optional[str] = Header(None),
):
    """Handle Google Play Real-Time Developer Notifications (voided/refunded/canceled one-time purchases)."""
    if not GOOGLE_PLAY_WEBHOOK_SECRET:
        raise HTTPException(503, "Google Play RTDN webhook secret is not configured.")
    supplied = (x_goog_channel_token or token or "").strip()
    if not supplied or not hmac.compare_digest(supplied, GOOGLE_PLAY_WEBHOOK_SECRET):
        raise HTTPException(401, "Invalid Google Play RTDN webhook token.")

    try:
        envelope = await request.json()
    except Exception:
        raise HTTPException(400, "Invalid RTDN payload")

    msg = envelope.get("message") if isinstance(envelope.get("message"), dict) else {}
    raw_b64 = msg.get("data")
    payload = envelope
    if isinstance(raw_b64, str) and raw_b64.strip():
        try:
            payload = json.loads(base64.b64decode(raw_b64).decode("utf-8"))
        except Exception:
            raise HTTPException(400, "Invalid base64 RTDN data payload")

    if isinstance(payload.get("voidedPurchaseNotification"), dict):
        vp = payload["voidedPurchaseNotification"]
        res = await _reverse_google_play_purchase(
            purchase_token=vp.get("purchaseToken"),
            order_id=vp.get("orderId"),
            reason=f"rtdn_refund_type_{vp.get('refundType', 'unknown')}",
            status="refunded",
        )
        return {"success": True, "handled": True, "event": "voidedPurchaseNotification", **res}

    otp = payload.get("oneTimeProductNotification")
    if isinstance(otp, dict):
        n_type = int(otp.get("notificationType") or 0)
        # 2 = CANCELED / REVOKED
        if n_type == 2 and otp.get("purchaseToken"):
            res = await _reverse_google_play_purchase(
                purchase_token=otp.get("purchaseToken"),
                reason="rtdn_one_time_canceled",
                status="revoked",
            )
            return {"success": True, "handled": True, "event": "oneTimeProductCanceled", **res}

    return {"success": True, "handled": False}


@api.get("/transactions")
async def transactions(user=Depends(get_user)):
    try:
        items = [d.to_dict() async for d in db.collection("transactions").where(filter=firestore.FieldFilter("user_id", "==", user["id"])).order_by("created_at", direction=firestore.Query.DESCENDING).limit(200).stream()]
    except Exception:
        items = [d.to_dict() async for d in db.collection("transactions").where(filter=firestore.FieldFilter("user_id", "==", user["id"])).limit(200).stream()]
        items.sort(key=lambda a: a.get("created_at", ""), reverse=True)
    return items


# ============================================================
# REFERRAL
# ============================================================

@api.get("/referral/me")

async def referral_me(user=Depends(get_user)):
    code = user.get("referral_code")
    if not code:
        code = await gen_referral_code()
        await db.collection('users').document(user["id"]).set({"referral_code": code}, merge=True)
    try:
        refs = [d.to_dict() async for d in db.collection('referrals').where(filter=firestore.FieldFilter('referrer_id', '==', user["id"])).order_by('created_at', direction=firestore.Query.DESCENDING).limit(500).stream()]
    except Exception:
        refs = [d.to_dict() async for d in db.collection('referrals').where(filter=firestore.FieldFilter('referrer_id', '==', user["id"])).limit(500).stream()]
        refs.sort(key=lambda r: r.get("created_at", ""), reverse=True)
    total_reward = sum(r.get("reward", 0) for r in refs)
    return {
        "referral_code": code,
        "reward_per_referral": REFERRAL_REWARD,
        "total_referred": len(refs),
        "total_reward_credits": total_reward,
        "referrals": refs,
    }


@api.get("/coupon/status")
async def get_coupon_status(code: str = "LAUNCH50"):
    """Check availability and remaining claims for promotional launch coupons."""
    clean_code = (code or "LAUNCH50").strip().upper()
    if clean_code not in LAUNCH_COUPON_CODES:
        raise HTTPException(404, f"Coupon '{code}' not found")
    
    current_claims = 0
    if db is not None:
        try:
            coupon_snap = await db.collection("coupons").document(clean_code).get()
            if coupon_snap.exists:
                current_claims = (coupon_snap.to_dict() or {}).get("claimed_count", 0)
        except Exception:
            current_claims = 0
    
    remaining = max(0, LAUNCH_COUPON_MAX_CLAIMS - current_claims)
    return {
        "code": clean_code,
        "credit_reward": LAUNCH_COUPON_CREDITS,
        "max_claims": LAUNCH_COUPON_MAX_CLAIMS,
        "claimed_count": current_claims,
        "remaining": remaining,
        "is_active": remaining > 0,
    }


# ============================================================
# COURT FAVOURITES
# ============================================================

@api.get("/favourites/courts")
async def get_fav_courts(user=Depends(get_user)):
    return {"favourite_courts": user.get("favourite_courts") or []}


@api.post("/favourites/courts/{court_id}")
async def add_fav_court(court_id: str, user=Depends(get_user)):
    if court_id not in _COURT_MAP:
        raise HTTPException(404, "Court not found")
    await db.collection('users').document(user["id"]).update({'favourite_courts': firestore.ArrayUnion([court_id])})
    u = (await db.collection('users').document(user["id"]).get()).to_dict()
    return {"favourite_courts": u.get("favourite_courts") or []}


@api.delete("/favourites/courts/{court_id}")
async def remove_fav_court(court_id: str, user=Depends(get_user)):
    await db.collection('users').document(user["id"]).update({'favourite_courts': firestore.ArrayRemove([court_id])})
    u = (await db.collection('users').document(user["id"]).get()).to_dict()
    return {"favourite_courts": u.get("favourite_courts") or []}


# ============================================================
# TEMPLATE FAVOURITES & ORDERING
# ============================================================

@api.get("/favourites/templates")
async def get_fav_templates(user=Depends(get_user)):
    deleted_ids = await _get_deleted_template_ids()
    favs = user.get("favourite_templates") or []
    favs = [f for f in favs if f not in deleted_ids and f"{f}_gu" not in deleted_ids and f"{f}_en" not in deleted_ids]
    return {"favourite_templates": favs}


@api.post("/favourites/templates/{template_id}")
async def add_fav_template(template_id: str, user=Depends(get_user)):
    all_tpls = await _get_published_templates()
    if not any(t["id"] == template_id for t in all_tpls):
        raise HTTPException(404, "Template not found")
    await db.collection('users').document(user["id"]).update({'favourite_templates': firestore.ArrayUnion([template_id])})
    u = (await db.collection('users').document(user["id"]).get()).to_dict()
    return {"favourite_templates": u.get("favourite_templates") or []}


@api.delete("/favourites/templates/{template_id}")
async def remove_fav_template(template_id: str, user=Depends(get_user)):
    await db.collection('users').document(user["id"]).update({'favourite_templates': firestore.ArrayRemove([template_id])})
    u = (await db.collection('users').document(user["id"]).get()).to_dict()
    return {"favourite_templates": u.get("favourite_templates") or []}


@api.get("/user/template-preferences")
async def get_template_preferences(user=Depends(get_user)):
    deleted_ids = await _get_deleted_template_ids()
    favs = user.get("favourite_templates") or []
    favs = [f for f in favs if f not in deleted_ids and f"{f}_gu" not in deleted_ids and f"{f}_en" not in deleted_ids]
    order = user.get("template_order") or []
    order = [o for o in order if o not in deleted_ids and f"{o}_gu" not in deleted_ids and f"{o}_en" not in deleted_ids]
    return {
        "favourite_templates": favs,
        "template_order": order,
    }


class TemplateOrderReq(BaseModel):
    template_order: list[str]


@api.put("/user/template-order")
async def update_template_order(req: TemplateOrderReq, user=Depends(get_user)):
    await db.collection('users').document(user["id"]).set({"template_order": req.template_order}, merge=True)
    u = (await db.collection('users').document(user["id"]).get()).to_dict()
    return {
        "favourite_templates": u.get("favourite_templates") or [],
        "template_order": u.get("template_order") or [],
    }


@api.get("/catalog/template-order")
async def get_catalog_template_order():
    order = await _get_setting("template_display_order")
    if isinstance(order, str):
        try:
            order = json.loads(order)
        except Exception:
            order = None
    if order is None or not isinstance(order, list):
        order = _SETTING_DEFAULTS["template_display_order"]
    deleted_ids = await _get_deleted_template_ids()
    order = [x for x in order if x not in deleted_ids and f"{x}_gu" not in deleted_ids and f"{x}_en" not in deleted_ids]
    for active_id in _SETTING_DEFAULTS["template_display_order"]:
        if active_id not in deleted_ids and active_id not in order and f"{active_id}_gu" not in order and f"{active_id}_en" not in order:
            order.append(active_id)
    return {"template_order": order}




# ============================================================
# DRAFTS
# ============================================================

@api.post("/drafts")
async def save_draft(req: DraftSave, user=Depends(get_user)):
    t = (await db.collection('templates').document(req.template_id).get()).to_dict()
    template_name = t["name_en"] if t else req.template_id
    template_version = req.template_version or (t.get("version", 1) if t else 1)
    # Upsert using a deterministic ID based on the composite key
    draft_id = f"draft_{user['id']}_{req.template_id}_{req.case_id or 'none'}"
    doc_data = {
        "id": draft_id,
        "user_id": user["id"],
        "template_id": req.template_id,
        "case_id": req.case_id,
        "template_version": template_version,
        "language": req.language,
        "values": req.values,
        "template_name": template_name,
        "updated_at": now().isoformat(),
    }
    
    # We don't want to overwrite created_at if it exists
    _existing = (await db.collection('drafts').document(draft_id).get()).to_dict()
    if not _existing:
        doc_data["created_at"] = doc_data["updated_at"]
        
    await db.collection('drafts').document(draft_id).set(doc_data, merge=True)
    return {"success": True}


@api.get("/drafts")
async def list_drafts(case_id: Optional[str] = None, user=Depends(get_user)):
    uid = user["id"]
    clean_case_id = (case_id or "").strip() or None
    if clean_case_id:
        try:
            items = [
                _normalize_user_doc(d)
                async for d in db.collection("drafts")
                .where(filter=firestore.FieldFilter("user_id", "==", uid))
                .where(filter=firestore.FieldFilter("case_id", "==", clean_case_id))
                .limit(100)
                .stream()
            ]
        except Exception:
            items = [
                _normalize_user_doc(d)
                async for d in db.collection("drafts")
                .where(filter=firestore.FieldFilter("user_id", "==", uid))
                .stream()
            ]
            items = [d for d in items if str(d.get("case_id") or "") == clean_case_id][:100]
        items.sort(key=lambda d: d.get("updated_at") or "", reverse=True)
        return items
    try:
        items = [_normalize_user_doc(d) async for d in db.collection('drafts').where(filter=firestore.FieldFilter('user_id', '==', uid)).order_by('updated_at', direction=firestore.Query.DESCENDING).limit(50).stream()]
    except Exception:
        items = [_normalize_user_doc(d) async for d in db.collection('drafts').where(filter=firestore.FieldFilter('user_id', '==', uid)).limit(50).stream()]
        items.sort(key=lambda d: d.get("updated_at") or "", reverse=True)
    return items


@api.delete("/drafts/{draft_id}")
async def delete_draft(draft_id: str, user=Depends(get_user)):
    deleted = await _delete_user_doc("drafts", draft_id, user["id"])
    return {"success": True, "deleted": deleted}


# ============================================================
# NOTIFICATIONS & ANNOUNCEMENTS
# ============================================================

class AnnouncementReq(BaseModel):
    title: str
    message: str
    priority: Optional[str] = "normal"
    link: Optional[str] = None


@api.get("/notifications")
async def list_notifications(user=Depends(get_user)):
    try:
        user_notes = [
            d.to_dict() async for d in db.collection('notifications')
            .where(filter=firestore.FieldFilter('user_id', '==', user["id"]))
            .limit(50)
            .stream()
        ]
        broadcast_notes = [
            d.to_dict() async for d in db.collection('notifications')
            .where(filter=firestore.FieldFilter('user_id', '==', 'all'))
            .limit(20)
            .stream()
        ]
        all_notes = user_notes + broadcast_notes
    except Exception:
        all_notes = []

    if not all_notes:
        welcome = {
            "id": f"notif_welcome_{user['id']}",
            "user_id": user["id"],
            "title": "Welcome to NyaySetu Pro",
            "message": "Complete your advocate profile with Bar Council details to unlock Gujarati & English court documents.",
            "type": "welcome",
            "read": False,
            "created_at": now().isoformat()
        }
        try:
            await db.collection('notifications').document(welcome["id"]).set(welcome)
            all_notes = [welcome]
        except Exception:
            all_notes = [welcome]

    all_notes.sort(key=lambda n: n.get("created_at") or "", reverse=True)
    unread_count = sum(1 for n in all_notes if not n.get("read"))
    return {"notifications": all_notes, "unread_count": unread_count}


@api.post("/notifications/{notification_id}/read")
async def mark_notification_read(notification_id: str, user=Depends(get_user)):
    try:
        _snap = await db.collection('notifications').document(notification_id).get()
        if _snap.exists:
            n = _snap.to_dict()
            if n.get("user_id") in (user["id"], "all"):
                await db.collection('notifications').document(notification_id).set({
                    "read": True,
                    "read_at": now().isoformat()
                }, merge=True)
    except Exception:
        pass
    return {"success": True}


@api.post("/notifications/read-all")
async def mark_all_notifications_read(user=Depends(get_user)):
    try:
        snaps = [
            d async for d in db.collection('notifications')
            .where(filter=firestore.FieldFilter('user_id', '==', user["id"]))
            .stream()
        ]
        for s in snaps:
            await s.reference.set({"read": True, "read_at": now().isoformat()}, merge=True)
    except Exception:
        pass
    return {"success": True}


@api.post("/admin/announcements")
async def create_announcement(req: AnnouncementReq, user=Depends(get_user)):
    if user.get("role") != "admin":
        raise HTTPException(403, "Admin privileges required")
    notif_id = f"ann_{str(uuid.uuid4())[:8]}"
    doc = {
        "id": notif_id,
        "user_id": "all",
        "title": req.title.strip(),
        "message": req.message.strip(),
        "priority": req.priority or "normal",
        "link": req.link,
        "type": "announcement",
        "read": False,
        "created_at": now().isoformat(),
        "created_by": user["id"]
    }
    await db.collection('notifications').document(notif_id).set(doc)
    return {"success": True, "notification": doc}


# ============================================================
# USER FEEDBACK & ADMIN REPLIES
# ============================================================

IST_TZ = timezone(timedelta(hours=5, minutes=30))
FEEDBACK_CATEGORIES = {"general", "feature", "bug", "template", "other"}


def _iso_month_ist(ts: Optional[str]) -> Optional[str]:
    """Extract YYYY-MM in IST (+05:30) from an ISO-8601 timestamp string."""
    if not ts or not isinstance(ts, str):
        return None
    s = ts.strip()
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(IST_TZ).strftime("%Y-%m")
    except Exception:
        return s[:7] if len(s) >= 7 and s[4] == "-" else None


class FeedbackSubmitReq(BaseModel):
    message: str
    category: Optional[str] = "general"
    subject: Optional[str] = None


class FeedbackReplyReq(BaseModel):
    reply: str


@api.post("/feedback")
async def submit_feedback(req: FeedbackSubmitReq, user=Depends(get_user)):
    """Submit private feedback visible only to NyaySetu Pro administrators."""
    if db is None:
        raise HTTPException(503, "Database service unavailable")
    if not rate_limit(f"feedback:{user['id']}", 10, 300):
        raise HTTPException(429, "Too many feedback submissions. Please wait a few minutes.")

    clean_message = (req.message or "").strip()
    if len(clean_message) < 3:
        raise HTTPException(400, "Feedback message must be at least 3 characters.")
    if len(clean_message) > 3000:
        raise HTTPException(400, "Feedback message must be under 3000 characters.")

    clean_subject = (req.subject or "").strip()[:200]
    cat = (req.category or "general").strip().lower()
    if cat not in FEEDBACK_CATEGORIES:
        cat = "other"

    fb_id = f"fb_{uuid.uuid4().hex[:12]}"
    ts = now().isoformat()
    doc = {
        "id": fb_id,
        "user_id": user["id"],
        "user_name": user.get("name") or user.get("first_name") or user.get("advocate_name_en") or user.get("advocate_name_gu") or "",
        "user_mobile": user.get("mobile") or "",
        "user_email": user.get("email") or "",
        "category": cat,
        "subject": clean_subject,
        "message": clean_message,
        "status": "open",
        "admin_reply": None,
        "replied_at": None,
        "replied_by": None,
        "replied_by_name": None,
        "notification_id": None,
        "created_at": ts,
        "updated_at": ts,
    }
    await db.collection("feedbacks").document(fb_id).set(doc)
    return {"success": True, "feedback": doc}


@api.get("/feedback/me")
async def list_my_feedback(user=Depends(get_user)):
    """Return ONLY the authenticated user's own submitted feedback and admin replies."""
    if db is None:
        raise HTTPException(503, "Database service unavailable")
    try:
        items = [
            _normalize_user_doc(d)
            async for d in db.collection("feedbacks")
            .where(filter=firestore.FieldFilter("user_id", "==", user["id"]))
            .order_by("created_at", direction=firestore.Query.DESCENDING)
            .limit(100)
            .stream()
        ]
    except Exception:
        items = [
            _normalize_user_doc(d)
            async for d in db.collection("feedbacks")
            .where(filter=firestore.FieldFilter("user_id", "==", user["id"]))
            .limit(100)
            .stream()
        ]
    items.sort(key=lambda f: f.get("created_at") or "", reverse=True)
    return {"feedbacks": items}


# ============================================================
# AI INTELLIGENCE & LEGAL ASSISTANT
# ============================================================

class AISuggestTemplateReq(BaseModel):
    prompt: str
    language: Optional[str] = "gu"

class AIDraftAssistanceReq(BaseModel):
    template_id: str
    case_facts: Optional[str] = ""
    language: Optional[str] = "gu"

class AISummarizeReq(BaseModel):
    text: str
    language: Optional[str] = "gu"

class AIChatReq(BaseModel):
    message: str
    history: Optional[List[dict]] = None
    context: Optional[dict] = None


@api.post("/ai/suggest-template")
async def ai_suggest_template_endpoint(req: AISuggestTemplateReq, user=Depends(get_user)):
    import ai_service
    return ai_service.recommend_template(req.prompt, req.language or "gu")


@api.post("/ai/draft-assistance")
async def ai_draft_assistance_endpoint(req: AIDraftAssistanceReq, user=Depends(get_user)):
    import ai_service
    return ai_service.suggest_drafting_grounds(req.template_id, req.case_facts or "", req.language or "gu")


@api.post("/ai/summarize")
async def ai_summarize_endpoint(req: AISummarizeReq, user=Depends(get_user)):
    import ai_service
    try:
        data = json.loads(req.text)
        if isinstance(data, dict):
            return ai_service.summarize_case(data, req.language or "gu")
    except Exception:
        pass
    return {"summary": req.text[:300] + "..." if len(req.text) > 300 else req.text}


@api.post("/ai/chat")
async def ai_chat_endpoint(req: AIChatReq, user=Depends(get_user)):
    import ai_service
    return ai_service.legal_assistant_chat(req.message, req.history, req.context)


# ============================================================
# GLOBAL SEARCH
# ============================================================

@api.get("/search")
async def global_search(q: str, user=Depends(get_user)):
    if len(q) > 200:
        raise HTTPException(400, "Search query too long (max 200 characters)")
    ql = q.lower().strip()
    # Templates from db.templates ONLY (single source of truth)
    all_templates = await _get_published_templates()
    tpls = []
    for t in all_templates:
        aliases = [t["name_en"].lower(), t["name_gu"].lower()] + [a.lower() for a in t.get("aliases", [])]
        if any(ql in a for a in aliases):
            tpls.append(public_template(t))
    # Cases
    cases = [d.to_dict() async for d in db.collection('cases').where(filter=firestore.FieldFilter('user_id', '==', user["id"])).limit(200).stream()]
    matched_cases = [c for c in cases if
                     ql in (c.get("nickname") or "").lower()
                     or ql in (c.get("case_number") or "").lower()
                     or ql in (c.get("party_name") or "").lower()]
    return {"templates": tpls, "cases": matched_cases}


# ============================================================
# HEALTH
# ============================================================

@api.get("/")
@app.get("/")
@app.get("/healthz")
async def root():
    return {"app": "NyaySetu Pro", "status": "ok", "version": "1.0.0", "database": "not_checked"}


@app.get("/readyz")
@api.get("/health/ready")
async def readiness():
    """Readiness probe: explicitly verifies database connectivity with a lightweight check.
    Returns 200 with {'ready': True, 'database': 'connected'} if reachable.
    Returns 503 with {'ready': False, 'database': 'unavailable'} if unreachable or quota exceeded."""
    if db is None:
        raise HTTPException(status_code=503, detail={"ready": False, "database": "unconfigured"})
    try:
        _snap = await db.collection("system_settings").document("seed_complete").get()
        return {"ready": True, "database": "connected"}
    except Exception as e:
        logger.warning(f"Readiness check failed: {e}")
        raise HTTPException(
            status_code=503,
            detail={"ready": False, "database": "unavailable", "error": "database_unavailable"}
        )


# ============================================================
# ADMIN PORTAL — MODELS
# ============================================================

class AdminLoginReq(BaseModel):
    email: str = Field(..., max_length=200)
    password: str = Field(..., max_length=200)

class AdminRefreshReq(BaseModel):
    refresh_token: Optional[str] = Field(None, max_length=500)

class FieldOptionDef(BaseModel):
    label_en: str = Field("", max_length=200)
    label_gu: str = Field("", max_length=200)
    value: str = Field(..., max_length=200)

class TemplateFieldDef(BaseModel):
    key: str = Field(..., max_length=50)
    label_en: str = Field(..., max_length=200)
    label_gu: str = Field(..., max_length=200)
    type: str = Field(default="text", max_length=30)  # text|textarea|number|date|select|radio|checkbox
    required: bool = True
    order: int = 0
    default_value: Optional[str] = None
    options: list[FieldOptionDef] = []
    validation: Optional[dict] = None
    source: Optional[str] = Field(default="template_input", max_length=50)  # saved_case|advocate_profile|direct_input|template_input|auto|derived
    mode: Optional[str] = Field(default="BOTH", max_length=30)  # SAVED_CASE|DIRECT_TEMPLATE|BOTH
    placeholder_en: Optional[str] = None
    placeholder_gu: Optional[str] = None
    editable: bool = True
    visible: bool = True

class AdminTemplateCreate(BaseModel):
    id: Optional[str] = Field(None, max_length=50)
    name_en: str = Field(..., max_length=200)
    name_gu: str = Field(..., max_length=200)
    category: str = Field(default="General", max_length=50)
    sub_category: Optional[str] = Field(None, max_length=100)
    description: Optional[str] = Field(None, max_length=1000)
    tags: list[str] = []
    aliases: list[str] = []
    case_types: list[str] = []
    courts: list[str] = []
    jurisdiction: Optional[str] = Field(None, max_length=200)
    fields: list[TemplateFieldDef] = []
    saved_case_fields: Optional[list] = None
    direct_template_fields: Optional[list] = None
    placeholders: Optional[list] = None
    content_en: str = ""
    content_gu: str = ""
    settings: Optional[dict] = None
    editor_content_en: Optional[dict] = None
    editor_content_gu: Optional[dict] = None

class AdminTemplateUpdate(BaseModel):
    name_en: Optional[str] = Field(None, max_length=200)
    name_gu: Optional[str] = Field(None, max_length=200)
    category: Optional[str] = Field(None, max_length=50)
    sub_category: Optional[str] = Field(None, max_length=100)
    description: Optional[str] = Field(None, max_length=1000)
    tags: Optional[list[str]] = None
    aliases: Optional[list[str]] = None
    case_types: Optional[list[str]] = None
    courts: Optional[list[str]] = None
    jurisdiction: Optional[str] = Field(None, max_length=200)
    fields: Optional[list[TemplateFieldDef]] = None
    saved_case_fields: Optional[list] = None
    direct_template_fields: Optional[list] = None
    placeholders: Optional[list] = None
    content_en: Optional[str] = None
    content_gu: Optional[str] = None
    settings: Optional[dict] = None
    editor_content_en: Optional[dict] = None
    editor_content_gu: Optional[dict] = None

class AdminCloneReq(BaseModel):
    as_new_template: bool = False
    new_id: Optional[str] = Field(None, max_length=50)
    new_name_en: Optional[str] = Field(None, max_length=200)
    new_name_gu: Optional[str] = Field(None, max_length=200)

class AdminPreviewReq(BaseModel):
    values: Optional[dict] = {}
    content_en: Optional[str] = None
    content_gu: Optional[str] = None
    name_en: Optional[str] = None
    name_gu: Optional[str] = None
    fields: Optional[list[TemplateFieldDef]] = None
    settings: Optional[dict] = None


class WordImportAnalyzeReq(BaseModel):
    file_name: str = Field(..., max_length=200)
    content_base64: str = Field(..., max_length=5_000_000)


class WordImportCreateReq(BaseModel):
    id: Optional[str] = Field(None, max_length=50)
    name_en: str = Field(..., max_length=200)
    name_gu: str = Field(..., max_length=200)
    category: str = Field(default="General", max_length=50)
    sub_category: Optional[str] = Field(None, max_length=100)
    description: Optional[str] = Field(None, max_length=1000)
    tags: list[str] = []
    aliases: list[str] = []
    case_types: list[str] = []
    courts: list[str] = []
    jurisdiction: Optional[str] = Field(None, max_length=200)
    fields: list[TemplateFieldDef] = []
    content_en: str = ""
    content_gu: str = ""
    settings: Optional[dict] = None

class AdminUserStatusReq(BaseModel):
    active: bool = Field(..., description="True to enable the user, False to disable.")
    reason: Optional[str] = Field(None, max_length=500)

class AdminUserActionReasonReq(BaseModel):
    reason: Optional[str] = Field(None, max_length=500)

class AdminUserUpdateReq(BaseModel):
    name: Optional[str] = Field(None, max_length=200)
    email: Optional[str] = Field(None, max_length=150)
    mobile: Optional[str] = Field(None, max_length=20)
    user_type: Optional[str] = Field(None, max_length=50)
    state: Optional[str] = Field(None, max_length=100)
    district: Optional[str] = Field(None, max_length=100)
    bar_council_number: Optional[str] = Field(None, max_length=100)
    profile_completed: Optional[bool] = None

class AdminUserBulkStatusReq(BaseModel):
    user_ids: list[str] = Field(..., min_length=1)
    action: str = Field(..., description="suspend, activate, or ban")
    reason: Optional[str] = Field(None, max_length=500)

class AdminWalletAdjustReq(BaseModel):
    amount: int = Field(..., description="Positive to credit, negative to debit")
    reason: str = Field(..., min_length=1, max_length=500, description="Mandatory reason for adjustment")
    reference: Optional[str] = Field(None, max_length=200)

class AdminTemplateBulkStatusReq(BaseModel):
    template_ids: list[str] = Field(..., min_length=1)
    action: str = Field(..., description="archive or restore")
    reason: Optional[str] = Field(None, max_length=500)

class AdminPlanReq(BaseModel):
    name: str = Field(..., max_length=100)
    price: int = Field(..., ge=0, description="Price in INR")
    credits: int = Field(..., ge=1, description="Credits granted on purchase")
    popular: bool = False
    description: Optional[str] = Field(None, max_length=500)

class AdminPlanStatusReq(BaseModel):
    active: bool = Field(..., description="True to activate the plan, False to deactivate.")

class CatalogSectionDef(BaseModel):
    id: str = Field(..., max_length=50)
    label: str = Field(..., max_length=300)

class CatalogItemReq(BaseModel):
    en: str = Field(..., max_length=300)
    gu: str = Field("", max_length=300)
    cat: Optional[str] = Field(None, max_length=50)  # case types only
    district_id: Optional[str] = Field(None, max_length=50)  # courts / police stations
    sections: Optional[list[CatalogSectionDef]] = None  # laws only

class CatalogStatusReq(BaseModel):
    active: bool = Field(..., description="True to activate, False to deactivate.")

class CatalogReorderReq(BaseModel):
    order: list[str] = Field(..., description="Ordered list of catalog item IDs")

class CatalogBulkDeleteReq(BaseModel):
    ids: list[str] = Field(..., description="List of catalog item IDs to delete")

class TemplateReorderReq(BaseModel):
    order: Optional[list[str]] = Field(None, description="Ordered list of template IDs")
    template_order: Optional[list[str]] = Field(None, description="Ordered list of template IDs")

class TemplateBulkDeleteReq(BaseModel):
    ids: list[str] = Field(..., description="List of template IDs to delete")

class CaseBulkActionReq(BaseModel):
    ids: list[str] = Field(..., description="List of case IDs to process in bulk")

class AdminResetCasesReq(BaseModel):
    confirm_text: str = Field(..., description="Exact confirmation phrase to confirm full case reset")

class SettingsUpdateReq(BaseModel):
    value: Union[int, str] = Field(..., description="New value for the setting")


def _sanitize_bulk_ids(raw_ids: list) -> list[str]:
    """Sanitize, validate, and deduplicate list of string IDs."""
    if not isinstance(raw_ids, list):
        return []
    clean = []
    seen = set()
    for item in raw_ids:
        if not isinstance(item, str):
            continue
        trimmed = item.strip()
        if trimmed and trimmed not in seen and len(trimmed) < 200 and not any(ch in trimmed for ch in ('/', '\\')):
            seen.add(trimmed)
            clean.append(trimmed)
    return clean


class FirestoreBatchManager:
    """Manages Firestore write operations, automatically committing batches before
    reaching Firestore's 500-operation ceiling (safe ceiling: 400 ops)."""
    def __init__(self, firestore_db, max_ops: int = 400):
        self.db = firestore_db
        self.max_ops = max_ops
        self.current_batch = firestore_db.batch() if firestore_db is not None else None
        self.op_count = 0
        self.total_committed = 0

    async def add_delete(self, doc_ref):
        if self.db is None or self.current_batch is None:
            return
        if self.op_count >= self.max_ops:
            await self.commit()
        self.current_batch.delete(doc_ref)
        self.op_count += 1

    async def add_set(self, doc_ref, data, merge: bool = False):
        if self.db is None or self.current_batch is None:
            return
        if self.op_count >= self.max_ops:
            await self.commit()
        self.current_batch.set(doc_ref, data, merge=merge)
        self.op_count += 1

    async def commit(self):
        if self.db is not None and self.current_batch is not None and self.op_count > 0:
            await self.current_batch.commit()
            self.total_committed += self.op_count
            self.current_batch = self.db.batch()
            self.op_count = 0


# ============================================================
# ADMIN PORTAL — JWT & AUTH HELPERS
# ============================================================

ADMIN_ACCESS_TOKEN_EXPIRY_MINUTES = int(os.environ.get("ADMIN_ACCESS_TOKEN_EXPIRY_MINUTES", "15"))
ADMIN_SESSION_EXPIRY_DAYS = int(os.environ.get("ADMIN_SESSION_EXPIRY_DAYS", "30"))
ADMIN_TOKEN_EXPIRY_HOURS = 8  # Retained for backward compatibility if referenced


def make_admin_token(admin_id: str, email: str, role: str, session_id: Optional[str] = None) -> str:
    """Create a short-lived JWT for admin users. Contains token_type='admin' to distinguish from lawyer JWTs."""
    payload = {
        "sub": admin_id,
        "email": email,
        "role": role,
        "token_type": "admin",
        "iat": int(now().timestamp()),
        "exp": int((now() + timedelta(minutes=ADMIN_ACCESS_TOKEN_EXPIRY_MINUTES)).timestamp()),
    }
    if session_id:
        payload["session_id"] = session_id
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


async def create_admin_session(admin_id: str, ip_address: Optional[str] = None, user_agent: Optional[str] = None) -> tuple[str, str]:
    """Create a persistent admin session in MongoDB. Returns (raw_refresh_token, session_id).
    The raw refresh token is NEVER stored in the database — only its SHA-256 hash."""
    raw_refresh_token = secrets.token_urlsafe(64)
    token_hash = hashlib.sha256(raw_refresh_token.encode("utf-8")).hexdigest()
    session_id = str(uuid.uuid4())
    ts = now().isoformat()
    expires_at = (now() + timedelta(days=ADMIN_SESSION_EXPIRY_DAYS)).isoformat()
    session_doc = {
        "id": session_id,
        "admin_id": admin_id,
        "token_hash": token_hash,
        "created_at": ts,
        "last_used_at": ts,
        "expires_at": expires_at,
        "revoked": False,
        "revoked_at": None,
        "ip_address": ip_address,
        "user_agent": user_agent,
    }
    doc_id = session_doc.get('id') or str(uuid.uuid4()); session_doc['id'] = doc_id; await db.collection('admin_sessions').document(doc_id).set(session_doc)
    return raw_refresh_token, session_id


async def get_admin(authorization: Optional[str] = Header(None)) -> dict:
    """FastAPI dependency: validate admin JWT and return admin record.
    Rejects lawyer JWTs, expired tokens, and inactive admins."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing admin auth token")
    token = authorization.split(" ", 1)[1]
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "Admin token expired")
    except Exception:
        raise HTTPException(401, "Invalid admin token")
    # Reject non-admin tokens (e.g. lawyer JWTs)
    if payload.get("token_type") != "admin":
        raise HTTPException(401, "Not an admin token")
    admin_id = payload.get("sub")
    if not admin_id:
        raise HTTPException(401, "Invalid admin token")
    admin = (await db.collection('admin_users').document(admin_id).get()).to_dict()
    if not admin:
        raise HTTPException(401, "Admin not found")
    admin["id"] = admin.get("id") or admin_id
    if not admin.get("active", False):
        raise HTTPException(401, "Admin account is disabled")
    return admin


async def require_super_admin(authorization: Optional[str] = Header(None)) -> dict:
    """FastAPI dependency: like get_admin() but only allows super_admin role."""
    admin = await get_admin(authorization)
    if admin.get("role") != "super_admin":
        raise HTTPException(403, "Super admin access required")
    return admin


def admin_public(admin: dict) -> dict:
    """Return admin record without sensitive fields."""
    return {k: v for k, v in admin.items() if k not in ("_id", "password_hash")}


async def create_admin_audit_log(
    *,
    admin: Optional[dict] = None,
    action: str,
    entity_type: Optional[str] = None,
    entity_id: Optional[str] = None,
    old_value: Optional[dict] = None,
    new_value: Optional[dict] = None,
    reason: Optional[str] = None,
    metadata: Optional[dict] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
    target: Optional[str] = None,
) -> dict:
    """Record a standardized admin action in db.audit_logs. Never raises — auditing must not
    break the primary action it records."""
    ts = now().isoformat()
    # Mask sensitive credentials if any
    _bad_audit_keys = ("password", "token", "secret", "_id", "otp", "credential", "private_key", "signature")
    safe_old = {k: v for k, v in (old_value or {}).items() if not any(b in str(k).lower() for b in _bad_audit_keys)} if old_value else None
    safe_new = {k: v for k, v in (new_value or {}).items() if not any(b in str(k).lower() for b in _bad_audit_keys)} if new_value else None
    
    inferred_type = entity_type or (action.split("_")[0] if "_" in action else "general")
    entry = {
        "id": str(uuid.uuid4()),
        "admin_id": admin.get("id") if admin else None,
        "admin_name": admin.get("name") if admin else None,
        "admin_email": admin.get("email") if admin else None,
        "admin_role": admin.get("role") if admin else None,
        "action": action,
        "entity_type": inferred_type,
        "entity_id": entity_id or target,
        "target": target or entity_id,
        "old_value": safe_old,
        "new_value": safe_new,
        "reason": reason,
        "metadata": metadata or {},
        "ip_address": ip_address,
        "user_agent": user_agent,
        "created_at": ts,
        "timestamp": ts,
    }
    try:
        doc_id = str(uuid.uuid4())
        entry["id"] = doc_id
        await db.collection('audit_logs').document(doc_id).set(entry)
    except Exception:
        logger.warning(f"audit_log insert failed for action={action}", exc_info=True)
    entry.pop("_id", None)
    return entry


# Backward compatibility alias
audit_log = create_admin_audit_log


# ============================================================
# ADMIN PORTAL — API ROUTER
# ============================================================

admin_api = APIRouter(prefix="/api/admin")


@admin_api.post("/auth/login")
async def admin_login(req: AdminLoginReq, request: Request = None, response: Response = None):
    """Admin login with email + password → Short-lived Access JWT + Long-lived Persistent Refresh Session."""
    email = (req.email or "").strip().lower()
    password = (req.password or "").strip()
    if not email:
        raise HTTPException(400, "Email is required")
    if not password:
        raise HTTPException(400, "Password is required")
    if not rate_limit(f"admin_login:{email}", 10, 60):
        raise HTTPException(429, "Too many login attempts. Please try again later.")
    admin = None
    if db is not None:
        async for _d in db.collection('admin_users').where(filter=firestore.FieldFilter('email', '==', email)).limit(1).stream():
            admin = _d.to_dict()
            break

    # Self-healing reconciliation for canonical admin accounts (only if explicit seed password configured)
    seed_email = (ADMIN_SEED_EMAIL or "admin@nyaysetu.com").strip().lower()
    seed_pwd = (ADMIN_SEED_PASSWORD or "").strip()
    canonical_admin_emails = {seed_email, "admin@nyaysetu.com", "admin@nyaysetupro.in"}

    if seed_pwd and email in canonical_admin_emails and password == seed_pwd and db is not None:
        needs_reconcile = False
        if not admin:
            needs_reconcile = True
        elif not admin.get("active", False) or admin.get("role") != "super_admin":
            needs_reconcile = True
        else:
            stored_hash = admin.get("password_hash", "")
            try:
                if not stored_hash or not bcrypt.checkpw(password.encode("utf-8"), stored_hash.encode("utf-8")):
                    needs_reconcile = True
            except Exception:
                needs_reconcile = True

        if needs_reconcile:
            admin_id = (admin.get("id") if admin else None) or f"admin_{uuid.uuid4().hex[:12]}"
            hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
            admin = {
                "id": admin_id,
                "email": email,
                "password_hash": hashed,
                "name": (admin.get("name") if admin else None) or "Super Admin",
                "role": "super_admin",
                "active": True,
                "last_login": now().isoformat(),
                "created_at": (admin.get("created_at") if admin else None) or now().isoformat(),
                "updated_at": now().isoformat(),
            }
            await db.collection("admin_users").document(admin_id).set(admin, merge=True)
            logger.info(f"Self-healed canonical admin account in Firestore: {email}")

    if not admin:
        await audit_log(admin=None, action="admin_login_failed", target=email, metadata={"reason": "not_found"})
        raise HTTPException(401, "Invalid email or password")
    if not admin.get("active", False):
        await audit_log(admin=None, action="admin_login_failed", target=email, metadata={"reason": "disabled"})
        raise HTTPException(401, "Admin account is disabled")
    # Verify password
    stored_hash = admin.get("password_hash", "")
    password_ok = False
    if stored_hash:
        try:
            password_ok = bcrypt.checkpw(password.encode("utf-8"), stored_hash.encode("utf-8"))
        except Exception:
            password_ok = False

    if not password_ok:
        await audit_log(admin=None, action="admin_login_failed", target=email, metadata={"reason": "bad_password"})
        raise HTTPException(401, "Invalid email or password")
    # Update last_login
    await db.collection('admin_users').document(admin["id"]).set({"last_login": now().isoformat()}, merge=True)
    ip_addr = (request.headers.get("x-forwarded-for") or (request.client.host if request and request.client else None)) if request else None
    u_agent = request.headers.get("user-agent") if request else None
    refresh_token, session_id = await create_admin_session(admin["id"], ip_address=ip_addr, user_agent=u_agent)
    token = make_admin_token(admin["id"], admin["email"], admin["role"], session_id=session_id)
    await audit_log(admin=admin, action="admin_login", target=admin["id"], metadata={"email": email})
    
    if response:
        response.set_cookie(
            key="admin_refresh_token",
            value=refresh_token,
            max_age=ADMIN_SESSION_EXPIRY_DAYS * 86400,
            httponly=True,
            secure=True,
            samesite="lax",
            path="/api/admin/auth",
        )
    return {"token": token, "refresh_token": refresh_token, "admin": admin_public(admin)}


@admin_api.post("/auth/refresh")
async def admin_refresh(
    req: Optional[AdminRefreshReq] = None,
    request: Request = None,
    response: Response = None,
    authorization: Optional[str] = Header(None),
):
    """Silently renew an expired admin access token using a valid persistent refresh session."""
    refresh_token = (req.refresh_token if req and req.refresh_token else None)
    if not refresh_token and request:
        refresh_token = request.cookies.get("admin_refresh_token")
    if not refresh_token and authorization and authorization.startswith("Bearer "):
        refresh_token = authorization.split(" ", 1)[1]
    
    if not refresh_token:
        raise HTTPException(401, "Missing refresh token")
    
    token_hash = hashlib.sha256(refresh_token.encode("utf-8")).hexdigest()
    session = None
    async for _d in db.collection('admin_sessions').where(filter=firestore.FieldFilter('token_hash', '==', token_hash)).limit(1).stream():
        session = _d.to_dict()
        break
    if not session:
        raise HTTPException(401, "Invalid refresh token")
    if session.get("revoked", False):
        raise HTTPException(401, "Session has been revoked")
    if session.get("expires_at", "") <= now().isoformat():
        raise HTTPException(401, "Session has expired")
    
    admin = (await db.collection('admin_users').document(session["admin_id"]).get()).to_dict()
    if not admin:
        raise HTTPException(401, "Admin account not found")
    if not admin.get("active", False):
        raise HTTPException(401, "Admin account is disabled")
    
    # Update last_used_at timestamp on the session
    await db.collection('admin_sessions').document(session["id"]).set({"last_used_at": now().isoformat()}, merge=True)
    
    new_token = make_admin_token(admin["id"], admin["email"], admin["role"], session_id=session["id"])
    return {"token": new_token, "refresh_token": refresh_token, "admin": admin_public(admin)}


@admin_api.get("/auth/me")
async def admin_me(admin=Depends(get_admin)):
    """Return the currently authenticated admin's profile."""
    return admin_public(admin)


@admin_api.post("/auth/logout")
async def admin_logout(
    req: Optional[AdminRefreshReq] = None,
    request: Request = None,
    response: Response = None,
    authorization: Optional[str] = Header(None),
):
    """Explicit admin logout: revokes active session, clears cookie, and records audit log."""
    refresh_token = (req.refresh_token if req and req.refresh_token else None)
    if not refresh_token and request:
        refresh_token = request.cookies.get("admin_refresh_token")
    
    admin_record = None
    session_id_to_revoke = None
    
    if authorization and authorization.startswith("Bearer "):
        bearer_token = authorization.split(" ", 1)[1]
        try:
            payload = jwt.decode(bearer_token, JWT_SECRET, algorithms=["HS256"])
            if payload.get("token_type") == "admin":
                admin_record = (await db.collection('admin_users').document(payload.get("sub")).get()).to_dict()
                session_id_to_revoke = payload.get("session_id")
        except Exception:
            pass

    if refresh_token:
        token_hash = hashlib.sha256(refresh_token.encode("utf-8")).hexdigest()
        session = None
        async for _d in db.collection('admin_sessions').where(filter=firestore.FieldFilter('token_hash', '==', token_hash)).limit(1).stream():
            session = _d.to_dict()
            await _d.reference.set({"revoked": True, "revoked_at": now().isoformat()}, merge=True)
            break
        if session:
            if not admin_record:
                admin_record = (await db.collection('admin_users').document(session.get("admin_id")).get()).to_dict()

    if session_id_to_revoke:
        await db.collection('admin_sessions').document(session_id_to_revoke).set({"revoked": True, "revoked_at": now().isoformat()}, merge=True)

    if response:
        response.delete_cookie(key="admin_refresh_token", path="/api/admin/auth")

    await audit_log(
        admin=admin_record,
        action="admin_logout",
        target=admin_record.get("id") if admin_record else "unknown",
        metadata={"explicit": True},
    )
    return {"success": True, "message": "Logged out"}


def _is_paid_transaction(tx: dict) -> bool:
    """Return True only for genuine non-mock paid plan purchases (never coupons/bonuses/credit deductions)."""
    if not isinstance(tx, dict) or tx.get("mock") is True:
        return False
    status = str(tx.get("status") or "").strip().lower()
    if status not in ("success", "paid", "captured", "completed"):
        return False
    t_type = str(tx.get("type") or "").strip().lower()
    if t_type in ("launch_promo_grant", "signup_bonus", "referral_bonus", "document", "refund", "admin_adjust", "credit_used"):
        return False
    try:
        amt = float(tx.get("amount") or 0)
    except (TypeError, ValueError):
        return False
    if amt <= 0:
        return False
    return (
        str(tx.get("provider") or "").lower() in ("razorpay", "google_play")
        or bool(tx.get("razorpay_payment_id"))
        or bool(tx.get("razorpay_order_id"))
        or bool(tx.get("google_play_order_id"))
        or bool(tx.get("plan_id") and t_type in ("", "purchase", "payment", "plan_purchase"))
    )


def _normalize_month_filter(month: Optional[str]) -> Optional[str]:
    m = (month or "").strip().lower()
    if not m or m == "all":
        return None
    if m in ("30d", "last_30d"):
        return "30d"
    if re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", m):
        return m
    raise HTTPException(400, "Invalid month parameter. Expected YYYY-MM, 30d, or all.")


def _month_label_ist(month_key: str) -> str:
    try:
        y, m = month_key.split("-")
        return datetime(int(y), int(m), 1).strftime("%b %Y")
    except Exception:
        return month_key


def _matches_period(ts: Optional[str], norm_month: Optional[str], cutoff_30d: str) -> bool:
    if norm_month is None:
        return True
    if norm_month == "30d":
        if not ts:
            return False
        s = str(ts).strip()
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            c_dt = datetime.fromisoformat(cutoff_30d.replace("Z", "+00:00"))
            return dt.astimezone(timezone.utc) >= c_dt.astimezone(timezone.utc)
        except Exception:
            return s >= cutoff_30d
    return _iso_month_ist(ts) == norm_month


_SENSITIVE_USER_KEY_SUBSTRINGS = (
    "password", "otp", "token", "secret", "credential", "private_key", "razorpay_signature",
)


def _sanitize_public_user(u: dict) -> dict:
    if not u or not isinstance(u, dict):
        return {}
    out = {}
    for k, v in u.items():
        kl = str(k).lower()
        if k in ("_id", "_signup_bonus_result"):
            continue
        if any(s in kl for s in _SENSITIVE_USER_KEY_SUBSTRINGS):
            continue
        out[k] = v
    return out


def _sanitize_payment_record(p: dict) -> dict:
    if not p or not isinstance(p, dict):
        return {}
    out = {}
    for k, v in p.items():
        kl = str(k).lower()
        if k in ("_id",):
            continue
        if any(s in kl for s in ("secret", "signature", "purchase_token", "token", "password")):
            continue
        out[k] = v
    return out


async def _stream_all_dicts(collection_name: str) -> list[dict]:
    if db is None:
        return []
    out = []
    async for d in db.collection(collection_name).stream():
        doc = d.to_dict() or {}
        if not doc.get("id"):
            doc["id"] = d.id
        doc.pop("_id", None)
        out.append(doc)
    return out


DASHBOARD_METRICS = {
    "users", "recent_users_30d", "cases", "documents",
    "credits", "payments", "transactions", "feedbacks",
}


@admin_api.get("/dashboard/stats")
async def admin_dashboard_stats(month: Optional[str] = None, admin=Depends(get_admin)):
    """Aggregate all-time, 30-day, and month-wise statistics from Firestore for the admin dashboard."""
    if db is None:
        raise HTTPException(503, "Database service unavailable")
    norm_month = _normalize_month_filter(month)
    now_ist = now().astimezone(IST_TZ)
    current_month_key = now_ist.strftime("%Y-%m")
    thirty_days_ago = (now() - timedelta(days=30)).isoformat()

    # ponytail: in-memory monthly aggregation assumes <50k total docs; upgrade to pre-aggregated daily rollups at larger scale
    users, cases, applications, wallets, transactions, feedbacks = await asyncio.gather(
        _stream_all_dicts("users"),
        _stream_all_dicts("cases"),
        _stream_all_dicts("applications"),
        _stream_all_dicts("wallets"),
        _stream_all_dicts("transactions"),
        _stream_all_dicts("feedbacks"),
    )

    total_users = len(users)
    recent_users_30d = sum(1 for u in users if _matches_period(u.get("created_at"), "30d", thirty_days_ago))
    total_cases = len(cases)
    total_documents = len(applications)
    total_credits_consumed = sum(int(w.get("total_used") or 0) for w in wallets)
    total_transactions = len(transactions)

    paid_txns = [tx for tx in transactions if _is_paid_transaction(tx)]
    total_revenue_inr = round(sum(float(tx.get("amount") or 0) for tx in paid_txns), 2)
    paid_payments_count = len(paid_txns)

    total_feedbacks = len(feedbacks)
    open_feedbacks = sum(1 for fb in feedbacks if fb.get("status") != "replied")
    replied_feedbacks = sum(1 for fb in feedbacks if fb.get("status") == "replied")

    # Build month-by-month summary table (IST months)
    month_buckets: dict[str, dict] = {}

    def _bucket(mk: Optional[str]) -> Optional[dict]:
        if not mk:
            return None
        b = month_buckets.get(mk)
        if b is None:
            b = {
                "month": mk,
                "label": _month_label_ist(mk),
                "new_users": 0,
                "cases_created": 0,
                "documents_generated": 0,
                "credits_consumed": 0,
                "payments_count": 0,
                "revenue_inr": 0.0,
                "transactions_count": 0,
                "feedbacks_count": 0,
            }
            month_buckets[mk] = b
        return b

    _bucket(current_month_key)
    for u in users:
        b = _bucket(_iso_month_ist(u.get("created_at")))
        if b:
            b["new_users"] += 1
    for c in cases:
        b = _bucket(_iso_month_ist(c.get("created_at")))
        if b:
            b["cases_created"] += 1
    for a in applications:
        b = _bucket(_iso_month_ist(a.get("created_at")))
        if b:
            b["documents_generated"] += 1
    for tx in transactions:
        b = _bucket(_iso_month_ist(tx.get("created_at")))
        if b:
            b["transactions_count"] += 1
            if str(tx.get("type") or "").lower() == "document" and int(tx.get("credits") or 0) < 0:
                b["credits_consumed"] += abs(int(tx.get("credits") or 0))
            if _is_paid_transaction(tx):
                b["payments_count"] += 1
                b["revenue_inr"] = round(b["revenue_inr"] + float(tx.get("amount") or 0), 2)
    for fb in feedbacks:
        b = _bucket(_iso_month_ist(fb.get("created_at")))
        if b:
            b["feedbacks_count"] += 1

    available_months = sorted(month_buckets.keys(), reverse=True)
    monthly_summary = [month_buckets[m] for m in available_months]

    # Period-filtered summary (equals All Time when norm_month is None)
    f_users = [u for u in users if _matches_period(u.get("created_at"), norm_month, thirty_days_ago)]
    f_cases = [c for c in cases if _matches_period(c.get("created_at"), norm_month, thirty_days_ago)]
    f_apps = [a for a in applications if _matches_period(a.get("created_at"), norm_month, thirty_days_ago)]
    f_txns = [tx for tx in transactions if _matches_period(tx.get("created_at"), norm_month, thirty_days_ago)]
    f_paid = [tx for tx in paid_txns if _matches_period(tx.get("created_at"), norm_month, thirty_days_ago)]
    f_fbs = [fb for fb in feedbacks if _matches_period(fb.get("created_at"), norm_month, thirty_days_ago)]

    if norm_month is None:
        f_credits_consumed = total_credits_consumed
    else:
        f_credits_consumed = sum(
            abs(int(tx.get("credits") or 0))
            for tx in f_txns
            if str(tx.get("type") or "").lower() == "document" and int(tx.get("credits") or 0) < 0
        )

    filtered = {
        "month": norm_month or "all",
        "label": "Last 30 Days" if norm_month == "30d" else (_month_label_ist(norm_month) if norm_month else "All Time"),
        "users_count": len(f_users),
        "cases_count": len(f_cases),
        "documents_count": len(f_apps),
        "credits_consumed": f_credits_consumed,
        "transactions_count": len(f_txns),
        "payments_count": len(f_paid),
        "revenue_inr": round(sum(float(tx.get("amount") or 0) for tx in f_paid), 2),
        "feedbacks_count": len(f_fbs),
        "open_feedbacks": sum(1 for fb in f_fbs if fb.get("status") != "replied"),
    }

    f_users.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
    f_apps.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
    f_paid.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)

    user_lookup = {u["id"]: _sanitize_public_user(u) for u in users if u.get("id")}
    recent_users = [_sanitize_public_user(u) for u in f_users[:10]]
    recent_applications = []
    for a in f_apps[:10]:
        owner = user_lookup.get(a.get("user_id")) or {}
        recent_applications.append({
            **a,
            "user_name": owner.get("name"),
            "user_mobile": owner.get("mobile"),
            "user_email": owner.get("email"),
        })
    recent_payments = []
    for p in f_paid[:10]:
        owner = user_lookup.get(p.get("user_id")) or {}
        recent_payments.append({
            **p,
            "user_name": owner.get("name"),
            "user_mobile": owner.get("mobile"),
            "user_email": owner.get("email"),
        })

    return {
        "total_users": total_users,
        "recent_users_30d": recent_users_30d,
        "total_cases": total_cases,
        "total_documents_generated": total_documents,
        "total_credits_consumed": total_credits_consumed,
        "total_transactions": total_transactions,
        "total_revenue_inr": total_revenue_inr,
        "paid_payments_count": paid_payments_count,
        "total_feedbacks": total_feedbacks,
        "open_feedbacks": open_feedbacks,
        "replied_feedbacks": replied_feedbacks,
        "selected_month": norm_month or "all",
        "available_months": available_months,
        "monthly_summary": monthly_summary,
        "filtered": filtered,
        "recent_users": recent_users,
        "recent_applications": recent_applications,
        "recent_payments": recent_payments,
    }


async def _admin_metric_drilldown(
    *,
    metric: str,
    month: Optional[str] = None,
    q: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> dict:
    if db is None:
        raise HTTPException(503, "Database service unavailable")
    clean_metric = (metric or "").strip().lower()
    if clean_metric not in DASHBOARD_METRICS:
        raise HTTPException(400, f"Invalid metric '{metric}'.")

    effective_month = month
    if clean_metric == "recent_users_30d" and (not effective_month or effective_month == "all"):
        effective_month = "30d"
    norm_month = _normalize_month_filter(effective_month)
    thirty_days_ago = (now() - timedelta(days=30)).isoformat()
    search_term = (q or "").strip().lower()

    coll_map = {
        "users": "users",
        "recent_users_30d": "users",
        "cases": "cases",
        "documents": "applications",
        "credits": "transactions",
        "payments": "transactions",
        "transactions": "transactions",
        "feedbacks": "feedbacks",
    }
    raw_items = await _stream_all_dicts(coll_map[clean_metric])

    if clean_metric == "payments":
        raw_items = [tx for tx in raw_items if _is_paid_transaction(tx)]
    elif clean_metric == "credits":
        raw_items = [
            tx for tx in raw_items
            if str(tx.get("type") or "").lower() == "document" and int(tx.get("credits") or 0) < 0
        ]

    period_items = [it for it in raw_items if _matches_period(it.get("created_at"), norm_month, thirty_days_ago)]

    if clean_metric in ("users", "recent_users_30d"):
        enriched = [_sanitize_public_user(u) for u in period_items]
    else:
        owner_ids = {it.get("user_id") for it in period_items if it.get("user_id")}
        owners = await _admin_owner_map(owner_ids)
        enriched = []
        for it in period_items:
            row = dict(it)
            row.pop("password_hash", None)
            owner = owners.get(it.get("user_id")) or {}
            if owner:
                row.setdefault("user_name", owner.get("name"))
                row.setdefault("user_mobile", owner.get("mobile"))
                row.setdefault("user_email", owner.get("email"))
                row["owner"] = owner
            enriched.append(row)

    if search_term:
        enriched = [
            row for row in enriched
            if search_term in " ".join(str(row.get(k) or "") for k in (
                "id", "name", "mobile", "email", "user_name", "user_mobile", "user_email",
                "case_number", "party_name", "nickname", "template_name", "plan_name",
                "razorpay_payment_id", "razorpay_order_id",
                "google_play_order_id", "google_play_product_id", "provider",
                "subject", "message", "status", "type"
            )).lower()
        ]

    enriched.sort(key=lambda x: str(x.get("created_at") or x.get("updated_at") or ""), reverse=True)
    eff_limit = min(max(limit, 1), 200)
    eff_offset = max(offset, 0)
    paged = enriched[eff_offset:eff_offset + eff_limit]

    resp: dict = {
        "metric": clean_metric,
        "month": norm_month or "all",
        "total": len(enriched),
        "items": paged,
        "limit": eff_limit,
        "offset": eff_offset,
        "total_pages": math.ceil(len(enriched) / eff_limit) if enriched else 1,
    }
    if clean_metric in ("payments", "transactions"):
        resp["total_revenue_inr"] = round(
            sum(float(x.get("amount") or 0) for x in enriched if _is_paid_transaction(x)), 2
        )
    if clean_metric == "credits":
        resp["total_credits_consumed"] = sum(abs(int(x.get("credits") or 0)) for x in enriched)
    return resp


@admin_api.get("/dashboard/details")
async def admin_dashboard_details(
    metric: str,
    month: Optional[str] = None,
    q: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    admin=Depends(get_admin),
):
    """Drill-down endpoint powering clickable admin dashboard stat cards and monthly summary cells."""
    return await _admin_metric_drilldown(
        metric=metric,
        month=month,
        q=(search or q),
        limit=limit,
        offset=offset,
    )


@admin_api.get("/payments")
async def admin_list_payments(
    month: Optional[str] = None,
    q: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    admin=Depends(get_admin),
):
    """List verified paid transactions with month filtering and INR sum."""
    return await _admin_metric_drilldown(
        metric="payments",
        month=month,
        q=(search or q),
        limit=limit,
        offset=offset,
    )


@api.post("/payments/google-play/voided-sync")
async def google_play_voided_sync(
    start_time_ms: Optional[int] = None,
    admin=Depends(require_super_admin),
):
    """Reconcile Google Play voided/refunded purchases and reverse unconsumed credits safely."""
    if db is None:
        raise HTTPException(503, "Database service unavailable")
    if not _google_play_enabled():
        raise HTTPException(503, "Google Play billing verification is not configured on the server.")
    voided = await _google_play_list_voided_purchases(GOOGLE_PLAY_PACKAGE_NAME, start_time_ms=start_time_ms)
    reversed_count = 0
    already_reversed_count = 0
    details = []
    for item in voided:
        res = await _reverse_google_play_purchase(
            purchase_token=item.get("purchaseToken"),
            order_id=item.get("orderId"),
            reason=f"voided_reason_{item.get('voidedReason', 'unknown')}",
            status="refunded",
        )
        if res.get("reversed"):
            reversed_count += 1
        elif res.get("already_reversed"):
            already_reversed_count += 1
        details.append({"order_id": item.get("orderId"), **res})
    return {
        "success": True,
        "checked": len(voided),
        "reversed": reversed_count,
        "already_reversed": already_reversed_count,
        "details": details,
    }

# ============================================================
# USERS ADMIN API
# ============================================================

@admin_api.get("/users")
async def admin_list_users(
    page: int = 1,
    page_size: int = 25,
    limit: Optional[int] = None,
    offset: Optional[int] = None,
    q: Optional[str] = None,
    search: Optional[str] = None,
    status: Optional[str] = None,
    role: Optional[str] = None,
    user_type: Optional[str] = None,
    provider: Optional[str] = None,
    month: Optional[str] = None,
    sort_by: str = "created_at",
    sort_order: str = "desc",
    admin=Depends(require_super_admin),
):
    """List platform users with search, role/status/provider filters, sorting, and pagination."""
    query = {}
    search_term = (search or q or "").strip()
    if search_term:
        q_re = re.compile(re.escape(search_term), re.IGNORECASE)
        query["$or"] = [
            {"name": q_re},
            {"mobile": q_re},
            {"email": q_re},
            {"id": q_re},
            {"bar_council_number": q_re},
            {"bar_council_no": q_re},
        ]
    
    if status and status != "all":
        if status == "active":
            query["active"] = True
        elif status in ("suspended", "banned", "inactive"):
            query["$or"] = [{"active": False}, {"status": status}]
        else:
            query["status"] = status

    role_val = role or user_type
    if role_val and role_val != "all":
        query["user_type"] = {"$regex": f"^{re.escape(role_val)}$", "$options": "i"}

    if provider and provider != "all":
        query["provider"] = {"$regex": f"^{re.escape(provider)}$", "$options": "i"}

    eff_limit = limit if limit is not None else page_size
    eff_limit = min(max(eff_limit, 1), 200)
    eff_offset = offset if offset is not None else (max(page, 1) - 1) * eff_limit
    eff_page = page if page is not None else (eff_offset // eff_limit + 1)

    sort_direction = -1 if sort_order.lower() in ("desc", "-1") else 1
    sort_field = sort_by if sort_by in ("created_at", "updated_at", "name", "email", "mobile", "user_type") else "created_at"

    norm_month = _normalize_month_filter(month)
    thirty_days_ago = (now() - timedelta(days=30)).isoformat()
    all_items = [_sanitize_public_user(d.to_dict() or {}) async for d in db.collection('users').stream()]
    filtered_items = []
    for item in all_items:
        match = _matches_period(item.get("created_at"), norm_month, thirty_days_ago)
        if status and status != "all":
            if status == "active":
                if not item.get("active", True) or item.get("status") in ("suspended", "banned"):
                    match = False
            elif status in ("suspended", "banned"):
                if item.get("status") != status and item.get("active") is not False:
                    match = False
            elif item.get("status") != status:
                match = False
        if role_val and role_val != "all":
            if str(item.get("user_type", "")).lower() != role_val.lower() and str(item.get("role", "")).lower() != role_val.lower():
                match = False
        if provider and provider != "all":
            if str(item.get("provider", "")).lower() != provider.lower():
                match = False
        if search_term:
            s_lower = search_term.lower()
            if not (s_lower in str(item.get("name", "")).lower() or 
                    s_lower in str(item.get("mobile", "")).lower() or 
                    s_lower in str(item.get("email", "")).lower() or
                    s_lower in str(item.get("id", "")).lower() or
                    s_lower in str(item.get("bar_council_number", "")).lower() or
                    s_lower in str(item.get("bar_council_no", "")).lower()):
                match = False
        if match:
            filtered_items.append(item)
            
    filtered_items.sort(key=lambda x: x.get(sort_field, ""), reverse=(sort_direction == -1))
    total = len(filtered_items)
    items = filtered_items[eff_offset:eff_offset+eff_limit]
    total_pages = math.ceil(total / eff_limit) if total > 0 else 1

    return {
        "users": items,
        "items": items,
        "total": total,
        "page": eff_page,
        "page_size": eff_limit,
        "limit": eff_limit,
        "offset": eff_offset,
        "total_pages": total_pages,
    }


@admin_api.get("/users/{user_id}")
async def admin_get_user(user_id: str, admin=Depends(require_super_admin)):
    """Full user detail: profile, wallet, case count, app count, activity, and bar info."""
    user = (await db.collection('users').document(user_id).get()).to_dict()
    if not user:
        raise HTTPException(404, "User not found")
    wallet = None
    async for _d in db.collection('wallets').where(filter=firestore.FieldFilter('user_id', '==', user_id)).limit(1).stream():
        wallet = _d.to_dict()
        break
    cases_count = (await db.collection('cases').where(filter=firestore.FieldFilter('user_id', '==', user_id)).count().get())[0][0].value
    applications_count = (await db.collection('applications').where(filter=firestore.FieldFilter('user_id', '==', user_id)).count().get())[0][0].value
    transactions_count = (await db.collection('transactions').where(filter=firestore.FieldFilter('user_id', '==', user_id)).count().get())[0][0].value
    try:
        recent_applications = [d.to_dict() async for d in db.collection('applications').where(filter=firestore.FieldFilter('user_id', '==', user_id)).order_by('created_at', direction=firestore.Query.DESCENDING).limit(5).stream()]
    except Exception:
        recent_applications = [d.to_dict() async for d in db.collection('applications').where(filter=firestore.FieldFilter('user_id', '==', user_id)).limit(5).stream()]
        recent_applications.sort(key=lambda a: a.get('created_at', ''), reverse=True)
    try:
        recent_cases = [d.to_dict() async for d in db.collection('cases').where(filter=firestore.FieldFilter('user_id', '==', user_id)).order_by('created_at', direction=firestore.Query.DESCENDING).limit(5).stream()]
    except Exception:
        recent_cases = [d.to_dict() async for d in db.collection('cases').where(filter=firestore.FieldFilter('user_id', '==', user_id)).limit(5).stream()]
        recent_cases.sort(key=lambda c: c.get('created_at', ''), reverse=True)

    safe_user = _sanitize_public_user(user)
    return {
        "user": safe_user,
        "profile": safe_user,
        "id": safe_user.get("id"),
        "name": safe_user.get("name"),
        "email": safe_user.get("email"),
        "mobile": safe_user.get("mobile"),
        "role": safe_user.get("user_type") or safe_user.get("role", "Advocate"),
        "user_type": safe_user.get("user_type", "Advocate"),
        "status": "active" if safe_user.get("active", True) else safe_user.get("status", "inactive"),
        "active": safe_user.get("active", True),
        "profile_completed": safe_user.get("profile_completed", False),
        "provider": safe_user.get("provider", "mobile"),
        "state": safe_user.get("state"),
        "district": safe_user.get("district"),
        "bar_council_number": safe_user.get("bar_council_number") or safe_user.get("bar_council_no"),
        "created_at": safe_user.get("created_at"),
        "updated_at": safe_user.get("updated_at"),
        "wallet": wallet,
        "wallet_balance": (wallet or {}).get("balance", 0),
        "total_credits_used": (wallet or {}).get("total_used", 0),
        "cases_count": cases_count,
        "applications_count": applications_count,
        "transactions_count": transactions_count,
        "recent_activity": {
            "recent_applications": recent_applications,
            "recent_cases": recent_cases,
        },
    }


@admin_api.put("/users/{user_id}")
async def admin_update_user(user_id: str, req: AdminUserUpdateReq, admin=Depends(require_super_admin)):
    """Administrative profile update for a user. Credentials cannot be modified here."""
    existing = (await db.collection('users').document(user_id).get()).to_dict()
    if not existing:
        raise HTTPException(404, "User not found")
    
    updates = {}
    for k in ("name", "email", "mobile", "user_type", "state", "district", "bar_council_number", "profile_completed"):
        v = getattr(req, k, None)
        if v is not None:
            updates[k] = v
            if k == "bar_council_number":
                updates["bar_council_no"] = v

    if updates:
        updates["updated_at"] = now().isoformat()
        await db.collection('users').document(user_id).set(updates, merge=True)
        await create_admin_audit_log(
            admin=admin,
            action="user_profile_update",
            entity_type="user",
            entity_id=user_id,
            old_value=existing,
            new_value={**existing, **updates},
            reason="Administrative profile update",
        )
    updated = (await db.collection('users').document(user_id).get()).to_dict()
    return {"success": True, "user": _public_user(updated)}


@admin_api.post("/users/{user_id}/suspend")
async def admin_suspend_user(user_id: str, req: Optional[AdminUserActionReasonReq] = None, admin=Depends(require_super_admin)):
    """Suspend a user account."""
    existing = (await db.collection('users').document(user_id).get()).to_dict()
    if not existing:
        raise HTTPException(404, "User not found")
    reason = (req.reason if req and req.reason else "").strip() or "Admin suspended user"
    ts = now().isoformat()
    await db.collection('users').document(user_id).set({"active": False, "status": "suspended", "updated_at": ts, "disabled_at": ts}, merge=True)
    await create_admin_audit_log(
        admin=admin,
        action="user_suspend",
        entity_type="user",
        entity_id=user_id,
        old_value={"active": existing.get("active"), "status": existing.get("status")},
        new_value={"active": False, "status": "suspended"},
        reason=reason,
    )
    updated = (await db.collection('users').document(user_id).get()).to_dict()
    return {"success": True, "status": "suspended", "user": _sanitize_public_user(updated)}


@admin_api.post("/users/{user_id}/activate")
async def admin_activate_user(user_id: str, req: Optional[AdminUserActionReasonReq] = None, admin=Depends(require_super_admin)):
    """Activate a suspended/inactive user account."""
    existing = (await db.collection('users').document(user_id).get()).to_dict()
    if not existing:
        raise HTTPException(404, "User not found")
    reason = (req.reason if req and req.reason else "").strip() or "Admin activated user"
    ts = now().isoformat()
    await db.collection('users').document(user_id).set({"active": True, "status": "active", "updated_at": ts, "enabled_at": ts}, merge=True)
    await create_admin_audit_log(
        admin=admin,
        action="user_activate",
        entity_type="user",
        entity_id=user_id,
        old_value={"active": existing.get("active"), "status": existing.get("status")},
        new_value={"active": True, "status": "active"},
        reason=reason,
    )
    updated = (await db.collection('users').document(user_id).get()).to_dict()
    return {"success": True, "status": "active", "user": _sanitize_public_user(updated)}


@admin_api.post("/users/{user_id}/ban")
async def admin_ban_user(user_id: str, req: Optional[AdminUserActionReasonReq] = None, admin=Depends(require_super_admin)):
    """Permanently ban a user account."""
    existing = (await db.collection('users').document(user_id).get()).to_dict()
    if not existing:
        raise HTTPException(404, "User not found")
    reason = (req.reason if req and req.reason else "").strip() or "Admin banned user"
    ts = now().isoformat()
    await db.collection('users').document(user_id).set({"active": False, "status": "banned", "updated_at": ts, "disabled_at": ts}, merge=True)
    await create_admin_audit_log(
        admin=admin,
        action="user_ban",
        entity_type="user",
        entity_id=user_id,
        old_value={"active": existing.get("active"), "status": existing.get("status")},
        new_value={"active": False, "status": "banned"},
        reason=reason,
    )
    updated = (await db.collection('users').document(user_id).get()).to_dict()
    return {"success": True, "status": "banned", "user": _sanitize_public_user(updated)}


@admin_api.post("/users/bulk-status")
async def admin_bulk_user_status(req: AdminUserBulkStatusReq, admin=Depends(require_super_admin)):
    """Bulk update user statuses (suspend, activate, ban)."""
    action = req.action.lower().strip()
    if action not in ("suspend", "activate", "ban"):
        raise HTTPException(400, "Action must be suspend, activate, or ban")
    
    active_flag = (action == "activate")
    status_str = "active" if active_flag else ("banned" if action == "ban" else "suspended")
    ts = now().isoformat()

    batch = db.batch();
    for uid in req.user_ids:
        batch.set(db.collection('users').document(uid), {"active": active_flag, "status": status_str, "updated_at": ts}, merge=True)
    await batch.commit()
    await create_admin_audit_log(
        admin=admin,
        action=f"user_bulk_{action}",
        entity_type="user",
        reason=req.reason or f"Bulk {action} on {len(req.user_ids)} users",
        metadata={"user_ids": req.user_ids, "matched": len(req.user_ids), "modified": len(req.user_ids)},
    )
    return {"success": True, "action": action, "affected_count": len(req.user_ids)}


@admin_api.patch("/users/{user_id}/status")
async def admin_set_user_status(user_id: str, req: AdminUserStatusReq,
                                admin=Depends(require_super_admin)):
    """Enable/disable a user account (super admin only)."""
    _snap = await db.collection('users').document(user_id).get()
    user = _snap.to_dict() if _snap.exists else None

    if not user:
        _docs = [x async for x in db.collection("users").where(filter=firestore.FieldFilter("id", "==", user_id)).limit(1).stream()]
        if _docs:
            user = _docs[0].to_dict()
            user_id = _docs[0].id
        else:
            raise HTTPException(404, "User not found")
    ts = now().isoformat()
    updates = {"active": req.active, "status": "active" if req.active else "suspended", "updated_at": ts}
    updates["enabled_at" if req.active else "disabled_at"] = ts
    await db.collection('users').document(user_id).set(updates, merge=True)
    await create_admin_audit_log(
        admin=admin,
        action="user_status_update",
        entity_type="user",
        entity_id=user_id,
        old_value={"active": user.get("active")},
        new_value={"active": req.active},
        reason=(req.reason or "").strip() or None,
        metadata={"name": user.get("name"), "mobile": user.get("mobile"), "email": user.get("email"), "active": req.active},
    )
    updated = (await db.collection('users').document(user_id).get()).to_dict()
    return {"success": True, "user": _sanitize_public_user(updated)}


# ============================================================
# WALLET / CREDITS ADMIN API
# ============================================================

@admin_api.get("/users/{user_id}/wallet")
async def admin_get_user_wallet(user_id: str, admin=Depends(require_super_admin)):
    """Get wallet balance, credit stats, and recent transactions for a user."""
    user = (await db.collection('users').document(user_id).get()).to_dict()
    if not user:
        raise HTTPException(404, "User not found")
    wallet = None
    async for _d in db.collection('wallets').where(filter=firestore.FieldFilter('user_id', '==', user_id)).limit(1).stream():
        wallet = _d.to_dict()
        break
    if not wallet:
        wallet = {"user_id": user_id, "balance": 0, "free_credits_granted": 0, "total_used": 0}
    
    all_txns = []
    async for d in db.collection('transactions').where(filter=firestore.FieldFilter('user_id', '==', user_id)).stream():
        doc = d.to_dict() or {}
        if not doc.get("id"):
            doc["id"] = d.id
        if doc.get("user_id") != user_id:
            continue
        all_txns.append(_sanitize_payment_record(doc))

    total_credits_earned = sum((t.get("credits") or 0) for t in all_txns if (t.get("credits") or 0) > 0)
    if not all_txns and wallet.get("free_credits_granted"):
        total_credits_earned = wallet.get("free_credits_granted") or 0

    all_txns.sort(key=lambda t: str(t.get("created_at") or ""), reverse=True)
    recent_transactions = all_txns[:10]

    return {
        "user_id": user_id,
        "balance": wallet.get("balance", 0),
        "free_credits_granted": wallet.get("free_credits_granted", 0),
        "total_credits_earned": total_credits_earned,
        "total_credits_consumed": wallet.get("total_used", 0),
        "total_used": wallet.get("total_used", 0),
        "recent_transactions": recent_transactions,
    }


@admin_api.get("/users/{user_id}/wallet/transactions")
async def admin_get_user_wallet_transactions(
    user_id: str,
    page: int = 1,
    page_size: int = 25,
    limit: Optional[int] = None,
    offset: Optional[int] = None,
    type: Optional[str] = None,
    credit_debit: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    admin=Depends(require_super_admin),
):
    """List paginated wallet transactions strictly scoped to a specific user."""
    user = (await db.collection('users').document(user_id).get()).to_dict()
    if not user:
        raise HTTPException(404, "User not found")

    eff_limit = limit if limit is not None else page_size
    eff_limit = min(max(eff_limit, 1), 200)
    eff_offset = offset if offset is not None else (max(page, 1) - 1) * eff_limit
    eff_page = (eff_offset // eff_limit + 1)

    all_user_txns = []
    async for d in db.collection('transactions').where(filter=firestore.FieldFilter('user_id', '==', user_id)).stream():
        doc = d.to_dict() or {}
        if not doc.get("id"):
            doc["id"] = d.id
        # Double-check tenant isolation
        if doc.get("user_id") != user_id:
            continue
        all_user_txns.append(_sanitize_payment_record(doc))

    filtered = []
    for t in all_user_txns:
        if type and type != "all" and str(t.get("type") or "").lower() != type.lower():
            continue
        credits_val = t.get("credits") or 0
        if credit_debit == "credit" and credits_val <= 0:
            continue
        if credit_debit == "debit" and credits_val >= 0:
            continue
        created_at = str(t.get("created_at") or "")
        if start_date and created_at[:10] < start_date[:10]:
            continue
        if end_date and created_at[:10] > end_date[:10]:
            continue
        filtered.append(t)

    filtered.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
    total = len(filtered)
    items = filtered[eff_offset:eff_offset + eff_limit]
    total_pages = math.ceil(total / eff_limit) if total > 0 else 1

    return {
        "transactions": items,
        "items": items,
        "total": total,
        "page": eff_page,
        "page_size": eff_limit,
        "total_pages": total_pages,
    }


@admin_api.post("/users/{user_id}/wallet/adjust")
async def admin_adjust_user_wallet(
    user_id: str,
    req: AdminWalletAdjustReq,
    admin=Depends(require_super_admin),
):
    """Adjust user wallet balance (credit or debit) with mandatory reason, atomic update, and transaction logging."""
    if not req.reason or not req.reason.strip():
        raise HTTPException(400, "Reason is mandatory for wallet adjustments")
    if req.amount == 0:
        raise HTTPException(400, "Adjustment amount cannot be zero")

    user = (await db.collection('users').document(user_id).get()).to_dict()
    if not user:
        raise HTTPException(404, "User not found")

    wallet_doc = None
    async for _d in db.collection('wallets').where(filter=firestore.FieldFilter('user_id', '==', user_id)).limit(1).stream():
        wallet_doc = _d
        break
    if not wallet_doc:
        _snap = await db.collection('wallets').document(user_id).get()
        if _snap.exists:
            wallet_doc = _snap
        else:
            _snap2 = await db.collection('wallets').document(f"wallet_{user_id}").get()
            if _snap2.exists:
                wallet_doc = _snap2

    w = wallet_doc.to_dict() if wallet_doc else {"user_id": user_id, "balance": 0, "free_credits_granted": 0, "total_used": 0}
    before_balance = w.get("balance", 0)
    after_balance = before_balance + req.amount
    if after_balance < 0:
        raise HTTPException(400, f"Cannot debit wallet: balance cannot become negative (current balance: {before_balance}, debit: {abs(req.amount)})")

    ts = now().isoformat()
    if req.amount < 0:
        if not wallet_doc or wallet_doc.to_dict().get('balance', 0) < abs(req.amount):
            raise HTTPException(400, "Insufficient wallet balance for debit")
        ref = wallet_doc.reference if hasattr(wallet_doc, "reference") else db.collection('wallets').document(user_id)
        await ref.set({"balance": firestore.Increment(req.amount), "updated_at": ts}, merge=True)
    else:
        if wallet_doc:
            ref = wallet_doc.reference if hasattr(wallet_doc, "reference") else db.collection('wallets').document(user_id)
            await ref.set({"balance": firestore.Increment(req.amount), "updated_at": ts}, merge=True)
        else:
            await db.collection('wallets').document(user_id).set({"id": user_id, "user_id": user_id, "balance": req.amount, "updated_at": ts}, merge=True)

    await db.collection('users').document(user_id).set({"wallet_balance": after_balance, "updated_at": ts}, merge=True)

    txn_id = str(uuid.uuid4())
    txn_doc = {
        "id": txn_id,
        "user_id": user_id,
        "type": "admin_adjustment",
        "amount": 0,
        "credits": req.amount,
        "balance_before": before_balance,
        "balance_after": after_balance,
        "reason": req.reason.strip(),
        "reference": req.reference or "",
        "admin_id": admin["id"],
        "admin_email": admin.get("email"),
        "status": "success",
        "created_at": ts,
    }
    await db.collection('transactions').document(txn_id).set(txn_doc)

    await create_admin_audit_log(
        admin=admin,
        action="wallet_adjust",
        entity_type="wallet",
        entity_id=user_id,
        old_value={"balance": before_balance},
        new_value={"balance": after_balance},
        reason=req.reason.strip(),
        metadata={"amount": req.amount, "reference": req.reference or "", "transaction_id": txn_id},
    )

    return {
        "success": True,
        "user_id": user_id,
        "balance_before": before_balance,
        "balance_after": after_balance,
        "amount": req.amount,
        "reason": req.reason.strip(),
        "transaction_id": txn_id,
        "transaction": txn_doc,
    }


@admin_api.get("/users/{user_id}/payments")
async def admin_get_user_payments(
    user_id: str,
    page: int = 1,
    page_size: int = 25,
    status: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    admin=Depends(require_super_admin),
):
    """List Razorpay/Google Play payment orders and payment/refund transactions strictly scoped to one user."""
    user = (await db.collection('users').document(user_id).get()).to_dict()
    if not user:
        raise HTTPException(404, "User not found")

    orders = []
    async for d in db.collection('payment_orders').where(filter=firestore.FieldFilter('user_id', '==', user_id)).stream():
        doc = d.to_dict() or {}
        if not doc.get("id"):
            doc["id"] = d.id
        if doc.get("user_id") != user_id:
            continue
        orders.append(_sanitize_payment_record(doc))

    pay_txns = []
    async for d in db.collection('transactions').where(filter=firestore.FieldFilter('user_id', '==', user_id)).stream():
        doc = d.to_dict() or {}
        if not doc.get("id"):
            doc["id"] = d.id
        if doc.get("user_id") != user_id:
            continue
        t_type = str(doc.get("type") or "").lower()
        has_pay = bool(doc.get("razorpay_payment_id") or doc.get("razorpay_order_id") or doc.get("order_id") or (doc.get("amount") or 0) > 0 or t_type in ("purchase", "payment", "refund", "google_play_purchase"))
        if has_pay:
            pay_txns.append(_sanitize_payment_record(doc))

    def _matches(rec: dict) -> bool:
        if status and status != "all" and str(rec.get("status") or "").lower() != status.lower():
            return False
        ca = str(rec.get("created_at") or rec.get("updated_at") or "")
        if start_date and ca[:10] < start_date[:10]:
            return False
        if end_date and ca[:10] > end_date[:10]:
            return False
        return True

    orders_f = [o for o in orders if _matches(o)]
    orders_f.sort(key=lambda x: str(x.get("created_at") or x.get("updated_at") or ""), reverse=True)
    txns_f = [t for t in pay_txns if _matches(t)]
    txns_f.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)

    eff_limit = min(max(page_size, 1), 200)
    eff_offset = (max(page, 1) - 1) * eff_limit
    paged_orders = orders_f[eff_offset:eff_offset + eff_limit]
    total_paid_inr = sum(float(t.get("amount") or 0) for t in txns_f if str(t.get("status") or "").lower() in ("paid", "success", "completed", "captured") and str(t.get("type") or "").lower() != "refund")

    return {
        "user_id": user_id,
        "orders": paged_orders,
        "transactions": txns_f[eff_offset:eff_offset + eff_limit],
        "total_orders": len(orders_f),
        "total_transactions": len(txns_f),
        "total_paid_inr": total_paid_inr,
        "page": max(page, 1),
        "page_size": eff_limit,
        "total_pages": math.ceil(max(len(orders_f), len(txns_f)) / eff_limit) if (orders_f or txns_f) else 1,
    }


@admin_api.get("/users/{user_id}/templates")
async def admin_get_user_templates(user_id: str, admin=Depends(require_super_admin)):
    """Aggregate templates used by a specific user from their actual generated documents and drafts."""
    user = (await db.collection('users').document(user_id).get()).to_dict()
    if not user:
        raise HTTPException(404, "User not found")

    agg: dict[str, dict] = {}
    async for d in db.collection('applications').where(filter=firestore.FieldFilter('user_id', '==', user_id)).stream():
        doc = d.to_dict() or {}
        if doc.get("user_id") != user_id:
            continue
        tid = str(doc.get("template_id") or "unknown")
        entry = agg.setdefault(tid, {
            "template_id": tid,
            "template_name": doc.get("template_name") or tid,
            "generated_count": 0,
            "draft_count": 0,
            "languages": set(),
            "formats": set(),
            "last_used_at": "",
        })
        entry["generated_count"] += 1
        if doc.get("language"):
            entry["languages"].add(str(doc.get("language")))
        if doc.get("format"):
            entry["formats"].add(str(doc.get("format")).upper())
        ca = str(doc.get("created_at") or "")
        if ca > entry["last_used_at"]:
            entry["last_used_at"] = ca

    async for d in db.collection('drafts').where(filter=firestore.FieldFilter('user_id', '==', user_id)).stream():
        doc = d.to_dict() or {}
        if doc.get("user_id") != user_id:
            continue
        tid = str(doc.get("template_id") or "unknown")
        entry = agg.setdefault(tid, {
            "template_id": tid,
            "template_name": doc.get("template_name") or tid,
            "generated_count": 0,
            "draft_count": 0,
            "languages": set(),
            "formats": set(),
            "last_used_at": "",
        })
        entry["draft_count"] += 1
        ua = str(doc.get("updated_at") or doc.get("created_at") or "")
        if ua > entry["last_used_at"]:
            entry["last_used_at"] = ua

    items = [
        {
            **v,
            "languages": sorted(v["languages"]),
            "formats": sorted(v["formats"]),
        }
        for v in agg.values()
    ]
    items.sort(key=lambda x: (x["generated_count"], x["last_used_at"]), reverse=True)
    return {"user_id": user_id, "items": items, "total": len(items)}


@admin_api.get("/users/{user_id}/feedback")
async def admin_get_user_feedback(user_id: str, admin=Depends(require_super_admin)):
    """List feedback submitted by a specific user."""
    user = (await db.collection('users').document(user_id).get()).to_dict()
    if not user:
        raise HTTPException(404, "User not found")
    items = []
    async for d in db.collection('feedbacks').where(filter=firestore.FieldFilter('user_id', '==', user_id)).stream():
        doc = _normalize_user_doc(d)
        if doc.get("user_id") != user_id:
            continue
        items.append(doc)
    items.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
    return {"user_id": user_id, "items": items, "total": len(items)}


@admin_api.get("/users/{user_id}/activity")
async def admin_get_user_activity(
    user_id: str,
    page: int = 1,
    page_size: int = 30,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    admin=Depends(require_super_admin),
):
    """Unified chronological activity feed strictly for one user (cases, documents, transactions, feedback, admin audit actions)."""
    user = (await db.collection('users').document(user_id).get()).to_dict()
    if not user:
        raise HTTPException(404, "User not found")

    events = []
    async for d in db.collection('cases').where(filter=firestore.FieldFilter('user_id', '==', user_id)).stream():
        c = d.to_dict() or {}
        if c.get("user_id") != user_id:
            continue
        events.append({
            "id": f"case:{c.get('id') or d.id}",
            "type": "case",
            "title": c.get("nickname") or c.get("party_name") or c.get("case_number") or "Case Created",
            "detail": f"{c.get('case_number') or ''} ({c.get('status') or 'active'})".strip(),
            "timestamp": str(c.get("created_at") or c.get("updated_at") or ""),
        })

    async for d in db.collection('applications').where(filter=firestore.FieldFilter('user_id', '==', user_id)).stream():
        a = d.to_dict() or {}
        if a.get("user_id") != user_id:
            continue
        events.append({
            "id": f"doc:{a.get('id') or d.id}",
            "type": "document",
            "title": a.get("template_name") or a.get("template_id") or "Document Generated",
            "detail": f"{str(a.get('format') or 'pdf').upper()} · {str(a.get('language') or '').upper()}".strip(),
            "timestamp": str(a.get("created_at") or ""),
        })

    async for d in db.collection('transactions').where(filter=firestore.FieldFilter('user_id', '==', user_id)).stream():
        t = d.to_dict() or {}
        if t.get("user_id") != user_id:
            continue
        cr = t.get("credits") or 0
        amt = t.get("amount") or 0
        events.append({
            "id": f"txn:{t.get('id') or d.id}",
            "type": "transaction",
            "title": str(t.get("reason") or t.get("plan_name") or t.get("type") or "Transaction"),
            "detail": f"{'+' if cr > 0 else ''}{cr} credits" + (f" · ₹{amt}" if amt else ""),
            "timestamp": str(t.get("created_at") or ""),
        })

    async for d in db.collection('feedbacks').where(filter=firestore.FieldFilter('user_id', '==', user_id)).stream():
        fb = d.to_dict() or {}
        if fb.get("user_id") != user_id:
            continue
        events.append({
            "id": f"fb:{fb.get('id') or d.id}",
            "type": "feedback",
            "title": fb.get("subject") or fb.get("category") or "Feedback Submitted",
            "detail": str(fb.get("status") or "open"),
            "timestamp": str(fb.get("created_at") or ""),
        })

    async for d in db.collection('audit_logs').where(filter=firestore.FieldFilter('entity_id', '==', user_id)).stream():
        al = d.to_dict() or {}
        events.append({
            "id": f"audit:{al.get('id') or d.id}",
            "type": "admin_audit",
            "title": f"Admin: {al.get('action') or 'action'}",
            "detail": f"{al.get('admin_email') or 'admin'}" + (f" — {al.get('reason')}" if al.get("reason") else ""),
            "timestamp": str(al.get("timestamp") or al.get("created_at") or ""),
        })

    filtered = []
    for ev in events:
        ts_val = ev["timestamp"]
        if start_date and ts_val[:10] < start_date[:10]:
            continue
        if end_date and ts_val[:10] > end_date[:10]:
            continue
        filtered.append(ev)

    filtered.sort(key=lambda x: x["timestamp"], reverse=True)
    eff_limit = min(max(page_size, 1), 200)
    eff_offset = (max(page, 1) - 1) * eff_limit
    return {
        "user_id": user_id,
        "items": filtered[eff_offset:eff_offset + eff_limit],
        "total": len(filtered),
        "page": max(page, 1),
        "page_size": eff_limit,
        "total_pages": math.ceil(len(filtered) / eff_limit) if filtered else 1,
    }


# ============================================================
# AUDIT LOGS ADMIN API
# ============================================================

@admin_api.get("/audit-logs")
async def admin_audit_logs(
    page: int = 1,
    page_size: int = 25,
    limit: Optional[int] = None,
    offset: Optional[int] = None,
    action: Optional[str] = None,
    admin_id: Optional[str] = None,
    entity_type: Optional[str] = None,
    entity_id: Optional[str] = None,
    q: Optional[str] = None,
    search: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    admin=Depends(require_super_admin),
):
    """List recorded admin actions, newest first, with comprehensive filters."""
    query = {}
    if action and action != "all":
        query["action"] = action
    if admin_id and admin_id != "all":
        query["admin_id"] = admin_id
    if entity_type and entity_type != "all":
        query["entity_type"] = entity_type
    if entity_id:
        query["entity_id"] = entity_id
    
    search_term = (search or q or "").strip()
    if search_term:
        q_re = re.compile(re.escape(search_term), re.IGNORECASE)
        query["$or"] = [
            {"action": q_re},
            {"admin_email": q_re},
            {"entity_id": q_re},
            {"reason": q_re},
            {"target": q_re},
        ]
    
    if start_date or end_date:
        date_q = {}
        if start_date:
            date_q["$gte"] = start_date
        if end_date:
            date_q["$lte"] = end_date
        query["timestamp"] = date_q

    eff_limit = limit if limit is not None else page_size
    eff_limit = min(max(eff_limit, 1), 200)
    eff_offset = offset if offset is not None else (max(page, 1) - 1) * eff_limit
    eff_page = page if page is not None else (eff_offset // eff_limit + 1)

    all_items = [d.to_dict() async for d in db.collection('audit_logs').stream()]
    filtered_items = []
    search_lower = search_term.lower()
    for item in all_items:
        match = True
        if "action" in query and item.get("action") != query["action"]:
            match = False
        if "admin_id" in query and item.get("admin_id") != query["admin_id"]:
            match = False
        if "entity_type" in query and item.get("entity_type") != query["entity_type"]:
            match = False
        if "entity_id" in query and item.get("entity_id") != query["entity_id"]:
            match = False
        if search_lower:
            hay = " ".join(str(item.get(k) or "") for k in ("action", "admin_email", "admin_name", "entity_id", "reason", "target")).lower()
            if search_lower not in hay:
                match = False
        ts_val = str(item.get("timestamp") or item.get("created_at") or "")
        if start_date and ts_val[:10] < start_date[:10]:
            match = False
        if end_date and ts_val[:10] > end_date[:10]:
            match = False
        if match:
            filtered_items.append(item)
            
    filtered_items.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
    total = len(filtered_items)
    items = filtered_items[eff_offset:eff_offset+eff_limit]
    total_pages = math.ceil(total / eff_limit) if total > 0 else 1

    return {
        "audit_logs": items,
        "items": items,
        "total": total,
        "page": eff_page,
        "page_size": eff_limit,
        "limit": eff_limit,
        "offset": eff_offset,
        "total_pages": total_pages,
    }


async def _admin_owner_map(user_ids: set) -> dict:
    """Batch-fetch public user info (chunked for Firestore IN-query limit, never exposes hashes)."""
    clean_ids = [uid for uid in user_ids if uid]
    if not clean_ids or db is None:
        return {}
    out: dict = {}
    for i in range(0, len(clean_ids), 30):
        chunk = clean_ids[i:i + 30]
        docs = [d.to_dict() async for d in db.collection('users').where(filter=firestore.FieldFilter('id', 'in', chunk)).stream()]
        for u in docs:
            uid = u.get("id")
            if uid:
                out[uid] = _sanitize_public_user(u)
    return out


# ============================================================
# FEEDBACK ADMIN API
# ============================================================

@admin_api.get("/feedback")
async def admin_list_feedback(
    status: str = "all",
    category: Optional[str] = None,
    user_id: Optional[str] = None,
    q: Optional[str] = None,
    search: Optional[str] = None,
    month: Optional[str] = None,
    page: int = 1,
    page_size: int = 25,
    limit: Optional[int] = None,
    offset: Optional[int] = None,
    admin=Depends(get_admin),
):
    """List user feedback items for admins only with filtering and counts."""
    if db is None:
        raise HTTPException(503, "Database service unavailable")
    all_items = [_normalize_user_doc(d) async for d in db.collection("feedbacks").stream()]
    if user_id:
        all_items = [fb for fb in all_items if fb.get("user_id") == user_id]

    month_filtered = [
        fb for fb in all_items
        if not (month and month != "all") or _iso_month_ist(fb.get("created_at")) == month
    ]
    open_count = sum(1 for fb in month_filtered if fb.get("status") != "replied")
    replied_count = sum(1 for fb in month_filtered if fb.get("status") == "replied")

    search_term = (search or q or "").strip().lower()
    filtered = []
    for fb in month_filtered:
        if status and status != "all":
            if status == "open" and fb.get("status") == "replied":
                continue
            if status == "replied" and fb.get("status") != "replied":
                continue
        if category and category != "all" and (fb.get("category") or "").lower() != category.lower():
            continue
        if search_term:
            hay = " ".join(str(fb.get(k) or "") for k in (
                "id", "user_id", "user_name", "user_mobile", "user_email", "subject", "message", "admin_reply", "category"
            )).lower()
            if search_term not in hay:
                continue
        filtered.append(fb)

    filtered.sort(key=lambda fb: fb.get("created_at") or "", reverse=True)

    eff_limit = min(max(limit if limit is not None else page_size, 1), 200)
    eff_offset = offset if offset is not None else (max(page, 1) - 1) * eff_limit
    eff_page = (eff_offset // eff_limit) + 1
    paged = filtered[eff_offset:eff_offset + eff_limit]

    owners = await _admin_owner_map({fb.get("user_id") for fb in paged})
    for fb in paged:
        if fb.get("user_id") in owners:
            fb["user"] = owners[fb["user_id"]]

    return {
        "feedbacks": paged,
        "items": paged,
        "total": len(filtered),
        "total_all": len(month_filtered),
        "open_count": open_count,
        "replied_count": replied_count,
        "page": eff_page,
        "page_size": eff_limit,
        "limit": eff_limit,
        "offset": eff_offset,
        "total_pages": math.ceil(len(filtered) / eff_limit) if filtered else 1,
    }


@admin_api.post("/feedback/{feedback_id}/reply")
async def admin_reply_feedback(feedback_id: str, req: FeedbackReplyReq, admin=Depends(get_admin)):
    """Answer a user's feedback and deliver the answer directly into the user's notifications."""
    if db is None:
        raise HTTPException(503, "Database service unavailable")
    clean_reply = (req.reply or "").strip()
    if not clean_reply:
        raise HTTPException(400, "Reply message cannot be empty.")
    if len(clean_reply) > 3000:
        raise HTTPException(400, "Reply message must be under 3000 characters.")

    fb_ref = db.collection("feedbacks").document(feedback_id)
    fb_snap = await fb_ref.get()
    if not fb_snap.exists:
        raise HTTPException(404, "Feedback not found")
    fb = fb_snap.to_dict() or {}

    ts = now().isoformat()
    notif_id = f"notif_fb_{feedback_id}_{uuid.uuid4().hex[:6]}"
    admin_name = admin.get("name") or admin.get("email") or "NyaySetu Pro Team"

    updates = {
        "admin_reply": clean_reply,
        "status": "replied",
        "replied_at": ts,
        "replied_by": admin.get("id"),
        "replied_by_name": admin_name,
        "notification_id": notif_id,
        "updated_at": ts,
    }
    await fb_ref.set(updates, merge=True)
    updated_fb = {**fb, "id": feedback_id, **updates}

    notif_doc = None
    target_uid = fb.get("user_id")
    if target_uid:
        subj = (fb.get("subject") or "").strip()
        title = f"Reply to your feedback: {subj}" if subj else "Reply to your feedback"
        notif_doc = {
            "id": notif_id,
            "user_id": target_uid,
            "title": title,
            "message": clean_reply,
            "type": "feedback_reply",
            "feedback_id": feedback_id,
            "priority": "high",
            "link": "/feedback",
            "read": False,
            "created_at": ts,
            "created_by": admin.get("id") or "admin",
        }
        await db.collection("notifications").document(notif_id).set(notif_doc)

    await create_admin_audit_log(
        admin=admin,
        action="feedback_replied",
        entity_type="feedback",
        entity_id=feedback_id,
        old_value={"status": fb.get("status"), "admin_reply": fb.get("admin_reply")},
        new_value={"status": "replied", "admin_reply": clean_reply, "notification_id": notif_id},
    )
    return {"success": True, "feedback": updated_fb, "notification": notif_doc}


# ============================================================
# APPLICATIONS ADMIN API
# ============================================================

@admin_api.get("/applications")
async def admin_list_applications(
    page: int = 1,
    page_size: int = 25,
    limit: Optional[int] = None,
    offset: Optional[int] = None,
    search: Optional[str] = None,
    q: Optional[str] = None,
    user_id: Optional[str] = None,
    template_id: Optional[str] = None,
    case_id: Optional[str] = None,
    format: Optional[str] = None,
    language: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    sort_by: str = "created_at",
    sort_order: str = "desc",
    admin=Depends(require_super_admin),
):
    """List all generated documents across the platform with strict user/template/case/date filtering."""
    eff_limit = limit if limit is not None else page_size
    eff_limit = min(max(eff_limit, 1), 200)
    eff_offset = offset if offset is not None else (max(page, 1) - 1) * eff_limit
    eff_page = (eff_offset // eff_limit + 1)

    sort_reverse = sort_order.lower() in ("desc", "-1")
    sort_field = sort_by if sort_by in ("created_at", "filename", "template_name") else "created_at"
    search_term = (search or q or "").strip().lower()

    if user_id:
        raw_stream = db.collection('applications').where(filter=firestore.FieldFilter('user_id', '==', user_id)).stream()
    else:
        raw_stream = db.collection('applications').stream()

    filtered = []
    async for d in raw_stream:
        doc = d.to_dict() or {}
        if not doc.get("id"):
            doc["id"] = d.id
        if user_id and doc.get("user_id") != user_id:
            continue
        if template_id and doc.get("template_id") != template_id:
            continue
        if case_id and doc.get("case_id") != case_id:
            continue
        if format and format != "all" and str(doc.get("format") or "").lower() != format.lower():
            continue
        if language and language != "all" and str(doc.get("language") or "").lower() != language.lower():
            continue
        if search_term:
            hay = " ".join(str(doc.get(k) or "") for k in ("filename", "template_name", "template_id", "id")).lower()
            if search_term not in hay:
                continue
        created_at = str(doc.get("created_at") or "")
        if start_date and created_at[:10] < start_date[:10]:
            continue
        if end_date and created_at[:10] > end_date[:10]:
            continue
        filtered.append(doc)

    filtered.sort(key=lambda x: str(x.get(sort_field) or ""), reverse=sort_reverse)
    total = len(filtered)
    items = filtered[eff_offset:eff_offset + eff_limit]
    total_pages = math.ceil(total / eff_limit) if total > 0 else 1

    u_ids = {a.get("user_id") for a in items if a.get("user_id")}
    owners = await _admin_owner_map(u_ids)
    for a in items:
        a["user"] = owners.get(a.get("user_id"))

    return {
        "applications": items,
        "items": items,
        "total": total,
        "page": eff_page,
        "page_size": eff_limit,
        "limit": eff_limit,
        "offset": eff_offset,
        "total_pages": total_pages,
    }


@admin_api.get("/applications/{application_id}")
async def admin_get_application(application_id: str, admin=Depends(require_super_admin)):
    """Full detail of a generated document: file metadata, case info, owner info, draft link."""
    app_doc = (await db.collection('applications').document(application_id).get()).to_dict()
    if not app_doc:
        raise HTTPException(404, "Application not found")
    
    owner = None
    if app_doc.get("user_id"):
        _raw_owner = (await db.collection('users').document(app_doc["user_id"]).get()).to_dict()
        owner = _sanitize_public_user(_raw_owner) if _raw_owner else None
    
    case_doc = None
    if app_doc.get("case_id"):
        c = (await db.collection('cases').document(app_doc["case_id"]).get()).to_dict()
        if c:
            case_doc = enrich_case(c)

    draft_doc = None
    if app_doc.get("user_id") and app_doc.get("template_id"):
        draft_doc = None
        async for _d in db.collection('drafts').where(filter=firestore.FieldFilter('user_id', '==', app_doc["user_id"])).where(filter=firestore.FieldFilter('template_id', '==', app_doc["template_id"])).limit(1).stream():
            draft_doc = _d.to_dict()
            break

    return {
        "application": app_doc,
        "id": app_doc.get("id"),
        "user_id": app_doc.get("user_id"),
        "template_id": app_doc.get("template_id"),
        "template_name": app_doc.get("template_name"),
        "case_id": app_doc.get("case_id"),
        "language": app_doc.get("language"),
        "format": app_doc.get("format"),
        "filename": app_doc.get("filename"),
        "file_size": app_doc.get("file_size"),
        "sha256": app_doc.get("sha256"),
        "generator_version": app_doc.get("generator_version"),
        "engine": app_doc.get("engine"),
        "font_family": app_doc.get("font_family"),
        "created_at": app_doc.get("created_at"),
        "user": owner,
        "case": case_doc,
        "draft": draft_doc,
    }


# ============================================================
# CASES ADMIN API
# ============================================================

@admin_api.get("/cases")
async def admin_list_cases(
    page: int = 1,
    page_size: int = 25,
    limit: Optional[int] = None,
    offset: Optional[int] = None,
    q: Optional[str] = None,
    search: Optional[str] = None,
    status: str = "all",
    category: Optional[str] = None,
    user_id: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    month: Optional[str] = None,
    sort_by: str = "updated_at",
    sort_order: str = "desc",
    admin=Depends(get_admin),
):
    """List all cases with search, filters, pagination, and owner info."""
    query: dict = {}
    if status != "all":
        if status == "active":
            query["status"] = {"$ne": "archived"}
        else:
            query["status"] = status
    if user_id:
        query["user_id"] = user_id
    
    search_term = (search or q or "").strip()
    if search_term:
        q_re = re.compile(re.escape(search_term), re.IGNORECASE)
        query["$or"] = [
            {"nickname": q_re},
            {"case_number": q_re},
            {"party_name": q_re},
            {"opposite_party": q_re},
            {"client_name": q_re},
            {"client_mobile": q_re},
            {"case_type_custom": q_re},
            {"court_custom": q_re},
        ]
    
    if start_date or end_date:
        date_q = {}
        if start_date:
            date_q["$gte"] = start_date
        if end_date:
            date_q["$lte"] = end_date
        query["created_at"] = date_q

    eff_limit = limit if limit is not None else page_size
    eff_limit = min(max(eff_limit, 1), 200)
    eff_offset = offset if offset is not None else (max(page, 1) - 1) * eff_limit
    eff_page = page if page is not None else (eff_offset // eff_limit + 1)

    sort_direction = -1 if sort_order.lower() in ("desc", "-1") else 1
    sort_field = sort_by if sort_by in ("created_at", "updated_at", "case_number", "nickname") else "updated_at"

    items = []
    if user_id:
        case_stream = db.collection('cases').where(filter=firestore.FieldFilter('user_id', '==', user_id)).stream()
    else:
        case_stream = db.collection('cases').limit(2000).stream()
    async for d in case_stream:
        doc = d.to_dict() or {}
        if not doc.get("id"):
            doc["id"] = d.id
        if user_id and doc.get("user_id") != user_id:
            continue
        if doc.get("application_count") is None:
            doc["application_count"] = 0
        items.append(doc)

    items.sort(
        key=lambda x: str(x.get(sort_field) or x.get("updated_at") or x.get("created_at") or ""),
        reverse=(sort_direction == -1)
    )
    
    # In-memory filtering because Firestore lacks complex $or and regex
    norm_month = _normalize_month_filter(month)
    thirty_days_ago = (now() - timedelta(days=30)).isoformat()
    filtered = []
    for c in items:
        if not _matches_period(c.get("created_at"), norm_month, thirty_days_ago):
            continue
        # Status filter
        if status != "all":
            if status == "active" and c.get("status") == "archived":
                continue
            elif status != "active" and c.get("status") != status:
                continue
        
        # User filter
        if user_id and c.get("user_id") != user_id:
            continue
            
        # Date filters
        if start_date and c.get("created_at", "") < start_date:
            continue
        if end_date and c.get("created_at", "") > end_date:
            continue
            
        # Search term filter
        if search_term:
            q_lower = search_term.lower()
            fields_to_search = [
                c.get("nickname", ""),
                c.get("case_number", ""),
                c.get("party_name", ""),
                c.get("opposite_party", ""),
                c.get("client_name", ""),
                c.get("client_mobile", ""),
                c.get("case_type_custom", ""),
                c.get("court_custom", "")
            ]
            if not any(q_lower in str(f).lower() for f in fields_to_search):
                continue
                
        filtered.append(c)

    items = [enrich_case(c) for c in filtered]
    if category and category != "All" and category != "all":
        items = [c for c in items if c.get("category") == category]
    
    total = len(items)
    paged_items = items[eff_offset:eff_offset + eff_limit]
    owner_ids = {c.get("user_id") for c in paged_items if c.get("user_id")}
    owners = await _admin_owner_map(owner_ids)
    for c in paged_items:
        c["owner"] = owners.get(c.get("user_id"))

    total_pages = math.ceil(total / eff_limit) if total > 0 else 1

    return {
        "cases": paged_items,
        "items": paged_items,
        "total": total,
        "page": eff_page,
        "page_size": eff_limit,
        "limit": eff_limit,
        "offset": eff_offset,
        "total_pages": total_pages,
    }


@admin_api.get("/cases/{case_id}")
async def admin_get_case(case_id: str, admin=Depends(get_admin)):
    """Full admin case detail: enriched case, owner profile, drafts, and generated applications."""
    snap = await db.collection('cases').document(case_id).get()
    if not snap.exists:
        raise HTTPException(404, "Case not found")
    c = snap.to_dict()
    if not c.get("id"):
        c["id"] = snap.id
    c = enrich_case(c)
    owner = None
    if c.get("user_id"):
        owner = None
        async for _d in db.collection('users').where(filter=firestore.FieldFilter('id', '==', c["user_id"])).limit(1).stream():
            owner = _d.to_dict()
            break
    applications = [d.to_dict() async for d in db.collection('applications').where(filter=firestore.FieldFilter('case_id', '==', case_id)).limit(200).stream()]
    applications.sort(key=lambda x: x.get("created_at") or "", reverse=True)
    drafts = [d.to_dict() async for d in db.collection('drafts').where(filter=firestore.FieldFilter('case_id', '==', case_id)).limit(200).stream()]
    c["application_count"] = len(applications)
    return {
        "case": c,
        "owner": owner,
        "applications": applications,
        "drafts": drafts,
    }


@admin_api.post("/cases/{case_id}/archive")
async def admin_archive_case(case_id: str, admin=Depends(get_admin)):
    """Admin archive of a case (preserves data, hides from active lawyer list)."""
    doc = await db.collection('cases').document(case_id).get()
    if not doc.exists:
        raise HTTPException(404, "Case not found")
    await db.collection('cases').document(case_id).set({"status": "archived", "updated_at": now().isoformat()}, merge=True)
    await create_admin_audit_log(admin=admin, action="case_archive", entity_type="case", entity_id=case_id)
    return {"success": True, "status": "archived"}


@admin_api.post("/cases/{case_id}/restore")
async def admin_restore_case(case_id: str, admin=Depends(get_admin)):
    """Admin restore of an archived case back to active."""
    doc = await db.collection('cases').document(case_id).get()
    if not doc.exists:
        raise HTTPException(404, "Case not found")
    await db.collection('cases').document(case_id).set({"status": "active", "updated_at": now().isoformat()}, merge=True)
    await create_admin_audit_log(admin=admin, action="case_restore", entity_type="case", entity_id=case_id)
    return {"success": True, "status": "active"}


@admin_api.delete("/cases/{case_id}")
async def admin_delete_case(case_id: str, admin=Depends(get_admin)):
    """Admin endpoint to permanently delete a case if and only if it has NO dependent applications or drafts."""
    doc = await db.collection('cases').document(case_id).get()
    if not doc.exists:
        raise HTTPException(404, "Case not found")
    
    # Check for dependent applications or drafts
    apps = [d.to_dict() async for d in db.collection('applications').where(filter=firestore.FieldFilter('case_id', '==', case_id)).limit(10).stream()]
    drafts = [d.to_dict() async for d in db.collection('drafts').where(filter=firestore.FieldFilter('case_id', '==', case_id)).limit(10).stream()]
    app_count = len(apps)
    draft_count = len(drafts)
    if app_count > 0 or draft_count > 0:
        details = []
        if app_count > 0:
            details.append(f"{app_count} generated application{'s' if app_count > 1 else ''}")
        if draft_count > 0:
            details.append(f"{draft_count} saved draft{'s' if draft_count > 1 else ''}")
        raise HTTPException(
            status_code=400,
            detail=f"Cannot delete case: This case has {' and '.join(details)} linked to it. Cases with document history cannot be deleted. Archive the case instead to preserve records."
        )
        
    await db.collection('cases').document(case_id).delete()
    await create_admin_audit_log(admin=admin, action="case_delete", entity_type="case", entity_id=case_id)
    return {"success": True, "deleted": case_id}


@admin_api.delete("/cases/{case_id}/cascade")
async def admin_cascade_delete_case(case_id: str, admin=Depends(get_admin)):
    """Admin-only controlled cascade cleanup of a test case together with its linked applications and drafts.
    Safe and transactionally batched. Does not affect any unrelated cases or documents."""
    doc = await db.collection('cases').document(case_id).get()
    if not doc.exists:
        raise HTTPException(404, "Case not found")

    case_data = doc.to_dict() or {}

    # Query all linked applications and drafts
    apps = [d async for d in db.collection('applications').where(filter=firestore.FieldFilter('case_id', '==', case_id)).stream()]
    drafts = [d async for d in db.collection('drafts').where(filter=firestore.FieldFilter('case_id', '==', case_id)).stream()]

    app_ids = [d.id for d in apps]
    draft_ids = [d.id for d in drafts]

    batch_mgr = FirestoreBatchManager(db, max_ops=400)
    for app_id in app_ids:
        await batch_mgr.add_delete(db.collection('applications').document(app_id))
    for draft_id in draft_ids:
        await batch_mgr.add_delete(db.collection('drafts').document(draft_id))
    await batch_mgr.add_delete(db.collection('cases').document(case_id))

    await batch_mgr.commit()

    await create_admin_audit_log(
        admin=admin,
        action="case_cascade_delete",
        entity_type="case",
        entity_id=case_id,
        metadata={
            "case_id": case_id,
            "case_number": case_data.get("case_number"),
            "nickname": case_data.get("nickname"),
            "category": case_data.get("category"),
            "deleted_applications_count": len(app_ids),
            "deleted_drafts_count": len(draft_ids),
            "deleted_application_ids": app_ids,
            "deleted_draft_ids": draft_ids,
        },
        reason="Admin controlled cascade cleanup of test case and linked data"
    )

    return {
        "success": True,
        "deleted_case_id": case_id,
        "deleted_applications_count": len(app_ids),
        "deleted_drafts_count": len(draft_ids),
    }


@admin_api.post("/cases/bulk-archive")
async def admin_bulk_archive_cases(req: CaseBulkActionReq, admin=Depends(get_admin)):
    """Bulk archive cases with FirestoreBatchManager and audit logging."""
    clean_ids = _sanitize_bulk_ids(req.ids)
    if not clean_ids:
        return {"success": True, "updated_count": 0, "archived_ids": []}

    ts = now().isoformat()
    archived_ids = []
    batch_mgr = FirestoreBatchManager(db, max_ops=400)

    for cid in clean_ids:
        snap = await db.collection('cases').document(cid).get()
        if not snap.exists:
            continue
        case_data = snap.to_dict() or {}
        if case_data.get("status") == "archived":
            archived_ids.append(cid)
            continue
        await batch_mgr.add_set(
            db.collection('cases').document(cid),
            {"status": "archived", "updated_at": ts},
            merge=True,
        )
        archived_ids.append(cid)

    if archived_ids:
        await batch_mgr.commit()

    await create_admin_audit_log(
        admin=admin,
        action="case_bulk_archive",
        entity_type="case",
        metadata={"count": len(archived_ids), "ids": archived_ids},
    )
    return {
        "success": True,
        "updated_count": len(archived_ids),
        "archived_ids": archived_ids,
    }


@admin_api.post("/cases/bulk-restore")
async def admin_bulk_restore_cases(req: CaseBulkActionReq, admin=Depends(get_admin)):
    """Bulk restore cases back to active status with FirestoreBatchManager and audit logging."""
    clean_ids = _sanitize_bulk_ids(req.ids)
    if not clean_ids:
        return {"success": True, "updated_count": 0, "restored_ids": []}

    ts = now().isoformat()
    restored_ids = []
    batch_mgr = FirestoreBatchManager(db, max_ops=400)

    for cid in clean_ids:
        snap = await db.collection('cases').document(cid).get()
        if not snap.exists:
            continue
        case_data = snap.to_dict() or {}
        if case_data.get("status") == "active":
            restored_ids.append(cid)
            continue
        await batch_mgr.add_set(
            db.collection('cases').document(cid),
            {"status": "active", "updated_at": ts},
            merge=True,
        )
        restored_ids.append(cid)

    if restored_ids:
        await batch_mgr.commit()

    await create_admin_audit_log(
        admin=admin,
        action="case_bulk_restore",
        entity_type="case",
        metadata={"count": len(restored_ids), "ids": restored_ids},
    )
    return {
        "success": True,
        "updated_count": len(restored_ids),
        "restored_ids": restored_ids,
    }


@admin_api.post("/cases/bulk-delete")
async def admin_bulk_delete_cases(req: CaseBulkActionReq, admin=Depends(get_admin)):
    """Bulk permanently delete cases if and only if they have ZERO dependent applications or drafts.
    Protected cases are returned in blocked_cases with explanatory reasons."""
    clean_ids = _sanitize_bulk_ids(req.ids)
    if not clean_ids:
        return {
            "success": True,
            "deleted_count": 0,
            "blocked_count": 0,
            "deleted_ids": [],
            "blocked_cases": [],
        }

    deleted_ids = []
    blocked_cases = []
    batch_mgr = FirestoreBatchManager(db, max_ops=400)

    for cid in clean_ids:
        snap = await db.collection('cases').document(cid).get()
        if not snap.exists:
            continue
        case_data = snap.to_dict() or {}

        # Check for dependent records in applications and drafts
        apps = [d.to_dict() async for d in db.collection('applications').where(filter=firestore.FieldFilter('case_id', '==', cid)).limit(5).stream()]
        drafts = [d.to_dict() async for d in db.collection('drafts').where(filter=firestore.FieldFilter('case_id', '==', cid)).limit(5).stream()]
        app_count = max(len(apps), int(case_data.get("application_count") or 0))
        draft_count = len(drafts)

        if app_count > 0 or draft_count > 0:
            reasons = []
            if app_count > 0:
                reasons.append(f"{app_count} generated application{'s' if app_count > 1 else ''}")
            if draft_count > 0:
                reasons.append(f"{draft_count} draft{'s' if draft_count > 1 else ''}")
            blocked_cases.append({
                "case_id": cid,
                "case_number": case_data.get("case_number") or case_data.get("nickname") or cid,
                "reason": f"Case has {' and '.join(reasons)} linked to it.",
                "application_count": app_count,
                "draft_count": draft_count,
            })
        else:
            await batch_mgr.add_delete(db.collection('cases').document(cid))
            deleted_ids.append(cid)

    if deleted_ids:
        await batch_mgr.commit()

    await create_admin_audit_log(
        admin=admin,
        action="case_bulk_delete",
        entity_type="case",
        metadata={
            "deleted_count": len(deleted_ids),
            "blocked_count": len(blocked_cases),
            "deleted_ids": deleted_ids,
            "blocked_cases": blocked_cases,
        },
    )
    return {
        "success": True,
        "deleted_count": len(deleted_ids),
        "blocked_count": len(blocked_cases),
        "deleted_ids": deleted_ids,
        "blocked_cases": blocked_cases,
    }


@admin_api.post("/cases/bulk-cascade-delete")
async def admin_bulk_cascade_delete_cases(req: CaseBulkActionReq, admin=Depends(get_admin)):
    """Admin-only controlled bulk cascade cleanup of multiple test cases together with their linked applications and drafts.
    Safely batched with FirestoreBatchManager. Deletes ONLY records linked to the provided case IDs."""
    clean_ids = _sanitize_bulk_ids(req.ids)
    if not clean_ids:
        return {
            "success": True,
            "deleted_cases_count": 0,
            "deleted_case_ids": [],
            "deleted_applications_count": 0,
            "deleted_drafts_count": 0,
            "details": [],
        }

    deleted_case_ids = []
    total_apps_count = 0
    total_drafts_count = 0
    details = []
    batch_mgr = FirestoreBatchManager(db, max_ops=400)

    for cid in clean_ids:
        snap = await db.collection('cases').document(cid).get()
        if not snap.exists:
            continue
        case_data = snap.to_dict() or {}

        # Fetch all linked applications and drafts for this case
        apps = [d async for d in db.collection('applications').where(filter=firestore.FieldFilter('case_id', '==', cid)).stream()]
        drafts = [d async for d in db.collection('drafts').where(filter=firestore.FieldFilter('case_id', '==', cid)).stream()]

        app_ids = [d.id for d in apps]
        draft_ids = [d.id for d in drafts]

        for app_id in app_ids:
            await batch_mgr.add_delete(db.collection('applications').document(app_id))
        for draft_id in draft_ids:
            await batch_mgr.add_delete(db.collection('drafts').document(draft_id))
        await batch_mgr.add_delete(db.collection('cases').document(cid))

        deleted_case_ids.append(cid)
        total_apps_count += len(app_ids)
        total_drafts_count += len(draft_ids)
        details.append({
            "case_id": cid,
            "case_number": case_data.get("case_number") or case_data.get("nickname") or cid,
            "deleted_applications_count": len(app_ids),
            "deleted_drafts_count": len(draft_ids),
        })

    if deleted_case_ids:
        await batch_mgr.commit()

    await create_admin_audit_log(
        admin=admin,
        action="case_bulk_cascade_delete",
        entity_type="case",
        metadata={
            "deleted_cases_count": len(deleted_case_ids),
            "deleted_case_ids": deleted_case_ids,
            "total_deleted_applications": total_apps_count,
            "total_deleted_drafts": total_drafts_count,
            "details": details,
        },
        reason="Admin controlled bulk cascade cleanup of test cases and linked data"
    )

    return {
        "success": True,
        "deleted_cases_count": len(deleted_case_ids),
        "deleted_case_ids": deleted_case_ids,
        "deleted_applications_count": total_apps_count,
        "deleted_drafts_count": total_drafts_count,
        "details": details,
    }


@admin_api.post("/cases/reset-all-test-data")
async def admin_clean_reset_all_test_data(req: AdminResetCasesReq, admin=Depends(require_super_admin)):
    """One-time Super Admin ONLY action to permanently remove ALL existing dummy cases
    and ONLY records directly linked to cases (applications, drafts).
    Does NOT touch users, templates, plans, catalog items, settings, or audit logs."""
    if req.confirm_text.strip() != "DELETE ALL TEST CASES":
        raise HTTPException(
            400,
            "Confirmation text mismatch. You must type 'DELETE ALL TEST CASES' exactly to confirm this action."
        )

    # 1. Fetch all existing cases
    cases = [d async for d in db.collection('cases').stream()]
    case_ids = [d.id for d in cases]

    # 2. Fetch all dependent applications and drafts linked to cases
    all_apps = [d async for d in db.collection('applications').stream()]
    all_drafts = [d async for d in db.collection('drafts').stream()]

    target_app_ids = []
    for d in all_apps:
        cid = (d.to_dict() or {}).get("case_id")
        if cid and str(cid).strip():
            target_app_ids.append(d.id)

    target_draft_ids = []
    for d in all_drafts:
        cid = (d.to_dict() or {}).get("case_id")
        if cid and str(cid).strip():
            target_draft_ids.append(d.id)

    batch_mgr = FirestoreBatchManager(db, max_ops=400)
    for app_id in target_app_ids:
        await batch_mgr.add_delete(db.collection('applications').document(app_id))
    for draft_id in target_draft_ids:
        await batch_mgr.add_delete(db.collection('drafts').document(draft_id))
    for cid in case_ids:
        await batch_mgr.add_delete(db.collection('cases').document(cid))

    if case_ids or target_app_ids or target_draft_ids:
        await batch_mgr.commit()

    await create_admin_audit_log(
        admin=admin,
        action="cases_clean_reset_all_test_data",
        entity_type="cases",
        entity_id="all",
        metadata={
            "deleted_cases_count": len(case_ids),
            "deleted_applications_count": len(target_app_ids),
            "deleted_drafts_count": len(target_draft_ids),
            "deleted_case_ids": case_ids,
        },
        reason="Super Admin clean reset of all dummy test cases and case-linked data"
    )

    return {
        "success": True,
        "deleted_cases_count": len(case_ids),
        "deleted_applications_count": len(target_app_ids),
        "deleted_drafts_count": len(target_draft_ids),
    }


# ============================================================
# PLANS ADMIN API
# ============================================================

@admin_api.get("/plans")
async def admin_list_plans(admin=Depends(require_super_admin)):
    """List all plans (including inactive) for admin management."""
    items = await _load_plans()
    items = sorted(items, key=lambda p: p.get("price") or 0)
    return [{**p, "per_template": round((p.get("price") or 0) / (p.get("credits") or 1), 2),
             "active": p.get("active") is not False} for p in items]


@admin_api.get("/plans/{plan_id}")
async def admin_get_plan(plan_id: str, admin=Depends(require_super_admin)):
    """Get single plan detail."""
    if plan_id in REMOVED_PLAN_IDS:
        raise HTTPException(404, "Plan not found")
    plan = (await db.collection('plans').document(plan_id).get()).to_dict()
    if not plan:
        seed_plan = next((p for p in PLANS if p["id"] == plan_id), None)
        if seed_plan:
            plan = dict(seed_plan, active=True)
        else:
            raise HTTPException(404, "Plan not found")
    return {
        **plan,
        "per_template": round((plan.get("price") or 0) / (plan.get("credits") or 1), 2),
        "active": plan.get("active") is not False,
    }


@admin_api.post("/plans")
async def admin_create_plan(req: AdminPlanReq, admin=Depends(require_super_admin)):
    """Create a new plan (super admin only)."""
    plan_id = "plan_" + str(int(now().timestamp()))
    existing = (await db.collection('plans').document(plan_id).get()).to_dict()
    if existing:
        raise HTTPException(409, "Plan id collision — retry")
    ts = now().isoformat()
    doc = {
        "id": plan_id,
        "name": req.name,
        "price": req.price,
        "credits": req.credits,
        "popular": req.popular,
        "description": req.description,
        "active": True,
        "created_by": admin["id"],
        "updated_by": admin["id"],
        "created_at": ts,
        "updated_at": ts,
    }
    doc_id = str(uuid.uuid4())
    doc["id"] = doc_id
    await db.collection('plans').document(doc_id).set(doc)
    await create_admin_audit_log(
        admin=admin,
        action="plan_create",
        entity_type="plan",
        entity_id=plan_id,
        new_value=doc,
        metadata={"name": req.name, "price": req.price, "credits": req.credits},
    )
    doc.pop("_id", None)
    invalidate_plans_cache()
    return {"success": True, "plan": _plan_public(doc)}


@admin_api.put("/plans/{plan_id}")
async def admin_update_plan(plan_id: str, req: AdminPlanReq, admin=Depends(require_super_admin)):
    """Update an existing plan (super admin only)."""
    if plan_id in REMOVED_PLAN_IDS:
        raise HTTPException(404, "Plan not found")
    existing = (await db.collection('plans').document(plan_id).get()).to_dict()
    ts = now().isoformat()
    if not existing:
        seed = next((p for p in PLANS if p["id"] == plan_id), None)
        if not seed:
            raise HTTPException(404, "Plan not found")
        existing = {**seed, "active": True, "created_at": ts}
        existing["id"] = plan_id
        await db.collection('plans').document(plan_id).set(existing)
    
    updates = {
        "name": req.name,
        "price": req.price,
        "credits": req.credits,
        "popular": req.popular,
        "description": req.description,
        "updated_by": admin["id"],
        "updated_at": ts,
    }
    await db.collection('plans').document(plan_id).set(updates, merge=True)
    updated = (await db.collection('plans').document(plan_id).get()).to_dict()
    await create_admin_audit_log(
        admin=admin,
        action="plan_update",
        entity_type="plan",
        entity_id=plan_id,
        old_value=existing,
        new_value=updated,
        metadata={"name": req.name, "price": req.price, "credits": req.credits},
    )
    invalidate_plans_cache()
    return {"success": True, "plan": _plan_public(updated)}


@admin_api.post("/plans/{plan_id}/activate")

async def admin_activate_plan(plan_id: str, admin=Depends(require_super_admin)):
    """Activate a plan."""
    if plan_id in REMOVED_PLAN_IDS:
        raise HTTPException(404, "Plan not found")
    existing = (lambda _s: _s.to_dict() if _s.exists else None)(await db.collection('plans').document(plan_id).get())
    ts = now().isoformat()
    if not existing:
        seed = next((p for p in PLANS if p["id"] == plan_id), None)
        if not seed:
            raise HTTPException(404, "Plan not found")
        existing = {**seed, "active": True, "created_at": ts}
        doc_id = existing.get('id') or str(uuid.uuid4()); _doc_copy = existing.copy(); _doc_copy['id'] = doc_id; await db.collection('plans').document(doc_id).set(_doc_copy)
    
    await db.collection('plans').document(plan_id).set({"active": True, "updated_at": ts, "updated_by": admin["id"]}, merge=True)
    await create_admin_audit_log(
        admin=admin,
        action="plan_activate",
        entity_type="plan",
        entity_id=plan_id,
        old_value={"active": existing.get("active")},
        new_value={"active": True},
    )
    updated = (lambda _s: _s.to_dict() if _s.exists else None)(await db.collection('plans').document(plan_id).get())
    invalidate_plans_cache()
    return {"success": True, "plan": _plan_public(updated)}


@admin_api.post("/plans/{plan_id}/deactivate")
async def admin_deactivate_plan(plan_id: str, admin=Depends(require_super_admin)):
    """Deactivate a plan."""
    if plan_id in REMOVED_PLAN_IDS:
        raise HTTPException(404, "Plan not found")
    existing = (lambda _s: _s.to_dict() if _s.exists else None)(await db.collection('plans').document(plan_id).get())
    ts = now().isoformat()
    if not existing:
        seed = next((p for p in PLANS if p["id"] == plan_id), None)
        if not seed:
            raise HTTPException(404, "Plan not found")
        existing = {**seed, "active": True, "created_at": ts}
        doc_id = existing.get('id') or str(uuid.uuid4()); _doc_copy = existing.copy(); _doc_copy['id'] = doc_id; await db.collection('plans').document(doc_id).set(_doc_copy)
    
    await db.collection('plans').document(plan_id).set({"active": False, "updated_at": ts, "updated_by": admin["id"]}, merge=True)
    await create_admin_audit_log(
        admin=admin,
        action="plan_deactivate",
        entity_type="plan",
        entity_id=plan_id,
        old_value={"active": existing.get("active")},
        new_value={"active": False},
    )
    updated = (lambda _s: _s.to_dict() if _s.exists else None)(await db.collection('plans').document(plan_id).get())
    invalidate_plans_cache()
    return {"success": True, "plan": _plan_public(updated)}


@admin_api.post("/plans/{plan_id}/status")
async def admin_set_plan_status(plan_id: str, req: AdminPlanStatusReq,
                                admin=Depends(require_super_admin)):
    """Activate/deactivate a plan (super admin only)."""
    if req.active:
        return await admin_activate_plan(plan_id, admin)
    else:
        return await admin_deactivate_plan(plan_id, admin)


# ============================================================
# CATALOG ADMIN API
# ============================================================

def _catalog_item_id(en: str) -> str:
    base = re.sub(r"[^a-z0-9_]", "_", en.lower().strip().replace(" ", "_"))[:40]
    return f"{base}_{uuid.uuid4().hex[:6]}"


def _build_catalog_doc(kind: str, req: CatalogItemReq, admin: dict, item_id: str) -> dict:
    ts = now().isoformat()
    doc = {
        "id": item_id,
        "en": req.en.strip(),
        "gu": req.gu.strip() or req.en.strip(),
        "active": True,
        "created_by": admin["id"],
        "updated_by": admin["id"],
        "created_at": ts,
        "updated_at": ts,
    }
    if kind == "case-types":
        doc["cat"] = req.cat or "Other"
    elif kind in ("courts", "police-stations", "talukas"):
        doc["district_id"] = req.district_id or "generic"
    elif kind == "laws":
        doc["sections"] = [s.model_dump() for s in (req.sections or [])]
    return doc


@admin_api.get("/catalog/{kind}")
async def admin_list_catalog(kind: str, admin=Depends(require_super_admin)):
    """List all catalog entries (including inactive) for a catalog kind."""
    if kind not in _CATALOG_KINDS:
        raise HTTPException(404, "Unknown catalog kind")
    items = await _load_catalog(kind)
    return [{**i, "active": i.get("active") is not False} for i in items]


@admin_api.get("/catalog/{kind}/{item_id}")
async def admin_get_catalog_item(kind: str, item_id: str, admin=Depends(require_super_admin)):
    """Get single catalog item."""
    if kind not in _CATALOG_KINDS:
        raise HTTPException(404, "Unknown catalog kind")
    coll = _CATALOG_KINDS[kind][0]
    _d = await db.collection(coll).document(item_id).get(); item = _d.to_dict() if _d.exists else None
    if not item:
        raise HTTPException(404, "Catalog entry not found")
    return {**item, "active": item.get("active") is not False}


@admin_api.post("/catalog/{kind}")
async def admin_create_catalog_item(kind: str, req: CatalogItemReq,
                                     admin=Depends(require_super_admin)):
    """Create a catalog entry (super admin only). Immediately usable by lawyers."""
    if kind not in _CATALOG_KINDS:
        raise HTTPException(404, "Unknown catalog kind")
    coll = _CATALOG_KINDS[kind][0]
    item_id = _catalog_item_id(req.en)
    doc = _build_catalog_doc(kind, req, admin, item_id)
    doc_id = doc.get('id') or str(uuid.uuid4()); _doc_copy = doc.copy(); _doc_copy['id'] = doc_id; await db.collection(coll).document(doc_id).set(_doc_copy)
    await _refresh_catalog_maps()
    await create_admin_audit_log(
        admin=admin,
        action="catalog_create",
        entity_type="catalog",
        entity_id=f"{kind}:{item_id}",
        new_value=doc,
        metadata={"kind": kind, "en": req.en, "id": item_id},
    )
    doc.pop("_id", None)
    return {"success": True, "item": {**doc, "active": True}}


@admin_api.put("/catalog/{kind}/reorder")
async def admin_reorder_catalog(kind: str, req: CatalogReorderReq, admin=Depends(require_super_admin)):
    """Update display order for catalog items."""
    if kind not in _CATALOG_KINDS:
        raise HTTPException(404, "Unknown catalog kind")
    coll = _CATALOG_KINDS[kind][0]
    ts = now().isoformat()
    if db is not None:
        for idx, item_id in enumerate(req.order):
            await db.collection(coll).document(item_id).set({
                "sort_order": idx,
                "updated_at": ts,
                "updated_by": admin["id"]
            }, merge=True)
    _invalidate_catalog_cache(kind)
    await _refresh_catalog_maps()
    items = await _load_catalog(kind)
    return {"success": True, "items": [{**i, "active": i.get("active") is not False} for i in items]}


@admin_api.post("/catalog/{kind}/bulk-delete")
async def admin_bulk_delete_catalog_items(kind: str, req: CatalogBulkDeleteReq, admin=Depends(require_super_admin)):
    """Bulk permanently delete catalog items with operation-count based Firestore batching."""
    if kind not in _CATALOG_KINDS:
        raise HTTPException(404, f"Unknown catalog kind '{kind}'")

    clean_ids = _sanitize_bulk_ids(req.ids)
    if not clean_ids:
        return {"success": True, "deleted_count": 0, "failed_count": 0, "deleted_ids": [], "failed_ids": []}

    coll = _CATALOG_KINDS[kind][0]
    deleted_ids = []
    failed_ids = []

    ts = now().isoformat()
    batch_mgr = FirestoreBatchManager(db, max_ops=400)

    for item_id in clean_ids:
        ref = ""
        if db is not None:
            if kind == "case-types":
                _d = [x async for x in db.collection('cases').where(filter=firestore.FieldFilter("case_type_id", "==", item_id)).limit(1).stream()]
                if _d: ref = "existing cases"
            elif kind == "laws":
                _d = [x async for x in db.collection('cases').where(filter=firestore.FieldFilter("law_id", "==", item_id)).limit(1).stream()]
                if _d: ref = "existing cases"
            elif kind == "districts":
                _d = [x async for x in db.collection('users').where(filter=firestore.FieldFilter("district", "==", item_id)).limit(1).stream()]
                if _d: ref = "existing users"
                elif [x async for x in db.collection("cases").where(filter=firestore.FieldFilter("district_id", "==", item_id)).limit(1).stream()]: ref = "existing cases"
                elif [x async for x in db.collection("courts").where(filter=firestore.FieldFilter("district_id", "==", item_id)).limit(1).stream()]: ref = "existing courts"
                elif [x async for x in db.collection("talukas").where(filter=firestore.FieldFilter("district_id", "==", item_id)).limit(1).stream()]: ref = "existing talukas"
                elif [x async for x in db.collection("police_stations").where(filter=firestore.FieldFilter("district_id", "==", item_id)).limit(1).stream()]: ref = "existing police stations"
            elif kind == "talukas":
                _d = [x async for x in db.collection('users').where(filter=firestore.FieldFilter("taluka", "==", item_id)).limit(1).stream()]
                if _d: ref = "existing users"
                elif [x async for x in db.collection("cases").where(filter=firestore.FieldFilter("taluka_id", "==", item_id)).limit(1).stream()]: ref = "existing cases"
                elif [x async for x in db.collection("police_stations").where(filter=firestore.FieldFilter("taluka_id", "==", item_id)).limit(1).stream()]: ref = "existing police stations"
                elif [x async for x in db.collection("courts").where(filter=firestore.FieldFilter("taluka_id", "==", item_id)).limit(1).stream()]: ref = "existing courts"
            elif kind == "courts":
                _d = [x async for x in db.collection('cases').where(filter=firestore.FieldFilter("court_id", "==", item_id)).limit(1).stream()]
                if _d: ref = "existing cases"
            elif kind == "police-stations":
                _d = [x async for x in db.collection('cases').where(filter=firestore.FieldFilter("police_station_id", "==", item_id)).limit(1).stream()]
                if _d: ref = "existing cases"

        if ref:
            failed_ids.append({"id": item_id, "reason": f"Referenced by {ref}"})
            continue

        if db is not None:
            await batch_mgr.add_delete(db.collection(coll).document(item_id))
            tombstone_id = f"{kind}:{item_id}"
            await batch_mgr.add_set(db.collection("deleted_catalog_items").document(tombstone_id), {
                "id": item_id,
                "kind": kind,
                "deleted_at": ts,
                "deleted_by": admin["id"],
            })
        deleted_ids.append(item_id)

    await batch_mgr.commit()
    _invalidate_catalog_cache(kind)
    await _refresh_catalog_maps()

    await create_admin_audit_log(
        admin=admin,
        action="catalog_bulk_delete",
        entity_type=f"catalog/{kind}",
        entity_id="bulk",
        metadata={"deleted_count": len(deleted_ids), "failed_count": len(failed_ids), "deleted_ids": deleted_ids},
    )

    return {
        "success": True,
        "deleted_count": len(deleted_ids),
        "failed_count": len(failed_ids),
        "deleted_ids": deleted_ids,
        "failed_ids": failed_ids,
    }


@admin_api.put("/catalog/{kind}/{item_id}")
async def admin_update_catalog_item(kind: str, item_id: str, req: CatalogItemReq,
                                    admin=Depends(require_super_admin)):
    """Update labels/attributes of a catalog entry (super admin only)."""
    if kind not in _CATALOG_KINDS:
        raise HTTPException(404, "Unknown catalog kind")
    coll = _CATALOG_KINDS[kind][0]
    _d = await db.collection(coll).document(item_id).get(); existing = _d.to_dict() if _d.exists else None
    if not existing:
        raise HTTPException(404, "Catalog entry not found")
    updates = {
        "en": req.en.strip(),
        "gu": req.gu.strip() or req.en.strip(),
        "updated_by": admin["id"],
        "updated_at": now().isoformat(),
    }
    if kind == "case-types":
        updates["cat"] = req.cat or "Other"
    elif kind in ("courts", "police-stations", "talukas"):
        updates["district_id"] = req.district_id or "generic"
    elif kind == "laws" and req.sections is not None:
        updates["sections"] = [s.model_dump() for s in req.sections]
    await db.collection(coll).document(item_id).set(updates, merge=True)
    await _refresh_catalog_maps()
    _d = await db.collection(coll).document(item_id).get(); updated = _d.to_dict() if _d.exists else None
    await create_admin_audit_log(
        admin=admin,
        action="catalog_update",
        entity_type="catalog",
        entity_id=f"{kind}:{item_id}",
        old_value=existing,
        new_value=updated,
        metadata={"kind": kind, "en": req.en},
    )
    return {"success": True, "item": {**updated, "active": updated.get("active") is not False}}


@admin_api.post("/catalog/{kind}/{item_id}/status")
async def admin_set_catalog_status(kind: str, item_id: str, req: CatalogStatusReq,
                                   admin=Depends(require_super_admin)):
    """Activate/deactivate a catalog entry (super admin only)."""
    if kind not in _CATALOG_KINDS:
        raise HTTPException(404, "Unknown catalog kind")
    coll = _CATALOG_KINDS[kind][0]
    _d = await db.collection(coll).document(item_id).get(); existing = _d.to_dict() if _d.exists else None
    if not existing:
        raise HTTPException(404, "Catalog entry not found")
    await db.collection(coll).document(item_id).set({"active": req.active, "updated_by": admin["id"], "updated_at": now().isoformat()}, merge=True)
    await _refresh_catalog_maps()
    await create_admin_audit_log(
        admin=admin,
        action="catalog_status_update",
        entity_type="catalog",
        entity_id=f"{kind}:{item_id}",
        old_value={"active": existing.get("active")},
        new_value={"active": req.active},
        metadata={"kind": kind, "active": req.active, "en": existing.get("en")},
    )
    _d = await db.collection(coll).document(item_id).get(); updated = _d.to_dict() if _d.exists else None
    return {"success": True, "item": {**updated, "active": updated.get("active") is not False}}


@admin_api.delete("/catalog/{kind}/{item_id}")
async def admin_delete_catalog_item(kind: str, item_id: str, hard: bool = False, admin=Depends(require_super_admin)):
    """Safe/soft deletion of a catalog item. If hard=True, permanently removes record if not referenced."""
    if kind not in _CATALOG_KINDS:
        raise HTTPException(404, "Unknown catalog kind")
    coll = _CATALOG_KINDS[kind][0]
    _d = await db.collection(coll).document(item_id).get(); existing = _d.to_dict() if _d.exists else None
    if not existing:
        raise HTTPException(404, "Catalog entry not found")
    
    if hard:
        # Check referential safety
        ref = ""
        if kind == "case-types":
            _d = [x async for x in db.collection('cases').where(filter=firestore.FieldFilter("case_type_id", "==", item_id)).limit(1).stream()]
            if _d: ref = "existing cases"
        elif kind == "laws":
            _d = [x async for x in db.collection('cases').where(filter=firestore.FieldFilter("law_id", "==", item_id)).limit(1).stream()]
            if _d: ref = "existing cases"
        elif kind == "districts":
            _d = [x async for x in db.collection('users').where(filter=firestore.FieldFilter("district", "==", item_id)).limit(1).stream()]
            if _d: ref = "existing users"
            elif [x async for x in db.collection("cases").where(filter=firestore.FieldFilter("district_id", "==", item_id)).limit(1).stream()]: ref = "existing cases"
            elif [x async for x in db.collection("courts").where(filter=firestore.FieldFilter("district_id", "==", item_id)).limit(1).stream()]: ref = "existing courts"
            elif [x async for x in db.collection("talukas").where(filter=firestore.FieldFilter("district_id", "==", item_id)).limit(1).stream()]: ref = "existing talukas"
            elif [x async for x in db.collection("police_stations").where(filter=firestore.FieldFilter("district_id", "==", item_id)).limit(1).stream()]: ref = "existing police stations"
        elif kind == "talukas":
            _d = [x async for x in db.collection('users').where(filter=firestore.FieldFilter("taluka", "==", item_id)).limit(1).stream()]
            if _d: ref = "existing users"
            elif [x async for x in db.collection("cases").where(filter=firestore.FieldFilter("taluka_id", "==", item_id)).limit(1).stream()]: ref = "existing cases"
            elif [x async for x in db.collection("police_stations").where(filter=firestore.FieldFilter("taluka_id", "==", item_id)).limit(1).stream()]: ref = "existing police stations"
            elif [x async for x in db.collection("courts").where(filter=firestore.FieldFilter("taluka_id", "==", item_id)).limit(1).stream()]: ref = "existing courts"
        elif kind == "courts":
            _d = [x async for x in db.collection('cases').where(filter=firestore.FieldFilter("court_id", "==", item_id)).limit(1).stream()]
            if _d: ref = "existing cases"
        elif kind == "police-stations":
            _d = [x async for x in db.collection('cases').where(filter=firestore.FieldFilter("police_station_id", "==", item_id)).limit(1).stream()]
            if _d: ref = "existing cases"
            
        if ref:
            raise HTTPException(409, f"Cannot permanently delete '{item_id}' because it is currently referenced by {ref}. Please mark it as Inactive instead.")
            
        await db.collection(coll).document(item_id).delete()
        if db is not None:
            tombstone_id = f"{kind}:{item_id}"
            await db.collection("deleted_catalog_items").document(tombstone_id).set({
                "id": item_id,
                "kind": kind,
                "deleted_at": now().isoformat(),
                "deleted_by": admin["id"],
            })
    else:
        await db.collection(coll).document(item_id).set({"active": False, "updated_by": admin["id"], "updated_at": now().isoformat()}, merge=True)
    _invalidate_catalog_cache(kind)
    await _refresh_catalog_maps()
    await create_admin_audit_log(
        admin=admin,
        action="catalog_deleted" if hard else "catalog_deactivated",
        entity_type=f"catalog/{kind}",
        entity_id=item_id,
        old_value=existing,
        new_value=None if hard else {"active": False},
        metadata={"hard": hard},
    )
    return {"success": True, "message": f"Catalog item '{item_id}' {'permanently deleted' if hard else 'deactivated'} successfully"}


def _validate_setting_value(key: str, value) -> None:
    """Validate a setting value against its schema. Raises HTTPException(422) on invalid."""
    expected = _setting_type(key)
    if expected is int:
        if not isinstance(value, int) or isinstance(value, bool):
            raise HTTPException(422, f"Setting '{key}' requires an integer value")
        ranges = {
            "signup_credits": (0, 1000),
            "otp_ttl_seconds": (60, 86400),
            "otp_resend_cooldown_seconds": (10, 3600),
            "otp_max_attempts": (1, 10),
        }
        lo, hi = ranges.get(key, (0, 10 ** 9))
        if not (lo <= value <= hi):
            raise HTTPException(422, f"Setting '{key}' must be between {lo} and {hi}")
    elif expected is list:
        if not isinstance(value, list):
            raise HTTPException(422, f"Setting '{key}' requires a list value")
    else:
        if not isinstance(value, str):
            raise HTTPException(422, f"Setting '{key}' requires a string value")
        if key == "default_page_size" and value.upper() not in ("A4", "LEGAL"):
            raise HTTPException(422, "default_page_size must be 'A4' or 'Legal'")


@admin_api.get("/settings")
async def admin_list_settings(admin=Depends(get_admin)):
    """List all operational settings with current values, defaults and types."""
    items = []
    for key in _SETTING_DEFAULTS:
        t = _setting_type(key)
        type_str = "int" if t is int else ("list" if t is list else "str")
        items.append({
            "key": key,
            "value": (await _resolve_signup_credits()) if key == "signup_credits" else (await _get_setting(key)),
            "default": _SETTING_DEFAULTS[key],
            "description": _SETTING_DESCRIPTIONS[key],
            "type": type_str,
        })
    return items


async def _resolve_signup_credits() -> int:
    """Resolve new-user signup bonus credits.
    Returns SIGNUP_BONUS_CREDITS (50) by default and automatically upgrades legacy
    pre-v2 '5' default setting docs unless explicitly overridden by a Super Admin."""
    if db is not None:
        try:
            snap = await db.collection("settings").document("signup_credits").get()
            doc = snap.to_dict() if snap.exists else None
            if doc is not None and "value" in doc:
                val = doc.get("value")
                if isinstance(val, int) and not isinstance(val, bool):
                    if doc.get("signup_bonus_v2") or val != 5:
                        return max(0, val)
                    return SIGNUP_BONUS_CREDITS
        except Exception:
            pass
    val = await _get_setting("signup_credits")
    if isinstance(val, int) and not isinstance(val, bool):
        return max(0, val)
    return SIGNUP_BONUS_CREDITS


@admin_api.put("/settings/{key}")
async def admin_update_setting(key: str, req: SettingsUpdateReq,
                               admin=Depends(require_super_admin)):
    """Update an operational setting (super admin only). Applied immediately."""
    if key not in _SETTING_DEFAULTS:
        raise HTTPException(404, "Unknown setting")
    value = req.value
    if key == "default_page_size":
        value = str(value).upper()
    _validate_setting_value(key, value)
    payload = {"value": value, "updated_by": admin["id"], "updated_at": now().isoformat()}
    if key == "signup_credits":
        payload["signup_bonus_v2"] = True
    await db.collection('settings').document(key).set(payload)
    invalidate_settings_cache(key)
    if key == "template_display_order":
        invalidate_published_templates_cache()
    await audit_log(admin=admin, action="settings_update", target=key, metadata={"value": value})
    t = _setting_type(key)
    type_str = "int" if t is int else ("list" if t is list else "str")
    return {"success": True, "key": key, "value": value,
            "default": _SETTING_DEFAULTS[key], "description": _SETTING_DESCRIPTIONS[key],
            "type": type_str}


@admin_api.get("/template-order")
async def admin_get_template_order(admin=Depends(get_admin)):
    """Get the authoritative template display order."""
    order = await _get_setting("template_display_order")
    if isinstance(order, str):
        try:
            order = json.loads(order)
        except Exception:
            order = None
    if order is None or not isinstance(order, list):
        order = _SETTING_DEFAULTS["template_display_order"]
    deleted_ids = await _get_deleted_template_ids()
    order = [x for x in order if x not in deleted_ids and f"{x}_gu" not in deleted_ids and f"{x}_en" not in deleted_ids]
    for active_id in _SETTING_DEFAULTS["template_display_order"]:
        if active_id not in deleted_ids and active_id not in order and f"{active_id}_gu" not in order and f"{active_id}_en" not in order:
            order.append(active_id)
    return {"template_order": order}


async def _update_template_sort_order(tid: str, idx: int, ts: str, admin_id: str, deleted_ids: set[str]):
    if not tid or tid in deleted_ids or resolve_canonical_template_id(tid) in deleted_ids:
        return
    if db is None:
        return
    doc_ref = db.collection("templates").document(tid)
    doc_snap = await doc_ref.get()
    if doc_snap.exists:
        await doc_ref.update({
            "sort_order": idx,
            "updated_at": ts,
            "updated_by": admin_id,
        })


@admin_api.put("/template-order")
async def admin_update_template_order(req: TemplateOrderReq, admin=Depends(get_admin)):
    """Update the authoritative template display order in settings and persist sort_order on templates."""
    if not isinstance(req.template_order, list):
        raise HTTPException(422, "template_order must be a list of string IDs")
    ts = now().isoformat()
    deleted_ids = await _get_deleted_template_ids()
    clean_order = [
        tid for tid in req.template_order
        if tid and tid not in deleted_ids and resolve_canonical_template_id(tid) not in deleted_ids
    ]
    if db is not None:
        await db.collection('settings').document("template_display_order").set({
            "value": clean_order,
            "updated_by": admin["id"],
            "updated_at": ts,
        })
        for idx, tid in enumerate(clean_order):
            await _update_template_sort_order(tid, idx, ts, admin["id"], deleted_ids)
            if not tid.endswith("_gu") and not tid.endswith("_en"):
                await _update_template_sort_order(f"{tid}_gu", idx, ts, admin["id"], deleted_ids)
                await _update_template_sort_order(f"{tid}_en", idx, ts, admin["id"], deleted_ids)
            else:
                base_tid = tid[:-3]
                other_suffix = "_en" if tid.endswith("_gu") else "_gu"
                await _update_template_sort_order(base_tid, idx, ts, admin["id"], deleted_ids)
                await _update_template_sort_order(f"{base_tid}{other_suffix}", idx, ts, admin["id"], deleted_ids)
    invalidate_settings_cache("template_display_order")
    invalidate_published_templates_cache()
    await audit_log(admin=admin, action="template_order_update", target="template_display_order", metadata={"count": len(clean_order)})
    return {"success": True, "template_order": clean_order}


@admin_api.put("/templates/reorder")
async def admin_reorder_templates(req: TemplateReorderReq, admin=Depends(require_super_admin)):
    """Reorder templates endpoint (supporting drag/drop from admin UI)."""
    raw_order = req.order if req.order is not None else (req.template_order or [])
    if not isinstance(raw_order, list):
        raise HTTPException(422, "order must be a list of string IDs")
    ts = now().isoformat()
    deleted_ids = await _get_deleted_template_ids()
    clean_order = [
        tid for tid in raw_order
        if tid and tid not in deleted_ids and resolve_canonical_template_id(tid) not in deleted_ids
    ]
    if db is not None:
        await db.collection('settings').document("template_display_order").set({
            "value": clean_order,
            "updated_by": admin["id"],
            "updated_at": ts,
        })
        for idx, tid in enumerate(clean_order):
            await _update_template_sort_order(tid, idx, ts, admin["id"], deleted_ids)
            if not tid.endswith("_gu") and not tid.endswith("_en"):
                await _update_template_sort_order(f"{tid}_gu", idx, ts, admin["id"], deleted_ids)
                await _update_template_sort_order(f"{tid}_en", idx, ts, admin["id"], deleted_ids)
            else:
                base_tid = tid[:-3]
                other_suffix = "_en" if tid.endswith("_gu") else "_gu"
                await _update_template_sort_order(base_tid, idx, ts, admin["id"], deleted_ids)
                await _update_template_sort_order(f"{base_tid}{other_suffix}", idx, ts, admin["id"], deleted_ids)
    invalidate_settings_cache("template_display_order")
    invalidate_published_templates_cache()
    await create_admin_audit_log(
        admin=admin,
        action="templates_reorder",
        entity_type="template",
        entity_id="catalog_order",
        metadata={"count": len(clean_order)},
    )
    return {"success": True, "template_order": clean_order}



def _validate_placeholders(content_en: str, content_gu: str, template_fields: list) -> dict:
    """Validate that all placeholders in content match known fields.
    Returns {valid: bool, unknown: [...], unused: [...], duplicate_keys: [...]}. """
    declared_keys = {f["key"] for f in template_fields if "key" in f} | _AUTO_FILL_FIELDS
    found_en = set(re.findall(r"\{\{(\w+)\}\}", content_en or ""))
    found_gu = set(re.findall(r"\{\{(\w+)\}\}", content_gu or ""))
    all_found = found_en | found_gu
    unknown = all_found - declared_keys
    
    # Check duplicate field keys
    field_keys = [f["key"] for f in template_fields if "key" in f]
    seen = set()
    duplicate_keys = set()
    for k in field_keys:
        if k in seen:
            duplicate_keys.add(k)
        seen.add(k)
        
    unused = set(field_keys) - all_found
    is_valid = len(unknown) == 0 and len(duplicate_keys) == 0
    return {
        "valid": is_valid,
        "unknown": sorted(unknown),
        "unused": sorted(unused),
        "duplicate_keys": sorted(duplicate_keys),
    }


@admin_api.get("/case-forms")
async def admin_get_all_case_forms(admin=Depends(get_admin)):
    """Admin endpoint to list all configured case forms."""
    return await get_all_case_forms()


@admin_api.get("/case-forms/{case_type_id}")
async def admin_get_case_form_config(case_type_id: str, admin=Depends(get_admin)):
    """Admin endpoint to get case form configuration."""
    return await get_case_form_config(case_type_id)


@admin_api.post("/case-forms/{case_type_id}")
async def admin_save_case_form(case_type_id: str, req: CaseFormConfigReq, admin=Depends(get_admin)):
    """Admin endpoint to create/update dynamic case form schema for a case type."""
    doc = {
        "case_type_id": case_type_id,
        "name_en": req.name_en,
        "name_gu": req.name_gu,
        "category": req.category,
        "fields": [f.model_dump() for f in req.fields],
        "updated_at": now().isoformat(),
        "updated_by": admin["id"],
    }
    await db.collection('case_forms').document(case_type_id).set(doc, merge=True)
    await audit_log(admin=admin, action="case_form_save", target=case_type_id,
                    metadata={"name_en": req.name_en, "name_gu": req.name_gu, "field_count": len(req.fields)})
    _d = [x async for x in db.collection("case_forms").where(filter=firestore.FieldFilter("case_type_id", "==", case_type_id)).limit(1).stream()]; res = _d[0].to_dict() if _d else None
    return res




@admin_api.get("/templates")
async def admin_list_templates(
    page: Optional[int] = None,
    page_size: Optional[int] = None,
    limit: Optional[int] = None,
    offset: Optional[int] = None,
    status: Optional[str] = None,
    category: Optional[str] = None,
    q: Optional[str] = None,
    search: Optional[str] = None,
    sort_by: str = "sort_order",
    sort_order: str = "asc",
    format: Optional[str] = None,
    admin=Depends(get_admin),
):
    """List all templates from db.templates (single source of truth) with revision counts and pagination."""
    if _is_templates_disabled():
        return {"templates": [], "items": [], "total": 0, "page": page or 1, "page_size": page_size or 50, "total_pages": 1}
        
    await _ensure_seed_complete()
    deleted_ids = await _get_deleted_template_ids()
    all_seeds = _get_all_seed_templates()
    seed_map = {t["id"]: t for t in all_seeds if t.get("id") and t["id"] not in deleted_ids}
    for s in all_seeds:
        sid = s.get("id", "")
        base_id = sid.replace("_gu", "").replace("_en", "")
        if base_id and base_id not in seed_map and base_id not in deleted_ids:
            seed_map[base_id] = {**s, "id": base_id}
    seed_ids = set(seed_map.keys())

    all_db = []
    seen_ids = set()
    if db is not None:
        async for d in db.collection('templates').stream():
            doc_data = d.to_dict() or {}
            tid = doc_data.get("id") or d.id
            if not tid or tid in deleted_ids:
                if tid and tid in deleted_ids:
                    try:
                        asyncio.create_task(db.collection('templates').document(d.id).delete())
                    except Exception:
                        pass
                continue
            doc_data["id"] = tid
            # Exclude legacy variant records from normal catalog view
            if tid.endswith(("_gu", "_en")) and resolve_canonical_template_id(tid) != tid:
                continue
            # If doc is a seed template or stub, merge seed definition while preserving existing values
            seed_match = seed_map.get(tid) or seed_map.get(resolve_canonical_template_id(tid))
            if seed_match:
                base = dict(seed_match)
                base.update({k: v for k, v in doc_data.items() if v is not None})
                doc_data = base
            if not doc_data.get("name_en"):
                doc_data["name_en"] = tid.replace("_", " ").title()
            if not doc_data.get("name_gu"):
                doc_data["name_gu"] = doc_data["name_en"]
            if not doc_data.get("status"):
                doc_data["status"] = "published"
            seen_ids.add(tid)
            all_db.append(doc_data)

    # Include any canonical seed templates not yet materialized in Firestore
    for tid, s_tpl in seed_map.items():
        if tid not in seen_ids and tid in CANONICAL_TEMPLATE_IDS and tid not in deleted_ids:
            all_db.append(dict(s_tpl, status=s_tpl.get("status") or "published", source="seed"))

    all_db = [t for t in all_db if not (t.get("id", "").endswith(("_gu", "_en")) and resolve_canonical_template_id(t.get("id", "")) != t.get("id", ""))]

    # Set status and source for unedited seed templates
    for t in all_db:
        tid = t.get("id", "")
        if t.get("source") not in ("admin_edited", "admin_created") and tid in seed_ids and t.get("status") not in ("draft", "archived"):
            t["status"] = t.get("status") or "seed"
            t["source"] = t.get("source") or "seed"

    search_term = (search or q or "").strip().lower()
    if status and status != "all":
        all_db = [t for t in all_db if t.get("status") == status]
    if category and category != "all":
        all_db = [t for t in all_db if str(t.get("category", "")).lower() == category.lower()]
    if search_term:
        all_db = [
            t for t in all_db
            if search_term in str(t.get("name_en", "")).lower()
            or search_term in str(t.get("name_gu", "")).lower()
            or search_term in str(t.get("id", "")).lower()
        ]

    # Deterministic safe sort
    sort_direction = -1 if sort_order.lower() in ("desc", "-1") else 1
    
    order_list = await _get_setting("template_display_order") if sort_by == "sort_order" else None
    if isinstance(order_list, str):
        try:
            order_list = json.loads(order_list)
        except Exception:
            order_list = None
    if order_list is None and sort_by == "sort_order":
        order_list = _SETTING_DEFAULTS.get("template_display_order")
    order_map = {tid: idx for idx, tid in enumerate(order_list)} if isinstance(order_list, list) else {}

    def _safe_sort_key(t):
        if sort_by == "sort_order":
            so = t.get("sort_order")
            if isinstance(so, (int, float)):
                return (so, str(t.get("name_en") or ""))
            tid = str(t.get("id") or "")
            base_id = tid.replace("_gu", "").replace("_en", "")
            fallback_order = order_map.get(tid, order_map.get(base_id, 999999))
            return (fallback_order, str(t.get("name_en") or ""))
        val = t.get(sort_by)
        if val is None:
            return ""
        if isinstance(val, (int, float)):
            return val
        return str(val)

    all_db.sort(key=_safe_sort_key, reverse=(sort_direction == -1))

    total = len(all_db)
    is_paginated = (
        format == "paginated"
        or page is not None
        or page_size is not None
        or limit is not None
        or offset is not None
    ) and (format != "list")

    eff_limit = limit if limit is not None else (page_size if page_size is not None else 50)
    eff_limit = min(max(eff_limit, 1), 200)
    eff_offset = offset if offset is not None else ((max(page, 1) - 1) * eff_limit if page is not None else 0)
    eff_page = page if page is not None else (eff_offset // eff_limit + 1)
    total_pages = math.ceil(total / eff_limit) if total > 0 else 1

    if is_paginated:
        db_templates = all_db[eff_offset:eff_offset + eff_limit]
    else:
        db_templates = all_db

    # Fast O(1) enrichment (no serial N+1 queries)
    enriched = []
    for t in db_templates:
        tid = t.get("id", "")
        enriched.append({
            **t,
            "revision_count": t.get("revision_count") or t.get("version", 1),
            "is_seed_template": (t.get("source") == "seed" or tid in seed_ids),
        })

    if not is_paginated:
        return enriched

    return {
        "templates": enriched,
        "items": enriched,
        "total": total,
        "page": eff_page,
        "page_size": eff_limit,
        "limit": eff_limit,
        "offset": eff_offset,
        "total_pages": total_pages,
    }


@admin_api.post("/templates/bulk-delete")
async def admin_bulk_delete_templates(req: TemplateBulkDeleteReq, admin=Depends(require_super_admin)):
    """Bulk permanently delete templates with operation-count based Firestore batching.
    Safely deletes template document and language variant documents, records tombstones,
    and prunes template_display_order."""
    clean_ids = _sanitize_bulk_ids(req.ids)
    if not clean_ids:
        return {"success": True, "deleted_count": 0, "failed_count": 0, "deleted_ids": [], "failed_ids": []}

    deleted_ids = []
    failed_ids = []
    ts = now().isoformat()
    admin_id = admin.get("id", "super_admin") if isinstance(admin, dict) else str(admin)
    batch_mgr = FirestoreBatchManager(db, max_ops=400)

    for template_id in clean_ids:
        base_id = template_id[:-3] if template_id.endswith(("_gu", "_en")) else template_id
        target_ids = {template_id, base_id, f"{base_id}_gu", f"{base_id}_en"}
        if db is not None:
            for tid in target_ids:
                await batch_mgr.add_delete(db.collection("templates").document(tid))
                await batch_mgr.add_set(db.collection("deleted_catalog_items").document(f"template:{tid}"), {
                    "id": tid,
                    "kind": "template",
                    "deleted_at": ts,
                    "deleted_by": admin_id,
                })
                await batch_mgr.add_set(db.collection("deleted_templates").document(tid), {
                    "id": tid,
                    "deleted_at": ts,
                    "deleted_by": admin_id,
                })
                # Permanently delete associated revisions and versions
                try:
                    rev_docs = [d async for d in db.collection("template_revisions").where(filter=firestore.FieldFilter("template_id", "==", tid)).stream()]
                    for d in rev_docs:
                        d_dict = d.to_dict() if hasattr(d, "to_dict") else {}
                        if d_dict.get("template_id") == tid or d.id.startswith(f"{tid}_"):
                            await batch_mgr.add_delete(db.collection("template_revisions").document(d.id))
                except Exception as e:
                    logger.warning(f"Failed queueing revision deletion for {tid}: {e}")
                try:
                    ver_docs = [d async for d in db.collection("template_versions").where(filter=firestore.FieldFilter("template_id", "==", tid)).stream()]
                    for d in ver_docs:
                        d_dict = d.to_dict() if hasattr(d, "to_dict") else {}
                        if d_dict.get("template_id") == tid or d.id.startswith(f"{tid}_"):
                            await batch_mgr.add_delete(db.collection("template_versions").document(d.id))
                except Exception as e:
                    logger.warning(f"Failed queueing version deletion for {tid}: {e}")
        deleted_ids.append(template_id)

    # Prune from template_display_order
    if db is not None and deleted_ids:
        curr_order = await _get_setting("template_display_order")
        if isinstance(curr_order, list):
            del_set = set(deleted_ids)
            for d in list(del_set):
                del_set.add(d.replace("_gu", "").replace("_en", ""))
                del_set.add(f"{d}_gu")
                del_set.add(f"{d}_en")
            filtered_order = [x for x in curr_order if x not in del_set]
            if len(filtered_order) != len(curr_order):
                await batch_mgr.add_set(db.collection("settings").document("template_display_order"), {
                    "value": filtered_order,
                    "updated_at": ts,
                    "updated_by": admin_id,
                }, merge=True)

    await batch_mgr.commit()
    invalidate_settings_cache("template_display_order")
    invalidate_published_templates_cache()
    _invalidate_catalog_cache()

    await create_admin_audit_log(
        admin=admin,
        action="templates_bulk_delete",
        entity_type="template",
        entity_id="bulk",
        metadata={"deleted_count": len(deleted_ids), "failed_count": len(failed_ids), "deleted_ids": deleted_ids},
    )

    return {
        "success": True,
        "deleted_count": len(deleted_ids),
        "failed_count": len(failed_ids),
        "deleted_ids": deleted_ids,
        "failed_ids": failed_ids,
    }


@admin_api.get("/templates/{template_id}")
async def admin_get_template(template_id: str, admin=Depends(require_super_admin)):
    """Get full template details from db.templates for admin editing, including revision count."""
    if _is_templates_disabled():
        raise HTTPException(404, "Template not found")
    deleted_ids = await _get_deleted_template_ids()
    base_cand = template_id[:-3] if template_id.endswith(("_gu", "_en")) else template_id
    if template_id in deleted_ids or base_cand in deleted_ids or f"{base_cand}_gu" in deleted_ids or f"{base_cand}_en" in deleted_ids:
        raise HTTPException(404, "Template not found (deleted)")

    t = None
    if db is not None:
        _s = await db.collection('templates').document(template_id).get()
        t = _s.to_dict() if _s.exists else None

    seed = next((s for s in _get_all_seed_templates() if s.get("id") == template_id), None)
    if not seed:
        base_cand = template_id.replace("_gu", "").replace("_en", "")
        seed = next((s for s in _get_all_seed_templates() if s.get("id") == base_cand or s.get("id") == f"{base_cand}_gu"), None)
    if not t:
        if seed:
            t = dict(seed)
        else:
            raise HTTPException(404, "Template not found")
    elif seed:
        # If Firestore doc is missing fields (e.g. stub), merge seed definition
        merged = dict(seed)
        merged.update({k: v for k, v in t.items() if v is not None})
        t = merged

    t["id"] = template_id
    if not t.get("name_en"):
        t["name_en"] = template_id.replace("_", " ").title()
    if not t.get("name_gu"):
        t["name_gu"] = t["name_en"]
    if not t.get("status"):
        t["status"] = "published"
    rev_count = t.get("revision_count") or t.get("version", 1)
    return {
        **t,
        "revision_count": rev_count,
        "current_version": t.get("version", 1),
    }


@admin_api.get("/templates/{template_id}/revisions")
async def admin_template_revisions_list(template_id: str, admin=Depends(require_super_admin)):
    """List immutable revision history from db.template_revisions."""
    if _is_templates_disabled():
        return {"revisions": [], "items": [], "total": 0}
    await _ensure_seed_complete()
    revisions = [d.to_dict() async for d in db.collection('template_revisions').where(filter=firestore.FieldFilter('template_id', '==', template_id)).stream()]
    if not revisions:
        revisions = [d.to_dict() async for d in db.collection('template_versions').where(filter=firestore.FieldFilter('template_id', '==', template_id)).stream()]
    revisions.sort(key=lambda x: x.get("version", 0), reverse=True)
    return {"revisions": revisions, "items": revisions, "total": len(revisions)}


@admin_api.post("/templates")
async def admin_create_template(req: AdminTemplateCreate, admin=Depends(require_super_admin)):
    """Create a new template as draft."""
    _validate_template_settings(req.settings)
    template_id = req.id or re.sub(r"[^a-z0-9_]", "_", req.name_en.lower().strip().replace(" ", "_"))[:50]
    existing = (lambda _s: _s.to_dict() if _s.exists else None)(await db.collection('templates').document(template_id).get())
    if existing:
        raise HTTPException(409, f"Template with id '{template_id}' already exists")
    ts = now().isoformat()
    template_doc = {
        "id": template_id,
        "slug": template_id,
        "name_en": req.name_en,
        "name_gu": req.name_gu,
        "category": req.category,
        "sub_category": req.sub_category,
        "description": req.description,
        "tags": req.tags,
        "aliases": req.aliases,
        "case_types": req.case_types,
        "courts": req.courts,
        "jurisdiction": req.jurisdiction,
        "fields": [f.model_dump() for f in req.fields],
        "saved_case_fields": req.saved_case_fields,
        "direct_template_fields": req.direct_template_fields,
        "placeholders": req.placeholders,
        "content_en": normalize_legal_text(req.content_en),
        "content_gu": normalize_legal_text(req.content_gu),
        "format_version": NYAYSETU_LEGAL_FORMAT_V1,
        "settings": get_doc_settings(req.settings),
        "editor_content_en": req.editor_content_en,
        "editor_content_gu": req.editor_content_gu,
        "status": "draft",
        "version": 1,
        "locked": False,
        "source": "admin_created",
        "created_by": admin["id"],
        "updated_by": admin["id"],
        "created_at": ts,
        "updated_at": ts,
        "published_at": None,
    }
    doc_id = template_doc.get('id') or str(uuid.uuid4()); _doc_copy = template_doc.copy(); _doc_copy['id'] = doc_id; await db.collection('templates').document(doc_id).set(_doc_copy)
    await create_admin_audit_log(
        admin=admin,
        action="template_create",
        entity_type="template",
        entity_id=template_id,
        new_value=template_doc,
        metadata={"name_en": req.name_en, "category": req.category},
    )
    template_doc.pop("_id", None)
    invalidate_published_templates_cache()
    return template_doc


@admin_api.post("/templates/import-word/analyze")
async def admin_import_word_analyze(req: WordImportAnalyzeReq, admin=Depends(require_super_admin)):
    """Analyze an uploaded .docx and propose a template definition (fields, draft, settings)."""
    try:
        from docx_import import analyze_docx, decode_upload, DocxImportError
        from odt_import import analyze_odt, OdtImportError
        data = decode_upload(req.file_name, req.content_base64)
        if req.file_name.lower().endswith(".odt"):
            analysis = analyze_odt(data, req.file_name)
        else:
            analysis = analyze_docx(data, req.file_name)
    except Exception as e:
        raise HTTPException(400, str(e))
    await create_admin_audit_log(
        admin=admin,
        action="template_import_analyze",
        entity_type="template",
        entity_id=req.file_name,
        metadata={"page_size": analysis["page_size"], "fields": len(analysis["fields"]),
                  "unmapped": len(analysis["unmapped"])},
    )
    return analysis


@admin_api.post("/templates/import-word")
async def admin_import_word_create(req: WordImportCreateReq, admin=Depends(require_super_admin)):
    """Create a draft template from an admin-reviewed Word import."""
    _validate_template_settings(req.settings)
    template_id = req.id or re.sub(r"[^a-z0-9_]", "_", req.name_en.lower().strip().replace(" ", "_"))[:50]
    existing = (lambda _s: _s.to_dict() if _s.exists else None)(await db.collection('templates').document(template_id).get())
    if existing:
        raise HTTPException(409, f"Template with id '{template_id}' already exists. Rename it or delete the existing draft first.")

    validation = _validate_placeholders(req.content_en, req.content_gu, [f.model_dump() for f in req.fields])
    if not validation["valid"]:
        errors = []
        if validation.get("unknown"):
            errors.append(f"unknown placeholders: {', '.join(validation['unknown'])}")
        if validation.get("duplicate_keys"):
            errors.append(f"duplicate field keys: {', '.join(validation['duplicate_keys'])}")
        raise HTTPException(
            400,
            "Cannot create template: " + "; ".join(errors)
            + ". Add matching fields for each placeholder before saving the draft."
        )

    ts = now().isoformat()
    template_doc = {
        "id": template_id,
        "slug": template_id,
        "name_en": req.name_en,
        "name_gu": req.name_gu,
        "category": req.category,
        "sub_category": req.sub_category,
        "description": req.description,
        "tags": req.tags,
        "aliases": req.aliases,
        "case_types": req.case_types,
        "courts": req.courts,
        "jurisdiction": req.jurisdiction,
        "fields": [f.model_dump() for f in req.fields],
        "content_en": req.content_en or "",
        "content_gu": req.content_gu or "",
        "settings": req.settings or {
            "margin_top_cm": 2.0,
            "margin_bottom_cm": 2.0,
            "margin_left_cm": 2.5,
            "margin_right_cm": 2.5,
            "gujarati_font": "LohitGujarati",
            "english_font": "Times-Roman",
            "body_size": 13,
            "heading_size": 14,
            "line_spacing": 19.5,
            "paragraph_spacing": 6,
            "page_size": "A4",
        },
        "status": "draft",
        "version": 1,
        "locked": False,
        "source": "imported",
        "created_by": admin["id"],
        "updated_by": admin["id"],
        "created_at": ts,
        "updated_at": ts,
        "published_at": None,
    }
    doc_id = template_doc.get('id') or str(uuid.uuid4()); _doc_copy = template_doc.copy(); _doc_copy['id'] = doc_id; await db.collection('templates').document(doc_id).set(_doc_copy)
    await create_admin_audit_log(
        admin=admin,
        action="template_import",
        entity_type="template",
        entity_id=template_id,
        metadata={"name_en": req.name_en, "category": req.category,
                  "fields": len(req.fields), "source": "word_docx"},
    )
    template_doc.pop("_id", None)
    invalidate_published_templates_cache()
    return template_doc


@admin_api.put("/templates/{template_id}")
async def admin_update_template(template_id: str, req: AdminTemplateUpdate, admin=Depends(require_super_admin)):
    """Update a draft template. Published/locked templates cannot be directly modified."""
    await _ensure_seed_complete()
    _validate_template_settings(req.settings)
    t = (lambda _s: _s.to_dict() if _s.exists else None)(await db.collection('templates').document(template_id).get())
    if not t:
        seed = next((s for s in _get_all_seed_templates() if s["id"] == template_id), None)
        if seed:
            t = {**seed, "status": "draft", "source": "admin_edited", "version": 1, "locked": False, "created_at": now().isoformat(), "updated_at": now().isoformat()}
            await db.collection('templates').document(template_id).set(t)
        else:
            raise HTTPException(404, "Template not found")
    
    # Status is the authoritative lock: only PUBLISHED versions are immutable
    if t.get("status") == "published":
        raise HTTPException(403, "Published templates cannot be directly modified. Clone or edit to create a new draft version.")

    updates = {}
    for key in ["name_en", "name_gu", "category", "sub_category", "description", "tags", "aliases", "case_types", "courts", "jurisdiction", "content_en", "content_gu", "settings", "placeholders", "editor_content_en", "editor_content_gu", "saved_case_fields", "direct_template_fields"]:
        val = getattr(req, key, None)
        if val is not None:
            updates[key] = val
    if req.fields is not None:
        updates["fields"] = [f.model_dump() for f in req.fields]
    if updates:
        updates["updated_by"] = admin["id"]
        updates["updated_at"] = now().isoformat()
        updates["source"] = "admin_edited" if t.get("source") != "admin_created" else t["source"]
        updates["locked"] = False
        await db.collection('templates').document(template_id).set(updates, merge=True)
        await create_admin_audit_log(
            admin=admin,
            action="template_update",
            entity_type="template",
            entity_id=template_id,
            old_value=t,
            new_value={**t, **updates},
            metadata={"field_count": len(updates.get("fields", t.get("fields", [])))},
        )
    updated = (lambda _s: _s.to_dict() if _s.exists else None)(await db.collection('templates').document(template_id).get())
    invalidate_published_templates_cache()
    return updated


@admin_api.post("/templates/{template_id}/publish")
async def admin_publish_template(template_id: str, admin=Depends(require_super_admin)):
    """Publish a draft template (makes it visible to lawyers) and creates a linear revision snapshot."""
    await _ensure_seed_complete()
    t = (lambda _s: _s.to_dict() if _s.exists else None)(await db.collection('templates').document(template_id).get())
    if not t:
        raise HTTPException(404, "Template not found")
            
    if t.get("status") == "published" and t.get("locked"):
        raise HTTPException(400, "Template is already published and locked")

    missing = [k for k in ("name_en", "name_gu") if not str(t.get(k) or "").strip()]
    has_content = bool(str(t.get("content_en") or "").strip() or str(t.get("content_gu") or "").strip())
    if not has_content:
        missing.append("content (content_en/content_gu)")
    if missing:
        raise HTTPException(
            400,
            f"Cannot publish: this template record is incomplete (missing: {', '.join(missing)})."
        )
    if not isinstance(t.get("fields"), list):
        raise HTTPException(400, "Cannot publish: the template's field list is missing or invalid.")
        
    validation = _validate_placeholders(
        t.get("content_en", ""), t.get("content_gu", ""), t.get("fields", [])
    )
    if not validation["valid"]:
        errors = []
        if validation.get("unknown"):
            errors.append(f"unknown placeholders: {', '.join(validation['unknown'])}")
        if validation.get("duplicate_keys"):
            errors.append(f"duplicate field keys: {', '.join(validation['duplicate_keys'])}")
        raise HTTPException(
            400,
            f"Cannot publish: {'; '.join(errors)}. Please resolve these issues before publishing."
        )

    ts = now().isoformat()
    current_version = t.get("version", 1) or 1
    revision_doc = {
        "id": str(uuid.uuid4()),
        "template_id": template_id,
        "version": current_version,
        "title": t.get("name_en") or t.get("name_gu") or template_id,
        "name_en": t["name_en"],
        "name_gu": t["name_gu"],
        "category": t.get("category", "General"),
        "sub_category": t.get("sub_category"),
        "description": t.get("description"),
        "tags": t.get("tags", []),
        "aliases": t.get("aliases", []),
        "case_types": t.get("case_types", []),
        "courts": t.get("courts", []),
        "jurisdiction": t.get("jurisdiction"),
        "fields": t.get("fields", []),
        "placeholders": t.get("placeholders", []),
        "content_en": t.get("content_en", ""),
        "content_gu": t.get("content_gu", ""),
        "editor_content_en": t.get("editor_content_en"),
        "editor_content_gu": t.get("editor_content_gu"),
        "settings": t.get("settings") or {},
        "metadata": {
            "source": t.get("source", "admin_edited"),
            "status": "published",
        },
        "created_at": t.get("created_at") or ts,
        "created_by": admin["id"],
        "published_at": ts,
    }
    # Save snapshot into template_revisions (and keep template_versions in sync)
    await db.collection('template_revisions').document(f'{ template_id }_{ current_version }').set(revision_doc,
    )
    await db.collection("template_versions").document(f"{template_id}_{current_version}").set(revision_doc)
    await db.collection('templates').document(template_id).set({
            "status": "published",
            "version": current_version,
            "locked": True,
            "published_at": ts,
            "updated_at": ts,
            "updated_by": admin["id"],},
            merge=True
    )
    await create_admin_audit_log(
        admin=admin,
        action="template_publish",
        entity_type="template",
        entity_id=template_id,
        metadata={"version": current_version},
    )
    _d = await db.collection("templates").document(template_id).get(); updated = _d.to_dict() if _d.exists else None
    invalidate_published_templates_cache()
    return {"success": True, "template": updated, "validation": validation}


@admin_api.post("/templates/{template_id}/unpublish")
async def admin_unpublish_template(template_id: str, admin=Depends(require_super_admin)):
    """Unpublish a template (reverts to draft)."""
    await _ensure_seed_complete()
    t = (lambda _s: _s.to_dict() if _s.exists else None)(await db.collection('templates').document(template_id).get())
    if not t:
        raise HTTPException(404, "Template not found")
    ts = now().isoformat()
    await db.collection('templates').document(template_id).set({"status": "draft", "locked": False, "updated_at": ts, "updated_by": admin["id"]}, merge=True)
    await create_admin_audit_log(
        admin=admin,
        action="template_unpublish",
        entity_type="template",
        entity_id=template_id,
    )
    _d = await db.collection("templates").document(template_id).get(); updated = _d.to_dict() if _d.exists else None
    invalidate_published_templates_cache()
    return {"success": True, "template": updated}


@admin_api.post("/templates/{template_id}/archive")
async def admin_archive_template(template_id: str, admin=Depends(require_super_admin)):
    """Archive a template (hides from lawyers, preserves in DB)."""
    await _ensure_seed_complete()
    t = (lambda _s: _s.to_dict() if _s.exists else None)(await db.collection('templates').document(template_id).get())
    if not t:
        raise HTTPException(404, "Template not found")
    await db.collection('templates').document(template_id).set({"status": "archived", "updated_at": now().isoformat(), "updated_by": admin["id"]}, merge=True)
    await create_admin_audit_log(admin=admin, action="template_archive", entity_type="template", entity_id=template_id)
    invalidate_published_templates_cache()
    return {"success": True, "status": "archived"}


@admin_api.post("/templates/{template_id}/restore")
async def admin_restore_template(template_id: str, admin=Depends(require_super_admin)):
    """Restore an archived template back to draft/published."""
    await _ensure_seed_complete()
    _d = await db.collection("templates").document(template_id).get(); t = _d.to_dict() if _d.exists else None
    if not t:
        raise HTTPException(404, "Template not found")
    await db.collection('templates').document(template_id).set({"status": "published", "updated_at": now().isoformat(), "updated_by": admin["id"]}, merge=True)
    await create_admin_audit_log(admin=admin, action="template_restore", entity_type="template", entity_id=template_id)
    _d = await db.collection("templates").document(template_id).get(); updated = _d.to_dict() if _d.exists else None
    invalidate_published_templates_cache()
    return {"success": True, "status": "published", "template": updated}


@admin_api.delete("/templates/{template_id}")
async def admin_delete_template(template_id: str, admin=Depends(require_super_admin)):
    """Permanently delete a template from db.templates, db.template_revisions, and db.template_versions."""
    await _ensure_seed_complete()
    base_id = template_id[:-3] if template_id.endswith(("_gu", "_en")) else template_id

    admin_id = admin.get("id", "super_admin") if isinstance(admin, dict) else str(admin)
    target_ids = {template_id, base_id, f"{base_id}_gu", f"{base_id}_en"}

    t = None
    if db is not None:
        _snap = await db.collection('templates').document(template_id).get()
        t = _snap.to_dict() if _snap.exists else None
        if not t and base_id != template_id:
            _snap_b = await db.collection('templates').document(base_id).get()
            t = _snap_b.to_dict() if _snap_b.exists else None

    if not t:
        deleted_so_far = await _get_deleted_template_ids()
        if template_id in deleted_so_far or base_id in deleted_so_far:
            return {
                "success": True,
                "message": f"Template '{template_id}' is already permanently deleted from catalog.",
            }
        seed = next((s for s in _get_all_seed_templates() if s.get("id") in (template_id, base_id) or s.get("base_key") in (template_id, base_id)), None)
        if seed:
            t = seed
        else:
            raise HTTPException(404, "Template not found")

    if db is not None:
        for tid in target_ids:
            await db.collection('templates').document(tid).delete()
            tombstone_id = f"template:{tid}"
            await db.collection("deleted_catalog_items").document(tombstone_id).set({
                "id": tid,
                "kind": "template",
                "deleted_at": now().isoformat(),
                "deleted_by": admin_id,
            })
            await db.collection("deleted_templates").document(tid).set({
                "id": tid,
                "deleted_at": now().isoformat(),
                "deleted_by": admin_id,
            })
            # Permanently delete associated revisions and versions
            try:
                rev_docs = [d async for d in db.collection("template_revisions").where(filter=firestore.FieldFilter("template_id", "==", tid)).stream()]
                for d in rev_docs:
                    d_dict = d.to_dict() if hasattr(d, "to_dict") else {}
                    if d_dict.get("template_id") == tid or d.id.startswith(f"{tid}_"):
                        await db.collection("template_revisions").document(d.id).delete()
            except Exception as e:
                logger.warning(f"Failed deleting template_revisions for {tid}: {e}")
            try:
                ver_docs = [d async for d in db.collection("template_versions").where(filter=firestore.FieldFilter("template_id", "==", tid)).stream()]
                for d in ver_docs:
                    d_dict = d.to_dict() if hasattr(d, "to_dict") else {}
                    if d_dict.get("template_id") == tid or d.id.startswith(f"{tid}_"):
                        await db.collection("template_versions").document(d.id).delete()
            except Exception as e:
                logger.warning(f"Failed deleting template_versions for {tid}: {e}")

        curr_order = await _get_setting("template_display_order")
        if isinstance(curr_order, list):
            filtered_order = [x for x in curr_order if x not in target_ids]
            if len(filtered_order) != len(curr_order):
                await db.collection("settings").document("template_display_order").set({
                    "value": filtered_order,
                    "updated_at": now().isoformat(),
                    "updated_by": admin_id,
                }, merge=True)
                invalidate_settings_cache("template_display_order")

    await create_admin_audit_log(
        admin=admin,
        action="template_deleted",
        entity_type="template",
        entity_id=template_id,
        old_value=t,
        reason="Permanent deletion from template catalog and version storage",
    )
    invalidate_published_templates_cache()
    _invalidate_catalog_cache()
    return {
        "success": True,
        "message": f"Template '{template_id}' permanently deleted from catalog and version storage.",
    }


@admin_api.delete("/templates/{template_id}/draft")
async def admin_remove_shadow_draft(template_id: str, confirm: Optional[bool] = None,
                                    admin=Depends(require_super_admin)):
    """Remove an obsolete draft/archived DB record that is shadowing a seed template."""
    rec = (lambda _s: _s.to_dict() if _s.exists else None)(await db.collection('templates').document(template_id).get())
    if not rec:
        raise HTTPException(404, "Shadow record not found")
    seed = next((s for s in _get_all_seed_templates() if s["id"] == template_id), None)
    status = rec.get("status")
    if status == "published":
        raise HTTPException(409, "Published templates cannot be removed — only draft/archived shadow records of seed templates")
    if seed is None:
        raise HTTPException(409, "This template has no seed counterpart — it is a real template, not a shadow record")
    if status not in ("draft", "archived"):
        raise HTTPException(409, f"Cannot remove template in status '{status}' — only draft/archived shadows")
    if status == "archived" and not confirm:
        raise HTTPException(400, "Archived shadow removal requires explicit confirmation (confirm=true)")
    doc_ref = db.collection('templates').document(template_id)
    doc_snap = await doc_ref.get()
    if not doc_snap.exists or doc_snap.to_dict().get("status") != status:
        raise HTTPException(404, "Shadow record not found")
    await doc_ref.delete()
    await create_admin_audit_log(
        admin=admin,
        action="template_shadow_draft_delete",
        entity_type="template",
        entity_id=template_id,
        metadata={"removed_status": status, "seed_id": template_id, "seed_name_gu": seed.get("name_gu")},
    )
    invalidate_published_templates_cache()
    return {"success": True, "removed_status": status,
            "message": f"Removed the {status} shadow record for seed template '{template_id}'. The seed template is visible to lawyers again."}


@admin_api.post("/templates/{template_id}/clone")
async def admin_clone_template(template_id: str, req: Optional[AdminCloneReq] = None, admin=Depends(require_super_admin)):
    """Clone a template:
    1. If req.as_new_template=True -> creates a completely new separate template with new ID.
    2. Otherwise -> branches existing template into an editable new Draft version (version N+1) under the SAME stable template_id."""
    await _ensure_seed_complete()
    t = (lambda _s: _s.to_dict() if _s.exists else None)(await db.collection('templates').document(template_id).get())
    if not t:
        seed = next((s for s in _get_all_seed_templates() if s["id"] == template_id), None)
        if seed:
            t = {**seed, "status": "seed", "source": "seed", "version": 0, "locked": False}
        else:
            raise HTTPException(404, "Template not found")

    ts = now().isoformat()
    as_new = req.as_new_template if req else False

    if as_new:
        new_id = (req.new_id if req and req.new_id else None) or f"{template_id}_copy_{int(now().timestamp())}"
        new_name_en = (req.new_name_en if req and req.new_name_en else None) or f"{t.get('name_en', '')} (Copy)"
        new_name_gu = (req.new_name_gu if req and req.new_name_gu else None) or f"{t.get('name_gu', '')} (નકલ)"
        
        new_doc = {
            "id": new_id,
            "slug": new_id,
            "name_en": new_name_en,
            "name_gu": new_name_gu,
            "category": t.get("category", "General"),
            "sub_category": t.get("sub_category"),
            "description": t.get("description"),
            "tags": t.get("tags", []),
            "aliases": t.get("aliases", []),
            "case_types": t.get("case_types", []),
            "courts": t.get("courts", []),
            "jurisdiction": t.get("jurisdiction"),
            "fields": t.get("fields", []),
            "placeholders": t.get("placeholders", []),
            "content_en": t.get("content_en", ""),
            "content_gu": t.get("content_gu", ""),
            "editor_content_en": t.get("editor_content_en"),
            "editor_content_gu": t.get("editor_content_gu"),
            "settings": t.get("settings"),
            "status": "draft",
            "version": 1,
            "locked": False,
            "source": "admin_created",
            "created_by": admin["id"],
            "updated_by": admin["id"],
            "created_at": ts,
            "updated_at": ts,
            "published_at": None,
        }
        doc_id = new_doc.get('id') or str(uuid.uuid4()); _doc_copy = new_doc.copy(); _doc_copy['id'] = doc_id; await db.collection('templates').document(doc_id).set(_doc_copy)
        await create_admin_audit_log(
            admin=admin,
            action="template_clone",
            entity_type="template",
            entity_id=template_id,
            metadata={"as_new_template": True, "new_id": new_id},
        )
        new_doc.pop("_id", None)
        invalidate_published_templates_cache()
        return {"success": True, "template": new_doc, "new_version": 1}

    # Version branch of existing template (linear versioning under same template_id)
    if t.get("status") == "draft" and not t.get("locked"):
        raise HTTPException(400, "Template is already a draft. Edit it directly.")

    new_version = (t.get("version") or 0) + 1
    if t.get("version", 0) > 0:
        prev_version_doc = {
            "id": str(uuid.uuid4()),
            "template_id": template_id,
            "version": t["version"],
            "title": t.get("name_en") or t.get("name_gu") or template_id,
            "name_en": t["name_en"],
            "name_gu": t["name_gu"],
            "category": t.get("category", "General"),
            "sub_category": t.get("sub_category"),
            "description": t.get("description"),
            "tags": t.get("tags", []),
            "aliases": t.get("aliases", []),
            "case_types": t.get("case_types", []),
            "courts": t.get("courts", []),
            "jurisdiction": t.get("jurisdiction"),
            "fields": t.get("fields", []),
            "placeholders": t.get("placeholders", []),
            "content_en": t.get("content_en", ""),
            "content_gu": t.get("content_gu", ""),
            "editor_content_en": t.get("editor_content_en"),
            "editor_content_gu": t.get("editor_content_gu"),
            "settings": t.get("settings"),
            "metadata": {
                "source": t.get("source", "seed"),
                "status": t.get("status", "published"),
            },
            "created_by": admin["id"],
            "created_at": t.get("created_at") or ts,
            "published_at": t.get("published_at") or ts,
        }
        await db.collection('template_revisions').document(f'{ template_id }_{ t["version"] }').set(prev_version_doc,
        )
        await db.collection("template_versions").document(f"{template_id}_{t['version']}").set(prev_version_doc)

    full_draft = {
        **t,
        "id": template_id,
        "status": "draft",
        "version": new_version,
        "locked": False,
        "source": "admin_edited",
        "updated_by": admin["id"],
        "updated_at": ts,
    }
    await db.collection('templates').document(template_id).set(full_draft)
    await create_admin_audit_log(
        admin=admin,
        action="template_clone",
        entity_type="template",
        entity_id=template_id,
        metadata={"as_new_template": False, "new_version": new_version},
    )
    _d = await db.collection("templates").document(template_id).get(); updated = _d.to_dict() if _d.exists else None
    invalidate_published_templates_cache()
    return {"success": True, "template": updated, "new_version": new_version}


@admin_api.post("/templates/{template_id}/duplicate")
async def admin_duplicate_template(template_id: str, req: Optional[AdminCloneReq] = None, admin=Depends(require_super_admin)):
    """Duplicate template as new independent template."""
    clone_req = req or AdminCloneReq(as_new_template=True)
    clone_req.as_new_template = True
    return await admin_clone_template(template_id, clone_req, admin)


@admin_api.post("/templates/bulk-status")
async def admin_bulk_template_status(req: AdminTemplateBulkStatusReq, admin=Depends(require_super_admin)):
    """Bulk archive or restore templates."""
    action = req.action.lower().strip()
    if action not in ("archive", "restore"):
        raise HTTPException(400, "Action must be archive or restore")
    
    target_status = "archived" if action == "archive" else "published"
    ts = now().isoformat()
    __docs = [d async for d in db.collection('templates').where(filter=firestore.FieldFilter('id', 'in', req.template_ids)).stream()]
    for d in __docs: await d.reference.set({"status": target_status, "updated_at": ts, "updated_by": admin["id"]}, merge=True)
    class Res: matched_count = len(__docs); modified_count = len(__docs)
    res = Res()
    await create_admin_audit_log(
        admin=admin,
        action=f"template_bulk_{action}",
        entity_type="template",
        reason=req.reason or f"Bulk {action} on {len(req.template_ids)} templates",
        metadata={"template_ids": req.template_ids, "matched": res.matched_count, "modified": res.modified_count},
    )
    invalidate_published_templates_cache()
    return {"success": True, "action": action, "affected_count": res.modified_count}


@admin_api.get("/templates/{template_id}/versions")
async def admin_template_versions(template_id: str, admin=Depends(require_super_admin)):
    """List all historical revisions/versions of a template."""
    await _ensure_seed_complete()
    revisions = [d.to_dict() async for d in db.collection('template_revisions').where(filter=firestore.FieldFilter('template_id', '==', template_id)).stream()]
    if not revisions:
        revisions = [d.to_dict() async for d in db.collection('template_versions').where(filter=firestore.FieldFilter('template_id', '==', template_id)).stream()]
    revisions.sort(key=lambda x: x.get("version", 0), reverse=True)
    return revisions


@admin_api.post("/templates/{template_id}/preview")
async def admin_preview_template(template_id: str, req: Optional[AdminPreviewReq] = None, admin=Depends(get_admin)):
    """Preview a template with sample data. Supports live unsaved overrides from editor."""
    await _ensure_seed_complete()
    t = (lambda _s: _s.to_dict() if _s.exists else None)(await db.collection('templates').document(template_id).get())
    if not t and not (req and req.content_en):
        raise HTTPException(404, "Template not found")
    if not t:
        t = {}

    content_en = req.content_en if (req and req.content_en is not None) else t.get("content_en", "")
    content_gu = req.content_gu if (req and req.content_gu is not None) else t.get("content_gu", "")
    name_en = req.name_en if (req and req.name_en is not None) else t.get("name_en", "Document")
    name_gu = req.name_gu if (req and req.name_gu is not None) else t.get("name_gu", "દસ્તાવેજ")
    fields = [f.model_dump() for f in req.fields] if (req and req.fields is not None) else t.get("fields", [])

    sample_values = {
        "advocate_name": "Advocate Ramesh Patel",
        "today": now().strftime("%d-%m-%Y"),
        "district": "Ahmedabad",
        "court": "City Civil Court, Ahmedabad",
        "case_number": "CMA/104/2026",
        "case_type": "Civil Suit",
        "party_name": "Rajesh Kumar",
        "opposite_party": "State of Gujarat",
    }
    if req and req.values:
        sample_values.update({k: v for k, v in req.values.items() if v is not None}, merge=True)

    for f in fields:
        key = f.get("key")
        if key and key not in sample_values:
            ftype = f.get("type", "text")
            if ftype == "date":
                sample_values[key] = now().strftime("%d-%m-%Y")
            elif ftype == "number":
                sample_values[key] = "100"
            elif ftype in ("select", "radio") and f.get("options"):
                sample_values[key] = f["options"][0].get("value", "")
            elif ftype == "checkbox":
                sample_values[key] = "Yes"
            else:
                sample_values[key] = f.get("default_value") or f.get("label_en", key)

    rendered_en = render_template(content_en, sample_values)
    blocks_en = build_blocks(rendered_en, name_en, name_gu,
                             (t.get("settings") or {}).get("block_align"),
                             language="en")

    rendered_gu = render_template(content_gu, sample_values)
    blocks_gu = build_blocks(rendered_gu, name_en, name_gu,
                             (t.get("settings") or {}).get("block_align"),
                             language="gu")

    validation = _validate_placeholders(content_en, content_gu, fields)
    return {
        "preview": {
            "en": {"content": rendered_en, "blocks": blocks_en},
            "gu": {"content": rendered_gu, "blocks": blocks_gu},
        },
        "validation": validation,
    }


async def migrate_templates_to_revisions(db_conn) -> dict:
    """Idempotently ensure every template in db.templates has a corresponding
    snapshot in db.template_revisions."""
    migrated = 0
    skipped = 0
    ts = now().isoformat()
    templates = [d.to_dict() async for d in db_conn.collection("templates").stream()]
    for t in templates:
        t_id = t["id"]
        version = t.get("version", 1) or 1
        doc_id = f"{t_id}_{version}"
        _snap1 = await db_conn.collection("template_revisions").document(doc_id).get()
        existing_rev = _snap1.to_dict() if _snap1.exists else None
        if not existing_rev:
            _d1 = [x async for x in db_conn.collection("template_revisions").where(filter=firestore.FieldFilter("template_id", "==", t_id)).where(filter=firestore.FieldFilter("version", "==", version)).limit(1).stream()]
            existing_rev = _d1[0].to_dict() if _d1 else None

        if existing_rev:
            skipped += 1
            continue
        rev_doc = {
            "id": doc_id,
            "template_id": t_id,
            "version": version,
            "title": t.get("name_en") or t.get("name_gu") or t_id,
            "name_en": t.get("name_en", ""),
            "name_gu": t.get("name_gu", ""),
            "category": t.get("category", "General"),
            "sub_category": t.get("sub_category"),
            "description": t.get("description"),
            "tags": t.get("tags", []),
            "aliases": t.get("aliases", []),
            "case_types": t.get("case_types", []),
            "courts": t.get("courts", []),
            "jurisdiction": t.get("jurisdiction"),
            "fields": t.get("fields", []),
            "placeholders": t.get("placeholders", []),
            "content_en": t.get("content_en", ""),
            "content_gu": t.get("content_gu", ""),
            "editor_content_en": t.get("editor_content_en"),
            "editor_content_gu": t.get("editor_content_gu"),
            "settings": t.get("settings") or {},
            "metadata": {
                "source": t.get("source", "seed"),
                "status": t.get("status", "published"),
            },
            "created_at": t.get("created_at") or ts,
            "created_by": t.get("created_by") or "system",
            "published_at": t.get("published_at") or (ts if t.get("status") == "published" else None),
        }
        try:
            await db_conn.collection('template_revisions').document(doc_id).set(rev_doc)
            await db_conn.collection('template_versions').document(doc_id).set(rev_doc)
            migrated += 1
        except Exception:
            skipped += 1
    return {"migrated": migrated, "skipped": skipped, "total": len(templates)}


async def seed_templates(force: bool = False, mark_system_seed_complete: bool = False) -> dict:
    """One-time idempotent initialization of seed templates into db.templates."""
    if not force and not _is_auto_seed_enabled():
        logger.info("Template auto-seed is disabled in production. Skipping.")
        return {"success": True, "skipped": True, "message": "Auto-seed disabled"}

    _d = [x async for x in db.collection("system_settings").where(filter=firestore.FieldFilter("key", "==", "templates_seed_complete")).limit(1).stream()]; setting = _d[0].to_dict() if _d else None
    if not setting:
        _d2 = [x async for x in db.collection("system_settings").where(filter=firestore.FieldFilter("key", "==", "seed_complete")).limit(1).stream()]
        setting = _d2[0].to_dict() if _d2 else None
    all_seeds = _get_all_seed_templates()
    if not force:
        template_count = len([d async for d in db.collection('templates').stream()])
        if setting and setting.get("value") is True:
            logger.info("Template seeding skipped — seed_complete=True in system_settings.")
            return {
                "success": True,
                "seed_complete": True,
                "total_seed_templates": len(all_seeds),
                "created": 0,
                "skipped": template_count,
                "errors": 0,
                "created_ids": [],
                "skipped_ids": [t.get("id", t.get("base_key")) for t in all_seeds],
            }

    ts = now().isoformat()
    inserted = 0
    created_ids = []
    skipped_ids = []
    deleted_template_ids = await _get_deleted_template_ids()
    for t in all_seeds:
        tid = t.get("id") or t.get("template_id") or t.get("base_key")
        base = t.get("base_key") or (tid[:-3] if isinstance(tid, str) and tid.endswith(("_gu", "_en")) else tid)
        if tid in deleted_template_ids or base in deleted_template_ids or f"{base}_gu" in deleted_template_ids or f"{base}_en" in deleted_template_ids:
            skipped_ids.append(tid)
            continue
        existing = (lambda _s: _s.to_dict() if _s.exists else None)(await db.collection('templates').document(t["id"]).get())
        if existing and (existing.get("content_en") or existing.get("content_gu")):
            if t["id"] == "document_exhibit_application":
                ex_seed = _get_canonical_exhibit_template()
                if ex_seed and (
                    existing.get("content_gu") != ex_seed["content_gu"]
                    or existing.get("content_en") != ex_seed["content_en"]
                    or existing.get("settings") != ex_seed["settings"]
                    or existing.get("fields") != ex_seed.get("fields")
                    or existing.get("aliases") != ex_seed.get("aliases")
                ):
                    await db.collection('templates').document(t["id"]).update({
                        "content_gu": ex_seed["content_gu"],
                        "content_en": ex_seed["content_en"],
                        "settings": ex_seed["settings"],
                        "fields": ex_seed["fields"],
                        "aliases": ex_seed["aliases"],
                    })
            if t["id"] == "certified_copy_application":
                cc_seed = _get_canonical_certified_copy_template()
                if cc_seed and (
                    existing.get("content_gu") != cc_seed["content_gu"]
                    or existing.get("content_en") != cc_seed["content_en"]
                    or existing.get("settings") != cc_seed["settings"]
                    or existing.get("fields") != cc_seed.get("fields")
                ):
                    await db.collection('templates').document(t["id"]).update({
                        "content_gu": cc_seed["content_gu"],
                        "content_en": cc_seed["content_en"],
                        "settings": cc_seed["settings"],
                        "fields": cc_seed["fields"],
                    })
            if t["id"] == "closing_purshish":
                cp_seed = _get_canonical_closing_purshish_template()
                if cp_seed and (
                    existing.get("content_gu") != cp_seed["content_gu"]
                    or existing.get("content_en") != cp_seed["content_en"]
                    or existing.get("settings") != cp_seed["settings"]
                    or existing.get("fields") != cp_seed.get("fields")
                ):
                    await db.collection('templates').document(t["id"]).update({
                        "content_gu": cp_seed["content_gu"],
                        "content_en": cp_seed["content_en"],
                        "settings": cp_seed["settings"],
                        "fields": cp_seed["fields"],
                    })
            if t["id"] == "closing_argument_right_application":
                car_seed = _get_canonical_closing_argument_right_template()
                if car_seed and (
                    existing.get("content_gu") != car_seed["content_gu"]
                    or existing.get("content_en") != car_seed["content_en"]
                    or existing.get("settings") != car_seed["settings"]
                    or existing.get("fields") != car_seed.get("fields")
                ):
                    await db.collection('templates').document(t["id"]).update({
                        "content_gu": car_seed["content_gu"],
                        "content_en": car_seed["content_en"],
                        "settings": car_seed["settings"],
                        "fields": car_seed["fields"],
                    })
            if t["id"] == "reopen_right_to_argue_application":
                rr_seed = _get_canonical_reopen_right_to_argue_template()
                if rr_seed and (
                    existing.get("content_gu") != rr_seed["content_gu"]
                    or existing.get("content_en") != rr_seed["content_en"]
                    or existing.get("settings") != rr_seed["settings"]
                    or existing.get("fields") != rr_seed.get("fields")
                ):
                    await db.collection('templates').document(t["id"]).update({
                        "content_gu": rr_seed["content_gu"],
                        "content_en": rr_seed["content_en"],
                        "settings": rr_seed["settings"],
                        "fields": rr_seed["fields"],
                    })
            if t["id"] == "exemption_arji":
                ex_seed = _get_canonical_exemption_arji_template()
                if ex_seed and (
                    existing.get("content_gu") != ex_seed["content_gu"]
                    or existing.get("content_en") != ex_seed["content_en"]
                    or existing.get("settings") != ex_seed["settings"]
                    or existing.get("fields") != ex_seed.get("fields")
                ):
                    await db.collection('templates').document(t["id"]).update({
                        "content_gu": ex_seed["content_gu"],
                        "content_en": ex_seed["content_en"],
                        "settings": ex_seed["settings"],
                        "fields": ex_seed["fields"],
                    })
            if t["id"] == "dd_karavani_arji":
                dd_seed = _get_canonical_dd_karavani_arji_template()
                if dd_seed and (
                    existing.get("content_gu") != dd_seed["content_gu"]
                    or existing.get("content_en") != dd_seed["content_en"]
                    or existing.get("settings") != dd_seed["settings"]
                    or existing.get("fields") != dd_seed.get("fields")
                ):
                    await db.collection('templates').document(t["id"]).update({
                        "content_gu": dd_seed["content_gu"],
                        "content_en": dd_seed["content_en"],
                        "settings": dd_seed["settings"],
                        "fields": dd_seed["fields"],
                    })
            if t["id"] == "mudat_arji":
                mudat_seed = _get_canonical_mudat_arji_template()
                if mudat_seed and (
                    existing.get("content_gu") != mudat_seed["content_gu"]
                    or existing.get("content_en") != mudat_seed["content_en"]
                    or existing.get("settings") != mudat_seed["settings"]
                    or existing.get("fields") != mudat_seed.get("fields")
                ):
                    await db.collection('templates').document(t["id"]).update({
                        "content_gu": mudat_seed["content_gu"],
                        "content_en": mudat_seed["content_en"],
                        "settings": mudat_seed["settings"],
                        "fields": mudat_seed["fields"],
                    })
            if t["id"] == "vakilatnama_criminal":
                vcrim_seed = _get_canonical_vakilatnama_criminal_template()
                if vcrim_seed and (
                    existing.get("content_gu") != vcrim_seed["content_gu"]
                    or existing.get("content_en") != vcrim_seed["content_en"]
                    or existing.get("settings") != vcrim_seed["settings"]
                    or existing.get("fields") != vcrim_seed.get("fields")
                    or existing.get("name_gu") != vcrim_seed.get("name_gu")
                    or existing.get("name_en") != vcrim_seed.get("name_en")
                    or existing.get("category") != vcrim_seed.get("category")
                ):
                    await db.collection('templates').document(t["id"]).update({
                        "content_gu": vcrim_seed["content_gu"],
                        "content_en": vcrim_seed["content_en"],
                        "settings": vcrim_seed["settings"],
                        "fields": vcrim_seed["fields"],
                        "name_gu": vcrim_seed["name_gu"],
                        "name_en": vcrim_seed["name_en"],
                        "category": vcrim_seed["category"],
                    })
            if t["id"] == "vakilatnama_civil":
                vciv_seed = _get_canonical_vakilatnama_civil_template()
                if vciv_seed and (
                    existing.get("content_gu") != vciv_seed["content_gu"]
                    or existing.get("content_en") != vciv_seed["content_en"]
                    or existing.get("settings") != vciv_seed["settings"]
                    or existing.get("fields") != vciv_seed.get("fields")
                    or existing.get("name_gu") != vciv_seed.get("name_gu")
                    or existing.get("name_en") != vciv_seed.get("name_en")
                    or existing.get("category") != vciv_seed.get("category")
                ):
                    await db.collection('templates').document(t["id"]).update({
                        "content_gu": vciv_seed["content_gu"],
                        "content_en": vciv_seed["content_en"],
                        "settings": vciv_seed["settings"],
                        "fields": vciv_seed["fields"],
                        "name_gu": vciv_seed["name_gu"],
                        "name_en": vciv_seed["name_en"],
                        "category": vciv_seed["category"],
                    })
            if t["id"] == "fs_right_closure_application":
                fs_seed = _get_canonical_fs_right_closure_application_template()
                if fs_seed and (
                    existing.get("content_gu") != fs_seed["content_gu"]
                    or existing.get("content_en") != fs_seed["content_en"]
                    or existing.get("settings") != fs_seed["settings"]
                    or existing.get("fields") != fs_seed.get("fields")
                    or existing.get("name_gu") != fs_seed.get("name_gu")
                    or existing.get("name_en") != fs_seed.get("name_en")
                    or existing.get("category") != fs_seed.get("category")
                ):
                    await db.collection('templates').document(t["id"]).update({
                        "content_gu": fs_seed["content_gu"],
                        "content_en": fs_seed["content_en"],
                        "settings": fs_seed["settings"],
                        "fields": fs_seed["fields"],
                        "name_gu": fs_seed["name_gu"],
                        "name_en": fs_seed["name_en"],
                        "category": fs_seed["category"],
                    })
            if t["id"] == "fs_right_reopen_application":
                fs_reopen_seed = _get_canonical_fs_right_reopen_application_template()
                if fs_reopen_seed and (
                    existing.get("content_gu") != fs_reopen_seed["content_gu"]
                    or existing.get("content_en") != fs_reopen_seed["content_en"]
                    or existing.get("settings") != fs_reopen_seed["settings"]
                    or existing.get("fields") != fs_reopen_seed.get("fields")
                    or existing.get("name_gu") != fs_reopen_seed.get("name_gu")
                    or existing.get("name_en") != fs_reopen_seed.get("name_en")
                    or existing.get("category") != fs_reopen_seed.get("category")
                ):
                    await db.collection('templates').document(t["id"]).update({
                        "content_gu": fs_reopen_seed["content_gu"],
                        "content_en": fs_reopen_seed["content_en"],
                        "settings": fs_reopen_seed["settings"],
                        "fields": fs_reopen_seed["fields"],
                        "name_gu": fs_reopen_seed["name_gu"],
                        "name_en": fs_reopen_seed["name_en"],
                        "category": fs_reopen_seed["category"],
                    })
            if t["id"] == "kam_board_par_levani_arji":
                kam_board_seed = _get_canonical_kam_board_par_levani_arji_template()
                if kam_board_seed and (
                    existing.get("content_gu") != kam_board_seed["content_gu"]
                    or existing.get("content_en") != kam_board_seed["content_en"]
                    or existing.get("settings") != kam_board_seed["settings"]
                    or existing.get("fields") != kam_board_seed.get("fields")
                    or existing.get("name_gu") != kam_board_seed.get("name_gu")
                    or existing.get("name_en") != kam_board_seed.get("name_en")
                    or existing.get("category") != kam_board_seed.get("category")
                ):
                    await db.collection('templates').document(t["id"]).update({
                        "content_gu": kam_board_seed["content_gu"],
                        "content_en": kam_board_seed["content_en"],
                        "settings": kam_board_seed["settings"],
                        "fields": kam_board_seed["fields"],
                        "name_gu": kam_board_seed["name_gu"],
                        "name_en": kam_board_seed["name_en"],
                        "category": kam_board_seed["category"],
                    })
            skipped_ids.append(t["id"])
            continue
        template_doc = {
            "id": t["id"],
            "slug": t["id"],
            "name_en": t["name_en"],
            "name_gu": t["name_gu"],
            "category": t.get("category", "General"),
            "sub_category": t.get("sub_category"),
            "description": t.get("description"),
            "tags": t.get("tags", []),
            "aliases": t.get("aliases", []),
            "case_types": t.get("case_types", []),
            "courts": t.get("courts", []),
            "jurisdiction": t.get("jurisdiction"),
            "fields": [
                {
                    "key": f["key"],
                    "label_en": f.get("label_en", ""),
                    "label_gu": f.get("label_gu", ""),
                    "type": f.get("type", "text"),
                    "required": f.get("required", True),
                    "order": idx,
                    **({k: v for k, v in f.items() if k not in ("key", "label_en", "label_gu", "type", "required", "order")})
                }
                for idx, f in enumerate(t.get("fields", []))
            ],
            "placeholders": t.get("placeholders", []),
            "content_en": t.get("content_en", ""),
            "content_gu": t.get("content_gu", ""),
            "format_version": NYAYSETU_LEGAL_FORMAT_V1,
            "settings": {
                "margin_top_cm": 2.5,
                "margin_bottom_cm": 2.5,
                "margin_left_cm": 2.5,
                "margin_right_cm": 2.5,
                "gujarati_font": "NotoSansGujarati",
                "english_font": "Times-Roman",
                "body_size": 12,
                "heading_size": 13,
                "line_spacing": 18,
                "paragraph_spacing": 6,
                "page_size": "A4",
                **((t.get("settings") or {})),
            },
            "status": "published",
            "version": 1,
            "locked": True,
            "source": "seed",
            "created_by": None,
            "updated_by": None,
            "created_at": ts,
            "updated_at": ts,
            "published_at": ts,
        }
        if existing:
            if existing.get("sort_order") is not None:
                template_doc["sort_order"] = existing["sort_order"]
            if existing.get("updated_at"):
                template_doc["updated_at"] = existing["updated_at"]
        doc_id = template_doc.get('id') or str(uuid.uuid4()); _doc_copy = template_doc.copy(); _doc_copy['id'] = doc_id; await db.collection('templates').document(doc_id).set(_doc_copy)
        created_ids.append(t["id"])
        inserted += 1

    rev_res = await migrate_templates_to_revisions(db)
    await db.collection('system_settings').document("templates_seed_complete").set(
        {"key": "templates_seed_complete", "value": True, "completed_at": ts}
    )
    if mark_system_seed_complete:
        await db.collection('system_settings').document("seed_complete").set(
            {"key": "seed_complete", "value": True, "completed_at": ts}
        )
    if inserted:
        logger.info(f"Initialized {inserted} seed templates into db.templates (templates_seed_complete=True, seed_complete={mark_system_seed_complete}).")
        invalidate_published_templates_cache()

    return {
        "success": True,
        "seed_complete": mark_system_seed_complete,
        "templates_seed_complete": True,
        "total_seed_templates": len(all_seeds),
        "created": inserted,
        "skipped": len(skipped_ids),
        "errors": 0,
        "created_ids": created_ids,
        "skipped_ids": skipped_ids,
        "revisions": rev_res,
    }


@admin_api.post("/templates/migrate-seed")
async def admin_migrate_seed(admin=Depends(require_super_admin)):
    """One-time migration: copy all seed templates into Firestore and create initial revisions.
    NOTE: Seeds templates and revisions only. Plans, catalogs, and super admin accounts
    require their own separate controlled initialization processes.
    Does NOT mark global system_settings/seed_complete=True to prevent partial initialization
    from masking unseeded collections.
    Idempotent — does NOT overwrite existing templates."""
    return await seed_templates(force=True, mark_system_seed_complete=False)


# ============================================================
# ADMIN SEED HELPER
# ============================================================

async def seed_catalogs():
    """Idempotently merge catalog seeds into their collections on startup.

    Only INSERTS seed ids that are missing — existing records (including
    admin edits and deactivations) are never overwritten. This keeps the
    collection in sync with the canonical seed list even when the DB was
    seeded by an older version with fewer entries (e.g. new districts).
    Deleted items (tombstones) are NEVER re-seeded.
    """
    if db is None:
        return
    ts = now().isoformat()
    for kind, (coll, seed_list) in _CATALOG_KINDS.items():
        existing_ids = {
            d["id"] for d in [d.to_dict() async for d in db.collection(coll).stream()]
        }
        deleted_ids = await _get_deleted_catalog_ids(kind)
        if kind == "courts" and (existing_ids or deleted_ids):
            # Admin Court Catalog is 100% the single source of truth.
            # Do not inject missing static seed courts into an already-managed courts collection.
            continue
        added = 0
        for item in seed_list:
            if item["id"] in existing_ids or item["id"] in deleted_ids:
                continue
            _doc = {**item, "active": True, "created_at": ts, "updated_at": ts}
            _doc_id = _doc.get("id") or str(uuid.uuid4())
            _doc["id"] = _doc_id
            await db.collection(coll).document(_doc_id).set(_doc)
            added += 1
        if added:
            logger.info(f"Seeded catalog '{kind}' (+{added} new entries).")
    await _refresh_catalog_maps()


async def seed_plans():
    """Idempotently seed the plans collection from the static catalog.
    Only inserts when the collection is empty — never overwrites admin edits."""
    if db is None:
        return
    try:
        # Bounded existence check: 1 read instead of full collection scan
        _first = [d async for d in db.collection('plans').limit(1).stream()]
        if _first:
            return
    except Exception as e:
        logger.warning(f"Unable to check plans collection for seeding (bypassing): {e}")
        return

    ts = now().isoformat()
    try:
        for p in PLANS:
            _doc = {
                "id": p["id"],
                "name": p["name"],
                "price": p["price"],
                "credits": p["credits"],
                "popular": p.get("popular", False),
                "active": True,
                "created_at": ts,
                "updated_at": ts,
            }
            _doc_id = _doc.get("id") or str(uuid.uuid4())
            _doc["id"] = _doc_id
            await db.collection("plans").document(_doc_id).set(_doc)
        logger.info(f"Seeded {len(PLANS)} plans.")
        invalidate_plans_cache()
    except Exception as e:
        logger.warning(f"Failed to write seed plans: {e}")


async def seed_super_admin():
    """Idempotently create or reconcile canonical super_admin accounts in Firestore."""
    if db is None:
        return
    seed_email = (ADMIN_SEED_EMAIL or "admin@nyaysetu.com").strip().lower()
    seed_pwd = (ADMIN_SEED_PASSWORD or "").strip()
    if not seed_pwd:
        logger.info("ADMIN_SEED_PASSWORD not configured; skipping seed_super_admin to avoid setting default passwords.")
        return
    target_emails = list(dict.fromkeys([seed_email, "admin@nyaysetu.com", "admin@nyaysetupro.in"]))

    for email in target_emails:
        try:
            _d = [x async for x in db.collection("admin_users").where(filter=firestore.FieldFilter("email", "==", email)).limit(1).stream()]
            existing = _d[0].to_dict() if _d else None
            if existing:
                stored_hash = existing.get("password_hash", "")
                hash_valid = False
                if stored_hash:
                    try:
                        hash_valid = bcrypt.checkpw(seed_pwd.encode("utf-8"), stored_hash.encode("utf-8"))
                    except Exception:
                        hash_valid = False
                updates = {}
                if not hash_valid:
                    updates["password_hash"] = bcrypt.hashpw(seed_pwd.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
                if not existing.get("active", False):
                    updates["active"] = True
                if existing.get("role") != "super_admin":
                    updates["role"] = "super_admin"
                if updates:
                    updates["updated_at"] = now().isoformat()
                    await db.collection("admin_users").document(existing["id"]).set(updates, merge=True)
                    logger.info(f"Reconciled admin user '{email}'")
            else:
                hashed = bcrypt.hashpw(seed_pwd.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
                admin_id = f"admin_{uuid.uuid4().hex[:12]}"
                admin_doc = {
                    "id": admin_id,
                    "email": email,
                    "password_hash": hashed,
                    "name": "Super Admin",
                    "role": "super_admin",
                    "active": True,
                    "last_login": None,
                    "created_at": now().isoformat(),
                    "updated_at": now().isoformat(),
                }
                await db.collection("admin_users").document(admin_id).set(admin_doc)
                logger.info(f"Super admin seeded: {email}")
        except Exception as err:
            logger.error(f"Error seeding admin user '{email}': {err}")


# ============================================================
# APP WIRING
# ============================================================

app.include_router(api)
app.include_router(admin_api)

@app.post("/create-order")
async def root_create_order(req: CreateOrderReq, user: dict = Depends(get_user)):
    return await create_order_endpoint(req, user)

@app.post("/verify-payment")
async def root_verify_payment(req: VerifyPaymentReq, user: dict = Depends(get_user)):
    return await verify_payment_endpoint(req, user)
# CORS — explicit allowlist, never '*' in production. Env CORS_ORIGINS (comma-
# separated) overrides the defaults; localhost origins stay available for dev via
# a regex so local preview servers on any port keep working.
_DEFAULT_CORS_ORIGINS = [
    # Production Lawyer Frontend — custom domain + Vercel deployment
    "https://nyaysetupro.in",
    "https://www.nyaysetupro.in",
    "https://nyay-setu-pro-emergent-bo83.vercel.app",
    # Production Admin Portal
    "https://nyay-setu-pro-emergent-ebhh.vercel.app",
    # Legacy/other frontend deployments kept for compatibility
    "https://nyaysetu-frontend.vercel.app",
    "https://nyaysetu-pro-emergent.vercel.app",
]
_CORS_ORIGINS = [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()] or _DEFAULT_CORS_ORIGINS

_CORS_ORIGIN_REGEX = r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$|^https://([a-zA-Z0-9_-]+\.)*(nyaysetupro\.in|vercel\.app)$"

app.add_middleware(GZipMiddleware, minimum_size=1000)


_PUBLIC_EDGE_CACHE_PATHS = (
    "/api/templates",
    "/api/catalog/template-order",
    "/api/catalog/quote",
    "/api/catalog/plans",
    "/api/catalog/districts",
    "/api/catalog/talukas",
    "/api/catalog/courts",
    "/api/catalog/case-types",
    "/api/catalog/laws",
    "/api/catalog/police-stations",
    "/api/catalog/case-forms",
)


async def _edge_cache_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    if (
        request.method == "GET"
        and response.status_code == 200
        and not request.headers.get("authorization")
        and any(request.url.path.startswith(p) for p in _PUBLIC_EDGE_CACHE_PATHS)
        and "cache-control" not in response.headers
    ):
        response.headers["Cache-Control"] = "public, max-age=15, stale-while-revalidate=45"
    return response


if hasattr(app, "middleware"):
    app.middleware("http")(_edge_cache_headers_middleware)


app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=_CORS_ORIGINS,
    allow_origin_regex=_CORS_ORIGIN_REGEX,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _is_allowed_origin(origin: str) -> bool:
    if not origin:
        return False
    if origin in _CORS_ORIGINS:
        return True
    if _CORS_ORIGIN_REGEX and re.match(_CORS_ORIGIN_REGEX, origin):
        return True
    return False


def _cors_headers_for_request(request: Request) -> dict:
    """Ensure CORS headers are present on exception responses for allowed origins
    so browsers never mask server errors as network errors, while preventing origin reflection."""
    origin = request.headers.get("origin") or ""
    headers = {
        "Access-Control-Allow-Methods": "*",
        "Access-Control-Allow-Headers": "*",
    }
    if _is_allowed_origin(origin):
        headers["Access-Control-Allow-Origin"] = origin
        headers["Access-Control-Allow-Credentials"] = "true"
    return headers


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    headers = _cors_headers_for_request(request)
    if exc.headers:
        headers.update(exc.headers)
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
        headers=headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    headers = _cors_headers_for_request(request)
    return JSONResponse(
        status_code=422,
        content={"detail": exc.errors()},
        headers=headers,
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logging.error(f"[Unhandled Exception] {request.method} {request.url.path}: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "Server encountered an unexpected error. Please retry shortly."},
        headers=_cors_headers_for_request(request),
    )


async def _existing_index_map(collection):
    return {}


def _normalize_spec(spec) -> tuple:
    """Normalize a create_index spec (str | list of tuples | dict) to a sorted
    tuple of (field, direction) pairs so it can be compared with index keys."""
    if isinstance(spec, str):
        items = [(spec, 1)]
    elif isinstance(spec, dict):
        items = list(spec.items())
    else:
        items = list(spec)
    return tuple(sorted((str(k), v) for k, v in items))


async def _ensure_index(coll, spec, **kwargs):
    pass


async def _ensure_ttl_index(coll, field: str, required_seconds: int):
    """Reconcile a TTL index. In Firestore, TTL is managed natively via Firestore TTL policies."""
    pass


async def _check_seed_complete() -> Optional[bool]:
    """Check system_settings/seed_complete state with bounded retry (max 1 retry).
    Returns True if confirmed seeded, False if confirmed unseeded, None if check failed (transient error / 429)."""
    if db is None:
        return True

    for attempt in range(2):
        try:
            _snap = await db.collection("system_settings").document("seed_complete").get()
            if not _snap.exists:
                return False
            data = _snap.to_dict() or {}
            return data.get("value") is True
        except Exception as e:
            err_str = str(e)
            is_transient = "429" in err_str or "ResourceExhausted" in type(e).__name__ or "Quota exceeded" in err_str or "Unavailable" in type(e).__name__ or "DeadlineExceeded" in type(e).__name__
            if attempt == 0 and is_transient:
                logger.warning("Transient error/429 reading system_settings/seed_complete on startup. Retrying once after 500ms...")
                await asyncio.sleep(0.5)
                continue
            logger.warning(f"Unable to verify seed_complete state on startup (attempt {attempt + 1}/2): {e}")
            return None
    return None


@app.on_event("startup")
async def create_indexes():
    """Verify database initialization on startup safely without crashing serverless cold starts."""
    logger.info("Firestore indexes: managed via firestore.indexes.json and Cloud Firestore.")
    _init_default_catalog_maps()

    if db is None:
        return

    try:
        # Check existing authoritative initialization state in system_settings/seed_complete
        is_seeded = await _check_seed_complete()

        if is_seeded is True:
            logger.info("Cold start: system_settings/seed_complete is True. Heavy startup seeding bypassed.")
            # On Vercel serverless, skip eager 6-collection catalog sync at startup so cold health/auth/template requests return immediately;
            # create_case / update_case lazily call _refresh_catalog_maps() on demand.
            if not os.environ.get("VERCEL"):
                await _refresh_catalog_maps()
            # In serverless production, super_admin is already seeded; avoid cold-start queries.
            if not os.environ.get("VERCEL") and not _PRODUCTION:
                try:
                    await seed_super_admin()
                except Exception as err:
                    logger.warning(f"seed_super_admin non-critical startup error: {err}")
        elif is_seeded is None:
            # Firestore returned 429 ResourceExhausted or network error.
            # A transient read failure must NOT be interpreted as proof that the database is uninitialized!
            logger.warning(
                "Unable to verify seed_complete on startup due to Firestore quota/network error. "
                "Bypassing startup seeding to protect database from cascading failure."
            )
        else:
            # is_seeded is False (document exists and value is False, or document does not exist)
            if _is_auto_seed_enabled():
                logger.info("First-time initialization: seeding plans, catalogs, admin, templates, and revisions.")
                try:
                    await seed_plans()
                    await seed_catalogs()
                    await seed_super_admin()
                    await seed_templates(force=True, mark_system_seed_complete=False)
                    await migrate_templates_to_revisions(db)
                    # Mark global database initialization complete ONLY after all required components succeed:
                    await db.collection('system_settings').document("seed_complete").set({
                        "key": "seed_complete",
                        "value": True,
                        "completed_at": now().isoformat(),
                        "components": ["plans", "catalogs", "super_admin", "templates", "revisions"]
                    })
                except Exception as seed_err:
                    logger.error(f"First-time seeding encountered error: {seed_err}")
            else:
                logger.warning(
                    "Database seed_complete is False, but automatic startup seeding is disabled in production "
                    "(TEMPLATE_AUTO_SEED != true). Run explicit seed via POST /api/admin/templates/migrate-seed "
                    "or set TEMPLATE_AUTO_SEED=true."
                )
    except Exception as exc:
        # Startup event hook must NEVER crash the serverless container
        logger.error(f"Non-fatal error in startup initialization hook: {exc}", exc_info=True)


@app.on_event("shutdown")
async def shutdown():
    if db is not None:
        db.close()

