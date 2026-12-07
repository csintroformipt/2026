"""Check implementation contracts; no physical interpretation or error-order study."""

import csv
from fractions import Fraction as F
import io
import json
import math
from pathlib import Path
import platform
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
APPROACHES = ("templates", "inheritance", "function_pointer")
FLAGS = ["-std=c++11", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror"]


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def compile_program(source, executable):
    subprocess.run(["g++", *FLAGS, str(source), "-o", str(executable)], check=True)


def action(matrix, state):
    return [sum(a*b for a, b in zip(row, state)) for row in matrix]


def polynomial_step(matrix, state, dt, degree):
    """Independent reference: apply the Euler/RK4 matrix polynomial exactly."""
    result = list(state)
    term = list(state)
    for power in range(1, degree + 1):
        term = [dt*x/power for x in action(matrix, term)]
        result = [a+b for a, b in zip(result, term)]
    return result


def matrix_for(model, omega):
    w2 = omega**2
    if model == "oscillator":
        return [[0, 1], [-w2, 0]], [F(1), F(0)]
    return [[0, 1, 0, 0], [-2*w2, 0, w2, 0],
            [0, 0, 0, 1], [w2, 0, -2*w2, 0]], [F(1), F(0), F(0), F(0)]


def close(actual, expected, context):
    require(len(actual) == len(expected), context + ": wrong dimension")
    require(all(math.isclose(a, float(b), rel_tol=3e-12, abs_tol=3e-13)
                for a, b in zip(actual, expected)), context + ": values differ")


def check_runs():
    count = 0
    for method in ("euler", "rk4"):
        for model in ("oscillator", "pair"):
            for dt_text, steps_text, omega_text in (("0.02", "12", "1.25"),
                                                    ("0.005", "40", "0.8"),
                                                    ("0.1", "0", "2")):
                arguments = [method, model, dt_text, steps_text, omega_text]
                outputs = []
                for name in APPROACHES:
                    result = subprocess.run([str(BUILD/name), *arguments], check=True,
                                            text=True, capture_output=True)
                    require(not result.stderr, name + ": unexpected stderr")
                    outputs.append(result.stdout)
                    count += 1
                require(outputs[0] == outputs[1] == outputs[2], "CSV differs between approaches")
                rows = list(csv.reader(io.StringIO(outputs[0])))
                matrix, state = matrix_for(model, F(omega_text))
                require(rows[0] == ["t"] + [f"y{i}" for i in range(len(state))], "CSV header")
                steps, dt = int(steps_text), F(dt_text)
                require(len(rows) == steps + 2, "CSV must include the initial state")
                for n, row in enumerate(rows[1:]):
                    close(list(map(float, row)), [n*dt, *state], "Matrix-polynomial reference")
                    if n < steps:
                        state = polynomial_step(matrix, state, dt, 1 if method == "euler" else 4)
    return count


def probe_source(approach):
    # Include a complete example without changing its source or public API.
    header = '#define main example_main\n#include "' + str(ROOT/f"{approach}.cpp") + '"\n#undef main\n'
    common = r'''
struct ProbeData {
    const State& original;
    State snapshot;
    mutable int calls = 0;
    mutable double times[4] = {};
    mutable double values[4][2] = {};
    explicit ProbeData(const State& y) : original(y), snapshot(y) {}
    void evaluate(double t, const State& y, State& out) const {
        if (original != snapshot || &y == &out || out.size() != 2 || calls >= 4)
            throw std::runtime_error("State/buffer contract violated");
        times[calls] = t;
        values[calls][0] = y[0];
        values[calls][1] = y[1];
        ++calls;
        out[0] = y[1] + t;
        out[1] = -y[0] + 2*t;
    }
};
'''
    adapters = {
        "templates": r'''
struct Probe {
    const ProbeData& data;
    void operator()(double t, const State& y, State& out) const { data.evaluate(t,y,out); }
};
''',
        "inheritance": r'''
struct Probe : public Model {
    const ProbeData& data;
    explicit Probe(const ProbeData& d) : data(d) {}
    std::size_t dimension() const override { return 2; }
    void rhs(double t, const State& y, State& out) const override { data.evaluate(t,y,out); }
};
''',
        "function_pointer": r'''
void probe_rhs(double t, const State& y, State& out, const void* context) {
    static_cast<const ProbeData*>(context)->evaluate(t,y,out);
}
''',
    }
    binding = ("const Model model{probe_rhs, &data, 2};" if approach == "function_pointer"
               else "const Probe model{data};")
    main = r'''
int main(int argc, char** argv) {
    if (argc != 2) return 1;
    State y{1.0, 2.0};
    const ProbeData data(y);
    BINDING
    if (std::string(argv[1]) == "euler") {
        Euler method(y.size());
        method.step(model, 0.3, 0.2, y);
    } else {
        RK4 method(y.size());
        method.step(model, 0.3, 0.2, y);
    }
    std::cout << std::setprecision(17);
    for (int i = 0; i < data.calls; ++i)
        std::cout << data.times[i] << ',' << data.values[i][0] << ',' << data.values[i][1] << '\n';
    std::cout << "result," << y[0] << ',' << y[1] << '\n';
}
'''.replace("BINDING", binding)
    return header + common + adapters[approach] + main


def check_stage_contracts():
    # Augment [y0,y1] by time and a constant: z' = A z.
    matrix = [[0, 1, 1, 0], [-1, 0, 2, 0], [0, 0, 0, 1], [0, 0, 0, 0]]
    initial = [F(1), F(2), F("0.3"), F(1)]
    dt = F("0.2")
    def shifted(base, derivative, scale):
        return [a+scale*b for a, b in zip(base, derivative)]
    stage2 = shifted(initial, action(matrix, initial), dt/2)
    stage3 = shifted(initial, action(matrix, stage2), dt/2)
    stage4 = shifted(initial, action(matrix, stage3), dt)
    stages = [initial, stage2, stage3, stage4]
    count = 0
    with tempfile.TemporaryDirectory(prefix="csintro-stages-") as temp:
        for approach in APPROACHES:
            source, executable = Path(temp)/"probe.cpp", Path(temp)/"probe"
            source.write_text(probe_source(approach))
            compile_program(source, executable)
            for method, calls, degree in (("euler", 1, 1), ("rk4", 4, 4)):
                output = subprocess.run([str(executable), method], check=True,
                                        text=True, capture_output=True).stdout
                rows = list(csv.reader(io.StringIO(output)))
                require(len(rows) == calls + 1 and rows[-1][0] == "result", "RHS call count")
                for actual, expected in zip(rows[:-1], stages[:calls]):
                    close(list(map(float, actual)), [expected[2], *expected[:2]], "RHS stage")
                final = polynomial_step(matrix, initial, dt, degree)
                close(list(map(float, rows[-1][1:])), final[:2], "Time-dependent RHS result")
                count += 1
    return count


def check_invalid_inputs():
    valid = ["rk4", "pair", "0.01", "2", "1"]
    cases = [[], valid[:-1]]
    for index, value in ((0, "unknown"), (1, "unknown"), (2, "0"), (2, "-1"),
                         (2, "nan"), (2, "inf"), (2, "0.1junk"), (3, "-1"),
                         (3, "2.5"), (3, "999999999999999"), (4, "0"), (4, "1e200")):
        case = list(valid)
        case[index] = value
        cases.append(case)
    for approach in APPROACHES:
        for arguments in cases:
            result = subprocess.run([str(BUILD/approach), *arguments], text=True, capture_output=True)
            require(result.returncode != 0 and result.stderr and not result.stdout,
                    f"Invalid input not rejected cleanly: {approach} {arguments}")
    return len(cases) * len(APPROACHES)


def main():
    BUILD.mkdir(exist_ok=True)
    for name in APPROACHES:
        compile_program(ROOT/f"{name}.cpp", BUILD/name)
    report = {
        "compiler": subprocess.run(["g++", "--version"], check=True, text=True,
                                   capture_output=True).stdout.splitlines()[0],
        "architecture": platform.machine(),
        "flags": FLAGS,
        "cli_runs": check_runs(),
        "stage_contract_checks": check_stage_contracts(),
        "invalid_input_checks": check_invalid_inputs(),
        "cross_approach_csv": "byte-identical",
        "status": "PASS",
    }
    text = json.dumps(report, indent=2) + "\n"
    (BUILD/"verification.json").write_text(text)
    print(text, end="")


if __name__ == "__main__":
    main()
