import argparse

from core.research_options import add_research_args, research_options

from core.agentic_controller import run_controller
from core.storage import RunLog


def main():
    from core.storage import configure_console

    configure_console()
    parser = argparse.ArgumentParser(description="Nhiệm vụ 15 — Agentic AI")
    parser.add_argument("--goal", required=True)
    add_research_args(parser, auto=True)
    args = parser.parse_args()
    try:
        research = research_options(args)
    except ValueError as error:
        parser.error(str(error))
    run_controller(args.goal, RunLog(), research=research)


if __name__ == "__main__":
    main()
