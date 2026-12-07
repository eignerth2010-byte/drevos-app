"""Read-only temperature discovery: physical comparisons, never guessed PLC writes."""
import math
import re

FIRST, COUNT = 300, 20
CHANNELS = {"chamber", "core"}


def reference(value):
    if isinstance(value, bool):
        raise ValueError("Invalid display temperature")
    text = str(value).strip().replace(",", ".").replace("−", "-")
    if not re.fullmatch(r"-?\d{1,3}(?:\.\d)?", text):
        raise ValueError("Use the actual display value with at most one decimal")
    number = float(text)
    if not math.isfinite(number) or not -100 <= number <= 250:
        raise ValueError("Invalid display temperature")
    return round(number * 10)


def validate_mapping(mapping):
    if not isinstance(mapping, dict) or set(mapping) != CHANNELS:
        raise ValueError("Both temperature addresses are required")
    if any(type(n) is not int or not FIRST <= n < FIRST + COUNT for n in mapping.values()):
        raise ValueError("Temperature address outside D300–D319")
    if mapping["chamber"] == mapping["core"]:
        raise ValueError("Chamber and core need separate addresses")
    return mapping.copy()


def find_temperature(samples):
    """Return candidates; three physically varied comparisons are needed for adoption."""
    if not isinstance(samples, list) or not 1 <= len(samples) <= 8:
        raise ValueError("One to eight comparisons are required")
    candidates = set(range(FIRST, FIRST + COUNT))
    references = []
    for sample in samples:
        if not isinstance(sample, dict) or set(sample) != {"display", "words"}:
            raise ValueError("Invalid comparison")
        words = sample["words"]
        if not isinstance(words, list) or len(words) != COUNT:
            raise ValueError("Expected the complete D300–D319 snapshot")
        if any(type(n) is not int or not -32768 <= n <= 32767 for n in words):
            raise ValueError("Invalid signed register data")
        expected = reference(sample["display"])
        references.append(expected)
        candidates &= {FIRST + i for i, raw in enumerate(words) if raw == expected}
    varied = len(set(references)) >= 3 and max(references) - min(references) >= 5
    confirmed = len(samples) >= 3 and varied and len(candidates) == 1
    return {"candidates": sorted(candidates), "comparisons": len(samples),
            "varied": varied, "confirmed": confirmed,
            "register": next(iter(candidates)) if confirmed else None,
            "scale": 10}


def checked_mapping(samples_by_channel, current=None):
    """Apply only channels proved by this session; keep an unchanged known address."""
    mapping = validate_mapping(current or {"chamber": 311, "core": 312})
    if not isinstance(samples_by_channel, dict) or not samples_by_channel or not set(samples_by_channel) <= CHANNELS:
        raise ValueError("Choose chamber or core")
    for channel, samples in samples_by_channel.items():
        result = find_temperature(samples)
        if not result["confirmed"]:
            raise ValueError("No unique confirmed temperature address")
        mapping[channel] = result["register"]
    return validate_mapping(mapping)
