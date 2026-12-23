"""Translate internal tag records into the upstream-compatible JSON layout."""


def legacy_tag(tag: dict) -> dict:
    return {
        "mac": tag["mac"],
        "alias": tag["alias"],
        "hwType": tag["hw"] or 0,
        "temperature": tag["temperature"],
        "batteryMv": tag["battery"],
        "RSSI": tag["rssi"],
        "LQI": tag["lqi"],
        "lastseen": int(tag["last_seen"]),
        "nextupdate": int(tag["last_seen"]) + 60 * tag["interval"],
        "pending": int(tag["image_state"] == "pending"),
        "version": tag["firmware"] or 0,
        "contentMode": 0,
        "isexternal": False,
    }
