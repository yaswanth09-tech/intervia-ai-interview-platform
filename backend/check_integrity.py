from app.services.integrity_service import summarize


def ev(t, rnd="mcq", q=1, away=None):
    return {"type": t, "round": rnd, "question_no": q, "at": "x", "away_seconds": away}


a = [ev("monitor_start"), ev("tab_switch", "mcq", 3), ev("returned", "mcq", 3, 12.5),
     ev("paste_blocked", "descriptive", 2), ev("window_blur", "descriptive", 2),
     ev("returned", "descriptive", 2, 5.0)]
b = [ev("tab_switch")] * 7
c = [ev("paste_blocked")] * 2 + [ev("returned", away=61.0)]

for events in (a, b, c, []):
    s = summarize(events)
    print(s["total"], s["away_seconds"], s["flag"])
print(summarize(a)["per_question"])