from streamlit.testing.v1 import AppTest


def test_offline_read_state_does_not_present_success_or_empty() -> None:
    app = AppTest.from_file("showcase.py").run()

    _ = app.selectbox[0].set_value("offline").run()

    assert not app.exception
    assert len(app.warning) == 1
    assert not app.success
    assert not app.info


def test_confirmation_control_requires_checkbox() -> None:
    app = AppTest.from_file("showcase.py").run()
    _ = app.selectbox[0].set_value("error").run()

    _ = app.button[0].click().run()

    assert len(app.warning) == 1
    assert not app.success


def test_confirmation_control_accepts_checked_state() -> None:
    app = AppTest.from_file("showcase.py").run()
    _ = app.selectbox[0].set_value("error").run()

    _ = app.checkbox[0].check()
    _ = app.button[0].click().run()

    assert len(app.success) == 1
    assert not app.warning
