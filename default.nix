{
  python3Packages,
  gtk4,
  libadwaita,
  pkg-config,
  wrapGAppsHook4,
  gobject-introspection,
  gettext,
  ddcutil,
}:

python3Packages.buildPythonApplication {
  pname = "big-ddcgui";
  version = "0.1.0";

  src = ./.;

  pyproject = true;

  build-system = with python3Packages; [ uv-build ];
  dependencies = with python3Packages; [ pygobject3 ];

  nativeBuildInputs = [
    pkg-config
    wrapGAppsHook4
    gobject-introspection
    gettext
  ];
  buildInputs = [
    gtk4
    libadwaita
    ddcutil
  ];

  # Desktop entry, icon and compiled translations live outside the wheel.
  postInstall = ''
    install -Dm644 $src/usr/share/applications/org.biglinux.DdcMonitor.desktop \
      $out/share/applications/org.biglinux.DdcMonitor.desktop
    install -Dm644 $src/usr/share/icons/hicolor/scalable/apps/org.biglinux.DdcMonitor.svg \
      $out/share/icons/hicolor/scalable/apps/org.biglinux.DdcMonitor.svg
    for po in $src/po/*.po; do
      lang=$(basename "''${po%.po}")
      install -d $out/share/locale/$lang/LC_MESSAGES
      msgfmt "$po" -o $out/share/locale/$lang/LC_MESSAGES/big-ddcgui.mo
    done
  '';
}
