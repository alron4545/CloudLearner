"""Sandbox tests: uploads go to (fake) blob storage, get cleaned, and stay private to their owner."""

import io
import re

import pytest
from PIL import Image

from conftest import get_csrf
from vault.images import ImageRejected, clean_image
from vault.sandbox_store import user_key


def make_photo(size=(2400, 1600), with_gps=True, fmt="JPEG", color=(70, 120, 200)) -> bytes:
    img = Image.new("RGB", size, color)
    exif = img.getexif()
    exif[0x010F] = "Apple"  # Make
    exif[0x0110] = "iPhone 15"  # Model
    if with_gps:
        exif[0x8825] = {1: "N", 2: (37.0, 46.0, 30.0), 3: "W", 4: (122.0, 25.0, 10.0)}
    buf = io.BytesIO()
    img.save(buf, format=fmt, exif=exif)
    return buf.getvalue()


def sign_in(client, username="cloudninja", pin="4321"):
    token = get_csrf(client, "/sandbox/")
    return client.post("/sandbox/enter", data={"username": username, "pin": pin, "csrf_token": token})


def upload(client, data: bytes, filename="cat.jpg"):
    token = get_csrf(client, "/sandbox/")
    return client.post(
        "/sandbox/upload",
        data={"photo": (io.BytesIO(data), filename), "csrf_token": token},
        content_type="multipart/form-data",
    )


# ------------------------------------------------------------ image cleaning


def test_gps_and_camera_metadata_are_stripped():
    cleaned = clean_image(make_photo())
    assert cleaned.had_location is True
    assert "GPSInfo" in cleaned.removed_metadata and "Make" in cleaned.removed_metadata
    assert len(Image.open(io.BytesIO(cleaned.data)).getexif()) == 0


def test_large_photos_are_resized():
    cleaned = clean_image(make_photo(size=(4000, 3000)))
    assert max(cleaned.width, cleaned.height) == 1600


def test_png_with_transparency_becomes_jpeg():
    img = Image.new("RGBA", (50, 50), (255, 0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    cleaned = clean_image(buf.getvalue())
    assert cleaned.content_type == "image/jpeg" and cleaned.original_format == "PNG"


@pytest.mark.parametrize(
    "data",
    [b"", b"MZ\x90\x00 this is really a program", b"<svg xmlns='http://www.w3.org/2000/svg'/>"],
    ids=["empty", "renamed-exe", "svg"],
)
def test_non_images_are_rejected(data):
    with pytest.raises(ImageRejected):
        clean_image(data)


def test_the_hash_is_a_real_sha256_of_the_stored_bytes():
    import hashlib

    cleaned = clean_image(make_photo())
    assert cleaned.sha256 == hashlib.sha256(cleaned.data).hexdigest()


# ------------------------------------------------------------ sign in


def test_new_username_creates_an_account(client, sb):
    assert sign_in(client).status_code == 302
    assert sb.meta.get_user(user_key("cloudninja")) is not None


def test_pin_is_stored_hashed_not_in_plain_text(client, sb):
    sign_in(client, pin="4321")
    assert "4321" not in sb.meta.get_user(user_key("cloudninja"))["pin_hash"]


def test_wrong_pin_is_refused(app, sb):
    sign_in(app.test_client(), pin="4321")
    resp = sign_in(app.test_client(), pin="0000")
    assert resp.status_code == 401


def test_pin_guessing_gets_locked_out(app):
    sign_in(app.test_client(), pin="4321")
    attacker = app.test_client()
    for _ in range(5):
        sign_in(attacker, pin="0000")
    # Even the right PIN is refused while locked.
    assert sign_in(attacker, pin="4321").status_code == 429


@pytest.mark.parametrize(
    "username,pin", [("ab", "1234"), ("ok_name", "12a4"), ("<script>", "1234"), ("ok_name", "12345")]
)
def test_bad_usernames_and_pins_are_rejected(client, username, pin):
    assert sign_in(client, username, pin).status_code == 400


# ------------------------------------------------------------ upload & retrieve


def test_upload_stores_a_blob_and_a_row(client, sb):
    sign_in(client)
    resp = upload(client, make_photo())
    assert resp.status_code == 302 and "/sandbox/uploads/" in resp.headers["Location"]
    uploads = sb.meta.list_uploads(user_key("cloudninja"))
    assert len(uploads) == 1
    blob = sb.blobs.get(uploads[0].blob_name)
    assert blob is not None and blob.data[:2] == b"\xff\xd8"  # JPEG magic bytes


def test_blob_names_never_contain_the_username(client, sb):
    sign_in(client, username="RealNameAlex")
    upload(client, make_photo())
    blob_name = sb.meta.list_uploads(user_key("RealNameAlex"))[0].blob_name
    assert "realnamealex" not in blob_name.lower()


def test_trace_page_shows_storage_and_retrieval_steps(client):
    sign_in(client)
    location = upload(client, make_photo()).headers["Location"]
    html = client.get(location).get_data(as_text=True)
    for text in ["Hidden metadata removed", "GPS location found", "Saved to Blob Storage", "Downloaded the blob"]:
        assert text in html
    assert "Yes, and it&#39;s gone now" in html


def test_owner_can_download_their_photo(client):
    sign_in(client)
    upload_id = re.search(r"/uploads/(\w+)", upload(client, make_photo()).headers["Location"]).group(1)
    resp = client.get(f"/sandbox/image/{upload_id}")
    assert resp.status_code == 200
    assert resp.mimetype == "image/jpeg"
    assert "private" in resp.headers["Cache-Control"]


def test_other_users_cannot_see_your_photo(app):
    owner = app.test_client()
    sign_in(owner, username="owner1")
    upload_id = re.search(r"/uploads/(\w+)", upload(owner, make_photo()).headers["Location"]).group(1)

    stranger = app.test_client()
    assert stranger.get(f"/sandbox/image/{upload_id}").status_code == 403  # not signed in
    sign_in(stranger, username="stranger1")
    assert stranger.get(f"/sandbox/image/{upload_id}").status_code == 404  # signed in, not theirs
    assert stranger.get(f"/sandbox/uploads/{upload_id}").status_code == 404


def test_returning_user_sees_their_photos_again(app):
    first = app.test_client()
    sign_in(first, username="returner", pin="2468")
    upload(first, make_photo())

    later = app.test_client()  # new browser, same username + PIN
    sign_in(later, username="returner", pin="2468")
    assert "Your photos" in later.get("/sandbox/").get_data(as_text=True)


def test_duplicate_upload_is_detected(client):
    sign_in(client)
    photo = make_photo()
    upload(client, photo)
    html = client.get(upload(client, photo).headers["Location"]).get_data(as_text=True)
    assert "uploaded this exact photo before" in html


def test_delete_removes_blob_and_row(client, sb):
    sign_in(client)
    upload_id = re.search(r"/uploads/(\w+)", upload(client, make_photo()).headers["Location"]).group(1)
    blob_name = sb.meta.list_uploads(user_key("cloudninja"))[0].blob_name
    token = get_csrf(client, "/sandbox/")
    client.post(f"/sandbox/uploads/{upload_id}/delete", data={"csrf_token": token})
    assert sb.meta.list_uploads(user_key("cloudninja")) == []
    assert sb.blobs.get(blob_name) is None


def test_fake_image_upload_shows_friendly_error(client, sb):
    sign_in(client)
    resp = upload(client, b"definitely not a photo", filename="homework.jpg")
    assert resp.status_code == 400
    assert "real image" in resp.get_data(as_text=True)
    assert sb.meta.list_uploads(user_key("cloudninja")) == []


def test_sandbox_is_disabled_in_production_without_blob_storage(monkeypatch):
    from vault.sandbox_store import create_sandbox

    sandbox_ = create_sandbox(app_env="production", blob_endpoint=None, table_endpoint=None, container="sandbox")
    assert sandbox_.enabled is False


def test_blob_storage_failure_shows_friendly_error_and_saves_nothing(client, sb, monkeypatch):
    class Refused(Exception):
        error_code = "AuthorizationPermissionMismatch"

    def refuse(*a, **k):
        raise Refused("403")

    monkeypatch.setattr(sb.blobs, "put", refuse)
    sign_in(client)
    resp = upload(client, make_photo())
    assert resp.status_code == 502
    assert "AuthorizationPermissionMismatch" in resp.get_data(as_text=True)
    assert sb.meta.list_uploads(user_key("cloudninja")) == []


def test_readyz_fails_when_blob_storage_is_unreachable(client, sb, monkeypatch):
    monkeypatch.setattr(sb.blobs, "ping", lambda: False)
    resp = client.get("/readyz")
    assert resp.status_code == 503
    assert resp.get_json()["blob_storage"] is False


def test_azure_blob_store_uses_the_sdk_correctly():
    """Fakes the Azure SDK's shapes: BlobClient.upload_blob returns a dict with the ETag."""
    from types import SimpleNamespace

    from vault.sandbox_store import AzureBlobStore

    stored = {}

    class FakeBlobClient:
        def __init__(self, name):
            self.name = name

        def upload_blob(self, data, overwrite, content_settings, metadata):
            assert overwrite is False
            stored[self.name] = (data, content_settings.content_type, metadata)
            return {"etag": '"0x8DE"', "last_modified": None}

    class FakeDownloader:
        def __init__(self, name):
            self.data, ctype, _ = stored[name]
            self.properties = SimpleNamespace(etag='"0x8DE"', content_settings=SimpleNamespace(content_type=ctype))

        def readall(self):
            return self.data

    class FakeContainerClient:
        def get_blob_client(self, name):
            return FakeBlobClient(name)

        def download_blob(self, name):
            return FakeDownloader(name)

        def list_blobs(self, results_per_page=None):
            return iter([])

    store = AzureBlobStore("https://acct.blob.core.windows.net/", "sandbox", container_client=FakeContainerClient())
    result = store.put("k/1.jpg", b"jpeg-bytes", "image/jpeg", {"sha256": "abc"})
    assert result.etag == '"0x8DE"'
    assert result.url == "https://acct.blob.core.windows.net/sandbox/k/1.jpg"
    assert store.get("k/1.jpg").data == b"jpeg-bytes"
    assert store.ping() is True
