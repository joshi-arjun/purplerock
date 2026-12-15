import argparse
import re
from datetime import datetime
from pathlib import Path

import yaml

from purplerock.core.llm_router import LLMRouter
from purplerock.core.schemas import ProductionPlan
from purplerock.engine.animator import run_animator
from purplerock.engine.assembler import run_assembler
from purplerock.engine.tts import run_tts
from purplerock.formats import get_format


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def load_config(path: Path = Path("config/factory.yaml")) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Purplerock Autonomous Video Factory")
    parser.add_argument("--format", default="n_level", help="Video format plugin name")
    parser.add_argument("--topic", help="Topic to explain (required unless --resume)")
    parser.add_argument(
        "--levels",
        nargs="+",
        default=["no math background", "basic calculus"],
        help="Knowledge levels for n_level format",
    )
    parser.add_argument("--draft", action="store_true", help="Short 2-scene test run")
    parser.add_argument("--resume", type=Path, help="Resume an existing workspace job dir")
    args = parser.parse_args()

    config = load_config()
    llm = LLMRouter(
        tiers=config["llm"]["tiers"],
        temperature=config["llm"]["temperature"],
        cooldown_sec=config["llm"].get("cooldown_sec", 90),
    )
    if args.resume:
        job_dir = args.resume
        plan = ProductionPlan.load(job_dir / "plan.json")
        print(f"[1/4] Resumed job '{plan.job_id}' from {job_dir}")
    else:
        if not args.topic:
            parser.error("--topic is required unless --resume is provided.")
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        job_id = f"{slugify(args.topic)}_{timestamp}"
        job_dir = Path("workspace") / job_id
        job_dir.mkdir(parents=True, exist_ok=True)

        print(f"[1/4] Planning '{args.topic}' using format '{args.format}'...")
        fmt = get_format(args.format)
        plan = fmt.build_plan(
            topic=args.topic,
            params={"levels": args.levels},
            llm=llm,
            job_id=job_id,
            draft=args.draft,
        )
        plan.save(job_dir / "plan.json")
        print(f"      Saved plan to {job_dir / 'plan.json'}")

    print("[2/4] Generating voiceovers (TTS)...")
    plan = run_tts(plan, job_dir, config)

    print("[3/4] Generating & rendering Manim scenes...")
    is_draft = bool(plan.metadata.get("draft", args.draft))
    plan = run_animator(plan, job_dir, llm, config, draft=is_draft)

    print("[4/4] Assembling final video...")
    final_mp4 = run_assembler(plan, job_dir, config)

    print(f"\nDONE! Final video ready at: {final_mp4}")


if __name__ == "__main__":
    main()