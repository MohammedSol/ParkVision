"""Worker scheduling, retries and clock boundaries without any real provider."""

from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest

from parkvision.inference.contracts import (
    CameraStatus,
    SourceUnavailableError,
    WorkerStatus,
)
from parkvision.inference.providers import MockProvider
from parkvision.inference.worker import Worker
from parkvision.storage.errors import StorageUnavailableError
from parkvision.storage.models import WorkerState
from parkvision_api.services.monitoring import freshness

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def test_mock_is_repeatable():
    def sequence():
        provider = MockProvider()
        return [provider.predict("a", ("c", "b", "a"), NOW) for _ in range(4)]

    frames = sequence()
    assert frames == sequence()
    assert [f.occupied_count for f in frames] == [0, 1, 2, 3]
    assert frames[1].unknown_count == 1


@pytest.mark.parametrize(
    "params",
    [
        {"interval": 0},
        {"heartbeat": -1},
        {"retries": -1},
        {"retry_delay": float("nan")},
    ],
)
def test_invalid_timing(params):
    with pytest.raises(ValueError):
        Worker(Mock(), "a", MockProvider(), **params)


def test_staleness_boundaries():
    row = WorkerState(
        status=WorkerStatus.RUNNING,
        camera_status=CameraStatus.ONLINE,
        last_frame_at=NOW,
        last_heartbeat=NOW,
    )
    assert freshness(None, NOW, 10, NOW) is None
    assert freshness(row, None, 10, NOW) is None
    assert freshness(row, NOW, 10, NOW) is False
    assert freshness(row, NOW, 10, NOW - timedelta(seconds=1))
    row.last_heartbeat = NOW - timedelta(seconds=10)
    assert freshness(row, NOW, 10, NOW)
    row.last_heartbeat = NOW + timedelta(seconds=10)
    assert freshness(row, NOW, 10, row.last_heartbeat)
    row.last_heartbeat = NOW
    row.status = WorkerStatus.STOPPED
    assert freshness(row, NOW, 10, NOW)


def fake_repo():
    repo = Mock()
    repo.worker_state.return_value = None
    repo.list_spaces.return_value = [Mock(active=True, roi_id="1")]
    return repo


def test_camera_loss_never_saves_free():
    repo = fake_repo()
    provider = Mock()
    provider.predict.side_effect = SourceUnavailableError()
    worker = Worker(repo, "a", provider, retries=2, retry_delay=0.001)
    assert worker.run() == 1
    assert provider.predict.call_count == 3
    repo.save_snapshot.assert_not_called()
    assert repo.heartbeat.call_args_list[1].args[2] == CameraStatus.RECONNECTING
    assert repo.heartbeat.call_args.args[1:3] == (
        WorkerStatus.ERROR,
        CameraStatus.OFFLINE,
    )
    provider.close.assert_called_once()


def test_retry_same_capture():
    repo = fake_repo()
    provider = MockProvider()
    worker = Worker(repo, "a", provider, retry_delay=0.001)

    def save(*args):
        if repo.save_snapshot.call_count == 1:
            raise StorageUnavailableError()
        worker.stop()
        return 1

    repo.save_snapshot.side_effect = save
    assert worker.run() == 0
    assert provider.step == 1
    first, second = repo.save_snapshot.call_args_list
    assert first == second
    assert repo.heartbeat.call_args.args[1] == WorkerStatus.STOPPED
