# T3 Island Light deployment

When the owner asks to deploy to their iPhone, default to the live display
update and sync the installed copy. Build with `python3 tools/build_widget.py`,
test, commit the release, then run `python3 tools/deploy.py --check` and
`python3 tools/deploy.py` from the repository root on the Mac. Keep device
identifiers and phone backups outside Git.

Check the deployment result for the installed file, server health and live
version separately. If the change includes host, transport or HTML structure
changes, explain which parts need a full widget load. Do not restart the
phone or host as part of a routine display deployment.
