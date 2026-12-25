{
  pkgs,
  buildRevision,
  buildTimestamp,
  checkoutRoot,
}:

let
  resolvedBuildId = builtins.substring 0 7 buildRevision;
  pythonBase = pkgs.python313;
  pythonPackages = pythonBase.pkgs;

  colorize-pinyin = pythonPackages.buildPythonPackage rec {
    pname = "colorize-pinyin";
    version = "2.1.1";
    format = "setuptools";

    src = pkgs.fetchPypi {
      pname = "colorize_pinyin";
      inherit version;
      hash = "sha256-0qqa2uUOqaLVkEJxDugwtQIKF8Ba5cRVeGww4oS+j7k=";
    };

    doCheck = false;
  };

  pythonEnv = pythonBase.withPackages (
    ps: with ps; [
      colorize-pinyin
      dragonmapper
      genanki
    ]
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
  knownBuildIdsFile =
    pkgs.runCommandLocal "anki-hanzi-known-build-ids"
      {
        nativeBuildInputs = [ pkgs.git ];
        src = gitMetadataSource;
      }
      ''
        if [ -s "$src/.git/shallow" ]; then
          echo "The migrator requires the complete local Git history, not a shallow clone." >&2
          exit 1
        fi
        git -c safe.directory="$src" -C "$src" rev-list \
          --first-parent --reverse --abbrev-commit --abbrev=7 \
          "${buildRevision}" > "$out"
      '';

  hanzi-apkg = pkgs.stdenvNoCC.mkDerivation {
    pname = "anki-hanzi-custom-apkg";
    version = "2025-local";
    src = ../.;
    nativeBuildInputs = [ pythonEnv ];

    buildPhase = ''
      runHook preBuild

      export ANKI_HANZI_BUILD_ID="${resolvedBuildId}"
      export ANKI_HANZI_KNOWN_BUILD_IDS="$(cat ${knownBuildIdsFile})"

      resources=tooling/lib/anki_hanzi/deck/template_resources
      ln -s ${hanziWriter} "$resources/hanzi-writer"
      ln -s ${hanziWriterData} "$resources/hanzi-writer-data"
      install -Dm644 ${materialSymbolsOutlinedFont} "$resources/fonts/_MaterialSymbolsOutlined.woff2"

      # Files from the Nix store are dated 1970, but ZIP archives need 1980 or later.
      # The build replaces the date of all packaged files with the timestamp below.
      find "$resources" -type f -exec touch {} +

      # Anki only updates existing notes and note types from a package with a
      # newer timestamp. The commit date increases, but keeps builds reproducible.
      python tooling/build/generate_hanzi_deck.py \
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
      pythonEnv
      pkgs.git
      pkgs.nixfmt
      pkgs.prettier
      pkgs.ruff
      pkgs.treefmt
    ];
  };
}
