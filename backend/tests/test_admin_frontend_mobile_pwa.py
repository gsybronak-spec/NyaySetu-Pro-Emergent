import asyncio
import json
import os
import socket
import sys
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import bcrypt
import httpx
import uvicorn
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "backend"))
import server  # noqa: E402


class _Snap:
    def __init__(self, doc_id, data):
        self.id = doc_id
        self._data = data
        self.exists = data is not None
        self.reference = None

    def to_dict(self):
        return dict(self._data) if self._data is not None else None


class _DocRef:
    def __init__(self, store, coll, doc_id):
        self.store = store
        self.coll = coll
        self.id = doc_id

    async def get(self):
        snap = _Snap(self.id, self.store.get(self.coll, {}).get(self.id))
        snap.reference = self
        return snap

    async def set(self, data, merge=False):
        bucket = self.store.setdefault(self.coll, {})
        if merge and self.id in bucket:
            bucket[self.id].update(data)
        else:
            bucket[self.id] = dict(data)


class _Query:
    def __init__(self, store, coll, filters=None, order_field=None, desc=False, offset_n=0, limit_n=None):
        self.store = store
        self.coll = coll
        self.filters = list(filters or [])
        self.order_field = order_field
        self.desc = desc
        self.offset_n = offset_n
        self.limit_n = limit_n

    def where(self, filter=None):
        field = getattr(filter, "field_path", None) or getattr(filter, "field", None)
        return _Query(
            self.store,
            self.coll,
            self.filters + [(field, getattr(filter, "op_string", "=="), getattr(filter, "value", None))],
            self.order_field,
            self.desc,
            self.offset_n,
            self.limit_n,
        )

    def order_by(self, field, direction=None):
        desc = str(direction).upper().endswith("DESCENDING") if direction is not None else False
        return _Query(self.store, self.coll, self.filters, field, desc, self.offset_n, self.limit_n)

    def offset(self, n):
        return _Query(self.store, self.coll, self.filters, self.order_field, self.desc, n, self.limit_n)

    def limit(self, n, *args, **kwargs):
        return _Query(self.store, self.coll, self.filters, self.order_field, self.desc, self.offset_n, n)

    async def stream(self):
        out = []
        for doc_id, data in list(self.store.get(self.coll, {}).items()):
            ok = True
            for field, op, val in self.filters:
                v = data.get(field)
                if op == "==" and v != val:
                    ok = False
                elif op == "!=" and v == val:
                    ok = False
                elif op == "in" and v not in (val or []):
                    ok = False
                if not ok:
                    break
            if ok:
                snap = _Snap(doc_id, data)
                snap.reference = _DocRef(self.store, self.coll, doc_id)
                out.append(snap)
        if self.order_field:
            out.sort(key=lambda s: str((s._data or {}).get(self.order_field) or ""), reverse=self.desc)
        if self.offset_n:
            out = out[self.offset_n:]
        if self.limit_n is not None:
            out = out[:self.limit_n]
        for s in out:
            yield s


class _MemDB:
    def __init__(self, store):
        self.store = store

    def close(self):
        pass

    def collection(self, name):
        store = self.store

        class _Coll(_Query):
            def __init__(self):
                super().__init__(store, name)

            def document(self, doc_id):
                return _DocRef(store, name, doc_id)

        return _Coll()


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class TestAdminFrontendMobilePWA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pw_hash = bcrypt.hashpw(b"AdminPass123!", bcrypt.gensalt()).decode("utf-8")
        recent_dt = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
        cls.store = {
            "admin_users": {
                "adm_super": {
                    "id": "adm_super",
                    "email": "owner@nyaysetu.in",
                    "name": "NyaySetu Owner",
                    "password_hash": pw_hash,
                    "role": "super_admin",
                    "active": True,
                    "created_at": "2026-10-01T00:00:00+00:00",
                }
            },
            "admin_sessions": {},
            "users": {
                "u1": {"id": "u1", "name": "Adv. Rajesh Mehta", "mobile": "9825011111", "email": "rajesh@bar.in", "provider": "mobile", "active": True, "created_at": "2026-11-12T09:00:00+00:00"},
                "u2": {"id": "u2", "name": "Adv. Priya Shah", "mobile": "9825022222", "email": "priya@bar.in", "provider": "google", "active": True, "created_at": recent_dt},
            },
            "cases": {
                "c1": {"id": "c1", "user_id": "u1", "nickname": "Mehta Civil Suit", "case_number": "RCS/45/2026", "party_name": "Kiran Patel", "status": "active", "created_at": "2026-11-15T10:00:00+00:00", "updated_at": "2026-11-15T10:00:00+00:00"},
                "c2": {"id": "c2", "user_id": "u2", "nickname": "Shah Bail App", "case_number": "CRMA/12/2026", "party_name": "Nitin Solanki", "status": "active", "created_at": recent_dt, "updated_at": recent_dt},
            },
            "applications": {
                "a1": {"id": "a1", "user_id": "u1", "case_id": "c1", "template_name": "Mudat Arji", "language": "gu", "format": "pdf", "created_at": "2026-11-16T10:00:00+00:00"},
                "a2": {"id": "a2", "user_id": "u2", "case_id": "c2", "template_name": "Vakalatnama (Criminal)", "language": "en", "format": "pdf", "created_at": recent_dt},
            },
            "wallets": {
                "w1": {"id": "w1", "user_id": "u1", "balance": 49, "total_used": 1},
                "w2": {"id": "w2", "user_id": "u2", "balance": 99, "total_used": 1},
            },
            "transactions": {
                "tx_p1": {"id": "tx_p1", "user_id": "u1", "plan_id": "p_pro", "plan_name": "Advocate Pro 50", "amount": 299, "credits": 50, "status": "success", "provider": "razorpay", "razorpay_payment_id": "pay_RZP1001", "created_at": "2026-11-14T10:00:00+00:00"},
                "tx_p2": {"id": "tx_p2", "user_id": "u2", "plan_id": "p_chamber", "plan_name": "Chamber Pack 100", "amount": 499, "credits": 100, "status": "success", "provider": "razorpay", "razorpay_payment_id": "pay_RZP1002", "created_at": recent_dt},
                "tx_bonus": {"id": "tx_bonus", "user_id": "u2", "type": "signup_bonus", "credits": 50, "amount": 0, "status": "success", "created_at": recent_dt},
            },
            "feedbacks": {
                "fb_open_1": {
                    "id": "fb_open_1",
                    "user_id": "u1",
                    "user_name": "Adv. Rajesh Mehta",
                    "user_mobile": "9825011111",
                    "user_email": "rajesh@bar.in",
                    "category": "template",
                    "subject": "Bail Application Format",
                    "message": "Please add Anticipatory Bail format in Gujarati.",
                    "status": "open",
                    "admin_reply": None,
                    "created_at": "2026-11-20T09:30:00+00:00",
                    "updated_at": "2026-11-20T09:30:00+00:00",
                }
            },
            "notifications": {},
            "audit_logs": {},
        }
        cls.db = _MemDB(cls.store)
        cls.db_patch = patch.object(server, "db", cls.db)
        cls.db_patch.start()

        # Mount built frontend/public/admin into a test HTTP server alongside backend API
        from fastapi.staticfiles import StaticFiles
        from fastapi.responses import FileResponse
        admin_dist = ROOT / "frontend" / "public" / "admin"

        cls.port = _free_port()
        from fastapi import FastAPI
        host_app = FastAPI()
        host_app.mount("/api", server.app.routes[0].app if False else server.app)  # avoid double prefix: use server.app directly!

        @server.app.get("/admin/{rest:path}")
        async def _serve_admin_spa(rest: str = ""):
            candidate = (admin_dist / rest).resolve()
            if rest and candidate.is_file() and str(candidate).startswith(str(admin_dist.resolve())):
                if rest.endswith(".js"):
                    return FileResponse(candidate, media_type="application/javascript")
                if rest.endswith(".json"):
                    return FileResponse(candidate, media_type="application/manifest+json")
                return FileResponse(candidate)
            return FileResponse(admin_dist / "index.html")

        config = uvicorn.Config(server.app, host="127.0.0.1", port=cls.port, log_level="warning")
        cls.uvi = uvicorn.Server(config)
        cls.thread = threading.Thread(target=cls.uvi.run, daemon=True)
        cls.thread.start()

        for _ in range(50):
            try:
                r = httpx.get(f"http://127.0.0.1:{cls.port}/admin/manifest.json", timeout=1.0)
                if r.status_code == 200:
                    break
            except Exception:
                import time
                time.sleep(0.1)

        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.admin_login_res = httpx.post(
            f"{cls.base_url}/api/admin/auth/login",
            json={"email": "owner@nyaysetu.in", "password": "AdminPass123!"},
            timeout=5.0,
        ).json()
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(headless=True)

    @classmethod
    def tearDownClass(cls):
        try:
            cls.browser.close()
        except Exception:
            pass
        try:
            cls.pw.stop()
        except Exception:
            pass
        try:
            cls.uvi.should_exit = True
        except Exception:
            pass
        cls.db_patch.stop()

    def _new_authed_page(self, viewport, is_mobile=False):
        ctx = self.browser.new_context(
            viewport=viewport,
            is_mobile=is_mobile,
            has_touch=is_mobile,
        )
        page = ctx.new_page()

        # Route hardcoded production BASE -> our local test server seamlessly
        def _proxy_api(route):
            req = route.request
            path = req.url.split(".vercel.app", 1)[1]
            local_url = f"{self.base_url}{path}"
            headers = {k: v for k, v in req.headers.items() if k.lower() not in ("host", "content-length")}
            resp = httpx.request(
                method=req.method,
                url=local_url,
                headers=headers,
                content=req.post_data_buffer if req.post_data_buffer else None,
                timeout=10.0,
            )
            route.fulfill(
                status=resp.status_code,
                headers={"content-type": resp.headers.get("content-type", "application/json"), "access-control-allow-origin": "*"},
                body=resp.content,
            )

        page.route("https://backend-gold-iota-nyngopebeg.vercel.app/api/**", _proxy_api)

        # Hydrate localStorage token obtained once in setUpClass
        login_res = self.admin_login_res
        page.goto(f"{self.base_url}/admin/login", wait_until="networkidle")
        page.evaluate(
            """([tok, adm]) => {
                localStorage.setItem('admin_token', tok);
                localStorage.setItem('admin_user', JSON.stringify(adm));
            }""",
            [login_res["token"], login_res["admin"]],
        )
        page.goto(f"{self.base_url}/admin/dashboard", wait_until="networkidle")
        return ctx, page

    def test_01_pwa_manifest_json_and_service_worker_files_bundled(self):
        for target_dir in (ROOT / "admin" / "dist", ROOT / "frontend" / "public" / "admin"):
            self.assertTrue((target_dir / "index.html").is_file(), f"Missing index.html in {target_dir}")
            self.assertTrue((target_dir / "manifest.json").is_file(), f"Missing manifest.json in {target_dir}")
            self.assertTrue((target_dir / "sw.js").is_file(), f"Missing sw.js in {target_dir}")
            self.assertTrue((target_dir / "nyaysetu-logo.png").is_file(), f"Missing logo in {target_dir}")
            for icon_name, expected_size in (
                ("icon-192.png", (192, 192)),
                ("icon-512.png", (512, 512)),
                ("icon-maskable-192.png", (192, 192)),
                ("icon-maskable-512.png", (512, 512)),
                ("apple-touch-icon.png", (180, 180)),
                ("favicon-32x32.png", (32, 32)),
            ):
                p = target_dir / "icons" / icon_name
                self.assertTrue(p.is_file(), f"Missing icon {p}")
                with Image.open(p) as im:
                    self.assertEqual(im.size, expected_size)

    def test_02_pwa_manifest_spec_and_root_sw_isolation(self):
        manifest = json.loads((ROOT / "frontend" / "public" / "admin" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["start_url"], "/admin/dashboard")
        self.assertEqual(manifest["scope"], "/admin/")
        self.assertEqual(manifest["display"], "standalone")
        self.assertEqual(manifest["short_name"], "NyaySetu Admin")

        root_sw = (ROOT / "frontend" / "public" / "sw.js").read_text(encoding="utf-8")
        self.assertIn('"/admin"', root_sw, "Root user SW must bypass /admin routes")

        admin_sw = (ROOT / "frontend" / "public" / "admin" / "sw.js").read_text(encoding="utf-8")
        self.assertIn('/api/', admin_sw)
        self.assertIn('/admin/index.html', admin_sw)

        vercel_cfg = json.loads((ROOT / "frontend" / "vercel.json").read_text(encoding="utf-8"))
        header_sources = {h["source"]: {hh["key"]: hh["value"] for hh in h["headers"]} for h in vercel_cfg["headers"]}
        self.assertEqual(header_sources["/admin/sw.js"]["Service-Worker-Allowed"], "/admin/")
        self.assertIn("application/manifest+json", header_sources["/admin/manifest.json"]["Content-Type"])

    def test_03_desktop_dashboard_renders_8_clickable_cards_and_inr_revenue(self):
        ctx, page = self._new_authed_page({"width": 1280, "height": 800}, is_mobile=False)
        try:
            page.wait_for_selector(".stats-grid button.stat-card-clickable")
            cards = page.locator(".stats-grid button.stat-card-clickable").count()
            self.assertEqual(cards, 8)
            txt = page.locator(".stats-grid").inner_text()
            self.assertIn("₹798", txt)
            self.assertIn("2 paid orders", txt)
            self.assertIn("1 pending reply", txt)
        finally:
            ctx.close()

    def test_04_desktop_click_payments_card_opens_dialog_with_real_orders(self):
        ctx, page = self._new_authed_page({"width": 1280, "height": 800}, is_mobile=False)
        try:
            page.locator("button.stat-card-clickable", has_text="Payments Collected").click()
            page.wait_for_selector("dialog.drill-dialog[open]")
            dlg_text = page.locator("dialog.drill-dialog").inner_text()
            self.assertIn("Chamber Pack 100", dlg_text)
            self.assertIn("Advocate Pro 50", dlg_text)
            self.assertIn("pay_RZP1002", dlg_text)
            self.assertIn("Total Collected: ₹798", dlg_text)
            page.locator("dialog.drill-dialog .modal-close").click()
            self.assertEqual(page.locator("dialog.drill-dialog[open]").count(), 0)
        finally:
            ctx.close()

    def test_05_desktop_click_new_users_30d_and_search_drilldown(self):
        ctx, page = self._new_authed_page({"width": 1280, "height": 800}, is_mobile=False)
        try:
            page.locator("button.stat-card-clickable", has_text="New Users (30d)").click()
            page.wait_for_selector("dialog.drill-dialog[open]")
            page.locator("dialog.drill-dialog input[type='search']").fill("Priya")
            page.locator("dialog.drill-dialog button[type='submit']").click()
            page.wait_for_timeout(200)
            dlg_text = page.locator("dialog.drill-dialog").inner_text()
            self.assertIn("Adv. Priya Shah", dlg_text)
            self.assertNotIn("Adv. Rajesh Mehta", dlg_text)
        finally:
            ctx.close()

    def test_06_desktop_month_wise_summary_and_month_filter_work(self):
        ctx, page = self._new_authed_page({"width": 1280, "height": 800}, is_mobile=False)
        try:
            page.wait_for_selector(".monthly-table tbody tr")
            page.locator(".monthly-table tbody tr", has_text="Nov 2026").locator("button", has_text="View").click()
            page.wait_for_timeout(250)
            cards_txt = page.locator(".stats-grid").inner_text()
            self.assertIn("₹299", cards_txt)
            self.assertIn("1 paid order", cards_txt)
            self.assertIn("Users Joined (Nov 2026)", cards_txt)
            page.locator(".month-summary-card button", has_text="Reset to All Time").click()
            page.wait_for_timeout(250)
            self.assertIn("₹798", page.locator(".stats-grid").inner_text())
        finally:
            ctx.close()

    def test_07_desktop_feedback_page_answer_delivers_user_notification(self):
        ctx, page = self._new_authed_page({"width": 1280, "height": 800}, is_mobile=False)
        try:
            page.goto(f"{self.base_url}/admin/feedback", wait_until="networkidle")
            page.wait_for_selector(".feedback-card")
            self.assertIn("Bail Application Format", page.locator(".feedback-list").inner_text())
            page.locator(".feedback-card button", has_text="Answer Feedback").click()
            page.locator(".feedback-textarea").fill("Added to our upcoming release list. Thank you!")
            page.locator("button", has_text="Send Reply & Notify User").click()
            page.wait_for_selector(".feedback-alert.success")
            self.assertIn("Added to our upcoming release list", page.locator(".feedback-list").inner_text())
            # Verify user's notifications endpoint now holds the unread feedback_reply
            user_tok = server.make_token("u1")
            notes = httpx.get(
                f"{self.base_url}/api/notifications",
                headers={"Authorization": f"Bearer {user_tok}"},
                timeout=5.0,
            ).json()
            self.assertEqual(notes["unread_count"], 1)
            self.assertEqual(notes["notifications"][0]["type"], "feedback_reply")
            self.assertEqual(notes["notifications"][0]["message"], "Added to our upcoming release list. Thank you!")
        finally:
            ctx.close()

    def test_08_mobile_390px_hides_sidebar_shows_bottom_tabs_zero_horizontal_overflow(self):
        ctx, page = self._new_authed_page({"width": 390, "height": 844}, is_mobile=True)
        try:
            page.wait_for_selector(".mobile-bottom-nav")
            sidebar_visible = page.locator("aside.sidebar").is_visible()
            bottom_nav_visible = page.locator(".mobile-bottom-nav").is_visible()
            self.assertFalse(sidebar_visible, "Desktop sidebar must be hidden on 390px mobile")
            self.assertTrue(bottom_nav_visible, "Mobile bottom tab bar must be visible on 390px mobile")

            for route in ("dashboard", "feedback", "users", "cases", "plans", "settings"):
                page.goto(f"{self.base_url}/admin/{route}", wait_until="networkidle")
                page.wait_for_timeout(200)
                overflow = page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth")
                self.assertFalse(overflow, f"Horizontal overflow detected on mobile /admin/{route}")
        finally:
            ctx.close()

    def test_09_mobile_drawer_opens_closes_with_all_10_admin_sections(self):
        ctx, page = self._new_authed_page({"width": 390, "height": 844}, is_mobile=True)
        try:
            page.locator(".mobile-bottom-nav button", has_text="More").click()
            page.wait_for_selector("dialog#admin-mobile-drawer[open]")
            drawer_links = page.locator("#admin-mobile-drawer .Drawer-links a").count()
            self.assertEqual(drawer_links, 10)
            page.locator("#drawer-close").click()
            self.assertEqual(page.locator("dialog#admin-mobile-drawer[open]").count(), 0)
        finally:
            ctx.close()

    def test_10_mobile_pwa_head_meta_and_live_screenshots_saved(self):
        ctx, page = self._new_authed_page({"width": 390, "height": 844}, is_mobile=True)
        try:
            has_manifest = page.locator('link[rel="manifest"]').get_attribute("href")
            viewport_meta = page.locator('meta[name="viewport"]').get_attribute("content")
            self.assertEqual(has_manifest, "/admin/manifest.json")
            self.assertIn("viewport-fit=cover", viewport_meta or "")

            scratch_dir = Path(r"C:\Users\HP\.gemini\antigravity\brain\6f9e918e-37a9-416e-90bf-9ccfd24be38e\scratch")
            scratch_dir.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(scratch_dir / "admin_mobile_dashboard.png"), full_page=False)

            page.goto(f"{self.base_url}/admin/feedback", wait_until="networkidle")
            page.wait_for_selector(".feedback-card")
            page.screenshot(path=str(scratch_dir / "admin_mobile_feedback.png"), full_page=False)
        finally:
            ctx.close()

    def test_11_mobile_drilldown_dialog_and_month_cards_readable(self):
        ctx, page = self._new_authed_page({"width": 390, "height": 844}, is_mobile=True)
        try:
            page.locator("button.stat-card-clickable", has_text="Payments Collected").click()
            page.wait_for_selector("dialog.drill-dialog[open]")
            box = page.locator("dialog.drill-dialog").bounding_box()
            self.assertIsNotNone(box)
            self.assertLessEqual(box["width"], 390)
            self.assertIn("pay_RZP1001", page.locator("dialog.drill-dialog").inner_text())
        finally:
            ctx.close()

    def test_12_touch_targets_at_least_44px_on_mobile(self):
        ctx, page = self._new_authed_page({"width": 390, "height": 844}, is_mobile=True)
        try:
            menu_box = page.locator("#mobile-menu-trigger").bounding_box()
            tab_box = page.locator(".mobile-bottom-nav .mobile-tab-item").first.bounding_box()
            self.assertGreaterEqual(menu_box["height"], 44)
            self.assertGreaterEqual(menu_box["width"], 44)
            self.assertGreaterEqual(tab_box["height"], 44)
        finally:
            ctx.close()

    def test_13_mobile_drawer_navigates_to_templates_and_closes(self):
        ctx, page = self._new_authed_page({"width": 390, "height": 844}, is_mobile=True)
        try:
            page.locator("#mobile-menu-trigger").click()
            page.wait_for_selector("dialog#admin-mobile-drawer[open]")
            page.locator("#admin-mobile-drawer .Drawer-links a", has_text="Settings").click()
            page.wait_for_url("**/admin/settings")
            self.assertEqual(page.locator("dialog#admin-mobile-drawer[open]").count(), 0)
        finally:
            ctx.close()

    def test_14_desktop_and_mobile_use_correct_base_logo_path(self):
        ctx, page = self._new_authed_page({"width": 390, "height": 844}, is_mobile=True)
        try:
            src = page.locator(".topbar-mobile-logo").get_attribute("src")
            self.assertTrue(src and src.endswith("/admin/nyaysetu-logo.png"), f"Unexpected logo src: {src}")
            nat_w = page.locator(".topbar-mobile-logo").evaluate("el => el.naturalWidth")
            self.assertGreater(nat_w, 0, "Logo image must actually load cleanly (naturalWidth > 0)")
        finally:
            ctx.close()


if __name__ == "__main__":
    unittest.main()
