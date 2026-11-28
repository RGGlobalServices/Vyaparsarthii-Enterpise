"""auth, products, suppliers, customers."""
import asyncio
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select, text, update

from conftest import run
from core import db as core_db
from core.app import build_app
from core.clock import now
from core.config import get_settings
from modules.auth.models import OtpCode, Shop, User
from modules.auth.routes import router as auth_router
from modules.billing.models import Bill
from modules.customers.models import Customer
from modules.customers.routes import router as customers_router
from modules.payments.models import Payment
from modules.products.models import Product, ProductVariant
from modules.products.routes import router as products_router
from modules.suppliers.models import Supplier
from modules.suppliers.routes import router as suppliers_router

ROUTERS = (auth_router, products_router, suppliers_router, customers_router)
PHONE = "9876543210"


@pytest.fixture
def api(client_for):
    return client_for(*ROUTERS)


@pytest.fixture
def no_cooldown(monkeypatch):
    monkeypatch.setattr(get_settings(), "OTP_RESEND_SECONDS", 0)


def sql(statement):
    async def _go():
        async with core_db.SessionLocal() as s:
            result = await s.execute(statement)
            # ORM selects have no returns_rows (SQLAlchemy 2.1); only DML without RETURNING reports False
            rows = result.all() if getattr(result, "returns_rows", True) else None
            await s.commit()
            return rows
    return run(_go())


def parallel(calls, headers=None):
    """calls: [(method, url, json)] fired at once."""
    async def _go():
        transport = httpx.ASGITransport(app=build_app(list(ROUTERS)))
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
            return await asyncio.gather(*(c.request(m, u, json=j, headers=headers) for m, u, j in calls))
    return run(_go())


def ok(response, status=200):
    assert response.status_code == status, response.text
    return response.json() if response.content else None


def send(api, phone=PHONE):
    return ok(api.post("/v1/auth/send-otp", json={"phone": phone}))["debug_otp"]


def wrong(code):
    return f"{(int(code) + 1) % 1_000_000:06d}"


def signup(api, code, phone=PHONE):
    return api.post("/v1/auth/verify-otp", json={
        "phone": phone, "otp": code, "name": "Asha", "shop_name": "Asha Stores", "business_type": "kirana"})


def product(api, h, **kw):
    body = {"name": "Item", "track_batches": False} | kw
    return ok(api.post("/v1/products", json=body, headers=h), 201)


# ---------------------------------------------------------------- auth

def test_signup_login_refresh_logout(api, no_cooldown):
    code = send(api, "+91 98765-43210")
    assert sql(select(OtpCode.phone, OtpCode.code_hash))[0].phone == PHONE
    assert sql(select(OtpCode.code_hash))[0].code_hash != code
    # missing shop details: 400 and the OTP is not consumed, no user is created
    ok(api.post("/v1/auth/verify-otp", json={"phone": PHONE, "otp": code}), 400)
    assert sql(select(User.id)) == []
    data = ok(signup(api, code))
    assert data["token_type"] == "bearer" and data["user"]["phone"] == PHONE
    assert [s["business_type"] for s in data["shops"]] == ["kirana"]
    ok(signup(api, code), 400)  # single use

    # every spelling of the number is the same user
    for spelling in ("09876543210", "919876543210", "+919876543210"):
        again = ok(api.post("/v1/auth/verify-otp", json={"phone": spelling, "otp": send(api, spelling)}))
        assert again["user"]["id"] == data["user"]["id"]
    assert len(sql(select(Shop.id))) == 1

    auth = {"Authorization": f"Bearer {data['access_token']}"}
    assert ok(api.get("/v1/auth/me", headers=auth))["shops"][0]["id"] == data["shops"][0]["id"]
    pair = ok(api.post("/v1/auth/refresh", json={"refresh_token": data["refresh_token"]}))
    ok(api.post("/v1/auth/refresh", json={"refresh_token": data["access_token"]}), 401)
    ok(api.get("/v1/auth/me", headers={"Authorization": f"Bearer {data['refresh_token']}"}), 401)
    ok(api.post("/v1/auth/logout", headers=auth), 204)
    ok(api.get("/v1/auth/me", headers=auth), 401)
    ok(api.post("/v1/auth/refresh", json={"refresh_token": pair["refresh_token"]}), 401)


@pytest.mark.parametrize("phone", ["12345", "5876543210", "+09876543210", "98765432101", "abcdefghij"])
def test_bad_phone(api, phone):
    ok(api.post("/v1/auth/send-otp", json={"phone": phone}), 422)


def test_number_starting_91_is_not_truncated(api):
    send(api, "9123456789")
    assert sql(select(OtpCode.phone))[0].phone == "9123456789"


def test_no_sms_provider_stores_nothing(api, monkeypatch):
    monkeypatch.setattr(get_settings(), "OTP_DEBUG", False)
    response = api.post("/v1/auth/send-otp", json={"phone": PHONE})
    assert response.status_code == 503 and "debug_otp" not in response.text
    assert sql(select(OtpCode.phone)) == []


def test_wrong_guesses_persist_and_resend_does_not_reset(api, no_cooldown):
    code = send(api)
    for _ in range(3):
        ok(signup(api, wrong(code)), 400)
    code = send(api)  # resend keeps the 3 wrong guesses
    for _ in range(2):
        ok(signup(api, wrong(code)), 400)
    ok(signup(api, code), 429)  # even the right code is now blocked
    ok(api.post("/v1/auth/send-otp", json={"phone": PHONE}), 429)
    # after a quiet hour the number works again
    sql(update(OtpCode).values(last_sent_at=now() - timedelta(hours=2)))
    ok(signup(api, send(api)))


def test_cooldown_send_cap_and_expiry(api, monkeypatch):
    send(api)
    ok(api.post("/v1/auth/send-otp", json={"phone": PHONE}), 429)  # cooldown
    monkeypatch.setattr(get_settings(), "OTP_RESEND_SECONDS", 0)
    for _ in range(4):
        code = send(api)
    ok(api.post("/v1/auth/send-otp", json={"phone": PHONE}), 429)  # 6th send in the window
    sql(update(OtpCode).values(expires_at=now() - timedelta(seconds=1)))
    ok(signup(api, code), 400)


def test_parallel_guesses_are_capped(api):
    code = send(api)
    body = {"phone": PHONE, "otp": wrong(code)}
    statuses = [r.status_code for r in parallel([("POST", "/v1/auth/verify-otp", body)] * 20)]
    assert sorted(set(statuses)) == [400, 429] and statuses.count(400) == 5
    assert sql(select(OtpCode.attempts))[0].attempts % 1000 == 5


def test_parallel_correct_otp_creates_one_account(api):
    body = {"phone": PHONE, "otp": send(api), "shop_name": "S", "business_type": "shoes"}
    statuses = [r.status_code for r in parallel([("POST", "/v1/auth/verify-otp", body)] * 8)]
    assert statuses.count(200) == 1 and statuses.count(400) == 7
    assert len(sql(select(User.id))) == 1 and len(sql(select(Shop.id))) == 1


def test_parallel_sends_issue_one_code(api):
    statuses = [r.status_code for r in parallel([("POST", "/v1/auth/send-otp", {"phone": PHONE})] * 8)]
    assert statuses.count(200) == 1 and statuses.count(429) == 7


# ---------------------------------------------------------------- products

def test_product_money_defaults_and_update_rules(api, make_tenant):
    h, _ = make_tenant()
    cat = ok(api.post("/v1/categories", json={"name": "Grocery"}, headers=h), 201)
    p = product(api, h, name="Rice", category_id=cat["id"], selling_price=99.9, purchase_price="80",
                gst_rate=5, stock="12.5", barcode="", brand="Tata")
    assert (p["selling_price"], p["purchase_price"], p["stock"], p["barcode"]) == ("99.90", "80.00", "12.500", None)
    product(api, h, barcode="")  # blank barcodes never collide
    ok(api.post("/v1/products", json={"name": "x", "selling_price": 1.005}, headers=h), 422)
    url = f"/v1/products/{p['id']}"
    assert ok(api.put(url, json={"selling_price": "101"}, headers=h))["selling_price"] == "101.00"
    assert ok(api.patch(url, json={"category_id": None}, headers=h))["category_id"] is None
    for bad in ({"stock": 100}, {"name": None}, {"min_stock": None}, {"is_active": False}, {"shop_id": "x"}):
        ok(api.patch(url, json=bad, headers=h), 422)
    assert ok(api.get(url, headers=h))["stock"] == "12.500"
    # kirana defaults to batch tracking, so opening stock is refused; shoes does not
    ok(api.post("/v1/products", json={"name": "Dal", "stock": 5}, headers=h), 400)
    assert ok(api.post("/v1/products", json={"name": "Dal"}, headers=h), 201)["track_batches"] is True
    shoes, _ = make_tenant("9000000002", "shoes")
    assert ok(api.post("/v1/products", json={"name": "Boot", "stock": 5}, headers=shoes), 201)["track_batches"] is False


def test_list_filters_soft_delete_and_category_delete(api, make_tenant):
    h, _ = make_tenant()
    cat = ok(api.post("/v1/categories", json={"name": "C"}, headers=h), 201)
    ok(api.post("/v1/categories", json={"name": "C"}, headers=h), 409)
    a = product(api, h, name="Alpha 100%", sku="SKU-A", brand="Acme", stock=1, min_stock=2, category_id=cat["id"])
    b = product(api, h, name="Beta", stock=10, variants=[], min_stock=2)
    v = product(api, h, name="Gamma", variants=[{"size": "M", "barcode": "VAR-77", "stock": 3}])

    def names(query):
        return [i["name"] for i in ok(api.get(f"/v1/products?{query}", headers=h))["items"]]

    assert names("search=var-77") == ["Gamma"]
    assert names("search=sku-a") == ["Alpha 100%"]
    assert names("search=%25") == ["Alpha 100%"]  # wildcard is literal
    assert names("brand=acme") == names(f"category_id={cat['id']}") == names("low_stock=true") == ["Alpha 100%"]
    ok(api.delete(f"/v1/categories/{cat['id']}", headers=h), 204)
    assert ok(api.get(f"/v1/products/{a['id']}", headers=h))["category_id"] is None
    ok(api.delete(f"/v1/products/{b['id']}", headers=h), 204)
    assert names("") == ["Alpha 100%", "Gamma"] and names("is_active=false") == ["Beta"]
    ok(api.patch(f"/v1/products/{b['id']}/active", json={"is_active": True}, headers=h))
    assert "Beta" in names("")
    assert v["stock"] == "3.000"


def test_variants_barcodes_and_rollback(api, make_tenant):
    h, _ = make_tenant()
    p = product(api, h, name="Shirt", barcode="P-1", variants=[
        {"size": "S", "barcode": "V-S", "stock": "2"}, {"size": "M", "barcode": "V/M", "stock": "3.5"}])
    assert p["has_variants"] and p["stock"] == "5.500"
    for bad in ({"barcode": "V-S"}, {"variants": [{"size": "L", "barcode": "P-1"}]},
                {"barcode": "N", "variants": [{"size": "L", "barcode": "N"}]}):
        ok(api.post("/v1/products", json={"name": "dup", "track_batches": False} | bad, headers=h), 409)
    ok(api.post("/v1/products", json={"name": "x", "track_batches": False, "stock": 1,
                                      "variants": [{"size": "L"}]}, headers=h), 400)
    assert len(sql(select(Product.id))) == 1 and len(sql(select(ProductVariant.id))) == 2

    found = ok(api.get("/v1/products/barcode/V/M", headers=h))
    assert found["variant"]["size"] == "M" and found["product"]["id"] == p["id"]
    assert ok(api.get("/v1/products/barcode/P-1", headers=h))["variant"] is None
    ok(api.get("/v1/products/barcode/nope", headers=h), 404)

    url = f"/v1/products/{p['id']}/variants"
    added = ok(api.post(url, json={"size": "L", "stock": 4}, headers=h), 201)
    assert added["stock"] == "4.000"
    assert ok(api.get(f"/v1/products/{p['id']}", headers=h))["stock"] == "9.500"
    ok(api.post(url, json={"size": "XL", "barcode": "P-1", "stock": 4}, headers=h), 409)
    assert ok(api.get(f"/v1/products/{p['id']}", headers=h))["stock"] == "9.500"
    vurl = f"{url}/{added['id']}"
    ok(api.patch(vurl, json={"stock": 9}, headers=h), 422)
    ok(api.patch(vurl, json={"is_active": False}, headers=h), 409)  # has stock
    ok(api.patch(vurl, json={"size": None}, headers=h), 400)
    ok(api.patch(vurl, json={"barcode": "V-S"}, headers=h), 409)
    assert ok(api.patch(vurl, json={"selling_price": "10.5", "barcode": "V-L"}, headers=h))["selling_price"] == "10.50"
    ok(api.patch(f"/v1/products/{p['id']}", json={"has_variants": False}, headers=h), 409)

    stocked = product(api, h, name="Plain", stock=1)
    ok(api.post(f"/v1/products/{stocked['id']}/variants", json={"size": "S"}, headers=h), 409)
    ok(api.patch(f"/v1/products/{stocked['id']}", json={"track_batches": True}, headers=h), 409)
    ok(api.patch(f"/v1/products/{stocked['id']}", json={"track_batches": False, "name": "P2"}, headers=h))
    empty = product(api, h, name="Empty")
    ok(api.post(f"/v1/products/{empty['id']}/variants", json={"size": "S"}, headers=h), 201)
    assert ok(api.get(f"/v1/products/{empty['id']}", headers=h))["has_variants"] is True


def test_batches_stock_and_fifo(api, make_tenant):
    h, _ = make_tenant("9000000001", "medical")
    p = ok(api.post("/v1/products", json={"name": "Syrup", "purchase_price": "7.25",
                                          "variants": [{"size": "100ml"}, {"size": "200ml"}]}, headers=h), 201)
    ok(api.post("/v1/products", json={"name": "y", "variants": [{"size": "S", "stock": 1}]}, headers=h), 400)
    v1, v2 = (v["id"] for v in p["variants"])
    url = f"/v1/products/{p['id']}/batches"
    ok(api.post(url, json={"batch_number": "A", "quantity": 1}, headers=h), 400)  # needs variant
    ok(api.post(url, json={"batch_number": "A", "quantity": 1, "variant_id": v1, "mfg_date": "2027-01-02",
                           "expiry_date": "2027-01-01"}, headers=h), 422)
    ok(api.post(url, json={"batch_number": "A", "quantity": 0, "variant_id": v1}, headers=h), 422)
    for number, expiry, variant, qty in [("LATE", "2028-01-01", v1, "2"), ("SOON", "2027-01-01", v2, "1.5"),
                                         ("NONE", None, v1, "4")]:
        b = ok(api.post(url, json={"batch_number": number, "expiry_date": expiry, "variant_id": variant,
                                   "quantity": qty}, headers=h), 201)
        assert b["purchase_price"] == "7.25"
    assert [b["batch_number"] for b in ok(api.get(url, headers=h))["items"]] == ["NONE", "SOON", "LATE"]
    got = ok(api.get(f"/v1/products/{p['id']}", headers=h))
    assert got["stock"] == "7.500"
    assert {v["id"]: v["stock"] for v in got["variants"]} == {v1: "6.000", v2: "1.500"}
    ok(api.patch(f"/v1/products/{p['id']}", json={"track_batches": False}, headers=h), 409)
    # variant of another product, and a non-batch product
    other = product(api, h, name="Other")
    ok(api.post(f"/v1/products/{other['id']}/batches",
                json={"batch_number": "B", "quantity": 1, "variant_id": v1}, headers=h), 404)
    ok(api.post(f"/v1/products/{other['id']}/batches", json={"batch_number": "B", "quantity": 1}, headers=h), 400)
    ok(api.patch(f"/v1/products/{other['id']}/variants/{v1}", json={"color": "red"}, headers=h), 404)
    # overflow rolls the batch back
    ok(api.post(url, json={"batch_number": "BIG", "quantity": "999999999", "variant_id": v1}, headers=h), 400)
    assert ok(api.get(url, headers=h))["total"] == 3


def test_concurrent_batches_keep_stock_exact(api, make_tenant):
    h, _ = make_tenant("9000000001", "medical")
    p = ok(api.post("/v1/products", json={"name": "S", "variants": [{"size": "a"}]}, headers=h), 201)
    body = {"batch_number": "B", "quantity": "1.125", "variant_id": p["variants"][0]["id"]}
    responses = parallel([("POST", f"/v1/products/{p['id']}/batches", body)] * 16, h)
    assert [r.status_code for r in responses] == [201] * 16
    assert str(sql(select(Product.stock))[0].stock) == "18.000"
    assert str(sql(select(ProductVariant.stock))[0].stock) == "18.000"
    assert str(sql(text("select sum(quantity) from product_batches"))[0][0]) == "18.000"


def test_concurrent_barcode_claim_across_tables(api, make_tenant):
    h, _ = make_tenant()
    base = {"name": "n", "track_batches": False}
    calls = [("POST", "/v1/products", base | {"barcode": "SAME"}),
             ("POST", "/v1/products", base | {"variants": [{"size": "S", "barcode": "SAME"}]})] * 5
    statuses = [r.status_code for r in parallel(calls, h)]
    assert statuses.count(201) == 1 and statuses.count(409) == 9


# ---------------------------------------------------------------- parties

@pytest.mark.parametrize("path,model,field", [
    ("suppliers", Supplier, "balance"), ("customers", Customer, "udhar_balance")])
def test_party_crud_and_balance_rules(api, make_tenant, path, model, field):
    h, _ = make_tenant()
    base = f"/v1/{path}"
    row = ok(api.post(base, json={"name": "Ravi", "phone": "98", "opening_balance": 150.5}, headers=h), 201)
    assert row[field] == row["opening_balance"] == "150.50"
    zero = ok(api.post(base, json={"name": "Zed"}, headers=h), 201)
    assert zero[field] == "0.00"
    url = f"{base}/{row['id']}"
    ok(api.post(base, json={"name": "n", "opening_balance": -1}, headers=h), 422)
    ok(api.post(base, json={"name": "n", field: 5}, headers=h), 422)
    for bad in ({field: 0}, {"opening_balance": 0}, {"name": None}, {"is_active": False}):
        ok(api.patch(url, json=bad, headers=h), 422)
    assert ok(api.put(url, json={"address": "Pune"}, headers=h))["name"] == "Ravi"
    assert ok(api.patch(url, json={"phone": None}, headers=h))["phone"] is None
    assert ok(api.get(f"{base}?search=rav", headers=h))["total"] == 1
    ok(api.delete(url, headers=h), 409)
    sql(update(model).where(model.id == row["id"]).values({field: -5}))
    ok(api.delete(url, headers=h), 409)  # credit counts as a balance too
    ok(api.delete(f"{base}/{zero['id']}", headers=h), 204)
    assert [i["name"] for i in ok(api.get(base, headers=h))["items"]] == ["Ravi"]
    assert [i["name"] for i in ok(api.get(f"{base}?is_active=false", headers=h))["items"]] == ["Zed"]


@pytest.mark.parametrize("path,model,field", [
    ("suppliers", Supplier, "balance"), ("customers", Customer, "udhar_balance")])
def test_delete_waits_for_a_concurrent_balance_change(api, make_tenant, path, model, field):
    h, _ = make_tenant()
    row = ok(api.post(f"/v1/{path}", json={"name": "R"}, headers=h), 201)

    async def race():
        transport = httpx.ASGITransport(app=build_app(list(ROUTERS)))
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
            async with core_db.SessionLocal() as s:
                await s.execute(update(model).where(model.id == row["id"]).values({field: 10}))
                deletion = asyncio.create_task(c.delete(f"/v1/{path}/{row['id']}", headers=h))
                await asyncio.sleep(0.5)
                assert not deletion.done()
                await s.commit()
            return await deletion

    assert run(race()).status_code == 409
    assert sql(select(model.is_active))[0].is_active is True


def test_customer_transactions(api, make_tenant):
    h, shop = make_tenant()
    c = ok(api.post("/v1/customers", json={"name": "C", "opening_balance": 20}, headers=h), 201)
    other = ok(api.post("/v1/customers", json={"name": "D"}, headers=h), 201)
    t0 = now() - timedelta(days=3)

    async def seed():
        async with core_db.SessionLocal() as s:
            def bill(number, customer, at, status):
                return Bill(shop_id=shop, bill_number=number, customer_id=customer, billed_at=at, status=status,
                            subtotal=100, taxable_amount=100, grand_total=100, amount_paid=40, amount_due=60)
            s.add_all([
                bill("B-2", c["id"], t0 + timedelta(days=2), "cancelled"),
                bill("B-1", c["id"], t0, "completed"),
                bill("B-X", other["id"], t0, "completed"),
                Payment(shop_id=shop, customer_id=c["id"], amount=25, mode="upi", reference="UTR1",
                        received_at=t0 + timedelta(days=1)),
            ])
            await s.commit()
    run(seed())

    url = f"/v1/customers/{c['id']}/transactions"
    data = ok(api.get(url, headers=h))
    assert (data["opening_balance"], data["udhar_balance"], data["total"]) == ("20.00", "20.00", 3)
    assert [(i["type"], i["reference"], i["amount"], i["amount_due"], i["status"], i["payment_mode"])
            for i in data["items"]] == [
        ("bill", "B-1", "100.00", "60.00", "completed", None),
        ("payment", "UTR1", "25.00", None, None, "upi"),
        ("bill", "B-2", "100.00", "60.00", "cancelled", None),
    ]
    assert [i["reference"] for i in ok(api.get(f"{url}?page=2&page_size=2", headers=h))["items"]] == ["B-2"]


# ---------------------------------------------------------------- tenant isolation

def test_cross_tenant_access_is_refused(api, make_tenant):
    a, shop_a = make_tenant("9000000001")
    b, _ = make_tenant("9000000002")
    cat = ok(api.post("/v1/categories", json={"name": "C"}, headers=a), 201)
    p = product(api, a, barcode="A-1", variants=[{"size": "S", "barcode": "A-V"}])
    batched = ok(api.post("/v1/products", json={"name": "B"}, headers=a), 201)
    sup = ok(api.post("/v1/suppliers", json={"name": "S"}, headers=a), 201)
    cus = ok(api.post("/v1/customers", json={"name": "C"}, headers=a), 201)
    vid = p["variants"][0]["id"]
    attempts = [
        ("get", f"/v1/categories/{cat['id']}", None), ("put", f"/v1/categories/{cat['id']}", {"name": "h"}),
        ("delete", f"/v1/categories/{cat['id']}", None),
        ("get", f"/v1/products/{p['id']}", None), ("patch", f"/v1/products/{p['id']}", {"name": "h"}),
        ("delete", f"/v1/products/{p['id']}", None),
        ("patch", f"/v1/products/{p['id']}/active", {"is_active": False}),
        ("post", f"/v1/products/{p['id']}/variants", {"size": "h"}),
        ("patch", f"/v1/products/{p['id']}/variants/{vid}", {"size": "h"}),
        ("get", f"/v1/products/{batched['id']}/batches", None),
        ("post", f"/v1/products/{batched['id']}/batches", {"batch_number": "h", "quantity": 1}),
        ("get", "/v1/products/barcode/A-1", None), ("get", "/v1/products/barcode/A-V", None),
        ("post", "/v1/products", {"name": "h", "category_id": cat["id"]}),
        ("get", f"/v1/customers/{cus['id']}/transactions", None),
    ]
    for kind, row in (("suppliers", sup), ("customers", cus)):
        url = f"/v1/{kind}/{row['id']}"
        attempts += [("get", url, None), ("patch", url, {"name": "h"}), ("delete", url, None)]
    for method, url, body in attempts:
        response = api.request(method, url, json=body, headers=b)
        assert response.status_code == 404, (method, url, response.text)
    for url in ("/v1/categories", "/v1/products", "/v1/suppliers", "/v1/customers"):
        assert ok(api.get(url, headers=b))["total"] == 0
    assert ok(api.get("/v1/products?search=A-V", headers=b))["total"] == 0
    # B's own product cannot reach into A's variant or category
    mine = product(api, b, barcode="A-1")  # barcodes are unique per shop only
    ok(api.patch(f"/v1/products/{mine['id']}", json={"category_id": cat["id"]}, headers=b), 404)
    ok(api.patch(f"/v1/products/{mine['id']}/variants/{vid}", json={"size": "h"}, headers=b), 404)
    # borrowing A's shop id is refused, and no token means 401
    ok(api.get("/v1/products", headers=b | {"X-Shop-ID": shop_a}), 403)
    for url in ("/v1/categories", "/v1/products", "/v1/suppliers", "/v1/customers", "/v1/auth/me"):
        ok(api.get(url), 401)
    assert ok(api.get(f"/v1/products/{p['id']}", headers=a))["name"] == "Item"
