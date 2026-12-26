#!/usr/bin/env python3
"""End-to-end API tests for Studio3D using the fake modelling agent.

Run:  studio3d/.venv/bin/python -m unittest discover -s studio3d/tests -v
Requires: ffmpeg/ffprobe on PATH, Blender on PATH (for the project GLB assembly test).
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FAKE_AGENT = os.path.join(HERE, "fake_opencode.py")
FIXTURES = os.path.join(HERE, "fixtures")


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class Server:
    def __init__(self, extra_env: dict | None = None):
        self.tmp = tempfile.mkdtemp(prefix="studio3d-test-")
        self.port = free_port()
        self.base = f"http://127.0.0.1:{self.port}"
        env = os.environ.copy()
        env.update({
            "STUDIO3D_HOST": "127.0.0.1", "STUDIO3D_PORT": str(self.port),
            "STUDIO3D_DATA": os.path.join(self.tmp, "data"),
            "STUDIO3D_OPENCODE": FAKE_AGENT, "FAKE_AGENT_DELAY": "0.05",
            "STUDIO3D_WORKERS": "1", "NO_COLOR": "1",
        })
        env.update(extra_env or {})
        self.log_path = os.path.join(self.tmp, "server.log")
        self.log = open(self.log_path, "w", encoding="utf-8")
        self.proc = subprocess.Popen(
            [sys.executable, os.path.join(ROOT, "app.py")], cwd=ROOT, env=env,
            stdout=self.log, stderr=subprocess.STDOUT,
        )
        self.wait_health()

    def wait_health(self, timeout: float = 15) -> None:
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.proc.poll() is not None:
                raise RuntimeError("server exited early:\n" + open(self.log_path).read()[-2000:])
            try:
                if self.get("/api/health")[1].get("ok"):
                    return
            except Exception:
                pass
            time.sleep(0.15)
        raise RuntimeError("server did not become healthy:\n" + open(self.log_path).read()[-2000:])

    def request(self, method: str, path: str, data: bytes | None = None, headers: dict | None = None,
                timeout: float = 30) -> tuple[int, bytes, dict]:
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)

    def get(self, path: str) -> tuple[int, dict]:
        code, body, _ = self.request("GET", path)
        return code, json.loads(body.decode("utf-8"))

    def post_json(self, path: str, obj: dict) -> tuple[int, dict]:
        code, body, _ = self.request("POST", path, json.dumps(obj).encode("utf-8"), {"Content-Type": "application/json"})
        return code, json.loads(body.decode("utf-8"))

    def patch_json(self, path: str, obj: dict) -> tuple[int, dict]:
        code, body, _ = self.request("PATCH", path, json.dumps(obj).encode("utf-8"), {"Content-Type": "application/json"})
        return code, json.loads(body.decode("utf-8"))

    def upload_job(self, project_id: str | None, label: str, area_type: str, clip: bytes) -> tuple[int, dict]:
        params = {"label": label, "area_type": area_type, "known": "层高 2.55 m；地砖 60×60 cm", "video_name": "clip.mp4"}
        if project_id:
            params["project_id"] = project_id
        path = "/api/jobs?" + urllib.parse.urlencode(params)
        code, body, _ = self.request("POST", path, clip, {"Content-Type": "video/mp4"})
        return code, json.loads(body.decode("utf-8"))

    def wait_job(self, job_id: str, statuses=("done", "error", "cancelled"), timeout: float = 30) -> dict:
        t0 = time.time()
        while time.time() - t0 < timeout:
            _, job = self.get(f"/api/jobs/{job_id}")
            if job["status"] in statuses:
                return job
            time.sleep(0.15)
        raise AssertionError(f"job {job_id} did not reach {statuses}: {job}")

    def stop(self) -> None:
        try:
            self.proc.terminate()
            self.proc.wait(timeout=5)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass
        try:
            self.log.close()
        except Exception:
            pass
        shutil.rmtree(self.tmp, ignore_errors=True)


def make_clip(path: str, seconds: float = 1.2) -> None:
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc=size=320x240:rate=10:duration={seconds}",
         "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast", path],
        check=True, capture_output=True,
    )


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg/ffprobe required")
class StudioAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = Server()
        cls.tmp = tempfile.mkdtemp(prefix="studio3d-clip-")
        cls.clip_path = os.path.join(cls.tmp, "clip.mp4")
        make_clip(cls.clip_path)
        with open(cls.clip_path, "rb") as f:
            cls.clip = f.read()
        cls.blender = shutil.which("blender")

    @classmethod
    def tearDownClass(cls):
        cls.srv.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_01_health_meta_static(self):
        code, h = self.srv.get("/api/health")
        self.assertEqual(code, 200)
        self.assertTrue(h["ok"])
        self.assertEqual(h["model"], "opencode-go/deepseek-v4.1-flash")
        code, meta = self.srv.get("/api/meta")
        self.assertEqual(code, 200)
        ids = [a["id"] for a in meta["areas"]]
        self.assertEqual(ids, ["living_1f", "living_2f", "stair", "other"])
        self.assertEqual(meta["default_floor_height"], 2.55)
        code, body, headers = self.srv.request("GET", "/static/app.js")
        self.assertEqual(code, 200)
        self.assertIn("text/javascript", headers.get("Content-Type", ""))
        code, body, headers = self.srv.request("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn("陪你看宅", body.decode("utf-8"))
        self.assertIn("importmap", body.decode("utf-8"))

    def test_02_validation(self):
        self.assertEqual(self.srv.post_json("/api/projects", {"name": "  "})[0], 400)
        self.assertEqual(self.srv.post_json("/api/projects", {"name": "x", "floor_height": 99})[0], 400)
        self.assertEqual(self.srv.get("/api/projects/nope")[0], 404)
        self.assertEqual(self.srv.get("/api/jobs/nope")[0], 404)
        # non-video upload is rejected and leaves no job behind
        code, body, _ = self.srv.request("POST", "/api/jobs?label=bad&area_type=other", b"this is not a video", {"Content-Type": "video/mp4"})
        self.assertEqual(code, 400)
        self.assertIn("视频", json.loads(body)["error"])
        self.assertEqual(self.srv.get("/api/jobs")[1]["jobs"], [])
        # bad area type
        code, body, _ = self.srv.request("POST", "/api/jobs?label=x&area_type=kitchen", self.clip, {"Content-Type": "video/mp4"})
        self.assertEqual(code, 400)
        # missing/unknown project
        code, job = self.srv.upload_job("p-does-not-exist", "x", "other", self.clip)
        self.assertEqual(code, 404)

    def _wait_part_done(self, project_id: str, job_id: str) -> dict:
        job = self.srv.wait_job(job_id)
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(job["progress"], 100)
        self.assertTrue(job["result"]["title"])
        self.assertTrue(job["files"]["glb"].endswith("/output/scene.glb"))
        self.assertIn("glb", job["deliverables"])
        return job

    def test_03_full_project_flow(self):
        srv = self.srv
        code, project = srv.post_json("/api/projects", {"name": "测试客厅", "floor_height": 2.55, "brief": "一楼客厅、二楼客厅和旋转楼梯；部分挑空。"})
        self.assertEqual(code, 201)
        pid = project["id"]

        code, j1 = srv.upload_job(pid, "一楼客厅", "living_1f", self.clip)
        self.assertEqual(code, 201)
        j1 = self._wait_part_done(pid, j1["id"])
        self.assertEqual(j1["area_label"], "一楼客厅")
        code, body, headers = srv.request("GET", j1["files"]["glb"])
        self.assertEqual(code, 200)
        self.assertTrue(body.startswith(b"glTF"))
        self.assertIn("model/gltf-binary", headers.get("Content-Type", ""))
        code, body, headers = srv.request("GET", j1["files"]["glb"] + "?download=1")
        self.assertIn("attachment", headers.get("Content-Disposition", ""))
        code, log_text, _ = srv.request("GET", f"/api/jobs/{j1['id']}/log")
        self.assertEqual(code, 200)
        self.assertIn("[studio]", log_text.decode("utf-8"))
        code, body, _ = srv.request("GET", j1["files"]["evidence"])
        self.assertIn(b"Evidence", body)

        # media traversal is blocked
        code, _, _ = srv.request("GET", f"/media/{j1['id']}/job.json")
        self.assertEqual(code, 403)
        code, _, _ = srv.request("GET", f"/media/{j1['id']}/output/../../job.json")
        self.assertIn(code, (403, 404))

        code, j2 = srv.upload_job(pid, "二楼客厅", "living_2f", self.clip)
        j2 = self._wait_part_done(pid, j2["id"])
        code, p = srv.get(f"/api/projects/{pid}")
        self.assertEqual(code, 200)
        self.assertEqual(p["counts"], {"parts": 2, "done": 2, "active": 0, "error": 0})
        by_label = {x["label"]: x for x in p["parts"]}
        self.assertEqual(by_label["一楼客厅"]["transform"]["z"], 0.0)
        self.assertEqual(by_label["二楼客厅"]["transform"]["z"], 2.55)
        self.assertEqual(p["assembly"]["status"], "idle")

        # validation of transforms
        code, err = srv.patch_json(f"/api/projects/{pid}", {"transforms": {j2["id"]: {"x": "nope"}}})
        self.assertEqual(code, 400)
        code, err = srv.patch_json(f"/api/projects/{pid}", {"floor_height": -1})
        self.assertEqual(code, 400)
        code, p = srv.patch_json(f"/api/projects/{pid}", {"transforms": {j2["id"]: {"x": 3.4, "y": 0.5, "z": 2.55, "yaw": 90, "visible": True}}})
        self.assertEqual(code, 200)
        self.assertEqual({x["id"]: x for x in p["parts"]}[j2["id"]]["transform"]["x"], 3.4)

        # publish while running -> conflict, unknown -> 404
        self.assertEqual(srv.request("POST", "/api/projects/nope/assemble", b"{}", {"Content-Type": "application/json"})[0], 404)
        # project with no done parts -> 400
        code, empty = srv.post_json("/api/projects", {"name": "空项目"})
        self.assertEqual(srv.request("POST", f"/api/projects/{empty['id']}/assemble", b"{}", {"Content-Type": "application/json"})[0], 400)

        if self.blender:
            code, body, _ = srv.request("POST", f"/api/projects/{pid}/assemble", b"{}", {"Content-Type": "application/json"})
            self.assertEqual(code, 202)
            self.assertEqual(json.loads(body)["assembly"]["status"], "running")
            t0 = time.time()
            asm = {}
            while time.time() - t0 < 30:
                _, p = srv.get(f"/api/projects/{pid}")
                asm = p["assembly"]
                if asm["status"] in ("done", "error", "stale"):
                    break
                time.sleep(0.25)
            self.assertEqual(asm["status"], "done", asm)
            self.assertEqual(len(asm["parts"]), 2)
            code, body, headers = srv.request("GET", f"/api/projects/{pid}/model.glb")
            self.assertEqual(code, 200)
            self.assertTrue(body.startswith(b"glTF"))
            self.assertGreater(len(body), 1000)
            self.assertIn("attachment", headers.get("Content-Disposition", ""))
            # changing a transform marks the merged file stale
            code, p = srv.patch_json(f"/api/projects/{pid}", {"transforms": {j2["id"]: {"x": 4.0}}})
            self.assertEqual(code, 200)
            self.assertEqual(p["assembly"]["status"], "stale")
            # unchanged transform does not mark stale again (already stale); rebuild then verify
            code, body, _ = srv.request("POST", f"/api/projects/{pid}/assemble", b"{}", {"Content-Type": "application/json"})
            self.assertEqual(code, 202)
            t0 = time.time()
            while time.time() - t0 < 30:
                _, p = srv.get(f"/api/projects/{pid}")
                if p["assembly"]["status"] == "done":
                    break
                time.sleep(0.25)
            self.assertEqual(p["assembly"]["status"], "done")
            code, p2 = srv.patch_json(f"/api/projects/{pid}", {"transforms": {j2["id"]: {"x": 4.0}}})
            self.assertEqual(p2["assembly"]["status"], "done")

        # retry supersedes the old part inside the project
        code, body, _ = srv.request("POST", f"/api/jobs/{j1['id']}/retry", b"", {"Content-Type": "application/json"})
        self.assertEqual(code, 201)
        new_job = json.loads(body)
        self.assertNotEqual(new_job["id"], j1["id"])
        self.assertTrue(self.srv.wait_job(new_job["id"])["status"] == "done")
        code, p = srv.get(f"/api/projects/{pid}")
        self.assertEqual([x["id"] for x in p["parts"]], [new_job["id"], j2["id"]])
        self.assertEqual(p["counts"]["parts"], 2)
        code, old = srv.get(f"/api/jobs/{j1['id']}")
        self.assertEqual(old["superseded_by"], new_job["id"])
        # a superseded job cannot be retried again; unknown -> 404
        self.assertEqual(srv.request("POST", f"/api/jobs/{j1['id']}/retry", b"", {})[0], 409)
        self.assertEqual(srv.request("POST", "/api/jobs/nope/retry", b"", {})[0], 404)

    def test_04_cancel_running_job(self):
        srv = Server({"FAKE_AGENT_MODE": "slow", "FAKE_AGENT_DELAY": "30"})
        try:
            clip_path = os.path.join(self.tmp, "clip.mp4")
            with open(clip_path, "rb") as f:
                clip = f.read()
            code, job = srv.upload_job(None, "慢任务", "stair", clip)
            self.assertEqual(code, 201)
            job = srv.wait_job(job["id"], statuses=("running",), timeout=10)
            self.assertEqual(job["status"], "running")
            self.assertTrue(job["is_active"])
            t0 = time.time()
            code, body, _ = srv.request("POST", f"/api/jobs/{job['id']}/cancel", b"", {})
            self.assertEqual(code, 200)
            done = srv.wait_job(job["id"], statuses=("cancelled", "error", "done"), timeout=15)
            self.assertEqual(done["status"], "cancelled")
            self.assertLess(time.time() - t0, 12)
            # cancelling again is a conflict; retry is allowed and queued (then cancel immediately)
            code, _, _ = srv.request("POST", f"/api/jobs/{job['id']}/cancel", b"", {})
            self.assertEqual(code, 409)
            code, body, _ = srv.request("POST", f"/api/jobs/{job['id']}/retry", b"", {})
            self.assertEqual(code, 201)
            new_id = json.loads(body)["id"]
            code, _, _ = srv.request("POST", f"/api/jobs/{new_id}/cancel", b"", {})
            self.assertEqual(code, 200)
            retried = srv.wait_job(new_id, statuses=("cancelled", "error", "done"), timeout=10)
            self.assertEqual(retried["status"], "cancelled")
        finally:
            srv.stop()

    def test_05_agent_failure_is_reported(self):
        srv = Server({"FAKE_AGENT_MODE": "empty"})
        try:
            with open(self.clip_path, "rb") as f:
                clip = f.read()
            code, job = srv.upload_job(None, "空手而归", "other", clip)
            done = srv.wait_job(job["id"], timeout=20)
            self.assertEqual(done["status"], "error")
            self.assertIn("scene.glb", done["error"])
            self.assertTrue(done["message"])
            self.assertEqual(srv.request("POST", "/api/jobs/nope/cancel", b"", {})[0], 404)
        finally:
            srv.stop()


if __name__ == "__main__":
    unittest.main(verbosity=2)
