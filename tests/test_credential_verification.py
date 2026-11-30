import copy
import unittest
from unittest.mock import patch

from app import DEMO_CREDENTIALS, FP, KEY_ID, app, check, credential_pdf, sign_credential
from flask import render_template


class CredentialVerificationTests(unittest.TestCase):
    def setUp(self):
        self.credential_id = "00000000-0000-4000-8000-000000000001"
        self.record = copy.deepcopy(DEMO_CREDENTIALS[0])
        signed = sign_credential(self.credential_id, self.record)
        self.credential = {
            **self.record,
            **signed,
            "credential_id": self.credential_id,
            "key_id": KEY_ID,
            "status": "aktif",
        }

    def test_original_active_credential_is_valid(self):
        result = check(self.credential)

        self.assertEqual(result["state"], "valid")
        self.assertTrue(result["hash_ok"])
        self.assertTrue(result["sig_ok"])

    def test_at_least_five_demo_records_have_unique_student_ids(self):
        student_ids = [record["nim"] for record in DEMO_CREDENTIALS]

        self.assertGreaterEqual(len(DEMO_CREDENTIALS), 5)
        self.assertEqual(len(student_ids), len(set(student_ids)))

    def test_changed_name_fails_verification(self):
        tampered = dict(self.credential, nama="Nama Diubah")

        result = check(tampered)

        self.assertEqual(result["state"], "gagal")
        self.assertFalse(result["hash_ok"])
        self.assertFalse(result["sig_ok"])

    def test_changed_academic_value_fails_verification(self):
        tampered = dict(self.credential, nilai_akhir="4.00")

        result = check(tampered)

        self.assertEqual(result["state"], "gagal")
        self.assertFalse(result["hash_ok"])
        self.assertFalse(result["sig_ok"])

    def test_revoked_credential_keeps_valid_signature_but_is_revoked(self):
        revoked = dict(self.credential, status="revoked")

        result = check(revoked)

        self.assertEqual(result["state"], "revoked")
        self.assertTrue(result["hash_ok"])
        self.assertTrue(result["sig_ok"])

    def test_issuer_is_trusted_only_when_fingerprint_matches(self):
        with patch("app.TRUSTED_ISSUER_FINGERPRINT", FP):
            self.assertTrue(check(self.credential)["issuer_trusted"])
        with patch("app.TRUSTED_ISSUER_FINGERPRINT", "0" * 64):
            self.assertFalse(check(self.credential)["issuer_trusted"])

    def test_public_result_warns_when_issuer_has_no_trust_anchor(self):
        with app.test_request_context("http://localhost/"):
            with patch("app.TRUSTED_ISSUER_FINGERPRINT", ""):
                untrusted_html = render_template(
                    "hasil.html", c=self.credential, r=check(self.credential),
                    fp=FP, cid=self.credential_id,
                )
            with patch("app.TRUSTED_ISSUER_FINGERPRINT", FP):
                trusted_html = render_template(
                    "hasil.html", c=self.credential, r=check(self.credential),
                    fp=FP, cid=self.credential_id,
                )

        self.assertIn("SIGNATURE VALID", untrusted_html)
        self.assertIn("belum membuktikan identitas kampus", untrusted_html)
        self.assertIn("VALID", trusted_html)

    def test_pdf_download_has_pdf_signature(self):
        with app.test_request_context("http://localhost/"):
            pdf_data = credential_pdf(self.credential)

        self.assertTrue(pdf_data.startswith(b"%PDF-"))

    def test_pdf_download_route_returns_attachment(self):
        class FakeCursor:
            def fetchone(inner_self):
                return self.credential

        class FakeDatabase:
            def execute(inner_self, _query, _params):
                return FakeCursor()

        with patch("app.db", return_value=FakeDatabase()):
            response = app.test_client().get(
                f"/dokumen/{self.credential_id}.pdf"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/pdf")
        self.assertIn("attachment;", response.headers["Content-Disposition"])
        self.assertTrue(response.data.startswith(b"%PDF-"))


if __name__ == "__main__":
    unittest.main()
