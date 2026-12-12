"""Avatars préréglés : la liste suit les fichiers présents, sans nombre figé (issue #23)."""
from backend.services import avatar as avatar_service


def test_liste_suit_les_fichiers():
    nums = avatar_service.list_presets()
    assert nums == sorted(nums)
    assert {11, 12, 13} <= set(nums), "les avatars ajoutés après les 10 premiers doivent être proposés"
    assert all((avatar_service.PRESET_DIR / f"avatar-{n}.jpg").exists() for n in nums)


def test_api_avatars_preregles(client):
    presets = client.get("/api/auth/avatar-presets").json()["presets"]
    assert presets == avatar_service.list_presets()
    last = presets[-1]
    assert client.get(f"/api/auth/avatar-presets/{last}").status_code == 200
    assert client.get(f"/api/auth/avatar-presets/{last + 1}").status_code == 404
    assert client.post("/api/auth/avatar-preset", json={"preset": last}).status_code == 200
    assert client.post("/api/auth/avatar-preset", json={"preset": last + 1}).status_code == 400
