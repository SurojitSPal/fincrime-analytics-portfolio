"""Typology library for the ARGUS Scenario lab.

Each typology is a money-mule pattern described in public sources (FATF, Europol,
I4C/MHA public advisories, RBI and NPCI public notices). The lab plants these
patterns into fictional customers so a scenario rule can be tested against a
known answer key. Nothing here comes from any bank's internal data.

Every typology also has a "look-alike": genuine customers whose behaviour
resembles the pattern for an innocent reason. Look-alikes are what create
false alerts in real life, so a fair test must include them.
"""
from __future__ import annotations

TYPOLOGIES = {
    "T1": dict(
        name="Rapid in, ATM cash-out",
        family="Cash-out",
        story="Many unrelated people send money into one account within a day or three; most of it leaves "
              "as ATM card withdrawals within hours, often at several ATMs.",
        red_flags=["Many first-time remitters in a short window", "Credits out of line with the customer profile",
                   "Most of the money leaves as cash within 48 hours", "Withdrawals at several ATMs, often at night"],
        lookalike="Small shop owner who gets many UPI payments a day and takes the takings out as cash.",
        source="FATF, Illicit Financial Flows from Cyber-Enabled Fraud (2023); I4C public advisories on mule accounts",
    ),
    "T2": dict(
        name="Cardless UPI-ATM cash-out",
        family="Cash-out",
        story="Same as T1, but the cash leaves through cardless UPI withdrawals at ATMs (interoperable "
              "cardless cash withdrawal), so a rule that only watches card ATM withdrawals misses it.",
        red_flags=["Many remitters in a short window", "Several small cardless withdrawals in quick succession",
                   "No debit card used, but cash still leaves fast"],
        lookalike="Customer who has switched to cardless withdrawals for everyday cash.",
        source="RBI and NPCI public notices on interoperable cardless cash withdrawal (2022 onwards)",
    ),
    "T3": dict(
        name="Pass-through layering",
        family="Layering",
        story="Money arrives and is sent on to other accounts within hours, leaving almost nothing behind. "
              "The account is a stepping stone between the victim and the next layer.",
        red_flags=["Credits and onward transfers of almost equal value on the same day",
                   "Low or no balance kept", "Onward transfers to accounts with no prior link"],
        lookalike="Self-employed person who pays suppliers the same day a client pays them.",
        source="FATF, Money Laundering and Terrorist Financing red flags; Europol money mule awareness (EMMA)",
    ),
    "T4": dict(
        name="Dormant account reactivation (account renting)",
        family="Account takeover / renting",
        story="An account that has been silent for months suddenly receives large credits from several people "
              "and sends them on. Often the holder has sold or rented the account to a mule herder.",
        red_flags=["No activity for six months or more", "Sudden burst of high-value credits",
                   "Money leaves within days", "New device or channel at reactivation"],
        lookalike="Customer returning from abroad who gets a one-off large credit (for example a property sale) and keeps it.",
        source="I4C and MHA public advisories on rented and sold bank accounts; FATF cyber-fraud report (2023)",
    ),
    "T5": dict(
        name="Cash structuring below the PAN amount",
        family="Placement",
        story="Several cash deposits, each just under ₹50,000 (the public amount above which PAN must be "
              "quoted for a cash deposit), within a few days, often at different branches.",
        red_flags=["Repeated cash deposits just below a reporting or identification amount",
                   "Deposits spread over branches", "Money transferred out soon after"],
        lookalike="Small trader who banks the day's cash takings every day.",
        source="Income-tax Rule 114B (public); FATF placement and structuring indicators",
    ),
    "T6": dict(
        name="Crypto and P2P off-ramp",
        family="Off-ramp",
        story="Funds from several remitters are moved quickly to a virtual-asset exchange or a peer-to-peer "
              "crypto seller, turning traceable bank money into crypto.",
        red_flags=["Many remitters, then transfers to crypto exchanges or P2P sellers",
                   "Spending on crypto far above income", "Speed: in and out within a day or two"],
        lookalike="Retail investor who buys crypto now and then from their own salary.",
        source="FATF targeted updates on virtual assets; FIU-IND public notices on VDA service providers",
    ),
    "T7": dict(
        name="Digital-arrest proceeds into a new account",
        family="Cyber-fraud proceeds",
        story="A victim, frightened by fake 'officials', transfers a large sum (often by RTGS or NEFT) into a "
              "recently opened account. It is moved on to several accounts within hours.",
        red_flags=["New account receives one very large credit", "Credit many times the declared income",
                   "Almost all of it leaves within 24 hours"],
        lookalike="Newly salaried customer who gets a one-off family gift and moves it to their own deposit.",
        source="MHA and I4C public advisories on 'digital arrest' scams (2024 onwards)",
    ),
    "T8": dict(
        name="Betting and gaming layering",
        family="Layering",
        story="Many credits arrive from gaming or betting payment collectors, and are passed on quickly to "
              "individuals. The account launders illegal betting money or pays out winnings for an operator.",
        red_flags=["High number of credits from gaming or payment-collection accounts",
                   "Fast onward transfers to individuals", "Turnover far above the profile"],
        lookalike="Casual gamer who pays in now and then and gets small winnings back.",
        source="FATF and Egmont public material on illegal gambling; Indian online gaming law (2025)",
    ),
    "T9": dict(
        name="Mule-as-a-service (shared device cluster)",
        family="Organised mule network",
        story="A herder runs several rented accounts from the same phone or device. Each account receives "
              "third-party credits and passes them on.",
        red_flags=["One device logged in to several unrelated accounts",
                   "Third-party credits on each of those accounts", "Same timing pattern across the cluster"],
        lookalike="Family members who share one phone for banking.",
        source="Europol EMMA and I4C public advisories on mule recruitment and account renting",
    ),
}

TYPOLOGY_IDS = list(TYPOLOGIES)


def label(tid: str) -> str:
    return f"{tid} · {TYPOLOGIES[tid]['name']}" if tid in TYPOLOGIES else str(tid)
