# Needle 3 (Cactus Compute) for the tags of the library: a short trial

January 2027, for [plan 55](../../docs/plans/55-library-tags.md). Question: can a language model that is small enough for the app (limit about 50 MB) write the description of a tag, or find related tags? Tested: [Needle 3](https://huggingface.co/Cactus-Compute/needle3) (35 MB, Apache-2.0) with `cactus-compute` 4.4.1, engine 4.2.2, on CPU, without network.

## Result

**Not worth adding.** It writes no descriptions, and its vectors are too often wrong to suggest tags.

| Use | Measured | Verdict |
| --- | --- | --- |
| Description as free text | The engine gives no text without a tool: *no tools declared, returning the empty call* | not possible |
| Description as a field of a tool call | 0 of 40 usable, asked in two ways. The model copies words of the question: 40 times *the Pokémon cards that it is for*, or the name of the tag, or nothing. About 1 s each | no |
| Related tags by its vectors | 30 words against 39 tags: a right one is first for 7 %, in the first three for 23 %, median rank 8. With the word in a sentence: 13 %, 33 %, rank 10 | no |
| For comparison: letters in common | first 13 %, in the first three 23 %, median rank 20 | – |

The model is made to fill in tool calls from what the question says, and it does exactly that. That is why it cannot know what a tag means. The vectors see some relations that letters cannot (*glitter* → *holo*, *dark sky* → *night*), but put *villains* → *Team Rocket* and *painting* → *watercolour* among the last.

What the app uses instead: a list of about 90 words with a colour and a sentence each ([tag-words.js](../../src/web/lib/tag-words.js)), a few kB, at once and always right for what it knows. Other names of a word (*fullart*, *alt art*) are in the list too; that is the cheaper way to more related tags.

## How far to trust the numbers

- 30 words with the answers that one person expects are few. The distance to something usable is large enough all the same.
- Only the published base model, no fine-tuning. Larger models that do write text start at about 118 MB and were not tried.
- The times were measured while other programs were running.

## Run it again

From the repository root. Everything generated goes to `out/tag-words/` (not committed).

```bash
# setup: an environment of its own, the engine (2 MB) and the weights (35 MB)
uv venv -p 3.12 out/tag-words/venv
uv pip install -p out/tag-words/venv/bin/python cactus-compute==4.4.1 numpy
CACTUS_TELEMETRY=0 XDG_CACHE_HOME=$PWD/out/tag-words/cache out/tag-words/venv/bin/python -c "
from cactus.agent import fetch
fetch.fetch_library()"
uvx hf download Cactus-Compute/needle3 needle3.cact

# all parts (about 2 min), or one: vectors, text, call, short
lab/tag-words/run.sh lab/tag-words/trial.py
lab/tag-words/run.sh lab/tag-words/trial.py --part vectors
```
