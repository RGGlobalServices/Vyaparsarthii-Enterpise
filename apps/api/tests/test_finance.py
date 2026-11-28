"""billing, purchases, payments, expenses, cashbook, bank."""
import asyncio
from datetime import timedelta
from decimal import Decimal

import httpx
import pytest

from core.app import build_app
from core.clock import today
from conftest import run
from modules.bank.routes import router as bank_router
from modules.billing.routes import router as bills_router
from modules.billing.service import financial_year, line_rows
from modules.cashbook.routes import router as cashbook_router
from modules.customers.routes import router as customers_router
from modules.expenses.routes import router as expenses_router
from modules.payments.routes import router as payments_router
from modules.products.routes import router as products_router
from modules.purchases.routes import router as purchases_router
from modules.suppliers.routes import router as suppliers_router

ROUTERS = (
    products_router, suppliers_router, customers_router, bills_router, purchases_router,
    payments_router, expenses_router, cashbook_router, bank_router,
)


def ok(response, status=200):
    assert response.status_code == status, response.text
    return response.json() if response.content else None


class Shop:
    def __init__(self, api, headers):
        self.api, self.h = api, headers

    def get(self, url, status=200):
        return ok(self.api.get("/v1" + url, headers=self.h), status)

    def post(self, url, body=None, status=201):
        return ok(self.api.post("/v1" + url, json=body, headers=self.h), status)

    def put(self, url, body, status=200):
        return ok(self.api.put("/v1" + url, json=body, headers=self.h), status)

    def delete(self, url, status=204):
        return ok(self.api.delete("/v1" + url, headers=self.h), status)

    def product(self, **kw):
        return self.post("/products", {"name": "Item", "track_batches": False, "selling_price": "100"} | kw)

    def customer(self, **kw):
        return self.post("/customers", {"name": "Ravi"} | kw)

    def supplier(self, **kw):
        return self.post("/suppliers", {"name": "Supply Co"} | kw)

    def bill(self, items, status=201, **kw):
        if "payments" not in kw:
            kw.setdefault("payment_mode", "cash")
        return self.post("/bills", {"items": items} | kw, status)

    def stock(self, product):
        return Decimal(self.get(f"/products/{product['id']}")["stock"])

    def batches(self, product):
        rows = self.get(f"/products/{product['id']}/batches")["items"]
        return {r["batch_number"]: Decimal(r["quantity"]) for r in rows}

    def batch(self, product, number, quantity, days=None, **kw):
        expiry = None if days is None else str(today() + timedelta(days=days))
        return self.post(f"/products/{product['id']}/batches",
                         {"batch_number": number, "quantity": quantity, "expiry_date": expiry} | kw)

    def cash(self):
        return self.get("/cashbook/balance")["balance"]

    def udhar(self, customer):
        return self.get(f"/customers/{customer['id']}")["udhar_balance"]

    def owed(self, supplier):
        return self.get(f"/suppliers/{supplier['id']}")["balance"]

    def parallel(self, calls):
        """calls: [(url, json)] POSTed at once."""
        async def _go():
            transport = httpx.ASGITransport(app=build_app(list(ROUTERS)))
            async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
                return await asyncio.gather(*(c.post("/v1" + u, json=j, headers=self.h) for u, j in calls))
        return run(_go())


@pytest.fixture
def api(client_for):
    return client_for(*ROUTERS)


@pytest.fixture
def shop(api, make_tenant):
    return Shop(api, make_tenant()[0])


def item(product, quantity="1", **kw):
    return {"product_id": product["id"], "quantity": quantity} | kw


def test_line_rows_and_financial_year():
    rows = line_rows(Decimal("0.01"), Decimal("0.01"), [Decimal("0.5")] * 4)
    assert sum(r[1] for r in rows) == Decimal("0.02") and sum(r[2] for r in rows) == Decimal("0.01")
    assert all(0 <= off <= gross for _, gross, off in rows)
    assert financial_year(today().replace(2027, 3, 31)) == "2627"
    assert financial_year(today().replace(2027, 4, 1)) == "2728"


def test_bill_math_split_payment_and_cancel(shop):
    p = shop.product(gst_rate="18", stock="10", purchase_price="60", selling_price="118")
    q = shop.product(name="Loose", gst_rate="5", stock="5", selling_price="33.33")
    c = shop.customer(opening_balance="50")
    bill = shop.bill(
        [item(p, "2", discount="6"), item(q, "1.5")], customer_id=c["id"],
        payments=[{"mode": "cash", "amount": "100"}, {"mode": "upi", "amount": "80"},
                  {"mode": "credit", "amount": "100"}],
    )
    first = bill["items"][0]
    assert (first["total"], first["taxable_amount"], first["cgst"], first["sgst"], first["cost_price"]) == (
        "230.00", "194.92", "17.54", "17.54", "60.00")
    assert (bill["subtotal"], bill["discount_total"], bill["grand_total"], bill["round_off"]) == (
        "286.00", "6.00", "280.00", "0.00")
    assert Decimal(bill["taxable_amount"]) + Decimal(bill["tax_total"]) == Decimal("280.00")
    assert (bill["amount_paid"], bill["amount_due"], bill["payment_mode"]) == ("180.00", "100.00", None)
    assert bill["bill_number"] == f"INV-{financial_year(today())}-000001"
    assert (shop.stock(p), shop.stock(q), shop.cash(), shop.udhar(c)) == (8, Decimal("3.5"), "100.00", "150.00")

    rounded = shop.bill([item(q)])
    assert (rounded["grand_total"], rounded["round_off"], rounded["payment_mode"]) == ("33.00", "-0.33", "cash")
    assert rounded["bill_number"].endswith("000002")

    today_ = shop.get("/bills/today-summary")
    assert (today_["bill_count"], today_["total_sales"]) == (2, "313.00")
    assert (today_["by_mode"]["cash"], today_["by_mode"]["credit"]) == ("133.00", "100.00")

    cancelled = shop.post(f"/bills/{bill['id']}/cancel", status=200)
    assert cancelled["status"] == "cancelled" and cancelled["cancelled_at"]
    shop.post(f"/bills/{bill['id']}/cancel", status=409)
    assert (shop.stock(p), shop.stock(q), shop.cash(), shop.udhar(c)) == (10, 4, "33.00", "50.00")
    assert shop.get("/bills?status=completed")["total"] == 1
    assert shop.get(f"/bills?from={today()}&to={today()}")["total"] == 2
    shop.get("/bills?from=9999-12-31", 400)


def test_bill_failures_roll_back(shop):
    p = shop.product(stock="5")
    q = shop.product(name="Short", stock="1")
    c = shop.customer()
    shop.bill([item(p, "2"), item(q, "2")], 409)
    shop.bill([item(p)], 400, payment_mode="credit")
    shop.bill([item(p)], 400, customer_id=c["id"], payments=[{"mode": "cash", "amount": "99"}])
    shop.bill([item(p, discount="101")], 400)
    shop.bill([item(p)], 422, payment_mode=None)
    shop.bill([item(p) | {"total": "1"}], 422)
    shop.delete(f"/customers/{c['id']}")
    shop.bill([item(p)], 409, customer_id=c["id"], payment_mode="credit")
    assert (shop.stock(p), shop.stock(q), shop.cash()) == (5, 1, "0.00")
    assert shop.get("/bills")["total"] == 0
    assert shop.bill([item(p)])["bill_number"].endswith("000001")


def test_cancel_reactivates_deleted_customer(shop):
    p = shop.product(stock="5")
    c = shop.customer()
    bill = shop.bill([item(p)], customer_id=c["id"], payment_mode="credit")
    shop.post("/payments", {"customer_id": c["id"], "amount": "100", "mode": "upi"})
    shop.delete(f"/customers/{c['id']}")
    shop.post(f"/bills/{bill['id']}/cancel", status=200)
    after = shop.get(f"/customers/{c['id']}")
    assert (after["udhar_balance"], after["is_active"]) == ("-100.00", True)


def test_batches_first_expiry_variants(shop):
    p = shop.product(track_batches=True)
    shop.batch(p, "EXPIRED", "5", days=-1)
    late = shop.batch(p, "LATE", "5", days=90, purchase_price="20")
    shop.batch(p, "SOON", "3", days=10, purchase_price="10")
    bill = shop.bill([item(p, "4", discount="1")])
    assert [(i["quantity"], i["cost_price"]) for i in bill["items"]] == [("3.000", "10.00"), ("1.000", "20.00")]
    assert (bill["grand_total"], sum(Decimal(i["discount"]) for i in bill["items"])) == ("399.00", 1)
    assert shop.batches(p) == {"EXPIRED": 5, "SOON": 0, "LATE": 4}
    shop.bill([item(p, "5")], 409)  # only 4 unexpired
    expired = next(b for b in shop.get(f"/products/{p['id']}/batches")["items"] if b["batch_number"] == "EXPIRED")
    shop.bill([item(p, batch_id=expired["id"])], 409)
    # the explicit line keeps its batch even though an automatic line comes first
    shop.bill([item(p, "1"), item(p, "4", batch_id=late["id"])], 409)
    shop.post(f"/bills/{bill['id']}/cancel", status=200)
    assert shop.batches(p) == {"EXPIRED": 5, "SOON": 3, "LATE": 5} and shop.stock(p) == 13

    v = shop.product(name="Shirt", variants=[{"size": "M", "stock": "2", "selling_price": "250"}])
    variant = v["variants"][0]
    shop.bill([item(v)], 400)
    shop.bill([item(p, variant_id=variant["id"])], 404)
    sold = shop.bill([item(v, "2", variant_id=variant["id"])])
    assert sold["grand_total"] == "500.00" and shop.stock(v) == 0
    shop.post(f"/bills/{sold['id']}/cancel", status=200)
    assert shop.get(f"/products/{v['id']}")["variants"][0]["stock"] == "2.000"


def purchase_body(supplier, items, number="S-1", **kw):
    return {"supplier_id": supplier["id"], "bill_number": number, "bill_date": str(today()), "items": items} | kw


def test_purchase_lifecycle(shop):
    s = shop.supplier(opening_balance="10")
    plain = shop.product(purchase_price="1")
    tracked = shop.product(name="Med", track_batches=True)
    lines = [item(plain, "10", purchase_price="12.50"),
             item(tracked, "4", purchase_price="25", batch_number="B1", expiry_date=str(today() + timedelta(30)))]
    bought = shop.post("/purchases", purchase_body(s, lines, amount_paid="25", payment_mode="cash"))
    assert (bought["total"], bought["amount_due"], bought["payment_status"]) == ("225.00", "200.00", "partial")
    assert (shop.stock(plain), shop.batches(tracked), shop.owed(s), shop.cash()) == (10, {"B1": 4}, "210.00", "-25.00")
    assert shop.get(f"/products/{plain['id']}")["purchase_price"] == "12.50"

    shop.post("/purchases", purchase_body(s, lines), 409)  # same supplier bill number: nothing changes
    shop.post("/purchases", purchase_body(s, lines, "S-2", amount_paid="999", payment_mode="cash"), 400)
    shop.post("/purchases", purchase_body(s, [item(tracked, purchase_price="1")], "S-3"), 400)
    shop.post("/purchases", purchase_body(s, lines, "S-4", amount_paid="1"), 422)
    assert (shop.stock(plain), shop.batches(tracked), shop.owed(s), shop.cash()) == (10, {"B1": 4}, "210.00", "-25.00")

    url = f"/purchases/{bought['id']}"
    shop.post(url + "/record-payment", {"amount": "201", "mode": "cash"}, 409)
    shop.post(url + "/record-payment", {"amount": "1", "mode": "credit"}, 422)
    paid = shop.post(url + "/record-payment", {"amount": "200", "mode": "upi"})
    assert (paid["payment_status"], paid["amount_due"], len(paid["payments"])) == ("paid", "0.00", 2)
    assert (shop.owed(s), shop.cash()) == ("10.00", "-25.00")

    sale = shop.bill([item(tracked)], payment_mode="upi")
    shop.post(url + "/cancel", status=409)  # one unit sold; the plain line must not move either
    assert (shop.stock(plain), shop.stock(tracked), shop.owed(s)) == (10, 3, "10.00")
    shop.post(f"/bills/{sale['id']}/cancel", status=200)
    gone = shop.post(url + "/cancel", status=200)
    assert (gone["status"], gone["amount_due"]) == ("cancelled", "0.00")
    assert (shop.stock(plain), shop.stock(tracked), shop.owed(s), shop.cash()) == (0, 0, "-215.00", "-25.00")
    shop.post(url + "/cancel", status=409)
    shop.post(url + "/record-payment", {"amount": "1", "mode": "cash"}, 409)
    assert shop.get(f"/purchases?supplier_id={s['id']}&status=cancelled")["total"] == 1


def test_customer_payments(shop):
    c = shop.customer(opening_balance="500")
    body = {"customer_id": c["id"], "amount": "200.50", "mode": "cash"}
    payment = shop.post("/payments", body)
    shop.post("/payments", body | {"mode": "upi", "amount": "99.50"})
    shop.post("/payments", body | {"amount": "200.01"}, 409)
    shop.post("/payments", body | {"mode": "credit"}, 422)
    shop.post("/payments", body | {"amount": "0"}, 422)
    assert (shop.udhar(c), shop.cash()) == ("200.00", "200.50")
    assert shop.get(f"/payments/{payment['id']}")["amount"] == "200.50"
    assert shop.get(f"/payments?customer_id={c['id']}&mode=cash")["total"] == 1
    assert shop.get(f"/customers/{c['id']}/transactions")["total"] == 2


def test_expenses_and_cash_reversals(shop):
    e = shop.post("/expenses", {"category": "rent", "amount": "1000", "payment_mode": "cash"})
    shop.post("/expenses", {"category": "water", "amount": "50.25", "payment_mode": "upi"})
    url = f"/expenses/{e['id']}"
    assert shop.cash() == "-1000.00"
    shop.put(url, {"amount": "800"})
    assert shop.cash() == "-800.00"
    shop.put(url, {"payment_mode": "upi"})
    assert shop.cash() == "0.00"
    shop.put(url, {"payment_mode": "cash", "vendor": "Landlord"})
    for field in ("amount", "category", "payment_mode", "expense_date"):
        shop.put(url, {field: None}, 422)
    shop.put(url, {"expense_date": str(today() + timedelta(1))}, 400)
    summary = shop.get(f"/expenses/summary/month?month={today().month}&year={today().year}")
    assert summary["total"] == "850.25"
    assert summary["by_category"][0] == {"category": "rent", "amount": "800.00"}
    shop.delete(url)
    shop.get(url, 404)
    assert shop.cash() == "0.00" and shop.get("/expenses")["total"] == 1
    # append-only: 1000 out, then reverse/new pairs, then the delete reversal
    assert shop.get("/cashbook?source=expense")["total"] == 6


def test_cashbook_manual(shop):
    first = shop.post("/cashbook/entries", {"entry_type": "in", "amount": "500", "description": "Opening cash"})
    second = shop.post("/cashbook/entries", {"entry_type": "out", "amount": "120.5", "description": "Owner draw"})
    assert (first["balance_after"], second["balance_after"], second["amount"]) == ("500.00", "379.50", "120.50")
    balance = shop.get("/cashbook/balance")
    assert (balance["balance"], balance["today_in"], balance["today_out"]) == ("379.50", "500.00", "120.50")
    assert [r["id"] for r in shop.get("/cashbook")["items"]] == [second["id"], first["id"]]
    shop.post("/cashbook/entries", {"entry_type": "in", "amount": "1", "description": "x", "balance_after": "9"}, 422)


def test_bank(shop):
    body = {"account_name": "Current", "bank_name": "SBI", "account_number": "1234567890",
            "ifsc": "sbin0001234", "opening_balance": "1000"}
    a = shop.post("/bank/accounts", body)
    assert (a["ifsc"], a["current_balance"]) == ("SBIN0001234", "1000.00")
    shop.post("/bank/accounts", body, 409)
    url = f"/bank/accounts/{a['id']}"
    shop.put(url, {"current_balance": "1"}, 422)
    shop.put(url, {"account_name": None}, 422)
    assert shop.put(url, {"account_name": "Main"})["account_name"] == "Main"
    def txn(txn_type, amount, status=201, **kw):
        return shop.post("/bank/transactions", {"account_id": a["id"], "txn_type": txn_type, "amount": amount,
                                                "description": "x"} | kw, status)

    t = txn("debit", "1500")
    assert t["account_id"] == a["id"]
    assert t["balance_after"] == "-500.00"
    assert shop.get("/bank/balance") == {"total_balance": "-500.00", "account_count": 1}
    shop.delete(url, 409)
    txn("credit", "500", txn_date=str(today() - timedelta(3)))
    other = shop.post("/bank/accounts", body | {"account_number": "99999999"})
    txn("credit", "5", account_id=other["id"])
    assert shop.get("/bank/transactions")["total"] == 3
    assert shop.get(f"/bank/transactions?account_id={a['id']}")["total"] == 2
    assert shop.get(f"/bank/transactions?account_id={a['id']}&from={today()}&to={today()}")["total"] == 1
    shop.get("/bank/transactions?account_id=nope", 404)
    shop.post("/bank/transactions", {"txn_type": "credit", "amount": "1", "description": "x"}, 422)
    shop.delete(url)
    txn("credit", "1", 409)
    assert shop.cash() == "0.00"  # the bank ledger never touches cash


def test_cross_tenant(api, shop, make_tenant):
    other = Shop(api, make_tenant("9000000002")[0])
    p, c, s = shop.product(stock="5"), shop.customer(opening_balance="100"), shop.supplier()
    tracked = shop.product(name="T", track_batches=True)
    batch = shop.batch(tracked, "B", "5")
    bill = shop.bill([item(p)])
    purchase = shop.post("/purchases", purchase_body(s, [item(p, purchase_price="5")]))
    payment = shop.post("/payments", {"customer_id": c["id"], "amount": "1", "mode": "upi"})
    expense = shop.post("/expenses", {"category": "misc", "amount": "1", "payment_mode": "cash"})
    account = shop.post("/bank/accounts", {"account_name": "A", "bank_name": "B", "account_number": "ABCD1234"})
    shop.post("/cashbook/entries", {"entry_type": "in", "amount": "10", "description": "mine"})

    mine_p, mine_c, mine_s = other.product(name="O", stock="5"), other.customer(), other.supplier()
    mine_t = other.product(name="OT", track_batches=True)
    for url in (f"/bills/{bill['id']}", f"/purchases/{purchase['id']}", f"/payments/{payment['id']}",
                f"/expenses/{expense['id']}", f"/bank/accounts/{account['id']}",
                f"/bank/transactions?account_id={account['id']}", f"/bills?customer_id={c['id']}",
                f"/customers/{c['id']}/udhar-history",
                f"/payments?customer_id={c['id']}", f"/purchases?supplier_id={s['id']}"):
        other.get(url, 404)
    other.post(f"/bills/{bill['id']}/cancel", status=404)
    other.post(f"/purchases/{purchase['id']}/cancel", status=404)
    other.post(f"/purchases/{purchase['id']}/record-payment", {"amount": "1", "mode": "cash"}, 404)
    other.put(f"/expenses/{expense['id']}", {"amount": "9"}, 404)
    other.delete(f"/expenses/{expense['id']}", 404)
    other.put(f"/bank/accounts/{account['id']}", {"account_name": "Z"}, 404)
    other.delete(f"/bank/accounts/{account['id']}", 404)
    other.post("/bank/transactions",
               {"account_id": account["id"], "txn_type": "debit", "amount": "1", "description": "x"}, 404)
    other.put(f"/purchases/{purchase['id']}", {"notes": "x"}, 404)
    other.delete(f"/purchases/{purchase['id']}", 404)
    assert other.get("/bank/transactions")["total"] == 0
    assert other.get("/cashbook/summary")["closing_balance"] == "0.00"
    other.bill([item(p)], 404)
    other.bill([item(mine_t, batch_id=batch["id"])], 404)
    other.bill([item(mine_p)], 404, customer_id=c["id"])
    other.post("/payments", {"customer_id": c["id"], "amount": "1", "mode": "cash"}, 404)
    other.post("/purchases", purchase_body(s, [item(mine_p, purchase_price="1")]), 404)
    other.post("/purchases", purchase_body(mine_s, [item(p, purchase_price="1")]), 404)
    assert other.stock(mine_p) == 5 and other.udhar(mine_c) == "0.00" and other.cash() == "0.00"
    for url in ("/bills", "/purchases", "/payments", "/expenses", "/cashbook", "/bank/accounts"):
        assert other.get(url)["total"] == 0
    assert other.get("/bills/today-summary")["bill_count"] == 0
    assert other.get("/bank/balance")["account_count"] == 0
    assert other.bill([item(mine_p)])["bill_number"].endswith("000001")
    assert (shop.stock(p), shop.cash(), shop.udhar(c)) == (5, "109.00", "99.00")


def codes(responses):
    return sorted(r.status_code for r in responses)


def test_concurrent_sales_never_oversell(shop):
    p, q = shop.product(stock="5"), shop.product(name="Q", stock="50")
    c = shop.customer()
    calls = []
    for i in range(10):
        lines = [item(p), item(q)] if i % 2 else [item(q), item(p)]  # opposite orders must not deadlock
        calls.append(("/bills", {"items": lines, "payments": [{"mode": "cash", "amount": "150"},
                      {"mode": "credit", "amount": "50"}], "customer_id": c["id"]}))
    responses = shop.parallel(calls)
    assert codes(responses) == [201] * 5 + [409] * 5, [r.text for r in responses]
    numbers = sorted(r.json()["bill_number"][-6:] for r in responses if r.status_code == 201)
    assert numbers == [f"{n:06d}" for n in range(1, 6)]
    assert (shop.stock(p), shop.stock(q), shop.cash(), shop.udhar(c)) == (0, 45, "750.00", "250.00")

    bill_id = next(r.json()["id"] for r in responses if r.status_code == 201)
    again = shop.parallel([(f"/bills/{bill_id}/cancel", None)] * 5)
    assert codes(again) == [200] + [409] * 4
    assert (shop.stock(p), shop.cash(), shop.udhar(c)) == (1, "600.00", "200.00")


def test_concurrent_money(shop):
    c = shop.customer(opening_balance="300")
    paid = shop.parallel([("/payments", {"customer_id": c["id"], "amount": "100", "mode": "cash"})] * 6)
    assert codes(paid) == [201] * 3 + [409] * 3
    assert (shop.udhar(c), shop.cash()) == ("0.00", "300.00")

    s, p = shop.supplier(), shop.product()
    bought = shop.post("/purchases", purchase_body(s, [item(p, "3", purchase_price="100")]))
    pays = shop.parallel([(f"/purchases/{bought['id']}/record-payment", {"amount": "100", "mode": "cash"})] * 6)
    assert codes(pays) == [201] * 3 + [409] * 3
    assert (shop.owed(s), shop.cash()) == ("0.00", "0.00")

    a = shop.post("/bank/accounts", {"account_name": "A", "bank_name": "B", "account_number": "ABCD1234"})
    body = {"account_id": a["id"], "txn_type": "credit", "amount": "10", "description": "x"}
    txns = shop.parallel([("/bank/transactions", body)] * 8)
    assert codes(txns) == [201] * 8
    assert sorted(Decimal(r.json()["balance_after"]) for r in txns) == [10 * n for n in range(1, 9)]
    entries = shop.parallel([("/cashbook/entries", {"entry_type": "in", "amount": "1", "description": "x"})] * 8)
    assert sorted(Decimal(r.json()["balance_after"]) for r in entries) == list(range(1, 9))


def test_purchase_update_and_delete(shop):
    s, p = shop.supplier(), shop.product()
    line = [item(p, "2", purchase_price="10")]
    first = shop.post("/purchases", purchase_body(s, line, "A", notes="n"))
    shop.post("/purchases", purchase_body(s, line, "B"))
    url = f"/purchases/{first['id']}"
    earlier = str(today() - timedelta(2))
    changed = shop.put(url, {"bill_number": "A2", "bill_date": earlier})
    assert (changed["bill_number"], changed["bill_date"], changed["notes"], changed["total"]) == (
        "A2", earlier, "n", "20.00")
    assert shop.put(url, {"notes": None})["notes"] is None
    for bad in ({"bill_number": None}, {"bill_date": None}, {"total": "1"}, {"supplier_id": s["id"]}):
        shop.put(url, bad, 422)
    shop.put(url, {"bill_date": str(today() + timedelta(1))}, 400)
    shop.put(url, {"bill_number": "B"}, 409)
    shop.delete(url)
    assert shop.get(url)["status"] == "cancelled"
    assert (shop.stock(p), shop.owed(s)) == (2, "20.00")
    shop.delete(url, 409)
    shop.put(url, {"notes": "late"}, 409)


def test_udhar_history(shop):
    p = shop.product(stock="10")
    c = shop.customer(opening_balance="50")
    first = shop.bill([item(p, "2")], customer_id=c["id"], payment_mode="credit")
    shop.bill([item(p)], customer_id=c["id"])  # cash bill: no udhar, not in the ledger
    shop.bill([item(p)], customer_id=c["id"],
              payments=[{"mode": "cash", "amount": "60"}, {"mode": "credit", "amount": "40"}])
    shop.post("/payments", {"customer_id": c["id"], "amount": "70", "mode": "upi"})
    shop.post(f"/bills/{first['id']}/cancel", status=200)
    url = f"/customers/{c['id']}/udhar-history"
    history = shop.get(url)
    assert [(r["type"], r["debit"], r["credit"], r["balance"]) for r in history["rows"]] == [
        ("bill", "200.00", "0.00", "250.00"), ("bill", "40.00", "0.00", "290.00"),
        ("payment", "0.00", "70.00", "220.00"), ("bill_cancelled", "0.00", "200.00", "20.00")]
    assert history["opening_balance"] == "50.00"
    assert history["closing_balance"] == shop.udhar(c) == "20.00"
    later = shop.get(f"{url}?from={today() + timedelta(1)}")
    assert (later["opening_balance"], later["closing_balance"], later["rows"]) == ("20.00", "20.00", [])
    before = shop.get(f"{url}?to={today() - timedelta(1)}")
    assert (before["closing_balance"], before["rows"]) == ("50.00", [])


def test_cashbook_summary(shop):
    for entry_type, amount in (("in", "500"), ("out", "120.50"), ("in", "20")):
        shop.post("/cashbook/entries", {"entry_type": entry_type, "amount": amount, "description": "x"})
    all_ = shop.get("/cashbook/summary")
    assert (all_["opening_balance"], all_["total_in"], all_["total_out"], all_["closing_balance"]) == (
        "0.00", "520.00", "120.50", "399.50")
    assert all_["closing_balance"] == shop.cash()
    day = shop.get(f"/cashbook/summary?from={today()}&to={today()}")
    assert (day["from"], day["to"], day["closing_balance"]) == (str(today()), str(today()), "399.50")
    later = shop.get(f"/cashbook/summary?from={today() + timedelta(1)}")
    assert (later["opening_balance"], later["total_in"], later["closing_balance"]) == ("399.50", "0.00", "399.50")
    assert shop.get(f"/cashbook/summary?to={today() - timedelta(1)}")["closing_balance"] == "0.00"
    shop.get(f"/cashbook/summary?from={today()}&to={today() - timedelta(1)}", 400)
