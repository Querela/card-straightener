"""Needle 3 for the tags of the library: does it write usable descriptions, and do its vectors find related tags?

  lab/tag-words/run.sh lab/tag-words/trial.py [--part vectors|text|call|short]

Prints the descriptions (to be judged by reading), with the whole answers in out/tag-words/, and the ranks of the related tags.
"""

from __future__ import annotations

import argparse
import difflib
import json
import time
from pathlib import Path

import cactus
import numpy as np

OUT = Path("out/tag-words")
TAGS = ["Fire", "Water", "Trainer", "Supporter", "Stadium", "full art", "alternate art", "secret rare", "holo", "reverse holo", "promo", "first edition", "shiny", "VMAX", "starter", "legendary",
        "gift", "to sell", "swap", "favourite", "to print", "mint", "played", "damaged", "misprint", "Japanese", "proxy", "binder", "graded", "watercolour",
        "cute", "night", "ocean", "3D", "clay", "Pikachu", "Eevee", "Team Rocket", "vintage", "duplicate"]
SYSTEM = "You describe tags for a collection of Pokémon trading cards. Answer with one short, correct sentence that says which cards have the tag."
TOOL = [{"name": "save_tag", "description": "Save a tag of a Pokémon card collection with one short sentence that explains which cards have it.",
         "parameters": {"type": "object", "properties": {"name": {"type": "string"}, "description": {"type": "string", "description": "one short sentence that explains the tag"}}, "required": ["name", "description"]}}]

# what somebody types -> the tags that should be suggested, among all in POOL
RELATED = {"shiny": ["holo", "reverse holo"], "glitter": ["holo", "reverse holo"], "foil": ["holo", "reverse holo"], "flames": ["Fire"], "sea": ["Water", "ocean"], "present": ["gift"], "for sale": ["to sell"],
           "trade": ["swap"], "exchange": ["swap"], "best": ["favourite"], "love": ["favourite"], "broken": ["damaged", "played"], "scratched": ["damaged", "played"], "used": ["played"], "perfect condition": ["mint"],
           "error": ["misprint"], "Japan": ["Japanese"], "fake": ["proxy"], "double": ["duplicate"], "old": ["vintage", "first edition"], "painting": ["watercolour"], "adorable": ["cute"], "dark sky": ["night"],
           "villains": ["Team Rocket"], "electric mouse": ["Pikachu"], "person": ["Trainer", "Supporter"], "place": ["Stadium"], "album": ["binder"], "printing": ["to print"], "sculpture": ["clay", "3D"]}
POOL = [t for t in TAGS if t not in RELATED]


# the question, and how the model is set up. In "call" it can copy a part of the question, in "short" there is nothing to copy
WAYS = {"text": ('Describe the tag "{}".', {"system": SYSTEM}), "call": ('Save the tag "{}" with a description of the Pokémon cards that it is for.', {"tools": TOOL}), "short": ('Save the tag "{}".', {"tools": TOOL})}


def describe(way: str) -> None:
    question, options = WAYS[way]
    out, seconds = {}, []
    with cactus.Needle(**options) as model:
        for tag in TAGS[:3] if way == "text" else TAGS:  # text: the engine refuses it, whatever the tag is
            model.reset()
            t = time.perf_counter()
            try:
                answer = model.complete(question.format(tag), max_new_tokens=80)
            except Exception as e:  # recorded, not hidden: it counts as not usable
                answer = {"error": f"{type(e).__name__}: {e}"}
            seconds.append(time.perf_counter() - t)
            out[tag] = answer
            calls = answer.get("function_calls") or []
            print(f"{tag}: {calls[0]['arguments'].get('description') if calls else 'nothing: ' + str(answer.get('reasoning') or answer.get('error'))}")
    (OUT / f"descriptions-{way}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"{way}: median {np.median(seconds):.2f} s")


def vectors() -> None:
    with cactus.Needle() as model:
        def vector(text: str) -> np.ndarray:
            v = np.array(model.embed(text))
            return v / np.linalg.norm(v)
        for name, form in {"vectors": "{}", "vectors, in a sentence": "a Pokémon card with the tag {}"}.items():
            pool = np.array([vector(form.format(t)) for t in POOL])
            report(name, {q: pool @ vector(form.format(q)) for q in RELATED})
    report("letters", {q: np.array([difflib.SequenceMatcher(None, q.lower(), t.lower()).ratio() for t in POOL]) for q in RELATED})


def report(name: str, scores: dict[str, np.ndarray]) -> None:
    ranks = {}
    for query, score in scores.items():
        order = [POOL[i] for i in np.argsort(-score, kind="stable")]
        ranks[query] = min(order.index(t) for t in RELATED[query]) + 1
    r = np.array(list(ranks.values()))
    print(f"{name}: first {np.mean(r == 1):.0%}, in the first 3 {np.mean(r <= 3):.0%}, median rank {np.median(r):.0f} of {len(POOL)}; {ranks}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--part", choices=["vectors", *WAYS])
    part = p.parse_args().part
    cactus.set_threads(3)
    for name in [part] if part else ["vectors", *WAYS]:
        if name == "vectors":
            vectors()
        else:
            describe(name)
