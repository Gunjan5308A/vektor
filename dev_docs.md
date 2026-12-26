# Dev Docs: RAG App – Vector Indexing, Q&A & Video Rendering

## 1. Add documents to the vector store (index)

```bash
# From the vektor root
python -m rag.main index <folder> --db .chroma
```

*What it does:* loads `.txt`, `.md`, `.json`, etc. from `<folder>`, splits them, creates embeddings with `nomic-embed-text`, and stores them in ChromaDB.

```python
from rag.main import RAG
rag = RAG(folder=".chroma")
total = rag.add(documents)          # returns number of chunks added
print(f"Added {total} chunks to .chroma")
```

## 2. Match / retrieve similar documents

```python
results = rag.match(query="your search query", k=4)
# results = [{"document": doc, "similarity": 0.98}, ...]
```

*Returns* top‑k documents with cosine similarity scores (0 = most similar).

## 3. Ask a question (RAG Q&A)

```bash
# CLI
python -m rag.main ask "What is...?" --db .chroma --model gemma4:e2b --count 4
```

```python
from rag.main import RAG
rag = RAG(folder=".chroma", model="gemma4:e2b")
answer = rag.ask(question="Your question here", count=4)
print(answer["answer"])
# sources are also available: answer["sources"]
```

## 4. Render a final video from a JSON storyboard

```bash
# Render all scenes defined in a JSON file and merge into final_vid.mp4
python -m render.example_render path/to/storyboard.json
```

*Typical JSON structure (example):*

```json
{
  "title": "How a synchronous motor works",
  "scenes": [
    {
      "component": "title_card",
      "params": { "title": "How a Synchronous Motor Works", "subtitle": "Rotating fields..." },
      "narration": "..."
    },
    {
      "component": "ac_waveform",
      "params": { "phases": 3, "frequency_hz": 50, "title": "Three-phase supply" },
      "narration": "..."
    }
    // … more scenes …
  ]
}
```

*Output:* individual MP4s in `scene/` and a merged `scene/final_vid.mp4` (ffmpeg concat, stream copy).

## 5. Custom render (Python API)

```python
from render.example_render import render_scene, merge_videos_ffmpeg
from pathlib import Path

# Render individual scenes
scenes = ["title_card", "ac_waveform", "synchronous_motor"]
rendered = []
for name in scenes:
    result = render_scene(name, params={"title": "My Title"})
    if result:
        rendered.append(result)

# Merge into final video
merge_videos_ffmpeg(rendered, Path("scene/final_vid.mp4"))
```

## Quick checklist

- [ ] `pip install -e ".[dev]"` (installs manim, ffmpeg deps, langchain, chroma, ollama)
- [ ] `python -m rag.main index <folder>` – add docs to vector store
- [ ] `python -m rag.main ask "question"` – query & get answer
- [ ] `python -m render.example_render storyboard.json` – render final video
- [ ] Verify `scene/final_vid.mp4` exists