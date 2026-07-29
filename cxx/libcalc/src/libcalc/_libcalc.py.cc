#include <pybind11/pybind11.h>

#include "libcalc/math/math.hpp"

PYBIND11_MODULE(_libcalc, module) {
  module.doc() = "Bazel-built native arithmetic used by the Python package";
  module.def(
      "add", [](int left, int right) { return calc::math::arithmetic::add(left, right); },
      pybind11::arg("left"), pybind11::arg("right"));
  module.def(
      "add",
      [](double left, double right) { return calc::math::arithmetic::add(left, right); },
      pybind11::arg("left"), pybind11::arg("right"));
}
