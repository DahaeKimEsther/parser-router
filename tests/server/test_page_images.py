"""쪽 그림(PNG) 시험. 서버가 업로드 PDF에서 샘플 쪽을 그려 작업 폴더에 둔다."""

import logging
import struct

from server_helpers import JEV_KEY, KEYS, start_job, upload, wait_status

from parser_router.server import page_images
from parser_router.server.config import IMAGE_MAX_EDGE_PX


def png_size(data: bytes) -> tuple[int, int]:
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    return struct.unpack(">II", data[16:24])


def image_of(client, job_id, index=0):
    page_id = client.get(f"/api/jobs/{job_id}/pages").json()["pages"][index]["page_id"]
    return client.get(f"/api/jobs/{job_id}/pages/{page_id}/image")


def test_작업이_끝나면_쪽_그림이_진짜_PNG로_온다(client):
    job_id = start_job(client, pages=[{"file": "report.pdf", "page": 1}, {"file": "report.pdf", "page": 2}])
    wait_status(client, job_id, "finished")
    for index in (0, 1):
        response = image_of(client, job_id, index)
        assert response.status_code == 200 and response.headers["content-type"] == "image/png"
        width, height = png_size(response.content)
        assert (width, height) != (1, 1) and max(width, height) == IMAGE_MAX_EDGE_PX


def test_그려지지_않는_쪽은_건너뛰고_작업은_끝나며_로그에는_쪽_번호만(client, caplog):
    caplog.set_level(logging.DEBUG)
    upload_id = upload(client, name="secret-name.pdf")
    stored = next((client.app.state.services.settings.data_dir / "uploads" / upload_id).glob("f0.pdf"))
    stored.write_bytes(b"%PDF-1.4 broken")  # 올린 뒤 손상됐다고 본다
    job_id = start_job(client, upload_id=upload_id, pages=[{"file": "secret-name.pdf", "page": n} for n in (1, 2, 3)])
    assert wait_status(client, job_id, "finished")["status"] == "finished"
    page_id = client.get(f"/api/jobs/{job_id}/pages").json()["pages"][0]["page_id"]
    assert client.get(f"/api/jobs/{job_id}/pages/{page_id}/image").status_code == 404
    skipped = [record.getMessage() for record in caplog.records if "건너뜀" in record.getMessage()]
    assert skipped and "쪽 1" in skipped[0]
    assert "secret-name" not in caplog.text and "f0.pdf" not in caplog.text


def test_이어하기에서는_이미_그린_쪽을_다시_그리지_않는다(client, engine, gate, monkeypatch):
    calls = []
    real = page_images._render_png
    monkeypatch.setattr(page_images, "_render_png", lambda document, number: calls.append(number) or real(document, number))
    engine.sleep = gate.sleep
    job_id = start_job(client)
    gate.entered.acquire(timeout=5)
    client.post(f"/api/jobs/{job_id}/stop")
    gate.open()
    wait_status(client, job_id, "stopped")
    assert sorted(calls) == [1, 2, 3]
    body = {"keys": dict(KEYS), "jev_key": JEV_KEY, "accepted_estimate_usd": 1.0}
    assert client.post(f"/api/jobs/{job_id}/resume", json=body).status_code == 202
    wait_status(client, job_id, "finished")
    assert sorted(calls) == [1, 2, 3]  # 늘지 않았다
