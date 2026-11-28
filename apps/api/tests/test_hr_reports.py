"""staff, attendance, salary, advances, reports, dashboard."""
import asyncio
from datetime import date, timedelta

import httpx
import pytest
from sqlalchemy import select, text, update

from conftest import run
from core import db as core_db
from core.app import build_app
from core.clock import IST, day_bounds, today
from modules.advances.routes import router as advances_router
from modules.attendance.routes import router as attendance_router
from modules.auth.models import Shop
from modules.billing.models import Bill
from modules.billing.routes import router as billing_router
from modules.customers.routes import router as customers_router
from modules.dashboard.routes import router as dashboard_router
from modules.expenses.routes import router as expenses_router
from modules.payments.routes import router as payments_router
from modules.products.routes import router as products_router
from modules.purchases.routes import router as purchases_router
from modules.reports.routes import router as reports_router
from modules.salary.routes import router as salary_router
from modules.staff.routes import router as staff_router
from modules.suppliers.routes import router as suppliers_router

ROUTERS = (
    staff_router, attendance_router, salary_router, advances_router, reports_router, dashboard_router,
    products_router, customers_router, suppliers_router, billing_router, purchases_router,
    payments_router, expenses_router,
)
TODAY = today()
LAST = TODAY.replace(day=1) - timedelta(days=1)  # a fully past month
PERIOD = {"month": LAST.month, "year": LAST.year}
RANGE = {"from": TODAY.isoformat(), "to": TODAY.isoformat()}


@pytest.fixture
def api(client_for):
    return client_for(*ROUTERS)


def ok(response, status=200):
    assert response.status_code == status, response.text
    return response.json() if response.content else None


def scalar(statement):
    async def _go():
        async with core_db.SessionLocal() as s:
            return (await s.execute(statement)).scalar_one()
    return run(_go())


def execute(statement):
    async def _go():
        async with core_db.SessionLocal() as s:
            await s.execute(statement)
            await s.commit()
    run(_go())


def cash(shop_id):
    return str(scalar(select(Shop.cash_balance).where(Shop.id == shop_id)))


def entries():
    return scalar(text("select count(*) from cashbook_entries"))


def parallel(calls, headers):
    """calls: [(method, url, json)] fired at once."""
    async def _go():
        transport = httpx.ASGITransport(app=build_app(list(ROUTERS)))
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
            return await asyncio.gather(*(c.request(m, u, json=j, headers=headers) for m, u, j in calls))
    return run(_go())


def staff(api, h, **kw):
    body = {"name": "Ravi", "role": "cashier", "salary_type": "daily", "daily_rate": "500",
            "joining_date": "2020-01-01"} | kw
    return ok(api.post("/v1/staff", json=body, headers=h), 201)


def mark(api, h, staff_id, day, status="present", **kw):
    body = {"staff_id": staff_id, "date": date(LAST.year, LAST.month, day).isoformat(), "status": status}
    return ok(api.post("/v1/attendance", json=body | kw, headers=h), 201)


def advance(api, h, staff_id, amount, mode="cash", day=None):
    return ok(api.post("/v1/advances", json={
        "staff_id": staff_id, "amount": amount, "payment_mode": mode,
        "date": (day or LAST).isoformat()}, headers=h), 201)


def generate(api, h, staff_id, status=201, **kw):
    return ok(api.post(f"/v1/salary/generate/{staff_id}", json=PERIOD | kw, headers=h), status)


def pay(api, h, record_id, mode="cash", status=200):
    return ok(api.put(f"/v1/salary/{record_id}/mark-paid", json={"payment_mode": mode}, headers=h), status)


# staff and attendance

def test_staff_rules(api, make_tenant):
    h, _ = make_tenant()
    base = {"name": "A", "role": "helper", "joining_date": "2024-01-01"}
    ok(api.post("/v1/staff", json=base | {"salary_type": "monthly"}, headers=h), 400)
    ok(api.post("/v1/staff", json=base | {"salary_type": "daily", "daily_rate": 1, "shop_id": "x"},
                headers=h), 422)
    s = staff(api, h)
    url = f"/v1/staff/{s['id']}"
    ok(api.put(url, json={"name": None}, headers=h), 422)
    ok(api.put(url, json={"salary_type": "hourly"}, headers=h), 400)
    assert ok(api.get(url, headers=h))["salary_type"] == "daily"  # rolled back
    mark(api, h, s["id"], 1)
    ok(api.put(url, json={"joining_date": TODAY.isoformat()}, headers=h), 400)
    ok(api.delete(url, headers=h), 204)
    assert ok(api.get("/v1/staff?is_active=true", headers=h))["total"] == 0
    assert ok(api.get("/v1/staff?is_active=false", headers=h))["total"] == 1


def test_attendance_upsert_and_rules(api, make_tenant):
    h, _ = make_tenant()
    s = staff(api, h, joining_date=date(LAST.year, LAST.month, 2).isoformat())
    first = mark(api, h, s["id"], 3, check_in="09:00", notes="n")
    again = mark(api, h, s["id"], 3, "absent")
    assert again["id"] == first["id"] and again["check_in"] is None and again["notes"] is None
    mark(api, h, s["id"], 4, "leave")
    month = ok(api.get(f"/v1/attendance/staff/{s['id']}/month", params=PERIOD, headers=h))
    assert (month["present"], month["absent"], month["leave"], len(month["records"])) == (0, 1, 1, 2)
    for bad in (date(LAST.year, LAST.month, 1), TODAY + timedelta(days=1)):
        ok(api.post("/v1/attendance", json={"staff_id": s["id"], "date": bad.isoformat(),
                                            "status": "present"}, headers=h), 400)
    url = f"/v1/attendance/{first['id']}"
    ok(api.put(url, json={"check_in": "09:00", "check_out": "09:00"}, headers=h), 400)
    ok(api.put(url, json={"status": None}, headers=h), 422)
    assert ok(api.put(url, json={"status": "present"}, headers=h))["status"] == "present"
    assert ok(api.get("/v1/attendance", params=PERIOD, headers=h))["total"] == 2
    ok(api.get("/v1/attendance?month=1", headers=h), 400)


# salary and advances

@pytest.mark.parametrize("kind, field, rate, gross", [
    ("monthly", "monthly_salary", "26000", "3000.00"),  # 2 present + 1 leave = 3 of 26 days
    ("daily", "daily_rate", "333.33", "999.99"),
    ("hourly", "hourly_rate", "100", "1650.00"),  # 8.5h day shift + 8h overnight; leave adds no hours
])
def test_salary_math(api, make_tenant, kind, field, rate, gross):
    h, _ = make_tenant()
    s = staff(api, h, **{"salary_type": kind, "daily_rate": None, field: rate})
    assert s[field] == f"{float(rate):.2f}"
    mark(api, h, s["id"], 1, check_in="09:00", check_out="17:30")
    mark(api, h, s["id"], 2, check_in="22:00", check_out="06:00")
    mark(api, h, s["id"], 3, "leave")
    mark(api, h, s["id"], 4, "absent")
    record = generate(api, h, s["id"])
    assert (record["gross_salary"], record["net_salary"], record["days_worked"]) == (gross, gross, "3.0")


def test_hourly_needs_times_and_bad_input_rolls_back(api, make_tenant):
    h, _ = make_tenant()
    s = staff(api, h, salary_type="hourly", hourly_rate="100")
    mark(api, h, s["id"], 1, check_in="09:00")
    generate(api, h, s["id"], 400)
    d = staff(api, h)
    mark(api, h, d["id"], 1)
    generate(api, h, d["id"], 400, deductions="500.01")
    ok(api.post(f"/v1/salary/generate/{d['id']}", json={"month": 12, "year": TODAY.year + 1}, headers=h), 400)
    assert ok(api.get("/v1/salary", headers=h))["total"] == 0


def test_salary_recovers_advances_oldest_first_and_moves_cash(api, make_tenant):
    h, shop = make_tenant()
    s = staff(api, h)
    for day in (1, 2):
        mark(api, h, s["id"], day)  # gross 1000
    old = advance(api, h, s["id"], "700", day=LAST - timedelta(days=5))
    new = advance(api, h, s["id"], "600", mode="upi")
    advance(api, h, s["id"], "50", mode="upi", day=TODAY)  # after the salary month: not recovered
    assert cash(shop) == "-700.00"
    record = generate(api, h, s["id"], deductions="100")
    assert (record["advances_deducted"], record["net_salary"]) == ("900.00", "0.00")
    record = generate(api, h, s["id"])  # regenerating a draft replaces it
    assert (record["advances_deducted"], record["deductions"]) == ("1000.00", "0.00")
    assert ok(api.get("/v1/salary", headers=h))["total"] == 1
    record = generate(api, h, s["id"], deductions="100")
    assert pay(api, h, record["id"])["status"] == "paid"
    got = {a["id"]: a for a in ok(api.get(f"/v1/staff/{s['id']}/advances", headers=h))["items"]}
    assert (got[old["id"]]["repaid_amount"], got[old["id"]]["repayment_status"]) == ("700.00", "fully_repaid")
    assert (got[new["id"]]["repaid_amount"], got[new["id"]]["repayment_status"]) == ("200.00", "partial")
    assert (cash(shop), entries()) == ("-700.00", 1)  # net 0: no cash entry
    pay(api, h, record["id"], status=409)
    generate(api, h, s["id"], 409)
    ok(api.delete(f"/v1/advances/{new['id']}", headers=h), 409)
    ok(api.put(f"/v1/advances/{new['id']}", json={"amount": "1"}, headers=h), 409)
    # salary cost in profit and loss is gross - deductions, although net paid was 0
    assert ok(api.get("/v1/reports/profit-loss", params=RANGE, headers=h))["salary_cost"] == "900.00"


def test_stale_salary_draft_is_refused_and_nothing_changes(api, make_tenant):
    h, shop = make_tenant()
    s = staff(api, h)
    mark(api, h, s["id"], 1)
    a = advance(api, h, s["id"], "200", mode="upi")
    record = generate(api, h, s["id"])
    mark(api, h, s["id"], 2)
    pay(api, h, record["id"], status=409)
    record = generate(api, h, s["id"])
    ok(api.delete(f"/v1/advances/{a['id']}", headers=h), 204)
    pay(api, h, record["id"], status=409)
    assert ok(api.get(f"/v1/salary/{record['id']}", headers=h))["status"] == "draft"
    assert (cash(shop), entries()) == ("0.00", 0)


def test_advance_cash_corrections_are_reversing_entries(api, make_tenant):
    h, shop = make_tenant()
    s = staff(api, h)
    a = advance(api, h, s["id"], "500")
    url = f"/v1/advances/{a['id']}"
    ok(api.put(url, json={"amount": "300"}, headers=h))
    assert (cash(shop), entries()) == ("-300.00", 3)
    ok(api.put(url, json={"payment_mode": "upi"}, headers=h))
    assert (cash(shop), entries()) == ("0.00", 4)
    ok(api.put(url, json={"payment_mode": "cash"}, headers=h))
    ok(api.delete(url, headers=h), 204)
    assert (cash(shop), entries()) == ("0.00", 6)
    ok(api.post("/v1/advances", json={"staff_id": s["id"], "amount": "1", "payment_mode": "cash",
                                      "date": (TODAY + timedelta(days=1)).isoformat()}, headers=h), 400)
    assert entries() == 6


def test_concurrent_generate_and_mark_paid(api, make_tenant):
    h, shop = make_tenant()
    s = staff(api, h)
    mark(api, h, s["id"], 1)
    advance(api, h, s["id"], "100", mode="upi")
    made = parallel([("POST", f"/v1/salary/generate/{s['id']}", PERIOD)] * 8, h)
    assert [r.status_code for r in made] == [201] * 8
    assert len({r.json()["id"] for r in made}) == 1
    url = f"/v1/salary/{made[0].json()['id']}/mark-paid"
    paid = parallel([("PUT", url, {"payment_mode": "cash"})] * 8, h)
    assert sorted(r.status_code for r in paid) == [200] + [409] * 7
    assert (cash(shop), entries()) == ("-400.00", 1)
    assert str(scalar(text("select repaid_amount from advances"))) == "100.00"


def test_two_months_cannot_recover_the_same_advance(api, make_tenant):
    h, _ = make_tenant()
    s = staff(api, h)
    prior = LAST.replace(day=1) - timedelta(days=1)
    mark(api, h, s["id"], 1)
    ok(api.post("/v1/attendance", json={"staff_id": s["id"], "date": prior.isoformat(),
                                        "status": "present"}, headers=h), 201)
    advance(api, h, s["id"], "500", mode="upi", day=prior)
    a = generate(api, h, s["id"])
    b = ok(api.post(f"/v1/salary/generate/{s['id']}",
                    json={"month": prior.month, "year": prior.year}, headers=h), 201)
    results = parallel([("PUT", f"/v1/salary/{r['id']}/mark-paid", {"payment_mode": "upi"}) for r in (a, b)], h)
    assert sorted(r.status_code for r in results) == [200, 409]
    assert str(scalar(text("select repaid_amount from advances"))) == "500.00"


def test_hr_cross_tenant(api, make_tenant):
    a, shop_a = make_tenant()
    b, _ = make_tenant("9000000002")
    s = staff(api, a)
    row = mark(api, a, s["id"], 1)
    adv = advance(api, a, s["id"], "100")
    record = generate(api, a, s["id"])
    sid = s["id"]
    for method, url, body in [
        ("GET", f"/v1/staff/{sid}", None), ("PUT", f"/v1/staff/{sid}", {"name": "x"}),
        ("DELETE", f"/v1/staff/{sid}", None),
        ("POST", "/v1/attendance", {"staff_id": sid, "date": LAST.isoformat(), "status": "present"}),
        ("PUT", f"/v1/attendance/{row['id']}", {"status": "absent"}),
        ("GET", f"/v1/attendance?staff_id={sid}", None),
        ("GET", f"/v1/attendance/staff/{sid}/month?month={LAST.month}&year={LAST.year}", None),
        ("POST", f"/v1/salary/generate/{sid}", PERIOD), ("GET", f"/v1/salary?staff_id={sid}", None),
        ("GET", f"/v1/salary/{record['id']}", None),
        ("PUT", f"/v1/salary/{record['id']}/mark-paid", {"payment_mode": "cash"}),
        ("POST", "/v1/advances", {"staff_id": sid, "amount": "1", "date": LAST.isoformat(),
                                  "payment_mode": "cash"}),
        ("GET", f"/v1/advances/{adv['id']}", None), ("PUT", f"/v1/advances/{adv['id']}", {"amount": "1"}),
        ("DELETE", f"/v1/advances/{adv['id']}", None), ("GET", f"/v1/advances?staff_id={sid}", None),
        ("GET", f"/v1/staff/{sid}/advances", None),
    ]:
        assert api.request(method, url, json=body, headers=b).status_code == 404, (method, url)
    for url in ("/v1/staff", "/v1/attendance", "/v1/salary", "/v1/advances"):
        assert ok(api.get(url, headers=b))["total"] == 0
    ok(api.get("/v1/staff", headers=b | {"X-Shop-ID": shop_a}), 403)
    assert cash(shop_a) == "-100.00"


# reports and dashboard

def trade(api, h):
    """One of everything the reports read, made through the real finance routes."""
    def post(url, body, status=201):
        return ok(api.post(url, json=body, headers=h), status)

    supplier = post("/v1/suppliers", {"name": "Sup", "opening_balance": "100"})
    customer = post("/v1/customers", {"name": "Cus", "opening_balance": "50"})
    soap = post("/v1/products", {"name": "Soap", "track_batches": False, "selling_price": "118",
                                 "gst_rate": "18", "hsn_code": "3401", "min_stock": "100"})
    rice = post("/v1/products", {"name": "Rice", "track_batches": True, "selling_price": "105", "gst_rate": "5"})

    def buy(number, paid):
        return post("/v1/purchases", {
            "supplier_id": supplier["id"], "bill_number": number, "bill_date": TODAY.isoformat(),
            "amount_paid": paid, "payment_mode": "cash", "items": [
                {"product_id": soap["id"], "quantity": "10", "purchase_price": "60"},
                {"product_id": rice["id"], "quantity": "5", "purchase_price": "80", "batch_number": number,
                 "expiry_date": (TODAY + timedelta(days=10)).isoformat()},
            ]})

    buy("P1", "400")  # 1000, 600 due
    post(f"/v1/purchases/{buy('P2', '100')['id']}/cancel", None, 200)  # paid 100 stays with the supplier

    def sell(**kw):
        return post("/v1/bills", {"items": [{"product_id": soap["id"], "quantity": "2"},
                                            {"product_id": rice["id"], "quantity": "1"}],
                                  "customer_id": customer["id"]} | kw)

    sell(payment_mode="credit")  # 341, cogs 200
    post(f"/v1/bills/{sell(payment_mode='credit')['id']}/cancel", None, 200)
    sell(payment_mode="cash")
    post("/v1/payments", {"customer_id": customer["id"], "amount": "91", "mode": "cash"})
    for category, amount in (("rent", "30"), ("purchase", "999")):
        post("/v1/expenses", {"category": category, "amount": amount, "payment_mode": "upi"})
    return supplier, customer


def test_reports_match_the_books(api, make_tenant):
    h, shop = make_tenant()
    supplier, customer = trade(api, h)

    pl = ok(api.get("/v1/reports/profit-loss", params=RANGE, headers=h))
    assert {k: pl[k] for k in ("sales", "gst", "net_sales", "cogs", "gross_profit", "expense_total",
                               "net_profit", "round_off")} == {
        "sales": "682.00", "gst": "82.00", "net_sales": "600.00", "cogs": "400.00",
        "gross_profit": "200.00", "expense_total": "30.00", "net_profit": "170.00", "round_off": "0.00"}
    assert pl["expenses"] == [{"category": "rent", "amount": "30.00"}]

    gst = ok(api.get("/v1/reports/gst-summary", params={"month": TODAY.month, "year": TODAY.year}, headers=h))
    assert (gst["taxable_amount"], gst["total_tax"]) == ("600.00", "82.00")
    assert [(r["gst_rate"], r["taxable_amount"]) for r in gst["by_rate"]] == [
        ("5.00", "200.00"), ("18.00", "400.00")]
    assert {r["hsn_code"]: r["total_tax"] for r in gst["by_hsn"]} == {"3401": "72.00", None: "10.00"}

    for kind, party, balance_field, path in (
        ("customer", customer, "udhar_balance", "customers"), ("supplier", supplier, "balance", "suppliers")):
        ledger = ok(api.get(f"/v1/reports/{kind}-ledger/{party['id']}", headers=h))
        balance = ok(api.get(f"/v1/{path}/{party['id']}", headers=h))[balance_field]
        assert ledger["closing_balance"] == balance, kind
        assert ledger["rows"][-1]["balance"] == balance
    ledger = ok(api.get(f"/v1/reports/customer-ledger/{customer['id']}", headers=h))
    assert [r["type"] for r in ledger["rows"]] == ["bill", "bill", "bill_cancelled", "payment"]
    assert ledger["closing_balance"] == "300.00"  # 50 + 341 - 91
    ledger = ok(api.get(f"/v1/reports/supplier-ledger/{supplier['id']}", headers=h))
    assert ledger["closing_balance"] == "600.00"  # 100 + 1000 - 400 + 1000 - 100 - 1000
    later = ok(api.get(f"/v1/reports/supplier-ledger/{supplier['id']}",
                       params={"from": (TODAY + timedelta(days=1)).isoformat()}, headers=h))
    assert (later["opening_balance"], later["closing_balance"], later["rows"]) == ("600.00", "600.00", [])
    earlier = ok(api.get(f"/v1/reports/supplier-ledger/{supplier['id']}",
                         params={"to": LAST.isoformat()}, headers=h))
    assert (earlier["closing_balance"], earlier["rows"]) == ("100.00", [])

    stock = ok(api.get("/v1/reports/stock-valuation?page_size=1", headers=h))
    # soap 10 - 4 = 6 at 60/118, rice batch 5 - 2 = 3 at 80/105
    assert (stock["total"], stock["total_cost_value"], stock["total_selling_value"]) == (2, "600.00", "1023.00")
    assert stock["items"][0]["product_name"] == "Rice" and stock["items"][0]["batch_number"] == "P1"

    for name, first in starts().items():
        dash = ok(api.get(f"/v1/dashboard/{name}", headers=h))
        assert (dash["from"], dash["to"]) == (first.isoformat(), TODAY.isoformat())
        assert {k: dash[k] for k in ("total_sales", "total_purchases", "total_expenses", "net_profit",
                                     "cash_in_hand", "pending_udhar")} == {
            "total_sales": "682.00", "total_purchases": "1000.00", "total_expenses": "30.00",
            "net_profit": "170.00", "cash_in_hand": "-68.00", "pending_udhar": "300.00"}
        assert [(p["name"], p["quantity"], p["revenue"]) for p in dash["top_products"]] == [
            ("Soap", "4.000", "472.00"), ("Rice", "2.000", "210.00")]
        assert [(p["name"], p["stock"], p["min_stock"]) for p in dash["low_stock_alerts"]] == [
            ("Soap", "6.000", "100.000")]
    assert cash(shop) == "-68.00"


def starts():
    return {"today": TODAY, "week": TODAY - timedelta(days=6), "month": TODAY.replace(day=1)}


def test_dashboard_range_boundaries(api, make_tenant):
    h, _ = make_tenant()

    def post(url, body):
        return ok(api.post(url, json=body, headers=h), 201)

    item = post("/v1/products", {"name": "Pen", "track_batches": False, "selling_price": "1", "stock": "100000"})
    supplier = post("/v1/suppliers", {"name": "Sup"})
    week, month = TODAY - timedelta(days=6), TODAY.replace(day=1)
    second = timedelta(seconds=1)
    # first and last instant either side of every range start, plus tomorrow; amounts are distinct bits
    instants = [t for day in (TODAY, week, month, TODAY + timedelta(days=1))
                for t in (day_bounds(day)[0] - second, day_bounds(day)[0])]
    sales = []
    for bit, at in enumerate(instants):
        amount = 2 ** bit
        bill = post("/v1/bills", {"items": [{"product_id": item["id"], "quantity": amount}],
                                  "payment_mode": "upi"})
        execute(update(Bill).where(Bill.id == bill["id"]).values(billed_at=at))
        sales.append((at.astimezone(IST).date(), amount))
    dated = []
    days = {d for day in (TODAY, week, month) for d in (day, day - timedelta(days=1))}
    for bit, day in enumerate(sorted(days)):
        amount = 2 ** bit
        post("/v1/expenses", {"category": "rent", "amount": amount, "payment_mode": "upi",
                              "expense_date": day.isoformat()})
        post("/v1/purchases", {"supplier_id": supplier["id"], "bill_number": f"B{bit}",
                               "bill_date": day.isoformat(),
                               "items": [{"product_id": item["id"], "quantity": 1, "purchase_price": amount}]})
        dated.append((day, amount))

    for name, first in starts().items():
        dash = ok(api.get(f"/v1/dashboard/{name}", headers=h))
        sold = sum(a for d, a in sales if first <= d <= TODAY)
        spent = sum(a for d, a in dated if first <= d <= TODAY)
        assert (dash["total_sales"], dash["total_expenses"], dash["total_purchases"]) == (
            f"{sold}.00", f"{spent}.00", f"{spent}.00"), name
        assert [p["revenue"] for p in dash["top_products"]] == [f"{sold}.00"], name
        pl = ok(api.get("/v1/reports/profit-loss", headers=h,
                        params={"from": first.isoformat(), "to": TODAY.isoformat()}))
        assert dash["net_profit"] == pl["net_profit"]


def test_dashboard_list_limits_and_low_stock_filter(api, make_tenant):
    h, _ = make_tenant()

    def item(name, **kw):
        body = {"name": name, "track_batches": False, "selling_price": "1"} | kw
        return ok(api.post("/v1/products", json=body, headers=h), 201)

    sold = [item(f"S{i}", stock="100") for i in range(6)]
    ok(api.post("/v1/bills", json={"payment_mode": "upi", "items": [
        {"product_id": p["id"], "quantity": i + 1} for i, p in enumerate(sold)]}, headers=h), 201)
    for i in range(21):
        item(f"L{i:02d}", min_stock="5")
    item("at-minimum", stock="5", min_stock="5")
    item("above", stock="6", min_stock="5")
    item("no-minimum")
    hidden = item("inactive", min_stock="50")
    ok(api.delete(f"/v1/products/{hidden['id']}", headers=h), 204)
    dash = ok(api.get("/v1/dashboard/today", headers=h))
    assert [p["name"] for p in dash["top_products"]] == ["S5", "S4", "S3", "S2", "S1"]
    assert [p["name"] for p in dash["low_stock_alerts"]] == [f"L{i:02d}" for i in range(20)]


def test_valuation_of_variants(api, make_tenant):
    h, _ = make_tenant(business_type="shoes")
    ok(api.post("/v1/products", json={
        "name": "Boot", "selling_price": "100", "purchase_price": "40", "variants": [
            {"size": "8", "stock": 2}, {"size": "9", "stock": 1, "purchase_price": "50", "selling_price": "120"},
            {"size": "10"}]}, headers=h), 201)
    stock = ok(api.get("/v1/reports/stock-valuation", headers=h))
    assert (stock["total"], stock["total_cost_value"], stock["total_selling_value"]) == (2, "130.00", "320.00")


def test_reports_cross_tenant_and_bad_ranges(api, make_tenant):
    a, _ = make_tenant()
    b, _ = make_tenant("9000000002")
    supplier, customer = trade(api, a)
    ok(api.get(f"/v1/reports/customer-ledger/{customer['id']}", headers=b), 404)
    ok(api.get(f"/v1/reports/supplier-ledger/{supplier['id']}", headers=b), 404)
    pl = ok(api.get("/v1/reports/profit-loss", params=RANGE, headers=b))
    assert (pl["sales"], pl["cogs"], pl["expense_total"], pl["salary_cost"]) == ("0.00",) * 4
    assert ok(api.get("/v1/reports/stock-valuation", headers=b))["total"] == 0
    gst = ok(api.get("/v1/reports/gst-summary", params={"month": TODAY.month, "year": TODAY.year}, headers=b))
    assert gst["by_rate"] == [] and gst["total_tax"] == "0.00"
    for name in starts():
        dash = ok(api.get(f"/v1/dashboard/{name}", headers=b))
        assert (dash["total_sales"], dash["total_purchases"], dash["total_expenses"], dash["net_profit"],
                dash["cash_in_hand"], dash["pending_udhar"]) == ("0.00",) * 6
        assert dash["top_products"] == [] and dash["low_stock_alerts"] == []
        ok(api.get(f"/v1/dashboard/{name}"), 401)
    for bad in ({"from": "2026-02-01", "to": "2026-01-01"}, {"from": "9999-01-01", "to": "9999-12-31"}):
        ok(api.get("/v1/reports/profit-loss", params=bad, headers=a), 400)
    ok(api.get("/v1/reports/profit-loss", headers=a), 422)
