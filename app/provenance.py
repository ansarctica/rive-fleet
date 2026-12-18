"""Check relationships between proofs in a single permitted ledger snapshot.

Two links may expose the same underlying entry. Conversely two entries with
identical amounts need not belong to the same person, day or transaction.
"""

from collections import defaultdict
from datetime import date
from functools import cached_property
from itertools import groupby


def _check_order(left, right, message):
    """One date can qualify several adjacent measures of the same record.

    Keep repeated visits to the same record after another record distinct.
    Comparing sets alone accepts A's date with B's amount and vice versa.
    """
    if (
        left
        and right
        and [k for k, _ in groupby(left)] != [k for k, _ in groupby(right)]
    ):
        raise Unverified(message)


class Unverified(Exception):
    """Only fixed validator feedback is safe to send on a retry."""


def wave_deposits(receipts):
    """Use the same assigned receipts for counts, totals and source links."""
    grouped = {}
    for row in receipts:
        if (
            row["source"] == "Wave"
            and row["kind"] == "deposit"
            and row["code"]
            and not row["unresolved"]
        ):
            grouped.setdefault(row["code"], []).append(row)
    return grouped


def after_departure(receipts, end):
    """Signed postings for one account. Reversals have their own dates."""
    return [
        row
        for row in receipts
        if row["at"][:10] > end
        and row["kind"] in {"payment", "refund"}
        and not row.get("unresolved")
    ]


class Sources:
    def __init__(self, facts):
        self.facts = facts
        self.accounts = {a["code"]: a for a in facts["accounts"]}
        self.receipts = {p["ref"]: p for p in facts["receipts"]}
        self.authorized_messages = {
            row["ref"]
            for row in facts.get("whatsapp", [])
            if row.get("direct") and row.get("text")
        }
        self.subjects = {
            row["ref"]: row["forCodes"][0]
            for row in facts["reviews"]
            if isinstance(row["forCodes"], list) and len(row["forCodes"]) == 1
        }
        self.subjects.update(
            {
                row["ref"]: row.get("code")
                for row in facts["messageIndex"]
                if row["direct"]
            }
        )
        self.charges = {
            charge["ref"]: (code, charge)
            for code, account in self.accounts.items()
            for charge in account["charges"]
        }

    @cached_property
    def components(self):
        """Ledger entries behind additive amounts, independent of UI destination.

        Build lazily. A plain lookup, percentage or difference doesn't need
        the index. Keys here never grant access to a field or destination.
        """
        parts = defaultdict(set)

        def add(part, *keys):
            for key in keys:
                parts[key].add(part)

        for code, row in self.accounts.items():
            balance = code + ".balance"
            totals = [balance, "view-overview.netBalance"]
            if row["balance"] > 0:
                totals += ["view-overview.owed", "view-overdue.owed"]
                if row["ready"]:
                    totals += ["view-overview.readyAmount", "view-ready.readyAmount"]
                else:
                    totals.append("view-overview.notReadyAmount")
                if row["holdCases"]:
                    totals += ["view-overview.heldAmount", "view-verify.heldAmount"]
                if row.get("deferUntil"):
                    totals += [
                        "view-overview.deferredAmount",
                        "view-later.deferredAmount",
                    ]
            elif row["balance"] < 0:
                totals += ["view-overview.credit", "view-credit.credit"]
            add(balance, *totals)
            # Counts follow the same set membership as amounts. One held
            # account can also be deferred and must only be counted once.
            person = ("driver", code)
            add(person, "view-drivers.accounts", "view-overview.accounts")
            if row["balance"] > 0:
                add(person, "view-overdue.overdue", "view-overview.overdue")
                for total in totals:
                    if total.endswith("Amount") and not total.endswith(
                        ".notReadyAmount"
                    ):
                        add(person, total.removesuffix("Amount"))
            elif row["balance"] < 0:
                add(person, "view-credit.inCredit", "view-overview.inCredit")
            else:
                add(person, "view-settled.settled", "view-overview.settled")
            for charge in row["charges"]:
                if charge["unpaid"]:
                    add(charge["ref"] + ".unpaid", *totals)
            deposit = code + ".deposit"
            add(
                deposit,
                deposit,
                "history-" + deposit,
                "view-overview.deposits",
                "view-deposits.deposits",
            )

        for ref, (code, charge) in self.charges.items():
            day = charge["day"]
            reason = (
                "fault" if charge["reason"] == "driverAtFault" else charge["reason"]
            )

            def group(field, *, day=day, reason=reason, code=code):
                return (
                    f"day-{day}.{field}",
                    f"reason-{reason}.{field}",
                    f"{code}.chargesByReason.{reason}.{field}",
                )

            due = ref + ".due"
            totals = [due, "view-overview.dueInclOpening"]
            if day == "opening":
                totals.extend([code + ".opening", "view-overview.opening"])
            else:
                totals.extend(
                    [*group("due"), code + ".expected", "view-overview.expected"]
                )
            # The same charge may occur at three levels: a receipt's share,
            # the whole day and the fleet total. Carry its parts to every level.
            add(due, *totals)
            for i, (receipt, _) in enumerate(charge["funded"]):
                add(
                    (ref, receipt),
                    f"{ref}.funded.{i}.1",
                    f"{ref}.funded.{receipt}",
                    f"{ref}.covered",
                    *totals,
                    f"{receipt}.amount",
                    f"{receipt}.covers.{day}",
                )
            unpaid = ref + ".unpaid"
            add(unpaid, unpaid, *totals)
            if day == "opening":
                continue
            add(unpaid, *group("unpaid"))
            add(ref + ".exemption", *group("exemptAtDayRate"))
            assignment = ("assignment", ref)
            add(assignment, *group("assignedDays"))
            if charge["due"]:
                add(assignment, code + ".billedDays")
            if charge["unpaid"]:
                add(assignment, code + ".unpaidDays")
            if charge.get("trips") is not None:
                add(
                    assignment,
                    *group("observedDays"),
                    f"trips-{code}.observedDays",
                    "view-overview.activity.observedDays",
                )
                if charge["unpaid"]:
                    add(assignment, code + ".unpaidObservedDays")
                    if charge["gross"] >= charge["due"]:
                        add(assignment, code + ".unpaidFareDays")
            for field, total in (
                ("gross", "grossFares"),
                ("trips", "trips"),
                ("hours", "hours"),
            ):
                if charge.get(field) is not None:
                    source = ref + "." + field
                    add(
                        source,
                        source,
                        *group(total),
                        f"trips-{code}.{total}",
                        f"view-overview.activity.{total}",
                    )

        for ref, row in self.receipts.items():
            code, source, kind = row["code"], row["source"], row["kind"]
            day = row["at"][:10]
            channel = "view-wave" if source == "Wave" else "view-cash"
            amount = ref + ".amount"
            add(amount, amount)
            for i, (service, _) in enumerate(row["covers"]):
                part = (f"charge-{code}-{service}", ref)
                add(part, f"{ref}.covers.{i}.1", f"{ref}.covers.{service}", amount)

            def channel_total(
                part, field, *, channel=channel, source=source, code=code
            ):
                add(
                    part,
                    f"{channel}.{field}",
                    f"{channel}.bySource.{source}.{field}",
                    f"view-payments.bySource.{source}.{field}",
                    f"history-{code}.bySource.{source}.{field}",
                )

            event = ("posting", ref)
            channel_total(event, "count")
            add(event, "view-payments.count")
            if source == "Wave":
                add(event, "view-data.count")
            if kind == "payment":
                channel_total(event, "paymentRows")
            if kind in ("processing", "failed", "void"):
                channel_total(event, kind)
                continue
            fee = ref + ".fee"
            add(fee, fee)
            channel_total(fee, "fees")
            if source == "Wave":
                add(fee, "view-data.fees")
            if row["unresolved"]:
                add(event, "view-unassigned.unresolvedCount")
                key = "unresolvedIncoming" if row["amount"] > 0 else "unresolvedRefunds"
                add(amount, "view-unassigned." + key)
                channel_total(amount, key)
            elif code and kind in ("payment", "refund"):
                channel_total(amount, "netReceived")
                channel_total(
                    amount, "refunds" if kind == "refund" else "postedPaymentsAmount"
                )
                add(
                    amount,
                    f"{code}.received",
                    f"history-{code}.received",
                    f"day-{day}.netReceived",
                    f"day-{day}.bySource.{source}",
                    f"history-{code}.collectionsByDay.{day}.netReceived",
                    f"history-{code}.collectionsByDay.{day}.bySource.{source}",
                    "view-collections.netReceived",
                    "view-overview.netReceived",
                )
                if day == self.facts["chargesThrough"]:
                    add(
                        amount,
                        "view-yesterday.netCollectedYesterday",
                        "view-collections.netCollectedYesterday",
                        "view-overview.netCollectedYesterday",
                    )
                if day == self.facts["cutoffGMT"][:10]:
                    add(
                        amount,
                        "view-collections.netCollectedToday",
                        "view-overview.netCollectedToday",
                    )
                if kind == "refund":
                    add(amount, f"day-{day}.refunds")
                    if original := row.get("original"):
                        add(amount, original + ".reversed")
                else:
                    channel_total(event, "postedPayments")
            elif code and kind == "deposit":
                channel_total(amount, "deposits")
                add(
                    amount,
                    f"{code}.deposit",
                    f"history-{code}.deposit",
                    "view-deposits.deposits",
                    "view-overview.deposits",
                )
                if source == "Wave":
                    add(amount, f"history-{code}.waveDepositAmount")
                    add(event, f"history-{code}.waveDepositCount")
            else:
                channel_total(amount, "other")

        for code, row in self.facts["privateInbox"].items():
            thread = ("thread", code)
            add(thread, "view-inbox.count")
            if row["review"]:
                add(thread, "view-inboxReview.count")
            if row["needsReply"]:
                add(thread, "view-unanswered.count")
        for car in self.facts["vehicles"]:
            vehicle = ("vehicle", car["ref"])
            add(vehicle, "view-cars.vehicles", "view-overview.vehicles")
            for flag, key in (
                ("offline", "vehiclesOffRoad"),
                ("uncertain", "vehiclesUncertain"),
            ):
                if car.get(flag):
                    add(vehicle, "view-offRoad." + key, "view-overview." + key)
        for row in self.facts["reviews"]:
            view, key = (
                ("review", "reviewCount")
                if row["status"] == "open"
                else ("reviewed", "resolvedCount")
            )
            add(("review", row["ref"]), f"view-{view}.{key}", f"view-overview.{key}")
            for receipt in row["receiptRefs"]:
                add(("posting", receipt), row["ref"] + ".receiptCount")
        return parts

    def check_sum(self, keys):
        counted = set()
        for key in keys:
            parts = set(self.components.get(key, (key,)))
            # A collection total contains entire postings, which may in
            # turn have paid several different charges. Only expand those
            # whole postings, not individual shares from one receipt.
            for part in tuple(parts):
                if isinstance(part, str) and part.endswith(".amount"):
                    parts.update(self.components.get(part, ()))
            if not counted.isdisjoint(parts):
                raise Unverified(
                    "The sum counts a ledger entry more than once. Use one total "
                    "or disjoint components. Two views of the same entry are not separate amounts."
                )
            counted.update(parts)

    def owner(self, ref):
        if ref in self.accounts:
            return ref
        if ref in self.charges:
            return self.charges[ref][0]
        if ref in self.receipts:
            return self.receipts[ref]["code"]
        if ref.startswith(
            (
                "trips-",
                "history-",
                "ownership-",
                "followUp-",
                "chat-",
                "draft-",
                "statement-",
            )
        ):
            return ref.split("-", 1)[1]
        return self.subjects.get(ref)

    def check_funding(self, keys):
        """A receipt in the next sentence must still fund the stated charge."""
        charges = {
            key.removesuffix(".covered")
            for key in keys
            if key.endswith(".covered") and key.removesuffix(".covered") in self.charges
        }
        receipts = {key.partition(".")[0] for key in keys} & self.receipts.keys()
        if len(charges) == len(receipts) == 1:
            charge = self.charges[next(iter(charges))][1]
            if receipts.isdisjoint(r for r, _ in charge["funded"]):
                raise Unverified(
                    "Use a receipt that actually funded the covered charge."
                )

    def check_records(self, named, groups, inline):
        """Bind one claim to the accounts and records that supplied its values."""
        fields = [key for group in groups for key in group]
        refs = {key.partition(".")[0] for key in fields} | inline
        owners = {owner for ref in refs if (owner := self.owner(ref))}
        if named and owners - named:
            raise Unverified(
                "A cited record belongs to another driver. Use the credited account "
                "and that driver's own records. State separate drivers in separate sentences."
            )
        if (
            not named
            and len(self.facts["focus"]) == 1
            and len(owners) == 1
            and not owners.intersection(self.facts["focus"])
        ):
            raise Unverified(
                "Check the focused account. Name the other driver explicitly when comparing records."
            )

        amounts, dates = defaultdict(list), defaultdict(list)
        service_dates, applied = [], []
        charge_dates, allocations = [], []
        for key in fields:
            ref, _, path = key.partition(".")
            if ref in self.receipts:
                if path in ("at", "timestamp"):
                    dates["receipt"].append(ref)
                else:
                    amounts["receipt"].append(ref)
                if path.startswith("covers."):
                    day = path.split(".")[1]
                    if day.isdigit():
                        day = self.receipts[ref]["covers"][int(day)][0]
                    edge = (ref, day)
                    allocations.append(edge)
                    # Opening debt and excess credit have no calendar date.
                    if day not in ("opening", "credit"):
                        (service_dates if path.endswith(".0") else applied).append(edge)
            elif ref in self.charges:
                if path == "day":
                    dates["charge"].append(ref)
                    charge_dates.append(ref)
                else:
                    amounts["charge"].append(ref)
                if path.startswith("funded."):
                    charge = self.charges[ref][1]
                    payer = path.split(".")[1]
                    if payer.isdigit():
                        payer = charge["funded"][int(payer)][0]
                    allocations.append((payer, charge["day"]))
            elif ref.startswith("day-"):
                (dates if path == "day" else amounts)["fleet"].append(ref)
        if (
            (service_dates or charge_dates)
            and not applied
            and any(
                day in ("opening", "credit") and payer in self.receipts
                for payer, day in allocations
            )
        ):
            raise Unverified(
                "Opening debt and excess credit do not have a service date."
            )
        _check_order(
            service_dates,
            applied,
            "Use the same allocation for the funded date and the applied amount.",
        )
        for family, dated in dates.items():
            # A range labels one aggregate with its two endpoints. A set of
            # individually displayed figures must still pair in display order.
            if (
                family == "fleet"
                and len(dated) == 2
                and any(len(g) > 1 and g[0].startswith("day-") for g in groups)
            ):
                first, last = (date.fromisoformat(ref[4:]).toordinal() for ref in dated)
                observed = [
                    date.fromisoformat(ref[4:]).toordinal() for ref in amounts[family]
                ]
                if observed != list(range(first, last + 1)):
                    raise Unverified(
                        "Use exactly the days between the two displayed dates in order."
                    )
                continue
            _check_order(
                dated,
                amounts[family],
                "Use the date and figure from the same record. Put comparisons of "
                "separate dates or receipts in separate sentences.",
            )
        # A service date and a posting date can legitimately differ. Follow
        # the actual FIFO edge, never the date or amount as a proxy for it.
        self.check_funding(set(fields) | inline)
        receipts = refs & self.receipts.keys()
        charges = refs & self.charges.keys()
        if allocations:
            # A genuine amount cited from the wrong receipt is still false.
            payers = {payer for payer, _ in allocations}
            if receipts and receipts != payers - {"opening"}:
                raise Unverified("Cite only the receipt that supplied each allocation.")
            funded = [
                f"charge-{self.receipts[payer]['code']}-{day}"
                for payer, day in allocations
                if day not in ("opening", "credit") and payer in self.receipts
            ]
            _check_order(
                charge_dates,
                funded,
                "Keep each applied amount beside its own service date, in the same order.",
            )
            if len(charges) == 1 and len(receipts) == 1 and not charge_dates:
                ref = next(iter(charges))
                if all(day == self.charges[ref][1]["day"] for _, day in allocations):
                    return
                raise Unverified(
                    "The allocated amount must match the named receipt and service day."
                )
