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

  # Pyright reads Anki's functions and types from these packages to check the migrator. Nothing runs them, so the
  # platform does not matter.
  ankiVersion = "26.11";
  ankiWheels = map pkgs.fetchzip [
    {
      url = "https://files.pythonhosted.org/packages/cp310/a/anki/anki-${ankiVersion}-cp310-abi3-manylinux_2_35_x86_64.whl";
      hash = "sha256-gV7J44/n7ly5qcbOkavmIq1PcTpSiiykh5hqtkuDx5g=";
      extension = "zip";
      stripRoot = false;
    }
    {
      url = "https://files.pythonhosted.org/packages/py3/a/aqt/aqt-${ankiVersion}-py3-none-any.whl";
      hash = "sha256-mXntLAppPdTTFh0fHfsLW9XnIM4/BRSQRlXIO4+D4+k=";
      extension = "zip";
      stripRoot = false;
    }
    {
      url = "https://files.pythonhosted.org/packages/cp310/p/pyqt6/pyqt6-6.12.2-cp310-abi3-manylinux_2_34_x86_64.whl";
      hash = "sha256-7l8pWthpOSjZLfDTFNDgXF3abCWBcd7iDLmkwhCA6+g=";
      extension = "zip";
      stripRoot = false;
    }
  ];
  ankiTypes = pythonBase.pkgs.toPythonModule (
    pkgs.runCommandLocal "anki-types-${ankiVersion}" { } ''
      mkdir -p "$out/${pythonBase.sitePackages}"
      for wheel in ${toString ankiWheels}; do
        ln -s "$wheel"/* "$out/${pythonBase.sitePackages}/"
      done
    ''
  );

  hanziWriter = pkgs.fetchzip {
    url = "https://registry.npmjs.org/hanzi-writer/-/hanzi-writer-3.7.3.tgz";
    hash = "sha256-mPHLvGtMArva8cW1n77giUYUKOgJfYnYomVRMXdKBU4=";
  };

  hanziWriterData = pkgs.fetchzip {
    url = "https://registry.npmjs.org/hanzi-writer-data/-/hanzi-writer-data-2.0.1.tgz";
    hash = "sha256-cqk5ztuDQJ2Krma7j1qRvB1iiXtEWHObhbnJvIKt4ek=";
  };

  materialSymbolsRev = "10ecc14790612ca8fd164e3f4ffe9c16fc50d5b7";
  materialSymbolsOutlinedFont = pkgs.fetchurl {
    name = "MaterialSymbolsOutlined.woff2";
    url = "https://raw.githubusercontent.com/google/material-design-icons/${materialSymbolsRev}/variablefont/MaterialSymbolsOutlined%5BFILL%2CGRAD%2Copsz%2Cwght%5D.woff2";
    sha256 = "1vy6pp6sl4sabgm5bdwga5vnjcrd3h4s3lgiihjv15k3l09qbq1s";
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
          echo "The migrator requires the complete local Git history, not a shallow clone." >&2
          exit 1
        fi
        mkdir "$out"
        git -c safe.directory="$src" -C "$src" rev-list \
          --first-parent --reverse --abbrev-commit --abbrev=7 \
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
