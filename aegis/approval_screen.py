"""AEGIS approval screen (Streamlit). Same rules as the command line: the queue
refuses agents, makers approving their own work, one person signing two roles,
and any item whose content changed after it was submitted.

  streamlit run aegis/approval_screen.py --server.address 127.0.0.1 -- --home aegis_data --repo .
"""
from __future__ import annotations

import argparse
import json
import sys

import streamlit as st

from agentcore.approvals import ApprovalError

from aegis.workspace import Workspace

ap = argparse.ArgumentParser()
ap.add_argument("--home", default="aegis_data")
ap.add_argument("--repo", default=".")
args, _ = ap.parse_known_args(sys.argv[1:])

st.set_page_config(page_title="AEGIS approvals", layout="wide")
ws = Workspace(args.home, args.repo)
st.title("AEGIS approvals")
st.caption("Agents propose. Only the named people below can approve. Every decision is written to the audit trail.")

v = ws.audit.verify()
(st.success if v["ok"] else st.error)(f"Audit trail {'unbroken' if v['ok'] else 'BROKEN'}: {v['entries']} entries.")

items = ws.queue.list(status="pending")
if not items:
    st.info("Nothing waiting for a decision.")
    st.stop()

labels = {f"{i['id']}  |  {i['title']}": i for i in items}
choice = st.selectbox("Waiting for a decision", list(labels))
item = labels[choice]
done = {d["role"] for d in item["decisions"]}
st.write(f"**Kind:** {item['kind']}  **System:** {item['subject']}  **Made by:** {item['maker']}  "
         f"**Still needs:** {', '.join(r for r in item['required_roles'] if r not in done)}")
with st.expander("Full content", expanded=True):
    st.json(item["payload"])

people = [p["name"] for p in json.load(open(f"{ws.config_dir}/people.json", encoding="utf-8"))["people"]]
c1, c2 = st.columns(2)
person = c1.selectbox("You are", people)
role = c2.selectbox("Signing as", ws.roster.roles_of(person) or ["(no role)"])
note = st.text_input("Note (why)")
b1, b2 = st.columns(2)
for col, label, decision in ((b1, "Approve", "approve"), (b2, "Reject", "reject")):
    if col.button(label, use_container_width=True):
        try:
            res = ws.queue.decide(item["id"], person, role, decision, note)
            st.success(f"Recorded. Status now {res['status']}.")
        except ApprovalError as exc:
            st.error(str(exc))
