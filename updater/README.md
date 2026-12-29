# Updater

This stateless Anki add-on replaces a Hanzi deck by a newer package and keeps the learning progress and the user's tags.
The build packages this directory and adds `build_info.json` with all previous builds and releases.
The add-on therefore knows all builds up to its own, and recognizes a newer release by its unknown BuildID.

`deck_update.py` plans the steps and calls each migration only through `migrations/interface.py`, so both can change independently.
A migration returns a detailed text for the report and a short summary for the window.
Released commits are known from their Git tags, so fetch the tags before building.
`collection_guard.py` compares everything outside the migrated deck before and after each step, including shared note types, orphaned reviews, and all presets.

Pyright checks the add-on with the types of the Anki version in `nix/sources.json`.
After an Anki update, enter the new version there with its hashes, and run Pyright to find functions that changed.

## Migrations

Each migration has its own directory in `migrations/`, named after the builds of the decks that it handles:
`to_X` stands for all decks from before commit X, `from_X_to_Y` for those since X and before Y, and `from_X` for all later ones, which makes it the default migration.
X and Y are the commits of changes that need a migration of their own, not releases, because the next release is not known when such a change is made.
`route.py` reads the ranges from the names, and uses the first release that contains the commit as the target of a step.
To add a migration for a change Y, rename the directory `from_X` to `from_X_to_Y`, and copy it to a new `from_Y`.
Migrations never use each other's code.
What several of them need is in `migrations/shared/`, where the first lines of each module list its users.
If a change to a shared module does not fit all of them, copy the module to the migrations that need the change.
The build checks these rules in `generator/deck/migration_checks.py`.
