"""Manage only the reviewed pilot rule. Never overwrite a UI edit."""
import getpass
import json
import sys
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def manage(action, token, endpoint="https://keep.lajas.tech/backend/rules"):
    spec = json.loads(Path(__file__).with_name("files").joinpath("rule.json").read_text())
    http = build_opener(NoRedirect)

    def request(method, suffix="", data=None):
        req = Request(endpoint + suffix, data, method=method, headers={
            "X-API-KEY": token, "Content-Type": "application/json"})
        with http.open(req, timeout=15) as response:
            return response.read()

    def current():
        matches = [r for r in json.loads(request("GET")) if r["name"] == spec["ruleName"]]
        if not matches:
            return None
        rule, = matches
        fields = {"definition_cel": "celQuery", "definition": "sqlQuery",
                  "timeframe": "timeframeInSeconds", "grouping_criteria": "groupingCriteria",
                  "resolve_on": "resolveOn", "create_on": "createOn", "require_approve": "requireApprove",
                  "incident_name_template": "incidentNameTemplate"}
        if any(rule[k] != spec[v] for k, v in fields.items()) or rule["multi_level"] or rule["threshold"] != 1:
            raise SystemExit("Conflicting pilot rule; review before changing it")
        return rule["id"]

    existing = current()
    if action == "apply" and not existing:
        request("POST", data=json.dumps(spec).encode())
    elif action == "remove" and existing:
        request("DELETE", "/" + existing)
    result = current()
    if bool(result) != (action != "remove"):
        raise SystemExit("Pilot rule verification failed")
    print(result or "absent")


if __name__ == "__main__":
    if sys.argv[1:] not in (["apply"], ["check"], ["remove"]):
        raise SystemExit("usage: python3 rule.py apply|check|remove")
    manage(sys.argv[1], getpass.getpass("Temporary Keep rule API key: "))
