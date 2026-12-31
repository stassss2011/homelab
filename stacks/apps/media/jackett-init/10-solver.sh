#!/bin/sh
set -eu

config_dir=/config/Jackett
config_file="$config_dir/ServerConfig.json"
solver_url=${JACKETT_SOLVER_URL:?Set JACKETT_SOLVER_URL to the solver API address}
owner="abc:$(id -gn abc)"

if [ ! -d "$config_dir" ]; then
  mkdir "$config_dir"
  chown "$owner" "$config_dir"
fi
if [ -f "$config_file" ] && jq -e --arg url "$solver_url" '.FlareSolverrUrl == $url' "$config_file" >/dev/null; then
  exit 0
fi

temporary=$(mktemp "$config_dir/.ServerConfig.XXXXXX")
trap 'rm -f "$temporary"' EXIT
if [ -f "$config_file" ]; then
  jq -e --arg url "$solver_url" '.FlareSolverrUrl = $url' "$config_file" > "$temporary"
else
  jq -n --arg url "$solver_url" '{FlareSolverrUrl: $url}' > "$temporary"
fi
chown "$owner" "$temporary"
mv "$temporary" "$config_file"
