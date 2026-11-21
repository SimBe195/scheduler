import json

import pytest

from src.assignment import Assignment
from src.colors import DEFAULT_EMPLOYEE_COLOR
from src.io.serialize import (
    CURRENT_FORMAT_VERSION,
    ScheduleFileError,
    dict_to_schedule_model,
    load_schedule_model,
    schedule_model_to_dict,
)
from src.schedule_model import ScheduleModel
from src.types import Weekday

from .conftest import assignment, employee, slot, span, task


@pytest.fixture
def populated() -> ScheduleModel:
    model = ScheduleModel()
    model.add_employee(employee("Anna", hours=20, color="#ff0000"))
    model.add_employee(employee("Ben", hours=15, color="#00ff00"))
    model.add_task(Weekday.MONDAY, task("Kasse", [slot("08:00", "16:00", 1, 3)]))
    model.add_task(Weekday.TUESDAY, task("Lager", [slot("09:00", "13:00", 0, 2)]))
    model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00", note="Einweisung"))
    model.add_assignment(Weekday.MONDAY, assignment(1, 0, "12:00", "16:00"))
    model.add_assignment(Weekday.TUESDAY, assignment(0, 0, "09:00", "11:00"))
    return model


def roundtrip(model: ScheduleModel) -> ScheduleModel:
    """Serialize through real JSON text, then load back."""
    data = json.loads(json.dumps(schedule_model_to_dict(model)))
    restored, report = load_schedule_model(data)
    assert not report.has_losses
    return restored


class TestRoundTrip:
    def test_output_includes_the_current_format_version(self, populated):
        assert schedule_model_to_dict(populated)["format_version"] == CURRENT_FORMAT_VERSION

    def test_employees_survive(self, populated):
        restored = roundtrip(populated)
        assert [(e.name, e.total_minutes) for _, e in restored.all_employees()] == [("Anna", 1200), ("Ben", 900)]

    def test_employee_colors_survive(self, populated):
        restored = roundtrip(populated)
        assert [e.color.hex for _, e in restored.all_employees()] == ["#ff0000", "#00ff00"]

    def test_employee_ids_are_preserved(self, populated):
        assert [id for id, _ in roundtrip(populated).all_employees()] == [0, 1]

    def test_tasks_and_slots_survive(self, populated):
        restored = roundtrip(populated)
        tasks = restored.all_tasks(Weekday.MONDAY)
        assert len(tasks) == 1
        stored_slot = tasks[0][1].slots[0]
        assert (stored_slot.start, stored_slot.end) == (slot("08:00", "16:00").start, slot("08:00", "16:00").end)
        assert (stored_slot.min_people, stored_slot.max_people) == (1, 3)

    def test_assignments_survive_with_notes(self, populated):
        restored = roundtrip(populated)
        assignments = [a for _, a in restored.all_assignments(Weekday.MONDAY)]
        assert len(assignments) == 2
        assert assignments[0].timespan == span("09:00", "12:00")
        assert assignments[0].note == "Einweisung"
        assert assignments[1].note == ""

    def test_assignment_ids_are_preserved(self, populated):
        original = [id for id, _ in populated.all_assignments(Weekday.MONDAY)]
        assert [id for id, _ in roundtrip(populated).all_assignments(Weekday.MONDAY)] == original

    def test_each_day_keeps_its_own_data(self, populated):
        restored = roundtrip(populated)
        assert len(restored.all_assignments(Weekday.TUESDAY)) == 1
        assert restored.all_assignments(Weekday.WEDNESDAY) == []

    def test_task_order_is_preserved(self):
        model = ScheduleModel()
        model.add_employee(employee())
        for name in ("A", "B", "C"):
            model.add_task(Weekday.MONDAY, task(name))
        model.set_task_order(Weekday.MONDAY, [2, 0, 1])

        assert [t.name for _, t in roundtrip(model).all_tasks(Weekday.MONDAY)] == ["C", "A", "B"]

    def test_employee_order_is_preserved(self):
        model = ScheduleModel()
        for name in ("A", "B", "C"):
            model.add_employee(employee(name))
        model.set_employee_order([2, 0, 1])

        assert [e.name for _, e in roundtrip(model).all_employees()] == ["C", "A", "B"]

    def test_empty_model_round_trips(self):
        restored = roundtrip(ScheduleModel())
        assert restored.all_employees() == []
        assert restored.compute_warnings() == []

    def test_output_is_json_serializable(self, populated):
        json.dumps(schedule_model_to_dict(populated), ensure_ascii=False)

    def test_umlauts_survive(self):
        model = ScheduleModel()
        model.add_employee(employee("Jürgen Groß"))
        assert roundtrip(model).all_employees()[0][1].name == "Jürgen Groß"


class TestMalformedFiles:
    def test_a_future_format_version_is_rejected(self, populated):
        data = schedule_model_to_dict(populated)
        data["format_version"] = CURRENT_FORMAT_VERSION + 1

        with pytest.raises(ScheduleFileError, match="Dateiformat-Version"):
            load_schedule_model(data)

    @pytest.mark.parametrize("version", [-1, "1", None, True])
    def test_an_invalid_format_version_is_rejected(self, populated, version):
        data = schedule_model_to_dict(populated)
        data["format_version"] = version

        with pytest.raises(ScheduleFileError, match="Dateiformat-Version"):
            load_schedule_model(data)

    def test_an_unversioned_legacy_file_still_loads(self, populated):
        data = schedule_model_to_dict(populated)
        del data["format_version"]

        restored, report = load_schedule_model(data)

        assert not report.has_losses
        assert len(restored.all_assignments(Weekday.MONDAY)) == 2

    def test_a_versioned_file_with_a_missing_weekday_is_rejected(self, populated):
        data = schedule_model_to_dict(populated)
        del data["days"][Weekday.MONDAY.value]

        with pytest.raises(ScheduleFileError, match="Montag"):
            load_schedule_model(data)

    def test_a_partial_unversioned_file_still_loads(self, populated):
        data = schedule_model_to_dict(populated)
        del data["format_version"]
        del data["days"][Weekday.TUESDAY.value]

        restored, report = load_schedule_model(data)
        assert not report.has_losses
        assert len(restored.all_assignments(Weekday.MONDAY)) == 2

    @pytest.mark.parametrize(
        "data",
        [
            {},
            {"employees": []},
            {"days": {}},
            {"employees": [], "days": None},
        ],
    )
    def test_missing_or_broken_sections_raise(self, data):
        with pytest.raises(ScheduleFileError):
            load_schedule_model(data)

    @pytest.mark.parametrize("data", ["not a dict", 42, None, []])
    def test_non_object_payloads_raise(self, data):
        with pytest.raises(ScheduleFileError):
            load_schedule_model(data)

    def test_a_broken_task_entry_raises(self):
        data = {"employees": [], "days": {"Montag": {"tasks": [[0, {"name": "X"}]], "assignments": []}}}
        with pytest.raises(ScheduleFileError):
            load_schedule_model(data)

    def test_an_invalid_time_string_raises(self):
        data = {
            "employees": [],
            "days": {
                "Montag": {
                    "tasks": [
                        [
                            0,
                            {
                                "name": "X",
                                "slots": [{"start": "99:99", "end": "10:00", "min_people": "0", "max_people": "1"}],
                            },
                        ]
                    ],
                    "assignments": [],
                }
            },
        }
        with pytest.raises(ScheduleFileError):
            load_schedule_model(data)

    def test_unknown_weekday_keys_are_ignored(self, populated):
        data = schedule_model_to_dict(populated)
        data["days"]["Samstag"] = {"tasks": [], "assignments": []}
        restored, _ = load_schedule_model(data)
        assert len(restored.all_assignments(Weekday.MONDAY)) == 2

    def test_a_bad_file_does_not_touch_the_open_model(self, populated):
        """load_schedule_model builds a throwaway model, so the live one survives."""
        before = len(populated.all_assignments(Weekday.MONDAY))

        with pytest.raises(ScheduleFileError):
            load_schedule_model({"employees": [], "no_days_here": {}})

        assert len(populated.all_assignments(Weekday.MONDAY)) == before
        assert len(populated.all_employees()) == 2


class TestRejectedAssignments:
    def _file_with(self, assignment_dict) -> dict:
        return {
            "employees": [[0, {"name": "Anna", "total_minutes": "600", "color": "#ff0000"}]],
            "days": {
                "Montag": {
                    "tasks": [
                        [
                            0,
                            {
                                "name": "Kasse",
                                "slots": [{"start": "08:00", "end": "12:00", "min_people": "0", "max_people": "1"}],
                            },
                        ]
                    ],
                    "assignments": [[0, assignment_dict]],
                }
            },
        }

    def test_an_assignment_outside_every_slot_is_reported(self):
        data = self._file_with(
            {"employee_id": "0", "task_id": "0", "timespan": {"start": "13:00", "end": "14:00"}, "note": ""}
        )
        model, report = load_schedule_model(data)

        assert model.all_assignments(Weekday.MONDAY) == []
        assert len(report.rejected_assignments) == 1
        assert "Montag" in report.rejected_assignments[0]
        assert report.has_losses

    def test_an_assignment_for_an_unknown_employee_is_reported(self):
        data = self._file_with(
            {"employee_id": "7", "task_id": "0", "timespan": {"start": "09:00", "end": "10:00"}, "note": ""}
        )
        model, report = load_schedule_model(data)

        assert model.all_assignments(Weekday.MONDAY) == []
        assert len(report.rejected_assignments) == 1

    def test_a_valid_assignment_is_not_reported(self):
        data = self._file_with(
            {"employee_id": "0", "task_id": "0", "timespan": {"start": "09:00", "end": "10:00"}, "note": ""}
        )
        model, report = load_schedule_model(data)

        assert len(model.all_assignments(Weekday.MONDAY)) == 1
        assert not report.has_losses

    def test_a_misaligned_assignment_is_reported(self):
        data = self._file_with(
            {"employee_id": "0", "task_id": "0", "timespan": {"start": "09:03", "end": "10:00"}, "note": ""}
        )
        model, report = load_schedule_model(data)

        assert model.all_assignments(Weekday.MONDAY) == []
        assert len(report.rejected_assignments) == 1


class TestDictToScheduleModelInPlace:
    def test_populates_the_given_model(self, populated):
        target = ScheduleModel()
        report = dict_to_schedule_model(schedule_model_to_dict(populated), target)

        assert not report.has_losses
        assert len(target.all_employees()) == 2

    def test_replaces_previous_contents(self, populated):
        target = ScheduleModel()
        target.add_employee(employee("Old"))
        dict_to_schedule_model(schedule_model_to_dict(populated), target)

        assert [e.name for _, e in target.all_employees()] == ["Anna", "Ben"]


class TestRealFiles:
    """The repository ships schedules written by earlier versions."""

    @pytest.mark.parametrize("filename", ["Dienstplan2.11.13.18.json", "DienstplanabMitteNov.json"])
    def test_shipped_files_still_load_without_losses(self, filename):
        path = __import__("pathlib").Path(__file__).resolve().parent.parent / filename
        if not path.exists():
            pytest.skip(f"{filename} is not present")

        data = json.loads(path.read_text(encoding="utf-8"))
        model, report = load_schedule_model(data)

        assert not report.has_losses, report.rejected_assignments[:5]
        assert len(model.all_employees()) > 0

    @pytest.mark.parametrize("filename", ["Dienstplan2.11.13.18.json", "DienstplanabMitteNov.json"])
    def test_shipped_files_round_trip(self, filename):
        path = __import__("pathlib").Path(__file__).resolve().parent.parent / filename
        if not path.exists():
            pytest.skip(f"{filename} is not present")

        model, _ = load_schedule_model(json.loads(path.read_text(encoding="utf-8")))
        assert schedule_model_to_dict(roundtrip(model)) == schedule_model_to_dict(model)


def test_colors_default_when_absent():
    data = {
        "employees": [[0, {"name": "Anna", "total_minutes": "600"}]],
        "days": {"Montag": {"tasks": [], "assignments": []}},
    }
    model, _ = load_schedule_model(data)
    assert model.all_employees()[0][1].color == DEFAULT_EMPLOYEE_COLOR


def test_notes_default_to_empty(populated):
    data = schedule_model_to_dict(populated)
    del data["days"]["Montag"]["assignments"][0][1]["note"]

    model, report = load_schedule_model(data)

    assert not report.has_losses
    restored = [a for _, a in model.all_assignments(Weekday.MONDAY)]
    assert all(isinstance(a, Assignment) for a in restored)
    assert restored[0].note == ""
