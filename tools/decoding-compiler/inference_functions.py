"""Run compiled inference functions over the streaming infer.Client API."""

from concurrent.futures import CancelledError
from contextlib import closing
from math import isfinite
import operator

from infer import TransportError


_COMPARE = {"<": operator.lt, "<=": operator.le, ">": operator.gt,
            ">=": operator.ge, "==": operator.eq, "!=": operator.ne}
_USAGE = ("prompt_tokens", "completion_tokens", "total_tokens", "cached_tokens")


def _get(bindings, path):
    value = bindings
    parts = path.split(".")
    # Program names can coincide with built-in generation fields.
    if len(parts) >= 3 and parts[2] == "result":
        parts.insert(1, "programs")
    for part in parts:
        if not isinstance(value, dict) or part not in value:
            raise ValueError(f"missing value for {path}")
        value = value[part]
    return value


def _check(path, value, expected):
    if isinstance(expected, dict):
        if not isinstance(value, dict) or value.keys() != expected.keys():
            raise ValueError(f"wrong result fields for {path}")
        for field, kind in expected.items():
            _check(f"{path}.{field}", value[field], kind)
        return
    if expected == "number":
        valid = type(value) is int or (type(value) is float and isfinite(value))
    elif expected == "usage":
        valid = isinstance(value, dict) and all(type(value.get(k)) is int for k in _USAGE)
    elif expected == "string":
        valid = isinstance(value, str)
    elif expected == "object":
        valid = isinstance(value, dict)
    else:
        raise ValueError(f"unknown output type {expected}")
    if not valid:
        raise ValueError(f"expected {expected} at {path}")


def _choose(mode, bindings):
    if isinstance(mode, str):
        return mode
    value = _get(bindings, mode["ref"])
    _check(mode["ref"], value, "number")
    matched = _COMPARE[mode["op"]](value, mode["value"])
    return mode["then" if matched else "else"]


class Functions:
    """Use a trusted compiler document and the exact pins returned by install.

    Call state belongs to one invocation. An optional cancellation callback
    is sampled between events and attempts. A pending read uses the SDK timeout.
    """

    def __init__(self, client, document, pins, *, cancelled=None):
        self.client = client
        self.cancelled = cancelled
        self._functions = {fn["name"]: fn for fn in document["functions"]}
        self._pins = {}
        for fn in self._functions.values():
            for step in fn["steps"]:
                for mode in step["programs"]:
                    pin = pins.get(mode)
                    if (not isinstance(pin, str) or not pin.startswith(mode + "@")
                            or not pin[len(mode) + 1:].isdecimal()):
                        raise ValueError(f"missing exact revision for {mode}")
                    self._pins[mode] = pin

    def _check_cancel(self):
        if self.cancelled is not None and self.cancelled():
            raise CancelledError()

    def call(self, name, /, **inputs):
        """Run each generation to completion and return the checked object."""
        if name not in self._functions:
            raise ValueError(f"unknown inference function {name}")
        fn = self._functions[name]
        _check(name, inputs, fn["inputs"])
        bindings = dict(inputs)
        for step in fn["steps"]:
            mode = _choose(step["mode"], bindings)
            messages = [
                {"role": msg["role"], "content": msg["literal"] if "literal" in msg
                 else _get(bindings, msg["ref"])}
                for msg in step["messages"]
            ]
            bindings[step["name"]] = self._generate(step, mode, fn["model"], messages)
        self._check_cancel()
        result = {key: _get(bindings, path) for key, path in fn["return"].items()}
        _check(name, result, fn["returns"])
        return result

    def _generate(self, step, mode, model, messages):
        params = dict(mode=self._pins[mode], model=model, messages=messages,
                      parameters=step["parameters"])
        # The SDK owns HTTP, stream identity, ordering and terminal errors.
        # Receiving even inference.start rules out a retry.
        for attempt in range(step["retry"] + 1):
            self._check_cancel()
            started = False
            parts = []
            results = {}
            usage = None
            try:
                with closing(self.client.infer(**params)) as stream:
                    for event in stream:
                        started = True
                        self._check_cancel()
                        if event["type"] == "text.delta":
                            parts.append(event["text"])
                        elif event["type"] == "program.result":
                            program = event["program"]
                            if program in results:
                                raise ValueError(f"duplicate program result {program}")
                            results[program] = event["value"]
                        elif event["type"] == "inference.complete":
                            usage = event["usage"]
            except TransportError:
                if started or attempt == step["retry"]:
                    raise
                continue
            _check(step["name"] + ".usage", usage, "usage")
            generation = {"text": "".join(parts), "usage": usage, "programs": {}}
            for logical, actual in step["programs"][mode].items():
                if actual not in results:
                    raise ValueError(f"missing program result {actual}")
                generation["programs"][logical] = {"result": results[actual]}
            return generation
