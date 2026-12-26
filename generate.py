"""2d animation generation pipeline.

Flow:
    1. Accept user prompt (parameter or default).
    2. Call plan_llm_2d(prompt) -> {engine, plan}.
    3. Route: if route == "storyboard" -> storyboard first; else code.
    4. Storyboard path: generate_storyboard_custom(plan).
    5. Code path: code_writer_llm(plan) -> {template, docs}; write template
       to manimate/generated.py; add docs to rag_2d; generate storyboard
       from plan + docs.
    6. Write storyboard.json (dict directly, no .model_dump()).
    7. Render via render.example_render storyboard.json.
    8. Copy scene/final_vid.mp4 to final_vid.mp4 (global), always overwriting.
"""

from __future__ import annotations

from textwrap import dedent
from pathlib import Path
import argparse
import json
import shutil
import subprocess
import sys
import time

from langchain_core.documents import Document
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate

from rag.main import RAG
from pipeline.llm_routing import plan_llm_2d
from pipeline.code_writer import code_writer_llm, generate_storyboard_custom
from prompts import workflow_router, storyboard_prompt

DEFAULT_PROMPT = "neural network explaining how neural networks work"

# Only the 2d RAG instance is needed for the 2d path (no rag_3d duplicate).
rag_2d = RAG(folder=".chroma", model="gemma4:e2b")

# Dedicated LLM for routing (avoids RAG vector-store overhead).
_llm = ChatOpenAI(
    model="gemma4:e2b",
    temperature=0,
    base_url="http://localhost:11434/v1",
    api_key="ollama",
)

OLLAMA_URL = "http://localhost:11434"


def _ensure_ollama_running(timeout: int = 30) -> bool:
    """Start ollama serve if the API is not reachable, wait up to timeout seconds."""
    import urllib.request
    import urllib.error

    def _reachable() -> bool:
        try:
            urllib.request.urlopen(OLLAMA_URL + "/api/tags", timeout=2)
            return True
        except Exception:
            return False

    if _reachable():
        return True

    print("🔧 Ollama not reachable; starting ollama serve ...")
    subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    deadline = time.time() + timeout
    while time.time() < deadline:
        if _reachable():
            print("   ✅ Ollama is up.")
            return True
        time.sleep(1)

    print(f"   ⚠️  Ollama did not become reachable within {timeout}s.")
    return False


def _plan_fields(plan):
    """Return (engine, plan_text) from a pydantic model or plain dict."""
    if hasattr(plan, "model_dump"):
        data = plan.model_dump()
    else:
        data = dict(plan)
    return data.get("engine", ""), data.get("plan", "")


def main(prompt: str | None = None, verbose: bool = False) -> None:
    if prompt is None:
        prompt = DEFAULT_PROMPT
    if verbose:
        print(f"🚀 Starting 2d generation pipeline for prompt: {prompt!r}")

    # Ensure Ollama is running before any LLM calls.
    if not _ensure_ollama_running():
        print("❌ Cannot proceed without Ollama. Start it with: ollama serve")
        sys.exit(1)

    try:
        # Step 2: plan the video.
        if verbose:
            print("🧠 Step 2: planning with plan_llm_2d ...")
        plan = plan_llm_2d(prompt)
        engine, plan_text = _plan_fields(plan)
        if verbose:
            print(f"   engine={engine!r}")
            print(f"   plan={plan_text!r}")

        if engine != "2d":
            if verbose:
                print(f"⚠️  Engine is {engine!r}, expected 2d; continuing with 2d path.")

        # Step 3: route based on plan.
        if verbose:
            print("🔀 Step 3: routing ...")
        route = ""
        try:
            route_chain = ChatPromptTemplate.from_messages([
                ("system", workflow_router),
                ("user", "{text}"),
            ]) | _llm
            route_response = route_chain.invoke({"text": plan_text})
            route = str(route_response.content).strip().lower()
        except Exception as exc:  # pragma: no cover - external service
            if verbose:
                print(f"   ⚠️  Routing failed ({exc!r}); defaulting to 'code'")
            route = "code"
        if verbose:
            print(f"   route={route!r}")

        storyboard: dict | None = None

        if route == "storyboard":
            # Step 4: storyboard path.
            if verbose:
                print("🎬 Step 4: storyboard path -> generate_storyboard_custom(plan)")
            storyboard = generate_storyboard_custom(plan_text)
        else:
            # Step 5: code path.
            if verbose:
                print("💻 Step 5: code path -> code_writer_llm(plan)")
            code = code_writer_llm(plan_text)
            template = dedent(code["template"]).lstrip()

            gen_path = Path("manimate/generated.py")
            gen_path.parent.mkdir(parents=True, exist_ok=True)
            gen_path.write_text("\n" + template)
            if verbose:
                print(f"   ✅ Wrote template to {gen_path}")

            docs = code.get("docs", "")
            if docs:
                try:
                    rag_2d.add([Document(page_content=docs)])
                    if verbose:
                        print("   ✅ Added docs to rag_2d")
                except Exception as exc:  # pragma: no cover - external service
                    if verbose:
                        print(f"   ⚠️  Failed to add docs to rag_2d ({exc!r})")

            if verbose:
                print("🎬 Generating storyboard from plan + docs ...")
            storyboard = generate_storyboard_custom(plan_text + "\n\n" + docs)

        # Step 6: write storyboard.json (dict directly, no .model_dump()).
        if storyboard is None:
            raise RuntimeError("No storyboard was produced by the pipeline.")
        out = Path("storyboard.json")
        out.write_text(json.dumps(storyboard, indent=2))
        if verbose:
            print(f"📝 Step 6: wrote storyboard to {out}")

        # Step 7: render via render.example_render storyboard.json.
        if verbose:
            print("🎞️  Step 7: rendering storyboard.json ...")
        render_cmd = ["python", "-m", "render.example_render", "storyboard.json"]
        result = subprocess.run(render_cmd, capture_output=True, text=True, timeout=300)
        print(result.stdout)
        if result.stderr:
            print("STDERR:", result.stderr[:1000])
        if result.returncode != 0:
            print(f"⚠️  Render command exited with code {result.returncode}")

        # Step 8: copy scene/final_vid.mp4 to final_vid.mp4 (global), always overwriting.
        if verbose:
            print("📋 Step 8: copying final video ...")
        global_final = Path("final_vid.mp4")
        scene_final = Path("scene/final_vid.mp4")
        if scene_final.exists():
            shutil.copyfile(scene_final, global_final)
            if verbose:
                print(f"✅ Final video at {global_final.resolve()}")
        else:
            print(f"   ⚠️  {scene_final} not found; nothing to copy.")

        if verbose:
            print("🎉 2d generation pipeline complete.")

    except Exception as exc:
        print(f"❌ Pipeline failed: {exc!r}")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="2d animation generation pipeline")
    parser.add_argument("prompt", nargs="?", default=None,
                        help="User prompt describing the animation (default: neural network explainer)")
    parser.add_argument("--verbose", "-v", action="store_true",
                        help="Show detailed step-by-step output")
    args = parser.parse_args()
    main(args.prompt, args.verbose)
