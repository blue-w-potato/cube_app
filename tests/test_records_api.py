import json

import pytest

from core.history import SolveHistory
from tests.simulated_solves import simulated_solves
from ui.records_api import RecordsApi


@pytest.fixture
def solves():
    return simulated_solves(6)


def test_ids_stay_the_same_after_deleting(solves):
    history = SolveHistory(solves)
    history.remove(2)
    assert history.solves == (*solves[:2], *solves[3:])
    assert history.get(3) is solves[3] and history.id_of(solves[3]) == 3
    assert history.id_of(solves[2]) is None
    history.add(solves[2])
    assert history.id_of(solves[2]) == 6               # 不重複使用舊編號


def test_statistics_payload(solves):
    api = RecordsApi(SolveHistory(solves), lambda solve: None)
    shown = json.loads(json.dumps(api.get_statistics()))
    fastest = min(solves, key=lambda solve: solve.seconds)
    assert shown["count"] == 6
    assert shown["best"] == {"id": solves.index(fastest), "seconds": fastest.seconds}
    assert [item["size"] for item in shown["averages"]] == [5, 12, 50, 100]
    assert shown["averages"][0]["best"] <= shown["averages"][0]["current"]
    assert RecordsApi(SolveHistory([]), None).get_statistics()["best"] is None


def test_delete_updates_storage_then_the_list(solves):
    history, deleted = SolveHistory(solves), []
    api = RecordsApi(history, deleted.append)
    assert api.delete(1) == ""
    assert deleted == [solves[1]] and solves[1] not in history.solves
    assert api.get_statistics()["count"] == 5
    assert api.delete(1) == "" and len(deleted) == 1   # 連按兩次也不會多刪


def test_failed_delete_keeps_the_record(solves):
    def fail(solve):
        raise OSError("檔案被占用")
    history = SolveHistory(solves)
    assert "檔案被占用" in RecordsApi(history, fail).delete(1)
    assert len(history.solves) == 6
