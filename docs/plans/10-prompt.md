# Prompt 10: picks as CLI input, and comparing with references

The todo item from plan 09 ([todo.md](todo.md), section *09*):

> Python CLI input of a picker record: `extract_card.py` taking a quad and `bend` (via `warp.Bend.from_json`) from a corner JSON, to render a picked card with the pipeline's output options.

After an explanation of the item (`extract_card.py` always detects the card itself; a picked outline could be rendered by the pipeline's output stage instead: bicubic sampling and anti-aliasing, the output options, batch re-rendering), the request:

> ok, plan it.
>
> I would also like the option to maybe only compare it with the information a pipeline run produces, e.g., what is the difference the pipeline reports compared to the (potentially manually created) annotations.jsonl. This could be a debug image (mask) that shows where the shape differences are.
>
> For single/batch processing, it should likely support both JSON (webapp download) and JSONLines (annotations.jsonl).
>
> If I understand it correctly, it should also be possible, to use the new functionality with the generated `manifest.jsonl` and the original input images, right?

Answers to the planning questions:
- Both as `extract_card.py` flags (`--picks`, `--compare`), with the shared code in a new module.
- The comparison takes the pipeline's side from a fresh run, or from records of an earlier run (`--results manifest.jsonl`).
