from pop_off_queens.warehouse import dataset_name, project_id


def test_dataset_defaults_to_pop_off_queens(monkeypatch):
    monkeypatch.delenv("BQ_DATASET", raising=False)
    assert dataset_name() == "pop_off_queens"
    monkeypatch.setenv("BQ_DATASET", "marts")
    assert dataset_name() == "marts"


def test_project_id_reads_the_environment(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "pop-oo-518416")
    assert project_id() == "pop-oo-518416"
