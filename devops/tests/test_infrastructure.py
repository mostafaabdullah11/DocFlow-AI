"""
DocFlow AI - Infrastructure Integration Tests.

Validates the running Docker Compose environment without
modifying application data or deleting containers.
"""

import json
import os
import subprocess
import unittest
from urllib.request import urlopen


PROJECT_NAME = os.getenv(
    "DOCFLOW_TEST_PROJECT",
    "docflow-ops-test",
)

BACKEND_URL = os.getenv(
    "DOCFLOW_TEST_BACKEND_URL",
    "http://127.0.0.1:8001",
)

FRONTEND_URL = os.getenv(
    "DOCFLOW_TEST_FRONTEND_URL",
    "http://127.0.0.1:8081",
)


def run_command(*args):
    result = subprocess.run(
        args,
        capture_output=True,
        text=True,
        check=True,
    )

    return result.stdout.strip()


def compose(*args):
    return run_command(
        "docker",
        "compose",
        "-p",
        PROJECT_NAME,
        *args,
    )


def get_response(url):
    with urlopen(url, timeout=15) as response:
        return (
            response.status,
            response.read().decode("utf-8"),
        )


class InfrastructureTests(unittest.TestCase):

    def test_01_docker_engine(self):
        version = run_command(
            "docker",
            "info",
            "--format",
            "{{.ServerVersion}}",
        )

        self.assertTrue(version)

    def test_02_compose_configuration(self):
        compose("config", "--quiet")

    def test_03_required_services(self):
        services = compose(
            "config",
            "--services",
        ).splitlines()

        for service in (
            "db",
            "migrate",
            "backend",
            "frontend",
        ):
            self.assertIn(service, services)

    def test_04_database_health(self):
        container = compose("ps", "-q", "db")

        status = run_command(
            "docker",
            "inspect",
            "--format",
            "{{.State.Health.Status}}",
            container,
        )

        self.assertEqual(status, "healthy")

    def test_05_postgresql_version(self):
        version = compose(
            "exec",
            "-T",
            "db",
            "postgres",
            "--version",
        )

        self.assertIn("PostgreSQL) 16.", version)

    def test_06_migration_container(self):
        container = compose(
            "ps",
            "-a",
            "-q",
            "migrate",
        )

        status = run_command(
            "docker",
            "inspect",
            "--format",
            "{{.State.Status}}:{{.State.ExitCode}}",
            container,
        )

        self.assertEqual(status, "exited:0")

    def test_07_migration_count(self):
        from pathlib import Path

        root = Path(__file__).resolve().parents[2]

        expected = len(
            list(
                (root / "database/migrations").glob("*.sql")
            )
        )

        user = compose(
            "exec", "-T", "db",
            "printenv", "POSTGRES_USER",
        )

        database = compose(
            "exec", "-T", "db",
            "printenv", "POSTGRES_DB",
        )

        actual = compose(
            "exec", "-T", "db",
            "psql",
            "-U", user,
            "-d", database,
            "-tAc",
            "SELECT COUNT(*) FROM schema_migrations;",
        )

        self.assertEqual(int(actual), expected)

    def test_08_backend_health(self):
        status, body = get_response(
            f"{BACKEND_URL}/health"
        )

        self.assertEqual(status, 200)
        self.assertEqual(
            json.loads(body)["status"],
            "ok",
        )

    def test_09_backend_readiness(self):
        status, body = get_response(
            f"{BACKEND_URL}/ready"
        )

        data = json.loads(body)

        self.assertEqual(status, 200)
        self.assertEqual(data["status"], "ready")
        self.assertEqual(data["storage"], "postgres")
        self.assertEqual(data["database"], "connected")
        self.assertEqual(data["schema"], "ready")
        self.assertTrue(data["persistent"])

    def test_10_frontend_health(self):
        status, body = get_response(
            f"{FRONTEND_URL}/health"
        )

        self.assertEqual(status, 200)
        self.assertEqual(body.strip(), "OK")

    def test_11_frontend_application(self):
        status, body = get_response(FRONTEND_URL)

        self.assertEqual(status, 200)
        self.assertIn("<html", body.lower())

    def test_12_reverse_proxy_health(self):
        status, body = get_response(
            f"{FRONTEND_URL}/api/health"
        )

        self.assertEqual(status, 200)
        self.assertEqual(
            json.loads(body)["status"],
            "ok",
        )

    def test_13_reverse_proxy_readiness(self):
        status, body = get_response(
            f"{FRONTEND_URL}/api/ready"
        )

        self.assertEqual(status, 200)
        self.assertEqual(
            json.loads(body)["database"],
            "connected",
        )

    def test_14_spa_routing(self):
        status, body = get_response(
            f"{FRONTEND_URL}/login"
        )

        self.assertEqual(status, 200)
        self.assertIn("<html", body.lower())

    def test_15_real_ai_enabled(self):
        mode = compose(
            "exec", "-T", "backend",
            "printenv", "AI_PROCESSING_MODE",
        )

        self.assertEqual(mode, "real")

    def test_16_external_llm_disabled(self):
        mode = compose(
            "exec", "-T", "backend",
            "printenv", "DOCFLOW_ENABLE_LLM",
        )

        self.assertEqual(mode, "0")

    def test_17_ai_pipeline_import(self):
        output = compose(
            "exec", "-T", "backend",
            "python", "-c",
            "from ai.pipeline import process_document; "
            "print('OK')",
        )

        self.assertEqual(output, "OK")

    def test_18_english_ocr(self):
        output = compose(
            "exec", "-T", "backend",
            "tesseract", "--list-langs",
        )

        self.assertIn("eng", output.splitlines())

    def test_19_non_root_backend(self):
        uid = compose(
            "exec", "-T", "backend",
            "id", "-u",
        )

        self.assertNotEqual(uid, "0")

    def test_20_private_database_network(self):
        network = f"{PROJECT_NAME}_database_network"

        internal = run_command(
            "docker",
            "network",
            "inspect",
            "--format",
            "{{.Internal}}",
            network,
        )

        self.assertEqual(internal, "true")

    def test_21_database_volume(self):
        volume = f"{PROJECT_NAME}_postgres_data"

        name = run_command(
            "docker",
            "volume",
            "inspect",
            "--format",
            "{{.Name}}",
            volume,
        )

        self.assertEqual(name, volume)

    def test_22_frontend_database_isolation(self):
        container = compose("ps", "-q", "frontend")

        output = run_command(
            "docker",
            "inspect",
            "--format",
            "{{json .NetworkSettings.Networks}}",
            container,
        )

        networks = json.loads(output)

        self.assertNotIn(
            f"{PROJECT_NAME}_database_network",
            networks,
        )

    def test_23_environment_not_tracked(self):
        output = run_command(
            "git", "ls-files", "--", ".env"
        )

        self.assertEqual(output, "")

    def test_24_environment_ignored(self):
        output = run_command(
            "git", "check-ignore", ".env"
        )

        self.assertEqual(output, ".env")


if __name__ == "__main__":
    unittest.main(verbosity=2)