# Troubleshooting Notes

## `git status` says I changed a file I did not mean to change

Do not stage it yet. Open the file and check what changed. If you are unsure, ask for help before using reset commands.

## `git push` says everything is up to date

Check whether you created a commit. `git push` sends commits to GitHub; it does not commit file changes for you.

## GitHub does not show my branch

Make sure you pushed the branch with:

```bash
git push -u origin HEAD
```

## My SQL file has a syntax question

That is okay. The goal of this repository is Git practice. Keep changes small and document what you intended to do.
