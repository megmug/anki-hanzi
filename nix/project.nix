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

  yarnOfflineCache = pkgs.fetchYarnDeps {
    yarnLock = ../yarn.lock;
    hash = "sha256-wasqEk25KjOyWe8b8FN5OFqFhqE41UD6+6w+0Qxmkvc=";
  };

  materialSymbolsRev = "10ecc14790612ca8fd164e3f4ffe9c16fc50d5b7";
  materialSymbolsOutlinedFont = pkgs.fetchurl {
    name = "MaterialSymbolsOutlined.woff2";
    url = "https://raw.githubusercontent.com/google/material-design-icons/${materialSymbolsRev}/variablefont/MaterialSymbolsOutlined%5BFILL%2CGRAD%2Copsz%2Cwght%5D.woff2";
    sha256 = "1vy6pp6sl4sabgm5bdwga5vnjcrd3h4s3lgiihjv15k3l09qbq1s";
  };

  root = toString ../.;
  relPath =
    path:
    let
      pathString = toString path;
    in
    if pathString == root then "" else pkgs.lib.removePrefix (root + "/") pathString;

  localBuildSource = pkgs.lib.cleanSourceWith {
    name = "anki-hanzi-local-build-source";
    src = ../.;
    filter =
      path: type:
      let
        rel = relPath path;
        base = baseNameOf path;
        pathSegments = pkgs.lib.splitString "/" rel;
        isUnderRootDir = dir: rel == dir || pkgs.lib.hasPrefix (dir + "/") rel;
        hasPathSegment = segment: builtins.elem segment pathSegments;
        excludedRootDirs = [
          ".agents"
          ".backup"
          ".codex"
          ".config"
          ".direnv"
          ".git"
          ".npm-cache"
          ".yarn-cache"
          "build_reports"
          "ci-artifacts"
          "node_modules"
          "result"
        ];
        excludedDirNames = [
          ".pytest-cache"
          ".pytest_cache"
          "__pycache__"
        ];
        isGeneratedFile =
          base == ".DS_Store"
          || base == ".backup"
          || base == ".config"
          || base == ".env.local"
          || pkgs.lib.hasPrefix ".env." base
          || pkgs.lib.hasSuffix ".apkg" base
          || pkgs.lib.hasSuffix "_report.json" base
          || pkgs.lib.hasSuffix "_comparison.json" base;
      in
      !(pkgs.lib.any isUnderRootDir excludedRootDirs)
      && !(pkgs.lib.any hasPathSegment excludedDirNames)
      && !(type != "directory" && isGeneratedFile);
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

  buildTools = with pkgs; [
    nodejs_26
    pythonEnv
    nixfmt
    prettier
    ruff
    treefmt
  ];

  hanzi-apkg = pkgs.stdenvNoCC.mkDerivation {
    pname = "anki-hanzi-custom-apkg";
    version = "2025-local";
    src = localBuildSource;
    inherit yarnOfflineCache;

    nativeBuildInputs = buildTools ++ [ pkgs.yarnConfigHook ];

    configurePhase = ''
      runHook preConfigure
      runHook postConfigure
    '';

    buildPhase = ''
      runHook preBuild

      export HOME="$TMPDIR/home"
      mkdir -p "$HOME"

      export ANKI_HANZI_BUILD_ID="${resolvedBuildId}"
      export ANKI_HANZI_KNOWN_BUILD_IDS="$(cat ${knownBuildIdsFile})"
      echo "=== material symbols: google/material-design-icons ${materialSymbolsRev} ==="

      install -Dm644 ${materialSymbolsOutlinedFont} \
        tooling/lib/anki_hanzi/deck/template_resources/fonts/_MaterialSymbolsOutlined.woff2

      # Files from the Nix store are dated 1970, but ZIP archives need 1980 or later.
      # The build replaces the date of all packaged files with the timestamp below.
      find tooling/lib/anki_hanzi/deck/template_resources -type f -exec touch {} +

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
    packages = buildTools ++ [
      pkgs.yarn
      pkgs.git
    ];
    shellHook = ''
      export YARN_CACHE_FOLDER="$PWD/.yarn-cache"
      export npm_config_cache="$PWD/.npm-cache"
    '';
  };
}
