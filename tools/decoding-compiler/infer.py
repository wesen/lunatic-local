"""Streaming client for the opt-in local programmable inference API."""
from contextlib import contextmanager
from http.client import HTTPConnection, HTTPException
import json
from urllib.parse import quote, urlsplit


class TransportError(OSError):
    """The HTTP stream was interrupted before a terminal record."""


def _events(lines):
    invocation = None
    seq = 0
    for line in lines:
        if not line.startswith(b"data:"):
            continue
        item = json.loads(line[5:])
        if not isinstance(item, dict) or not isinstance(item.get("type"), str):
            raise ValueError("invalid inference event")
        if seq == 0:
            invocation = item.get("id")
            if item["type"] != "inference.start" or not isinstance(invocation, str) or not invocation:
                raise ValueError("expected inference.start and invocation ID")
        elif item["type"] == "inference.start":
            raise ValueError("duplicate inference.start")
        if item.get("id") != invocation or type(item.get("seq")) is not int or item["seq"] != seq:
            raise ValueError("unexpected invocation or sequence")
        seq += 1
        if item["type"] == "inference.error":
            raise RuntimeError(item["message"])
        yield item
        if item["type"] == "inference.complete":
            return
    raise TransportError("inference stream ended before completion")


class Client:
    def __init__(self, base_url, token, timeout=None):
        url = urlsplit(base_url)
        if url.scheme != "http" or not url.hostname or url.path.strip("/"):
            raise ValueError("expected HTTP server origin")
        self._host, self._port, self._timeout = url.hostname, url.port, timeout
        self._headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}

    @contextmanager
    def _open(self, method, path, data=None):
        connection = HTTPConnection(self._host, self._port, timeout=self._timeout)
        try:
            body = None if data is None else json.dumps(data, allow_nan=False).encode()
            connection.request(method, "/v1/" + path, body, self._headers)
            with connection.getresponse() as response:
                if response.status != 200:
                    raise RuntimeError(response.read().decode("utf-8", errors="replace"))
                yield response
        except (OSError, HTTPException) as exc:
            raise TransportError(str(exc)) from exc
        finally:
            connection.close()

    def _json(self, method, path, data=None):
        with self._open(method, path, data) as response:
            return json.load(response)

    def programs(self):
        return self._json("GET", "programs")

    def modes(self):
        return self._json("GET", "modes")

    def register(self, definition):
        return self._json("POST", "programs", definition)

    def publish(self, name, programs):
        return self._json("POST", "modes", {"name": name, "programs": programs})

    def unload(self, table, reference):
        if table not in ("programs", "modes"):
            raise ValueError("expected programs or modes")
        return self._json("DELETE", table + "/" + quote(reference, safe="@"))

    def install(self, document):
        refs = {p["name"]: self.register(p)["ref"] for p in document["programs"]}
        pins = {}
        for mode in document["modes"]:
            names = [refs.get(key, key) for key in mode["programs"]]
            pins[mode["name"]] = self.publish(mode["name"], names)["ref"]
        return pins

    def invocation(self, invocation_id):
        return self._json("GET", "invocations/" + quote(invocation_id, safe=""))

    def _stream(self, path, params):
        with self._open("POST", path, params) as response:
            yield from _events(response)

    def infer(self, **params):
        return self._stream("infer", params)

    def warmup(self, mode, **params):
        return self._stream("modes/" + quote(mode, safe="@") + "/warmup", params)
