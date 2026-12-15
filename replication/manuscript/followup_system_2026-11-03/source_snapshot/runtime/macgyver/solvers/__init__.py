"""Independent plan solvers and their consilience. Standard library only unless a solver says otherwise.

Each solver scores a (problem, plan) pair on its own and may abstain. None of them
generates text with a language model, and none can override a hazard stop or a material limit.
"""
