LinkedIn post - Clinical Workflows (OKF / lowering hallucination)
Ready to paste. Plain text, straight quotes, no special characters.

====================  POST  ====================

An LLM will answer almost any medical question with total confidence. Whether it's correct is another matter, and in healthcare that gap is where people get hurt.

That's the reason I built Clinical Workflows, an agentic RAG assistant for hypertension care.

When Google released its Open Knowledge Format (OKF) spec a few days ago, I implemented it. Instead of leaving canonical facts like BP targets and drug contraindications to the "embedding lottery" of chunk-based retrieval, OKF stores them as curated, linked concept files the agent reads deterministically. No guessing on the facts that matter most.

Against a plain GPT-4o baseline, faithfulness on my evals went from 0.81 to 0.98, and unsafe queries were refused 100% of the time.

Demo and code below. Next up: Voxflow, a voice agent I've been building.

Live demo: https://clinical-workflows.vercel.app
Code: https://github.com/jeevesh2515/clinical-rag-agent

================================================

Optional hashtags (pick 3-5):
#AIEngineering #RAG #LLM #GenAI #HealthcareAI

Posting notes:
- For more reach, some people put the two links in the first comment instead of the body (LinkedIn tends to favor link-free posts). Either works.
- Reuse this shape for the Voxflow post next: one-line problem, what you built, one hero metric, a link, and a tease for whatever is next. That makes the two read like a series.
- If you want the opener softer, swap "that gap is where people get hurt" for "that gap actually matters."
