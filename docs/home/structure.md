# The structure of DESDEO

DESDEO consists of three components:

1. [__the core-logic__](#the-core-logic), a Python library for modeling
   multiobjective optimization problems and implementing interactive methods,
   which can be used on its own;
2. [__the web-API__](#the-web-api) (work in progress), which makes the
   core-logic available over HTTP and stores users, problems, and interactive
   sessions in a database; and
3. [__the web-GUI__](#the-web-gui) (work in progress), a graphical interface
   built on the web-API.

The core-logic is the stable, documented part of DESDEO. The web-API and the
web-GUI are being developed to extend it into a decision-support system that
can be run as an application, but they are not yet complete. They have been
utilized successfully as such already in multiple applications but they are not
adequate for general use yet. We describe each component in the following
sections.

## The core-logic

The core-logic of DESDEO is implemented in Python and contains tools and
functionalities for modeling multiobjective optimization problems and
implementing interactive multiobjective optimization methods. This also includes
a plethora of other functionalities that are required, such as scalarization
utilities and (programmatic) interfaces to existing optimization software.

The core-logic itself consists of __four main modules__. The first of these is
`desdeo.problem`, which has functions and classes for problem modeling, parsing,
and evaluation. In addition, the module contains also pre-defined test problems
that can be utilized to readily benchmark and pilot, e.g., interactive methods.
[The problem model](../explanation/problem_format.ipynb) is also defined in
`desdeo.problem`, which is at the very core when it comes to how multiobjective
optimization problems are handled in the core-logic.

The second main module is `desdeo.tools`. This module contains additional
utilities, which can be considered to be generic, and not specific to any type
of method (such as the MCDM and EMO methods covered next). This includes
scalarization and solver interfaces to existing optimization algorithms, for
example, Gurobi, or utilities, such as the payoff-table method.

Next, `desdeo.mcdm` contains the logic for implementing interactive
multiobjective optimization methods. The
name _MCDM_ refers to interactive methods that have been inspired by more
traditional approaches in the field of multi-criteria decision-making. In
practice, these are interactive methods that often rely on scalarization in one
way or another, and utilize exact optimizers to generate solutions that can be
guaranteed (to a varying degree) to be Pareto optimal. The methods have been
implemented in a modular fashion, meaning, that relevant steps of different
methods are implemented as functions. These functions can be mixed and matched
to create existing interactive methods, or completely new ones with relative
little effort.

Lastly, `desdeo.emo` contains evolutionary multiobjective optimization (EMO)
algorithms, which utilize heuristics to improve a population of solutions
iteratively. EMO algorithms are not interactive methods by themselves: typically,
they approximate the whole Pareto front in a single run, after which a decision
maker can choose from the solutions found. Some of them can also take
preference information to focus the search on a region of interest, in which case
they can be used in interactive processes (see
[Implemented methods and features](features.md)). Unlike MCDM methods, EMO
algorithms are implemented using [templates and publish-subscribe
patterns](../explanation/templates_and_pub_sub.ipynb). `desdeo.emo` contains many
different crossover, mutation, selection, and termination operators, which can be
combined in different ways to create existing or new EMO algorithms.

Apart from the four main modules, the core-logic includes additional modules,
such as `desdeo.adm` (artificial decision makers for benchmarking interactive
methods), `desdeo.gdm` (group decision making), and `desdeo.explanations`
(explainability tools). A full overview of the available methods and features is
given on the [Implemented methods and features](features.md) page. The main
modules, and others, can be found in the `/desdeo/` directory of the source tree.

## The web-API

The web-API (application programming interface) is a web interface that allows
software and applications to utilize DESDEO through HTTP endpoints over a web
connection. Its main purpose is to enable other applications to have access
to the core-logic of DESDEO.

In addition, the web-API introduced a __database__. This allows DESDEO
to handle users and users sessions, which is critical for building
decision-support tools.

!!! Note "WIP"

    The web-API is currently under heavy development. Be free to explore it
    and contribute, but understand things will be changing fast and nothing is stable!

    If you are interested in contributing to the web-API, please check out [this
    issue](https://github.com/industrial-optimization-group/DESDEO/issues/245)
    and be sure to hop on our [Discord server](https://discord.gg/uGCEgQTJyY)
    for additional support!

The web-API can be found in the directory `desdeo/api/` in the project source tree.

## The web-GUI

The web-GUI is the frontend part of DESDEO. It implements an interface, which
allows users to utilize DESDEO through a graphical user interface.
The web-GUI is in the early stages of development.

!!! Note "WIP"

    The web-GUI is currently under heavy development. Be free to explore it
    and contribute, but understand things will be changing fast and nothing is stable!

    If you are interested in contributing to the web-GUI, please check out [this
    issue](https://github.com/industrial-optimization-group/DESDEO/issues/251)
    and be sure to hop on our [Discord server](https://discord.gg/uGCEgQTJyY)
    for additional support!

The web-GUI can be found in the directory `webui/` in the project source tree.
