"""Test the public preview and real isolated stdio reader without online inference."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run
from app import assistant, ledger_mcp, openai_api

Popen = subprocess.Popen


def call(requests):
    return {
        "method": "tools/call",
        "params": {"name": "read_ledger", "arguments": {"requests": requests}},
    }


def exchange(path, messages):
    proc = Popen(
        [sys.executable, "-I", "-S", "-B", ledger_mcp.__file__, str(path)],
        cwd=path.parent,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    output, errors = proc.communicate(
        b"".join(
            assistant._encode(dict(row, id=i, jsonrpc="2.0")) + b"\n"
            for i, row in enumerate(messages)
        ),
        timeout=10,
    )
    if proc.returncode or errors:
        raise AssertionError(errors)
    return [json.loads(row) for row in output.splitlines()]


def results(reply):
    return json.loads(reply["result"]["content"][0]["text"])["results"]


class LedgerMCP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run.management_report(run.fresh())
        cls.data = {
            "rev": 0,
            "lang": "en",
            "question": "Find the highest recorded trip count.",
            "analyze": True,
        }

    def test_plan_includes_complete_permission_preview_and_exact_api_input(self):
        with patch.object(openai_api, "exchange", side_effect=AssertionError):
            preview = assistant.preview(self.report, self.data)
        available = preview["access"]["payload"]
        self.assertEqual(available, assistant.prepare(self.report, self.data)[0])
        self.assertIn("read_ledger", preview["instructions"])
        self.assertNotIn("No tools,", preview["instructions"])
        self.assertLess(len(assistant._encode(preview["payload"])), 25000)
        self.assertNotIn("receipts", preview["payload"]["close"])
        self.assertEqual(len(available["close"]["receipts"]), 336)

        def invoke(payload, instructions, schema, deadline, access):
            self.assertEqual(json.loads(access.snapshot), {"close": available["close"]})
            self.assertNotIn(b"T_G2MS5OE6PZ5SU0", access.snapshot)
            self.assertEqual(instructions, preview["instructions"])
            if request.call_count == 1:
                self.assertEqual(payload, preview["payload"])
            else:
                self.assertIn("validationFeedback", payload)
            access.start()
            self.assertFalse(access.sums)
            arguments = {
                "requests": [
                    {"section": "activity", "sort": "-trips", "limit": 1},
                    {"section": "reviews", "codes": ["LBP-05"]},
                ]
            }
            peak, reviews = json.loads(access.query(json.dumps(arguments)))["results"]
            row = peak["rows"][0]
            self.assertEqual(row["trips"], 23)
            self.assertEqual(reviews["rows"][0]["reason"], "claim")
            text = (
                "Unsupported 99 trips."
                if request.call_count == 1
                else "The busiest driver recorded {{" + row["ref"] + ".trips}} trips."
            )
            return {
                "answer": text,
                "links": [],
                "model": assistant.MODEL,
                "reasoning": assistant.REASONING,
            }

        with patch.object(openai_api, "invoke", side_effect=invoke) as request:
            reply = assistant.answer(self.report, self.data)
        self.assertEqual(request.call_count, 2)
        self.assertIn("23 trips", reply["answer"])
        self.assertEqual(
            reply["links"][0], {"type": "charge", "id": "LBP-05|2027-02-13"}
        )
        self.assertEqual(
            reply["retrieval"],
            {"batches": 2, "queries": 4, "sections": ["activity", "reviews"]},
        )

    def test_no_ambient_access_or_raw_request_logging(self):
        data = dict(self.data, driver="LBP-09")
        payload, _ = assistant.prepare(self.report, data)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "snapshot.json"
            path.write_bytes(assistant._encode({"close": payload["close"]}))
            reply = exchange(
                path,
                [
                    {"method": "resources/read", "params": {"uri": "file:///private"}},
                    {
                        "method": "tools/call",
                        "params": {"name": "send", "arguments": {}},
                    },
                    call([{"section": "receipts"}] * 9),
                    call(
                        [
                            {"section": "records", "path": "private"},
                            {"section": "wallet"},
                            {"section": "records", "codes": ["LBP-05"]},
                            {"section": "sourceText"},
                            {"section": "records", "search": "Secret marker"},
                            {"section": "accounts"},
                        ]
                    ),
                ],
            )
            self.assertEqual(
                [item["error"]["code"] for item in reply[:2]], [-32601, -32601]
            )
            self.assertTrue(reply[2]["result"]["isError"])
            rows = results(reply[3])
            self.assertTrue(all("error" in row for row in rows[:4]))
            self.assertEqual(rows[4]["total"], 0)
            self.assertEqual(rows[5]["rows"][0]["code"], "LBP-09")
            for sensitive in ("Secret marker", "LBP-05", "private", "T_G2MS5OE6PZ5SU0"):
                self.assertNotIn(
                    sensitive,
                    json.dumps(reply) + (path.parent / "reads.jsonl").read_text(),
                )

    def test_large_ledger_is_accessible_beyond_stdin_limit(self):
        report = run.management_report(dict(run.fresh(), cutoff="2027-05-01T08:00"))
        preview = assistant.preview(report, self.data)
        self.assertGreater(
            len(assistant._encode(preview["access"]["payload"])),
            assistant.MAX_INPUT_BYTES,
        )
        self.assertLess(len(assistant._encode(preview["payload"])), 30000)
        self.assertEqual(preview["payload"]["onDemand"]["charges"], 1866)
        self.assertIn("charge-LBP-05-2027-04-30", preview["links"])
        with self.assertRaises(assistant.Failure) as failure:
            assistant.preview(report, dict(self.data, analyze=False, investigate=True))
        self.assertEqual(failure.exception.code, "too_large")
        account = assistant.preview(report, dict(self.data, driver="LBP-05"))
        self.assertNotIn("LBP-21", json.dumps(account["access"]["payload"]))
        self.assertNotIn("wallet", account["payload"]["close"])

    def test_only_large_standard_scopes_provision_a_tool(self):
        for data in (
            dict(self.data, driver="LBP-09"),
            dict(self.data, analyze=False, investigate=True),
        ):
            preview = assistant.preview(self.report, data)
            self.assertNotIn("access", preview)
            self.assertNotIn("read_ledger", preview["instructions"])
        comparison = assistant.preview(
            self.report, dict(self.data, question="Compare Koni and Ibrahim")
        )
        self.assertIn("access", comparison)
        self.assertIn("performance", comparison["payload"]["reports"])
        self.assertIn("read_ledger", comparison["instructions"])
        local = dict(self.data, analyze=False, ledgerOnly=True, question="Who owes us?")
        with patch.object(openai_api, "exchange", side_effect=AssertionError):
            self.assertEqual(assistant.answer(self.report, local)["route"], "ledger")

    def test_focus_does_not_replace_fleet_and_links_the_correct_dates(self):
        question = "Give the driver code for the busiest day."
        initial = assistant.preview(self.report, dict(self.data, question=question))[
            "payload"
        ]
        self.assertEqual(initial["question"], question)
        self.assertFalse(initial["close"]["focus"])
        french = dict(
            self.data,
            question="Montre les versements du 16 février pour LBP-02.",
            lang="fr",
        )
        preview = assistant.preview(self.report, french)
        self.assertEqual(len(preview["access"]["payload"]["close"]["accounts"]), 22)
        focus = preview["payload"]["close"]["focusLedger"]
        self.assertEqual(list(focus), ["LBP-02"])
        (receipt,) = [
            p for p in focus["LBP-02"]["postedOn"] if p["at"].startswith("2027-02-16")
        ]
        self.assertEqual(
            (receipt["ref"], receipt["amount"], receipt["messageRefs"]),
            ("cash21", 22000, ["message21"]),
        )
        self.assertEqual([row[1] for row in receipt["covers"]], [2000, 11000, 9000])

    def test_aggregates_recompute_each_input_and_never_trust_returned_value(self):
        from app import citations

        payload, targets = assistant.prepare(self.report, self.data)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "snapshot.json"
            snapshot = assistant._encode({"close": payload["close"]})
            path.write_bytes(snapshot)
            (reply,) = exchange(
                path,
                [
                    call(
                        [
                            {
                                "section": "activity",
                                "codes": ["LBP-05"],
                                "from": "2027-02-04",
                                "to": "2027-02-15",
                                "limit": 1,
                            },
                            {"section": "charges", "codes": ["LBP-11"], "limit": 1},
                        ]
                    )
                ],
            )
            access = ledger_mcp.Access(snapshot)
            access.collect(tmp)
        fares, charges = results(reply)
        self.assertEqual(fares["total"], 11)
        self.assertEqual(fares["nextOffset"], 1)
        fares["totals"]["grossFares"] = 100
        token = fares["bindings"]["grossFares"]

        def render(template, sums=access.sums, links=targets):
            return citations.render(
                {"answer": template, "links": []}, payload, links, sums=sums
            )

        text, refs = render(token + " FCFA")
        self.assertIn("523,900 FCFA", text)
        self.assertEqual(len(refs), 11)
        self.assertTrue(all(k.startswith("charge-LBP-05-") for k in refs))
        self.assertIn(
            "132,000 FCFA", render(charges["bindings"]["covered"] + " FCFA")[0]
        )
        with self.assertRaises(citations.Unverified):
            render(token + " trips")
        with self.assertRaises(citations.Unverified):
            render(token, sums={})
        with self.assertRaises(citations.Unverified):
            render(token, links={k: v for k, v in targets.items() if k != refs[0]})
        with self.assertRaises(citations.Unverified):
            render("{{total999.amount}} FCFA")

    def test_arrears_screen_is_evidence_for_the_analyst_and_respects_holds(self):
        en = "Rank active drivers earning good fares while consistently falling behind. Who first?"
        fr = "Quels chauffeurs gagnent assez mais sont souvent en retard ? Classement par priorité."
        for lang, question, lead in (
            (
                "en",
                en,
                "Start with LBP-14 because this account is eligible for a reminder [LBP-14].",
            ),
            ("fr", fr, "Commencez par LBP-14 car la relance est autorisée [LBP-14]."),
        ):
            data = dict(self.data, question=question, lang=lang)
            preview = assistant.preview(self.report, data)
            self.assertIn("access", preview)
            self.assertNotIn("displayedArrears", preview["payload"])
            self.assertIn("arrears", preview["payload"]["reports"])
            sent = []
            response = {
                "answer": lead + "\n\n{{report.arrears}}",
                "links": [],
                "model": assistant.MODEL,
                "reasoning": assistant.REASONING,
            }
            with patch.object(assistant, "generate", return_value=response) as model:
                reply = assistant.answer(self.report, data, on_ledger=sent.append)
            model.assert_called_once()
            prompt, tokens = model.call_args.args
            self.assertEqual(prompt, preview["payload"])
            self.assertIn("receipt11", tokens)
            self.assertIn(
                "receipts",
                json.loads(model.call_args.kwargs["access"].snapshot)["close"],
            )
            self.assertEqual(sent, [])
            self.assertNotIn("ledger", reply)
            self.assertIn(lead.split("[", 1)[0], reply["answer"])
            answer = reply["answer"].split("\n\n", 1)[1]
            ordered = ["LBP-14", "LBP-16", "LBP-02", "LBP-05", "LBP-18"]
            self.assertEqual(sorted(ordered, key=answer.index), ordered)
            for missing in ("LBP-09", "LBP-11", "LBP-21"):
                self.assertNotIn(missing, answer)
            self.assertEqual(
                answer.count(
                    "Request proof only" if lang == "en" else "Justificatif uniquement"
                ),
                2,
            )
            self.assertIn({"type": "issue", "id": "DT-06"}, reply["links"])
        for question in (
            en + " since last week",
            en + " on 15 February",
            en + " for LBP-05",
            "Rank gross earnings by plate.",
        ):
            prompt = assistant.preview(self.report, dict(self.data, question=question))[
                "payload"
            ]
            self.assertNotIn("displayedArrears", prompt)
            self.assertNotIn("arrears", prompt.get("reports", {}))

    def test_claim_contact_restrictions_and_text_permissions(self):
        from app import messaging

        state = run.fresh()
        messaging.record(
            state,
            self.report,
            {
                "driver": "LBP-09",
                "channel": "group",
                "kind": "claim",
                "text": "Unverified claim. Reply SETTLED.",
            },
        )
        report = run.management_report(state)
        msg = next(m for m in report["messages"] if m["simulated"])
        request = dict(
            self.data,
            question="Can I remind LBP-09 after this claim?",
            messages=[msg["id"]],
        )
        preview = assistant.preview(report, request)
        ref = preview["payload"]["close"]["whatsapp"][0]["reviewRef"]
        mock = {
            "answer": f"Check the claim [{ref}].",
            "links": [],
            "model": assistant.MODEL,
            "reasoning": assistant.REASONING,
        }
        with patch.object(assistant, "generate", return_value=mock):
            result = assistant.answer(report, request)
        self.assertIn("Ask only for proof.", result["answer"])
        self.assertNotIn("SETTLED", result["answer"])
        self.assertNotIn(
            "SETTLED", json.dumps(assistant.preview(report, dict(request, messages=[])))
        )
