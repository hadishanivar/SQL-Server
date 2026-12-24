import unittest

from database.connection import build_connection_string, odbc_escape


class ConnectionTests(unittest.TestCase):
    def test_odbc_escape_doubles_closing_brace(self):
        self.assertEqual(odbc_escape("a}b"), "{a}}b}")

    def test_sql_auth_with_port(self):
        value = build_connection_string(
            server="localhost", database="Holoo", auth="sql",
            username="sa", password="p}w", port="1433",
            driver="ODBC Driver 17 for SQL Server")
        self.assertIn("DRIVER={ODBC Driver 17 for SQL Server}", value)
        self.assertIn("SERVER={localhost,1433}", value)
        self.assertIn("DATABASE={Holoo}", value)
        self.assertIn("UID={sa}", value)
        self.assertIn("PWD={p}}w}", value)
        self.assertIn("Encrypt=yes", value)
        self.assertTrue(value.endswith(";"))

    def test_instance_wins_and_both_rejected(self):
        value = build_connection_string(
            server="SRV", database="Holoo", auth="sql", username="u",
            password="p", instance="SQLEXPRESS")
        self.assertIn("SERVER={SRV\\SQLEXPRESS}", value)
        with self.assertRaises(ValueError):
            build_connection_string(
                server="SRV", database="Holoo", auth="sql", username="u",
                password="p", instance="SQLEXPRESS", port="1433")

    def test_legacy2008_disables_encryption(self):
        value = build_connection_string(
            server="localhost", database="Holoo", auth="sql", username="u",
            password="p", encrypt=False)
        self.assertIn("Encrypt=no", value)

    def test_windows_auth_has_no_credentials(self):
        value = build_connection_string(
            server="localhost", database="Holoo", auth="windows")
        self.assertIn("Trusted_Connection=yes", value)
        self.assertNotIn("UID=", value)
        self.assertNotIn("PWD=", value)

    def test_validation_errors(self):
        with self.assertRaises(ValueError):
            build_connection_string(server=" ", database="Holoo")
        with self.assertRaises(ValueError):
            build_connection_string(server="localhost", database="")
        with self.assertRaises(ValueError):
            build_connection_string(server="localhost", database="Holoo",
                                   auth="sql", username="u", password=None)
        with self.assertRaises(ValueError):
            build_connection_string(server="localhost", database="Holoo",
                                   auth="sql", username="", password="p")
        with self.assertRaises(ValueError):
            build_connection_string(server="localhost", database="Holoo",
                                   port="not-a-port")


if __name__ == "__main__":
    unittest.main()
