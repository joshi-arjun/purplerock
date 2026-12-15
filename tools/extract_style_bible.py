import argparse
from pathlib import Path
from typing import List

from youtube_transcript_api import YouTubeTranscriptApi
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from purplerock.core.llm_router import LLMRouter

# Classic 3Blue1Brown videos spanning Fourier, Calculus, Linear Algebra, and Probability
DEFAULT_VIDEO_IDS = [
    ("Fourier Transform", "spUNpyF58BY"),
    ("Essence of Calculus Ch.1", "WUvTyaaNkzM"),
    ("Linear Transformations", "kYB8IZa5AuE"),
    ("Bayes Theorem", "HZGCoVF3YvM"),
    ("Neural Networks Ch.1", "aircAruvnKk"),
]

EXTRACTOR_SYSTEM = """
You are a master documentary & math-education analyst.
Analyze the provided Grant Sanderson (3Blue1Brown) video transcripts and distill an
actionable "Director's Bible" that teaches an AI writer and visual director how to
emulate his pedagogical structure, illustration philosophy, and narration cadence
WITHOUT copying any specific script or phrasing verbatim.

Organize the output cleanly into these exact sections:
1. Hook & Opening Architecture (how he creates curiosity before definitions)
2. Pedagogical Rhythm & Pacing (how he sequences intuition -> puzzle -> aha -> rigor)
3. Visual Illustration Principles (what he actually puts on screen vs. what he avoids)
4. Narration Voice & Cadence (sentence length, rhetorical questions, tone, pauses)
5. Strict Anti-Patterns (cliches, textbook phrases, and robotic AI-isms to ban)
"""


def fetch_transcript(video_id: str, max_chars: int = 7000) -> str:
    """Version-safe transcript fetcher for youtube-transcript-api 0.6.x and 1.x+."""
    try:
        api = YouTubeTranscriptApi()
        fetched = api.fetch(video_id)
        text = " ".join(s.text for s in fetched)
    except (AttributeError, TypeError):
        fetched = YouTubeTranscriptApi.get_transcript(video_id)
        text = " ".join(item["text"] for item in fetched)
    return " ".join(text.split())[:max_chars]


def main() -> None:
    parser = argparse.ArgumentParser(description="Distill 3b1b style into config/director_bible.md")
    parser.add_argument("--out", type=Path, default=Path("config/director_bible.md"))
    parser.add_argument("--ids", nargs="*", help="Optional override YouTube video IDs")
    args = parser.parse_args()

    targets = [(f"Video_{i}", vid) for i, vid in enumerate(args.ids, 1)] if args.ids else DEFAULT_VIDEO_IDS
    samples: List[str] = []

    for label, vid in targets:
        try:
            print(f"[StyleExtractor] Fetching transcript for {label} ({vid})...")
            transcript = fetch_transcript(vid)
            samples.append(f"=== {label} ===\n{transcript}")
        except Exception as exc:
            print(f"  Warning: Could not fetch {vid}: {exc}")

    corpus = "\n\n".join(samples) if samples else "No live transcripts fetched; synthesize from 3Blue1Brown principles."
    user_prompt = (
        f"Here are excerpts from {len(samples)} classic 3Blue1Brown transcripts:\n\n"
        f"{corpus}\n\n"
        "Distill a crisp, high-signal Director's Bible (under 900 words) for Purplerock."
    )

    llm = LLMRouter(models=["gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-2.5-pro"])
    bible_md = llm.generate_text(EXTRACTOR_SYSTEM, user_prompt)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(bible_md.strip() + "\n", encoding="utf-8")
    print(f"[StyleExtractor] Saved Director's Bible to {args.out}")


if __name__ == "__main__":
    main()