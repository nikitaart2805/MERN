import pytest


@pytest.fixture(autouse=True)
def _tmpdir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from ai_influencer import config as cfg
    monkeypatch.setattr(cfg.settings, "approval_queue_dir", str(tmp_path / "q"))
    yield


def _make_img(p):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"\xff\xd8\xff\xd9")  # tiny fake JPEG


def test_enqueue_approve_pop(tmp_path):
    from ai_influencer import queue_store
    img = tmp_path / "out" / "a.jpg"
    _make_img(img)
    item = queue_store.enqueue(img, "cap", "alt", {"location": "x"}, [])
    pending = queue_store.list_pending()
    assert len(pending) == 1 and pending[0].id == item.id

    queue_store.approve(item.id)
    assert queue_store.list_pending() == []
    popped = queue_store.pop_approved()
    assert popped is not None and popped.id == item.id
    assert queue_store.pop_approved() is None


def test_reject_deletes_image(tmp_path):
    from ai_influencer import queue_store
    img = tmp_path / "out" / "b.jpg"
    _make_img(img)
    item = queue_store.enqueue(img, "cap", "alt", {}, [])
    queue_store.reject(item.id)
    assert not img.exists()
    assert queue_store.list_pending() == []
