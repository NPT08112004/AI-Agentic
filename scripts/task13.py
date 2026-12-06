import argparse

from core.research_options import add_research_args, research_options

from core.pipeline import build_edition, run_agents
from core.storage import OUTPUTS, RunLog, new_run, write_json


def run(topic=None, log=None, *, research=None, ai=None):
    log = log or RunLog()
    if ai is None:
        result = build_edition(topic, log, research=research)
    else:
        result = run_agents(topic, log, ai, research=research)
    folder = new_run("task13")
    result["run_id"] = folder.name
    write_json(folder / "news.json", result)
    write_json(folder / "execution_log.json", log.entries)
    write_json(OUTPUTS / "task13_result.json", result)
    log("Kết quả", f"{len(result['items'])} tin | biên tập: {result['editor']}")
    for item in result["items"]:
        log("Bản tin", f"{item['headline']} — {item['summary']} ({item['url']})")
    return result


def main():
    from core.storage import configure_console

    configure_console()
    parser = argparse.ArgumentParser(description="Nhiệm vụ 13 — Hai AI Agent")
    parser.add_argument("--topic")
    add_research_args(parser)
    args = parser.parse_args()
    try:
        research = research_options(args)
    except ValueError as error:
        parser.error(str(error))
    run(args.topic, research=research)


if __name__ == "__main__":
    main()
