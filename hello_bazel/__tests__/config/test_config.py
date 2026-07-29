from importlib.resources import files

import numpy as np

from hello_bazel import CommonConfiguration, native_add, ui_asset_dir


def test_configuration() -> None:
    config = CommonConfiguration(who_am_i="hello")
    assert config.who_am_i == "hello"


def test_native_extension() -> None:
    assert native_add(20, 22) == 42
    assert np.isclose(native_add(1.25, 2.5), 3.75)


def test_native_stub_is_bazel_generated_package_data() -> None:
    stub = files("hello_bazel._libcxx").joinpath("_libcalc.pyi")
    assert stub.is_file()
    assert "def add(left:" in stub.read_text(encoding="utf-8")


def test_bazel_built_ui_is_package_data() -> None:
    index = ui_asset_dir().joinpath("index.html")
    assert index.is_file()
    assert "Hello from Bazel" in index.read_text(encoding="utf-8")
