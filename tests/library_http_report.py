"""Opt-in pytest report of library routes reached by successful HTTP requests.

Load with -p tests.library_http_report --library-http-report PATH when running
the full library HTTP suite. Ordinary tests do not load this plugin.
"""

import json
from functools import partial
from pathlib import Path

import pytest
from aiohttp.test_utils import TestServer

from astrophoto.api.routes import BASE


LIBRARY_GROUPS = ("assets", "direct-import", "library", "catalog", "equipment")


async def observe_library_response(incoming, response, *, observed):
    route = incoming.match_info.route
    spec = getattr(route.handler, "astrophoto_route", None)
    if (
        spec is not None and spec.typed and spec.group in LIBRARY_GROUPS
        and route.resource is not None and route.resource.canonical == BASE + spec.path
        and incoming.method == spec.method and response.status == spec.status
    ):
        observed.add((spec.group, spec.method, spec.path, spec.status))


def pytest_addoption(parser):
    parser.addoption("--library-http-report", type=Path, metavar="PATH",
                     help="Write actual method/path/status/pytest-node coverage; fail if a declared route is missing.")


def pytest_configure(config):
    output = config.getoption("--library-http-report")
    if output is not None:
        config.pluginmanager.register(LibraryHttpReport(output))


class LibraryHttpReport:
    def __init__(self, output):
        self.output = output
        self.requests = {}

    @pytest.fixture(autouse=True)
    def observe_routes(self, monkeypatch, request):
        observed = self.requests[request.node.nodeid] = set()
        original = TestServer.__init__

        def attach(server, app, *args, **kwargs):
            app.on_response_prepare.append(partial(observe_library_response, observed=observed))
            original(server, app, *args, **kwargs)

        monkeypatch.setattr(TestServer, "__init__", attach)

    def pytest_runtest_logreport(self, report):
        if report.failed or report.skipped:
            self.requests.pop(report.nodeid, None)

    def pytest_sessionfinish(self, session, exitstatus):
        snapshot = Path(__file__).resolve().parents[1] / "docs/api/inventory.json"
        inventory = json.loads(snapshot.read_text(encoding="utf-8"))["http"]
        rows = []
        missing = []
        for group in LIBRARY_GROUPS:
            for endpoint in inventory[group]:
                method, path, status = endpoint["method"], endpoint["path"], endpoint["status"]
                tests = sorted(node for node, hits in self.requests.items() if (group, method, path, status) in hits)
                rows.append({"group": group, "method": method, "path": path, "status": status, "tests": tests})
                if not tests:
                    missing.append(f"{method} {path}")
        result = {"total": len(rows), "covered": len(rows) - len(missing), "missing": missing, "routes": rows}
        self.output.parent.mkdir(parents=True, exist_ok=True)
        self.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        reporter = session.config.pluginmanager.get_plugin("terminalreporter")
        if reporter:
            reporter.write_line(f"Library HTTP coverage: {result['covered']}/{len(rows)}. Report: {self.output}")
        if missing and exitstatus == pytest.ExitCode.OK:
            session.exitstatus = pytest.ExitCode.TESTS_FAILED
