# Claude artifacts

Runnable copies of my public browser apps, for claude.ai. GitHub is the source for each app, and the website and the artifact are both built from it.

| File | What it holds |
| --- | --- |
| `projects.json` | Title, description, website and build recipe for each app |
| `thumbs/` | The preview image for each artifact |
| `build.py` | Checks sync and builds the artifact copies |
| `shim.js`, `shim.css` | Stand-ins for downloads, confirm and new windows, which artifacts block, plus the footer |
| `published.json` | The commit each artifact was last published from |

## Check

    python3 artifacts/build.py check

It compares GitHub with the website and the artifact for every app, and exits with an error if anything is behind.

## Update an artifact

1. Change the app in its own repository and push. Never edit the artifact by hand.
2. Run `python3 artifacts/build.py build <id>`.
3. Publish `artifacts/.out/<id>` over the existing artifact. Publishing needs a signed-in Claude session, so ask Claude to do it. Use the slug in `published.json`, remove files that are no longer in the build, and keep its sharing setting.
4. Copy the new `commit` and `recipe` from `.out/built.json` to `published.json`, and commit it.

Seat View's website is a manual upload of `web/`. StringSense's website deploys from a private repository, so code changes go to both.
