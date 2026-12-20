// Atmospherics.cpp
// Standard atmosphere (ISA / US Standard 1976, 0 to 86 km), exposed to Python via pybind11.
// Input: altitude (m) and temperature offset (K).
// Output: temperature, pressure, speed of sound, local gravity.

#include <optional>

#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include <pybind11/numpy.h>

#include <iostream>
#include <cmath>
#include <numbers>
#include <algorithm>
#include <stdexcept>
#include <string>
#include <vector>
#include <array>

namespace py = pybind11;

// Physical constants of the standard atmosphere: not user settings
constexpr double earth_radius    = 6356766.0;   // m
constexpr double g0              = 9.80665;     // m/s^2, standard gravity
constexpr double gas_constant    = 287.058;     // J/(kg K), dry air
constexpr double gamma_air       = 1.4;
constexpr double sea_level_press = 101325.0;    // Pa

// Top of the model: 86 km geometric = 84852 m geopotential
constexpr double model_ceiling_geometric   = 86000.0;
constexpr double model_ceiling_geopotential = 84852.0;

struct Layer {
    double base_height;   // m, geopotential
    double base_temp;     // K
    double lapse_rate;    // K/m, dT/dH (negative = temperature falls with height)
};

constexpr std::array<Layer, 7> layers = {{
    {     0.0, 288.15, -0.0065},   // troposphere
    { 11000.0, 216.65,  0.0   },   // tropopause
    { 20000.0, 216.65,  0.0010},   // stratosphere 1
    { 32000.0, 228.65,  0.0028},   // stratosphere 2
    { 47000.0, 270.65,  0.0   },   // stratopause
    { 51000.0, 270.65, -0.0028},   // mesosphere 1
    { 71000.0, 214.65, -0.0020},   // mesosphere 2
}};

struct Atmosphere {
    double temperature;      // K
    double pressure;         // Pa
    double speed_of_sound;   // m/s
    double gravity;          // m/s^2, local gravity at this altitude
};

Atmosphere atmosphere(double altitude, std::optional<double> fixed_temperature) {

    if (altitude < 0.0 || altitude > model_ceiling_geometric)
        throw std::invalid_argument("altitude must be between 0 and 86000 m");

    // Geometric altitude -> geopotential height (what the layer table uses)
    const double H = earth_radius * altitude / (earth_radius + altitude);

    double p = sea_level_press;        // pressure at the base of the current layer
    double t_std = layers[0].base_temp;

    for (std::size_t i = 0; i < layers.size(); ++i) {
        const Layer& layer = layers[i];
        const double top = (i + 1 < layers.size()) ? layers[i + 1].base_height : model_ceiling_geopotential;
        const double dH = std::min(H, top) - layer.base_height;
        const double t_main = layer.base_temp + layer.lapse_rate * dH;

        if (layer.lapse_rate != 0.0)
            p *= std::pow(t_main / layer.base_temp, -g0 / (gas_constant * layer.lapse_rate));
        else
            p *= std::exp(-g0 * dH / (gas_constant * layer.base_temp));

        t_std = t_main;
        if (H <= top) break;           // altitude is inside this layer: done
    }

    const double t = fixed_temperature.value_or(t_std); // Checks If the user has provided a fixed temperature, otherwise uses the Inbuilt Dynamic temperature
    if (t <= 0.0)
        throw std::invalid_argument("temperature must be above 0 K");

    // Local gravity: inverse-square law from Earth's centre
    const double g = g0 * std::pow(earth_radius / (earth_radius + altitude), 2);

    const double speed_of_sound = std::sqrt(gamma_air * gas_constant * t);

    return { t, p, speed_of_sound, g };
}

PYBIND11_MODULE(atmospherics, m) {
    py::class_<Atmosphere>(m, "Atmosphere")
        .def_readonly("temperature",    &Atmosphere::temperature)
        .def_readonly("pressure",       &Atmosphere::pressure)
        .def_readonly("speed_of_sound", &Atmosphere::speed_of_sound)
        .def_readonly("gravity",        &Atmosphere::gravity);

    m.def("atmosphere", &atmosphere,
      py::arg("altitude"), py::arg("fixed_temperature") = py::none());
}