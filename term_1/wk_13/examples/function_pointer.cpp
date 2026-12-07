// A standalone C++11 example. Compare the three files side by side.
#include <cmath>
#include <cstddef>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

using State = std::vector<double>;

// Run settings belong to the driver, not to the model or its state.
struct Settings {
    std::string method, model;
    double dt, omega;
    int steps;
};

const char* usage =
    "Usage: PROGRAM {euler|rk4} {oscillator|pair} DT STEPS OMEGA\n";

double positive_number(const char* text) {
    std::size_t used = 0;
    const std::string input(text);
    const double value = std::stod(input, &used);
    if (used != input.size() || !std::isfinite(value) || value <= 0)
        throw std::invalid_argument("Expected a finite positive number");
    return value;
}

Settings read_settings(int argc, char** argv) {
    if (argc != 6) throw std::invalid_argument(usage);
    Settings s;
    s.method = argv[1];
    s.model = argv[2];
    s.dt = positive_number(argv[3]);
    std::size_t used = 0;
    s.steps = std::stoi(argv[4], &used);
    s.omega = positive_number(argv[5]);
    if (used != std::string(argv[4]).size() || s.steps < 0)
        throw std::invalid_argument("STEPS must be a nonnegative integer");
    if ((s.method != "euler" && s.method != "rk4") ||
        (s.model != "oscillator" && s.model != "pair"))
        throw std::invalid_argument(usage);
    if (!std::isfinite(s.dt * s.steps) || !std::isfinite(s.omega * s.omega))
        throw std::invalid_argument("Parameters exceed the floating-point range");
    return s;
}

// All approaches use the same CSV layout and component ordering.
void write_header(std::size_t size) {
    std::cout << "t";
    for (std::size_t i = 0; i < size; ++i) std::cout << ",y" << i;
    std::cout << '\n' << std::setprecision(17);
}

void write_row(double t, const State& y) {
    for (double value : y)
        if (!std::isfinite(value))
            throw std::runtime_error("Non-finite state");
    std::cout << t;
    for (double value : y) std::cout << ',' << value;
    std::cout << '\n';
}

// A function pointer carries behavior; the separate context carries data.
using Rhs = void (*)(double, const State&, State&, const void*);

struct Model {
    Rhs rhs;
    const void* context; // Non-owning: the parameter object must outlive each call.
    std::size_t size;
    std::size_t dimension() const { return size; }
};

struct OscillatorParameters { double omega; };
struct PairParameters { double omega; };

void oscillator_rhs(double /*t*/, const State& y, State& out, const void* context) {
    // The caller must pair this function with the correct context type.
    const double omega = static_cast<const OscillatorParameters*>(context)->omega;
    const double w2 = omega * omega;
    // Input: positions and velocities. Output: their time derivatives.
    out[0] = y[1];
    out[1] = -w2 * y[0];
}

void pair_rhs(double /*t*/, const State& y, State& out, const void* context) {
    const double omega = static_cast<const PairParameters*>(context)->omega;
    const double w2 = omega * omega;
    // State order: x1, v1, x2, v2. Only this model knows that meaning.
    out[0] = y[1];
    out[1] = -w2 * (2 * y[0] - y[2]);
    out[2] = y[3];
    out[3] = -w2 * (2 * y[2] - y[0]);
}

// The method owns reusable scratch space, not the solution or the model.
// Contract: y and all derivative buffers have the configured dimension.
class Euler {
    State k;
public:
    explicit Euler(std::size_t size) : k(size) {}
    void step(const Model& model, double t, double dt, State& y) {
        model.rhs(t, y, k, model.context);
        // Evaluate every derivative before modifying any solution component.
        for (std::size_t i = 0; i < y.size(); ++i) y[i] += dt * k[i];
    }
};

class RK4 {
    State k1, k2, k3, k4, temporary;
public:
    explicit RK4(std::size_t size)
        : k1(size), k2(size), k3(size), k4(size), temporary(size) {}

    void step(const Model& model, double t, double dt, State& y) {
        // k1,...,k4 store derivatives, not increments multiplied by dt.
        model.rhs(t, y, k1, model.context);
        for (std::size_t i = 0; i < y.size(); ++i)
            temporary[i] = y[i] + 0.5 * dt * k1[i];
        model.rhs(t + 0.5 * dt, temporary, k2, model.context);
        for (std::size_t i = 0; i < y.size(); ++i)
            temporary[i] = y[i] + 0.5 * dt * k2[i];
        model.rhs(t + 0.5 * dt, temporary, k3, model.context);
        for (std::size_t i = 0; i < y.size(); ++i)
            temporary[i] = y[i] + dt * k3[i];
        model.rhs(t + dt, temporary, k4, model.context);
        // The original y has remained unchanged throughout all four stages.
        for (std::size_t i = 0; i < y.size(); ++i)
            y[i] += (dt / 6.0) * (k1[i] + 2*k2[i] + 2*k3[i] + k4[i]);
    }
};

// This driver owns its copy of the initial state. Parameters are read-only.
void run(const Model& model, const Settings& settings, State y) {
    if (y.size() != model.dimension())
        throw std::invalid_argument("Initial state has the wrong dimension");
    write_header(y.size());
    write_row(0.0, y);
    // Select once and allocate only the chosen method's buffers.
    // Two short loops avoid introducing another polymorphism mechanism here.
    if (settings.method == "euler") {
        Euler method(y.size());
        for (int n = 0; n < settings.steps; ++n) {
            method.step(model, n * settings.dt, settings.dt, y);
            write_row((n + 1) * settings.dt, y);
        }
    } else {
        RK4 method(y.size());
        for (int n = 0; n < settings.steps; ++n) {
            method.step(model, n * settings.dt, settings.dt, y);
            write_row((n + 1) * settings.dt, y);
        }
    }
}

int main(int argc, char** argv) {
    if (argc == 2 && std::string(argv[1]) == "--help") {
        std::cout << usage;
        return 0;
    }
    try {
        const Settings s = read_settings(argc, argv);
        if (s.model == "oscillator") {
            const OscillatorParameters parameters{s.omega};
            const Model model{oscillator_rhs, &parameters, 2};
            run(model, s, State{1.0, 0.0});
        } else {
            const PairParameters parameters{s.omega};
            const Model model{pair_rhs, &parameters, 4};
            run(model, s, State{1.0, 0.0, 0.0, 0.0});
        }
        // Both parameter objects remain alive until their run() call returns.
        if (!std::cout) throw std::runtime_error("Output failed");
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
    return 0;
}
