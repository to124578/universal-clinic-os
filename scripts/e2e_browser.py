"""End-to-end browser check: the whole patient + reception + doctor + owner journey in real Chromium, at three screen sizes.
Run with the API on :8000 (seeded) and the web app on :3000.   python3 scripts/e2e_browser.py [outdir]"""
import re, sys, time, pathlib
from playwright.sync_api import sync_playwright, expect

OUT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/e2e"); OUT.mkdir(parents=True, exist_ok=True)
WEB = "http://localhost:3000"; PW = "demo-pass-123"
errors = []

def login(page, email):
    page.goto(WEB + "/login"); page.fill('input[type=email]', email); page.fill('input[type=password]', PW); page.click("button.btn")
    page.wait_for_url(re.compile(r".*/(patient|reception|doctor|owner|reviewer)$"))

def new_page(ctx):
    p = ctx.new_page()
    p.on("pageerror", lambda e: errors.append(("pageerror", str(e))))
    p.on("console", lambda m: m.type == "error" and "favicon" not in m.text and errors.append(("console", m.text)))
    return p

with sync_playwright() as pw:
    b = pw.chromium.launch()
    # ---- patient journey on a phone ----
    phone = b.new_context(viewport={"width": 390, "height": 800}, device_scale_factor=2, is_mobile=True, has_touch=True)
    p = new_page(phone)
    p.goto(WEB + "/"); expect(p.get_by_text("Sunrise Family Clinic")).to_be_visible(); p.screenshot(path=str(OUT / "01-home-phone.png"))
    assert p.evaluate("document.documentElement.scrollWidth") <= 392, "page scrolls sideways on a phone"
    email = f"e2e{int(time.time())}@test.dev"
    p.goto(WEB + "/register"); p.fill("input[autocomplete=name]", "Browser Tester"); p.fill("input[type=email]", email); p.fill("input[type=tel]", "+919811100022")
    p.fill("input[type=password]", PW); p.click("button.btn"); p.wait_for_url(re.compile(r".*/patient$"))
    p.goto(WEB + "/"); p.get_by_text("Sunrise Family Clinic").click(); p.wait_for_url(re.compile(r".*/book/.*"))
    expect(p.locator(".slots button").first).to_be_visible()
    p.locator(".slots button:not(.taken)").first.click()
    p.locator("input[type=checkbox]").check()
    p.screenshot(path=str(OUT / "02-book-phone.png"))
    p.get_by_role("button", name=re.compile("Confirm booking")).click()
    expect(p.locator(".token")).to_be_visible(); token = p.locator(".token").inner_text(); print("booked token", token)
    p.screenshot(path=str(OUT / "03-token-phone.png"))
    p.goto(WEB + "/patient"); expect(p.get_by_text(token).first).to_be_visible(); p.screenshot(path=str(OUT / "04-dashboard-phone.png"))
    assert p.evaluate("document.documentElement.scrollWidth") <= 392

    # ---- reception on a tablet ----
    tab = b.new_context(viewport={"width": 820, "height": 1100})
    r = new_page(tab); login(r, "desk@sunrise.dev"); expect(r.get_by_text(token)).to_be_visible()
    r.screenshot(path=str(OUT / "05-reception-tablet.png"))
    r.locator("tr", has_text=token).get_by_role("button", name="Check in").click(); expect(r.get_by_text("Checked in.")).to_be_visible()
    r.get_by_role("tab", name="New booking").click()
    r.locator("form input").nth(0).fill(f"Walk In {int(time.time())}"); r.locator("form input[type=tel]").fill("+919800012345")
    r.get_by_role("button", name="Book and issue token").click(); expect(r.get_by_text("Print slip")).to_be_visible()
    r.screenshot(path=str(OUT / "06-walkin-slip-tablet.png"))
    r.get_by_role("tab", name="Today’s queue").click(); r.locator("tr", has_text=token).get_by_role("button", name="Bill").click()
    r.get_by_role("button", name="Create bill").click(); expect(r.get_by_text(re.compile("created. Find it"))).to_be_visible()
    r.get_by_role("tab", name="Bills & payments").click(); expect(r.get_by_text("INV-").first).to_be_visible()
    r.locator("tr", has_text=token).get_by_role("button", name="Record payment").click(); r.get_by_role("button", name="Save payment").click()
    expect(r.get_by_text("Payment recorded.")).to_be_visible(); r.screenshot(path=str(OUT / "07-billing-tablet.png"))

    # ---- doctor on a laptop ----
    desk = b.new_context(viewport={"width": 1366, "height": 800})
    d = new_page(desk); login(d, "doctor@sunrise.dev")
    d.get_by_role("button", name="Call next patient").click(); expect(d.get_by_text("Finish consultation")).to_be_visible()
    d.locator("textarea").first.fill("Cough for three days"); d.get_by_placeholder("Item").fill("Paracetamol"); d.get_by_placeholder(re.compile("Dose")).fill("500 mg twice a day, 3 days")
    d.get_by_role("button", name=re.compile("^Save prescription")).click(); expect(d.get_by_text(re.compile("issued to the patient"))).to_be_visible()
    d.screenshot(path=str(OUT / "08-doctor-laptop.png"))
    d.get_by_role("button", name="Finish consultation").click(); expect(d.get_by_text("Seen: 1")).to_be_visible(timeout=15000)

    # ---- patient sees prescription and pays online (test gateway) ----
    p.goto(WEB + "/patient"); p.get_by_role("tab", name="Prescriptions").click(); expect(p.get_by_text("Paracetamol")).to_be_visible()
    p.screenshot(path=str(OUT / "09-prescription-phone.png"))

    # ---- owner + reviewer + board ----
    o = new_page(b.new_context(viewport={"width": 1100, "height": 900})); login(o, "owner@flexcare.dev"); expect(o.get_by_text("Verified.")).to_be_visible(); o.screenshot(path=str(OUT / "10-owner.png"))
    v = new_page(b.new_context(viewport={"width": 1100, "height": 700})); login(v, "reviewer@demo.dev"); v.screenshot(path=str(OUT / "11-reviewer.png"))
    cid = p.evaluate("fetch('http://localhost:8000/api/public/clinics').then(r=>r.json()).then(x=>x[0].id)")
    bd = new_page(b.new_context(viewport={"width": 1280, "height": 720})); bd.goto(f"{WEB}/board/{cid}"); expect(bd.get_by_text("Tokens only")).to_be_visible(); bd.screenshot(path=str(OUT / "12-board.png"))
    b.close()
print("browser errors:", errors or "none")
assert not errors
print("E2E OK")
