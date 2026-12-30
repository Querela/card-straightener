# Publishing the models and the card list

The files this project makes itself are too large for git and change on their own schedule. So they are published as a **GitHub release** of this repository, named `models-1`, `models-2` … It is separate from the versions of the app.

| File | What | Size |
| --- | --- | --- |
| `art-8bit.onnx` | our network that recognises a drawing | 1.7 MB |
| `known-cards.npz` | the list of known cards | 3.9 MB |
| `number.onnx` | the number reader of CardCorpus, converted | 4.2 MB |
| `NOTICE.txt` and three licence texts | where all of it comes from | |

## How it works

- [models.py](../src/card_straightener/models.py) has the address of the release (`OWN`) and the SHA-256 of each file. A file with another checksum is refused.
- `card-straightener models identity print` loads them for the backend. The Pages build loads them once and ships them with the site, so visitors load nothing from GitHub releases.
- **Order:** first the release, then the push to `main`. The Pages build fails if the files are not there yet; it can simply be started again afterwards.
- **A published release is never changed.** New files get the next number. Older versions of the app go on using theirs.

## The first time, or a new release

Replace `models-1` by the next number for an update. How the files are made is described in [lab/training/README.md](../lab/training/README.md#new-sets-and-languages-keeping-it-up-to-date). For the release two things must be there:

- **The training data** `out/training/`. It is not in git, only in the folder where the training ran: work there, or copy it from there.
- **The environment** `lab/training/.venv/`, made by step 0. The other commands of that README (comparisons, training) are not needed.

```bash
# 0. once: the environment for training (torch, about 1.4 GB)
uv sync --frozen --project lab/training
# 1. collect the files with their notices; it says whether models.py has the same number and checksums
lab/training/.venv/bin/python lab/training/update.py release models-1
# 2. look at what will be public
ls -l out/training/release/models-1 && cat out/training/release/models-1/NOTICE.txt
# 3. publish them; --latest=false: it is not a version of the app
gh release create models-1 out/training/release/models-1/* --repo Querela/card-straightener --target main --latest=false --title "Models and card list 1" --notes-file out/training/release/models-1/NOTICE.txt
# 4. check: loads them again from GitHub and compares the checksums
uv run card-straightener models identity print --force
# 5. only now push the change of models.py
git push origin main
```

Without `gh`: on GitHub *Releases* → *Draft a new release* → tag `models-1` → drop the files in → untick *Set as the latest release* → *Publish*.

## If something is wrong

```bash
# start the Pages build again after a release that came too late
gh run rerun --failed "$(gh run list --workflow pages.yml --limit 1 --json databaseId --jq '.[0].databaseId')"
# take back a release that nothing uses yet, with its tag
gh release delete models-1 --cleanup-tag
```

## Licence

What this project made is under the Apache License 2.0. That fits the sources: MobileNetV4 and CardCorpus are under the same licence, the card data of TCGdex is under the MIT licence, whose notice is included. For tcg.mik.moe and malie.io we know of no licence for their data; only names, numbers and values calculated from the pictures were taken from them, no pictures. A later release may have another licence, one that is published keeps its own.
