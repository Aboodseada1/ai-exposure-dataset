import csv
import io
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from refresh import FILES, HEADERS, publish, validate

NOW = datetime(2027, 1, 1, tzinfo=timezone.utc)
STAMP = "2027-01-01T00:00:00.000Z"


def csv_file(kind, *rows):
    stream = io.StringIO()
    stream.write(f"# aikillswhat.com - {kind}\n# Generated {STAMP} - {len(rows)} rows\n")
    stream.write(HEADERS[kind] + "\n")
    csv.writer(stream, lineterminator="\n").writerows(rows)
    return stream.getvalue()


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.stats = {"meta": {"generatedAt": STAMP}, "data": {"coverage": {
            "occupations": 2, "models": 1, "scored": 1, "lastCalculatedAt": STAMP, "lastModelAt": STAMP}}}
        self.job = ["a", "One, two", "", "General", "Services", "0", "0", "0", "1",
                    "1", "", "", "", STAMP, "https://aikillswhat.com/jobs/a"]
        self.empty = ["b", "Other", "", "General", "Services", "", "", "", "2",
                      "0.5", "", "", "", "", "https://aikillswhat.com/jobs/b"]
        self.model = ["m", "New", "Example", "example", "", "text, video", "https://example.org",
                      "reviewed", STAMP, "https://aikillswhat.com/models/m"]
        self.pair = {"jobs": csv_file("jobs", self.job, self.empty), "models": csv_file("models", self.model)}

    def test_blank_is_different_from_zero(self):
        validate(self.pair, self.stats, NOW)
        self.job[9] = "0.5"
        with self.assertRaises(ValueError):
            validate({**self.pair, "jobs": csv_file("jobs", self.job, self.empty)}, self.stats, NOW)

    def test_bad_content_or_schema(self):
        text = self.pair["models"]
        for invalid in ("<html>gateway error</html>", text[:-5], text.replace("source_url", "url"),
                        text.replace("https://example.org", ""), text.replace("1 rows", "2 rows")):
            with self.assertRaises(ValueError):
                validate({**self.pair, "models": invalid}, self.stats, NOW)

    def test_repeated_slugs_and_inconsistent_index(self):
        with self.assertRaises(ValueError):
            validate({**self.pair, "jobs": csv_file("jobs", self.job, self.job)}, self.stats, NOW)
        self.stats["data"]["coverage"]["scored"] = 2
        with self.assertRaises(ValueError):
            validate(self.pair, self.stats, NOW)

    def test_stale_exports_or_outdated_scores(self):
        with self.assertRaises(ValueError):
            validate(self.pair, self.stats, NOW + timedelta(hours=5))
        self.stats["data"]["coverage"]["lastCalculatedAt"] = "2027-01-01T00:01:00Z"
        with self.assertRaises(ValueError):
            validate(self.pair, self.stats, NOW)

    def test_day_rollover_changes_both_files_but_same_day_noise_does_not(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for key, name in FILES.items():
                (directory / name).write_text(self.pair[key])
            def later(replacement):
                return {k: v.replace(STAMP, replacement, 1) for k, v in self.pair.items()}
            publish(later("2027-01-01T00:15:00Z"), directory)
            self.assertEqual(self.pair["jobs"], (directory / FILES["jobs"]).read_text())
            tomorrow = later("2027-01-02T00:01:00Z")
            publish(tomorrow, directory)
            with self.assertRaises(ValueError):
                publish(self.pair, directory)
            for k, name in FILES.items():
                self.assertEqual(tomorrow[k], (directory / name).read_text())


if __name__ == "__main__":
    unittest.main()
