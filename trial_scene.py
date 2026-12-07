import argparse
import json
import unittest

from release.http import StudioRequestHandler, serve
from tests import StudioTestCase


class TrialScene(StudioTestCase):
    program = "trial-scene"

    def seed(self, operation):
        self.ingest("A", "B", "Z")
        first = self.place(self.program, 0, "A", 0, 0, 2)
        clip = first["clips"][0]["clip_id"]
        original = self.issue_window(self.program, 1, 0, 2, "QA")
        layers = {"trial_id": "TB"} if operation == "trial-replace" else {}
        trial_b = self.edit(self.program, 1, operation, clip_id=clip, take_id="B",
                            source_start=0, source_stop=2, **layers)
        if layers:
            self.assertEqual(trial_b["trial_id"], "TB")
        b = self.issue_window(self.program, 2, 0, 2, "QB")
        self.edit(self.program, 2, "copy", clip_id=clip, start=2)
        layers = {"trial_id": "TC"} if layers else {}
        trial_c = self.edit(self.program, 3, operation, clip_id=clip, take_id="Z",
                            source_start=1, source_stop=3, **layers)
        if layers:
            self.assertEqual(trial_c["trial_id"], "TC")
        for review_id, asset in (("QA", original), ("QB", b)):
            receipt = self.post("/return", review_id=review_id, decision="pass")["receipt"]
            self.assertEqual(receipt["material"], asset)
        return clip, original, b

    def observe(self, revision, frames, evidence):
        current = self.get("/current", program=self.program)
        self.assertEqual(current["revision"], revision)
        asset = self.preview(self.program, revision, 0, len(frames))
        self.assertEqual(asset["frames"], frames)
        coverage = self.get("/coverage", program=self.program)
        self.assertEqual(coverage["revision"], revision)
        self.assertEqual({item["review_id"]: item["ranges"] for item in coverage["evidence"]}, evidence)
        return {key: asset[key] for key in ("frames", "sources")} | {"coverage": coverage}

    def test_baseline(self):
        clip, original, b = self.seed("replace")
        for base, take_id, frames in ((4, "B", [21, 22, 21, 22]), (5, "A", [11, 12, 21, 22])):
            current = self.edit(self.program, base, "replace", clip_id=clip, take_id=take_id,
                                source_start=0, source_stop=2)
            observed = self.observe(current["revision"], frames, {})
            refusal = self.seal(self.program, current["revision"], "delivery", 409)
            self.assertEqual((refusal["error"], refusal["missing"], refusal["release_id"]),
                             ("missing_review", [[0, 4]], None))
            print(json.dumps({"ordinary_replace": take_id, **observed}, ensure_ascii=False))
        for review_id, asset in (("QA", original), ("QB", b)):
            self.assertEqual(self.get("/receipt", review_id=review_id)["material"], asset)

    def withdraw(self, base, trial_id, request_id, status=200):
        return self.edit(self.program, base, "withdraw-replacement", status,
                         trial_id=trial_id, request_id=request_id)

    def check_order(self, first, second, middle_frames, middle_evidence):
        clip, original, b = self.seed("trial-replace")
        self.edit(self.program, 4, "replace", 409, clip_id=clip, take_id="A",
                  source_start=0, source_stop=2)
        divided = self.edit(self.program, 4, "split", clip_id=clip, at=1)
        right = next(piece["clip_id"] for piece in divided["clips"] if piece["start"] == 1)
        self.edit(self.program, 5, "move", clip_id=right, start=4)
        ready = self.observe(6, [0, 0, 21, 22, 32], {})
        self.assertEqual(ready["sources"][0]["source_window"], [1, 2])
        self.assertIsNone(ready["sources"][1]["take_id"])
        self.assertEqual(self.withdraw(5, first, "stale", 409)["error"], "stale_revision")
        self.withdraw(6, "unknown", "unknown", 404)
        self.withdraw(6, first, "bad number", 400)
        self.assertEqual(self.get("/current", program=self.program)["revision"], 6)

        first_result = self.withdraw(6, first, "first")
        self.assertEqual(first_result["trial_id"], first)
        middle = self.observe(7, middle_frames, middle_evidence)
        self.reopen()
        second_result = self.withdraw(7, second, "second")
        self.assertEqual(second_result["trial_id"], second)
        self.assertEqual(self.withdraw(6, first, "first"), first_result)
        self.withdraw(6, second, "first", 409)
        restored = self.observe(8, [11, 0, 21, 22, 12], {"QA": [[0, 1], [4, 5]]})
        self.assertEqual(restored["sources"][-1]["source_window"], [1, 2])
        self.assertEqual(restored["coverage"]["evidence"][0]["window"], [0, 2])
        self.assertEqual(self.seal(self.program, 8, "delivery", 409)["missing"], [[1, 4]])
        self.approve(self.program, 8, 1, 4, "fill")
        sealed = self.seal(self.program, 8, "delivery")
        self.assertEqual(sealed["frames"], restored["frames"])
        self.assertEqual(sealed["review_evidence"], self.get("/coverage", program=self.program)["evidence"])
        for review_id, asset in (("QA", original), ("QB", b)):
            self.assertEqual(self.get("/receipt", review_id=review_id)["material"], asset)
            self.assertEqual(self.get("/preview", preview_id=asset["preview_id"]), asset)
        print(json.dumps({"withdraw_order": [first, second], "middle": middle,
                          "restored": restored, "sealed": sealed}, ensure_ascii=False))

    def test_hidden_first(self):
        self.check_order("TB", "TC", [0, 0, 21, 22, 32], {})

    def test_top_first(self):
        self.check_order("TC", "TB", [21, 0, 21, 22, 22], {"QB": [[0, 1], [4, 5]]})

    def test_equal_source_and_archive(self):
        self.ingest("A")
        first = self.place(self.program, 0, "A", 0, 0, 2)
        clip = first["clips"][0]["clip_id"]
        self.approve(self.program, 1, 0, 2, "QA")
        fields = dict(clip_id=clip, take_id="A", source_start=0, source_stop=2)
        self.edit(self.program, 1, "trial-replace", trial_id="same-source", **fields)
        self.observe(2, [11, 12], {})
        self.approve(self.program, 2, 0, 2, "QT")
        sealed = self.seal(self.program, 2, "old-delivery")
        self.assertEqual([item["review_id"] for item in sealed["review_evidence"]], ["QT"])
        self.withdraw(2, "same-source", "restore")
        self.observe(3, [11, 12], {"QA": [[0, 2]]})
        self.edit(self.program, 3, "replace", **fields)
        self.observe(4, [11, 12], {})
        self.reopen()
        self.assertEqual(self.get("/release", release_id=sealed["release_id"]), sealed)
        self.assertEqual(self.seal(self.program, 2, "old-delivery"), sealed)


class ReadyHandler(StudioRequestHandler):
    def do_GET(self):
        if self.path == "/ready":
            self._respond(200, {"ready": True})
        else:
            super().do_GET()


def main():
    parser = argparse.ArgumentParser(description="Run the studio or replay its dubbing scene")
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("baseline")
    modes.add_parser("feature")
    server_args = modes.add_parser("serve")
    server_args.add_argument("--host", choices=("127.0.0.1",), required=True)
    server_args.add_argument("--port", type=int, required=True)
    server_args.add_argument("--db", default="studio.sqlite3")
    args = parser.parse_args()
    if args.mode == "serve":
        with serve(args.db, args.port) as server:
            server.RequestHandlerClass = ReadyHandler
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
        return 0
    names = ("test_baseline",) if args.mode == "baseline" else (
        "test_hidden_first", "test_top_first", "test_equal_source_and_archive",
    )
    suite = unittest.TestSuite(TrialScene(name) for name in names)
    return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
