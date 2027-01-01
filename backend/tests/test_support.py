def test_contact_message_is_stored_and_reviewer_reads_it(api, reviewer):
    api.post("/public/contact", json={"name": "Asha", "email": "asha@test.dev", "topic": "demo", "message": "I would like a demo of the clinic queue."})
    msgs = api.get("/admin/messages", token=reviewer).json()
    assert any(m["email"] == "asha@test.dev" for m in msgs)
    api.post("/public/contact", json={"name": "A", "email": "bad", "message": "too short"}, expect=422)
    api.post("/public/contact", json={"name": "Asha", "email": "not-an-email", "message": "long enough message here"}, expect=400)


def test_contact_inbox_is_reviewer_only(api, new_patient):
    tok, _ = new_patient()
    api.get("/admin/messages", token=tok, expect=403)
    api.get("/admin/messages", expect=401)


def test_patient_cannot_be_reset_by_reviewer_without_email(api, reviewer, new_patient):
    tok, _ = new_patient()
    email = api.get("/auth/me", token=tok).json()["user"]["email"]
    r = api.post("/auth/forgot", json={"email": email}).json()
    assert r["ok"]
    assert all(x["email"] != email for x in api.get("/admin/password-resets", token=reviewer).json())


def test_unknown_email_gets_same_answer(api):
    a = api.post("/auth/forgot", json={"email": "nobody@test.dev"}).json()
    assert a["ok"] and "message" in a


def test_staff_reset_flow_single_use(api, reviewer, make_clinic):
    clinic = make_clinic()
    owner_email = api.get("/auth/me", token=clinic["owner"]).json()["user"]["email"]
    api.post("/auth/forgot", json={"email": owner_email})
    req = [x for x in api.get("/admin/password-resets", token=reviewer).json() if x["email"] == owner_email]
    assert req and req[0]["status"] == "requested"
    link = api.post(f"/admin/password-resets/{req[0]['id']}/issue", token=reviewer).json()["link"]
    token = link.split("token=")[1]
    api.post("/auth/reset", json={"token": token, "password": "Brand-new-77"}, expect=200)
    api.post("/auth/login", json={"email": owner_email, "password": "Brand-new-77"}, expect=200)
    api.post("/auth/reset", json={"token": token, "password": "Another-pass-88"}, expect=400)   # single use
    api.post("/auth/reset", json={"token": "x" * 40, "password": "Another-pass-88"}, expect=400)
