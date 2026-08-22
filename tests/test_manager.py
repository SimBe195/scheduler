import pytest

from src.manager import Manager


@pytest.fixture
def manager() -> Manager[str]:
    return Manager[str]()


class TestAddAndGet:
    def test_ids_start_at_zero_and_increment(self, manager):
        assert manager.add("a") == 0
        assert manager.add("b") == 1

    def test_get_returns_the_stored_object(self, manager):
        manager.add("a")
        assert manager.get(0) == "a"

    def test_get_with_an_unknown_id_raises(self, manager):
        with pytest.raises(KeyError):
            manager.get(0)

    def test_has_id(self, manager):
        manager.add("a")
        assert manager.has_id(0)
        assert not manager.has_id(1)


class TestRemove:
    def test_remove_drops_the_object_and_its_order_entry(self, manager):
        manager.add("a")
        manager.add("b")
        manager.remove(0)

        assert not manager.has_id(0)
        assert manager.all() == [(1, "b")]

    def test_removing_an_unknown_id_raises(self, manager):
        with pytest.raises(KeyError):
            manager.remove(3)

    def test_ids_stay_unique_among_live_objects(self, manager):
        """Ids are max+1, so an id is only ever reused after its object is gone."""
        manager.add("a")
        manager.add("b")
        manager.remove(1)
        new_id = manager.add("c")

        assert len({id for id, _ in manager.all()}) == len(manager.all())
        assert manager.get(new_id) == "c"


class TestSet:
    def test_set_a_new_id_appends_to_the_order(self, manager):
        manager.set(5, "a")
        assert manager.all() == [(5, "a")]

    def test_set_an_existing_id_replaces_in_place(self, manager):
        manager.add("a")
        manager.add("b")
        manager.set(0, "z")

        assert manager.all() == [(0, "z"), (1, "b")]

    def test_next_id_accounts_for_explicitly_set_ids(self, manager):
        manager.set(5, "a")
        assert manager.add("b") == 6


class TestOrder:
    def test_all_follows_insertion_order(self, manager):
        for value in "abc":
            manager.add(value)
        assert [value for _, value in manager.all()] == ["a", "b", "c"]

    def test_set_order_reorders(self, manager):
        for value in "abc":
            manager.add(value)
        manager.set_order([2, 0, 1])
        assert [value for _, value in manager.all()] == ["c", "a", "b"]

    def test_set_order_rejects_a_different_id_set(self, manager):
        manager.add("a")
        manager.add("b")
        with pytest.raises(AssertionError):
            manager.set_order([0])

    def test_set_order_rejects_unknown_ids(self, manager):
        manager.add("a")
        with pytest.raises(AssertionError):
            manager.set_order([9])


class TestClear:
    def test_clear_empties_objects_and_order(self, manager):
        manager.add("a")
        manager.clear()

        assert manager.all() == []
        assert not manager.has_id(0)

    def test_ids_restart_after_clear(self, manager):
        manager.add("a")
        manager.clear()
        assert manager.add("b") == 0


def test_managers_are_independent():
    first: Manager[str] = Manager()
    second: Manager[str] = Manager()
    first.add("a")

    assert second.all() == []
    assert first.all() == [(0, "a")]
