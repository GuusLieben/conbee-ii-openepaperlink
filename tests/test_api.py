"""HTTP/WebSocket contract and existing-database regression tests."""
import io
import sqlite3
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from paperlink.api.application import create_app
from paperlink.config import Config
from paperlink.oepl.constants import PacketType
from paperlink.oepl.mac import Packet
from paperlink.oepl.packets import CheckIn

MAC = "0000033506733E1B"


def png():
    with io.BytesIO() as data:
        Image.new("RGB", (296, 152), "red").save(data, format="PNG")
        return data.getvalue()


class ApiTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        config = Config(database=Path(folder.name) / "oepl.db")
        self.application = create_app(config, start_radio=False)
        self.client = TestClient(self.application)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.services = self.application.state.services
        self.services.repository.record_check_in(
            Packet(MAC, PacketType.AVAIL_DATA_REQ, b"", -37, 255),
            1700000000, CheckIn(23, 2600, 4, 0x28)
        )

    def test_native_and_legacy_inventory(self):
        status = self.client.get("/api/status").json()
        self.assertEqual(status["profile"], "conbee-ii")
        tag = self.client.get("/api/tags").json()[0]
        self.assertEqual(tag["hw"], 4)
        legacy = self.client.get("/get_db", params={"mac": MAC}).json()["tags"][0]
        self.assertEqual(legacy["batteryMv"], 2600)
        self.assertEqual(legacy["hwType"], 4)
        self.assertEqual(self.client.get("/get_wifi_config").json()["mac"], "02:00:00:00:00:01")
        self.assertEqual(self.client.get("/get_ap_config").json()["env"], "conbee")
        self.assertEqual(self.client.get("/tagtypes/03.json").json()["width"], 212)
        self.assertEqual(self.client.get("/tagtypes/ff.json").status_code, 404)
        self.assertEqual(self.client.get("/sysinfo").json()["env"], "conbee")

    def test_native_upload_settings_and_previews(self):
        url = f"/api/tags/{MAC}"
        result = self.client.post(url + "/image", files={"file": ("sample.png", png())})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["bytes"], 5624)
        self.assertEqual(self.client.get(url + "/preview/pending").status_code, 200)
        result = self.client.post(url + "/settings", data={"alias": "Living room", "interval": 5})
        self.assertEqual(result.json(), {"alias": "Living room", "interval": 5})
        self.assertEqual(self.services.tags.interval(MAC), 5)
        self.assertEqual(self.client.get(url + "/preview/other").status_code, 404)
        job = self.services.jobs.get(MAC)
        self.services.jobs.complete(MAC, job.version)
        self.assertEqual(self.client.get(f"/current/{MAC}.raw").content, job.data)
        self.assertEqual(self.client.get(url + "/preview/current").status_code, 200)

    def test_legacy_upload_and_invalid_requests(self):
        response = self.client.post(
            "/imgupload", data={"mac": MAC}, files={"image": ("sample.png", png())}
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.text, "OK")
        self.assertEqual(len(self.services.jobs.get(MAC).data), 11248)
        self.assertEqual(self.client.post("/imgupload", data={"mac": MAC}).status_code, 400)
        url = f"/api/tags/{MAC}/image"
        self.assertEqual(
            self.client.post(url, files={"file": ("bad.png", b"no")}).status_code, 400
        )
        self.assertEqual(
            self.client.post("/api/tags/missing/image",
                             files={"file": ("sample.png", png())}).status_code, 404
        )

    def test_web_and_websocket(self):
        self.assertIn("PaperLink RCP", self.client.get("/").text)
        for asset in ("style.css", "dashboard.js", "api.js", "tag-card.js"):
            self.assertEqual(self.client.get("/static/" + asset).status_code, 200)
        with self.client.websocket_connect("/ws") as stream:
            self.assertEqual(stream.receive_json()["tags"][0]["mac"], MAC)
            self.assertEqual(stream.receive_json()["sys"]["channel"], 25)


class UpgradeTests(unittest.TestCase):
    def test_existing_database_is_loaded(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "old.db"
            with sqlite3.connect(path) as connection:
                connection.executescript("""
                    CREATE TABLE tags(mac TEXT PRIMARY KEY, hw INTEGER, battery INTEGER,
                        temperature INTEGER, firmware INTEGER, rssi INTEGER,lqi INTEGER,last_seen REAL);
                    CREATE TABLE jobs(mac TEXT PRIMARY KEY,data BLOB,kind INTEGER,state TEXT);
                    CREATE TABLE settings(mac TEXT PRIMARY KEY,alias TEXT DEFAULT '',interval INTEGER DEFAULT 1);
                    CREATE TABLE previews(mac TEXT PRIMARY KEY,current BLOB,pending BLOB);
                """)
                connection.execute("INSERT INTO tags VALUES(?,?,?,?,?,?,?,?)",
                                   (MAC, 4, 2600, 23, 40, -37, 255, 1700000000))
                connection.execute("INSERT INTO jobs VALUES(?,?,?,'pending')", (MAC, b"old image", 32))
                connection.execute("INSERT INTO settings VALUES(?,?,?)", (MAC, "Kitchen", 15))
                connection.execute("INSERT INTO previews VALUES(?,?,?)", (MAC, b"old", b"pending"))
            with TestClient(create_app(Config(database=path), start_radio=False)) as client:
                self.assertEqual(client.get("/api/tags").json()[0]["alias"], "Kitchen")
                self.assertEqual(client.app.state.services.tags.interval(MAC), 15)
                self.assertEqual(client.app.state.services.jobs.get(MAC).data, b"old image")
                self.assertEqual(client.get(f"/api/tags/{MAC}/preview/pending").content, b"pending")
