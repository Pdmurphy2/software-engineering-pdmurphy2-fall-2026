"""Check catalog failures and real PostgreSQL queries without external route requests"""

import os
from pathlib import Path
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.main import app


class TrailApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_missing_database_configuration_returns_readable_error(self):
        with patch.dict(os.environ, {"DATABASE_URL": ""}):
            response = self.client.get("/api/trails")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"], "The trail catalog is not configured")

    def test_connection_failure_does_not_expose_database_credentials(self):
        import psycopg

        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://private-user:private-password@db/catalog"}):
            with patch("backend.trails.psycopg.connect", side_effect=psycopg.OperationalError("private-password")):
                response = self.client.get("/api/trails")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"], "The trail catalog is temporarily unavailable")
        self.assertNotIn("private-password", response.text)

    def test_oversized_query_is_rejected_before_querying_database(self):
        with patch("backend.main.find_trails") as find_trails:
            response = self.client.get("/api/trails", params={"q": "x" * 101})
        self.assertEqual(response.status_code, 422)
        find_trails.assert_not_called()


@unittest.skipUnless(os.environ.get("TEST_DATABASE_URL"), "Set TEST_DATABASE_URL to run PostgreSQL checks")
class TrailDatabaseTests(unittest.TestCase):
    def setUp(self):
        import psycopg
        from psycopg import sql
        from psycopg.conninfo import make_conninfo

        # Each test gets its own schema so application tables and user edits stay untouched
        self.database_url = os.environ["TEST_DATABASE_URL"]
        self.schema = "trail_test_" + uuid4().hex
        with psycopg.connect(self.database_url) as connection:
            connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(self.schema)))
        self.addCleanup(self.remove_schema)
        test_url = make_conninfo(self.database_url, options="-c search_path=" + self.schema)
        database_patch = patch.dict(os.environ, {"DATABASE_URL": test_url})
        database_patch.start()
        self.addCleanup(database_patch.stop)
        self.test_url = test_url
        seed_sql = Path(__file__).parents[1] / "sql" / "001_trails.sql"
        with psycopg.connect(test_url) as connection:
            connection.execute(seed_sql.read_text())
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def remove_schema(self):
        """Remove only the randomly named schema created for this test"""
        import psycopg
        from psycopg import sql

        with psycopg.connect(self.database_url) as connection:
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(self.schema)))

    def test_catalog_returns_five_sorted_trails_with_named_points_and_metric_units(self):
        response = self.client.get("/api/trails")
        self.assertEqual(response.status_code, 200)
        trails = response.json()
        self.assertEqual(len(trails), 5)
        self.assertEqual([trail["name"] for trail in trails], sorted(trail["name"] for trail in trails))
        blue_lakes = trails[0]
        self.assertEqual(blue_lakes["name"], "Blue Lakes Trail #201")
        self.assertEqual(blue_lakes["trailhead"], {"lat": 38.0339793, "lon": -107.8076779})
        self.assertEqual(blue_lakes["destination"], {"lat": 38.002891, "lon": -107.815990})
        self.assertAlmostEqual(blue_lakes["distance_m"], 5004.15)
        self.assertEqual(blue_lakes["elevation_gain_m"], 467)
        self.assertEqual(set(blue_lakes), {"id", "name", "region", "trailhead", "destination", "distance_m", "elevation_gain_m"})

    def test_search_is_trimmed_case_insensitive_and_matches_part_of_name(self):
        response = self.client.get("/api/trails", params={"q": "  rIvErWaY  "})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([trail["name"] for trail in response.json()], ["Montrose Riverway Trail"])

    def test_empty_and_whitespace_search_return_whole_catalog(self):
        for query in ("", "   "):
            with self.subTest(query=query):
                response = self.client.get("/api/trails", params={"q": query})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(len(response.json()), 5)

    def test_unmatched_and_sql_like_text_are_literal_searches(self):
        for query in ("No such trail", "%", "_", "' OR TRUE --"):
            with self.subTest(query=query):
                response = self.client.get("/api/trails", params={"q": query})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), [])
        self.assertEqual(len(self.client.get("/api/trails").json()), 5)

    def test_seed_can_be_reapplied_without_duplicates_or_overwriting_edits(self):
        import psycopg

        seed_sql = Path(__file__).parents[1] / "sql" / "001_trails.sql"
        with psycopg.connect(self.test_url) as connection:
            connection.execute("UPDATE trails SET region = %s WHERE name = %s", ("Edited region", "Blue Lakes Trail #201"))
            connection.execute(seed_sql.read_text())
        trails = self.client.get("/api/trails").json()
        self.assertEqual(len(trails), 5)
        self.assertEqual(trails[0]["region"], "Edited region")

    def test_database_changes_are_read_on_the_next_request(self):
        import psycopg

        with psycopg.connect(self.test_url) as connection:
            connection.execute("UPDATE trails SET name = %s WHERE name = %s", ("Updated trail", "Blue Lakes Trail #201"))
        response = self.client.get("/api/trails", params={"q": "Updated"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["name"], "Updated trail")


if __name__ == "__main__":
    unittest.main()
