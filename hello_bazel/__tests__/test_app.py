from hello_bazel import CommonConfiguration
from hello_bazel.app import make_message


def test_make_message() -> None:
    message = make_message(CommonConfiguration(who_am_i="CI"))
    assert message == "Hello, CI. Native answer: 42"
