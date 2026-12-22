from droidops.single_instance import acquire_gui_lock


def test_second_gui_is_blocked_until_first_releases(tmp_path):
    first = acquire_gui_lock(tmp_path)
    assert first is not None
    try:
        assert acquire_gui_lock(tmp_path) is None
    finally:
        first.unlock()
    next_instance = acquire_gui_lock(tmp_path)
    assert next_instance is not None
    next_instance.unlock()
