from PIL import Image

from ai_influencer import phash


def _make(path, color, size=(64, 64)):
    Image.new("RGB", size, color).save(path, "JPEG")


def test_identical_images_have_distance_zero(tmp_path):
    a = tmp_path / "a.jpg"
    b = tmp_path / "b.jpg"
    _make(a, (200, 100, 50))
    _make(b, (200, 100, 50))
    assert phash.distance(a, b) == 0


def test_different_images_have_large_distance(tmp_path):
    a = tmp_path / "a.jpg"
    b = tmp_path / "b.jpg"
    # Distinct gradients give very different pHashes.
    img1 = Image.new("RGB", (128, 128))
    for x in range(128):
        for y in range(128):
            img1.putpixel((x, y), (x * 2, y * 2, (x + y) % 255))
    img1.save(a, "JPEG")
    img2 = Image.new("RGB", (128, 128))
    for x in range(128):
        for y in range(128):
            img2.putpixel((x, y), ((127 - x) * 2, (127 - y) * 2, (255 - x - y) % 255))
    img2.save(b, "JPEG")
    assert phash.distance(a, b) > 5


def test_check_passes_when_no_references(tmp_path):
    img = tmp_path / "i.jpg"
    _make(img, (10, 10, 10))
    v = phash.check(img, [])
    assert v.ok and v.closest_reference is None


def test_check_fails_against_identical_reference(tmp_path):
    img = tmp_path / "i.jpg"
    ref = tmp_path / "r.jpg"
    _make(img, (180, 90, 40))
    _make(ref, (180, 90, 40))
    v = phash.check(img, [ref])
    assert not v.ok
    assert v.min_distance < phash.MIN_DISTANCE
