# LEA requests desk: runbook (plain steps)

**What it is.** A new ARGUS add-on. It reads police and cyber cell request mails and turns them into a queue of
debit freeze, mark lien, unmark lien and unfreeze actions, worked maker-checker, with SLA colours, conflict checks,
reply drafts and an audit log. **All mails are fictional** (made up by the desk itself). It is not connected to any
mailbox, bank system or police portal and it never sends anything.

Port: **8774**. Folder: `argus\lea_desk`. Built on Streamlit 1.51 (your laptop's version), against the repo as pushed on 26 Dec (Command Center text update).

---

## 1. Put the files in place (once)
1. Open your repo folder: `Documents\GitHub\fincrime-analytics-portfolio`.
2. Unzip `argus_lea_desk.zip` **into that folder**. The zip already contains the `argus\lea_desk\...` path, so the files land in
   `argus\lea_desk`. If Windows asks to replace files, say yes (only lea_desk files are in the zip).

## 2. Run the tests (once, about 1 minute)
1. Open `argus\lea_desk\install`.
2. Double-click `Run_Tests.bat`.
3. The last line should say **27 passed**. Close the window.

## 3. Link it into ARGUS (once)
1. In the same `install` folder, double-click `Link_Dashboard.bat`.
2. It should say **Linked**. It adds three small things and nothing else:
   - a "🚔 Start LEA desk" button in the add-on strip along the top of the ARGUS dashboard,
   - a line in `ARGUS_Dashboard.bat` so the desk starts with the dashboard,
   - a "LEA requests desk" line in the Command Center's Add-ons list.
3. Running it again says "Already linked" and changes nothing. To take it out again: `Unlink_Dashboard.bat`.

## 4. Open the desk
Any one of these:
- Double-click `argus\lea_desk\ARGUS_LEA_Desk.bat`, or
- in the add-on strip along the top of the ARGUS dashboard press **🚔 Start LEA desk**, then **🚔 LEA desk ↗**, or
- in the Command Center, Add-ons, press **Start** next to LEA requests desk, then **Open**.

The first start writes 40 fictional mails (about 2 seconds).

## 5. A five-minute demo (what to click)
1. **Overview**: headline numbers, requests per day, ageing, "Needs attention now".
2. **Inbox**: the blue notice shows new mails. Press **Simulate a new LEA mail** to watch a notification arrive.
   Open the mail from `po1ice.example`: it is **Low** confidence because the sender domain is not on the known list
   (fake police mails are a known way to get mule accounts released).
3. **Action queue**: tick **Only conflicts**. Pick an **Unfreeze** that says "also frozen under". Press **Propose to checker**
   (you are "Maker A").
4. In the sidebar change your name to **Checker B** and role to **Checker**. Pick the same action. Try **Approve**: it asks
   for the reviewed tick and a remark. Tick it, write the reason, approve.
5. **Account history**: the account still shows one freeze, under the other case.
6. **Reply drafts**: the draft says the account continues under debit freeze in the other case. It is a draft only.
7. **Audit log**: every step with who and when; the green line says the chain is intact.
8. **Take the tour** in the sidebar walks through each tab.

Reset any time: sidebar, **Reset the demo**.

## 6. Push to GitHub
Commit these (GitHub Desktop lists them):
- `argus/lea_desk/` (all files; `data/` and `state/` are ignored by git and never pushed)
- `argus/dashboard/addon_strip.py`, `argus/dashboard/ARGUS_Dashboard.bat`, `argus/dashboard/lea_desk_link.py`
- `argus/command_center/addons.py`

Suggested commit message: `ARGUS LEA requests desk: fictional LEA mails to freeze, lien and unfreeze queue with maker-checker`

No real data is used anywhere in this add-on.

## If something goes wrong
| What you see | What to do |
|---|---|
| "Could not find Anaconda or Miniconda" | Ask Claude to adjust the .bat file for your Python location |
| "needs streamlit, plotly and pandas" | Run `ARGUS_Dashboard.bat` once, then try again |
| Link_Dashboard says "not the version this was written for" | Nothing was changed. Ask Claude to check `dashboard\addon_strip.py` |
| Desk does not open from the dashboard card | Double-click `ARGUS_LEA_Desk.bat` instead |
| Port 8774 already in use | Close the minimised "ARGUS LEA desk server" window and start again |
