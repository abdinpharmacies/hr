from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDoctorPrescription(TransactionCase):
    def _create_legacy_doctor(self, name, code=None, specialty=None, active=True):
        self.env.cr.execute(
            """
            INSERT INTO ab_doctor
                (name, code, specialty, active, create_uid, create_date, write_uid, write_date)
            VALUES
                (%s, %s, %s, %s, %s, now(), %s, now())
            RETURNING id
            """,
            [name, code, specialty, active, self.env.uid, self.env.uid],
        )
        doctor_id = self.env.cr.fetchone()[0]
        return self.env["ab_doctor"].browse(doctor_id)

    def test_doctor_display_name_includes_code_name_and_specialty(self):
        doctor = self.env["ab_doctor"].create({
            "name": "Dr. Test",
            "code": "D001",
            "specialty": "Cardiology",
        })

        self.assertEqual(doctor.display_name, "D001 - Dr. Test - Cardiology")

    def test_doctor_display_name_omits_empty_parts(self):
        no_code = self._create_legacy_doctor(
            "Dr. No Code",
            specialty="Pediatrics",
        )
        no_specialty = self._create_legacy_doctor(
            "Dr. No Specialty",
            code="D002",
        )
        name_only = self._create_legacy_doctor("Dr. Name Only")

        self.assertEqual(no_code.display_name, "Dr. No Code - Pediatrics")
        self.assertEqual(no_specialty.display_name, "D002 - Dr. No Specialty")
        self.assertEqual(name_only.display_name, "Dr. Name Only")

    def test_doctor_display_name_search_by_code(self):
        doctor = self.env["ab_doctor"].create({
            "name": "Dr. Code Search",
            "code": "D003",
            "specialty": "Neurology",
        })

        found = self.env["ab_doctor"].search([("display_name", "ilike", "D003")])

        self.assertIn(doctor, found)

    def test_doctor_display_name_search_by_specialty(self):
        doctor = self.env["ab_doctor"].create({
            "name": "Dr. Specialty Search",
            "code": "D004",
            "specialty": "Dermatology",
        })

        found = self.env["ab_doctor"].search([("display_name", "ilike", "Dermatology")])

        self.assertIn(doctor, found)

    def test_doctor_create_accepts_valid_codes_and_preserves_case(self):
        doctors = self.env["ab_doctor"].create([
            {"name": "Dr. Letters", "code": "ABC", "specialty": "General"},
            {"name": "Dr. Digits", "code": "123", "specialty": "General"},
            {"name": "Dr. Mixed", "code": "AbC123", "specialty": "General"},
        ])

        self.assertEqual(doctors.mapped("code"), ["ABC", "123", "AbC123"])

    def test_doctor_create_rejects_missing_code_and_specialty(self):
        with self.assertRaises(ValidationError):
            self.env["ab_doctor"].create({"name": "Dr. Missing Code", "specialty": "General"})
        with self.assertRaises(ValidationError):
            self.env["ab_doctor"].create({"name": "Dr. Blank Code", "code": "   ", "specialty": "General"})
        with self.assertRaises(ValidationError):
            self.env["ab_doctor"].create({"name": "Dr. Missing Specialty", "code": "MISSPEC"})
        with self.assertRaises(ValidationError):
            self.env["ab_doctor"].create({"name": "Dr. Blank Specialty", "code": "BLANKSPEC", "specialty": "   "})

    def test_doctor_create_rejects_invalid_code_formats(self):
        invalid_codes = ["ASK 300", "ASK-300", "ASK_300", "ASK@300", "دكتور"]
        for index, code in enumerate(invalid_codes):
            with self.subTest(code=code), self.assertRaises(ValidationError):
                self.env["ab_doctor"].create({
                    "name": f"Dr. Invalid Code {index}",
                    "code": code,
                    "specialty": "General",
                })

    def test_doctor_create_rejects_case_insensitive_existing_duplicates(self):
        self.env["ab_doctor"].create({
            "name": "Dr. Duplicate Active",
            "code": "dupactive",
            "specialty": "General",
        })
        self._create_legacy_doctor("Dr. Duplicate Archived", code="duparchived", specialty="General", active=False)

        with self.assertRaises(ValidationError):
            self.env["ab_doctor"].create({
                "name": "Dr. Duplicate Active New",
                "code": "DUPACTIVE",
                "specialty": "General",
            })
        with self.assertRaises(ValidationError):
            self.env["ab_doctor"].create({
                "name": "Dr. Duplicate Archived New",
                "code": "DUPARCHIVED",
                "specialty": "General",
            })

    def test_doctor_create_rejects_multi_create_duplicate_codes(self):
        with self.assertRaises(ValidationError):
            self.env["ab_doctor"].create([
                {"name": "Dr. Multi A", "code": "MULTIDUP", "specialty": "General"},
                {"name": "Dr. Multi B", "code": "multidup", "specialty": "General"},
            ])

    def test_existing_incomplete_doctor_allows_unrelated_edits(self):
        doctor = self._create_legacy_doctor("Dr. Legacy Incomplete")

        doctor.write({"phone": "01000000000"})

        self.assertEqual(doctor.phone, "01000000000")

    def test_existing_doctor_validates_changed_code_and_specialty(self):
        doctor = self._create_legacy_doctor("Dr. Legacy Change")

        with self.assertRaises(ValidationError):
            doctor.write({"code": "BAD-CODE"})
        with self.assertRaises(ValidationError):
            doctor.write({"specialty": "   "})

        doctor.write({"code": "LEGACY1", "specialty": "General"})
        self.assertEqual(doctor.code, "LEGACY1")
        self.assertEqual(doctor.specialty, "General")
