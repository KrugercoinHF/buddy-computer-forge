from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from outsourcing_agency.qoder_cloud import (
    QoderApprovalError,
    QoderCloudAdapter,
    QoderConfigurationError,
    QoderDispatchApproval,
    QoderSettings,
)


class FakeSessions:
    def __init__(self):
        self.created = []
        self.sent = []

    def create(self, **kwargs):
        self.created.append(kwargs)
        return SimpleNamespace(id="sess_test_123")

    class Events:
        def __init__(self, outer):
            self.outer = outer

        def send(self, session_id, *, events):
            self.outer.sent.append((session_id, events))

    @property
    def events(self):
        return self.Events(self)


class FakeClient:
    def __init__(self):
        self.sessions = FakeSessions()
        self.closed = False

    def close(self):
        self.closed = True


def settings(**overrides):
    values = dict(
        enabled=True,
        access_token="test-token",
        environment_id="env_test",
        agent_id="agent_test",
        base_url="https://api.qoder.com/api/v1/cloud",
    )
    values.update(overrides)
    return QoderSettings(**values)


def approval(workflow_id="wf-1", **overrides):
    values = dict(
        workflow_id=workflow_id,
        approval_id="approval-123",
        approved_by="owner",
        scope="qoder.session.create_and_message",
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
    )
    values.update(overrides)
    return QoderDispatchApproval(**values)


def test_readiness_does_not_expose_token():
    result = settings(access_token="super-secret").readiness()
    assert result["ready"] is True
    assert "super-secret" not in repr(result)


def test_dispatch_fails_when_disabled():
    adapter = QoderCloudAdapter(settings(enabled=False))
    with pytest.raises(QoderConfigurationError):
        adapter.dispatch(workflow_id="wf-1", task_prompt="Inspect repository", approval=approval())


def test_dispatch_requires_owner_approval():
    adapter = QoderCloudAdapter(settings())
    with pytest.raises(QoderApprovalError):
        adapter.dispatch(workflow_id="wf-1", task_prompt="Inspect repository", approval=None)


@pytest.mark.parametrize("grant", [
    approval(workflow_id="another-workflow"),
    approval(scope="qoder.admin"),
    approval(approved_by="worker"),
    approval(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)),
])
def test_dispatch_rejects_wrong_or_expired_approval(grant):
    adapter = QoderCloudAdapter(settings())
    with pytest.raises(QoderApprovalError):
        adapter.dispatch(workflow_id="wf-1", task_prompt="Inspect repository", approval=grant)


def test_dispatch_creates_session_and_sends_one_message():
    fake = FakeClient()
    adapter = QoderCloudAdapter(settings(), client_factory=lambda _: fake)
    result = adapter.dispatch(
        workflow_id="wf-1",
        task_prompt="Read-only inspect the repository and report findings.",
        approval=approval(),
    )
    assert result["session_id"] == "sess_test_123"
    assert result["state"] == "submitted"
    assert fake.sessions.created == [{"agent": "agent_test", "environment_id": "env_test"}]
    assert fake.sessions.sent[0][0] == "sess_test_123"
    assert fake.sessions.sent[0][1][0]["type"] == "user.message"
    assert fake.closed is True


def test_dispatch_rejects_empty_prompt():
    fake = FakeClient()
    adapter = QoderCloudAdapter(settings(), client_factory=lambda _: fake)
    with pytest.raises(ValueError):
        adapter.dispatch(workflow_id="wf-1", task_prompt=" ", approval=approval())
    assert fake.sessions.created == []
