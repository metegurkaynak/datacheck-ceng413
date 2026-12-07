from django.test import SimpleTestCase

from core.csv_engine import CSVValidationError, evaluate_check, parse_csv


class CSVEngineTests(SimpleTestCase):
    def test_utf8_bom_and_whitespace(self):
        data = parse_csv(b"\xef\xbb\xbf id , price \r\n A , 12.5 \r\n")
        self.assertEqual(data.headers, ("id", "price"))
        self.assertEqual(data.rows[0], {"id": "A", "price": "12.5"})

    def test_rejects_invalid_shapes_and_encoding(self):
        for content in [b"", b"id,id\na,b\n", b",price\na,1\n", b"id,price\na,1,extra\n", b'id,price\n"unclosed,1\n', b"id\n\xff\n", b"id\n\x00\n", b"id,price\n"]:
            with self.subTest(content=content):
                with self.assertRaises(CSVValidationError):
                    parse_csv(content)

    def test_enforces_byte_and_row_limits(self):
        with self.assertRaises(CSVValidationError):
            parse_csv(b"id\nA\n", max_bytes=3)
        with self.assertRaises(CSVValidationError):
            parse_csv(b"id\nA\nB\n", max_rows=1)

    def test_required_field_and_error_line(self):
        data = parse_csv(b"id,price\nA,2\n ,3\n")
        result = evaluate_check(data, {"type": "REQUIRED", "column": "id"})
        self.assertEqual(result["status"], "FAILED")
        self.assertEqual(result["failure_count"], 1)
        self.assertEqual(result["examples"][0]["row"], 3)

    def test_uniqueness_ignores_empty_cells_and_is_case_sensitive(self):
        data = parse_csv(b"id,price\nA,1\na,2\n,3\n,4\nA,5\n")
        result = evaluate_check(data, {"type": "UNIQUE", "column": "id"})
        self.assertEqual(result["failure_count"], 1)
        self.assertEqual(result["examples"][0]["row"], 6)

    def test_numeric_rejects_non_finite_and_formatted_values(self):
        for value in ["NaN", "Infinity", "1_000", "$12", "abc", ""]:
            with self.subTest(value=value):
                data = parse_csv(f"price,id\n{value},A\n".encode())
                self.assertEqual(evaluate_check(data, {"type": "NUMBER", "column": "price"})["status"], "FAILED")
        for value in ["0", "-1.5", ".25", "1e3"]:
            with self.subTest(value=value):
                data = parse_csv(f"price\n{value}\n".encode())
                self.assertEqual(evaluate_check(data, {"type": "NUMBER", "column": "price"})["status"], "PASSED")

    def test_range_is_inclusive(self):
        data = parse_csv(b"price\n0\n10\n")
        self.assertEqual(evaluate_check(data, {"type": "RANGE", "column": "price", "lower": "0", "upper": "10"})["status"], "PASSED")
        data = parse_csv(b"price\n-0.01\n10.01\n")
        self.assertEqual(evaluate_check(data, {"type": "RANGE", "column": "price", "lower": "0", "upper": "10"})["failure_count"], 2)

    def test_missing_column_fails_without_exception(self):
        result = evaluate_check(parse_csv(b"id\nA\n"), {"type": "REQUIRED", "column": "missing"})
        self.assertEqual(result["status"], "FAILED")
        self.assertIn("not found", result["message"])

    def test_error_examples_are_bounded(self):
        data = parse_csv(b"price\n-1\n-2\n-3\n")
        result = evaluate_check(data, {"type": "RANGE", "column": "price", "lower": "0"}, example_limit=1)
        self.assertEqual(result["failure_count"], 3)
        self.assertEqual(len(result["examples"]), 1)

    def test_quoted_newline_keeps_physical_start_line(self):
        data = parse_csv(b'id,note\nA,"two\nlines"\n,empty\n')
        result = evaluate_check(data, {"type": "REQUIRED", "column": "id"})
        self.assertEqual(result["examples"][0]["row"], 4)

    def test_manual_check_stays_not_run(self):
        result = evaluate_check(parse_csv(b"id\nA\n"), {"type": "MANUAL"})
        self.assertEqual(result["status"], "NOT_RUN")

    def test_invalid_rule_is_rejected(self):
        data = parse_csv(b"price\n1\n")
        for rule in [{"type": "UNKNOWN", "column": "price"}, {"type": "RANGE", "column": "price"}, {"type": "RANGE", "column": "price", "lower": "2", "upper": "1"}]:
            with self.subTest(rule=rule):
                with self.assertRaises(CSVValidationError):
                    evaluate_check(data, rule)
