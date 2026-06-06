#!/usr/bin/env bash
# Refresh the gettext template from sources and merge it into existing catalogs.
# Run after changing any user-facing string. CI (big-auto-translator) fills the
# remaining languages automatically; pt_BR is maintained by hand.
set -euo pipefail

DOMAIN="big-ddcgui"
POT="po/${DOMAIN}.pot"

cd "$(dirname "$0")"
mkdir -p po

# Refresh the standard MCCS string catalog (feature names + value labels shown in
# the UI) from ddcutil, if present. The committed file is the source of truth when
# ddcutil is unavailable (e.g. CI).
if command -v ddcutil >/dev/null 2>&1; then
	echo "Regenerating MCCS string catalog from ddcutil"
	python tools/gen_mccs_strings.py
fi

filelist="$(mktemp)"
trap 'rm -f "$filelist"' EXIT
find src/big_ddcgui -name '*.py' | sort >"$filelist"

echo "Extracting strings -> ${POT}"
xgettext \
	--files-from="$filelist" \
	--language=Python \
	--keyword=_ \
	--keyword=N_ \
	--keyword=ngettext:1,2 \
	--from-code=UTF-8 \
	--output="${POT}" \
	--package-name="big-ddcgui" \
	--copyright-holder="BigLinux Team" \
	--add-comments=Note:

echo "Merging catalogs"
for po in po/*.po; do
	[ -e "$po" ] || continue
	echo "  ${po}"
	msgmerge --update --backup=none "$po" "${POT}"
	msgattrib --no-obsolete -o "$po" "$po"
done

echo "Done."
