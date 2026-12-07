# Three interchangeable ODE examples

Each file is a complete, independent C++11 program:

| Source | Model dispatch |
|---|---|
| [templates.cpp](templates.cpp) | Template parameter and a callable model object |
| [inheritance.cpp](inheritance.cpp) | A reference to an abstract model with virtual functions |
| [function_pointer.cpp](function_pointer.cpp) | A function pointer plus a non-owning parameter context |

Every program contains Euler and RK4, two models with different dimensions,
and exactly the same command-line and CSV conventions. No common project header,
external numerical library, or other example source is required to compile one.
The shared I/O code is intentionally repeated to keep the files standalone.

The teaching goal is model replacement and reusable workspace, not physical
interpretation, an integration-error study, or a performance benchmark.
Russian teaching material: [assignment](../Readme.md) and
[instructor notes](../implementation_notes.md).

## One input contract

```text
PROGRAM {euler|rk4} {oscillator|pair} DT STEPS OMEGA
```

- DT: finite positive time step.
- STEPS: nonnegative integer representable by C++ int; zero prints only the initial state.
- OMEGA: finite positive model parameter; its square must also be finite.
- Initial time is zero. Initial state is fixed by the selected model.
- `PROGRAM --help` prints the same usage text in every implementation.
- Invalid input produces a nonzero exit status and an English message on stderr.
- A non-finite computed state also causes an error; prior CSV rows may already exist.

| Model | State order | Initial state | RHS |
|---|---|---|---|
| oscillator | x, v | 1, 0 | v, −omega² x |
| pair | x1, v1, x2, v2 | 1, 0, 0, 0 | v1, −omega²(2x1−x2), v2, −omega²(2x2−x1) |

The two model bodies know these component meanings. The methods do not.
Both sample models are autonomous, but the interface includes time so that
time-dependent models can be added without changing the integrators.

## One output contract

stdout contains CSV only: a header, the initial state, and one row after each
step. The first column is time, followed by all state components in order.
The number of columns changes with the model dimension, not with the dispatch
approach. Values use 17 significant decimal digits.

For example, every executable called with `euler oscillator 0.125 2 2` prints:

```csv
t,y0,y1
0,1,0
0.125,1,-0.5
0.25,0.9375,-1
```

There is no approach-specific metadata in stdout. Keep the command line with
the output file if the experiment configuration needs to be recorded.

## Docker: full verification

From the repository root, in Linux / WSL Bash:

```bash
bash term_1/wk_13/examples/run_docker.sh
```

The first build requires network access to fetch the pinned base image and
compiler packages. The calculation runs on the local Docker daemon with
networking disabled. The image is not published. Host Python is unchanged.
The Dockerfile fixes the base image digest and uses a dated Debian snapshot.

The command builds all three programs and writes `build/verification.json`.
Build output and other diagnostics are separate from a selected program's CSV.

## Docker: run a selected example

From the repository root:

```bash
bash term_1/wk_13/examples/run_docker.sh templates rk4 pair 0.01 20 1.5 > templates.csv
bash term_1/wk_13/examples/run_docker.sh inheritance rk4 pair 0.01 20 1.5 > inheritance.csv
bash term_1/wk_13/examples/run_docker.sh function_pointer rk4 pair 0.01 20 1.5 > function_pointer.csv
diff templates.csv inheritance.csv
diff templates.csv function_pointer.csv
```

Only the approach argument changes. Build messages go to stderr, preserving
the redirected CSV. Omit output redirection to inspect the rows directly.

## Build without Docker

From this directory, with a C++11 compiler:

```bash
mkdir -p build
g++ -std=c++11 -O2 -Wall -Wextra -Wpedantic -Werror templates.cpp -o build/templates
g++ -std=c++11 -O2 -Wall -Wextra -Wpedantic -Werror inheritance.cpp -o build/inheritance
g++ -std=c++11 -O2 -Wall -Wextra -Wpedantic -Werror function_pointer.cpp -o build/function_pointer
./build/templates euler oscillator 0.125 2 2
```

Alternatively, `bash run.sh templates euler oscillator 0.125 2 2` compiles and
runs one source. `bash run.sh` verifies all three; verification needs Python 3.10+
and its standard library only. No package installation is required.

## Reading guide

Start with a model, then Euler, RK4, run, and main. Read argument parsing last.

- State is `std::vector<double>` in every implementation.
- run owns its state value; step modifies that state through a reference.
- Model inputs are read-only; a model fills an existing derivative buffer.
- A method owns its scratch vectors, allocated once in its constructor.
- Euler uses one derivative buffer; RK4 uses four plus one temporary state.
- The original RK4 state survives all four RHS evaluations unchanged.
- k values are derivatives; dt is applied explicitly when forming states.
- The driver passes dt to step; the method has no separate stored time step.
- At a new dimension, construct a new method workspace. The algorithm source
  remains unchanged.

The RHS must fill every output component without resizing, retain no references
to stage buffers, and receive distinct input/output vectors of the right size.
The driver checks model/state dimensions; it creates matching scratch vectors.
These examples assume callers honor the step preconditions rather than making
the small integrators into a general-purpose defensive library.

The two short time loops deliberately avoid a second solver hierarchy or a
fourth dispatch mechanism. Only the selected method is constructed.

## What is and is not generalized

The methods accept different model implementations and runtime dimensions.
They still use a fixed scalar type and a fixed container type. Being iterable
alone is insufficient: a state representation also needs suitable writable
storage, compatible sizes, and componentwise linear combinations.

The pointer-based example is also C++11, not a C program: its callback uses
std::vector and references. A C interface would use array pointers and explicit
lengths. A void-pointer context does not provide runtime type checking.
The caller must keep the context alive and pair it with the correct callback.

## Implementation checks

The verification driver:

1. Compiles each complete source in C++11 with warnings treated as errors.
2. Exercises both methods and both dimensions, including a zero-step run.
3. Requires byte-identical CSV between the three approaches on this environment.
4. Compares the linear-model results with independent matrix polynomials using
   exact rational arithmetic in the reference calculation.
5. Injects a small time-dependent probe into each approach to verify stage times,
   stage inputs, RHS call counts, output buffers, and preservation of the original
   state until the final update. No teaching source is modified by this probe.
6. Checks invalid-input handling and records compiler/architecture information.

The report describes implementation correctness, not comparative performance.
Cross-platform bitwise identity is not promised; the independent numerical
reference uses explicit tolerances. Files under build/ are local artifacts.
