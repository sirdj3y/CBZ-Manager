"""Cookie de session propre à chaque instance (issue #25) : la prod et la préprod servies sur
la même adresse ne doivent plus s'écraser leurs sessions."""
from backend.services import auth as auth_service


def test_nom_different_par_instance():
    a = auth_service.session_cookie_name("cle-prod")
    b = auth_service.session_cookie_name("cle-preprod")
    assert a != b and a.startswith("cbz_session_") and b.startswith("cbz_session_")
    assert auth_service.session_cookie_name("cle-prod") == a  # stable


def _secret():
    import asyncio
    from backend.database import AsyncSessionLocal

    async def get():
        async with AsyncSessionLocal() as db:
            return await auth_service.get_secret_key(db)
    return asyncio.run(get())


def test_session_sous_le_nom_de_l_instance(client):
    name = auth_service.session_cookie_name(_secret())
    assert client.cookies.get(name), "la connexion pose le cookie propre à l'instance"
    assert client.cookies.get(auth_service.LEGACY_SESSION_COOKIE_NAME) is None


def test_reprise_d_une_session_sous_l_ancien_nom(client):
    name = auth_service.session_cookie_name(_secret())
    token = client.cookies.get(name)
    try:
        client.cookies.delete(name)
        client.cookies.set(auth_service.LEGACY_SESSION_COOKIE_NAME, token)
        r = client.get("/api/auth/me")
        assert r.json()["authenticated"] is True, "une session ouverte avant la mise à jour reste valide"
        # Reprise sous le nouveau nom, ancien cookie effacé.
        set_cookie = r.headers.get_list("set-cookie")
        assert any(c.startswith(name + "=") for c in set_cookie)
        assert any(c.startswith(auth_service.LEGACY_SESSION_COOKIE_NAME + "=") and "Max-Age=0" in c for c in set_cookie)
        assert client.get("/api/series").status_code == 200
    finally:
        client.cookies.clear()
        client.cookies.set(name, token)


def test_cookie_d_une_autre_instance_ignore(client):
    name = auth_service.session_cookie_name(_secret())
    token = client.cookies.get(name)
    foreign = auth_service.create_session_token(1, 0, "cle-d-une-autre-instance")
    try:
        client.cookies.clear()
        client.cookies.set(auth_service.LEGACY_SESSION_COOKIE_NAME, foreign)
        assert client.get("/api/auth/me").json()["authenticated"] is False
        assert client.get("/api/series").status_code == 401
    finally:
        client.cookies.clear()
        client.cookies.set(name, token)


def test_connexion_ne_touche_pas_l_ancien_cookie(client):
    """À la connexion, l'ancien cookie commun peut appartenir à l'autre instance (pas encore
    mise à jour) : l'effacer la déconnecterait."""
    from tests.conftest import ADMIN_PASSWORD

    name = auth_service.session_cookie_name(_secret())
    token = client.cookies.get(name)
    try:
        client.cookies.set(auth_service.LEGACY_SESSION_COOKIE_NAME, "jeton-de-l-autre-instance")
        r = client.post("/api/auth/login", json={"username": "admin", "password": ADMIN_PASSWORD})
        assert r.status_code == 200
        set_cookie = r.headers.get_list("set-cookie")
        assert any(c.startswith(name + "=") for c in set_cookie)
        assert not any(c.startswith(auth_service.LEGACY_SESSION_COOKIE_NAME + "=") for c in set_cookie)
        token = r.cookies.get(name)
    finally:
        client.cookies.clear()
        client.cookies.set(name, token)
