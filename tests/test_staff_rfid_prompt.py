"""Staff without a linked RFID card are asked to link one after logging in."""
from app.extensions import db
from app.models import AuditEvent, User
from tests.test_phase2 import csrf, setup  # noqa: F401  (setup is a fixture)


def _login_staff(client, staff):
    return client.post('/login', data={'csrf_token': csrf(client), 'email': staff.email,
                                       'password': 'test-password-123'})


def test_login_prompts_a_staff_member_without_a_card(app, setup):
    staff = setup[2]
    client = app.test_client()
    response = _login_staff(client, staff)
    assert response.status_code == 302
    page = client.get(response.location, follow_redirects=True).get_data(as_text=True)
    assert 'Link your staff RFID card' in page
    assert 'name="rfid_uid"' in page


def test_login_does_not_prompt_when_a_card_is_linked(app, setup):
    staff = setup[2]
    staff.rfid_uid = '11223344'
    db.session.commit()
    client = app.test_client()
    response = _login_staff(client, staff)
    page = client.get(response.location, follow_redirects=True).get_data(as_text=True)
    assert 'Link your staff RFID card' not in page


def test_student_login_never_shows_the_staff_prompt(app, setup):
    client = app.test_client()
    response = client.post('/login', data={'csrf_token': csrf(client), 'email': setup[0].email,
                                           'password': 'test-password-123'})
    assert response.status_code == 302
    assert 'Link your staff RFID card' not in client.get(response.location, follow_redirects=True).get_data(as_text=True)


def test_staff_can_link_the_card_from_the_prompt(app, setup):
    staff = setup[2]
    client = app.test_client()
    _login_staff(client, staff)
    token = csrf(client, '/staff')
    response = client.post('/staff/rfid/bind', data={'csrf_token': token, 'rfid_uid': 'aabbccdd'})
    assert response.status_code == 302
    db.session.expire_all()
    assert db.session.get(User, staff.id).rfid_uid == 'AABBCCDD'
    page = client.get('/staff').get_data(as_text=True)
    assert 'Link your staff RFID card' not in page
    assert db.session.query(AuditEvent).filter_by(action='ACCOUNT_RFID_BIND').count() == 1


def test_staff_can_dismiss_the_prompt_for_this_session(app, setup):
    staff = setup[2]
    client = app.test_client()
    _login_staff(client, staff)
    token = csrf(client, '/staff')
    assert client.post('/staff/rfid/dismiss', data={'csrf_token': token}).status_code == 302
    assert 'Link your staff RFID card' not in client.get('/staff').get_data(as_text=True)
    # Next login asks again: the account still has no card.
    _login_staff(client, staff)
    assert 'Link your staff RFID card' in client.get('/staff').get_data(as_text=True)


def test_prompt_rejects_a_card_owned_by_another_account(app, setup):
    other = setup[1]
    other.rfid_uid = 'AABBCCDD'
    db.session.commit()
    staff = setup[2]
    client = app.test_client()
    _login_staff(client, staff)
    token = csrf(client, '/staff')
    response = client.post('/staff/rfid/bind', data={'csrf_token': token, 'rfid_uid': 'AABBCCDD'},
                           follow_redirects=True)
    assert b'already registered to another account' in response.data
    db.session.expire_all()
    assert db.session.get(User, staff.id).rfid_uid is None
