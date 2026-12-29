{
  pkgs,
  buildRevision,
  buildTimestamp,
  checkoutRoot,
}:

let
  resolvedBuildId = builtins.substring 0 7 buildRevision;
  pythonBase = pkgs.python313;

  buildDependencies =
    ps: with ps; [
      dragonmapper
      genanki
    ];
  pythonEnv = pythonBase.withPackages buildDependencies;

  # The versions of all downloads, which utilities/update_dependency.py updates.
  sources = pkgs.lib.importJSON ./sources.json;

  # Pyright reads Anki's functions and types from these packages to check the updater. Nothing runs them, so the
  # platform does not matter.
  ankiWheels =
    map
      (
        source:
        pkgs.fetchzip {
          inherit (source) url hash;
          extension = "zip";
          stripRoot = false;
        }
      )
      [
        sources.anki
        sources.aqt
        sources.pyqt6
      ];
  ankiTypes = pythonBase.pkgs.toPythonModule (
    pkgs.runCommandLocal "anki-types-${sources.anki.version}" { } ''
      mkdir -p "$out/${pythonBase.sitePackages}"
      for wheel in ${toString ankiWheels}; do
        ln -s "$wheel"/* "$out/${pythonBase.sitePackages}/"
      done
    ''
  );

  hanziWriter = pkgs.fetchzip { inherit (sources.hanzi-writer) url hash; };
  hanziWriterData = pkgs.fetchzip { inherit (sources.hanzi-writer-data) url hash; };
  materialSymbolsOutlinedFont = pkgs.fetchurl {
    name = "MaterialSymbolsOutlined.woff2";
    inherit (sources.material-symbols) url hash;
  };

  gitMetadataSource = pkgs.lib.cleanSourceWith {
    name = "anki-hanzi-git-metadata";
    src = checkoutRoot;
    filter =
      path: type:
      let
        rel = pkgs.lib.removePrefix (toString checkoutRoot + "/") (toString path);
      in
      (type == "directory" || type == "regular" || type == "symlink")
      && (
        toString path == toString checkoutRoot
        || rel == ".git"
        || rel == ".git/HEAD"
        || rel == ".git/packed-refs"
        || rel == ".git/shallow"
        || rel == ".git/refs"
        || pkgs.lib.hasPrefix ".git/refs/" rel
        || rel == ".git/objects"
        || pkgs.lib.hasPrefix ".git/objects/" rel
      );
  };
  buildHistory =
    pkgs.runCommandLocal "anki-hanzi-build-history"
      {
        nativeBuildInputs = [ pkgs.git ];
        src = gitMetadataSource;
      }
      ''
        if [ -s "$src/.git/shallow" ]; then
          echo "The updater requires the complete local Git history, not a shallow clone." >&2
          exit 1
        fi
        mkdir "$out"
        git -c safe.directory="$src" -C "$src" log \
          --first-parent --reverse --abbrev=7 --format="%h %ct" \
          "${buildRevision}" > "$out/builds"
        git -c safe.directory="$src" -C "$src" tag \
          --list "anki-hanzi-*" --merged "${buildRevision}" > "$out/releases"
      '';

  hanzi-apkg = pkgs.stdenvNoCC.mkDerivation {
    pname = "anki-hanzi-custom-apkg";
    version = "2025-local";
    src = ../.;
    nativeBuildInputs = [ pythonEnv ];

    buildPhase = ''
      runHook preBuild

      export ANKI_HANZI_BUILD_ID="${resolvedBuildId}"
      export ANKI_HANZI_BUILDS="$(cat ${buildHistory}/builds)"
      export ANKI_HANZI_RELEASES="$(cat ${buildHistory}/releases)"

      ln -s ${hanziWriter} cards/hanzi-writer
      ln -s ${hanziWriterData} cards/hanzi-writer-data
      install -Dm644 ${materialSymbolsOutlinedFont} cards/fonts/_MaterialSymbolsOutlined.woff2

      # Files from the Nix store are dated 1970, but ZIP archives need 1980 or later.
      # The build replaces the date of all packaged files with the timestamp below.
      find cards -type f -exec touch {} +

      # Anki only updates existing notes and note types from a package with a
      # newer timestamp. The commit date increases, but keeps builds reproducible.
      python -m generator \
        --timestamp ${toString buildTimestamp} \
        --output-dir "$out"

      runHook postBuild
    '';

    dontInstall = true;
  };
in

{
  package = hanzi-apkg;
  devShell = pkgs.mkShell {
    packages = [
      (pythonBase.withPackages (ps: buildDependencies ps ++ [ ankiTypes ]))
      pkgs.git
      pkgs.nixfmt
      pkgs.prettier
      pkgs.pyright
      pkgs.ruff
      pkgs.treefmt
    ];
    # Git never enables the hooks of a repository by itself.
    shellHook = ''
      if [ -x .githooks/pre-commit ]; then
        git config core.hooksPath .githooks
      fi
    '';
  };
}
