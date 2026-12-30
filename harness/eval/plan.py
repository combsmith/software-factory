"""The eval job's first step: what the run judges, or `eval_set_empty` before anything is minted. A scheduled run's
plan reads GitHub with the job's own token alone (issue 2656)."""
from harness.eval import exit_with, plan

if __name__ == "__main__":
    from adapters import github
    exit_with(plan, github.Live)
