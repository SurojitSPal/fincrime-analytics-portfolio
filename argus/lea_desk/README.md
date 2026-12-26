# ARGUS LEA requests desk (demo, fictional data)

Police and cyber cell request mails turned into a maker-checker queue of **debit freeze, mark lien, unmark lien and unfreeze**
actions, with SLA colours, conflict checks against each account's history, reply drafts and a hash-chained audit log.

**Fictional, for demonstration.** The mails are made up by `mails.py` (domains end in `.example`, the bank is "Demo Bank",
accounts start with 9999). The desk reads a local folder only. It is not connected to any mailbox, bank system or police
portal, and it never sends anything.

| | |
|---|---|
| Start | double-click `ARGUS_LEA_Desk.bat` (opens http://127.0.0.1:8774) |
| Link into ARGUS | `install\Link_Dashboard.bat` once (button in the dashboard's add-on strip + Command Center add-on); undo with `install\Unlink_Dashboard.bat` |
| Tests | `install\Run_Tests.bat` |
| Fresh demo inbox | sidebar → Reset the demo, or `python mails.py` |

## Files
- `lea_app.py` the desk (7 tabs: Overview, Inbox, Action queue, Account history, Reply drafts, Audit log, How it works)
- `mailreader.py` reads one mail: request type per account, amounts, LEA, FIR / acknowledgement no., dates, deadline, legal provision, confidence with reasons
- `store.py` queue, maker-checker steps, account positions, conflict checks, SLA ageing, reply draft, audit log
- `mails.py` writes the fictional inbox (40 mails: seeded history, open requests, a spoofed sender, a reminder, an unclear mail, info requests)
- `tour.py` guided tour, reusing the Command Center's tour script
- `look.py` the ARGUS navy look (text at least 14 px)
- `install/` linker for the dashboard and Command Center, the sidebar card, test runner
- `data/`, `state/` are made on first run and ignored by git
