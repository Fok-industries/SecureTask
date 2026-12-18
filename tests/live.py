"""Integration test for the local SecureTask demo. Python >= 3.10, no dependencies."""
import json
import sys
import time
import uuid
from html.parser import HTMLParser
from http.cookiejar import CookieJar, DefaultCookiePolicy
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import (
    HTTPCookieProcessor, HTTPRedirectHandler, ProxyHandler, Request, build_opener,
)

ROOT = "http://localhost:8081"
DISCOVERY = "/auth/realms/securetask/.well-known/openid-configuration"


def is_local(url):
    parsed = urlsplit(url)
    return (parsed.scheme, parsed.hostname, parsed.port) == ("http", "localhost", 8081)


class LocalhostCookiePolicy(DefaultCookiePolicy):
    """Match browsers' Secure-cookie exception only on the local demo origin."""

    def return_ok_secure(self, cookie, request):
        if request.type == "http" and is_local(request.get_full_url()):
            return True
        return super().return_ok_secure(cookie, request)


class LocalRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not is_local(newurl):
            raise RuntimeError("Unexpected redirect outside the demo origin")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def browser():
    opener = build_opener(
        ProxyHandler({}),
        LocalRedirects(),
        HTTPCookieProcessor(CookieJar(policy=LocalhostCookiePolicy())),
    )
    opener.addheaders = [("User-Agent", "SecureTask-local-test/2.0")]
    return opener


class Form(HTMLParser):
    def __init__(self):
        super().__init__()
        self.action = None
        self.in_login = False
        self.hidden = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "form" and a.get("id") == "kc-form-login":
            self.action = a.get("action")
            self.in_login = True
        elif tag == "input" and self.in_login:
            if a.get("type") == "hidden" and a.get("name"):
                self.hidden[a["name"]] = a.get("value", "")

    def handle_endtag(self, tag):
        if tag == "form":
            self.in_login = False


def api(b, path, status=200, method="GET", data=None):
    req = Request(
        ROOT + "/api/" + path,
        data=json.dumps(data).encode() if data is not None else None,
        method=method,
        headers={"Origin": ROOT, "Content-Type": "application/json"},
    )
    try:
        r = b.open(req, timeout=20)
    except HTTPError as exc:
        r = exc
    with r:
        if r.code != status:
            raise RuntimeError(f"{method} /api/{path}: HTTP {r.code}, expected {status}")
        result = json.load(r)
    print(f"PASS: {method} /api/{path} -> {status}", flush=True)
    return result


def error_summary(exc):
    # No cookie values, authorization codes or credentials in terminal output.
    raw = exc.read().decode("utf-8", errors="replace")
    known = [
        "Cookie not found", "Restart login cookie not found", "Invalid state",
        "Invalid username or password", "Invalid parameter: redirect_uri",
        "Invalid request", "OIDC exchange or validation failed", "Application role required",
    ]
    match = next((msg for msg in known if msg.lower() in raw.lower()), "See Keycloak and BFF logs")
    return f"HTTP {exc.code} at {urlsplit(exc.geturl()).path}: {match}"


def login(user):
    b = browser()
    try:
        with b.open(ROOT + "/api/login", timeout=20) as page:
            f = Form()
            page_url = page.url
            f.feed(page.read().decode("utf-8", errors="replace"))
        if not f.action:
            raise RuntimeError("Expected Keycloak login form")
        url = urljoin(page_url, f.action)
        if not is_local(url) or not urlsplit(url).path.startswith("/auth/"):
            raise RuntimeError("Unexpected login form action")
        data = urlencode({**f.hidden, "username": user, "password": user.capitalize() + "-demo-123"}).encode()
        with b.open(Request(url, data=data, headers={
            "Origin": ROOT,
            "Referer": page_url,
            "Content-Type": "application/x-www-form-urlencoded",
        }), timeout=30) as response:
            f = Form()
            f.feed(response.read().decode("utf-8", errors="replace"))
            if f.action:
                raise RuntimeError("Login form was returned again; check the demo credentials")
    except HTTPError as exc:
        raise RuntimeError(f"Login {user}: {error_summary(exc)}") from None
    if api(b, "me")["username"] != user:
        raise RuntimeError(f"Login {user}: unexpected identity")
    print(f"PASS: fresh login as {user}", flush=True)
    return b


def check_nodes(single):
    nodes = set()
    for _ in range(30):
        try:
            with browser().open(ROOT + DISCOVERY, timeout=5) as r:
                if json.load(r)["issuer"] != ROOT + "/auth/realms/securetask":
                    raise RuntimeError("Unexpected OIDC issuer")
                upstream = r.headers.get("X-Keycloak-Upstream")
                if not upstream:
                    raise RuntimeError("X-Keycloak-Upstream header missing")
                nodes.add(upstream.split(",")[-1].strip())
                if len(nodes) >= (1 if single else 2):
                    break
        except (URLError, TimeoutError):
            pass
        time.sleep(2)
    else:
        raise RuntimeError("Check Nginx and replica readiness")
    print("OIDC upstreams:", sorted(nodes), flush=True)


def main():
    check_nodes("--single" in sys.argv)
    api(browser(), "tasks", 401)
    alice = login("alice")
    tid = api(alice, "tasks", 201, "POST", {"title": "CI " + uuid.uuid4().hex})["id"]
    path = f"tasks/{tid}"
    api(alice, path, 403, "DELETE")
    if tid in [t["id"] for t in api(login("bob"), "tasks")]:
        raise RuntimeError("Bob can see Alice's task")
    print("PASS: Bob cannot see Alice's task", flush=True)
    admin = login("manager")
    if tid not in [t["id"] for t in api(admin, "tasks")]:
        raise RuntimeError("Manager cannot see Alice's task")
    print("PASS: Manager can see Alice's task", flush=True)
    api(admin, path, 200, "DELETE")
    print("PASS: new logins, role checks and task isolation", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, OSError) as exc:
        sys.exit(f"FAIL: {exc}")
