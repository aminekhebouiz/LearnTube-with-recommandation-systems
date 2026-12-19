from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pwdlib import PasswordHash

from app.db import User
from app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('DEMO_EMAIL', 'demo@example.com')
    monkeypatch.setenv('DEMO_PASSWORD', 'test-password-long-enough')
    app = create_app('sqlite:///' + str(tmp_path / 'test.db'))
    with TestClient(app) as client:
        client.headers['Authorization'] = 'Bearer ' + client.post('/auth/login', json={'email': 'demo@example.com', 'password': 'test-password-long-enough'}).json()['access_token']
        yield client


def make_event(session, start=0, end=30, **changes):
    return {'schema_version': 1, 'event_id': str(uuid4()), 'session_id': session, 'sequence': 1, 'resource_id': 'video-1', 'event_type': 'heartbeat', 'occurred_at': datetime.now(timezone.utc).isoformat(), 'position_seconds': end, 'payload': {'from_seconds': start, 'to_seconds': end}, **changes}


def test_events_idempotent_and_coverage_ignores_seek_and_repetition(client):
    from app.db import Resource
    with client.app.state.sessions() as db:
        db.get(Resource, 'video-1').duration = 120
        db.commit()
    session = client.post('/resources/video-1/sessions').json()['session_id']
    events = [make_event(session, 0, 30), make_event(session, 30, 90, event_type='seek', sequence=2), make_event(session, 90, 120, sequence=3), make_event(session, 120, 100, event_type='seek', sequence=4), make_event(session, 100, 120, sequence=5)]
    assert all(r['status'] == 'accepted' for r in client.post('/events/batch', json={'events': events}).json()['results'])
    assert all(r['status'] == 'duplicate' for r in client.post('/events/batch', json={'events': events}).json()['results'])
    progress = client.get('/resources/video-1/progress').json()
    assert progress['covered_seconds'] == 60
    assert progress['event_count'] == 5
    assert progress['coverage'] == pytest.approx(.5)


def test_isolation_and_no_user_spoofing(client):
    session = client.post('/resources/video-1/sessions').json()['session_id']
    with client.app.state.sessions() as db:
        db.add(User(id='other', email='other@example.com', password_hash=PasswordHash.recommended().hash('another-test-password'), interests=[]))
        db.commit()
    token = client.post('/auth/login', json={'email': 'other@example.com', 'password': 'another-test-password'}).json()['access_token']
    client.headers['Authorization'] = 'Bearer ' + token
    result = client.post('/events/batch', json={'events': [make_event(session)]}).json()
    assert result['results'][0]['status'] == 'rejected'
    assert client.get('/resources/video-1/progress').json()['event_count'] == 0
    assert client.post('/events/batch', json={'events': [make_event(session, user_id='victim')]}).status_code == 422


def test_validation_partial_rejection_and_logout(client):
    from app.db import Resource
    with client.app.state.sessions() as db:
        db.get(Resource, 'video-1').duration = 120
        db.commit()
    session = client.post('/resources/video-1/sessions').json()['session_id']
    result = client.post('/events/batch', json={'events': [make_event(session, 0, 700), make_event(session)]}).json()
    assert [r['status'] for r in result['results']] == ['rejected', 'accepted']
    assert client.post('/events/batch', json={'events': [make_event(session)] * 101}).status_code == 422
    assert client.post('/auth/logout').status_code == 204
    assert client.get('/resources').status_code == 401


def test_login_failure_profile_search_and_feedback(client):
    assert client.post('/auth/login', json={'email': 'demo@example.com', 'password': 'incorrect'}).status_code == 401
    assert len(client.get('/resources?kind=file&limit=100').json()) >= 31
    assert client.get('/resources?q=missing').json() == []
    assert client.patch('/me/profile', json={'interests': ['collaboratif']}).status_code == 200
    assert client.get('/recommendations?algorithm=content').json()['items'][0]['id'] == 'file-1'
    assert client.put('/resources/video-1/feedback', json={'favorite': True, 'useful': True}).status_code == 200
    assert client.get('/resources/video-1/feedback').json() == {'favorite': True, 'useful': True}
    assert client.get('/resources/unknown/progress').status_code == 404


def test_open_feedback_and_watch_events_reach_recommendation_signals(client):
    resource = next(row for row in client.get('/resources?limit=100').json() if row['id'] == 'video-1')
    assert resource['url'] == 'https://interactive-examples.mdn.mozilla.net/media/cc0-videos/flower.mp4'
    assert resource['duration'] == pytest.approx(13.7)
    opened = client.post(f"/resources/{resource['id']}/sessions")
    assert opened.status_code == 200
    session = opened.json()['session_id']
    assert client.get(f"/resources/{resource['id']}/access-url").status_code == 200
    assert client.get(f"/resources/{resource['id']}/progress").json()['event_count'] == 0

    events = [make_event(session, start, start + 6, sequence=index) for index, start in enumerate((0, 6), start=1)]
    assert [row['status'] for row in client.post('/events/batch', json={'events': events}).json()['results']] == ['accepted', 'accepted']
    signals = client.get('/recommendations').json()['signals_used']
    assert signals['clicks'] >= 1
    assert signals['watch_seconds'] >= 12
    assert signals['interacted_resources'] >= 1

    assert client.put(f"/resources/{resource['id']}/feedback", json={'favorite': True, 'useful': True}).status_code == 200
    feedback = client.get(f"/resources/{resource['id']}/feedback").json()
    assert feedback == {'favorite': True, 'useful': True}
    signals = client.get('/recommendations').json()['signals_used']
    assert signals['likes'] == 1
    assert signals['helpful_votes'] == 1


def test_seed_has_full_video_and_document_libraries(client):
    catalog = client.get('/resources?limit=100').json()
    videos = [row for row in catalog if row['kind'] == 'video']
    documents = [row for row in catalog if row['kind'] == 'file']
    assert len(videos) >= 30
    assert len(documents) >= 30
    assert all(row['url'].startswith('https://') for row in videos + documents)


def test_seed_provides_at_least_thirty_resources_in_both_libraries(client):
    rows = client.get('/resources?limit=100').json()
    assert sum(row['kind'] == 'video' for row in rows) >= 30
    assert sum(row['kind'] == 'file' for row in rows) >= 30
    assert all(row['url'].startswith('https://') for row in rows)


def test_document_access_and_download_event(client):
    document = next(row for row in client.get('/resources?kind=file&limit=100').json() if row['id'] == 'file-1')
    assert document['url'] == 'https://arxiv.org/pdf/1907.05074'
    assert client.get('/resources/file-1/access-url').json()['url'] == document['url']
    session = client.post('/resources/file-1/sessions').json()['session_id']
    event = {'schema_version': 1, 'event_id': str(uuid4()), 'session_id': session, 'sequence': 1, 'resource_id': 'file-1', 'event_type': 'resource_download', 'occurred_at': datetime.now(timezone.utc).isoformat(), 'position_seconds': 0, 'payload': {}}
    assert client.post('/events/batch', json={'events': [event]}).json()['results'][0]['status'] == 'accepted'
    assert client.get('/admin/analytics').status_code == 403


def test_seed_repairs_blocked_demo_video_and_document_links(client):
    from app.db import Resource
    from app.seed import seed
    with client.app.state.sessions() as db:
        db.get(Resource, 'video-1').url = 'https://storage.googleapis.com/gtv-videos-bucket/sample/BigBuckBunny.mp4'
        db.get(Resource, 'video-1').duration = 596.5
        db.get(Resource, 'file-1').url = 'https://files.grouplens.org/papers/GroupLens-1994.pdf'
        seed(db)
        assert db.get(Resource, 'video-1').url == 'https://interactive-examples.mdn.mozilla.net/media/cc0-videos/flower.mp4'
        assert db.get(Resource, 'video-1').duration == pytest.approx(13.7)
        assert db.get(Resource, 'file-1').url == 'https://arxiv.org/pdf/1907.05074'


def test_bounded_body(client):
    assert client.post('/events/batch', content=b'x' * 262145).status_code == 413
