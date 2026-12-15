# Wires the Questions screens into App.tsx and turns on the Questions tab in rbac.ts.
# Makes a .bak backup of each file. Safe to run twice.
import pathlib
import shutil
import sys

APP = pathlib.Path("client/src/App.tsx")
RBAC = pathlib.Path("client/src/utils/rbac.ts")
LAZY = "const QuestionsPage = lazyWithRetry(() => import('./features/questions/QuestionsPage').then((m) => ({ default: m.QuestionsPage })));"
OLD_BRANCH = "(activeTab === 'questions' || activeTab === 'question-papers') ? ("
NEW_BRANCH = "activeTab === 'questions' ? (<QuestionsPage />) : (activeTab === 'question-papers') ? ("


def backup(p):
    shutil.copy(p, p.with_name(p.name + ".bak"))


if not APP.exists() or not RBAC.exists():
    sys.exit("Run this from E:\\erp-academics (client\\src not found).")

app = APP.read_text(encoding="utf-8")
if "features/questions/QuestionsPage" not in app:
    anchor = "const BoardMarksPage = lazyWithRetry("
    if app.count(anchor) != 1:
        sys.exit("Could not find the BoardMarksPage lazy import in App.tsx. Send me the lines around it.")
    nl = "\r\n" if "\r\n" in app else "\n"
    app = app.replace(anchor, LAZY + nl + anchor, 1)
if "activeTab === 'questions' ? (<QuestionsPage />)" not in app:
    if app.count(OLD_BRANCH) != 1:
        sys.exit("Could not find the Questions branch in App.tsx. Send me the lines around 'question-papers'.")
    app = app.replace(OLD_BRANCH, NEW_BRANCH, 1)
backup(APP)
APP.write_text(app, encoding="utf-8")
print("App.tsx updated (backup saved as App.tsx.bak)")

rb = RBAC.read_text(encoding="utf-8")
if "'questions'" not in rb.split("LIVE_TABS", 1)[1].split(";", 1)[0]:
    line_start = rb.index("export const LIVE_TABS")
    line_end = rb.index("]);", line_start)
    rb = rb[:line_end] + ", 'questions'" + rb[line_end:]
    backup(RBAC)
    RBAC.write_text(rb, encoding="utf-8")
    print("rbac.ts updated: 'questions' added to LIVE_TABS (backup saved as rbac.ts.bak)")
else:
    print("rbac.ts: 'questions' already in LIVE_TABS, no change.")
