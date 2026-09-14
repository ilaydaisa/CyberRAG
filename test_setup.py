"""
Phase 1 verification script.

Purpose: prove that Foundry Local is installed correctly and can run a
local model on THIS machine, before we build anything else on top of it.

What this script does, step by step:
  1. Creates a Foundry Local "manager" (the control object for the SDK).
  2. Downloads a very small chat model from the local model catalog
     (only downloads once — later runs reuse the cached copy).
  3. Loads that model into memory.
  4. Sends it one prompt and prints the streamed answer.
  5. Unloads the model to free memory.

If this script prints an answer at the end, Foundry Local works on your
machine and we can move on to building the RAG pipeline.
"""

from foundry_local_sdk import Configuration, FoundryLocalManager

# A small, fast model — good for a first smoke test. We'll use a
# slightly larger one later for actual RAG answer quality, but for
# "does this work at all", small and fast is what we want.
TEST_MODEL_ALIAS = "qwen2.5-0.5b"


def main():
    print("Step 1/5: Initializing Foundry Local SDK...")
    config = Configuration(app_name="local_rag_assistant")
    FoundryLocalManager.initialize(config)
    manager = FoundryLocalManager.instance
    print("  done.")

    print(f"\nStep 2/5: Looking up model '{TEST_MODEL_ALIAS}' in the local catalog...")
    model = manager.catalog.get_model(TEST_MODEL_ALIAS)
    print(f"  found: {model}")

    print("\nStep 3/5: Downloading model (skipped automatically if already cached)...")
    model.download(
        lambda percent: print(f"\r  downloading: {percent:5.1f}%", end="", flush=True)
    )
    print()

    print("Step 4/5: Loading model into memory...")
    model.load()
    print("  done.")

    print("\nStep 5/5: Sending a test prompt...\n")
    chat_client = model.get_chat_client()
    messages = [{"role": "user", "content": "In one short sentence, what is RAG in AI?"}]

    print("Model response:")
    print("-" * 40)

    for chunk in chat_client.complete_streaming_chat(messages):
        if not chunk.choices:
            continue

        content = chunk.choices[0].delta.content
        if content:
            print(content, end="", flush=True)
            
    print()
    print("-" * 40)

    model.unload()
    print("\nSUCCESS: Foundry Local is working on this machine.")


if __name__ == "__main__":
    main()
