"""Logout works from the header button (POST + CSRF) and a direct /logout visit (GET)."""
from tests.test_phase2 import csrf, setup, signed  # noqa: F401  (setup is a fixture)


def test_logout_button_post_clears_the_session(app, setup):
    client = app.test_client()
    signed(client, setup[0])
    token = csrf(client, '/catalogue')
    response = client.post('/logout', data={'csrf_token': token})
    assert response.status_code == 302 and response.location == '/login'
    assert client.get('/catalogue').status_code == 302


def test_direct_logout_visit_logs_out_instead_of_404(app, setup):
    client = app.test_client()
    for path in ('/logout', '/logout/'):
        signed(client, setup[0])
        response = client.get(path)
        assert response.status_code == 302 and response.location == '/login'
        assert client.get('/catalogue').status_code == 302


def test_logout_shows_a_confirmation_message(app, setup):
    client = app.test_client()
    signed(client, setup[0])
    response = client.get('/logout', follow_redirects=True)
    assert response.status_code == 200
    assert b'You have been logged out.' in response.data


def test_logout_post_still_requires_csrf(app, setup):
    client = app.test_client()
    signed(client, setup[0])
    assert client.post('/logout').status_code == 400
    assert client.get('/catalogue').status_code == 200
