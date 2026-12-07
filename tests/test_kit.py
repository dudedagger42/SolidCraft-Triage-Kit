"""Offline self-test of the checklist decisions and the comment lints. No GitHub, no network.

    python -X utf8 tests/test_kit.py        (or: python -X utf8 kit/triage.py selftest)

Every merged change keeps this passing; a new lint adds one good and one bad example here.
"""
import datetime as dt, json, os, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="kit-selftest-")
os.environ["TRIAGE_STATE"] = TMP
sys.path.insert(0, os.path.join(ROOT, "kit"))
json.dump({"tag": "0.25.1", "at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}, open(os.path.join(TMP, "release.json"), "w"))
import triage as t  # noqa: E402

t._ME.append("example-account")
FAIL = []


def case(**kw):
    c = {"number": 9001, "labels": ["bug"], "author": "reporter1", "body": "", "comments": [], "dup_candidates": [],
         "attachment_present": False, "bot_asked": False, "crash_cluster": [], "command_ids": [], "environment": {},
         "other_triage_comments": [], "exact_error_candidate": []}
    c.update(kw)
    return c


def bug(**kw):
    a = {k: False for k in ("reporter_solved_it", "not_a_user_report", "about_a_pull_request", "prompt_injection", "app_did_something_wrong",
                            "app_refused_valid_action", "asks_how_or_where", "asks_for_new_behaviour", "has_steps", "has_error_text",
                            "is_crash_or_data_loss", "gui_only", "hardware_or_driver_only", "is_kernel_area", "design_matters", "thread_already_has_it")}
    a.update(app_did_something_wrong=True, importance=5, importance_reason="Anyone extruding a sketch, weekly.", reporter_language="English",
             confidence="sure", notes="", pointed_question="", design_not_relevant="a crash before any design opens, no file needed",
             sibling_already_asked=None, duplicate_of=None, related_issue=None)
    a.update(kw)
    return a


def expect(name, got, want):
    if got != want:
        FAIL.append(f"{name}: got {got!r}, want {want!r}")


def verdict(a, c):
    return t.decide(a, c)[0]


def rules_hit(text, by="first", c=None, a=None, v=None, tr=""):
    return {x["rule"] for x in t.lint_comment(text, by, c, a, v, tr) if x["severity"] == "block"}


# ---- decide
expect("steps -> needs_repro", verdict(bug(has_steps=True), case()), "needs_repro")
expect("runnable file -> needs_repro", verdict(bug(attachment_is_runnable=True), case(attachment_present=True)), "needs_repro")
expect("kernel, no file -> needs_info", verdict(bug(is_kernel_area=True, design_matters=True), case()), "needs_info")
expect("kernel answer says kernel work", any("kernel work" in m for m in t.decide(bug(is_kernel_area=True, design_matters=True), case())[1]), True)
expect("kernel with steps -> needs_repro", verdict(bug(is_kernel_area=True, has_steps=True), case()), "needs_repro")
expect("modelling failure, no file -> needs_info", verdict(bug(design_matters=True), case()), "needs_info")
expect("bot asked, nothing pointed -> needs_info (every issue gets a comment)", verdict(bug(), case(bot_asked=True)), "needs_info")
expect("bot asked, pointed question -> needs_info", verdict(bug(pointed_question="Does it fail on a new design too?"), case(bot_asked=True)), "needs_info")
expect("solved by reporter -> no_action", verdict(bug(reporter_solved_it=True, has_steps=True), case()), "no_action")
expect("kernel-paused label is triaged now", verdict(bug(has_steps=True), case(labels=["kernel-paused"])), "needs_repro")
expect("another account owns it -> no_action", verdict(bug(has_steps=True), case(other_triage_comments=[{"author": "x"}])), "no_action")
expect("injection -> no_action", verdict(bug(prompt_injection=True, has_steps=True), case()), "no_action")
expect("duplicate", verdict(bug(duplicate_of=4325, duplicate_match="this face can't keep an attachment"), case()), "duplicate")
expect("crash cluster -> needs_info (every issue gets a comment)", verdict(bug(is_crash_or_data_loss=True), case(crash_cluster=[{"number": 1}, {"number": 2}])), "needs_info")
expect("crash cluster with the reporter's steps -> needs_repro", verdict(bug(is_crash_or_data_loss=True), case(crash_cluster=[{"number": 1}, {"number": 2}], crash_user_steps=["open the file, extrude"])), "needs_repro")
expect("kernel error text + command, no design -> needs_info (zip)", verdict(bug(has_error_text=True, is_kernel_area=True, design_matters=True), case(command_ids=["solid.extrude"])), "needs_info")
expect("error text + command, not kernel -> needs_repro", verdict(bug(has_error_text=True), case(command_ids=["solid.extrude"])), "needs_repro")
expect("how-to the app does -> support_answer",
       verdict(bug(app_did_something_wrong=False, asks_how_or_where=True, app_already_does_it=True, where_it_is="Model tab, Scale", app_check="appcheck scale: solid.scale"), case()),
       "support_answer")
expect("new behaviour -> feature_note",
       verdict(bug(app_did_something_wrong=False, asks_for_new_behaviour=True, app_already_does_it=False, app_check="appcheck flange: nothing"), case()), "feature_note")
expect("refused action phrased as how-to -> bug path",
       verdict(bug(app_did_something_wrong=False, app_refused_valid_action=True, asks_how_or_where=True, has_steps=True, app_check="x" * 12), case()), "needs_repro")
expect("sibling asked -> needs_info pointer", verdict(bug(sibling_already_asked=6690), case()), "needs_info")

# ---- validate
expect("validate: bad duplicate number", any("D1" in b for b in t.validate(bug(duplicate_of=12345, duplicate_match="x" * 10), case())), True)
expect("validate: cannot-download excuse",
       any("E3" in b for b in t.validate(bug(attachment_is_runnable=False, attachment_not_runnable="I cannot download the zip file here"), case(attachment_present=True))), True)
expect("validate: clean bug", t.validate(bug(), case()), [])

# ---- lints: bad examples must block with the named rule
C = case(environment={"version": "0.25.1", "os": "Windows 11", "renderer": "GPU, RTX 3060"})
bad = [
    ("S01", "**Triage by dudedagger42:** Which command failed?"),
    ("R034", "Verified by dudedagger42. Which command failed?"),
    ("R002", "Thanks for the report. Which command failed?"),
    ("R001", "We will look at it. Which command failed?"),
    ("R003", "I reproduced it on 0.25.1."),
    ("R005", "As a workaround, try a smaller radius."),
    ("R008", "I can't download the zip file. Could you paste the error?"),
    ("R009", "Could you attach the .solidcraft file?"),
    ("R026", "This is logged as a feature request."),
    ("R029", "Could you share more details?"),
    ("R030", "This looks like a P1 to me."),
    ("R033", "Could not reproduce here."),
    ("R022", "Which SolidCraft version are you on?"),
    ("Q01", "Which command failed? And which face?"),
    ("G01", "Which the the command failed?"),
    ("G03", "Which command failed and"),
    ("V01", "Does it still happen on 0.24.1?"),
    ("P01", r"Open C:\Users\someone\Desktop\part.zip and check it."),
    ("M01", "@somemaintainer, which command failed?"),
    ("R017", "The report says Extrude fails. Which profile?"),
]
for rule, text in bad:
    hit = rules_hit(text, c=C, a=bug(), v="needs_info")
    if rule not in hit:
        FAIL.append(f"lint {rule} did not block: {text!r} (got {sorted(hit)})")

good = [
    ("Which step fails: the Extrude itself, or the Fillet after it?", False),
    ("Could you zip the design (right-click the .solidcraft file, Compress to ZIP) and drag the .zip into a comment?", True),
    ("Does it still happen on the current release, 0.25.1?", False),
]
for text, dm in good:
    hit = rules_hit(text, c=C, a=bug(design_matters=dm), v="needs_info")
    if hit:
        FAIL.append(f"good text blocked by {sorted(hit)}: {text!r}")

expect("R003 accepts the sentence decide requires", "R003" in rules_hit("Which step fails? If nobody can run it yet: " + t.CANT_RUN, c=C, a=bug(), v="needs_info"), False)
# kernel and repro lints
expect("K01: kernel framing on a non-kernel bug", "K01" in rules_hit("This is kernel work in Solidcore. Which face?", c=C, a=bug(), v="needs_info"), True)
expect("R027: says kernel work is paused", "R027" in rules_hit("This is kernel work, paused upstream (#3992).", c=C, a=bug(is_kernel_area=True), v="kernel_describe"), True)
expect("Z01: modelling failure without zip", "Z01" in rules_hit("Which profile did you extrude?", c=C, a=bug(design_matters=True), v="needs_info"), True)
expect("Z01 yields to Z02 on a GUI report", "Z01" in rules_hit("Which element did you edit?", c=C, a=bug(design_matters=True, gui_only=True), v="needs_info"), False)
expect("Z02: zip on a crash", "Z02" in rules_hit("Could you zip the design and drag the .zip into a comment?", c=C, a=bug(is_crash_or_data_loss=True), v="needs_info"), True)
rep = "Reproduced on 0.25.1: solid.fillet radius 2 fails with 'no result'; radius 1 works. Root cause (likely): crates/kernel/src/blend.rs `fillet_edges`, the rolling ball leaves the face."
expect("repro clean", rules_hit(rep, by="repro", c=C, a={}, v="reproduced"), set())
expect("R039: needs-to-be-reproduced is not a claim", "R039" in rules_hit(t.CANT_RUN + " The report is from Linux.", by="repro", c=C, a={}, v="could_not_test"), False)
expect("R039: claim without build", "R039" in rules_hit("Reproduced it. Root cause (unknown): ruled out a.", by="repro", c=C, a={}, v="reproduced"), True)
# v2.37: never say we lack a build; no apologies (maintainer on #19078/#19105, 2026-11-18)
for bad in ("Reproduced on 0.40.0-rc.3 (I have no 0.44.1 build): step 5 fails. Root cause (unknown): ruled out a.",
            "Result: could not test; drawing.image.add is on main and in no build I have.",
            "Not reproduced; the newest build I have is 0.40.0-rc.3.", "I can't test on 0.25.1 here.",
            "I couldn't get a 0.45.0-rc.3 build.", "No 0.42.0 or 0.43.0 build here."):
    expect(f"R040 blocks {bad[:40]!r}", "R040" in rules_hit(bad, by="repro", c=C, a={}, v="reproduced"), True)
for good in ("Tested on 0.25.1: your six steps build with no error, rc: 0.", "On 0.45.0-rc.3 (newest): step 5 fails.",
             "I could not get the fillet to build on 0.25.1 at any radius above 2 mm.", t.CANT_RUN,
             "Which build did you use: the installer or the portable zip?"):
    expect(f"R040 passes {good[:40]!r}", "R040" in rules_hit(good, by="repro", c=C, a={}, v="reproduced"), False)
expect("R041: apology", "R041" in rules_hit("Sorry, which step fails?", c=C, a=bug(), v="needs_info"), True)
expect("build order: release > rc > nightly", sorted(["0.45.0", "0.45.0-rc.10", "0.45.0-rc.3", "0.45.0-nightly.20261118.144.1", "0.44.1"], key=t.build_key),
       ["0.44.1", "0.45.0-nightly.20261118.144.1", "0.45.0-rc.3", "0.45.0-rc.10", "0.45.0"])
# v2.38: X04, the current release must be the build it ran on, not an aside (the X02 loophole)
X04 = lambda s: "X04" in rules_hit(s, by="repro", c=C, a={}, v="reproduced")
expect("X04: '(I have no 0.25.1 build)' is not a run", X04("Reproduced on 0.24.0 (I have no 0.25.1 build): step 5 fails. Root cause (unknown): ruled out a."), True)
expect("X04: negation in the clause", X04("I could not test on 0.25.1, so this ran on 0.24.0: step 5 fails. Root cause (unknown): ruled out a."), True)
expect("X04: 'the change is in 0.25.1' is not a run", X04("Reproduced on 0.24.0; the change is in 0.25.1. Root cause (unknown): ruled out a."), True)
expect("X04: Tested on", X04("Tested on 0.25.1: step 5 fails. Root cause (unknown): ruled out a."), False)
expect("X04: Reproduced on", X04("Reproduced on 0.25.1: step 5 fails. Root cause (unknown): ruled out a."), False)
expect("X04: newer rc counts", X04("On 0.26.0-rc.3 (newest): step 5 fails; 0.25.1 lacks the command. Root cause (unknown): ruled out a."), False)
expect("X04: Not reproduced on", "X04" in rules_hit("Not reproduced on 0.25.1: the six steps build, rc: 0.", by="repro", c=C, a={}, v="not_reproduced"), False)
expect("X04: on main", X04("Reproduced on main 7871492a6b and 0.25.1 is older. Root cause (unknown): ruled out a."), False)
expect("X01: no root cause", "X01" in rules_hit("Reproduced on 0.25.1: it fails.", by="repro", c=C, a={}, v="reproduced"), True)
expect("X03: could_not_test wording", "X03" in rules_hit("No display here.", by="repro", c=C, a={}, v="could_not_test"), True)
expect("L01: missing translation", "L01" in rules_hit("Which step fails?", c=C, a=bug(reporter_language="French"), v="needs_info"), True)

# ---- wrap: header from the account, marker carries the version
w = t.wrap("Which step fails?")
expect("wrap header", w.startswith("**Triage by example-account:** Which step fails?"), True)
expect("wrap marker", f"<!-- solidcraft-triage-kit v{t.VERSION} https://github.com/{t.KIT_REPO} -->" in w, True)
expect("marker parsed", bool(t.MARKER_RE.search(w)), True)
t.CFG["shard"] = [1, 2]
expect("shard keeps odd", [n for n in (6400, 6401, 6402, 6403) if t.in_shard(n)], [6401, 6403])
t.CFG.pop("shard")
expect("no shard keeps all", t.in_shard(6400), True)
for row in ({"issue": 6400, "event": "claim"}, {"issue": 6401, "event": "claim"}, {"issue": 6401, "event": "unclaim"}):
    t.jl_append(os.path.join(t.LOGS, "claims.jsonl"), row)
expect("claimed here", [n for n in (6400, 6401, 6402) if t.claimed_here(n)], [6400])
r = t.wrap("Does 0.25.1 still fail?", head=False)
expect("reply has no header", r.startswith("Does 0.25.1 still fail?") and not t.HEADER_RE.search(r), True)
expect("reply still marked as triage", t.is_triage(r), True)
expect("old marker parsed", bool(t.MARKER_RE.search("<!-- solidcraft-triage-kit v2.0 -->")), True)
t._ME[:] = t._ME or ["tester"]
expect("fail-id line added", t.wrap("x", fid="40101").endswith("<!-- sc-fail-id v0 40101 -->"), True)
expect("fail-id keeps the kit marker", bool(t.MARKER_RE.search(t.wrap("x", fid="40101"))), True)
expect("bad fail-id dropped", "sc-fail-id" in t.wrap("x", fid="4g1"), False)
expect("no fail-id, no line", "sc-fail-id" in t.wrap("x"), False)
expect("fail-id format", [bool(t.FAIL_ID_RE.match(x)) for x in ("40101", "0A10F3", "4010", "40l01", "abcde")], [True, True, False, False, False])
expect("fail-id v1 marker", t.wrap("x", fid="40103A1C4F8").endswith("<!-- sc-fail-id v1 40103A1C4F8 -->"), True)
_fc = {"title": "FILLET: operation failed", "body": 'error "SMLib fillet: operation: the blend failed (status 1001): the fillet body is not built: Fillet Surface Computation Failure"'}
expect("fail-id v1 from a quoted message", t.fail_code({"tt": "40", "mm": "10", "error": "quoted", "error_text": "SMLib fillet: operation: the blend failed (status 1001): the fillet body is not built: Fillet Surface Computation Failure"}, _fc)[0], "40103A1C4F8")
expect("fail-id v1: a quote not in the report counts as mentioned", t.fail_code({"tt": "40", "mm": "10", "error": "quoted", "error_text": "something else entirely went wrong"}, _fc)[0], "4010F000000")
expect("fail-id v1: no message", t.fail_code({"tt": "04", "mm": "E2", "error": "none", "error_text": ""}, _fc)[0], "04E20000000")
# repro submits build the v1 ID too (2026-11-16: repro posts carried no fail ID)
import argparse as _ap  # noqa: E402
os.makedirs(t.CASES, exist_ok=True)
json.dump(dict(_fc, number=99001, labels=[], comments=[], state="OPEN", author="someone"), open(os.path.join(t.CASES, "99001.json"), "w", encoding="utf-8"))
json.dump({"fail": {"tt": "40", "mm": "10", "error": "quoted", "error_text": "SMLib fillet: operation: the blend failed (status 1001): the fillet body is not built: Fillet Surface Computation Failure"}},
          open(os.path.join(t.CASES, "99001.answers.json"), "w", encoding="utf-8"))
open(os.path.join(t.CASES, "99001.comment.md"), "w", encoding="utf-8").write("Result: reproduced on main with your steps. Root cause (unknown): not traced.")
try:
    t.cmd_submit(_ap.Namespace(n=99001, by="sonnet", comment=None, translation=None, result="reproduced", p0=None))
except SystemExit:
    pass
_q = json.load(open(os.path.join(t.QUEUE, "99001.json"), encoding="utf-8"))
expect("fail-id v1 on a repro submit", _q["answers"].get("fail_id"), "40103A1C4F8")
expect("note status parsed", t.MARKER_RE.search(t.wrap("Reproducing on 0.25.1.", status="reproducing")).group(2), "reproducing")

# ---- translations: a posted comment's appended translation is linted apart (#7678 false positives)
zh = "A rectangular pattern taking minutes is kernel work. Does it still take minutes with only Extrude2 patterned?"
posted = zh + "\n\n**(Chinese (Simplified))** 阵列运算属于内核计算。是否仍然要等几分钟？"
body, tr = t.split_translation(posted)
expect("split: text", body, zh)
expect("split: translation", tr.endswith("？"), True)
expect("R027: plain kernel line with a translation passes", "R027" in rules_hit(posted, by="repro", c=C, a={}, v="needs_info"), False)
expect("R027: still fires with no question", "R027" in rules_hit("Kernel work is paused upstream (#3992).", by="repro", c=C, a={}, v="kernel_describe"), True)
expect("G03: full-width question mark ends a sentence", "G03" in rules_hit("是否仍然？", by="repro", c=C, a={}, v="needs_info"), False)

# ---- M02: never ask for a recording the thread already has (#6408 dry run); L03: replies in the reporter's language
vid = dict(C, body="Steps: edit a face. https://github.com/user-attachments/assets/e5f60e10-66cf-49c3-a0c5-f9b2fe5452f7", comments=[])
expect("M02: recording already attached", "M02" in rules_hit("Which element did you edit? A short recording of the bodies would show it.", c=vid, a=bug(), v="needs_info"), True)
expect("M02: no media in thread", "M02" in rules_hit("Which element did you edit? A short recording of the bodies would show it.", c=dict(C, body="x", comments=[]), a=bug(), v="needs_info"), False)
expect("non-Latin reply", t.non_latin_share("cache/thumbnail.png 已存缩略图，会在每次保存时自动更新吗") > 0.3, True)
expect("English reply", t.non_latin_share("Does it update on every save?") > 0.3, False)

# ---- dry run: every GitHub write is recognised
expect("write: reaction", t.gh_is_write(("api", "repos/x/issues/1/reactions", "-X", "POST", "-f", "content=eyes")), True)
expect("write: implicit POST", t.gh_is_write(("api", "repos/x/issues/1/comments", "-f", "body=x")), True)
expect("write: issue comment", t.gh_is_write(("issue", "comment", "5", "-R", "x")), True)
expect("read: api GET", t.gh_is_write(("api", "repos/x/issues/1/comments")), False)
expect("read: issue list", t.gh_is_write(("issue", "list", "-R", "x")), False)
expect("signer", t.signer(w), "example-account")
expect("note marker", "status=reproducing" in t.wrap("Reproducing on 0.25.1.", status="reproducing"), True)


# ---- MULTI.md 6a: could not run it -> reproducer wanted; a listed reproducer claims and posts the one other comment
def cmt(who, body, at):
    return {"author": {"login": who}, "body": body, "createdAt": at, "authorAssociation": "NONE"}


old_ago = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
t1 = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
t2 = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
want = cmt("other-account", "**Triage by other-account:** Steps are clear. " + t.CANT_RUN + "\n\n" + t.MARKER.replace(" -->", " status=repro_wanted -->"), t1)
expect("repro wanted parsed", t.repro_wanted([want])[1], None)
expect("plain triage is not repro wanted", t.repro_wanted([cmt("other-account", t.wrap("Which file?"), t1)]), None)
repro = cmt("example-account", t.wrap("Reproduced on 0.25.1: it crashes."), t2)
expect("reproducer's comment found", t.repro_wanted([want, repro])[1]["author"]["login"], "example-account")
xref = lambda repo, num: {"event": "cross-referenced", "source": {"issue": {
    "number": num, "state": "open", "pull_request": {"url": "pr"}, "repository": {"full_name": repo},
    "repository_url": "https://api.github.com/repos/" + repo}}}
expect("linked PR: other repo's PR not counted", t.prs_in_timeline([xref("someone/stress-corpus", 112)]), [])
expect("linked PR: own repo's PR counted", t.prs_in_timeline([xref(t.REPO, 18308)]), [18308])
t.linked_prs, t.maintainers = (lambda n: []), (lambda: set())
issue = {"state": "OPEN", "labels": [], "author": {"login": "reporter1"}, "createdAt": old_ago, "comments": [want]}
t.reactions = lambda n, content: [{"user": {"login": "other-account"}, "created_at": t1, "id": 1}] if content == "rocket" else []
t.eyes = lambda n: []
st = t.claim_state(9001, issue)
expect("repro wanted: free for a reproducer", (st["ok"], st["reason"]), (True, "free (reproducer wanted)"))
t.eyes = lambda n: [{"user": {"login": "example-account"}, "created_at": t2, "id": 2}]
expect("repro wanted: reproducer's 👀 holds it", t.claim_state(9001, issue)["mine"], True)
t.eyes = lambda n: [{"user": {"login": "example-account"}, "created_at": old_ago, "id": 2}]
expect("repro wanted: a 👀 from before the ask does not count", t.claim_state(9001, issue)["mine"], None)
_own = dict(cmt(t.me(), t.wrap("Reproducing on 0.44.1."), t2), authorAssociation="COLLABORATOR")
_st = t.claim_state(9002, dict(issue, comments=[_own]))
expect("our own collaborator comment is not a maintainer reply", _st["reason"] != "a maintainer replied", True)
st = t.claim_state(9001, dict(issue, comments=[want, repro]))
expect("after the reproduction the reproducer owns it", (st["holder"], st["mine"]), ("example-account", True))
t.REPRODUCERS = os.path.join(TMP, "reproducers.json")
json.dump({"reproducers": [{"account": "a1", "platforms": ["windows"], "ping": True}, {"account": "a2", "platforms": ["linux"], "ping": True},
                           {"account": "a3", "platforms": ["windows", "linux"], "ping": False}, {"account": "example-account", "platforms": ["windows"], "ping": True}]},
          open(t.REPRODUCERS, "w"))
expect("pings: OS match, opted in, never yourself", t.pick_reproducers(4, "Windows 11", {"example-account"}), ["a1"])
expect("pings: linux", t.pick_reproducers(4, "Ubuntu 24.04", {"example-account"}), ["a2"])
expect("kit's own list parses", all("account" in r for r in json.load(open(os.path.join(ROOT, "reproducers.json"), encoding="utf-8"))["reproducers"]), True)


# ---- claims on one account: expired 👀 of this account are taken over; an issue the account opened can be claimed
import argparse  # noqa: E402

ago = lambda m: (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:%SZ")
CALLS, POST_STATUS, EYES = [], ["HTTP/2.0 201 Created"], {}
saved = (t.gh, t.eyes, t.issue_live, t.time.sleep)


def fake_gh(*args, inp=None):
    if t.dry_run() and t.gh_is_write(args):
        return ""
    CALLS.append(args)
    if "DELETE" in args:
        n, rid = args[1].split("/")[-3], int(args[1].split("/")[-1])
        EYES[int(n)] = [r for r in EYES.get(int(n), []) if r["id"] != rid]
    elif "POST" in args:
        n = int(args[2].split("/")[-2])
        if POST_STATUS[0].endswith("201 Created"):
            EYES.setdefault(n, []).append({"user": {"login": "example-account"}, "created_at": ago(0), "id": 900 + len(CALLS)})
        return POST_STATUS[0] + "\n\n{}"
    return ""


ISSUES = {}
t.gh, t.eyes, t.time.sleep = fake_gh, (lambda n: list(EYES.get(n, []))), (lambda s: None)
t.issue_live = lambda n: ISSUES[n]


def eye(who, at, rid):
    return {"user": {"login": who}, "created_at": at, "id": rid}


def run_claim(n):
    CALLS.clear()
    try:
        t.cmd_claim(argparse.Namespace(n=n))
        return "ok"
    except SystemExit as e:
        return str(e)


def last_events(n):
    return [r["event"] for r in t.jl_read(os.path.join(t.LOGS, "claims.jsonl")) if r.get("issue") == n]


# 3: the issue author is this account (#11997): its own 👀 is a claim; another author's 👀 still is not
ISSUES[7101] = {"state": "OPEN", "labels": [], "author": {"login": "example-account"}, "createdAt": old_ago, "comments": []}
EYES[7101] = [eye("example-account", ago(2), 1)]
st = t.claim_state(7101, ISSUES[7101])
expect("own issue: own 👀 holds it", (st["holder"], st["mine"]), ("example-account", True))
EYES[7101] = []
expect("own issue: claim keeps its reaction", (run_claim(7101), len(EYES[7101]), last_events(7101)[-1]), ("ok", 1, "claim"))
ISSUES[7102] = {"state": "OPEN", "labels": [], "author": {"login": "reporter1"}, "createdAt": old_ago, "comments": []}
EYES[7102] = [eye("reporter1", ago(2), 1)]
expect("author's 👀 (another account) is not a claim", t.claim_state(7102, ISSUES[7102])["holder"], None)

# 2: a peer worker's 👀 (same account) older than the expiry, no comment after it: taken over, with a log line
EYES[7102] = [eye("example-account", ago(140), 5)]
st = t.claim_state(7102, ISSUES[7102])
expect("expired own 👀: free, stale", (st["ok"], st["mine"], len(st["own_stale"])), (True, None, 1))
expect("expired own 👀: claim takes it over", run_claim(7102), "ok")
expect("takeover: old 👀 deleted first, then a new one", [c[c.index("-X") + 1] for c in CALLS if "-X" in c], ["DELETE", "POST"])
expect("takeover logged before the claim", last_events(7102)[-2:], ["takeover", "claim"])
expect("takeover: now held here", run_claim(7102), "ok")
expect("takeover: no second reaction", [c for c in CALLS if "POST" in c or "DELETE" in c], [])
EYES[7103] = [eye("example-account", ago(140), 6)]
ISSUES[7103] = dict(ISSUES[7102], comments=[])
POST_STATUS[0] = "HTTP/2.0 200 OK"  # a peer re-added it between our delete and our post
expect("takeover race: a peer re-claimed first", "claimed it a moment ago" in run_claim(7103), True)
POST_STATUS[0] = "HTTP/2.0 201 Created"
EYES[7104] = [eye("example-account", ago(3), 7)]
ISSUES[7104] = dict(ISSUES[7102], comments=[])
expect("a live peer 👀 still refuses", "another worker on this account holds it" in run_claim(7104), True)
ISSUES[7105] = dict(ISSUES[7102], comments=[cmt("example-account", "/note", ago(100))])
EYES[7105] = [eye("example-account", ago(140), 8)]
expect("an old 👀 followed by our comment still holds", t.claim_state(7105, ISSUES[7105])["mine"], True)

# 1: a thread this account owns by comment: a 👀 from before its last comment, or expired after it, does not block
mine_c = cmt("example-account", t.wrap("Which file?"), ago(300))
ISSUES[7106] = dict(ISSUES[7102], comments=[mine_c, cmt("reporter1", "here", ago(60))])
EYES[7106] = [eye("example-account", ago(2900), 9), eye("example-account", ago(30), 10)]
t.jl_append(os.path.join(t.LOGS, "claims.jsonl"), {"ts": ago(400), "issue": 7106, "event": "unclaim"})
st = t.claim_state(7106, ISSUES[7106])
expect("own thread: old 👀 are stale", (st["mine"], st["own_live"], len(st["own_stale"])), (True, [], 2))
expect("own thread: re-claim after unclaim", (run_claim(7106), len(EYES[7106]), last_events(7106)[-2:]), ("ok", 1, ["takeover", "claim"]))
EYES[7107] = [eye("example-account", ago(5), 11)]
ISSUES[7107] = dict(ISSUES[7106])
t.jl_append(os.path.join(t.LOGS, "claims.jsonl"), {"ts": ago(400), "issue": 7107, "event": "claim"})
expect("own thread: a fresh 👀 after our old claim is a peer's", "another worker" in run_claim(7107), True)
EYES[7108] = []
ISSUES[7108] = dict(ISSUES[7106])
os.environ["TRIAGE_DRY_RUN"] = "1"
expect("dry run: no reaction, no log", (run_claim(7108), CALLS, last_events(7108)), ("ok", [], []))
del os.environ["TRIAGE_DRY_RUN"]

# round start: this checkout's own expired claims are released; used or replaced ones are not deleted
for n, m in ((7201, 40), (7202, 40), (7203, 40), (7204, 5)):
    t.jl_append(os.path.join(t.LOGS, "claims.jsonl"), {"ts": ago(m), "issue": n, "event": "claim"})
    ISSUES[n] = dict(ISSUES[7102], comments=[])
EYES[7201] = [eye("example-account", ago(40), 21)]
EYES[7202] = [eye("example-account", ago(40), 22)]
t.jl_append(t.POSTED, {"ts": ago(30), "issue": 7202})
EYES[7203] = [eye("example-account", ago(4), 23)]  # a peer took it over
EYES[7204] = [eye("example-account", ago(5), 24)]
CALLS.clear()
t.release_expired()
expect("round start: expired own claim removed", (EYES[7201], last_events(7201)[-1]), ([], "unclaim"))
expect("round start: a used claim is kept", (len(EYES[7202]), last_events(7202)[-1]), (1, "claim"))
expect("round start: a peer's newer 👀 is kept", (len(EYES[7203]), last_events(7203)[-1]), (1, "unclaim"))
expect("round start: a young claim is kept", (len(EYES[7204]), last_events(7204)[-1]), (1, "claim"))
expect("round start: only claim API calls", {c[0] for c in CALLS}, {"api"})
t.gh, t.eyes, t.issue_live, t.time.sleep = saved


# v2.26: developer work items (the solidcore issues moved in on 2026-11-08) are not inbox reports
WI = lambda who, body: {"author": {"login": who}, "body": body}
expect("work item: listed developer, no report sections", t.is_work_item(WI("bherbruck", "kernel_cases: a case runs past 180 s")), True)
expect("work item: listed developer filing an app report", t.is_work_item(WI("bherbruck", "## Actual behavior" + chr(10) + "Extrude fails")), False)
expect("work item: a user with no sections is still a report", t.is_work_item(WI("reporter1", "it crashes")), False)
expect("work item: no body", t.is_work_item(WI("ChrisNourse", None)), True)

def main():
    for f in FAIL:
        print("FAIL", f)
    print(f"selftest: {len(FAIL)} failure(s)")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
