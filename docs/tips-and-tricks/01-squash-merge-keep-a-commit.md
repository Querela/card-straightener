# Squash a branch, but keep one commit separate

A squash merge turns a branch into one commit. If the branch also contains a commit that should stay visible in the history, such as a bug fix, cherry-pick that commit first and then squash the rest.

Requirement: `main` has no new commits since the branch started. Uncommitted changes are committed or stashed.

```bash
# find the commit to keep
git log --oneline main..plan/NN-name

# put only this commit on main
git switch main
git cherry-pick <commit>

# add the rest as one commit; on conflicts, take the branch's version
git merge --squash -X theirs plan/NN-name

# check: must print nothing, main is then identical to the branch
git diff --cached plan/NN-name

git commit -m "Summary of the branch"
```

- **`-X theirs`:** later commits on the branch may have changed the same lines as the cherry-picked one, which can cause conflicts. The branch's version is the right one, because it already contains that commit.
- **`main` has other new commits:** the check then shows differences. Leave out `-X theirs` and resolve conflicts by hand.
- **Undo before the last commit:** `git reset --hard` discards the squashed changes and keeps the cherry-picked commit. It also discards all other uncommitted changes to tracked files.
- **Deleting the branch:** git does not see a squashed branch as merged, so `git branch -d` may refuse. Check that everything is on `main`, then use `git branch -D`.
